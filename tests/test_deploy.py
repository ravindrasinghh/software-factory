"""Deploy + smoke stage: plan detection, real start/health/smoke/stop against a tiny local server."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from orchestrator.deploy import deploy_and_smoke, http_status, plan_deploy

APP = '''
import os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        code = {"/health": 200, "/api/projects": 401}.get(self.path, 404)
        if os.environ.get("BROKEN") and self.path == "/api/projects": code = 500
        self.send_response(code); self.end_headers(); self.wfile.write(b"{}")
print("listening", flush=True)
HTTPServer(("127.0.0.1", int(os.environ["PORT"])), H).serve_forever()
'''


def _repo(tmp_path: Path, start: str) -> Path:
    (tmp_path / "server.py").write_text(APP)
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"start": start, "build": "echo built"}}))
    return tmp_path


def test_plan_detects_npm_start_and_build(tmp_path: Path) -> None:
    _repo(tmp_path, "node server/index.js")
    plan = plan_deploy({"smoke_checks": [{"path": "/api/projects", "expect": [401]}, {"path": "no-slash"}]}, tmp_path)
    assert plan == {"build_cmd": "npm run build", "start_cmd": "npm start", "health_path": "",
                    "checks": [{"path": "/api/projects", "expect": [401]}]}


def test_library_is_not_deployable(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='lib'\n")
    assert plan_deploy({"start_cmd": ""}, tmp_path) is None


def test_deploy_runs_health_and_smoke_then_stops(tmp_path: Path) -> None:
    plan = {"build_cmd": "echo building", "start_cmd": f"{sys.executable} server.py", "health_path": "",
            "checks": [{"path": "/api/projects", "expect": [401]}, {"path": "/health", "expect": 200}]}
    _repo(tmp_path, "unused")
    res = deploy_and_smoke(plan, tmp_path, tmp_path / "deploy.log", boot_timeout=20)
    assert res["ok"], res
    assert res["health_path"] == "/health"
    assert [c["status"] for c in res["checks"]] == [401, 200]
    assert http_status(res["url"] + "/health", timeout=1) is None  # stopped afterwards
    assert "building" in (tmp_path / "deploy.log").read_text()


def test_failing_smoke_check_is_reported(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BROKEN", "1")
    _repo(tmp_path, "unused")
    plan = {"build_cmd": "", "start_cmd": f"{sys.executable} server.py", "health_path": "/health",
            "checks": [{"path": "/api/projects", "expect": [401]}]}
    res = deploy_and_smoke(plan, tmp_path, tmp_path / "deploy.log", boot_timeout=20)
    assert not res["ok"] and res["checks"][0]["status"] == 500 and "1 smoke check(s) failed" in res["reason"]


def test_app_that_crashes_on_start(tmp_path: Path) -> None:
    plan = {"build_cmd": "", "start_cmd": f"{sys.executable} -c 'raise SystemExit(3)'", "health_path": "", "checks": []}
    res = deploy_and_smoke(plan, tmp_path, tmp_path / "deploy.log", boot_timeout=10)
    assert not res["ok"] and "exited during start (exit 3)" in res["reason"]


def test_build_failure_stops_early(tmp_path: Path) -> None:
    plan = {"build_cmd": "exit 7", "start_cmd": "true", "health_path": "", "checks": []}
    res = deploy_and_smoke(plan, tmp_path, tmp_path / "deploy.log")
    assert not res["ok"] and res["reason"] == "build failed (exit 7)"
