# Bedrock Factory

Give it a **GitHub repository and a prompt**. Six AI agents plan, write tests first, code, review, document and
smoke-test the change, then **commit and push to `main` under the factory's own git name**. No human touches the code.
Runs on open-weight models through any OpenAI-compatible endpoint; a deterministic pipeline makes every pass/fail
decision; progress is reported live.

![Bedrock Factory control room](docs/images/bedrock-factory-control-room.png)

## Highlights

- **GitHub on its own:** clones private repos (token from `.env`), works on `main`, pushes after every green step, never force-pushes.
- **Change requests mid-run:** new GitHub issues are picked up and built one after another on top of the updated `main`.
- **Tests first, checked twice:** failing tests before code (then locked), a gate that runs the project's own install, type check, tests, build and lint, and an independent reviewer agent.
- **A trail you can audit:** `FACTORY.md` and `factory-logs/` (every prompt and transcript, credentials redacted) are committed to the repo.
- **Live reporting:** pipeline, a heartbeat every 60 s and `done` to the status screen; optional tracking on a GitHub issue and a Jira ticket.
- **Open models:** one-line switch of endpoint and model, with fallback models on rate limits.

## Quick start

Needs git, [uv](https://docs.astral.sh/uv/), [opencode](https://opencode.ai) ≥ 2.5, Node.js ≥ 22 with pnpm 10, and Docker or Podman.

```bash
git clone https://github.com/ravindrasinghh/software-factory.git && cd software-factory
make setup
cp .env.example .env      # model endpoint + key, GITHUB_TOKEN, optional status-screen token
make web                  # control room on http://localhost:8600
```

Start a job from the control room (**+ New run**: repository URL + prompt) or from the terminal:

```bash
make github REPO=owner/repo FEATURE_FILE=problem.md   # clone, build, push to main
make issues REPO=owner/repo                           # build every new GitHub issue as it arrives
```

Step-by-step guide: [INSTRUCTION.md](INSTRUCTION.md). How it works, how it tests itself, its decisions and where it
got stuck: [FACTORY.md](FACTORY.md).

## How it works

| # | Step | Who | Result |
|---|---|---|---|
| 1 | Explore | Explorer agent | codebase map, rules, commands; baseline test run |
| 2 | Plan | Planner agent | acceptance criteria, edge cases, design, assumptions |
| 3 | Tests first | Test-writer agent | failing tests, committed and locked |
| 4 | Implement | Coder agent | the feature |
| 5 | Verify | quality gate (code) | install, type check, tests, build, lint; fix loop |
| 6 | Review | Reviewer agent | independent check; rollback if a fix breaks the gate |
| 7 | Docs | Docs agent | README, CHANGELOG, ADR |
| 8 | Smoke test | code | boots the app and probes it |
| 9 | Ship | code | Definition of Done, `FACTORY.md`, `factory-logs/`, push to `main`, `done` |

Roles and permissions: [docs/AGENTS.md](docs/AGENTS.md) · design decisions: [docs/adr](docs/adr/README.md).

## Configuration (`.env`)

| Setting | Purpose |
|---|---|
| `FACTORY_BASE_URL`, `FACTORY_MODEL_ID`, `FACTORY_MODEL=event/<id>`, `FACTORY_API_KEY` | any OpenAI-compatible model |
| `FACTORY_FALLBACK_MODELS` | models to switch to on a rate limit |
| `GITHUB_TOKEN`, `FACTORY_GIT_NAME`, `FACTORY_GIT_EMAIL` | clone/push and the factory's commit identity |
| `FACTORY_FLOOR_URL`, `FACTORY_FLOOR_TOKEN` | live status screen |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT` | optional Jira tracking |

`make help` lists every command; `make test` runs the factory's own test suite.

## Contributing with Claude Code

[CLAUDE.md](CLAUDE.md) holds the standards for changing the factory itself (architecture rules, tests, commits,
security). `.claude/` adds a guard hook that blocks edits to `.env*` and `runs/`, force pushes and `--no-verify`
commits, plus two skills: `/verify` (offline tests, UI typecheck and build) and `/add-adr` (record a design decision).

## License

[MIT](LICENSE)
