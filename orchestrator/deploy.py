"""Deploy + smoke test: build the app, start it on a free local port, wait for health, run smoke checks, stop it.

Process-based (no Docker needed): it uses the project's own start command. A library with no start command is
"not deployable" and the stage is skipped. The result never fails a run; it feeds the Definition of Done.
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .gate import run_cmd

HEALTH_CANDIDATES = ["/health", "/healthz", "/api/health", "/"]


def plan_deploy(cfg: dict[str, Any], repo: Path) -> dict[str, Any] | None:
    """How to run this repo as a service, from the explorer's config or package.json. None = not deployable."""
    start = (cfg.get("start_cmd") or "").strip()
    build = (cfg.get("build_cmd") or "").strip()
    pkg = repo / "package.json"
    if not start and pkg.exists():
        try:
            scripts = json.loads(pkg.read_text()).get("scripts") or {}
        except json.JSONDecodeError:
            scripts = {}
        if "start" in scripts:
            start = "npm start"
            build = build or ("npm run build" if "build" in scripts else "")
    if not start:
        return None
    checks = [c for c in (cfg.get("smoke_checks") or []) if isinstance(c, dict) and str(c.get("path", "")).startswith("/")]
    return {"build_cmd": build, "start_cmd": start, "health_path": (cfg.get("health_path") or "").strip(),
            "checks": checks}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_status(url: str, method: str = "GET", timeout: float = 5) -> int | None:
    req = urllib.request.Request(url, method=method, headers={"Accept": "application/json, text/html"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


def _expected(check: dict[str, Any]) -> list[int]:
    exp = check.get("expect", [200])
    return [int(e) for e in (exp if isinstance(exp, list) else [exp])]


def deploy_and_smoke(plan: dict[str, Any], repo: Path, log_path: Path,
                     build_timeout: int = 600, boot_timeout: int = 90) -> dict[str, Any]:
    """Build, start, health-check and smoke-test the app; always stops it. Returns a JSON-able result."""
    t0 = time.time()
    result: dict[str, Any] = {"ok": False, "url": None, "health_path": None, "checks": [], "reason": ""}
    log = open(log_path, "w")
    try:
        if plan["build_cmd"]:
            build = run_cmd(plan["build_cmd"], repo, build_timeout)
            log.write(f"$ {plan['build_cmd']}\n{build.output}\n")
            if build.exit_code != 0:
                result["reason"] = f"build failed (exit {build.exit_code})"
                return result
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, PORT=str(port), NODE_ENV="production", HOST="127.0.0.1")
        log.write(f"$ PORT={port} {plan['start_cmd']}\n")
        log.flush()
        proc = subprocess.Popen(plan["start_cmd"], shell=True, cwd=repo, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            candidates = [plan["health_path"]] if plan["health_path"] else HEALTH_CANDIDATES
            deadline = time.time() + boot_timeout
            while time.time() < deadline and result["health_path"] is None:
                if proc.poll() is not None:
                    result["reason"] = f"app exited during start (exit {proc.returncode})"
                    return result
                for path in candidates:
                    if http_status(base + path, timeout=2) == 200:
                        result.update(url=base, health_path=path)
                        break
                else:
                    time.sleep(1)
            if result["health_path"] is None:
                result["reason"] = f"no healthy response within {boot_timeout}s on {', '.join(candidates)}"
                return result
            for check in plan["checks"]:
                method = str(check.get("method", "GET")).upper()
                status = http_status(base + check["path"], method=method)
                expect = _expected(check)
                result["checks"].append({"method": method, "path": check["path"], "expect": expect,
                                         "status": status, "ok": status in expect})
            failed = [c for c in result["checks"] if not c["ok"]]
            result["ok"] = not failed
            result["reason"] = (f"{len(failed)} smoke check(s) failed" if failed
                                else f"healthy on {result['health_path']}, {len(result['checks'])} smoke check(s) passed")
            return result
        finally:
            _stop(proc)
    finally:
        result["seconds"] = round(time.time() - t0, 1)
        log.write(f"\n--- result ---\n{json.dumps(result, indent=2)}\n")
        log.close()


def _stop(proc: subprocess.Popen) -> None:
    """Stop the app and everything it spawned (npm → node): it runs in its own process group."""
    if proc.poll() is not None:
        return
    if os.name == "nt":  # no process groups or killpg on Windows: taskkill /T takes the whole tree
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except (ProcessLookupError, PermissionError):
        return
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)
