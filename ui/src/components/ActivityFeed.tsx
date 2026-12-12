import { useMemo, useState } from "react";
import type { FactoryEvent } from "../api";
import { agentColor, cx, fmtClock } from "../format";
import type { StreamMode } from "../hooks/useEventStream";
import { Toggle } from "./ui";

type Tag = "stage" | "gate" | "guard" | "commit" | "error" | "agent" | "tool" | "info";

const TAG_STYLE: Record<Tag, string> = {
  stage: "border-brand/40 bg-brand/10 text-brand",
  gate: "border-good/40 bg-good/10 text-good",
  guard: "border-warn/40 bg-warn/10 text-warn",
  commit: "border-[#B49CFF]/40 bg-[#B49CFF]/10 text-[var(--f-commit)]",
  error: "border-bad/50 bg-bad/15 text-bad",
  agent: "border-agent/40 bg-agent/10 text-agent",
  tool: "border-line bg-panel-2 text-dim",
  info: "border-line bg-panel-2 text-dim",
};

function classify(kind: string): [Tag, string] {
  if (kind.startsWith("stage")) return ["stage", kind.replace("_", " ")];
  if (kind === "gate" || kind === "setup") return ["gate", kind];
  if (kind === "guardrail" || kind === "rollback" || kind === "arbitration") return ["guard", kind];
  if (kind === "commit") return ["commit", "commit"];
  if (kind === "error" || kind === "agent_error" || kind === "agent_timeout" || kind === "warning")
    return ["error", kind.replace("agent_", "")];
  if (kind === "tool") return ["tool", "tool"];
  if (kind.startsWith("agent")) return ["agent", kind.replace("_", " ")];
  return ["info", kind.replace("_", " ")];
}

const MODE_LABEL: Record<StreamMode, [string, string]> = {
  live: ["● Live", "text-good"],
  connecting: ["◌ Connecting", "text-dim"],
  polling: ["↻ Polling every 3 s", "text-warn"],
  idle: ["○ Run finished", "text-dim"],
};

const LIMIT = 300;

export function ActivityFeed({ events, mode }: { events: FactoryEvent[]; mode: StreamMode }) {
  const [showTools, setShowTools] = useState(true);
  const rows = useMemo(() => {
    const out: FactoryEvent[] = [];
    for (let i = events.length - 1; i >= 0 && out.length < LIMIT; i--) {
      if (!showTools && events[i].kind === "tool") continue;
      out.push(events[i]);
    }
    return out;
  }, [events, showTools]);
  const [modeText, modeCls] = MODE_LABEL[mode];

  return (
    <section className="card flex h-full flex-col p-5">
      <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="section-title">Live activity</h2>
          <span className={cx("text-xs", modeCls, mode === "live" && "pulse")}>{modeText}</span>
        </div>
        <Toggle checked={showTools} onChange={setShowTools} label="Show tool calls" />
      </header>
      <div className="min-h-[240px] flex-1 overflow-y-auto pr-1" style={{ maxHeight: 520 }} aria-live="polite">
        {rows.length === 0 ? (
          <p className="py-10 text-center text-sm text-dim">No events yet.</p>
        ) : (
          <ul className="divide-y divide-line/50">
            {rows.map((e) => {
              const [tag, label] = classify(e.kind);
              const text = e.message || e.detail || e.status || "";
              return (
                <li key={e.seq} className="grid grid-cols-[64px_96px_1fr] items-start gap-3 py-2 text-[13px]">
                  <span className="num pt-0.5 text-xs text-dim">{fmtClock(e.ts)}</span>
                  <span>
                    <span className={cx("inline-block max-w-full truncate rounded-md border px-1.5 py-0.5 text-[11px] font-semibold", TAG_STYLE[tag])}>
                      {label}
                    </span>
                  </span>
                  <span className="min-w-0 break-words leading-snug">
                    {(e.agent || e.stage) && <span className="mr-2 font-medium" style={{ color: e.agent ? agentColor(e.agent) : "var(--a-default)" }}>{e.agent || e.stage}</span>}
                    <span className={tag === "error" ? "text-bad" : tag === "tool" ? "text-dim" : "text-ink"}>
                      {text.length > 260 ? `${text.slice(0, 259)}…` : text}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      <div className="mt-2 text-right text-[11px] text-dim">
        {events.length} events{rows.length >= LIMIT ? ` · showing newest ${LIMIT}` : ""}
      </div>
    </section>
  );
}
