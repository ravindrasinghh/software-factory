---
name: add-adr
description: Record a new architecture decision in docs/adr (next number, Context/Decision/Consequences, index row). Use when a change introduces or alters a design decision of the factory.
---

1. List `docs/adr/` and take the next number (zero-padded to 4 digits). Read the ADRs the change touches first;
   if the new decision replaces one, set that ADR's Status to `Superseded by NNNN`.
2. Create `docs/adr/NNNN-short-kebab-title.md` in the existing format:

   ```
   # NNNN. <Decision as a sentence>

   Date: <today, YYYY-MM-DD>

   ## Status
   Accepted

   ## Context
   <the problem and the forces; 2-5 lines>

   ## Decision
   <what we do, concretely, naming the module/file involved>

   ## Consequences
   - <what gets easier / what it costs / what to watch>
   ```
3. Add a row to the table in `docs/adr/README.md`: `| [NNNN](NNNN-title.md) | <decision> |`.
4. If the decision changes who may change what, update `docs/AGENTS.md` too. Commit as `docs: ADR NNNN <title>`.
