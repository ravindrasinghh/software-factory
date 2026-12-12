# 0011. Work arrives as tickets through an adapter; Jira first

Date: 2026-12-11

## Status
Accepted

## Context
Teams track work in Jira. A factory that only takes pasted text sits outside the team's process. We also
considered Paperclip (an orchestrator with its own tickets and agents), but running a second orchestrator on top
of ours duplicates control flow (ADR 0001).

## Decision
A small `TicketAdapter` interface (`ready`, `get`, `comment`, `move`) in `orchestrator/tickets.py`, with Jira Cloud
(REST v3, stdlib only) as the first implementation. `--ticket KAN-7` builds a ticket: its title + description
become the feature request; the ticket moves to In Progress, gets a comment for each key stage, and at the end
gets the Definition of Done and commits and moves to In Review (or Done). `tickets watch` polls
`project = KAN AND labels = factory AND statusCategory = "To Do"`. Tracker errors are logged as warnings and
never fail a run. Credentials live only in `.env`.

## Consequences
- The factory fits the team's existing workflow; progress is visible to non-engineers in Jira.
- GitHub Issues, Linear or Paperclip can be added as further adapters without touching the pipeline.
