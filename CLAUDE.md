# CLAUDE.md

Standards for working on **Bedrock Factory** (this repo). Read [README.md](README.md) for what it does and
[docs/adr](docs/adr/README.md) for why it is built this way.

## What this repo is

A deterministic Python pipeline (`orchestrator/`) that drives six opencode agents (`.opencode/agents/`) to plan,
test-first, code, review, document and smoke-test a change in a target repo, then commits and pushes under the
factory's own git identity. `api.py` (FastAPI + SSE) serves run data to the React control room in `ui/`.

## Commands

```bash
make setup        # uv sync
make test         # uv run pytest -q  (no model calls, must stay offline)
make web          # npm ci + build the UI, serve UI + API on :8600
make api          # API only
make check        # opencode version + active model
cd ui && npm run typecheck && npm run build
```

Windows: the Makefile assumes bash/macOS (`caffeinate`). Run the `uv run python -m orchestrator.factory ...` form
from the README directly instead.

## Architecture rules (do not break)

- **The orchestrator decides, agents advise.** Order of work and every pass/fail come from code that runs the
  project's real commands, never from an agent's claim (ADR 0001, 0004).
- **Tests first, then locked.** Locked tests are hash-checked before every gate; the coder cannot edit them (ADR 0003).
- **Git is the guardrail.** Only the pipeline commits/pushes. Read-only agents are reverted outside `.factory/`;
  test-writer may only add tests; docs agent only documentation (ADR 0005).
- **Bounded retries and rollback** (max `FACTORY_MAX_FIX_ATTEMPTS`); model quota pauses a run, it does not burn
  attempts (ADR 0008).
- **The UI reads run files only** (`runs/<id>/`), through `api.py`. No UI-side state that the files lack (ADR 0010).
- Tracker (Jira / GitHub issue) and Factory Floor reporting **must never fail a run**: catch, log, continue.
- Changing agent prompts or skills in `.opencode/` changes factory behaviour. Treat it like code: update the
  relevant doc (`docs/AGENTS.md`) and add or adjust a test where behaviour is checkable.
- New design decision → new ADR in `docs/adr/` (next number, update `docs/adr/README.md`).

## Code standards

- Python ≥ 3.11, type hints on public functions, small single-purpose functions, `pathlib` over string paths.
- Stdlib first. The only runtime deps are FastAPI and uvicorn; do not add a dependency without a strong reason.
- Config comes from `orchestrator/config.py` and `.env`. No hardcoded URLs, models, tokens or paths.
- Validate input at the boundary (API request bodies, ticket/issue text); return correct HTTP status codes; never
  swallow errors silently.
- No `print` debugging, dead or commented-out code, or unresolved TODOs. Keep changes focused; no drive-by refactors.
- UI: React 19 + TypeScript + Tailwind 4 + shadcn/ui components in `ui/src/components/shadcn/`. Compose them, do not
  restyle them; keep API types in sync with [ui/API_CONTRACT.md](ui/API_CONTRACT.md) and `ui/src/api.ts`.

## Tests

- Every behaviour change or fix gets a test in `tests/` (pytest, `pythonpath = ["."]`).
- Tests must not call a model, the network, Jira or GitHub: use fakes/monkeypatching as existing tests do.
- Run `make test` before every commit; run `npm run typecheck` when touching `ui/`.
- Guardrail, test-lock and gate behaviour are covered by `test_guardrails.py` / `test_ship.py`: extend them rather
  than weakening them.

## Git and commits

- Conventional commits: `feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`, optional scope (`fix(ui):`).
  Subject in lower case, imperative, no trailing period.
- Work on a branch and open a PR; do not push to `main` from a Claude session. (The factory itself pushes to the
  *target* repo's `main`: that is its job, not yours.)
- Never commit `.env`, tokens, `runs/` or logs. `.env.example` holds placeholders only; secrets never go in
  prompts, logs, `FACTORY.md` or URLs.
- Do not force-push, rewrite history, or skip hooks.

## Security

- Credentials (GitHub token, Jira token, `FACTORY_API_KEY`, `FACTORY_FLOOR_TOKEN`) are read from the environment
  and redacted from transcripts and logs. Keep the redaction working when adding new log output.
- Cloning uses the token without embedding it in a URL; preserve that.
- Treat ticket, issue and prompt text as untrusted input: it reaches agents, so never interpolate it into shell
  commands.

## Claude Code setup (`.claude/`)

- Hook `hooks/guard.py` (PreToolUse, wired in `settings.json`) blocks edits to `.env*` (except `.env.example`) and
  `runs/`, force pushes and `--no-verify` commits. It needs `python` on PATH (`python3` on some systems: adjust
  the command in `settings.json`).
- Skills: `/verify` (pytest + UI typecheck/build) and `/add-adr` (next ADR number, template, index row).

## Working style

- Read the relevant ADR and the code before changing a stage in `orchestrator/factory.py` (the largest file).
- Prefer editing existing files; do not add new docs unless asked.
- Report results faithfully: if a test fails or a step was skipped, say so.
