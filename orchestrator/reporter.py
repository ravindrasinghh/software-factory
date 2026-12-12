"""Run state, event log, status files and time-triggered status reports."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

STAGES = ["prepare", "explore", "baseline", "plan", "test", "code", "verify", "review", "docs", "deploy", "publish"]


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


class Run:
    """Everything the factory knows about one run. Persisted to state.json after every change (checkpoint)."""

    def __init__(self, run_dir: Path, state: dict[str, Any]):
        self.dir = run_dir
        self.state = state
        self._lock = threading.RLock()
        (self.dir / "agents").mkdir(parents=True, exist_ok=True)
        (self.dir / "status_reports").mkdir(exist_ok=True)

    # ---------- construction ----------
    @classmethod
    def create(cls, runs_dir: Path, run_id: str, feature: str, repo: Path, model: str) -> "Run":
        state = {
            "run_id": run_id,
            "feature": feature,
            "repo": str(repo),
            "model": model,
            "branch": None,
            "state": "running",
            "current_stage": None,
            "started_at": now_iso(),
            "updated_at": now_iso(),
            "finished_at": None,
            "stages": {s: {"status": "pending"} for s in STAGES},
            "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0},
            "cost": 0.0,
            "agent_calls": 0,
            "fix_attempts": 0,
            "guardrail_reverts": 0,
            "config": {},
            "baseline": None,
            "red": None,
            "latest_gate": None,
            "review_verdict": None,
            "test_files": [],
            "commits": [],
            "last_green_commit": None,
        }
        run = cls(runs_dir / run_id, state)
        run.save()
        cls._point_latest_at(runs_dir, run_id)
        return run

    @staticmethod
    def _point_latest_at(runs_dir: Path, run_id: str) -> None:
        """`runs/latest` is a convenience link for `make status`; a platform that cannot make symlinks skips it."""
        latest = runs_dir / "latest"
        try:
            if latest.is_symlink() or latest.exists():
                latest.unlink()
            latest.symlink_to(run_id)
        except (OSError, NotImplementedError):  # Windows without Developer Mode raises WinError 1314
            pass

    @classmethod
    def load(cls, runs_dir: Path, run_id: str) -> "Run":
        run_dir = runs_dir / run_id
        state = json.loads((run_dir / "state.json").read_text())
        old = state.get("stages", {})  # runs created before a stage existed can still resume
        state["stages"] = {s: old.get(s, {"status": "pending"}) for s in STAGES}
        return cls(run_dir, state)

    # ---------- persistence ----------
    def save(self) -> None:
        with self._lock:
            self.state["updated_at"] = now_iso()
            _atomic_write(self.dir / "state.json", json.dumps(self.state, indent=2))

    def event(self, kind: str, **data: Any) -> None:
        record = {"ts": now_iso(), "kind": kind, **data}
        with self._lock, open(self.dir / "events.jsonl", "a") as fh:
            fh.write(json.dumps(record) + "\n")
        msg = data.get("message") or data.get("detail") or ""
        who = data.get("agent") or data.get("stage") or ""
        now_text = {  # one line for the big screen: what the factory is doing right now
            "agent_start": f"{who} agent started",
            "tool": f"{who}: {str(msg)[:150]}",
            "stage_start": f"stage {who} started",
            "gate": f"quality gate {who}: {str(msg)[:120]}",
            "commit": f"committed {str(msg)[:120]}",
            "smoke": f"smoke check {str(msg)[:120]}",
            "arbitration": f"QA arbitration: {str(msg)[:120]}",
        }.get(kind)
        if now_text:
            self.state["now"] = now_text[:200]
            self.state["agent_running"] = kind in ("agent_start", "tool")
            if time.time() - getattr(self, "_now_saved", 0) > 5:  # let the UI (another process) see it, cheaply
                self._now_saved = time.time()
                self.save()
        print(f"[{record['ts'][11:]}] {kind:<14} {who:<12} {str(msg)[:140]}", flush=True)

    # ---------- stage bookkeeping ----------
    def stage_start(self, name: str) -> None:
        with self._lock:
            self.state["current_stage"] = name
            self.state["stages"][name] = {"status": "running", "started_at": now_iso(), "t0": time.time()}
            self.save()
        self.event("stage_start", stage=name)

    def stage_end(self, name: str, status: str, summary: str = "") -> None:
        with self._lock:
            st = self.state["stages"][name]
            st["status"] = status
            st["ended_at"] = now_iso()
            st["seconds"] = round(time.time() - st.pop("t0", time.time()), 1)
            st["summary"] = summary
            self.save()
        self.event("stage_end", stage=name, status=status, message=summary)

    def add_usage(self, tokens: dict[str, int], cost: float, model: str = "") -> None:
        with self._lock:
            for k, v in tokens.items():
                self.state["tokens"][k] = self.state["tokens"].get(k, 0) + v
            if model:  # running totals per model, for the Factory Floor usage block
                per = self.state.setdefault("usage_by_model", {}).setdefault(
                    model, {"input": 0, "output": 0, "cache_read": 0, "cost": 0.0, "calls": 0})
                for k in ("input", "output", "cache_read"):
                    per[k] += int(tokens.get(k, 0))
                per["cost"] = round(per["cost"] + cost, 6)
                per["calls"] += 1
            self.state["agent_running"] = False
            self.state["cost"] = round(self.state["cost"] + cost, 6)
            self.state["agent_calls"] += 1
            self.save()

    def elapsed_seconds(self) -> float:
        start = datetime.fromisoformat(self.state["started_at"])
        end = datetime.fromisoformat(self.state["finished_at"]) if self.state.get("finished_at") else datetime.now()
        return (end - start).total_seconds()

    # ---------- human-readable reports ----------
    def render_status(self, title: str = "Factory status") -> str:
        s = self.state
        icons = {"done": "✅", "running": "🔄", "failed": "❌", "pending": "⏳", "skipped": "⏭️", "partial": "⚠️"}
        lines = [
            f"# {title}",
            "",
            f"- **Run:** `{s['run_id']}`  **State:** {s['state']}  **Current stage:** {s['current_stage']}",
            f"- **Feature:** {s['feature'][:300]}",
            f"- **Repo / branch:** `{s['repo']}` / `{s['branch']}`",
            f"- **Model:** `{s['model']}`",
            f"- **Elapsed:** {int(self.elapsed_seconds() // 60)}m {int(self.elapsed_seconds() % 60)}s"
            f"   **Agent calls:** {s['agent_calls']}   **Fix attempts:** {s['fix_attempts']}"
            f"   **Guardrail reverts:** {s['guardrail_reverts']}",
            f"- **Tokens:** in {s['tokens']['input']:,} / out {s['tokens']['output']:,}"
            f" / cache-read {s['tokens'].get('cache_read', 0):,}   **Cost:** ${s['cost']:.4f}",
            "",
            "| Stage | Status | Time | Summary |",
            "|---|---|---|---|",
        ]
        for name in STAGES:
            st = s["stages"][name]
            secs = st.get("seconds")
            lines.append(
                f"| {name} | {icons.get(st['status'], '')} {st['status']} | "
                f"{'' if secs is None else f'{secs:.0f}s'} | {st.get('summary', '')[:120]} |"
            )
        for label, key in (("Baseline tests", "baseline"), ("After tests written (red)", "red"), ("Latest gate", "latest_gate")):
            g = s.get(key)
            if g:
                lines.append("")
                lines.append(
                    f"**{label}:** exit={g['exit_code']} passed={g['passed']} failed={g['failed']} "
                    f"errors={g['errors']} lint_ok={g.get('lint_ok')} → {'PASS' if g.get('gate_passed') else 'FAIL'}"
                )
        if s.get("review_verdict"):
            lines += ["", f"**Review verdict:** {s['review_verdict']}"]
        if s.get("commits"):
            lines += ["", "**Commits:**"] + [f"- `{c['sha'][:8]}` {c['message']}" for c in s["commits"]]
        return "\n".join(lines) + "\n"

    def write_status_md(self, repo: Path | None = None) -> None:
        text = self.render_status()
        _atomic_write(self.dir / "STATUS.md", text)
        if repo and (repo / ".factory").exists():
            _atomic_write(repo / ".factory" / "STATUS.md", text)

    def snapshot_status(self, reason: str) -> Path:
        stamp = datetime.now().strftime("%H%M%S")
        path = self.dir / "status_reports" / f"{stamp}-{reason}.md"
        path.write_text(self.render_status(f"Status report ({reason}) at {now_iso()}"))
        self.event("status_report", message=f"{reason} -> {path.name}")
        return path


class StatusTicker(threading.Thread):
    """Writes a status report every N minutes and at fixed wall-clock times (HH:MM) - the 'time triggers'."""

    def __init__(self, run: Run, repo: Path, interval_min: int, at_times: list[str]):
        super().__init__(daemon=True)
        self.run_ref, self.repo = run, repo
        self.interval = max(1, interval_min) * 60
        self.at_times = set(at_times)
        self._stop = threading.Event()

    def run(self) -> None:  # noqa: D401 - thread entry point
        last_interval = time.time()
        fired: set[str] = set()
        while not self._stop.wait(5):
            self.run_ref.write_status_md(self.repo)
            hhmm = datetime.now().strftime("%H:%M")
            if hhmm in self.at_times and hhmm not in fired:
                fired.add(hhmm)
                self.run_ref.snapshot_status(f"trigger-{hhmm.replace(':', '')}")
            if time.time() - last_interval >= self.interval:
                last_interval = time.time()
                self.run_ref.snapshot_status("interval")

    def stop(self) -> None:
        self._stop.set()
