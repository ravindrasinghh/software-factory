"""GitHub Issues as a ticket source: new stories that arrive during the run are picked up and built one by one.

    python -m orchestrator.github_issues list  --github OWNER/REPO
    python -m orchestrator.github_issues watch --github OWNER/REPO [--every 30] [--since-now] [--once]

Each issue becomes a factory run (`--github OWNER/REPO --issue N`): the issue gets a `factory:in-progress` label and a
comment per key stage; at the end a Definition of Done comment, and on success the issue is closed (state_reason
completed) and labelled `factory:done`. The tracker is best-effort: a GitHub error never fails a run.
Token: GITHUB_TOKEN, else the GitHub CLI login (same as clone/push).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import gitops
from .config import RUNS_DIR, load_settings
from .tickets import Ticket, TrackerError

IN_PROGRESS, DONE = "factory:in-progress", "factory:done"


class GitHubIssuesAdapter:
    system = "github"

    def __init__(self, repo: str, token: str, api: str = "https://api.github.com", timeout: int = 20):
        self.repo = repo.strip().removesuffix(".git").removeprefix("https://github.com/")
        self.token, self.api, self.timeout = token, api.rstrip("/"), timeout
        self.close_on_done = os.environ.get("GITHUB_CLOSE_ISSUES", "1").strip() != "0"

    @classmethod
    def from_env(cls, repo: str) -> "GitHubIssuesAdapter":
        load_settings()
        return cls(repo, gitops.github_token())

    # ---------- http ----------
    def _call(self, method: str, path: str, body: Any = None) -> Any:
        req = urllib.request.Request(
            f"{self.api}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "software-factory/1.0",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise TrackerError(f"GitHub {method} {path} → HTTP {exc.code}: {exc.read()[:200].decode(errors='replace')}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise TrackerError(f"GitHub {method} {path} → {exc}") from exc
        return json.loads(raw) if raw.strip() else None

    @staticmethod
    def number(key: str) -> int:
        return int(str(key).lstrip("#"))

    def _ticket(self, issue: dict[str, Any]) -> Ticket:
        return Ticket(key=f"#{issue['number']}", title=issue.get("title") or "", description=(issue.get("body") or "").strip(),
                      url=issue.get("html_url") or "", status=issue.get("state") or "")

    # ---------- adapter (same contract as JiraAdapter) ----------
    def ready(self, since: str | None = None) -> list[Ticket]:
        """Open issues (not pull requests) that the factory has not taken yet, oldest first."""
        query = {"state": "open", "sort": "created", "direction": "asc", "per_page": "50"}
        if since:
            query["since"] = since
        issues = self._call("GET", f"/repos/{self.repo}/issues?{urllib.parse.urlencode(query)}") or []
        out = []
        for issue in issues:
            labels = {lbl.get("name") for lbl in issue.get("labels", []) if isinstance(lbl, dict)}
            if "pull_request" in issue or labels & {IN_PROGRESS, DONE}:
                continue
            if since and (issue.get("created_at") or "") < since:
                continue
            out.append(self._ticket(issue))
        return out

    def create(self, title: str, body: str, labels: list[str] | None = None) -> Ticket:
        """Open a tracking issue for a run; it is labelled in-progress at once so the issue watcher skips it."""
        issue = self._call("POST", f"/repos/{self.repo}/issues",
                           {"title": title[:250], "body": body or title, "labels": labels or [IN_PROGRESS]})
        return self._ticket(issue)

    def get(self, key: str) -> Ticket:
        return self._ticket(self._call("GET", f"/repos/{self.repo}/issues/{self.number(key)}"))

    def comment(self, key: str, text: str) -> None:
        self._call("POST", f"/repos/{self.repo}/issues/{self.number(key)}/comments", {"body": text})

    def move(self, key: str, status: str) -> bool:
        n, wanted = self.number(key), status.strip().lower()
        if wanted == "in progress":
            self._call("POST", f"/repos/{self.repo}/issues/{n}/labels", {"labels": [IN_PROGRESS]})
            return True
        if wanted in ("in review", "done"):
            try:
                self._call("DELETE", f"/repos/{self.repo}/issues/{n}/labels/{urllib.parse.quote(IN_PROGRESS)}")
            except TrackerError:
                pass  # label already gone
            self._call("POST", f"/repos/{self.repo}/issues/{n}/labels", {"labels": [DONE]})
            if self.close_on_done:
                self._call("PATCH", f"/repos/{self.repo}/issues/{n}", {"state": "closed", "state_reason": "completed"})
            return True
        return False


# ---------------------------------------------------------------- watcher
def _busy(repo: str) -> bool:
    """True while another factory run on the same repository is still running (one clone, one run at a time)."""
    want = gitops.github_url(repo).removesuffix(".git")
    for state_file in RUNS_DIR.glob("*/state.json"):
        try:
            s = json.loads(state_file.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if s.get("state") == "running" and s.get("repo_url") == want:
            return True
    return False


def watch(repo: str, every: int, since_now: bool, once: bool, build: Any) -> int:
    adapter = GitHubIssuesAdapter.from_env(repo)
    since = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if since_now else None
    seen_file = RUNS_DIR / f"github-issues-{adapter.repo.replace('/', '__')}.json"
    seen: set[str] = set(json.loads(seen_file.read_text())) if seen_file.exists() else set()
    print(f"watching {adapter.repo} for new issues every {every}s" + (f" (created after {since})" if since else ""),
          flush=True)
    while True:
        if _busy(repo):
            print("a factory run is in progress on this repo; waiting", flush=True)
        else:
            try:
                tickets = [t for t in adapter.ready(since) if t.key not in seen]
            except TrackerError as exc:
                print(f"poll failed: {exc}", file=sys.stderr, flush=True)
                tickets = []
            for t in tickets:
                seen.add(t.key)
                seen_file.parent.mkdir(exist_ok=True)
                seen_file.write_text(json.dumps(sorted(seen)))
                print(f"→ building issue {t.key}: {t.title}", flush=True)
                build(["--github", repo, "--issue", t.key.lstrip("#")])
        if once:
            return 0
        time.sleep(every)


def main(argv: list[str] | None = None) -> int:
    from .factory import main as factory_main  # late import: factory imports this module

    ap = argparse.ArgumentParser(description="GitHub Issues → factory runs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--github", required=True, metavar="OWNER/REPO")
    w = sub.add_parser("watch")
    w.add_argument("--github", required=True, metavar="OWNER/REPO")
    w.add_argument("--every", type=int, default=30)
    w.add_argument("--since-now", action="store_true", help="only issues created after the watcher starts")
    w.add_argument("--once", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for t in GitHubIssuesAdapter.from_env(args.github).ready():
            print(f"{t.key:<6} {t.title}")
        return 0
    return watch(args.github, args.every, args.since_now, args.once, factory_main)


if __name__ == "__main__":
    sys.exit(main())
