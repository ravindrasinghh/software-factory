---
name: Write tests
description: How to write strong, codebase-consistent tests that cover acceptance criteria and edge cases
---

1. Copy the local style: same framework, fixtures, factories, assertion helpers, file naming and folder.
2. One focused test per behaviour. Name it after the criterion: `test_ac2_rejects_expired_token`.
3. Arrange / Act / Assert, with explicit expected values. Never assert only "no exception" or "is not None"
   when a concrete value is known.
4. For every public function or endpoint in the plan, cover:
   - happy path with realistic input
   - empty / None / missing fields
   - wrong type or malformed input -> the error type or status code the codebase uses elsewhere
   - boundaries: 0, 1, max, max+1, negative, very long strings, unicode
   - duplicates and idempotency, if state is involved
   - auth / permission failure, if the area has auth
5. Test the error contract precisely: exception class and message fragment, or HTTP status and error body shape.
6. Use parametrised tests for tables of inputs (pytest.mark.parametrize, test.each, @ParameterizedTest).
7. No network, no sleeping, no dependence on test order or wall-clock time; use the project's existing mocks/fixtures.
8. Run the new tests in isolation first, then the whole suite.
