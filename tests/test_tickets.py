"""Jira adapter against a fake Jira server (no network), and the run ↔ ticket bridge."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from orchestrator.reporter import Run
from orchestrator.tickets import JiraAdapter, TicketReporter, TrackerError, adf_to_text, text_to_adf

ADF = {"type": "doc", "version": 1, "content": [
    {"type": "paragraph", "content": [{"type": "text", "text": "Add parse_size(value)."}]},
    {"type": "bulletList", "content": [
        {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "kB = 1000"}]}]},
        {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "KiB = 1024"}]}]}]},
]}


class FakeJira:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any, str]] = []
        self.status = "To Do"
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def _reply(self, code: int, body: Any = None) -> None:
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _handle(self, method: str) -> None:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                fake.calls.append((method, self.path, body, self.headers.get("Authorization", "")))
                issue = {"key": "KAN-7", "fields": {"summary": "Add parse_size", "description": ADF,
                                                    "status": {"name": fake.status}}}
                if self.path.startswith("/rest/api/3/search/jql"):
                    return self._reply(200, {"issues": [issue]})
                if self.path.startswith("/rest/api/3/issue/KAN-7/transitions"):
                    if method == "GET":
                        return self._reply(200, {"transitions": [
                            {"id": "21", "name": "Start", "to": {"name": "In Progress"}},
                            {"id": "31", "name": "Finish", "to": {"name": "Done"}}]})
                    fake.status = {"21": "In Progress", "31": "Done"}[body["transition"]["id"]]
                    return self._reply(204)
                if self.path == "/rest/api/3/issue" and method == "POST":
                    fake.created = body
                    return self._reply(201, {"key": "KAN-9", "id": "10009"})
                if self.path.startswith("/rest/api/3/issue/KAN-7/comment"):
                    return self._reply(201, {"id": "1"})
                if self.path.startswith("/rest/api/3/issue/KAN-7"):
                    return self._reply(200, issue)
                return self._reply(404, {"errorMessages": ["nope"]})

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def comments(self) -> list[str]:
        return [adf_to_text(b["body"]) for m, p, b, _ in self.calls if p.endswith("/comment")]


@pytest.fixture
def jira() -> Any:
    fake = FakeJira()
    yield fake
    fake.server.shutdown()


def test_adf_round_trip() -> None:
    assert adf_to_text(ADF).strip() == "Add parse_size(value).\n\n- kB = 1000\n- KiB = 1024"
    assert adf_to_text(text_to_adf("line one\nline two\n\npara two")).strip() == "line one\nline two\n\npara two"


def test_ready_uses_jql_and_basic_auth(jira: FakeJira) -> None:
    a = JiraAdapter(jira.url, "me@example.com", "tok", "KAN")
    [t] = a.ready()
    assert t.key == "KAN-7" and t.url.endswith("/browse/KAN-7")
    assert t.as_feature().startswith("Add parse_size\n\nAdd parse_size(value).")
    method, path, body, auth = jira.calls[0]
    assert method == "POST" and 'project = "KAN"' in body["jql"] and 'labels = "factory"' in body["jql"]
    assert auth.startswith("Basic ")


def test_move_picks_transition_by_target_status(jira: FakeJira) -> None:
    a = JiraAdapter(jira.url, "e", "t", "KAN")
    assert a.move("KAN-7", "In Progress") and jira.status == "In Progress"
    assert a.move("KAN-7", "Done") and jira.status == "Done"
    assert a.move("KAN-7", "In Review") is False  # not in this workflow


def test_http_errors_raise_tracker_error(jira: FakeJira) -> None:
    with pytest.raises(TrackerError, match="HTTP 404"):
        JiraAdapter(jira.url, "e", "t", "KAN").get("NOPE-1")


def test_reporter_lifecycle_comments_and_transitions(jira: FakeJira, tmp_path: Path) -> None:
    run = Run.create(tmp_path, "r1", "f", tmp_path, "model-x")
    rep = TicketReporter(JiraAdapter(jira.url, "e", "t", "KAN"), "KAN-7", run)
    rep.started()
    assert jira.status == "In Progress"
    rep.stage("prepare", "done", "branch made")          # not worth a comment
    rep.stage("verify", "done", "green after 0 fix attempt(s)")
    run.state.update(state="succeeded", branch="factory/x",
                     definition_of_done=[{"ok": True, "item": "Full test suite green"}],
                     commits=[{"sha": "abcdef123", "message": "feat: x"}])
    rep.finished()
    texts = jira.comments()
    assert "picked this up" in texts[0] and "Run: r1" in texts[0]
    assert len(texts) == 3 and texts[1].startswith("✅ verify")
    assert "[x] Full test suite green" in texts[2] and "abcdef12 feat: x" in texts[2]
    assert jira.status == "Done"  # no "In Review" in this workflow → Done


def test_tracker_down_never_breaks_the_run(tmp_path: Path) -> None:
    run = Run.create(tmp_path, "r2", "f", tmp_path, "m")
    rep = TicketReporter(JiraAdapter("http://127.0.0.1:9", "e", "t", "KAN", timeout=2), "KAN-1", run)
    rep.started()
    rep.stage("verify", "failed", "red")
    rep.finished()
    events = (run.dir / "events.jsonl").read_text()
    assert events.count('"warning"') >= 3


def test_jira_create_opens_a_task_with_a_non_intake_label(jira: FakeJira) -> None:
    from orchestrator.tickets import ticket_title
    t = JiraAdapter(jira.url, "e", "t", "KAN").create(ticket_title("## Add search\nmore text"), "body text")
    assert t.key == "KAN-9" and t.url.endswith("/browse/KAN-9")
    fields = jira.created["fields"]
    assert fields["project"] == {"key": "KAN"} and fields["summary"] == "Add search"
    assert fields["issuetype"] == {"name": "Task"} and fields["labels"] == ["factory-run"]
