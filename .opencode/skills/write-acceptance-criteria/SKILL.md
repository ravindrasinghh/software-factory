---
name: Write acceptance criteria
description: Turn a vague feature request into testable acceptance criteria, edge cases and explicit assumptions
---

1. Restate the request as one sentence of user value. If you cannot, the request is ambiguous: pick the reading most
   consistent with the existing code and record it under "Assumptions". Never ask questions.
2. One criterion = one observable behaviour a test can assert: `- AC3: GET /categories with no products returns 200 and {"items": []}`.
   Use concrete inputs, concrete outputs, concrete status codes and error bodies. No "should work", no "handles errors".
3. Reuse the repo's own vocabulary: the same status codes, error body shape, field names and naming style as the
   neighbouring endpoints or functions (see CODEBASE_MAP.md and RULES.md).
4. Cover, when they apply: empty and missing input, wrong type, boundaries (0, 1, max, max+1), duplicates,
   case and whitespace, unicode, ordering and pagination, auth (401 vs 403), ownership (another user's data looks like 404),
   idempotency, and what must stay unchanged (backwards compatibility).
5. Put every behaviour the request implies but does not state into an AC or EC. Hidden tests check these.
6. Keep a "must not change" AC when existing behaviour is at risk: `- AC9: existing GET /products responses are unchanged`.
7. Keep scope tight. Anything not asked for goes under "Out of scope", not into a criterion.
