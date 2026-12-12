"""Ticket adapters: pick up feature requests from a tracker and report progress back to it.

Jira Cloud is the first adapter (REST API v3, stdlib only). The tracker is never on the critical path:
every call is best-effort, and a tracker error is logged as a warning event, never a failed run.

    python -m orchestrator.tickets list                       # tickets ready for the factory
    python -m orchestrator.tickets run FAC-12 --repo PATH     # build one ticket
    python -m orchestrator.tickets watch --repo PATH          # poll and build ready tickets one by one

Settings (.env): JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT, JIRA_LABEL (default "factory").
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from .config import load_settings

# Stages worth a ticket comment (others are noise for a human reader).
COMMENT_STAGES = {"plan", "test", "verify", "review", "docs", "deploy"}


@dataclass
class Ticket:
    key: str
    title: str
    description: str
    url: str
    status: str = ""

    def as_feature(self) -> str:
        """The feature request the factory builds: ticket title + description."""
        return f"{self.title}\n\n{self.description}".strip()


class TicketAdapter(Protocol):
    system: str

    def ready(self) -> list[Ticket]: ...
    def get(self, key: str) -> Ticket: ...
    def comment(self, key: str, text: str) -> None: ...
    def move(self, key: str, status: str) -> bool: ...


class TrackerError(RuntimeError):
    pass


def adf_to_text(node: Any) -> str:
    """Flatten Atlassian Document Format (Jira Cloud rich text) into plain text with line breaks."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_to_text(n) for n in node)
    kind = node.get("type")
    if kind == "text":
        return node.get("text", "")
    if kind == "hardBreak":
        return "\n"
    inner = adf_to_text(node.get("content"))
    if kind == "listItem":
        return "- " + inner.strip() + "\n"
    if kind in ("paragraph", "heading", "codeBlock", "blockquote"):
        return inner.rstrip() + "\n\n"
    return inner


def text_to_adf(text: str) -> dict[str, Any]:
    """Plain text (with '- [x]' style lines) as an ADF document: one paragraph per line block."""
    paragraphs = []
    for block in text.strip().split("\n\n"):
        content: list[dict[str, Any]] = []
        for i, line in enumerate(block.splitlines()):
            if i:
                content.append({"type": "hardBreak"})
            if line:
                content.append({"type": "text", "text": line})
        paragraphs.append({"type": "paragraph", "content": content})
    return {"type": "doc", "version": 1, "content": paragraphs}


class JiraAdapter:
    system = "jira"

    def __init__(self, base_url: str, email: str, token: str, project: str, label: str = "factory", timeout: int = 20):
        self.base = base_url.rstrip("/")
        self.project = project
        self.label = label
        self.timeout = timeout
        self._auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()

    @classmethod
    def from_env(cls) -> "JiraAdapter | None":
        load_settings()  # loads .env
        env = {k: os.environ.get(k, "").strip() for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_PROJECT")}
        if not all(env.values()):
            return None
        return cls(env["JIRA_BASE_URL"], env["JIRA_EMAIL"], env["JIRA_API_TOKEN"], env["JIRA_PROJECT"],
                   os.environ.get("JIRA_LABEL", "factory").strip() or "factory")

    # ---------- http ----------
    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        req = urllib.request.Request(
            self.base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise TrackerError(f"Jira {method} {path} → HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise TrackerError(f"Jira {method} {path} → {exc}") from exc
        return json.loads(raw) if raw.strip() else None

    def _ticket(self, issue: dict[str, Any]) -> Ticket:
        f = issue.get("fields") or {}
        return Ticket(key=issue["key"], title=f.get("summary") or "", description=adf_to_text(f.get("description")).strip(),
                      url=f"{self.base}/browse/{issue['key']}", status=((f.get("status") or {}).get("name") or ""))

    # ---------- adapter ----------
    def ready(self) -> list[Ticket]:
        jql = (f'project = "{self.project}" AND labels = "{self.label}" '
               'AND statusCategory = "To Do" ORDER BY priority DESC, created ASC')
        data = self._call("POST", "/rest/api/3/search/jql",
                          {"jql": jql, "fields": ["summary", "description", "status"], "maxResults": 20})
        return [self._ticket(i) for i in (data or {}).get("issues", [])]

    def get(self, key: str) -> Ticket:
        q = urllib.parse.quote(key)
        return self._ticket(self._call("GET", f"/rest/api/3/issue/{q}?fields=summary,description,status"))

    def comment(self, key: str, text: str) -> None:
        self._call("POST", f"/rest/api/3/issue/{urllib.parse.quote(key)}/comment", {"body": text_to_adf(text)})

    def create(self, title: str, description: str, labels: list[str] | None = None) -> Ticket:
        """Create a Task in the project for a run the factory was asked to build (tracking ticket)."""
        data = self._call("POST", "/rest/api/3/issue", {"fields": {
            "project": {"key": self.project}, "summary": title[:250], "issuetype": {"name": "Task"},
            "description": text_to_adf(description or title), "labels": labels or ["factory-run"]}})
        key = (data or {}).get("key", "")
        return Ticket(key=key, title=title, description=description, url=f"{self.base}/browse/{key}")

    def move(self, key: str, status: str) -> bool:
        """Transition to the first transition whose target status (or name) matches. False if the workflow has none."""
        q = urllib.parse.quote(key)
        data = self._call("GET", f"/rest/api/3/issue/{q}/transitions")
        want = status.lower()
        for t in (data or {}).get("transitions", []):
            if want in ((t.get("to") or {}).get("name", "").lower(), t.get("name", "").lower()):
                self._call("POST", f"/rest/api/3/issue/{q}/transitions", {"transition": {"id": t["id"]}})
                return True
        return False


class TicketReporter:
    """Bridges a factory run and its ticket. Every method swallows tracker errors (logged as warnings)."""

    def __init__(self, adapter: TicketAdapter, key: str, run: Any):
        self.adapter, self.key, self.run = adapter, key, run

    def _safe(self, what: str, fn: Any, *args: Any) -> Any:
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001 - the tracker must never break a run
            self.run.event("warning", message=f"ticket {self.key}: {what} failed: {exc}")
            return None

    def started(self) -> None:
        s = self.run.state
        self._safe("move", self.adapter.move, self.key, "In Progress")
        self._safe("comment", self.adapter.comment, self.key,
                   f"🏭 Software Factory picked this up.\nRun: {s['run_id']}\nModel: {s['model']}\n"
                   "Pipeline: explore → plan → test → code → verify → review → docs → smoke test → publish")

    def stage(self, name: str, status: str, summary: str) -> None:
        if name not in COMMENT_STAGES and status == "done":
            return
        icon = {"done": "✅", "failed": "❌"}.get(status, "•")
        label = {"deploy": "smoke test"}.get(name, name)
        self._safe("comment", self.adapter.comment, self.key, f"{icon} {label}: {summary or status}")

    def finished(self) -> None:
        s = self.run.state
        dod = s.get("definition_of_done") or []
        lines = [f"{'[x]' if d['ok'] else '[ ]'} {d['item']}" for d in dod]
        commits = [f"{c['sha'][:8]} {c['message']}" for c in s.get("commits", [])]
        ok = s.get("state") == "succeeded"
        text = (f"{'✅ Done' if ok else '⚠️ Run ' + str(s.get('state'))} — branch {s.get('branch')}\n\n"
                + ("Definition of Done\n" + "\n".join(lines) + "\n\n" if lines else "")
                + ("Commits\n" + "\n".join(commits) if commits else ""))
        self._safe("comment", self.adapter.comment, self.key, text)
        if ok:
            # Code is on a branch, not merged: "In Review" if the workflow has it, else "Done".
            if not self._safe("move", self.adapter.move, self.key, "In Review"):
                self._safe("move", self.adapter.move, self.key, "Done")


class MultiReporter:
    """Reports one run to several trackers (e.g. a GitHub issue and a Jira ticket) at once."""

    def __init__(self, reporters: list[TicketReporter]):
        self.reporters = reporters

    def started(self) -> None:
        for r in self.reporters:
            r.started()

    def stage(self, name: str, status: str, summary: str) -> None:
        for r in self.reporters:
            r.stage(name, status, summary)

    def finished(self) -> None:
        for r in self.reporters:
            r.finished()


def ticket_title(feature: str) -> str:
    """A tracker title from a free-text prompt: its first meaningful line, trimmed."""
    for line in feature.strip().splitlines():
        line = line.strip().lstrip("#-*• ").strip()
        line = re.sub(r"^(summary|title|feature|story|task)\s*:\s*", "", line, flags=re.I).strip()
        if line:
            return (line[:77] + "…") if len(line) > 80 else line
    return "Factory run"


# ---------------------------------------------------------------- CLI
def _adapter_or_exit() -> JiraAdapter:
    adapter = JiraAdapter.from_env()
    if adapter is None:
        sys.exit("Jira is not configured: set JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT in .env")
    return adapter


def main(argv: list[str] | None = None) -> int:
    from .factory import main as factory_main  # late import: factory imports this module

    ap = argparse.ArgumentParser(description="Factory ticket adapter (Jira)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="tickets ready for the factory")
    r = sub.add_parser("run", help="build one ticket")
    r.add_argument("key")
    r.add_argument("--repo", required=True)
    w = sub.add_parser("watch", help="poll and build ready tickets one at a time")
    w.add_argument("--repo", required=True)
    w.add_argument("--every", type=int, default=60, help="poll interval in seconds")
    w.add_argument("--once", action="store_true", help="build what is ready now, then exit")
    args = ap.parse_args(argv)
    adapter = _adapter_or_exit()

    if args.cmd == "list":
        for t in adapter.ready():
            print(f"{t.key:<10} {t.status:<12} {t.title}")
        return 0
    if args.cmd == "run":
        return factory_main(["--repo", args.repo, "--ticket", args.key])
    while True:  # watch
        try:
            tickets = adapter.ready()
        except TrackerError as exc:
            print(f"poll failed: {exc}", file=sys.stderr)
            tickets = []
        for t in tickets:
            print(f"→ building {t.key}: {t.title}", flush=True)
            factory_main(["--repo", args.repo, "--ticket", t.key])
        if args.once:
            return 0
        time.sleep(args.every)


if __name__ == "__main__":
    sys.exit(main())
