"""Hand-in files committed to the target repo: factory-logs/ (agent prompts, transcripts, events) and FACTORY.md.

Everything copied is scrubbed of anything that looks like a credential before it is written.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from .reporter import STAGES, Run

LOGS_DIR = "factory-logs"
TOKEN_RE = re.compile(r"\b(?:llm|ft|ghp|gho|ghs|ghu|github_pat|sk|sk-or-v1|xox[abp])[_-][A-Za-z0-9_\-]{16,}")
LABELLED_RE = re.compile(
    r"(?i)((?:authorization:\s*(?:bearer|basic)\s+)|(?:(?:api[_-]?key|token|secret|password)\s*[=:]\s*[\"']?))"
    r"[A-Za-z0-9._\-+/=]{8,}")


def redact(text: str) -> str:
    """Remove anything that looks like a credential (known token prefixes, bearer/basic headers, key=value)."""
    text = TOKEN_RE.sub("[REDACTED]", text)
    return LABELLED_RE.sub(lambda m: m.group(1) + "[REDACTED]", text)


def write_factory_logs(run: Run, repo: Path) -> Path:
    """Copy this run's trail into <repo>/factory-logs/<run_id>/ (redacted)."""
    dest = repo / LOGS_DIR / run.state["run_id"]
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "agents").mkdir(parents=True)
    sources: list[tuple[Path, Path]] = []
    for f in sorted((run.dir / "agents").glob("*")):
        if f.suffix in (".txt", ".jsonl", ".log") and f.stat().st_size:
            sources.append((f, dest / "agents" / f.name))
    for name in ("events.jsonl", "REPORT.md", "STATUS.md", "setup.log", "deploy.log"):
        if (run.dir / name).exists():
            sources.append((run.dir / name, dest / name))
    for f in sorted(run.dir.glob("gate-*.log")):
        sources.append((f, dest / "gates" / f.name))
    for f in sorted((run.dir / "status_reports").glob("*.md")):
        sources.append((f, dest / "status_reports" / f.name))
    fdir = repo / ".factory"
    for name in ("FEATURE.md", "CODEBASE_MAP.md", "RULES.md", "PLAN.md", "TESTS.md", "DISPUTES.md",
                 "ARBITRATION.md", "REVIEW.md", "DOCS.md", "QUESTIONS.md", "ANSWERS.md"):
        if (fdir / name).exists():
            sources.append((fdir / name, dest / "artifacts" / name))
    for src, dst in sources:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(redact(src.read_text(errors="replace")))
    (dest / "README.md").write_text(
        f"# Factory logs: run {run.state['run_id']}\n\n"
        "- `agents/NN-<stage>-<agent>.prompt.txt`: the exact prompt given to each agent call\n"
        "- `agents/NN-<stage>-<agent>.jsonl`: the full agent transcript (every tool call, tokens per step)\n"
        "- `events.jsonl`: every stage, gate, guardrail, commit and push, in order\n"
        "- `gates/`: test/typecheck/build/lint output of each quality gate\n"
        "- `artifacts/`: plan, tests, review, docs notes and any questions/answers\n"
        "- `REPORT.md`, `status_reports/`: the run report and the time-triggered status snapshots\n\n"
        "Credentials are redacted.\n")
    return dest


def _section(markdown: str, heading: str) -> str:
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", markdown, re.M | re.S | re.I)
    return m.group(1).strip() if m else ""


def _events(run: Run) -> list[dict[str, Any]]:
    out = []
    path = run.dir / "events.jsonl"
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def factory_md_section(run: Run, repo: Path, title: str, dod: list[tuple[bool, str]]) -> str:
    s = run.state
    plan = (repo / ".factory" / "PLAN.md").read_text() if (repo / ".factory" / "PLAN.md").exists() else ""
    review = (repo / ".factory" / "REVIEW.md").read_text() if (repo / ".factory" / "REVIEW.md").exists() else ""
    arbitration = (repo / ".factory" / "ARBITRATION.md").read_text() \
        if (repo / ".factory" / "ARBITRATION.md").exists() else ""
    events = _events(run)
    base, red, last = s.get("baseline") or {}, s.get("red") or {}, s.get("latest_gate") or {}
    stuck = [e for e in events if e.get("kind") in ("guardrail", "rollback", "paused", "error", "warning",
                                                    "agent_timeout", "model_switch", "arbitration")]
    stages = "\n".join(f"| {n} | {s['stages'].get(n, {}).get('status', '-')} | "
                       f"{(s['stages'].get(n, {}).get('summary') or '').replace('|', '/')[:110]} |" for n in STAGES)
    usage = "\n".join(f"- `{m}`: {u.get('calls', 0)} calls, {u.get('input', 0):,} input + {u.get('output', 0):,} "
                      f"output tokens" + (f", ${u['cost']:.4f}" if u.get("cost") else "")
                      for m, u in (s.get("usage_by_model") or {}).items()) or f"- `{s.get('model')}`"
    decisions = "\n\n".join(x for x in (
        ("**Assumptions (decided on purpose where the spec was unclear):**\n" + _section(plan, "Assumptions"))
        if _section(plan, "Assumptions") else "",
        ("**Out of scope (decided):**\n" + _section(plan, "Out of scope")) if _section(plan, "Out of scope") else "",
        ("**Design:**\n" + _section(plan, "Design")[:1500]) if _section(plan, "Design") else "",
        ("**Questions asked / answered:**\n" + (repo / ".factory" / "ANSWERS.md").read_text()[:1500])
        if (repo / ".factory" / "ANSWERS.md").exists() else "",
        ("**Test disputes arbitrated by QA:**\n" + arbitration[:1200]) if arbitration else "",
    ) if x) or "_No open decisions were recorded._"
    stuck_md = "\n".join(f"- {e.get('ts', '')[11:19]} `{e.get('kind')}` {e.get('stage') or ''}: "
                         f"{redact(str(e.get('message') or ''))[:180]}" for e in stuck[-25:]) or "- Nothing: no retries, reverts or rollbacks were needed."
    smoke = s.get("deploy") or {}
    return f"""
## Run {s['run_id']}: {title}

**Result:** {s.get('state')} · tests {base.get('passed', '?')} → {last.get('passed', '?')} passing, \
{int(last.get('failed', 0)) + int(last.get('errors', 0))} failing · fix attempts {s.get('fix_attempts', 0)} · \
review {s.get('review_verdict')} · human interventions {s.get('human_interventions', 0)} · \
{round(run.elapsed_seconds() / 60, 1)} min

### Stages
| Stage | Status | Summary |
|---|---|---|
{stages}

### How it tested its own work
- **Baseline:** the full existing suite ran before any change ({base.get('passed', '?')} passing, \
{int(base.get('failed', 0)) + int(base.get('errors', 0))} failing): no pre-existing test may break.
- **Tests first:** the test-writer wrote failing tests for every acceptance criterion and edge case before any code \
(red gate: {int(red.get('failed', 0)) + int(red.get('errors', 0))} failing); they were then hash-locked so the coder \
could not weaken them.
- **Quality gate:** the project's own install, type check, tests, build and lint commands, run by code (not an agent) \
after every change; failures went back to the coder (max {s.get('max_fix_attempts', 4)} attempts).
- **Second check:** an independent reviewer agent checked the diff against the plan and the company standards \
(verdict: {s.get('review_verdict')}).
- **App check:** {smoke.get('reason') or 'not run'}.
- **Definition of Done:**
{chr(10).join(f"  - [{'x' if ok else ' '}] {text}" for ok, text in dod)}

### Decisions it made, and why
{decisions}

### Where it got stuck, and what happened
{stuck_md}

### Models and cost
{usage}
- Total: {s['tokens']['input'] + s['tokens']['output']:,} tokens, {s.get('agent_calls', 0)} agent calls.

Full trail: [`factory-logs/{s['run_id']}/`](factory-logs/{s['run_id']}/).
"""


FACTORY_MD_HEADER = """# FACTORY.md

This repository was changed by an autonomous software factory. Only the factory commits (git name below); people
watched, restarted it, and answered its questions.

## How the factory works
A deterministic Python pipeline drives six AI agents running on an open-weight model through an OpenAI-compatible
endpoint: **explore** (map the codebase, find its commands) → **baseline** (run the existing tests) → **plan**
(acceptance criteria, edge cases, design, assumptions) → **tests-first** (failing tests, then locked) →
**implement** → **verify** (quality gate: install, type check, tests, build, lint; bounded fix loop) → **review**
(an independent agent) → **docs** → **smoke-test** (boot the app, check health and key routes in a browser) →
**ship** (commit, push to main, this file and `factory-logs/`). Pass/fail is always decided by code, never by an
agent's claim. Progress is reported to the event's live screen every minute.
"""


def update_factory_md(repo: Path, section: str) -> Path:
    path = repo / "FACTORY.md"
    existing = path.read_text() if path.exists() else FACTORY_MD_HEADER
    path.write_text(existing.rstrip() + "\n" + section)
    return path
