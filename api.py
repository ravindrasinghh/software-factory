"""Factory web API: read-only JSON over the files the orchestrator writes, plus POST /api/runs to start a run.

Implements ui/API_CONTRACT.md. Run with `uv run python api.py` (default http://127.0.0.1:8600).
Every reader tolerates missing or half-written files: a run that is still being written must never 500.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from orchestrator import gitops

HOME = Path(__file__).resolve().parent
DIST = HOME / "ui" / "dist"

STAGES = ["prepare", "explore", "baseline", "plan", "test", "code", "verify", "review", "docs", "deploy", "publish"]
STAGE_OWNER = {
    "prepare": "Branch + harness install", "explore": "Explorer", "baseline": "Setup + full test suite",
    "plan": "Planner · BA", "test": "Test-writer · QA", "code": "Coder · Dev", "verify": "Quality gate + retries",
    "review": "Reviewer + rollback", "docs": "Docs · Tech writer", "deploy": "Boot app + smoke checks", "publish": "Commits + DoD report",
}
AGENTS = ["explorer", "planner", "test-writer", "coder", "reviewer", "docs"]
ARTIFACTS = ["FEATURE.md", "CODEBASE_MAP.md", "RULES.md", "PLAN.md", "TESTS.md", "DISPUTES.md", "ARBITRATION.md",
             "REVIEW.md", "DOCS.md", "DIFF.patch", "REPORT.md", "PR.md"]
RUN_ARTIFACTS = ["REPORT.md", "STATUS.md"]  # served as "run/<name>" from the run dir

ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
AGENT_END = re.compile(r"ok=(\w+) ([\d.]+)s tools=(\d+) tok_in=(\d+) tok_out=(\d+)")
GATE_MSG = re.compile(
    r"(PASS|FAIL) exit=(-?\d+|None) passed=(\d+) failed=(\d+) errors=(\d+) lint_ok=(True|False|None)")
TRANSCRIPT_RE = re.compile(r"^(\d+)-([a-z]+)-(.+)$")

# SSE tuning (module constants so tests can shrink them).
POLL_INTERVAL = 1.0   # seconds between file polls
PING_INTERVAL = 15.0  # seconds between keep-alive comments
END_DELAY = 30.0      # keep streaming this long after the run stops running


# ---------------------------------------------------------------- file helpers
def runs_dir() -> Path:
    """Resolved per call so FACTORY_RUNS_DIR can change (tests)."""
    return Path(os.environ.get("FACTORY_RUNS_DIR") or HOME / "runs")


def run_path(run_id: str) -> Path:
    """Directory of a valid, existing run, or 404."""
    if not ID_RE.match(run_id) or run_id in (".", ".."):
        raise HTTPException(404, "run not found")
    path = runs_dir() / run_id
    if path.is_symlink() or not (path / "state.json").is_file():
        raise HTTPException(404, "run not found")
    return path


def list_run_dirs() -> list[Path]:
    root = runs_dir()
    if not root.is_dir():
        return []
    dirs = []
    for p in root.iterdir():
        try:
            if p.is_dir() and not p.is_symlink() and ID_RE.match(p.name) and (p / "state.json").is_file():
                dirs.append((p.joinpath("state.json").stat().st_mtime, p))
        except OSError:
            continue
    return [p for _, p in sorted(dirs, key=lambda t: t[0], reverse=True)]


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return None


def load_state(run_dir: Path) -> dict[str, Any]:
    """state.json, or {} if missing / mid-write. The orchestrator writes atomically, so this is rare."""
    try:
        data = json.loads((run_dir / "state.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}


def state_mtime(run_dir: Path) -> float | None:
    try:
        return (run_dir / "state.json").stat().st_mtime
    except OSError:
        return None


def read_event_lines(run_dir: Path) -> list[bytes]:
    """Complete lines of events.jsonl (a trailing partial line is ignored until it is finished)."""
    try:
        data = (run_dir / "events.jsonl").read_bytes()
    except OSError:
        return []
    return data.split(b"\n")[:-1]


def to_event(seq: int, line: bytes) -> dict[str, Any] | None:
    try:
        raw = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    ev: dict[str, Any] = {"seq": seq, "ts": str(raw.get("ts", "")), "kind": str(raw.get("kind", ""))}
    for key in ("stage", "agent", "message", "detail", "tool", "status"):
        if raw.get(key) is not None:
            ev[key] = raw[key] if isinstance(raw[key], str) else str(raw[key])
    return ev


def load_events(run_dir: Path, after: int = -1) -> list[dict[str, Any]]:
    out = []
    for seq, line in enumerate(read_event_lines(run_dir)):
        if seq > after and (ev := to_event(seq, line)) is not None:
            out.append(ev)
    return out


def parse_ts(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- run models (plain dicts, shaped by the contract)
def summarize(run_id: str, s: dict[str, Any]) -> dict[str, Any]:
    """RunSummary from a state dict (tolerates a partial state)."""
    start = parse_ts(s.get("started_at"))
    end = parse_ts(s.get("finished_at")) or datetime.now()
    base, gate = s.get("baseline") or {}, s.get("latest_gate") or {}
    tests_current = gate.get("passed") if gate else base.get("passed")
    tokens = s.get("tokens") or {}
    repo = str(s.get("repo") or "")
    return {
        "run_id": str(s.get("run_id") or run_id),
        "state": s.get("state") or "running",
        "feature": str(s.get("feature") or ""),
        "repo": repo,
        "repo_name": (str(s.get("repo_url")).rstrip("/").split("/")[-1] if s.get("repo_url") else (Path(repo).name if repo else "")),
        "branch": s.get("branch"),
        "model": str(s.get("model") or ""),
        "now": str(s.get("now") or "")[:200],
        "human_interventions": _int(s.get("human_interventions")),
        "pushed_to": s.get("pushed_to"),
        "ticket": ({"key": str(t.get("key", "")), "url": str(t.get("url", "")), "system": str(t.get("system", ""))}
                   if isinstance(t := s.get("ticket"), dict) else None),
        "tickets": [{"key": str(x.get("key", "")), "url": str(x.get("url", "")), "system": str(x.get("system", ""))}
                    for x in (s.get("tickets") or []) if isinstance(x, dict)],
        "started_at": str(s.get("started_at") or ""),
        "finished_at": s.get("finished_at"),
        "elapsed_s": round((end - start).total_seconds(), 1) if start else 0.0,
        "current_stage": s.get("current_stage"),
        "tests_baseline": base.get("passed") if base else None,
        "tests_current": tests_current,
        "fix_attempts": _int(s.get("fix_attempts")),
        "review_verdict": s.get("review_verdict"),
        "tokens_total": _int(tokens.get("input")) + _int(tokens.get("output")),
        "cost": _float(s.get("cost")),
        "agent_calls": _int(s.get("agent_calls")),
    }


def build_stages(s: dict[str, Any]) -> list[dict[str, Any]]:
    stages = s.get("stages") or {}
    out = []
    for key in STAGES:
        st = stages.get(key) or {}
        status = st.get("status") or "pending"
        if key not in stages and s.get("state") != "running":  # run predates this stage
            status, st = "skipped", {"summary": "stage added after this run"}
        seconds = st.get("seconds")
        if status == "running" and (started := parse_ts(st.get("started_at"))):
            seconds = round((datetime.now() - started).total_seconds(), 1)
        out.append({
            "key": key, "owner": STAGE_OWNER[key], "status": status,
            "started_at": st.get("started_at"), "ended_at": st.get("ended_at"),
            "seconds": None if seconds is None else _float(seconds),
            "summary": str(st.get("summary") or ""),
        })
    return out


def build_agents_timeline(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    agents: dict[str, dict[str, Any]] = {}
    timeline: list[dict[str, Any]] = []
    open_items: dict[str, dict[str, Any]] = {}  # agent -> its running timeline item
    for e in events:
        kind, agent = e["kind"], e.get("agent") or "?"
        if kind == "agent_start":
            item = {"agent": agent, "stage": e.get("stage") or "", "start": e["ts"], "end": None,
                    "seconds": None, "ok": None}
            timeline.append(item)
            open_items[agent] = item
        elif kind == "agent_end":
            m = AGENT_END.search(e.get("message") or "")
            ok = m.group(1) == "True" if m else None
            secs = float(m.group(2)) if m else None
            if (item := open_items.pop(agent, None)) is not None:
                item.update(end=e["ts"], seconds=secs, ok=ok)
            if m:
                a = agents.setdefault(agent, {"agent": agent, "calls": 0, "tool_calls": 0, "tokens_in": 0,
                                              "tokens_out": 0, "seconds": 0.0, "failed": 0})
                a["calls"] += 1
                a["seconds"] = round(a["seconds"] + float(m.group(2)), 1)
                a["tool_calls"] += int(m.group(3))
                a["tokens_in"] += int(m.group(4))
                a["tokens_out"] += int(m.group(5))
                a["failed"] += m.group(1) != "True"
    return list(agents.values()), timeline


def build_gates(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    gates = []
    for e in events:
        if e["kind"] != "gate" or not (m := GATE_MSG.search(e.get("message") or "")):
            continue
        gates.append({
            "label": e.get("stage") or "", "ts": e["ts"], "passed_gate": m.group(1) == "PASS",
            "exit_code": _int(m.group(2), -1), "passed": int(m.group(3)), "failed": int(m.group(4)),
            "errors": int(m.group(5)), "lint_ok": {"True": True, "False": False}.get(m.group(6)),
        })
    return gates


def run_detail(run_dir: Path) -> dict[str, Any]:
    s = load_state(run_dir)
    events = load_events(run_dir)
    agents, timeline = build_agents_timeline(events)
    tokens = s.get("tokens") or {}
    commits = [{"sha": str(c.get("sha", "")), "message": str(c.get("message", ""))}
               for c in (s.get("commits") or []) if isinstance(c, dict)]
    return {
        **summarize(run_dir.name, s),
        "stages": build_stages(s),
        "agents": agents,
        "timeline": timeline,
        "gates": build_gates(events),
        "baseline": s.get("baseline"),
        "red": s.get("red"),
        "latest_gate": s.get("latest_gate"),
        "tokens": {k: _int(tokens.get(k)) for k in ("input", "output", "reasoning", "cache_read")},
        "guardrail_reverts": _int(s.get("guardrail_reverts")),
        "commits": commits,
        "test_files": [str(f) for f in (s.get("test_files") or [])],
        "docs_files": [str(f) for f in (s.get("docs_files") or [])],
        "deploy": s.get("deploy") if isinstance(s.get("deploy"), dict) else None,
        "definition_of_done": [{"ok": bool(d.get("ok")), "item": str(d.get("item", ""))}
                               for d in (s.get("definition_of_done") or []) if isinstance(d, dict)],
        "config": s.get("config") if isinstance(s.get("config"), dict) else {},
    }


def artifact_paths(run_dir: Path) -> dict[str, Path]:
    """Allowlisted artifact name -> file path (only names from the contract; never user-built paths)."""
    paths: dict[str, Path] = {}
    repo = load_state(run_dir).get("repo")
    if repo:
        fdir = Path(str(repo)) / ".factory"
        paths.update({name: fdir / name for name in ARTIFACTS})
    paths.update({f"run/{name}": run_dir / name for name in RUN_ARTIFACTS})
    return paths


def parse_transcript(path: Path) -> tuple[str, int, list[dict[str, str]]]:
    """(final text, tokens, tool rows) from an opencode JSON event stream."""
    tools: list[dict[str, str]] = []
    texts: list[str] = []
    tokens = 0
    for line in (read_text(path) or "").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        part = ev.get("part") or {}
        if ev.get("type") == "tool_use":
            state = part.get("state") or {}
            inp = state.get("input") or {}
            target = next((str(inp[k]) for k in ("command", "path", "filePath", "pattern", "id", "url") if k in inp), "")
            try:
                when = datetime.fromtimestamp(_float(ev.get("timestamp")) / 1000).strftime("%H:%M:%S")
            except (OverflowError, OSError, ValueError):
                when = ""
            tools.append({"time": when, "tool": str(part.get("tool") or ""), "target": target[:160],
                          "status": str(state.get("status") or "")})
        elif ev.get("type") == "step_finish":
            t = part.get("tokens") or {}
            tokens += _int(t.get("input")) + _int(t.get("output"))
        elif part.get("type") == "text" and part.get("text"):
            texts.append(str(part["text"]))
    return (texts[-1] if texts else ""), tokens, tools


# ---------------------------------------------------------------- SSE
def sse(data: Any, event: str | None = None) -> str:
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data)}\n\n"


async def stream_run(request: Request, run_dir: Path, after: int) -> AsyncIterator[str]:
    """Push new events, state changes and pings until END_DELAY after the run stops running."""
    loop = asyncio.get_running_loop()
    last_seq, last_mtime = after, None
    last_ping = stopped_at = None
    while True:
        if await request.is_disconnected():
            return
        now = loop.time()
        mtime = state_mtime(run_dir)
        state = load_state(run_dir) if mtime != last_mtime else None
        if state is not None:
            last_mtime = mtime
            if state:
                yield sse(summarize(run_dir.name, state), "state")
        lines = read_event_lines(run_dir)
        for seq in range(last_seq + 1, len(lines)):
            if (ev := to_event(seq, lines[seq])) is not None:
                yield sse(ev)
        last_seq = max(last_seq, len(lines) - 1)
        if last_ping is None or now - last_ping >= PING_INTERVAL:
            last_ping = now
            yield ": ping\n\n"
        if (load_state(run_dir).get("state") or "running") != "running":
            stopped_at = stopped_at if stopped_at is not None else now
            if now - stopped_at >= END_DELAY:
                return
        else:
            stopped_at = None
        await asyncio.sleep(POLL_INTERVAL)


# ---------------------------------------------------------------- app
class NewRun(BaseModel):
    repo: str              # a GitHub repo (https://github.com/owner/repo.git or owner/repo) or a local path
    feature: str = ""      # the prompt / problem statement
    ticket: str = ""       # optional existing Jira key, e.g. KAN-7: the factory reads the feature from it
    create_issue: bool = False  # open a GitHub issue that tracks the run
    create_jira: bool = False   # open a Jira ticket that tracks the run


class SPAStaticFiles(StaticFiles):
    """Static files that fall back to index.html for unknown non-API paths (client-side routing)."""

    async def get_response(self, path: str, scope: Any):  # type: ignore[override]
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path == "api" or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


def create_app(dist: Path = DIST) -> FastAPI:
    app = FastAPI(title="Software Factory API", version="1")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/runs")
    def runs() -> list[dict[str, Any]]:
        return [summarize(p.name, s) for p in list_run_dirs() if (s := load_state(p))]

    @app.post("/api/runs", status_code=201)
    def start_run(body: NewRun) -> dict[str, str]:
        raw = body.repo.strip()
        github = None
        if raw and not raw.startswith(("/", "~", ".")):
            try:  # a GitHub repo: the factory clones it (token from .env) and pushes to main
                github = gitops.github_url(raw).removesuffix(".git").removeprefix("https://github.com/")
            except ValueError:
                raise HTTPException(400, "repo must be a GitHub URL, owner/repo, or a local path") from None
        repo = Path(raw).expanduser()
        if github is None and (not raw or not repo.is_dir()):
            raise HTTPException(400, "repo is not a directory")
        ticket = body.ticket.strip().upper()
        if ticket and not re.fullmatch(r"[A-Z][A-Z0-9_]+-\d+", ticket):
            raise HTTPException(400, "ticket must look like KAN-7")
        if not ticket and not body.feature.strip():
            raise HTTPException(400, "feature is empty")
        root = runs_dir()
        root.mkdir(parents=True, exist_ok=True)
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        cmd = (["caffeinate", "-i"] if shutil.which("caffeinate") else []) + [
            sys.executable, "-m", "orchestrator.factory",
            *(["--github", github] if github else ["--repo", str(repo.resolve())]),
            *(["--ticket", ticket] if ticket else ["--feature", body.feature.strip()]),
            *(["--create-issue"] if body.create_issue and github else []),
            *(["--create-jira"] if body.create_jira else []), "--run-id", run_id]
        with open(root / f"{run_id}.console.log", "w") as log:
            subprocess.Popen(cmd, cwd=HOME, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True, env=dict(os.environ))
        return {"run_id": run_id}

    @app.get("/api/runs/{run_id}")
    def detail(run_id: str) -> dict[str, Any]:
        return run_detail(run_path(run_id))

    @app.get("/api/runs/{run_id}/events")
    def events(run_id: str, after: int = -1, limit: int = Query(500, ge=1, le=5000)) -> dict[str, Any]:
        evs = load_events(run_path(run_id), after)[:limit]
        return {"events": evs, "next": evs[-1]["seq"] if evs else after}

    @app.get("/api/runs/{run_id}/stream")
    async def stream(request: Request, run_id: str, after: int = -1) -> StreamingResponse:
        return StreamingResponse(
            stream_run(request, run_path(run_id), after), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/runs/{run_id}/artifacts")
    def artifacts(run_id: str) -> list[dict[str, Any]]:
        out = []
        for name, path in artifact_paths(run_path(run_id)).items():
            try:
                if path.is_file():
                    out.append({"name": name, "size": path.stat().st_size})
            except OSError:
                continue
        return out

    @app.get("/api/runs/{run_id}/artifacts/{name:path}")
    def artifact(run_id: str, name: str) -> PlainTextResponse:
        path = artifact_paths(run_path(run_id)).get(name)
        text = read_text(path) if path is not None and path.is_file() else None
        if text is None:
            raise HTTPException(404, "artifact not found")
        return PlainTextResponse(text, media_type="text/plain; charset=utf-8")

    @app.get("/api/runs/{run_id}/status-reports")
    def status_reports(run_id: str) -> list[dict[str, str]]:
        files = []
        for p in (run_path(run_id) / "status_reports").glob("*.md"):
            try:
                files.append((p.stat().st_mtime, p.name, p))
            except OSError:
                continue
        files.sort(key=lambda t: (t[0], t[1]), reverse=True)
        return [{"name": p.stem, "content": text} for _, _, p in files if (text := read_text(p)) is not None]

    @app.get("/api/runs/{run_id}/transcripts")
    def transcripts(run_id: str) -> list[dict[str, Any]]:
        out = []
        for p in sorted((run_path(run_id) / "agents").glob("*.jsonl")):
            if m := TRANSCRIPT_RE.match(p.stem):
                out.append({"id": p.stem, "n": int(m.group(1)), "stage": m.group(2), "agent": m.group(3)})
        return out

    @app.get("/api/runs/{run_id}/transcripts/{tid}")
    def transcript(run_id: str, tid: str) -> dict[str, Any]:
        agents_dir = run_path(run_id) / "agents"
        raw = agents_dir / f"{tid}.jsonl"
        if not ID_RE.match(tid) or tid in (".", "..") or not raw.is_file():
            raise HTTPException(404, "transcript not found")
        final_text, tokens, tools = parse_transcript(raw)
        prompt = read_text(agents_dir / f"{tid}.prompt.txt") or ""
        return {"id": tid, "prompt": prompt, "final_text": final_text, "tokens": tokens, "tools": tools}

    if (dist / "index.html").is_file():
        app.mount("/", SPAStaticFiles(directory=dist, html=True), name="ui")
    else:
        @app.get("/")
        def root() -> JSONResponse:
            return JSONResponse({"ok": True, "hint": "UI not built: run `make web` (or `cd ui && npm run build`). "
                                                     "API is under /api, docs at /docs."})

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FACTORY_API_PORT", 8600)))
