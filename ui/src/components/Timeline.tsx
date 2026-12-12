import { useRef, useState, type MouseEvent, type ReactNode } from "react";
import { AGENTS, type RunDetail } from "../api";
import { agentColor, fmtClock, fmtSecs, parseTs } from "../format";
import { Tip, type TipState } from "./ui";

const LANE_H = 46;
const LABEL_W = 96;
const PAD_R = 16;
const AXIS_H = 30;
const W = 600;

function niceStep(totalMin: number): number {
  const steps = [0.5, 1, 2, 5, 10, 15, 20, 30, 60, 120];
  return steps.find((s) => totalMin / s <= 8) ?? 240;
}

export function Timeline({ run, now }: { run: RunDetail; now: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<TipState | null>(null);

  const t0 = parseTs(run.started_at);
  if (t0 == null || run.timeline.length === 0) {
    return <p className="py-6 text-center text-sm text-dim">No agent has started yet.</p>;
  }
  const lanes = [...AGENTS.filter((a) => run.timeline.some((t) => t.agent === a)),
    ...[...new Set(run.timeline.map((t) => t.agent))].filter((a) => !(AGENTS as readonly string[]).includes(a))];
  const live = run.state === "running";
  const ends = run.timeline.map((t) => parseTs(t.end) ?? (live ? now : parseTs(t.start) ?? t0));
  const finished = parseTs(run.finished_at);
  const tEnd = Math.max(t0 + 60_000, ...ends, live ? now : finished ?? 0);
  const totalMin = (tEnd - t0) / 60_000;
  const plotW = W - LABEL_W - PAD_R;
  const x = (ms: number) => LABEL_W + ((ms - t0) / (tEnd - t0)) * plotW;
  const H = AXIS_H + lanes.length * LANE_H + 6;
  const step = niceStep(totalMin);
  const ticks: number[] = [];
  for (let m = 0; m <= totalMin + 1e-9; m += step) ticks.push(m);

  const show = (ev: MouseEvent, content: ReactNode) => {
    const el = wrap.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setTip({ x: ev.clientX - r.left + el.scrollLeft, y: ev.clientY - r.top, content });
  };

  return (
    <div ref={wrap} className="relative overflow-x-auto" onMouseLeave={() => setTip(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[520px]" role="img" aria-label="Agent timeline, minutes since run start">
        {ticks.map((m) => {
          const tx = x(t0 + m * 60_000);
          return (
            <g key={m}>
              <line x1={tx} x2={tx} y1={AXIS_H - 4} y2={H} stroke="var(--f-line)" strokeDasharray="2 4" />
              <text x={tx} y={14} textAnchor="middle" fontSize="12" fill="var(--f-dim)" fontFamily="JetBrains Mono, monospace">
                {m}m
              </text>
            </g>
          );
        })}
        {lanes.map((agent, i) => {
          const y = AXIS_H + i * LANE_H;
          return (
            <g key={agent}>
              <rect x={0} y={y} width={W} height={LANE_H} fill={i % 2 ? "var(--f-stripe)" : "transparent"} />
              <text x={8} y={y + LANE_H / 2 + 4} fontSize="13" fontWeight={600} fill={agentColor(agent)}>{agent}</text>
            </g>
          );
        })}
        {run.timeline.map((t, i) => {
          const lane = lanes.indexOf(t.agent);
          const s = parseTs(t.start);
          if (lane < 0 || s == null) return null;
          const running = t.end === null && live;
          const e = ends[i];
          const bx = x(s);
          const bw = Math.max(3, x(e) - bx);
          const y = AXIS_H + lane * LANE_H + 7;
          const fill = running ? "var(--f-brand)" : t.ok === false ? "var(--f-bad)" : agentColor(t.agent);
          const secs = t.seconds ?? (e - s) / 1000;
          const status = running ? "● Running" : t.ok === false ? "✕ Failed" : t.ok ? "✓ OK" : "○ Unknown";
          return (
            <g key={i}
              onMouseMove={(ev) => show(ev, (
                <div>
                  <div className="font-semibold" style={{ color: agentColor(t.agent) }}>{t.agent} <span className="font-normal text-dim">· {t.stage}</span></div>
                  <div className="num mt-1">{fmtClock(t.start)} → {t.end ? fmtClock(t.end) : "now"}</div>
                  <div className="num">{secs.toFixed(1)} s ({fmtSecs(secs)})</div>
                  <div>{status}</div>
                </div>
              ))}
            >
              {running && <rect x={bx - 2} y={y - 2} width={bw + 4} height={LANE_H - 10} rx="7" fill="var(--f-brand)" opacity="0.35" className="svg-glow" />}
              <rect x={bx} y={y} width={bw} height={LANE_H - 14} rx="5" fill={fill} opacity={running ? 0.95 : 0.85} />
              {t.ok === false && bw > 14 && <text x={bx + bw / 2} y={y + 14} textAnchor="middle" fontSize="11" fill="var(--f-on-bar)" fontWeight={700}>✕</text>}
              <title>{`${t.agent} (${t.stage}) ${secs.toFixed(1)}s ${status}`}</title>
            </g>
          );
        })}
        {live && <line x1={x(now)} x2={x(now)} y1={AXIS_H - 4} y2={H} stroke="var(--f-brand)" strokeWidth="1.2" opacity="0.7" />}
      </svg>
      <Tip tip={tip} />
      <div className="mt-2 flex flex-wrap gap-4 text-xs text-dim">
        <span>✓ finished = agent colour</span>
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-sm bg-brand align-middle" />● running</span>
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-sm bg-bad align-middle" />✕ failed</span>
        <span>Axis: minutes since run start</span>
      </div>
    </div>
  );
}
