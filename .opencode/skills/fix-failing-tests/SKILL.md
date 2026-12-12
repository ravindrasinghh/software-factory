---
name: Fix failing tests
description: Root-cause debugging loop for failing tests without weakening them
---

1. Read the FULL failure: assertion, expected vs actual, and the stack trace down to the first frame in project code.
2. Classify it: (a) missing implementation, (b) wrong logic, (c) wrong error type/message, (d) import/wiring error,
   (e) a previously passing test that your change broke (regression).
3. Reproduce with the single failing test only (e.g. `pytest path::test_name -x -q`, `npx jest -t "name"`).
4. Fix the cause in the implementation. Never edit the feature's tests, never special-case test inputs,
   never catch-and-ignore exceptions to make a test pass.
5. For regressions, read the broken test to learn the contract you violated, and keep both behaviours working.
6. Re-run the single test, then the whole suite. Repeat until green.
7. If two attempts at the same failure did not work, step back: re-read PLAN.md and the related code; the design
   assumption may be wrong.
