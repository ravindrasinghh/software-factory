import type { RunState, StageStatus } from "./api";

/** Timestamps from the orchestrator are local time without zone: "2026-12-11T08:24:33". */
export function parseTs(ts: string | null | undefined): number | null {
  if (!ts) return null;
  const t = new Date(ts).getTime();
  return Number.isNaN(t) ? null : t;
}

export function fmtSecs(sec: number | null | undefined): string {
  if (sec == null || !Number.isFinite(sec)) return "–";
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}

export function fmtClock(ts: string | null | undefined): string {
  return ts && ts.length >= 16 ? ts.slice(11, 19) : "–";
}

export function fmtDateTime(ts: string | null | undefined): string {
  const t = parseTs(ts);
  if (t == null) return "–";
  return new Date(t).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function relTime(ts: string | null | undefined, now: number): string {
  const t = parseTs(ts);
  if (t == null) return "";
  const d = Math.max(0, (now - t) / 1000);
  if (d < 45) return "just now";
  if (d < 3600) return `${Math.round(d / 60)}m ago`;
  if (d < 86400) return `${Math.round(d / 3600)}h ago`;
  return `${Math.round(d / 86400)}d ago`;
}

export function fmtK(n: number | null | undefined): string {
  if (n == null) return "–";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}K`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}K`;
  return String(n);
}

export function fmtInt(n: number | null | undefined): string {
  return n == null ? "–" : n.toLocaleString();
}

export function firstLine(text: string, max = 90): string {
  const line = text.split("\n").find((l) => l.trim()) ?? "";
  return line.length > max ? `${line.slice(0, max - 1)}…` : line;
}

export interface StatusLook { icon: string; word: string; tone: "good" | "bad" | "warn" | "run" | "muted" }

export const STAGE_LOOK: Record<StageStatus, StatusLook> = {
  done: { icon: "✓", word: "Done", tone: "good" },
  running: { icon: "●", word: "Running", tone: "run" },
  failed: { icon: "✕", word: "Failed", tone: "bad" },
  pending: { icon: "○", word: "Waiting", tone: "muted" },
  skipped: { icon: "⤼", word: "Skipped", tone: "muted" },
};

export const RUN_LOOK: Record<RunState, StatusLook> = {
  running: { icon: "●", word: "Running", tone: "run" },
  succeeded: { icon: "✓", word: "Succeeded", tone: "good" },
  incomplete: { icon: "◐", word: "Incomplete", tone: "warn" },
  paused: { icon: "⏸", word: "Paused · model quota", tone: "warn" },
  failed: { icon: "✕", word: "Failed", tone: "bad" },
};

export function runLook(state: string): StatusLook {
  return RUN_LOOK[state as RunState] ?? { icon: "?", word: state, tone: "muted" };
}

export const TONE_TEXT: Record<StatusLook["tone"], string> = {
  good: "text-good",
  bad: "text-bad",
  warn: "text-warn",
  run: "text-brand",
  muted: "text-dim",
};

export function verdictLook(v: string | null | undefined, runState?: string): { icon: string; word: string; tone: StatusLook["tone"] } {
  switch (v) {
    case "APPROVE": return { icon: "✓", word: "Approved", tone: "good" };
    case "CHANGES_REQUESTED": return { icon: "✎", word: "Changes requested", tone: "warn" };
    case "NONE": return { icon: "–", word: "No verdict", tone: "muted" };
    default:
      return runState && runState !== "running"
        ? { icon: "–", word: "Not reached", tone: "muted" }
        : { icon: "○", word: "Pending", tone: "muted" };
  }
}

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

/** Identity colour per agent. Status is never shown by these — status keeps green/red/orange + icon+word. */
export const AGENT_COLOR: Record<string, string> = {
  explorer: "var(--a-explorer)",
  planner: "var(--a-planner)",
  "test-writer": "var(--a-test-writer)",
  coder: "var(--a-coder)",
  reviewer: "var(--a-reviewer)",
  docs: "var(--a-docs)",
};
export const agentColor = (name: string | null | undefined): string =>
  (name && AGENT_COLOR[name]) || "var(--a-default)";
