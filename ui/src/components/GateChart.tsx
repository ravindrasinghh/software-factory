import { useRef, useState, type MouseEvent } from "react";
import type { GateResult } from "../api";
import { fmtClock } from "../format";
import { Segmented, Tip, type TipState } from "./ui";

const H = 250;
const TOP = 30;
const PLOT_H = 130;
const BASE_Y = TOP + PLOT_H;

const fails = (g: GateResult) => g.failed + g.errors;

/** The red gate runs the new tests before any code exists: failing there is the expected, good outcome. */
const isRed = (g: GateResult) => g.label === "red";
const ok = (g: GateResult) => (isRed(g) ? !g.passed_gate : g.passed_gate);
function word(g: GateResult, pass: string, fail: string): string {
  if (isRed(g)) return g.passed_gate ? "✕ Not red (tests pass without code)" : "✓ Red as expected";
  return g.passed_gate ? `✓ ${pass}` : `✕ ${fail}`;
}

export function GateChart({ gates }: { gates: GateResult[] }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<TipState | null>(null);

  if (!gates.length) return <p className="py-6 text-center text-sm text-dim">No test gate has run yet.</p>;

  const max = Math.max(1, ...gates.map(fails));
  const col = Math.max(96, Math.min(150, 760 / gates.length));
  const W = Math.max(480, col * gates.length + 20);
  const barW = Math.min(46, col * 0.45);

  const show = (ev: MouseEvent, g: GateResult) => {
    const el = wrap.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setTip({
      x: ev.clientX - r.left + el.scrollLeft, y: ev.clientY - r.top,
      content: (
        <div className="num space-y-0.5">
          <div className="font-sans font-semibold">{g.label} <span className="font-normal text-dim">at {fmtClock(g.ts)}</span></div>
          <div className={ok(g) ? "text-good" : "text-bad"}>{word(g, "Gate passed", "Gate failed")} (exit {g.exit_code})</div>
          <div>passing {g.passed}</div>
          <div>failing {g.failed} + errors {g.errors} = {fails(g)}</div>
          <div>lint {g.lint_ok == null ? "n/a" : g.lint_ok ? "✓ ok" : "✕ failed"}</div>
        </div>
      ),
    });
  };

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink">
          Failing tests <span className="text-dim">(failed + errors)</span> at each quality gate
          <span className="text-dim"> · passing count below each bar</span>
        </p>
        <Segmented label="Gate chart view" value={view} onChange={setView}
          options={[{ value: "chart", label: "Chart" }, { value: "table", label: "Table" }]} />
      </div>

      {view === "chart" ? (
        <div ref={wrap} className="relative overflow-x-auto" onMouseLeave={() => setTip(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} style={{ minWidth: Math.min(W, 520) }} className="w-full" role="img"
            aria-label={`Failing tests per gate: ${gates.map((g) => `${g.label} ${fails(g)} failing, ${g.passed} passing`).join("; ")}`}>
            <line x1={0} x2={W} y1={BASE_Y} y2={BASE_Y} stroke="var(--f-line)" />
            {gates.map((g, i) => {
              const cxm = 10 + col * i + col / 2;
              const f = fails(g);
              const h = f ? Math.max(4, (f / max) * PLOT_H) : 0;
              return (
                <g key={`${g.label}-${i}`} onMouseMove={(ev) => show(ev, g)} style={{ cursor: "default" }}>
                  <rect x={cxm - col / 2 + 4} y={TOP - 20} width={col - 8} height={H - TOP + 10} fill="transparent" />
                  {f > 0 ? (
                    <rect x={cxm - barW / 2} y={BASE_Y - h} width={barW} height={h} rx="5" fill="var(--f-bad)" opacity="0.88" />
                  ) : (
                    <rect x={cxm - barW / 2} y={BASE_Y - 2} width={barW} height={2} fill="var(--f-good)" />
                  )}
                  <text x={cxm} y={BASE_Y - h - 8} textAnchor="middle" fontSize="13" fontWeight={650}
                    fill={f ? "var(--f-bad)" : "var(--f-good)"} fontFamily="JetBrains Mono, monospace">
                    {f ? `${f} ✕` : "0 ✓"}
                  </text>
                  <text x={cxm} y={BASE_Y + 20} textAnchor="middle" fontSize="12.5" fontWeight={600} fill="var(--f-ink)">{g.label}</text>
                  <text x={cxm} y={BASE_Y + 38} textAnchor="middle" fontSize="11.5" fill={ok(g) ? "var(--f-good)" : "var(--f-bad)"}>
                    {word(g, "PASS", "FAIL")}
                  </text>
                  <text x={cxm} y={BASE_Y + 56} textAnchor="middle" fontSize="11.5" fill="var(--f-dim)" fontFamily="JetBrains Mono, monospace">
                    {g.passed} passing
                  </text>
                </g>
              );
            })}
          </svg>
          <Tip tip={tip} />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Test gate results</caption>
            <thead>
              <tr className="border-b border-line text-left text-xs text-dim">
                <th className="py-2 pr-4 font-medium">Gate</th>
                <th className="py-2 pr-4 font-medium">Time</th>
                <th className="py-2 pr-4 font-medium">Result</th>
                <th className="py-2 pr-4 text-right font-medium">Passing</th>
                <th className="py-2 pr-4 text-right font-medium">Failed</th>
                <th className="py-2 pr-4 text-right font-medium">Errors</th>
                <th className="py-2 pr-4 text-right font-medium">Exit</th>
                <th className="py-2 font-medium">Lint</th>
              </tr>
            </thead>
            <tbody className="num">
              {gates.map((g, i) => (
                <tr key={i} className="border-b border-line/50 last:border-0">
                  <td className="py-2 pr-4 font-sans font-medium">{g.label}</td>
                  <td className="py-2 pr-4 text-dim">{fmtClock(g.ts)}</td>
                  <td className={`py-2 pr-4 font-sans ${ok(g) ? "text-good" : "text-bad"}`}>{word(g, "Pass", "Fail")}</td>
                  <td className="py-2 pr-4 text-right">{g.passed}</td>
                  <td className="py-2 pr-4 text-right">{g.failed}</td>
                  <td className="py-2 pr-4 text-right">{g.errors}</td>
                  <td className="py-2 pr-4 text-right">{g.exit_code}</td>
                  <td className="py-2 font-sans">{g.lint_ok == null ? "–" : g.lint_ok ? "✓ ok" : "✕ fail"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
