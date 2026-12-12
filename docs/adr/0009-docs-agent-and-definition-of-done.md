# 0009. A docs agent documents each change; Definition of Done is computed from data

Date: 2026-12-11

## Status
Accepted

## Context
Company standards expect a changelog, a design record and up-to-date docs with every change, and a clear
Definition of Done. Asking an LLM "are you done?" is not evidence.

## Decision
A sixth role, the docs agent (technical writer), runs after review: it adds a CHANGELOG entry, an ADR for the
feature's design decision, and README/API docs when the public interface changed. It may edit documentation
files only (others are reverted), its commit must keep the gate green, and it is skipped if the gate is not green.
At publish, the orchestrator computes the Definition of Done from run data: ACs captured, tests red-then-green,
no regressions, lint, locked tests intact, review approved, docs updated, conventional commits. It is written to
REPORT.md, PR.md and shown in the UI.

## Consequences
- Each feature ships with its own ADR and changelog entry, following the target repo's conventions.
- One extra agent call (about 2-3 minutes) per run.
