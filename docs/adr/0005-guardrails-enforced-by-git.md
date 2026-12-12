# 0005. Guardrails are enforced by git, not by prompts

Date: 2026-12-11

## Status
Accepted

## Context
Agents can bypass edit permissions through the shell (`sed -i`, `cat >`). Prompt instructions are advisory.

## Decision
After every read-only agent (explorer, planner, reviewer) the orchestrator reverts any change outside `.factory/`.
After the docs agent, any non-documentation change is reverted. Locked tests are hash-checked (ADR 0003).
The factory's own files are denied via shell rules, and git commit/push/reset are denied to all agents: only the
orchestrator commits, with conventional commit messages.

## Consequences
- A misbehaving agent cannot corrupt the repository or the factory; every revert is logged as a `guardrail` event.
- Guardrail logic is unit-tested (`tests/test_guardrails.py`, `tests/test_docs_stage.py`).
