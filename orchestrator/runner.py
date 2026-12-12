"""Runs one opencode agent non-interactively and records tools, tokens, cost and time."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .reporter import Run


@dataclass
class AgentResult:
    agent: str
    ok: bool
    timed_out: bool
    exit_code: int | None
    seconds: float
    text: str
    tool_calls: int
    tokens: dict[str, int] = field(default_factory=dict)
    cost: float = 0.0
    model: str = ""
    quota_exhausted: bool = False  # provider refused: free/usage limit or rate limit (HTTP 429)


QUOTA_MARKERS = ("free-limit", "freeusagelimit", "usage limit", "rate limit", "rate_limit", "quota", "too many requests")


def is_quota_error(ev: dict) -> bool:
    """True when an opencode error event means the model/provider refused for quota or rate-limit reasons."""
    err = ev.get("error") or {}
    if isinstance(err, dict) and err.get("status") == 429:
        return True
    blob = json.dumps(ev).lower()
    return any(m in blob for m in QUOTA_MARKERS)


def _tool_detail(part: dict) -> str:
    inp = (part.get("state") or {}).get("input") or {}
    for key in ("command", "path", "filePath", "pattern", "id", "url"):
        if key in inp:
            return f"{key}={str(inp[key])[:160]}"
    return json.dumps(inp)[:160]


def run_agent(run: Run, settings: Settings, agent: str, task: str, repo: Path, stage: str,
              model: str | None = None) -> AgentResult:
    model = model or settings.model_for(agent)
    cmd = [
        settings.opencode_bin, "run", "--standalone",
        "--agent", agent, "-m", model,
        "--format", "json", "--auto", "--archived",
        "--title", f"factory {run.state['run_id']} {stage}/{agent}",
        task,
    ]
    env = dict(os.environ)
    env["OPENCODE_DISABLE_CLAUDE_CODE"] = "1"  # ignore the developer's personal CLAUDE.md / .claude skills

    n = run.state["agent_calls"] + 1
    raw_path = run.dir / "agents" / f"{n:02d}-{stage}-{agent}.jsonl"
    err_path = run.dir / "agents" / f"{n:02d}-{stage}-{agent}.stderr.log"
    (run.dir / "agents" / f"{n:02d}-{stage}-{agent}.prompt.txt").write_text(task)
    run.event("agent_start", stage=stage, agent=agent, message=f"model={model}")

    t0 = time.time()
    lines: queue.Queue[str | None] = queue.Queue()
    with open(err_path, "w") as err_fh:
        proc = subprocess.Popen(
            cmd, cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err_fh,
            text=True, bufsize=1, env=env,
        )

        def pump() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=pump, daemon=True).start()

        texts: list[str] = []
        tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
        cost, tool_calls, timed_out, quota = 0.0, 0, False, False
        deadline = t0 + settings.agent_timeout
        with open(raw_path, "w") as raw:
            while True:
                if time.time() > deadline:
                    timed_out = True
                    proc.kill()
                    run.event("agent_timeout", stage=stage, agent=agent, message=f"killed after {settings.agent_timeout}s")
                    break
                try:
                    line = lines.get(timeout=1)
                except queue.Empty:
                    continue
                if line is None:
                    break
                raw.write(line)
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                part = ev.get("part") or {}
                etype = ev.get("type")
                if etype == "tool_use":
                    tool_calls += 1
                    status = (part.get("state") or {}).get("status")
                    run.event("tool", stage=stage, agent=agent, tool=part.get("tool"), status=status,
                              detail=f"{part.get('tool')} {_tool_detail(part)} [{status}]")
                elif etype == "step_finish":
                    t = part.get("tokens") or {}
                    tokens["input"] += int(t.get("input") or 0)
                    tokens["output"] += int(t.get("output") or 0)
                    tokens["reasoning"] += int(t.get("reasoning") or 0)
                    tokens["cache_read"] += int((t.get("cache") or {}).get("read") or 0)
                    cost += float(part.get("cost") or 0)
                elif part.get("type") == "text" and part.get("text"):
                    texts.append(part["text"])
                elif etype == "error":
                    quota = quota or is_quota_error(ev)
                    run.event("agent_error", stage=stage, agent=agent, message=json.dumps(ev)[:300])
        try:
            exit_code = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            exit_code = None

    result = AgentResult(
        agent=agent, ok=(exit_code == 0 and not timed_out), timed_out=timed_out, exit_code=exit_code,
        seconds=round(time.time() - t0, 1), text="\n".join(texts).strip(), tool_calls=tool_calls,
        tokens=tokens, cost=cost, model=model, quota_exhausted=quota,
    )
    run.add_usage(tokens, cost, model)
    run.event(
        "agent_end", stage=stage, agent=agent,
        message=f"ok={result.ok} {result.seconds}s tools={tool_calls} tok_in={tokens['input']} tok_out={tokens['output']}",
    )
    return result
