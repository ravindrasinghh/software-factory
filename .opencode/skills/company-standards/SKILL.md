---
name: Company standards
description: Engineering standards every change must follow - the company UI component library (with its agent rules), the app's existing sign-in, and general code standards
---

These are company standards. The planner designs with them, the coder follows them, the reviewer checks them
(a violation in UI or auth is a **blocker**), and the docs agent documents them.

## 1. UI: the company component library (required)

Every screen in the app uses the company React component library, and new screens must too.
- Its rules for agents ship INSIDE the installed package and the factory copies the essentials into
  `.factory/UI_RULES.md` (loaded for you). READ it fully before writing or changing any screen, and follow it exactly.
  In the package (find it with `ls node_modules/*/*/llms.txt apps/*/node_modules/*/*/llms.txt 2>/dev/null`):
  `llms.txt` (rules + index), `agents/rules.md`, `agents/components/<name>.md` (read the file for EVERY component you
  use), and `llms-full.txt` (very large: grep it, never read it whole).
- Use its components for every new element (buttons, inputs, forms, tables, dialogs, layout). Copy how existing
  screens import and compose them (import paths, providers, form and table patterns).
- Its components **must not be restyled**: no overriding classes, inline styles, wrapper CSS or hardcoded colours on
  them. Use only the props and variants the library documents.
- Do NOT add any other UI kit (MUI, Ant Design, Chakra, Bootstrap, Mantine, raw shadcn/ui) next to it.
- Never guess a component or prop name: check llms.txt / llms-full.txt or existing usage in the repo.

## 2. Authentication: use the app's own sign-in

The app already has its own sign-in (JWT). Reuse it: protect new API routes with the existing auth middleware/hook,
read the user from the existing request context, and call protected endpoints from the web app the same way existing
screens do. Never add a second login system, password store or identity provider. Return 401 for a missing or invalid
token and 403 for a signed-in user without permission, matching existing routes.

## 3. General engineering standards
- Follow the existing stack and patterns (e.g. Fastify routes + Zod schemas, Drizzle queries and migrations, TanStack
  Query hooks, React Router routes). Add a migration for every schema change and keep seed data working.
- Small, single-purpose functions; clear names consistent with the codebase.
- No hardcoded secrets, URLs, credentials or environment-specific values: use configuration.
- Validate input at the boundary (Zod); fail with meaningful errors and correct HTTP status codes; never swallow errors.
- No console.log/print debugging left in code; no dead or commented-out code; no unresolved TODOs.
- Every new behaviour has automated tests (API + UI), including validation, error and unauthorised cases.
- Existing tests, type check and build must keep passing.
- Keep changes focused on the feature; no drive-by refactors.
- Conventional commit messages: feat:, fix:, test:, refactor:, docs:, chore:.
