# INSTRUCTION.md

How to run the factory, start a job, and follow it through each stage. No prior knowledge needed.

## 1. Install (once)

| Tool | Check | Install |
|---|---|---|
| git | `git --version` | preinstalled on macOS/Linux |
| uv (Python) | `uv --version` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| opencode ≥ 2.5 (agent harness) | `opencode --version` | `curl -fsSL https://opencode.ai/install \| bash` |
| Node.js ≥ 22 + pnpm 10 | `node -v && pnpm -v` | https://nodejs.org, then `npm i -g pnpm@10` |
| Docker or Podman | `docker run --rm postgres:17-alpine postgres --version` | Docker Desktop, or Podman (`podman machine init && podman machine start`) |
| Playwright Chromium | | `npx playwright install chromium` |

```bash
git clone https://github.com/ravindrasinghh/software-factory.git
cd software-factory
make setup                  # Python dependencies
cp .env.example .env        # then fill it in (next step)
```

## 2. Configure `.env` (never commit it)

```bash
# Model: any OpenAI-compatible endpoint (one-line switch)
FACTORY_BASE_URL=https://<endpoint>/v1
FACTORY_MODEL_ID=<model-id>
FACTORY_MODEL=event/<model-id>
FACTORY_API_KEY=<model token>

# Live status screen (optional)
FACTORY_FLOOR_URL=https://<server>/v1/events
FACTORY_FLOOR_TOKEN=<team token>

# GitHub: a token with access to the target repo (or be logged in with `gh auth login`)
GITHUB_TOKEN=<token>
FACTORY_GIT_NAME=Bedrock Factory          # the factory commits under its own name
FACTORY_GIT_EMAIL=bedrock-factory@users.noreply.github.com
```

`make check` prints the opencode version and the model in use.

## 3. Start a job

**From the control room (easiest):** `make web`, open http://localhost:8600, click **+ New run**, paste the GitHub
repository (`https://github.com/owner/repo.git` or `owner/repo`) and the prompt, keep "Open a GitHub issue" / "Open a
Jira ticket" on if you want the run tracked there, and press **Run factory**. The token is read from `.env`.

**From the terminal:** put the problem statement in a file, then:

```bash
make github REPO=owner/private-repo FEATURE_FILE=problem.md
```

**Change requests during the run:** start the issue watcher next to it. Every GitHub issue opened after it starts is
built as its own run, one after another, on top of the updated `main`:

```bash
make issues REPO=owner/private-repo
```

The factory clones the repo into `~/factory-work/<repo>`, works directly on `main`, and pushes after every green
step, so `main` always holds the latest working state. Other ways to start:

```bash
make factory REPO=/path/to/local/repo FEATURE="..."      # local repo, works on a factory/<feature> branch, no push
make jira-run REPO=/path/to/repo TICKET=KAN-7            # from a Jira ticket
make web                                                 # control room UI on http://localhost:8600 (+ New run)
```

If the factory stops (crash, closed laptop, model quota): `make resume RUN=<run_id>`. Finished stages are skipped.

## 4. Follow the job

- **Control room:** `make web`, open http://localhost:8600, select the run. Pipeline, current agent, tests, tokens,
  agent flow, timeline, live feed; tabs for the plan, tests, review, diff, docs, report and every agent transcript.
- **Terminal:** every step is printed as it happens; `make status` prints the latest status report.
- **Files:** `runs/<run_id>/` (state, events, prompts, transcripts, gate logs, status reports).
- **In the repo:** `factory-logs/<run_id>/` and `FACTORY.md`, committed by the factory.
- **Live screen:** a pipeline message at the start, a heartbeat every 60 s and `done` at the end, when
  `FACTORY_FLOOR_*` is set (status working / blocked / done, current step, tests, tokens, human touches).
- **Trackers:** the GitHub issue and Jira ticket get a comment per step; the issue is closed and the ticket moved to
  Done when the run succeeds.
- **The control room at a glance:** the factory progress tile (step x/N, what it is doing now), the assembly line (the
  truck drives to the working station, carries a crate once the tests exist, and reaches the ship at the end), the
  pipeline cards, the agent flow, test gates, Definition of Done and a live activity feed.

## 5. What each stage does

| # | Stage (screen name) | What happens | Look at |
|---|---|---|---|
| 1 | prepare / explore / baseline | clone + install agents; map the codebase and its commands; run the existing tests | `.factory/CODEBASE_MAP.md`, `RULES.md`, `config.json`, `gate-baseline.log` |
| 2 | plan | acceptance criteria, edge cases, design, **assumptions** (decisions on unclear points) | `.factory/PLAN.md` |
| 3 | tests-first | failing tests for every criterion, committed and locked | `.factory/TESTS.md`, `gate-red.log` |
| 4 | implement | the coder writes the feature (backend and frontend) | the diff |
| 5 | verify | install, type check, tests, build, lint; failures go back to the coder (max 4 rounds) | `gate-verify-N.log` |
| 6 | review | a second agent checks the change; one fix round; rollback if it breaks anything | `.factory/REVIEW.md` |
| 7 | docs | CHANGELOG, README, an ADR | `.factory/DOCS.md` |
| 8 | smoke-test | boots the app, checks health and key routes | `deploy.log` |
| 9 | ship | Definition of Done, `FACTORY.md`, `factory-logs/`, commit and push to `main`, `done` to the screen | `FACTORY.md` |

## 6. Rules the factory keeps

Only the factory commits (its own git name). Pass/fail is decided by running the project's commands, never by an
agent's word. Existing tests must keep passing. Tokens are never written to the repo or logs. People only watch,
restart, and answer questions.
