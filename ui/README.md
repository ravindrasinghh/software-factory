# Software Factory — web UI

React 19 + TypeScript + Tailwind CSS v4 single-page app for watching factory runs.
It only talks to the factory web API (`api.py`, port 8600) described in [API_CONTRACT.md](API_CONTRACT.md).

## Run

Node lives in `~/.local/node/bin`:

```bash
export PATH=$HOME/.local/node/bin:$PATH
```

**Development** (hot reload on http://localhost:5173, `/api` proxied to http://localhost:8600):

```bash
make api            # in the factory root, terminal 1
cd ui && npm install && npm run dev   # terminal 2
```

**Production** (from the factory root): `make web` builds `ui/dist` and serves it plus the API on
http://localhost:8600.

Other scripts:

| Command | What it does |
|---|---|
| `npm run typecheck` | `tsc --noEmit` (strict) |
| `npm run build` | type-check, then build into `ui/dist` |
| `npm run preview` | serve the built bundle (still needs the API for data) |

## What is on the page

- **Top bar** — run state (icon + word), elapsed timer, `+ New run`.
- **Sidebar** — every run, newest first, refreshed every 5 s. The selected run is in the URL: `#/runs/<id>`.
- **Run view** — feature card, 9-stage pipeline stepper, KPI tiles, agent flow diagram (SVG, with the
  coder ⇄ gate fix loop and the arbitration link), agent table, agent swimlane timeline, test gate chart
  (with a table view), live activity feed (SSE on `/stream`, falls back to polling `/events` every 3 s),
  and tabs: Plan, Tests, Review, Diff, Report, Status reports, Transcripts, All runs.
- **New run** — repo path + feature request, `POST /api/runs`, then the new run is selected.

Status is always shown as icon + word (✓ Done, ● Running, ✕ Failed, ○ Waiting). Animations stop when the OS
asks for reduced motion.

## Layout of the code

```
src/
  api.ts                 typed client + contract types/constants
  format.ts              time/number formatting, status looks
  hooks/                 usePoll, useEventStream (SSE + polling fallback), useNow/useHashRun
  components/            TopBar, Sidebar, RunView, FeatureCard, Stepper, Kpis, AgentFlow, AgentTable,
                         Timeline, GateChart, ActivityFeed, RunTabs, NewRunModal, ui (primitives)
  components/tabs/       artifact tabs (Plan/Tests/Review/Diff/Report), status reports, transcripts, all runs
```

Charts and the flow diagram are hand-written SVG; the only runtime dependencies are `react`, `react-dom`,
`react-markdown` and `remark-gfm`.
