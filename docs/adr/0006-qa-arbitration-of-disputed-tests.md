# 0006. Disputed tests are arbitrated by QA against the plan

Date: 2026-12-11

## Status
Accepted

## Context
In a practice run the test-writer asserted wrong behaviour; the coder special-cased the code to satisfy it and the
bug shipped. Locked tests (ADR 0003) must not become a trap.

## Decision
The coder may not edit tests but may file `.factory/DISPUTES.md`. The reviewer can flag `TESTS_WRONG: yes`.
Either triggers ARBITRATION MODE: the test-writer re-reads PLAN.md (the source of truth) and either CORRECTS the
test (committed and re-locked) or UPHOLDS it. Only test files may change during arbitration; the coder's
uncommitted work is preserved.

## Consequences
- Wrong tests get fixed through a process instead of being gamed.
- PLAN.md must be precise, since it settles disputes.
