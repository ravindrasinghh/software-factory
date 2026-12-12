// Typed client for the factory web API. Mirrors ui/API_CONTRACT.md exactly.

export const STAGES = ["prepare", "explore", "baseline", "plan", "test", "code", "verify", "review", "docs", "deploy", "publish"] as const;
export type StageKey = (typeof STAGES)[number];

export const STAGE_OWNER: Record<StageKey, string> = {
  prepare: "Branch + harness install",
  explore: "Explorer",
  baseline: "Setup + full test suite",
  plan: "Planner · BA",
  test: "Test-writer · QA",
  code: "Coder · Dev",
  verify: "Quality gate + retries",
  review: "Reviewer + rollback",
  docs: "Docs · Tech writer",
  deploy: "Boot app + smoke checks",
  publish: "Commits + DoD report",
};

export const AGENTS = ["explorer", "planner", "test-writer", "coder", "reviewer", "docs"] as const;

export const ARTIFACTS = [
  "FEATURE.md", "CODEBASE_MAP.md", "RULES.md", "PLAN.md", "TESTS.md", "DISPUTES.md", "ARBITRATION.md",
  "REVIEW.md", "DOCS.md", "DIFF.patch", "REPORT.md", "PR.md",
] as const;

export type StageStatus = "pending" | "running" | "done" | "failed" | "skipped";
export type RunState = "running" | "succeeded" | "incomplete" | "failed" | "paused";

export interface GateResult {
  label: string; ts: string; passed_gate: boolean; exit_code: number;
  passed: number; failed: number; errors: number; lint_ok: boolean | null;
}

export interface RunSummary {
  run_id: string; state: RunState; feature: string; repo: string; repo_name: string;
  branch: string | null; model: string; started_at: string; finished_at: string | null;
  elapsed_s: number; current_stage: string | null;
  tests_baseline: number | null; tests_current: number | null;
  fix_attempts: number; review_verdict: string | null;
  tokens_total: number; cost: number; agent_calls: number;
  ticket: { key: string; url: string; system: string } | null;
  now: string; human_interventions: number; pushed_to: string | null;
  tickets: { key: string; url: string; system: string }[];
}

export interface Stage {
  key: string; owner: string; status: StageStatus; started_at: string | null;
  ended_at: string | null; seconds: number | null; summary: string;
}

export interface AgentStat {
  agent: string; calls: number; tool_calls: number; tokens_in: number; tokens_out: number;
  seconds: number; failed: number;
}

export interface TimelineItem {
  agent: string; stage: string; start: string; end: string | null; seconds: number | null; ok: boolean | null;
}

/** Raw gate object from state.json (baseline / red / latest_gate). Only the fields the UI reads are typed. */
export interface RawGate {
  exit_code?: number; passed?: number; failed?: number; errors?: number; skipped?: number;
  lint_ok?: boolean | null; gate_passed?: boolean; seconds?: number; [k: string]: unknown;
}

export interface RunDetail extends RunSummary {
  stages: Stage[];
  agents: AgentStat[];
  timeline: TimelineItem[];
  gates: GateResult[];
  baseline: RawGate | null; red: RawGate | null; latest_gate: RawGate | null;
  tokens: { input: number; output: number; reasoning: number; cache_read: number };
  guardrail_reverts: number; commits: { sha: string; message: string }[];
  test_files: string[]; config: Record<string, unknown>;
  docs_files: string[];
  deploy: DeployResult | null;
  definition_of_done: { ok: boolean; item: string }[];
}

export interface SmokeCheck { method: string; path: string; expect: number[]; status: number | null; ok: boolean }
export interface DeployResult {
  ok: boolean | null; reason: string; url?: string | null; health_path?: string | null; seconds?: number;
  checks?: SmokeCheck[];
}

export interface FactoryEvent {
  seq: number; ts: string; kind: string; stage?: string; agent?: string;
  message?: string; detail?: string; tool?: string; status?: string;
}

export interface EventsPage { events: FactoryEvent[]; next: number }
export interface ArtifactInfo { name: string; size: number }
export interface StatusReport { name: string; content: string }
export interface TranscriptRef { id: string; n: number; stage: string; agent: string }
export interface ToolCall { time: string; tool: string; target: string; status: string }
export interface Transcript { id: string; prompt: string; final_text: string; tokens: number; tools: ToolCall[] }

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const enc = encodeURIComponent;

async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError(0, "Factory API not reachable");
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object" && "detail" in body) msg = String((body as { detail: unknown }).detail);
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg);
  }
  return res;
}

async function getJson<T>(path: string): Promise<T> {
  return (await request(path)).json() as Promise<T>;
}

async function getText(path: string): Promise<string> {
  return (await request(path)).text();
}

export const api = {
  health: () => getJson<{ ok: boolean }>("/api/health"),
  runs: () => getJson<RunSummary[]>("/api/runs"),
  run: (id: string) => getJson<RunDetail>(`/api/runs/${enc(id)}`),
  events: (id: string, after = -1, limit = 500) =>
    getJson<EventsPage>(`/api/runs/${enc(id)}/events?after=${after}&limit=${limit}`),
  streamUrl: (id: string, after = -1) => `/api/runs/${enc(id)}/stream?after=${after}`,
  artifacts: (id: string) => getJson<ArtifactInfo[]>(`/api/runs/${enc(id)}/artifacts`),
  artifact: (id: string, name: string) => getText(`/api/runs/${enc(id)}/artifacts/${name.split("/").map(enc).join("/")}`),
  statusReports: (id: string) => getJson<StatusReport[]>(`/api/runs/${enc(id)}/status-reports`),
  transcripts: (id: string) => getJson<TranscriptRef[]>(`/api/runs/${enc(id)}/transcripts`),
  transcript: (id: string, tid: string) => getJson<Transcript>(`/api/runs/${enc(id)}/transcripts/${enc(tid)}`),
  startRun: async (repo: string, feature: string, opts: { ticket?: string; createIssue?: boolean; createJira?: boolean } = {}) =>
    (await request("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo, feature, ticket: opts.ticket ?? "", create_issue: !!opts.createIssue, create_jira: !!opts.createJira }),
    })).json() as Promise<{ run_id: string }>,
};
