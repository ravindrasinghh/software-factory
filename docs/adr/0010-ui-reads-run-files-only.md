# 0010. The UI is a read-only view over run files

Date: 2026-12-11

## Status
Accepted

## Context
A dashboard must never be able to break a run, and must work for runs that crashed or are still being written.

## Decision
The orchestrator writes files (state.json, events.jsonl, transcripts, artifacts). A small FastAPI server
(`api.py`) reads them and serves JSON, live Server-Sent Events and the React UI (`ui/`). The only write is
`POST /api/runs`, which starts a new orchestrator process. The contract is `ui/API_CONTRACT.md`.

## Consequences
- The UI can be restarted or crash without affecting a run.
- An earlier Streamlit dashboard read the same files; it was replaced by the React UI without touching the orchestrator.
