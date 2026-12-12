"""Factory Floor reporting: the live big-screen feed (pipeline at start, a heartbeat every minute, done at the end).

POST {FACTORY_FLOOR_URL} with `Authorization: Bearer {FACTORY_FLOOR_TOKEN}`, JSON body. Reporting is never allowed to
break the factory: every call has a short timeout and every error is swallowed (logged once per failure streak).
Usage numbers are running totals since the run started, per model.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Any

from .reporter import STAGES, Run

# Names shown on the big screen (<= 30 chars, unique), in pipeline order.
FLOOR_NAMES = {
    "prepare": "prepare", "explore": "explore", "baseline": "baseline", "plan": "plan", "test": "tests-first",
    "code": "implement", "verify": "verify", "review": "review", "docs": "docs", "deploy": "smoke-test",
    "publish": "ship",
}
STATUS_MAP = {"running": "working", "paused": "blocked", "failed": "blocked", "incomplete": "blocked",
              "succeeded": "done", "waiting_on_human": "waiting_on_human"}


class FactoryFloor:
    def __init__(self, url: str, token: str, run: Run, timeout: float = 5.0):
        self.url, self.token, self.run, self.timeout = url.strip(), token.strip(), run, timeout
        self._failing = False
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.url and self.token)

    # ---------- transport ----------
    def send(self, event: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        data = json.dumps(event, default=str).encode()
        if len(data) > 30_000:  # server limit is 32 KB
            event = {k: v for k, v in event.items() if k in ("type", "stage", "status", "now", "message")}
            data = json.dumps(event, default=str).encode()
        req = urllib.request.Request(self.url, data=data, method="POST", headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
            "Accept": "application/json", "User-Agent": "software-factory/1.0 (+factory-floor reporter)"})
        try:
            with self._lock, urllib.request.urlopen(req, timeout=self.timeout) as resp:
                ok = 200 <= resp.status < 300
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300].decode(errors="replace")
            ok = False
            self._note_failure(f"HTTP {exc.code} {detail}")
            return ok
        except Exception as exc:  # noqa: BLE001 - a report must never crash the factory
            self._note_failure(f"{type(exc).__name__}: {exc}")
            return False
        if ok and self._failing:
            self._failing = False
            self.run.event("floor", message="Factory Floor reachable again")
        return ok

    def _note_failure(self, why: str) -> None:
        if not self._failing:  # log the first failure of a streak only
            self._failing = True
            try:
                self.run.event("warning", message=f"Factory Floor report failed: {why}")
            except Exception:  # noqa: BLE001
                pass

    # ---------- messages ----------
    def stages(self) -> list[str]:
        return [FLOOR_NAMES.get(s, s)[:30] for s in STAGES]

    def current_stage(self) -> str:
        cur = self.run.state.get("current_stage") or STAGES[0]
        return FLOOR_NAMES.get(cur, cur)[:30]

    def snapshot(self) -> dict[str, Any]:
        s = self.run.state
        gate = s.get("latest_gate") or s.get("red") or s.get("baseline") or {}
        done = sum(1 for st in s["stages"].values() if st.get("status") in ("done", "skipped", "failed"))
        status = s.get("floor_status") or STATUS_MAP.get(s.get("state", "running"), "working")
        if status == "done":
            status = "working"  # "done" is only sent with the done message
        usage = {"llm_calls": s.get("agent_calls", 0), "by_model": [
            {"model": m, "input_tokens": u.get("input", 0), "output_tokens": u.get("output", 0),
             "cache_read_tokens": u.get("cache_read", 0), **({"cost_usd": round(u["cost"], 6)} if u.get("cost") else {})}
            for m, u in (s.get("usage_by_model") or {}).items()]}
        event: dict[str, Any] = {
            "stage": self.current_stage(), "status": status, "now": (s.get("now") or "")[:200],
            "progress": {"done": done, "total": len(STAGES)},
            "agents_active": 1 if s.get("agent_running") else 0,
            "human_interventions": s.get("human_interventions", 0), "usage": usage,
        }
        if gate:
            event["tests"] = {"passed": int(gate.get("passed", 0)),
                              "failed": int(gate.get("failed", 0)) + int(gate.get("errors", 0))}
        if s.get("repo_url"):
            event["links"] = {"repo": s["repo_url"]}
        return event

    def pipeline(self) -> bool:
        return self.send({"type": "pipeline", "stages": self.stages(), **self.snapshot()})

    def heartbeat(self) -> bool:
        return self.send({"type": "heartbeat", **self.snapshot()})

    def stage_change(self) -> bool:
        return self.send({"type": "stage_change", **self.snapshot()})

    def done(self, message: str) -> bool:
        snap = self.snapshot()
        snap.pop("status", None)
        return self.send({"type": "done", "status": "done", "message": message[:200], **snap})


class FloorTicker(threading.Thread):
    """Heartbeat on a timer outside the agent loop, so the tile stays alive while an agent is busy."""

    def __init__(self, floor: FactoryFloor, interval: float = 60.0):
        super().__init__(daemon=True, name="factory-floor")
        self.floor, self.interval = floor, interval
        self._stop = threading.Event()

    def run(self) -> None:  # noqa: D401 - thread entry point
        while not self._stop.wait(self.interval):
            self.floor.heartbeat()

    def stop(self) -> None:
        self._stop.set()
