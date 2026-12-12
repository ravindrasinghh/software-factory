# Event-day checklist (Saturday 12 Dec)

## Before 9:00
- [ ] Laptop charged, charger, hotspot as network backup
- [ ] `cd ~/kl/factory && make check` → opencode version + model print
- [ ] Control room starts: `make web` → http://localhost:8600
- [ ] `git pull` / latest factory code committed

## 9:00–10:30 (kickoff → configure, no product code)
- [ ] Clone the event codebase; make sure `git status` is clean
- [ ] Note: language, how they run tests, any CI file, the feature request text
- [ ] Model endpoint from organisers → `.env`:
      `FACTORY_BASE_URL=...`  `FACTORY_MODEL_ID=...`  `FACTORY_API_KEY=...`  `FACTORY_MODEL=event/<MODEL_ID>`
- [ ] Smoke test: `opencode run --standalone -m event/<MODEL_ID> "say hi"` (run inside the codebase after one factory prepare, or test with the practice repo)
- [ ] Company skills pack (if provided) → copy each skill folder into `factory/skills-pack/`
- [ ] Review `.opencode/skills/company-standards/SKILL.md` against the day's standards
- [ ] If the test command is known, set `FACTORY_TEST_CMD` (and `FACTORY_SETUP_CMD`) in `.env`
- [ ] Time triggers announced by organisers → `FACTORY_STATUS_AT=HH:MM,HH:MM`
- [ ] Feature request saved to a file, e.g. `feature.md`

## 10:30 start
- [ ] `make factory REPO=/path/to/codebase FEATURE_FILE=feature.md`
- [ ] Watch the dashboard. Fix ONLY the factory (prompts, config, orchestrator), never the product code.
- [ ] If it crashes: `make resume RUN=<run_id>`

## 1:30 checkpoint
- [ ] Push whatever is green (branch `factory/...`), plus the factory repo

## 3:30 code freeze
- [ ] Final commit + push: product branch AND factory code
- [ ] REPORT.md / PR.md / status_reports ready for judges

## Demo talking points
1. One command, zero human touch; dashboard shows every stage, token and second.
2. Agents = roles with enforced permissions (BA, QA, Dev, Reviewer); orchestrator owns order and decisions.
3. Deterministic gate: real tests, baseline regression check, locked tests, auto-revert guardrails, rollback to last green.
4. Evals: red → green proof, reviewer verdict, coverage of every AC/EC.
5. Production path: same stages as Tekton pipelines on Kubernetes with in-cluster vLLM (piomin/ai-software-factory).
