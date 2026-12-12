# 0003. Tests are written first, must fail, and are then locked

Date: 2026-12-11

## Status
Accepted

## Context
Tests passing is the main success measure. A coding agent that can edit tests will make them pass by weakening
them. Tests written after the code tend to describe what the code does, not what was asked.

## Decision
The test-writer (QA) writes tests for every acceptance criterion and edge case in PLAN.md before any code exists.
The "red gate" must fail on the new tests. The tests are committed (`test: ...`) and their SHA-256 hashes stored.
Before every gate run the hashes are checked; a modified locked test is restored from the test commit and the
coder is warned.

## Consequences
- The coder can only make the gate green by changing product code.
- A wrong test would block forever, so disputes go to QA arbitration (ADR 0006).
