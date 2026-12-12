---
name: verify
description: Run the repo's checks (offline pytest suite, UI typecheck and build when ui/ changed) and report results faithfully. Use before committing or opening a PR.
---

1. `uv run pytest -q` from the repo root. Tests must not need a model, network, Jira or GitHub; if one does, that
   is a bug in the test.
2. If anything under `ui/` changed (check `git status` / `git diff --stat`): `cd ui && npm run typecheck && npm run build`
   (`npm ci` first only if `node_modules` is missing).
3. Report the exact outcome: counts passed/failed, the first failing test and its message. Do not claim success
   for a step that was skipped or that failed, and do not weaken or delete a test to make it pass.
