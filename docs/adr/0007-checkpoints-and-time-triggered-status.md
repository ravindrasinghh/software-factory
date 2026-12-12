# 0007. Every step is checkpointed; status is reported on a timer

Date: 2026-12-11

## Status
Accepted

## Context
Runs take 15-30 minutes on free models; laptops sleep, processes crash, models rate-limit. The brief asks for
status at time triggers.

## Decision
`runs/<id>/state.json` is written atomically after every change and `events.jsonl` records every step.
`--resume <run_id>` skips finished stages. A ticker writes `STATUS.md` snapshots every N minutes and at fixed
clock times (`FACTORY_STATUS_INTERVAL_MIN`, `FACTORY_STATUS_AT`). Runs are started under `caffeinate -i`.

## Consequences
- A crash costs at most one stage.
- The dashboard and API only read these files (ADR 0010).
