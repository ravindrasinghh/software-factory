# 0004. A real test run decides pass/fail, compared with a baseline

Date: 2026-12-11

## Status
Accepted

## Context
LLM self-reports ("all tests pass") are unreliable. Some real repositories are already red before we start.

## Decision
The quality gate runs the repository's own test (and lint) commands and parses the counts (pytest, jest, mocha,
maven). A baseline run happens before any change. The gate passes on exit 0, or, when the baseline was already
red, when failures did not increase and passing tests went up. Lint blocks only if lint was clean at baseline.

## Consequences
- Pass/fail is reproducible and auditable (`runs/<id>/gate-*.log`).
- Pre-existing failures do not block the feature, but regressions do.
