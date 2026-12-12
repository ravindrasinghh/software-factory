# Architecture Decision Records

Short records of the factory's main design decisions (format: Context, Decision, Consequences).

| # | Decision |
|---|---|
| [0001](0001-deterministic-orchestrator.md) | A deterministic Python orchestrator drives the agents |
| [0002](0002-opencode-harness-open-models.md) | opencode is the harness; models are open and swappable |
| [0003](0003-tests-first-with-test-lock.md) | Tests are written first, must fail, and are then locked |
| [0004](0004-real-test-run-is-the-judge.md) | A real test run decides pass/fail, compared with a baseline |
| [0005](0005-guardrails-enforced-by-git.md) | Guardrails are enforced by git, not by prompts |
| [0006](0006-qa-arbitration-of-disputed-tests.md) | Disputed tests are arbitrated by QA against the plan |
| [0007](0007-checkpoints-and-time-triggered-status.md) | Every step is checkpointed; status is reported on a timer |
| [0008](0008-bounded-retries-and-rollback.md) | Bounded fix attempts and rollback to the last green commit |
| [0009](0009-docs-agent-and-definition-of-done.md) | A docs agent documents each change; Definition of Done is computed from data |
| [0010](0010-ui-reads-run-files-only.md) | The UI is a read-only view over run files |
| [0011](0011-ticket-adapters-jira-first.md) | Work arrives as tickets through an adapter; Jira first |
| [0012](0012-deploy-and-smoke-test.md) | Every service is booted and smoke-tested before publish |
