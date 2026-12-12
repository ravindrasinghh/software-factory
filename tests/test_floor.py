"""Factory Floor reporting against a fake server: payload shapes, running usage totals, never crashing."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from orchestrator.floor import FactoryFloor, FloorTicker
from orchestrator.reporter import Run


class FakeFloor:
    def __init__(self, status: int = 202) -> None:
        self.events: list[dict[str, Any]] = []
        self.auth: list[str] = []
        fake, code = self, status

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def do_POST(self) -> None:
                n = int(self.headers.get("Content-Length") or 0)
                fake.events.append(json.loads(self.rfile.read(n)))
                fake.auth.append(self.headers.get("Authorization", ""))
                self.send_response(code)
                self.end_headers()
                self.wfile.write(b"{}")

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/events"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def run(tmp_path: Path) -> Run:
    r = Run.create(tmp_path, "f1", "feature", tmp_path, "event/model-x")
    r.state["current_stage"] = "code"
    r.state["latest_gate"] = {"passed": 41, "failed": 3, "errors": 0}
    r.add_usage({"input": 1000, "output": 200, "reasoning": 0, "cache_read": 50}, 0.0, "event/model-x")
    r.add_usage({"input": 500, "output": 100, "reasoning": 0, "cache_read": 0}, 0.0, "event/model-x")
    r.event("tool", stage="code", agent="coder", detail="edit path=src/api.ts [completed]")
    return r


def test_pipeline_heartbeat_done_shapes(run: Run) -> None:
    fake = FakeFloor()
    floor = FactoryFloor(fake.url, "ft_test", run)
    assert floor.pipeline() and floor.heartbeat() and floor.done("Feature shipped, 44/44 tests passing")
    pipeline, beat, done = fake.events
    assert fake.auth[0] == "Bearer ft_test"
    assert pipeline["type"] == "pipeline" and pipeline["stages"][5] == "implement" and pipeline["stage"] == "implement"
    assert len(set(pipeline["stages"])) == len(pipeline["stages"]) and all(len(s) <= 30 for s in pipeline["stages"])
    assert beat["type"] == "heartbeat" and beat["status"] == "working"
    assert beat["tests"] == {"passed": 41, "failed": 3}
    assert beat["now"].startswith("coder: edit path=src/api.ts")
    assert beat["usage"]["by_model"] == [{"model": "event/model-x", "input_tokens": 1500, "output_tokens": 300,
                                          "cache_read_tokens": 50}]
    assert beat["usage"]["llm_calls"] == 2
    assert done["type"] == "done" and done["status"] == "done" and done["message"].startswith("Feature shipped")


def test_reporting_never_raises_when_the_server_is_down_or_rejects(run: Run) -> None:
    assert FactoryFloor("http://127.0.0.1:9/v1/events", "t", run, timeout=1).heartbeat() is False
    fake = FakeFloor(status=400)
    assert FactoryFloor(fake.url, "t", run).heartbeat() is False
    assert "Factory Floor report failed" in (run.dir / "events.jsonl").read_text()


def test_disabled_without_url_or_token(run: Run) -> None:
    assert FactoryFloor("", "t", run).heartbeat() is False
    assert FactoryFloor("http://x", "", run).enabled is False


def test_ticker_sends_heartbeats_on_a_timer(run: Run) -> None:
    fake = FakeFloor()
    ticker = FloorTicker(FactoryFloor(fake.url, "t", run), interval=0.05)
    ticker.start()
    for _ in range(100):
        if len(fake.events) >= 2:
            break
        threading.Event().wait(0.02)
    ticker.stop()
    assert len(fake.events) >= 2 and all(e["type"] == "heartbeat" for e in fake.events)
