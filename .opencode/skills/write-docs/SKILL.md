---
name: Write docs
description: How to document a factory-produced change - CHANGELOG, ADR and README updates that match the repo's style
---

Ground every sentence in the diff. If the diff does not show it, do not document it.

CHANGELOG (Keep a Changelog style unless the repo uses another):
- Entry under `## [Unreleased]`, in `### Added` / `### Changed` / `### Fixed`.
- User-facing wording: what a caller can now do, not how it was implemented. Mention the public name, e.g. `isCron()`.

ADR (one per change, short):
```
# NNNN. <Decision title>
Date: <today>
## Status
Accepted
## Context
<the problem and the forces, 2-4 sentences, from PLAN.md>
## Decision
<what was chosen, concretely: functions, data shapes, validation rules>
## Consequences
<what gets easier, what gets harder, known limits from PLAN.md "Out of scope">
```
Number = highest existing number + 1, zero-padded to 4 digits.

README / API docs:
- Add to the existing list or table of functions/options, in the same order and format as its neighbours.
- One minimal, correct example. Copy names and signatures from the diff, never from memory.

Checklist before finishing:
- [ ] No source, test, config or lock file touched.
- [ ] Every name in the docs exists in the diff.
- [ ] Markdown renders (closed code fences, consistent headings).
- [ ] `.factory/DOCS.md` lists every file changed.
