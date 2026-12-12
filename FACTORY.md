# FACTORY.md

How Bedrock Factory works, how it tests its own work, the decisions behind it, and where it got stuck during the
build. (Every repository the factory changes also gets its own `FACTORY.md` for that run, written by the factory
from the run's data, plus a `factory-logs/` folder with every prompt and transcript.)

## How the factory works

A deterministic Python pipeline drives six AI agents (opencode, open-weight models through an OpenAI-compatible
endpoint). Agents do the work; **code decides pass or fail**.

| # | Step | Who | What happens |
|---|---|---|---|
| 1 | explore | Explorer agent + code | clone the repo (token only in a per-command header), map the codebase, find its install/test/type-check/build/start commands, copy the UI library's packaged agent rules for every agent, run the existing tests (baseline) |
| 2 | plan | Planner agent | acceptance criteria (AC1…), edge cases (EC1…), design, and **assumptions** written down wherever the spec is unclear |
| 3 | tests-first | Test-writer agent | a failing test for every criterion; the "red gate" must fail; tests are committed and hash-locked |
| 4 | implement | Coder agent | writes the feature; cannot change locked tests (it can only file a dispute) |
| 5 | verify | quality gate (code) | the project's own install, type check, tests, build and lint; failures go back to the coder, at most 4 rounds; green → commit and push to `main` |
| 6 | review | Reviewer agent | an independent second check of the diff against the plan and the house standards; one fix round, rolled back if it breaks the gate |
| 7 | docs | Docs agent | README, CHANGELOG, an ADR; documentation files only |
| 8 | smoke-test | code | boots the app on a free port, checks health and key routes, stops it |
| 9 | ship | code | Definition of Done, `FACTORY.md`, `factory-logs/`, commit and push to `main` under the factory's own git name, `done` to the live screen |

Change requests that arrive as GitHub issues during the run are picked up by `make issues` and queued: each one runs
after the current run, starting from the updated `main`. A heartbeat goes to the live status screen every 60 s.

## How it tests its own work

- **Baseline first:** the full existing suite runs before any change; a test that passed then may never fail later.
- **Tests before code:** the red gate proves the new tests really test the feature (they fail without it).
- **Locked tests:** the coder cannot weaken them; hashes are checked before every gate and tampering is reverted.
- **Real commands decide:** pass/fail comes from running the project's own commands, never from an agent's claim.
- **A second agent checks:** the reviewer reads the diff before the final push; QA arbitrates disputed tests
  against the plan.
- **The app must boot:** the smoke test starts it and probes it.
- **Definition of Done** (computed from run data): criteria captured, red then green, no regressions, lint, locked
  tests intact, review approved, docs updated, conventional commits, app boots.

Proven before the event on a private practice repository: a prompt became a GitHub issue and a Jira ticket, the
factory wrote 11 failing tests, made them pass on the first attempt (49 → 64 tests), got an approving review, added
README, CHANGELOG and an ADR, pushed four commits to `main` as "Bedrock Factory", closed the issue and moved the ticket
to Done, in about 10 minutes, with zero human interventions.

## Decisions, and why

| Decision | Why |
|---|---|
| A deterministic pipeline, not a "manager" agent | predictable order of work, bounded cost and time, a trail a judge can follow |
| Pass/fail by running commands | agents' self-reports are unreliable; commands are reproducible |
| Tests first, then locked | stops the coder from making the gate green by weakening tests |
| Guardrails enforced by git, not prompts | agents can bypass edit permissions through the shell; every revert is logged |
| QA arbitration of disputed tests | a wrong locked test must be fixable through a process, not gamed |
| Work on `main`, push after each green step | the submission is the last commit on `main`; it always holds the latest working state |
| One run per repository at a time | two runs on one clone would overwrite each other; later requests queue and build on the updated `main` |
| Clone into a neutral folder, agents use relative paths | models mistyped unusual repo names and long paths and missed files |
| Reporting is best-effort with a 5 s timeout | a failed report must never crash the factory |
| Fallback models and pause/resume | a shared model hits rate limits; the run switches model or pauses instead of burning retries |
| Credentials only in `.env`, redacted from logs | nothing secret may reach the repository or the trail |

Full records: [docs/adr](docs/adr/README.md).

## Where it got stuck, and what we did

| Problem | What happened | Fix |
|---|---|---|
| Free model quota ran out mid-run | every agent call failed in seconds and the fix attempts were wasted | detect quota/rate-limit errors, switch to fallback models, otherwise pause and resume later |
| Live screen rejected reports (HTTP 403) | the endpoint blocked the default Python user agent | send an explicit User-Agent |
| Agents missed files | the model "corrected" an unusual repo name in absolute paths | neutral clone folder, relative paths for every agent |
| A wrong locked test | the coder special-cased code to satisfy it | dispute + QA arbitration against the plan |
| Mac went to sleep mid-run | the reviewer stalled for an hour | runs start under `caffeinate`; the reviewer retries once |
| The control room showed a stale activity line | the line lived only in memory | persisted every few seconds |
| Two requests on one repository | they would overwrite each other's work | queueing per repository |

People only started runs, watched, restarted and answered questions; the factory made every commit on the target
repositories.
