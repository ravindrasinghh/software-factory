---
name: Code review
description: Checklist for reviewing a factory-produced diff before it ships
---

Go through the diff file by file. For each changed function ask:
- Does it satisfy the AC/EC ids it claims to? Trace one input through it by hand.
- Inputs validated at the boundary? Errors raised with the codebase's own exception types / status codes?
- Any None/null dereference, off-by-one, wrong comparison, mutable default argument, unclosed resource?
- Security: string-built SQL/shell, unescaped output, secrets or tokens in code or logs, overly broad permissions.
- Consistency: same naming, layering, logging and typing as neighbouring code (see RULES.md)?
- Tests: each AC/EC covered with a concrete assertion? Any test skipped, weakened, or special-cased?
- Scope: unrelated edits, reformatting, debug prints, commented-out code, TODOs left behind?
Report only real, specific problems with file:line and a concrete fix. Do not invent issues.
