---
name: API testing
description: Test matrix for HTTP endpoints and services - status codes, error bodies, auth, validation, state and cross-service calls
---

For every endpoint in the plan, write tests from this matrix (skip rows that do not apply):

| Case | Assert |
|---|---|
| Happy path | exact status, exact JSON body or the fields that matter, not just "200" |
| Validation | missing field, wrong type, empty string, too long, negative, zero -> the repo's validation status (often 422) AND its error body shape |
| Auth | no token -> 401, bad token -> 401, valid token without permission -> 403 |
| Ownership | user B reading or changing user A's record -> the repo's choice (often 404), and A's data unchanged |
| Not found | unknown id -> 404 with the standard error body |
| State | the call changed what it should (read it back) and nothing else |
| Idempotency | repeating the call: same result, or the documented conflict (409) |
| Boundaries | page=0, page_size=max+1, limit=0, id=0, very long text, unicode |
| Compatibility | an existing endpoint the change could affect still returns the same body |

Rules:
- Use the repo's own test client and fixtures (TestClient, supertest, httpx.AsyncClient). No real network, no sleeps.
- Assert side effects across layers: after a failed write nothing was stored; after a failed multi-step operation
  (checkout, transfer) earlier steps were rolled back.
- Multi-service repos: unit-test each service with a fake of the other one, then add one end-to-end test that wires the
  real apps together. Test a dependency being down (expect 502/503, not a crash).
- Name tests after the criterion id (`test_ac4_...`). One behaviour per test; parametrize tables of inputs.
- Run the new tests first: they must fail because the behaviour is missing, not because of a typo or a bad import.
