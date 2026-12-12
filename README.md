# Bedrock Factory

An autonomous software factory: give it a **GitHub repository and a prompt**, and a team of six AI agents plans,
writes tests first, codes, reviews, documents and smoke-tests the change, then **commits and pushes to `main` under its
own git name**, with no human touching the code. The agents run on [opencode](https://opencode.ai) with open-weight
models through any OpenAI-compatible endpoint. A deterministic Python pipeline owns the order of work and every
pass/fail decision; a live control room shows each step, and progress is reported to a live status screen.

![Bedrock Factory control room: a run built end to end, 49 → 64 tests, review approved, Definition of Done 10/10, tracked on a GitHub issue and a Jira ticket](docs/images/control-room.png)

## What it does

| | |
|---|---|
| **Works with GitHub on its own** | clones a private repo (token from `.env`, never in a URL), works on `main`, pushes after every green step with its own git identity, never force-pushes |
| **Reads the problem, picks up new stories** | a prompt or problem file starts a run; `make issues` watches the repo and builds every new GitHub issue as its own run |
| **Tracks its work** | can open a GitHub issue and a Jira ticket for a run, comments on every stage, closes the issue and moves the ticket to Done |
| **Tests first, checks itself** | failing tests before code (then locked), a quality gate that runs the project's own install, type check, tests, build and lint, an independent reviewer agent, and a smoke test that boots the app |
| **Leaves a trail** | `FACTORY.md` (how it worked, how it tested, decisions and why, where it got stuck) and `factory-logs/` (every prompt and transcript, credentials redacted) are committed to the repo |
| **Reports live** | pipeline, a heartbeat every 60 s and `done` to the event's status screen; never crashes on a failed report |
| **Follows the house UI library** | after install it finds the component library's packaged agent rules and hands them to every agent |
| **Runs on open models** | one-line switch to any OpenAI-compatible URL and key, with fallback models when one hits a rate limit |

## Quick start

### 1. Prerequisites (one time)

| Tool | Why | Install (macOS / Linux) |
|---|---|---|
| git | the factory works on its own branch in the target repo | usually preinstalled |
| [uv](https://docs.astral.sh/uv/) | Python 3.12 and dependencies (installs Python itself) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [opencode](https://opencode.ai) ≥ 2.5 | the agent harness | `curl -fsSL https://opencode.ai/install \| bash` |
| [Node.js](https://nodejs.org) ≥ 20 | builds the React control room, and runs JavaScript targets | https://nodejs.org |

### 2. Clone and install

```bash
git clone https://github.com/ravindrasinghh/software-factory.git
cd software-factory
make setup                 # Python dependencies (uv sync)
cp .env.example .env       # defaults use opencode's free models: no API key needed
make check                 # prints the opencode version and the model in use
```

### 3. Open the control room

```bash
make web
```

This builds the React UI and starts the API. Open **http://localhost:8600**.

- **+ New run**: paste the GitHub repository (`https://github.com/owner/repo.git` or `owner/repo`) and the prompt;
  optionally open a tracking GitHub issue and Jira ticket. The token is read from `.env`, never typed in the form.
- The left sidebar lists runs; on a fresh clone it is empty until the first run starts.
- Each run shows, live: a factory progress tile (stage x/N, what it is doing now, tests, tokens, cost, human
  touches, elapsed), the 9-step pipeline, KPIs (tests vs baseline, red → green, fix attempts, review verdict,
  tokens, cost), the agent flow with team roles, an agent timeline, test-gate results, the Definition of Done,
  the smoke test and an activity feed.
- Tabs: Plan, Tests, Review, Diff, Docs, Report, Status reports, Transcripts (every prompt and tool call), All runs.
- The agent flow (one box per role, with its team role above it):

  ![Agent flow](docs/images/agent-flow.png)
- Light and dark theme (moon/sun button). Stop with `Ctrl+C`.

### 4. Run it on a codebase

With `make github` the factory clones the repo into `~/factory-work/<id>/app`, works on `main` and pushes after
every green step. With a local path it creates a `factory/<feature>` branch and never pushes.

```bash
# a GitHub repository (private works): clone, build, push to main
make github REPO=owner/repo FEATURE_FILE=problem.md
# build every new GitHub issue in that repo as its own run (start it next to the main run)
make issues REPO=owner/repo
# a local repository: works on a factory/<feature> branch, no push
make factory REPO=/path/to/repo FEATURE="Add a validator isCron(str) that checks a 5-field cron expression"
# from a Jira ticket
make jira-run REPO=/path/to/repo TICKET=KAN-4
```

`make factory` keeps the Mac awake with `caffeinate`. On Linux run
`uv run python -m orchestrator.factory --repo /path/to/repo --feature "..."`.

### 5. Useful commands

| Command | What it does |
|---|---|
| `make web` | control room on http://localhost:8600 (`make api` = API only) |
| `make resume RUN=<run_id>` | continue a run that crashed, was stopped or paused on model quota |
| `make jira-list` / `make jira-watch REPO=path` | list ready Jira tickets / build them one by one |
| `make status` | print the latest `STATUS.md` |
| `make test` | run the factory's own tests |
| `make help` | list all commands |

Run output lands in `runs/<run_id>/` (git-ignored). In the target repo, see the `factory/<feature>` branch and
its `.factory/REPORT.md` and `.factory/PR.md`.

## How it works

The UI groups the pipeline into 9 steps, one per box in the agent flow:

| # | Step | Who (team role) | What happens |
|---|---|---|---|
| 1 | Explore | Explorer agent (codebase analyst) + code | branch, install agents/skills into the repo; `CODEBASE_MAP.md`, `RULES.md`, `config.json` (setup/test/lint/start commands, smoke checks); baseline run of the full test suite |
| 2 | Plan | Planner agent (business analyst) | `PLAN.md`: title, acceptance criteria (`AC1…`), edge cases (`EC1…`), design, tasks |
| 3 | Test | Test-writer agent (QA engineer) | failing tests for every AC/EC, committed as `test: …`, then hash-locked |
| 4 | Code | Coder agent (developer) | implements the plan; cannot change locked tests |
| 5 | Verify | Quality gate (CI pipeline, code) | runs tests + lint; failures go back to the coder, at most 4 fix attempts; green → `feat: …` |
| 6 | Review | Reviewer agent (tech lead) | `REVIEW.md` verdict against the plan and company standards; one fix round, rollback if it breaks the gate |
| 7 | Docs | Docs agent (tech writer) | CHANGELOG entry, an ADR, README/API docs; documentation files only → `docs: …` |
| 8 | Smoke test | code (DevOps) | builds and boots the app on a free local port, waits for health, runs smoke checks (e.g. protected route → 401), stops it; skipped for libraries |
| 9 | Publish | code (release manager) | Definition of Done, `REPORT.md`, `PR.md`, final status report, Jira update |

Disputed tests: the coder may not edit tests, but can file `DISPUTES.md`; the reviewer can flag `TESTS_WRONG`.
QA then arbitrates against `PLAN.md` and either corrects the test (re-locked) or upholds it.

More detail: who may change what, the RACI and the hand-off files in [docs/AGENTS.md](docs/AGENTS.md);
the design decisions in [docs/adr](docs/adr/README.md).

## Definition of Done (computed, not claimed)

At publish the orchestrator checks, from the run's own data: acceptance criteria captured, tests written first
and failing, full suite green, no regressions vs baseline, lint clean, locked tests intact, review approved,
docs updated, conventional commits, and the app boots and passes its smoke checks. The checklist goes into
`REPORT.md`, `PR.md`, the Jira ticket and the UI.

## Company standards

`.opencode/skills/company-standards` is loaded by the planner, coder, test-writer, reviewer and docs agents:
- **Company UI component library**: new screens use its components, never restyle them; its agent rules
  (`node_modules/*/*/agents/llms.txt`) are found after install and read before any screen is written.
- **Existing sign-in**: new routes reuse the app's own auth; 401/403 on failure; no second login system.
- General standards: config not hardcoded, validation at the boundary, tests for error and unauthorised cases,
  no dead code, conventional commits.

Drop more company skills (folders with a `SKILL.md`) into `skills-pack/`; they are installed into every run.

## Jira tickets (optional)

Put `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` and `JIRA_PROJECT` in `.env` (never commit it). Label a
ticket `factory`, then use `make jira-run`, `make jira-watch` or the Jira field in **+ New run**. The ticket's
title and description become the feature request; it moves to In Progress, gets a comment per key step, and ends
with the Definition of Done and the commits (In Review if the workflow has it, else Done). Tracker errors never
fail a run.

## Guardrails (plain code, not prompts)

- After every read-only agent (explorer, planner, reviewer), anything changed outside `.factory/` is reverted:
  agents can bypass edit permissions through the shell.
- The test-writer may only add tests; the docs agent may only change documentation; anything else is reverted.
- Locked tests are hash-checked before every gate; a modified test is restored and the attempt fails.
- The gate compares with the baseline: pre-existing failures never block, new failures always do.
- Agents may not commit, reset, checkout, stash or push; only the pipeline writes git history.
- When a model hits its quota or rate limit, the factory switches to `FACTORY_FALLBACK_MODELS`; if all are
  exhausted the run pauses (resumable) instead of burning fix attempts.

## Observability

- `runs/<id>/state.json`: checkpoint after every step (`make resume RUN=<id>`)
- `runs/<id>/events.jsonl`: every stage, tool call, gate, guardrail, smoke check and commit
- `runs/<id>/agents/NN-stage-agent.{prompt.txt,jsonl}`: full prompt and transcript of every agent call
- `runs/<id>/status_reports/`: time-triggered reports (`FACTORY_STATUS_AT`, `FACTORY_STATUS_INTERVAL_MIN`)
- Tokens and cost per call from opencode's JSON output; all of it served live by `api.py`

## Configuration

Copy `.env.example` to `.env`:
- Model: `FACTORY_MODEL` (default: a free opencode model), per agent `FACTORY_MODEL_<AGENT>`, fallbacks
  `FACTORY_FALLBACK_MODELS`.
- Any OpenAI-compatible endpoint: `FACTORY_BASE_URL`, `FACTORY_MODEL_ID`, `FACTORY_API_KEY`,
  `FACTORY_MODEL=event/<MODEL_ID>`.
- Command overrides when auto-detection is wrong: `FACTORY_SETUP_CMD`, `FACTORY_TEST_CMD`, `FACTORY_LINT_CMD`.

See `CHECKLIST.md` for the event-day runbook.

## Layout

```
.opencode/agents/      explorer, planner, test-writer, coder, reviewer, docs
.opencode/skills/      explore-codebase, write-tests, fix-failing-tests, code-review, write-docs, company-standards
.opencode/opencode.json  global permissions + instructions
orchestrator/          factory.py (workflow) · runner.py (opencode calls) · gate.py (tests/lint) · gitops.py
                       deploy.py (smoke test) · tickets.py (Jira) · reporter.py (state, events) · config.py
api.py                 web API + live events (SSE); serves the React UI
ui/                    React + TypeScript + Tailwind + shadcn/ui control room
docs/                  AGENTS.md (organisation, RACI) · adr/ (design decisions) · images/
skills-pack/           drop-in company skills
tests/                 the factory's own tests (no model calls)
```
