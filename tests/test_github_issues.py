"""GitHub Issues adapter and watcher against a fake API (no network)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from orchestrator import github_issues as gi
from orchestrator.github_issues import DONE, IN_PROGRESS, GitHubIssuesAdapter
from orchestrator.reporter import Run
from orchestrator.tickets import TicketReporter


class FakeGitHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.issues: dict[int, dict[str, Any]] = {
            1: {"number": 1, "title": "Add search", "body": "taskboard search <text>", "state": "open", "labels": [],
                "html_url": "https://github.com/acme/app/issues/1", "created_at": "2026-12-12T10:00:00Z"},
            2: {"number": 2, "title": "A PR", "body": "", "state": "open", "labels": [], "pull_request": {},
                "html_url": "", "created_at": "2026-12-12T10:01:00Z"},
            3: {"number": 3, "title": "Taken", "body": "", "state": "open", "labels": [{"name": IN_PROGRESS}],
                "html_url": "", "created_at": "2026-12-12T10:02:00Z"},
        }
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def _reply(self, code: int, body: Any = None) -> None:
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _handle(self, method: str) -> None:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                path = self.path.split("?")[0]
                fake.calls.append((method, path, body))
                parts = path.strip("/").split("/")  # repos/acme/app/issues/1/...
                if path.endswith("/issues") and method == "GET":
                    return self._reply(200, [i for i in fake.issues.values() if i["state"] == "open"])
                num = int(parts[4]) if len(parts) > 4 else 0
                issue = fake.issues.get(num)
                if issue is None:
                    return self._reply(404, {"message": "Not Found"})
                if len(parts) == 5 and method == "GET":
                    return self._reply(200, issue)
                if len(parts) == 5 and method == "PATCH":
                    issue["state"] = body["state"]
                    return self._reply(200, issue)
                if parts[5] == "comments":
                    return self._reply(201, {"id": 1})
                if parts[5] == "labels" and method == "POST":
                    issue["labels"] += [{"name": x} for x in body["labels"]]
                    return self._reply(200, issue["labels"])
                if parts[5] == "labels" and method == "DELETE":
                    issue["labels"] = [x for x in issue["labels"] if x["name"] != IN_PROGRESS]
                    return self._reply(200, [])
                return self._reply(404)

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

            def do_PATCH(self) -> None:
                self._handle("PATCH")

            def do_DELETE(self) -> None:
                self._handle("DELETE")

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.api = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def gh() -> FakeGitHub:
    return FakeGitHub()


def _adapter(gh: FakeGitHub) -> GitHubIssuesAdapter:
    return GitHubIssuesAdapter("acme/app", "token-for-tests", api=gh.api)


def test_ready_skips_pull_requests_and_taken_issues(gh: FakeGitHub) -> None:
    [t] = _adapter(gh).ready()
    assert t.key == "#1" and t.as_feature() == "Add search\n\ntaskboard search <text>"
    assert _adapter(gh).ready(since="2026-12-12T11:00:00Z") == []


def test_lifecycle_labels_comments_and_closes(gh: FakeGitHub, tmp_path: Path) -> None:
    run = Run.create(tmp_path, "r1", "f", tmp_path, "event/m")
    rep = TicketReporter(_adapter(gh), "#1", run)
    rep.started()
    assert {"name": IN_PROGRESS} in gh.issues[1]["labels"]
    rep.stage("verify", "done", "green after 0 fix attempt(s)")
    run.state.update(state="succeeded", branch="main", definition_of_done=[{"ok": True, "item": "Tests green"}])
    rep.finished()
    assert gh.issues[1]["state"] == "closed"
    assert {"name": DONE} in gh.issues[1]["labels"] and {"name": IN_PROGRESS} not in gh.issues[1]["labels"]
    comments = [b["body"] for m, p, b in gh.calls if p.endswith("/comments")]
    assert "picked this up" in comments[0] and comments[1].startswith("✅ verify") and "[x] Tests green" in comments[-1]


def test_failed_run_keeps_the_issue_open(gh: FakeGitHub, tmp_path: Path) -> None:
    run = Run.create(tmp_path, "r2", "f", tmp_path, "event/m")
    run.state["state"] = "incomplete"
    TicketReporter(_adapter(gh), "#1", run).finished()
    assert gh.issues[1]["state"] == "open"


def test_watch_builds_each_new_issue_once_and_waits_while_busy(gh: FakeGitHub, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(gi, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(GitHubIssuesAdapter, "from_env", classmethod(lambda cls, repo: _adapter(gh)))
    built: list[list[str]] = []
    gi.watch("acme/app", every=0, since_now=False, once=True, build=built.append)
    gi.watch("acme/app", every=0, since_now=False, once=True, build=built.append)  # already seen
    assert built == [["--github", "acme/app", "--issue", "1"]]
    busy = tmp_path / "x"
    busy.mkdir()
    (busy / "state.json").write_text(json.dumps({"state": "running", "repo_url": "https://github.com/acme/app"}))
    gh.issues[4] = {**gh.issues[1], "number": 4, "title": "Another"}
    gi.watch("acme/app", every=0, since_now=False, once=True, build=built.append)
    assert len(built) == 1  # waited: a run on the same repo is still going


def test_create_opens_an_in_progress_issue_the_watcher_skips(gh: FakeGitHub) -> None:
    def create(self, method, path, body=None):  # the fake server answers create via a direct state change
        number = max(gh.issues) + 1
        gh.issues[number] = {"number": number, "title": body["title"], "body": body["body"], "state": "open",
                             "labels": [{"name": x} for x in body["labels"]], "html_url": f"https://x/{number}",
                             "created_at": "2026-12-12T12:00:00Z"}
        return gh.issues[number]
    a = _adapter(gh)
    original = a._call
    a._call = lambda method, path, body=None: create(a, method, path, body) if method == "POST" and path.endswith("/issues") else original(method, path, body)  # type: ignore[method-assign]
    t = a.create("Add export", "Export tasks as CSV")
    assert t.key == "#4" and t.title == "Add export"
    assert all(x.key != "#4" for x in a.ready())  # labelled in-progress: never picked up twice


def test_busy_detects_a_running_run_on_the_same_repo_only(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(gi, "RUNS_DIR", tmp_path)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "state.json").write_text(json.dumps({"state": "running", "repo_url": "https://github.com/acme/app"}))
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "state.json").write_text(json.dumps({"state": "succeeded", "repo_url": "https://github.com/acme/other"}))
    assert gi._busy("acme/app") and gi._busy("https://github.com/acme/app.git")
    assert not gi._busy("acme/other") and not gi._busy("acme/third")
