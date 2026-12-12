# 0001. A deterministic Python orchestrator drives the agents

Date: 2026-12-11

## Status
Accepted

## Context
The factory must take a feature request to merged-quality code with no human touching the code. An agent that
plans its own workflow (agent-led orchestration, e.g. Paperclip or a "manager" LLM) is flexible but
unpredictable: steps get skipped, loops never end, and a judge cannot tell what will happen next.

## Decision
A plain Python state machine (`orchestrator/factory.py`) owns the workflow:
prepare → explore → baseline → plan → test → code → verify → review → docs → publish.
Each stage calls at most one or two agents with a narrow task. Control flow, retries, limits and pass/fail are
code, never an LLM decision.

## Consequences
- Every run follows the same path; the event log shows exactly what happened and why.
- Bounded cost and time: retries and timeouts are constants, not model choices.
- Adding a role means adding a stage function and an agent file (see ADR 0009).
- Less flexible than a free-form agent: unusual tasks still go through the same nine-plus stages.

## Alternatives considered
- Paperclip (Node orchestrator above coding agents): more moving parts, organisation logic lives in prompts.
- One big coding agent with a long prompt: no enforceable process, no independent checks.
