---
name: Secure coding
description: Security checklist for the developer and the reviewer - input, auth, injection, secrets, errors
---

Check each item for every line you add (developer) or every changed hunk (reviewer). A violation is a blocker.

- **Input:** validate at the boundary (schema, type, range, length). Never trust ids, paths, filenames or query strings.
- **Authorization:** every new route checks who is calling AND whether they may touch this record. Another user's
  record must not leak (use the repo's convention, often 404). Admin-only actions check the role on the server.
- **Injection:** SQL only through parameters or the ORM; never build SQL, shell commands or file paths by string
  concatenation. Resolve file paths and confirm they stay inside the intended folder.
- **Secrets:** none in code, tests, docs, logs, error messages or URLs. Read them from configuration.
- **Passwords and tokens:** hash passwords with a salted slow hash from the standard library or the repo's library;
  compare secrets with a constant-time compare; never log or return them.
- **Errors:** fail closed with the repo's error shape; do not leak stack traces, SQL or internal paths to callers.
- **Money and counts:** integers (cents), never floats; check negative and overflow cases; do multi-step changes in one
  transaction so a failure leaves nothing half-done.
- **Dependencies:** do not add one unless PLAN.md says so; never pin to an unknown package name.
