# 0002. opencode is the agent harness; models are open and swappable

Date: 2026-12-11

## Status
Accepted

## Context
Rules require an open-source harness and the organisers' free open models. Agents need tools (read, edit, shell),
per-agent permissions, reusable skills and a non-interactive JSON mode the orchestrator can parse.

## Decision
Use opencode (`opencode run --format json --auto`). Agents are Markdown files in `.opencode/agents/`, skills in
`.opencode/skills/`. The model is configuration only: `FACTORY_MODEL`, per-agent `FACTORY_MODEL_<AGENT>`, or an
OpenAI-compatible event endpoint via `FACTORY_BASE_URL` + `FACTORY_MODEL_ID`.

## Consequences
- Switching to the event-day model is an `.env` change, no code change.
- Token and cost accounting comes from opencode's `step_finish` events.
- We depend on opencode's permission semantics, so we do not rely on them alone (ADR 0005).
