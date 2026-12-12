"""Web API tests against a synthetic run (no model calls, no real factory runs)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api

STAGES_STATE = {s: {"status": "pending"} for s in api.STAGES}
STAGES_STATE.update({
    "prepare": {"status": "done", "started_at": "2026-12-11T08:00:00", "ended_at": "2026-12-11T08:00:01",
                "seconds": 1.0, "summary": "branch ok"},
    "explore": {"status": "done", "started_at": "2026-12-11T08:00:01", "ended_at": "2026-12-11T08:02:00",
                "seconds": 119.0, "summary": "map written"},
    "baseline": {"status": "running", "started_at": "2026-12-11T08:02:00"},
})

EVENTS = [
    {"ts": "2026-12-11T08:00:00", "kind": "stage_start", "stage": "prepare"},
    {"ts": "2026-12-11T08:00:01", "kind": "stage_end", "stage": "prepare", "status": "done", "message": "branch ok"},
    {"ts": "2026-12-11T08:00:01", "kind": "stage_start", "stage": "explore"},
    {"ts": "2026-12-11T08:00:01", "kind": "agent_start", "stage": "explore", "agent": "explorer", "message": "model=m"},
    {"ts": "2026-12-11T08:00:05", "kind": "tool", "stage": "explore", "agent": "explorer", "tool": "read",
     "status": "completed", "detail": "read path=x [completed]"},
    {"ts": "2026-12-11T08:02:00", "kind": "agent_end", "stage": "explore", "agent": "explorer",
     "message": "ok=True 119.0s tools=7 tok_in=1000 tok_out=200"},
    {"ts": "2026-12-11T08:02:00", "kind": "stage_end", "stage": "explore", "status": "done", "message": "map written"},
    {"ts": "2026-12-11T08:02:00", "kind": "stage_start", "stage": "baseline"},
    {"ts": "2026-12-11T08:03:00", "kind": "gate", "stage": "baseline",
     "message": "PASS exit=0 passed=354 failed=0 errors=0 lint_ok=True"},
    {"ts": "2026-12-11T08:04:00", "kind": "gate", "stage": "red",
     "message": "FAIL exit=1 passed=354 failed=3 errors=1 lint_ok=None"},
    {"ts": "2026-12-11T08:05:00", "kind": "agent_start", "stage": "plan", "agent": "planner", "message": "model=m"},
]


def _write_run(runs: Path, run_id: str, repo: Path, state: str = "running", events=EVENTS) -> Path:
    d = runs / run_id
    (d / "agents").mkdir(parents=True)
    (d / "status_reports").mkdir()
    st = {
        "run_id": run_id, "feature": "Add parse_size", "repo": str(repo), "model": "m", "branch": "factory/x",
        "state": state, "current_stage": "baseline", "started_at": "2026-12-11T08:00:00",
        "updated_at": "2026-12-11T08:05:00", "finished_at": None if state == "running" else "2026-12-11T08:06:00",
        "stages": STAGES_STATE, "tokens": {"input": 1000, "output": 200, "reasoning": 0, "cache_read": 50},
        "cost": 0.0, "agent_calls": 1, "fix_attempts": 0, "guardrail_reverts": 2, "config": {"language": "python"},
        "baseline": {"passed": 354, "failed": 0}, "red": None, "latest_gate": None, "review_verdict": None,
        "test_files": ["tests/test_x.py"], "commits": [{"sha": "abc123", "message": "feat"}],
    }
    (d / "state.json").write_text(json.dumps(st))
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events) + '{"ts": "partial')
    (d / "agents" / "01-explore-explorer.prompt.txt").write_text("explore the repo")
    (d / "agents" / "01-explore-explorer.jsonl").write_text("\n".join(json.dumps(e) for e in [
        {"type": "text", "timestamp": 1796958287180, "part": {"type": "text", "text": "starting"}},
        {"type": "tool_use", "timestamp": 1796958287189,
         "part": {"tool": "read", "state": {"status": "completed", "input": {"filePath": "src/a.py"}}}},
        {"type": "step_finish", "timestamp": 1796958287200,
         "part": {"tokens": {"input": 100, "output": 20}, "cost": 0}},
        {"type": "text", "timestamp": 1796958287300, "part": {"type": "text", "text": "DONE map"}},
    ]) + "\nnot json\n")
    (d / "status_reports" / "080000-start.md").write_text("# start")
    later = d / "status_reports" / "080500-interval.md"
    later.write_text("# interval")
    os.utime(later, (later.stat().st_mtime + 10, later.stat().st_mtime + 10))
    (d / "STATUS.md").write_text("# Factory status")
    return d


@pytest.fixture
def env(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    repo = tmp_path / "repo"
    (repo / ".factory").mkdir(parents=True)
    (repo / ".factory" / "PLAN.md").write_text("# Plan\nstep 1\n")
    _write_run(runs, "run-1", repo)
    done = _write_run(runs, "run-done", repo, state="succeeded", events=EVENTS[:3])
    os.utime(done / "state.json", (1, 1))  # oldest
    try:
        (runs / "latest").symlink_to("run-1")
    except OSError:  # Windows without symlink rights: the "symlinks are ignored" case is simply not set up
        pass
    (runs / "no-state").mkdir()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    return {"runs": runs, "repo": repo, "client": TestClient(api.create_app(tmp_path / "nodist"))}


def test_health_and_root_hint(env):
    c = env["client"]
    assert c.get("/api/health").json() == {"ok": True}
    assert "hint" in c.get("/").json()


def test_list_runs(env):
    runs = env["client"].get("/api/runs").json()
    assert [r["run_id"] for r in runs] == ["run-1", "run-done"]  # symlink and dir without state ignored
    r = runs[0]
    assert r["repo_name"] == "repo" and r["state"] == "running"
    assert r["tests_baseline"] == 354 and r["tests_current"] == 354
    assert r["tokens_total"] == 1200 and r["elapsed_s"] > 0


def test_detail(env):
    d = env["client"].get("/api/runs/run-1").json()
    assert [s["key"] for s in d["stages"]] == api.STAGES
    base = d["stages"][2]
    assert base["status"] == "running" and base["seconds"] > 0
    assert d["stages"][1]["seconds"] == 119.0 and d["stages"][1]["owner"] == "Explorer"
    assert d["agents"] == [{"agent": "explorer", "calls": 1, "tool_calls": 7, "tokens_in": 1000,
                            "tokens_out": 200, "seconds": 119.0, "failed": 0}]
    assert d["timeline"][0] == {"agent": "explorer", "stage": "explore", "start": "2026-12-11T08:00:01",
                                "end": "2026-12-11T08:02:00", "seconds": 119.0, "ok": True}
    assert d["timeline"][1]["agent"] == "planner" and d["timeline"][1]["end"] is None
    g0, g1 = d["gates"]
    assert g0 == {"label": "baseline", "ts": "2026-12-11T08:03:00", "passed_gate": True, "exit_code": 0,
                  "passed": 354, "failed": 0, "errors": 0, "lint_ok": True}
    assert g1["passed_gate"] is False and g1["failed"] == 3 and g1["errors"] == 1 and g1["lint_ok"] is None
    assert d["tokens"]["cache_read"] == 50 and d["guardrail_reverts"] == 2
    assert d["commits"] == [{"sha": "abc123", "message": "feat"}] and d["config"] == {"language": "python"}


@pytest.mark.parametrize("bad", ["nope", "latest", "no-state", "bad%20id", "..", "a%2Fb"])
def test_bad_run_id_404(env, bad):
    assert env["client"].get(f"/api/runs/{bad}").status_code == 404


def test_events_paging(env):
    c = env["client"]
    page = c.get("/api/runs/run-1/events?after=-1&limit=4").json()
    assert [e["seq"] for e in page["events"]] == [0, 1, 2, 3] and page["next"] == 3
    rest = c.get(f"/api/runs/run-1/events?after={page['next']}").json()
    assert rest["events"][0]["seq"] == 4 and rest["events"][0]["tool"] == "read"
    assert rest["next"] == len(EVENTS) - 1  # the trailing partial line is not returned
    empty = c.get(f"/api/runs/run-1/events?after={rest['next']}").json()
    assert empty == {"events": [], "next": rest["next"]}


def test_artifacts(env):
    c = env["client"]
    names = {a["name"]: a["size"] for a in c.get("/api/runs/run-1/artifacts").json()}
    assert names == {"PLAN.md": len("# Plan\nstep 1\n"), "run/STATUS.md": len("# Factory status")}
    r = c.get("/api/runs/run-1/artifacts/PLAN.md")
    assert r.status_code == 200 and r.text.startswith("# Plan") and r.headers["content-type"].startswith("text/plain")
    assert c.get("/api/runs/run-1/artifacts/run/STATUS.md").text == "# Factory status"
    for bad in ["..%2Fstate.json", "../x", "run/state.json", "run%2F..%2Fstate.json", "TESTS.md", "%2Fetc%2Fpasswd"]:
        assert c.get(f"/api/runs/run-1/artifacts/{bad}").status_code == 404, bad


def test_status_reports(env):
    reps = env["client"].get("/api/runs/run-1/status-reports").json()
    assert [r["name"] for r in reps] == ["080500-interval", "080000-start"]
    assert reps[0]["content"] == "# interval"


def test_transcripts(env):
    c = env["client"]
    assert c.get("/api/runs/run-1/transcripts").json() == [
        {"id": "01-explore-explorer", "n": 1, "stage": "explore", "agent": "explorer"}]
    t = c.get("/api/runs/run-1/transcripts/01-explore-explorer").json()
    assert t["prompt"] == "explore the repo" and t["final_text"] == "DONE map" and t["tokens"] == 120
    assert t["tools"][0]["tool"] == "read" and t["tools"][0]["target"] == "src/a.py"
    assert len(t["tools"][0]["time"]) == 8
    assert c.get("/api/runs/run-1/transcripts/nope").status_code == 404
    assert c.get("/api/runs/run-1/transcripts/..%2F..%2Fstate").status_code == 404


def test_post_run(env, monkeypatch):
    calls = []

    class FakePopen:
        def __init__(self, cmd, **kw):
            calls.append((cmd, kw))

    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    c = env["client"]
    assert c.post("/api/runs", json={"repo": "/does/not/exist", "feature": "x"}).status_code == 400
    assert c.post("/api/runs", json={"repo": str(env["repo"]), "feature": "   "}).status_code == 400
    assert c.post("/api/runs", json={"repo": str(env["repo"])}).status_code == 400  # neither feature nor ticket
    assert not calls
    r = c.post("/api/runs", json={"repo": str(env["repo"]), "feature": "Add a thing"})
    assert r.status_code == 201
    run_id = r.json()["run_id"]
    cmd, kw = calls[0]
    assert cmd[:2] == ["caffeinate", "-i"] if api.shutil.which("caffeinate") else cmd[0] == api.sys.executable
    tail = cmd[cmd.index(api.sys.executable):]
    assert tail == [api.sys.executable, "-m", "orchestrator.factory", "--repo", str(env["repo"].resolve()),
                    "--feature", "Add a thing", "--run-id", run_id]
    assert kw["start_new_session"] is True and kw["cwd"] == api.HOME
    assert (env["runs"] / f"{run_id}.console.log").exists()


def test_stream_finished_run(env, monkeypatch):
    monkeypatch.setattr(api, "POLL_INTERVAL", 0.01)
    monkeypatch.setattr(api, "END_DELAY", 0.05)
    with env["client"].stream("GET", "/api/runs/run-done/stream?after=-1") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-cache"
        body = "".join(r.iter_text())
    blocks = [b for b in body.split("\n\n") if b]
    assert blocks[0].startswith("event: state\ndata: ")
    assert json.loads(blocks[0].split("data: ", 1)[1])["state"] == "succeeded"
    data = [json.loads(b[len("data: "):]) for b in blocks if b.startswith("data: ")]
    assert [e["seq"] for e in data] == [0, 1, 2]
    assert ": ping" in blocks


def test_spa_fallback(tmp_path, env):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "app.js").write_text("js")
    c = TestClient(api.create_app(dist))
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/app.js").text == "js"
    assert c.get("/runs/run-1").text == "<html>app</html>"
    assert c.get("/api/health").json() == {"ok": True}
    assert c.get("/api/nope").status_code == 404


def test_post_run_with_ticket_spawns_ticket_mode(env, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    c = env["client"]
    r = c.post("/api/runs", json={"repo": str(env["repo"]), "ticket": "kan-7"})
    assert r.status_code == 201, r.text
    assert "--ticket" in calls[0] and "KAN-7" in calls[0] and "--feature" not in calls[0]
    assert c.post("/api/runs", json={"repo": str(env["repo"]), "ticket": "not a key"}).status_code == 400


def test_post_run_with_github_repo_clones_and_opens_trackers(env, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    c = env["client"]
    r = c.post("/api/runs", json={"repo": "https://github.com/acme/shop.git", "feature": "Add search to tasks",
                                  "create_issue": True, "create_jira": True})
    assert r.status_code == 201, r.text
    cmd = calls[0]
    assert cmd[cmd.index("--github") + 1] == "acme/shop" and "--repo" not in cmd
    assert "--create-issue" in cmd and "--create-jira" in cmd
    assert c.post("/api/runs", json={"repo": "not a repo!", "feature": "x" * 20}).status_code == 400
