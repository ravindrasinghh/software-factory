---
name: Implement feature
description: Plan-driven implementation loop for the developer agent - small steps, run tests early, follow the existing pattern
---

1. Read PLAN.md (ACs, ECs, Design, Tasks) and TESTS.md. Open the files the Design names before editing anything.
2. Find the closest existing feature (same layer, same kind) and copy its structure: where the route, validation,
   service/db call and tests live, how errors are raised, how it is logged. Prefer reuse over new helpers.
3. Work task by task. After each task run only the related tests, then the whole suite before you finish.
4. Smallest change that satisfies the plan: no refactors, no renames, no reformatting of lines you do not need to touch.
5. Multi-service repos: change the service that owns the data. If a contract (URL, field, status code) changes, update
   every caller in the same change and the end-to-end test. Keep backwards compatibility unless PLAN.md says otherwise.
6. Schema or file-format changes: add the migration or upgrade path, keep old data loading, keep seed data working.
7. Update what a user must run or know: the README command list and the docs the repo already keeps in sync with code.
8. Before finishing: run the project's lint and type-check commands from `.factory/config.json`, remove debug prints,
   commented-out code and unused imports, and check that no locked test or unrelated file changed (`git status`).
9. Failing test you believe is wrong? Do not bend the code to it: write the dispute to `.factory/DISPUTES.md`.
