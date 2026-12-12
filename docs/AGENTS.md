# Agent organisation

Six AI roles, one deterministic pipeline. Each agent has one job, a narrow set of files it may change, and a
written output that the next stage consumes. Permissions are declared per agent in `.opencode/agents/*.md` and
**enforced by the orchestrator in code** (git reverts, hash locks), because agents can bypass edit rules through
the shell. See [ADR 0005](adr/0005-guardrails-enforced-by-git.md).

```
            ┌──────────────── Orchestrator (Python, no LLM) ────────────────┐
            │ owns order of work · runs every gate · makes every commit     │
            └───┬──────────┬───────────┬──────────┬──────────┬──────────┬───┘
                ▼          ▼           ▼          ▼          ▼          ▼
            Explorer → Planner → Test-writer → Coder ⇄ Gate → Reviewer → Docs → Smoke test → Publish
            (context)   (BA)       (QA)        (Dev)  (code)  (review)  (writer)  (code)
                                    ▲                    │
                                    └── arbitration ─────┘  disputed tests are settled by QA against PLAN.md
```

## Roles and permissions

| Agent | Role | Stage | May change | Must not change | Output | Enforced by |
|---|---|---|---|---|---|---|
| Explorer | Codebase analyst | explore | `.factory/*` | any product file | `CODEBASE_MAP.md`, `RULES.md`, `config.json` | git revert after stage |
| Planner | Business analyst | plan | `.factory/*` | any product file | `PLAN.md` (ACs, ECs, design, tasks) | git revert after stage |
| Test-writer | QA engineer | test, arbitration | test files, fixtures | product code | failing tests, `TESTS.md`, `ARBITRATION.md` | non-test changes reverted; tests hash-locked |
| Coder | Developer | code, verify, review-fix | product code | locked tests, `.factory/`, `.opencode/` | the implementation, `DISPUTES.md` | test-lock restore; gate decides |
| Reviewer | Code reviewer | review | `.factory/REVIEW.md` | any product file | verdict + findings, `TESTS_WRONG` flag | git revert after stage |
| Docs | Technical writer | docs | `*.md`, `*.rst`, `docs/` | code, tests, configs | CHANGELOG entry, ADR, README/API docs, `DOCS.md` | non-doc changes reverted; gate must stay green |
| *Orchestrator* | *Pipeline (code)* | *all* | *git history* | n/a | *commits, gates, REPORT.md, PR.md, Definition of Done* | *it is the enforcer* |

No agent may run `git commit/push/reset/checkout/stash/rebase`, ask questions, or fetch from the web.

## RACI per stage

R = does the work · A = accountable for the outcome (always the orchestrator's check) · C = consulted · I = informed

| Stage | Explorer | Planner | Test-writer | Coder | Reviewer | Docs | Orchestrator |
|---|---|---|---|---|---|---|---|
| explore | R | I | I | I | I | I | A |
| baseline | C | | | | | | R, A |
| plan | C | R | I | I | I | I | A |
| test | | C | R | I | | | A (red gate, lock) |
| code / verify | | C | C (arbitration) | R | | | A (gate) |
| review | | C | C (arbitration) | R (fix round) | R | | A (gate, rollback) |
| docs | | C | | | C | R | A (gate, rollback) |
| smoke test | C (smoke checks) | | | | | | R, A (start, health, smoke) |
| publish | | | | | | | R, A (Definition of Done) |

## Hand-offs (files are the interface)

| From → To | File | Contract |
|---|---|---|
| Explorer → everyone | `CODEBASE_MAP.md`, `RULES.md` | loaded into every agent as instructions |
| Planner → Test-writer, Coder, Reviewer, Docs | `PLAN.md` | `# title`, `- AC1:`, `- EC1:` ids; source of truth for disputes |
| Test-writer → Coder | locked test files, `TESTS.md` | one test per AC/EC id |
| Gate → Coder | failure report | test output tail + lint, fed into the next fix attempt |
| Coder → Test-writer | `DISPUTES.md` | triggers arbitration |
| Reviewer → Coder / Test-writer | `REVIEW.md` | line 1 `VERDICT:`, line 2 `TESTS_WRONG:` |
| Docs → Publish | `DOCS.md` | list of documentation files changed |
