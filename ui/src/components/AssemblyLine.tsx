import type { Stage } from "../api";

/** One station per pipeline step, in the same order as the stage cards below it. */
const STATIONS: Record<string, { icon: string; label: string }> = {
  explore: { icon: "👷", label: "Crew arrives" },
  plan: { icon: "📋", label: "Work order" },
  test: { icon: "🧪", label: "QA checks" },
  code: { icon: "🔧", label: "Build" },
  verify: { icon: "🚦", label: "Gate" },
  review: { icon: "🔍", label: "Inspect" },
  docs: { icon: "📝", label: "Label" },
  deploy: { icon: "🩺", label: "Test drive" },
  publish: { icon: "🚢", label: "Ship" },
};

/** A factory floor strip: a truck drives along the road to the station that is working, loads after QA, ships at the end. */
export function AssemblyLine({ steps, state }: { steps: { key: string; status: Stage["status"] }[]; state: string }) {
  const n = steps.length;
  const running = state === "running";
  const allDone = state === "succeeded";
  let at = steps.findIndex((s) => s.status === "running");
  if (at < 0) at = allDone ? n - 1 : Math.max(0, steps.filter((s) => s.status === "done" || s.status === "skipped").length - (running ? 0 : 1));
  at = Math.min(Math.max(at, 0), n - 1);
  const loaded = steps.findIndex((s) => s.key === "test") < at || allDone;
  const left = `${((at + 0.5) / n) * 100}%`;
  return (
    <div className="relative mb-5 select-none" aria-label="Assembly line" role="img">
      <div className="grid" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>
        {steps.map((s, i) => {
          const st = STATIONS[s.key] ?? { icon: "⚙️", label: s.key };
          const lit = s.status === "done" || s.status === "skipped" || (allDone && i <= at);
          return (
            <div key={s.key} className="flex flex-col items-center gap-0.5 pb-2">
              <span className={`text-[22px] leading-none transition-all ${i === at && running ? "scale-110" : ""} ${lit || i === at ? "" : "opacity-35 grayscale"}`}>{st.icon}</span>
              <span className={`text-[10px] font-semibold uppercase tracking-[0.1em] ${i === at ? "text-ink" : "text-dim"}`}>{st.label}</span>
            </div>
          );
        })}
      </div>
      {/* the road */}
      <div className="relative h-10 overflow-visible rounded-md bg-[#2B2D31]">
        <div className={`road-line absolute inset-x-2 top-1/2 h-[2px] -translate-y-1/2 ${running ? "moving" : ""}`} />
        <div className={`truck absolute top-[5px] text-[24px] leading-none ${running ? "moving" : ""}`} style={{ left }}>
          <span className="relative inline-block" style={{ transform: "scaleX(-1)" }}>🚚</span>
          {loaded && <span className="absolute -top-[9px] left-[46%] -translate-x-1/2 text-[13px]">📦</span>}
        </div>
        {allDone && (
          <span className="absolute left-2 top-1/2 -translate-y-1/2 rounded bg-[#F2B705] px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#16181D]">
            ✓ Shipped
          </span>
        )}
      </div>
    </div>
  );
}
