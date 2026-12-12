# Factory web API contract (v1)

Server: `api.py` in the factory root (FastAPI). Default `http://localhost:8600`.
All JSON. All paths under `/api`. The built frontend (`ui/dist`) is served at `/` by the same server.
The API is **read-only over the files the orchestrator writes**, except `POST /api/runs`, which starts a run.
Runs directory: `runs/` in the factory root, overridable with env `FACTORY_RUNS_DIR` (tests use this).
A run directory is `runs/<run_id>/` containing `state.json`; symlinks (e.g. `runs/latest`) are ignored.

## Data sources (written by the orchestrator, do not change their format)
- `runs/<id>/state.json` — run state (see `orchestrator/reporter.py` `Run.create` for keys)
- `runs/<id>/events.jsonl` — one JSON object per line: `{"ts": "2026-12-11T08:24:33", "kind": "...", ...}`
  kinds: stage_start, stage_end, agent_start, agent_end, agent_error, agent_timeout, tool, gate, setup, commit,
  guardrail, rollback, arbitration, warning, error, status_report, resume
  - `agent_end.message` = `"ok=True 122.3s tools=31 tok_in=35299 tok_out=4647"`
  - `gate.stage` = gate label (`baseline`, `red`, `verify-0`, `verify-1`, `review-fix`),
    `gate.message` = `"PASS exit=0 passed=354 failed=0 errors=0 lint_ok=True"` (or `FAIL ...`)
- `runs/<id>/agents/NN-<stage>-<agent>.jsonl` (opencode JSON events), `.prompt.txt`, `.stderr.log`
- `runs/<id>/status_reports/*.md`, `runs/<id>/REPORT.md`, `runs/<id>/STATUS.md`
- `<state.repo>/.factory/*.md` and `DIFF.patch` — artifacts

## Constants
```
STAGES = ["prepare","explore","baseline","plan","test","code","verify","review","docs","deploy","publish"]
STAGE_OWNER = {prepare:"Branch + harness install", explore:"Explorer", baseline:"Setup + full test suite",
  plan:"Planner · BA", test:"Test-writer · QA", code:"Coder · Dev", verify:"Quality gate + retries",
  review:"Reviewer + rollback", docs:"Docs · Tech writer", deploy:"Boot app + smoke checks", publish:"Commits + DoD report"}
AGENTS = ["explorer","planner","test-writer","coder","reviewer","docs"]
ARTIFACTS = ["FEATURE.md","CODEBASE_MAP.md","RULES.md","PLAN.md","TESTS.md","DISPUTES.md","ARBITRATION.md",
             "REVIEW.md","DOCS.md","DIFF.patch","REPORT.md","PR.md"]
```

## Types
```ts
type StageStatus = "pending" | "running" | "done" | "failed" | "skipped";
type RunState = "running" | "succeeded" | "incomplete" | "failed" | "paused";  // paused = every model hit its quota; resumable
interface GateResult { label: string; ts: string; passed_gate: boolean; exit_code: number;
  passed: number; failed: number; errors: number; lint_ok: boolean | null; }
interface RunSummary {
  run_id: string; state: RunState; feature: string; repo: string; repo_name: string;
  branch: string | null; model: string; started_at: string; finished_at: string | null;
  elapsed_s: number; current_stage: string | null;
  tests_baseline: number | null; tests_current: number | null;   // latest_gate.passed, else baseline.passed
  fix_attempts: number; review_verdict: string | null;            // "APPROVE" | "CHANGES_REQUESTED" | "NONE" | null
  tokens_total: number; cost: number; agent_calls: number;
  ticket: { key: string; url: string; system: string } | null;   // set when built from a Jira ticket or GitHub issue
  now: string;                     // one line: what the factory is doing right now
  human_interventions: number; pushed_to: string | null;
}
interface Stage { key: string; owner: string; status: StageStatus; started_at: string | null;
  ended_at: string | null; seconds: number | null;  // for a running stage: seconds so far
  summary: string; }
interface AgentStat { agent: string; calls: number; tool_calls: number; tokens_in: number; tokens_out: number;
  seconds: number; failed: number; }
interface TimelineItem { agent: string; stage: string; start: string; end: string | null;  // null while running
  seconds: number | null; ok: boolean | null; }
interface RunDetail extends RunSummary {
  stages: Stage[];                 // always 11, in STAGES order (runs created before "docs" show it pending)
  agents: AgentStat[];             // only agents that ran, in first-seen order
  timeline: TimelineItem[];        // agent_start/agent_end pairs in order
  gates: GateResult[];             // from gate events, in order
  baseline: object | null; red: object | null; latest_gate: object | null;   // raw from state.json
  tokens: { input: number; output: number; reasoning: number; cache_read: number };
  guardrail_reverts: number; commits: { sha: string; message: string }[];
  test_files: string[]; config: Record<string, unknown>;
  deploy: { ok: boolean | null; reason: string; url?: string | null; health_path?: string | null; seconds?: number;
            checks?: { method: string; path: string; expect: number[]; status: number | null; ok: boolean }[] } | null;
  docs_files: string[];            // doc files the docs agent committed
  definition_of_done: { ok: boolean; item: string }[];  // computed at publish from run data; [] before
}
interface Event { seq: number; ts: string; kind: string; stage?: string; agent?: string;
  message?: string; detail?: string; tool?: string; status?: string; }  // seq = 0-based line index
```

## Endpoints
| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{"ok": true}` |
| GET | `/api/runs` | `RunSummary[]`, newest first (by state.json mtime) |
| GET | `/api/runs/{run_id}` | `RunDetail` (404 if unknown) |
| GET | `/api/runs/{run_id}/events?after=-1&limit=500` | `{"events": Event[], "next": number}` events with `seq > after`; `next` = last seq returned (or `after` if none) |
| GET | `/api/runs/{run_id}/stream?after=-1` | `text/event-stream`. Sends each new event as `data: <Event JSON>\n\n` (event name `message`), polling the file every 1 s; sends `event: state\ndata: <RunSummary JSON>\n\n` whenever state.json changes; a `: ping` comment every 15 s. Ends 30 s after the run is no longer `running`. |
| GET | `/api/runs/{run_id}/artifacts` | `[{"name": str, "size": int}]` for ARTIFACTS that exist in `<repo>/.factory/`, plus `"run/REPORT.md"`, `"run/STATUS.md"` from the run dir if present |
| GET | `/api/runs/{run_id}/artifacts/{name}` | `text/plain; charset=utf-8`. `name` must be in the list above (no path traversal); 404 otherwise |
| GET | `/api/runs/{run_id}/status-reports` | `[{"name": str, "content": str}]` newest first |
| GET | `/api/runs/{run_id}/transcripts` | `[{"id": "05-review-reviewer", "n": 5, "stage": "review", "agent": "reviewer"}]` |
| GET | `/api/runs/{run_id}/transcripts/{id}` | `{"id", "prompt": str, "final_text": str, "tokens": int, "tools": [{"time": "HH:MM:SS", "tool": str, "target": str, "status": str}]}` |
| POST | `/api/runs` body `{"repo": str, "feature"?: str, "ticket"?: str}` | `201 {"run_id": str}`. 400 if repo is not a directory, or neither a feature nor a valid ticket key (`KAN-7`) is given. With `ticket`, spawns `--ticket KEY` instead of `--feature`. Spawns `python -m orchestrator.factory --repo R --feature F --run-id ID` (prefixed with `caffeinate -i` when available), cwd = factory root, detached, stdout/stderr to `runs/<id>.console.log`. run_id = `YYYYMMDD-HHMMSS`. |

`run_id` and transcript `id` must match `^[A-Za-z0-9._-]+$`; anything else → 404.
Dev CORS: allow `http://localhost:5173`.
