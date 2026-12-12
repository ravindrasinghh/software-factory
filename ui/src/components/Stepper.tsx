import { useState } from "react";
import { STAGE_OWNER, type Stage, type StageKey } from "../api";
import { cx, fmtSecs, parseTs, STAGE_LOOK } from "../format";
import { AssemblyLine } from "./AssemblyLine";
import { StatusText } from "./ui";

/** Seconds for a stage; a running stage keeps counting from started_at. */
export function liveStageSeconds(s: Stage, now: number): number | null {
  if (s.status === "running") {
    const st = parseTs(s.started_at);
    if (st != null) return Math.max(s.seconds ?? 0, (now - st) / 1000);
  }
  return s.seconds;
}

const BAR: Record<string, string> = {
  done: "bg-good",
  running: "bg-brand",
  failed: "bg-bad",
  pending: "bg-line",
  skipped: "bg-line",
};

/** The UI shows the same 9 steps as the agent flow; setup stages are folded into Explore. */
const GROUPS: { key: string; owner: string; parts: string[]; label?: string }[] = [
  { key: "explore", owner: "Explorer · branch + baseline tests", parts: ["prepare", "explore", "baseline"] },
  { key: "plan", owner: "", parts: ["plan"] },
  { key: "test", owner: "", parts: ["test"] },
  { key: "code", owner: "", parts: ["code"] },
  { key: "verify", owner: "", parts: ["verify"] },
  { key: "review", owner: "", parts: ["review"] },
  { key: "docs", owner: "", parts: ["docs"] },
  { key: "deploy", owner: "", parts: ["deploy"], label: "Smoke test" },
  { key: "publish", owner: "", parts: ["publish"] },
];

interface Step { key: string; label: string; owner: string; status: Stage["status"]; parts: Stage[] }

function mergeStatus(parts: Stage[]): Stage["status"] {
  const st = parts.map((p) => p.status);
  if (st.includes("failed")) return "failed";
  if (st.includes("running")) return "running";
  if (st.every((x) => x === "skipped")) return "skipped";
  if (st.every((x) => x === "done" || x === "skipped")) return "done";
  if (st.some((x) => x === "done")) return "running"; // between two sub-steps of the group
  return "pending";
}

function toSteps(stages: Stage[]): Step[] {
  const byKey = new Map(stages.map((s) => [s.key, s]));
  return GROUPS.map((g) => {
    const parts = g.parts.map((k) => byKey.get(k)).filter((x): x is Stage => !!x);
    const main = byKey.get(g.key);
    return { key: g.key, label: g.label ?? g.key, owner: g.owner || main?.owner || STAGE_OWNER[g.key as StageKey] || "", status: mergeStatus(parts), parts };
  }).filter((s) => s.parts.length > 0);
}

export function Stepper({ stages: raw, now, runState = "" }: { stages: Stage[]; now: number; runState?: string }) {
  const stages = toSteps(raw);
  const secs = stages.map((s) => s.parts.reduce((t, p) => t + (liveStageSeconds(p, now) ?? 0), 0));
  const longest = Math.max(1, ...secs);
  const [hover, setHover] = useState<number | null>(null);

  return (
    <section className="card p-5" aria-label="Pipeline">
      <header className="mb-4 flex items-center justify-between">
        <h2 className="section-title">Pipeline · {stages.length} stages</h2>
        <span className="text-xs text-dim">Bar length = time spent</span>
      </header>
      <AssemblyLine steps={stages.map((st) => ({ key: st.key, status: st.status }))} state={runState} />
      <ol className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 md:grid-cols-5 xl:grid-cols-9">
        {stages.map((s, i) => {
          const look = STAGE_LOOK[s.status] ?? STAGE_LOOK.pending;
          const sec = secs[i];
          const width = sec > 0 ? Math.max(4, (100 * sec) / longest) : 0;
          return (
            <li
              key={s.key}
              tabIndex={0}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              aria-describedby={`stage-sum-${s.key}`}
              className={cx(
                "relative flex min-h-[132px] flex-col rounded-xl border transition-shadow hover:shadow-md bg-panel-2/70 px-3 pb-3 pt-2.5 transition-colors",
                s.status === "running" ? "glow" : "border-line",
                s.status === "failed" && "border-bad/60",
                s.status === "pending" && "opacity-75",
              )}
            >
              <div className="num text-[11px] text-dim">{String(i + 1).padStart(2, "0")}</div>
              <div className="mt-0.5 text-[15px] font-semibold capitalize">{s.label}</div>
              <div className="mt-0.5 text-[11.5px] leading-tight text-dim">{s.owner}</div>
              <div className="mt-auto flex flex-col pt-2 text-xs">
                <StatusText look={look} />
                <span className="num mt-0.5 h-4 whitespace-nowrap text-dim">{sec > 0 ? fmtSecs(sec) : ""}</span>
              </div>
              <div className="mt-2 h-1 overflow-hidden rounded-full bg-bg/70">
                <div className={cx("h-full rounded-full transition-all duration-700", BAR[s.status], s.status === "running" && "conveyor")} style={{ width: `${Math.max(width, s.status === "running" ? 35 : 0)}%` }} />
              </div>
              {hover === i && s.parts.some((p) => p.summary) && (
                <div
                  id={`stage-sum-${s.key}`}
                  role="tooltip"
                  className="absolute left-1/2 top-full z-20 mt-2 w-64 -translate-x-1/2 rounded-lg border border-line bg-[var(--f-tip)] px-3 py-2 text-xs leading-relaxed text-ink shadow-xl"
                >
                  {s.parts.length === 1 ? (
                    <>
                      <div className="mb-1 font-semibold capitalize">{s.label}</div>
                      {s.parts[0].summary}
                    </>
                  ) : (
                    s.parts.map((p) => (
                      <div key={p.key} className="mb-1.5 last:mb-0">
                        <span className="font-semibold capitalize">{p.key}</span>
                        <span className="text-dim"> · {(STAGE_LOOK[p.status] ?? STAGE_LOOK.pending).word}</span>
                        {p.summary && <div>{p.summary}</div>}
                      </div>
                    ))
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
