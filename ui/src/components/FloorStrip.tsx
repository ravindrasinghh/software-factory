import type { RunDetail } from "../api";
import { fmtK, fmtSecs } from "../format";
import { useNow } from "../hooks/misc";
import { useEffect, useRef, useState } from "react";
import { runElapsed } from "./TopBar";

/** Numbers count up to their new value (skipped when the user prefers reduced motion). */
function useCountUp(target: number, ms = 700): number {
  const [shown, setShown] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setShown(target); return; }
    const start = performance.now(), a = from.current;
    let raf = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - start) / ms);
      setShown(Math.round(a + (target - a) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(tick); else from.current = target;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return shown;
}

const STEP_NAMES: Record<string, string> = {
  prepare: "prepare", explore: "explore", baseline: "baseline", plan: "plan", test: "tests-first", code: "implement",
  verify: "verify", review: "review", docs: "docs", deploy: "smoke-test", publish: "ship",
};

const STATUS: Record<string, { word: string; cls: string }> = {
  running: { word: "WORKING", cls: "bg-brand/10 text-brand border-brand/30" },
  succeeded: { word: "DONE", cls: "bg-good/10 text-good border-good/30" },
  paused: { word: "BLOCKED", cls: "bg-bad/10 text-bad border-bad/30" },
  failed: { word: "BLOCKED", cls: "bg-bad/10 text-bad border-bad/30" },
  incomplete: { word: "BLOCKED", cls: "bg-bad/10 text-bad border-bad/30" },
};

function Stat({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="flex min-w-0 flex-col items-center px-4 first:pl-0 last:pr-0">
      <span className={`num text-[22px] font-bold leading-none ${tone ?? "text-ink"}`}>{value}</span>
      <span className="mt-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-dim">{label}</span>
    </div>
  );
}

/** A Factory-Floor-style tile for this run: stage x/N, status, what it is doing now, and the running totals. */
export function FloorStrip({ run }: { run: RunDetail }) {
  const now = useNow(run.state === "running");
  const keys = run.stages.map((s) => s.key);
  const current = run.current_stage ?? keys[0];
  const done = run.stages.filter((s) => ["done", "skipped", "failed"].includes(s.status)).length;
  const pct = Math.round((100 * done) / Math.max(1, keys.length));
  const st = STATUS[run.state] ?? STATUS.running;
  const gate = run.latest_gate ?? run.red ?? run.baseline;
  const passed = gate?.passed ?? null;
  const failed = gate ? (gate.failed ?? 0) + (gate.errors ?? 0) : null;
  const lastSummary = [...run.stages].reverse().find((s) => s.summary)?.summary ?? "";
  const passedShown = useCountUp(passed ?? 0);
  const tokensShown = useCountUp(run.tokens_total);
  const nowText = run.state === "running" ? run.now || "Starting…" : lastSummary || run.now || "Finished";
  return (
    <section className="card overflow-hidden" aria-label="Run summary">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4">
        <div className="min-w-[220px] flex-1">
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm bg-brand" aria-hidden />
            <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-ink">Factory progress</span>
            <span className={`rounded-md border px-2 py-0.5 text-[10.5px] font-bold tracking-wider ${st.cls}`}>{st.word}</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-[13px] font-bold uppercase tracking-wide text-brand">{STEP_NAMES[current] ?? current}</span>
            <span className="num text-xs text-dim">{Math.min(done + (run.state === "running" ? 1 : 0), keys.length)}/{keys.length}</span>
          </div>
          <p className="mt-1 truncate text-sm text-ink" title={nowText}>{nowText}</p>
        </div>
        <div className="flex flex-wrap items-center divide-x divide-line">
          <Stat label="Tests" value={passed == null ? "–" : `${passedShown}`} tone="text-good" />
          <Stat label="Failing" value={failed == null ? "–" : `${failed}`} tone={failed ? "text-bad" : "text-dim"} />
          <Stat label="Tokens" value={fmtK(tokensShown)} />
          <Stat label="Burned" value={`$${run.cost.toFixed(2)}`} />
          <Stat label="Human touches" value={`${run.human_interventions ?? 0}`} />
          <Stat label="Elapsed" value={fmtSecs(runElapsed(run, now))} />
        </div>
      </div>
      <div className="h-1.5 bg-panel-2" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full transition-all duration-700 ${run.state === "succeeded" ? "bg-good" : run.state === "running" ? "bg-brand conveyor" : "bg-bad"}`}
          style={{ width: `${pct}%` }} />
      </div>
    </section>
  );
}
