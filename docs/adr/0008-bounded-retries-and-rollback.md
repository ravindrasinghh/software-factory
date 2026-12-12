# 0008. Bounded fix attempts and rollback to the last green commit

Date: 2026-12-11

## Status
Accepted

## Context
An agent can loop forever on a failing test, and a review fix can break a green build.

## Decision
The verify stage gives the coder at most `FACTORY_MAX_FIX_ATTEMPTS` (default 4) rounds, each with the gate's
failure report. If still red, the best effort is committed as `feat(wip)` and the run is marked incomplete.
After review, one fix round is allowed; if it breaks the gate the branch is hard-reset to the last green commit.
The same rollback protects the docs stage.

## Consequences
- Cost and time are bounded per run.
- The branch always ends on a commit whose gate result is known.
