import type { AgentStat, RunDetail, Stage } from "../api";
import { agentColor, fmtK, fmtSecs } from "../format";
import { usePrefersReducedMotion } from "../hooks/misc";

type NodeState = "idle" | "running" | "done" | "failed" | "skipped";
type NodeId = "explorer" | "planner" | "test-writer" | "coder" | "gate" | "reviewer" | "docs" | "deploy" | "publish";

interface NodeDef { id: NodeId; label: string; role: string; icon: string; stage: string; agent?: string; x: number }

const W = 128;
const H = 100;
const TOP = 92;
const CY = TOP + H / 2;
const BOTTOM = TOP + H;

const NODES: NodeDef[] = [
  { id: "explorer", label: "Explorer", role: "Codebase analyst", icon: "🔭", stage: "explore", agent: "explorer", x: 12 },
  { id: "planner", label: "Planner", role: "Business analyst", icon: "📋", stage: "plan", agent: "planner", x: 168 },
  { id: "test-writer", label: "Test-writer", role: "QA engineer", icon: "🧪", stage: "test", agent: "test-writer", x: 324 },
  { id: "coder", label: "Coder", role: "Developer", icon: "⌨️", stage: "code", agent: "coder", x: 488 },
  { id: "gate", label: "Quality gate", role: "CI pipeline", icon: "🚦", stage: "verify", x: 676 },
  { id: "reviewer", label: "Reviewer", role: "Tech lead", icon: "🔎", stage: "review", agent: "reviewer", x: 840 },
  { id: "docs", label: "Docs", role: "Tech writer", icon: "📝", stage: "docs", agent: "docs", x: 996 },
  { id: "deploy", label: "Smoke test", role: "DevOps", icon: "🩺", stage: "deploy", x: 1152 },
  { id: "publish", label: "Publish", role: "Release manager", icon: "🚀", stage: "publish", x: 1308 },
];
const VB_W = 1448;
const ARROW_COLS = ["var(--f-edge-idle)", "var(--f-edge)", "var(--f-brand)", "var(--f-warn)"];
const VB_H = 300;
const byId = Object.fromEntries(NODES.map((n) => [n.id, n])) as Record<NodeId, NodeDef>;
const cx = (n: NodeDef) => n.x + W / 2;

const STROKE: Record<NodeState, string> = {
  idle: "var(--f-line)",
  running: "var(--f-brand)",
  done: "var(--f-good)",
  failed: "var(--f-bad)",
  skipped: "var(--f-line)",
};
const STATUS_WORD: Record<NodeState, [string, string, string]> = {
  idle: ["○", "Waiting", "var(--f-dim)"],
  running: ["●", "Running", "var(--f-brand)"],
  done: ["✓", "Done", "var(--f-good)"],
  failed: ["✕", "Failed", "var(--f-bad)"],
  skipped: ["⤼", "Skipped", "var(--f-dim)"],
};

function computeStates(run: RunDetail): Record<NodeId, NodeState> {
  const stage = (k: string): Stage | undefined => run.stages.find((s) => s.key === k);
  const live = run.state === "running";
  const open = live ? [...run.timeline].reverse().find((t) => t.end === null) : undefined;
  const out = {} as Record<NodeId, NodeState>;
  for (const n of NODES) {
    const s = stage(n.stage);
    let st: NodeState = "idle";
    if (s?.status === "done") st = "done";
    else if (s?.status === "failed") st = "failed";
    else if (s?.status === "skipped") st = "skipped";
    else if (s?.status === "running") st = !open || open.agent === n.agent ? "running" : "idle";
    if (open && n.agent && open.agent === n.agent) st = "running";
    out[n.id] = st;
  }
  // Gate shows "running" only while tests execute (no agent working).
  if (out.gate === "running" && open) out.gate = "idle";
  return out;
}

interface Edge { id: string; d: string; from: NodeId; to: NodeId; kind: "flow" | "loop" | "arb" }

function edges(): Edge[] {
  const flow = (a: NodeId, b: NodeId, dy = 0): Edge => ({
    id: `${a}-${b}`, from: a, to: b, kind: "flow",
    d: `M ${byId[a].x + W} ${CY + dy} L ${byId[b].x - 4} ${CY + dy}`,
  });
  const c = byId.coder, g = byId.gate, t = byId["test-writer"];
  return [
    flow("explorer", "planner"),
    flow("planner", "test-writer"),
    flow("test-writer", "coder"),
    flow("coder", "gate"),
    flow("gate", "reviewer"),
    flow("reviewer", "docs"),
    flow("docs", "deploy"),
    flow("deploy", "publish"),
    {
      id: "fix-loop", from: "gate", to: "coder", kind: "loop",
      d: `M ${g.x + 16} ${TOP - 2} C ${g.x + 4} ${TOP - 66}, ${c.x + W - 4} ${TOP - 66}, ${c.x + W - 16} ${TOP - 6}`,
    },
    {
      id: "arbitration", from: "gate", to: "test-writer", kind: "arb",
      d: `M ${cx(g)} ${BOTTOM + 2} C ${cx(g)} ${BOTTOM + 86}, ${cx(t)} ${BOTTOM + 86}, ${cx(t)} ${BOTTOM + 6}`,
    },
  ];
}
const EDGES = edges();

function nodeStats(n: NodeDef, run: RunDetail, agents: Map<string, AgentStat>): [string, string] {
  if (n.agent) {
    const a = agents.get(n.agent);
    if (!a) return ["no calls yet", ""];
    return [`${a.calls} call${a.calls === 1 ? "" : "s"} · ${a.tool_calls} tools`, `${fmtK(a.tokens_in + a.tokens_out)} tok · ${fmtSecs(a.seconds)}`];
  }
  if (n.id === "deploy") {
    const d = run.deploy;
    if (!d) return ["not run yet", ""];
    if (d.ok === null) return ["skipped", d.reason.includes("library") || d.reason.includes("deployable") ? "library: nothing to run" : ""];
    const checks = d.checks ?? [];
    return [`${d.ok ? "healthy" : "FAILED"} · ${d.health_path ?? "-"}`, `${checks.filter((c) => c.ok).length}/${checks.length} smoke ok`];
  }
  if (n.id === "gate") {
    const g = run.gates.filter((x) => x.label !== "baseline" && x.label !== "red");
    const last = g[g.length - 1];
    if (!last) return ["no runs yet", ""];
    return [`${g.length} gate run${g.length === 1 ? "" : "s"}`, `${last.passed_gate ? "PASS" : "FAIL"} · ${last.passed}✓ ${last.failed + last.errors}✕`];
  }
  return [`${run.commits.length} commit${run.commits.length === 1 ? "" : "s"}`, run.pushed_to ? `pushed to ${run.pushed_to}` : run.branch ? "not pushed" : ""];
}

export function AgentFlow({ run, arbitrated }: { run: RunDetail; arbitrated: boolean }) {
  const reduced = usePrefersReducedMotion();
  const live = run.state === "running";
  const states = computeStates(run);
  const agents = new Map(run.agents.map((a) => [a.agent, a]));
  const verify = run.stages.find((s) => s.key === "verify");
  const coderInLoop = states.coder === "running" && verify != null && verify.status !== "pending";

  const edgeActive = (e: Edge): boolean => {
    if (states[e.to] !== "running") return false;
    if (e.kind === "arb") return false;
    if (e.to === "coder") return e.kind === "loop" ? coderInLoop : !coderInLoop;
    return true;
  };
  const edgeColor = (e: Edge): string => {
    if (e.kind === "arb") return arbitrated ? "var(--f-warn)" : "var(--f-edge-idle)";
    if (e.kind === "loop") return run.fix_attempts > 0 || coderInLoop ? "var(--f-brand)" : "var(--f-edge-idle)";
    const to = states[e.to];
    return to === "done" || to === "running" ? "var(--f-edge)" : "var(--f-edge-idle)";
  };

  const g = byId.gate, c = byId.coder, t = byId["test-writer"];

  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${VB_W} ${VB_H}`} className="min-w-[860px]" role="img" aria-label="Agent flow diagram">
        <defs>
          {ARROW_COLS.map((col, i) => (
            <marker key={col} id={`arrow-${i}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0 0 L10 5 L0 10 z" fill={col} />
            </marker>
          ))}
          <filter id="node-glow" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="8" />
          </filter>
          <linearGradient id="node-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--f-node-top)" />
            <stop offset="1" stopColor="var(--f-node-bot)" />
          </linearGradient>
        </defs>

        {/* Conveyor belt under the stations: it runs while the factory is working */}
        <g aria-hidden>
          <rect x={6} y={BOTTOM + 10} width={VB_W - 12} height={8} rx={4} fill="var(--f-panel-2)" stroke="var(--f-line)" />
          <line x1={12} x2={VB_W - 12} y1={BOTTOM + 14} y2={BOTTOM + 14} stroke="var(--f-edge)" strokeWidth={2}
            strokeDasharray="8 4" opacity={0.55} className={live && !reduced ? "belt-move" : undefined} />
          {[10, VB_W - 10].map((x) => (
            <g key={x} className={live && !reduced ? "gear-spin" : undefined}>
              <circle cx={x} cy={BOTTOM + 14} r={6} fill="var(--f-panel)" stroke="var(--f-edge)" strokeWidth={1.5} />
              <line x1={x - 4} x2={x + 4} y1={BOTTOM + 14} y2={BOTTOM + 14} stroke="var(--f-edge)" strokeWidth={1.5} />
            </g>
          ))}
        </g>

        {EDGES.map((e) => {
          const col = edgeColor(e);
          const markerIdx = ARROW_COLS.indexOf(col);
          const active = edgeActive(e);
          return (
            <g key={e.id}>
              <path
                id={`edge-${e.id}`}
                d={e.d}
                fill="none"
                stroke={col}
                strokeWidth={e.kind === "flow" ? 2 : 1.8}
                strokeDasharray={e.kind === "arb" ? "6 6" : undefined}
                markerEnd={`url(#arrow-${markerIdx < 0 ? 0 : markerIdx})`}
              />
              {active && !reduced && [0, 0.55, 1.1].map((b) => (
                <circle key={b} r="3.6" fill="var(--f-brand)">
                  <animateMotion dur="1.65s" begin={`${b}s`} repeatCount="indefinite" path={e.d} />
                </circle>
              ))}
            </g>
          );
        })}

        {/* Edge labels */}
        <text x={(cx(c) + cx(g)) / 2} y={TOP - 58} textAnchor="middle" fontSize="12" fill={run.fix_attempts > 0 ? "var(--f-brand)" : "var(--f-dim)"} fontWeight={600}>
          fix loop · {run.fix_attempts} attempt{run.fix_attempts === 1 ? "" : "s"}
        </text>
        <text x={(cx(t) + cx(g)) / 2} y={BOTTOM + 82} textAnchor="middle" fontSize="12" fill={arbitrated ? "var(--f-warn)" : "var(--f-dim)"}>
          arbitration{arbitrated ? " · used" : ""} (disputed tests → QA)
        </text>

        {NODES.map((n) => {
          const st = states[n.id];
          const [icon, word, col] = STATUS_WORD[st];
          const [l1, l2] = nodeStats(n, run, agents);
          return (
            <g key={n.id} opacity={st === "idle" || st === "skipped" ? 0.78 : 1}>
              {st === "running" && (
                <rect x={n.x - 4} y={TOP - 4} width={W + 8} height={H + 8} rx="18" fill="none" stroke="var(--f-brand)" strokeWidth="6"
                  filter="url(#node-glow)" className="svg-glow" />
              )}
              <text x={cx(n)} y={TOP - 12} textAnchor="middle" fontSize="10.5" fontWeight={600} letterSpacing="0.08em"
                fill="var(--f-dim)" opacity={st === "idle" ? 0.7 : 1}>{n.role.toUpperCase()}</text>
              <rect x={n.x} y={TOP} width={W} height={H} rx="14" fill="url(#node-fill)" stroke={STROKE[st]} strokeWidth={st === "running" ? 2 : 1.4} />
              <rect x={n.x + 1} y={TOP + 14} width={3.5} height={H - 28} rx="1.75" fill={agentColor(n.agent)} opacity={st === "idle" ? 0.45 : 0.95} />
              <text x={n.x + 12} y={TOP + 26} fontSize="15">{n.icon}</text>
              <text x={n.x + 34} y={TOP + 25} fontSize="13.5" fontWeight={650} fill={n.agent ? agentColor(n.agent) : "var(--f-ink)"}>{n.label}</text>
              <text x={n.x + 12} y={TOP + 48} fontSize="12" fontWeight={600} fill={col}>
                {icon} {word}
              </text>
              <text x={n.x + 12} y={TOP + 68} fontSize="11" fill="var(--f-dim)" fontFamily="JetBrains Mono, monospace">{l1}</text>
              <text x={n.x + 12} y={TOP + 85} fontSize="11" fill="var(--f-dim)" fontFamily="JetBrains Mono, monospace">{l2}</text>
              {st === "running" && !reduced && (
                <g aria-hidden>
                  <g className="gear-spin">
                    <circle cx={n.x + W - 16} cy={TOP + 44} r={6} fill="none" stroke="var(--f-brand)" strokeWidth={2} />
                    {[0, 60, 120, 180, 240, 300].map((a) => (
                      <rect key={a} x={n.x + W - 17} y={TOP + 35.5} width={2} height={3} rx={0.6} fill="var(--f-brand)"
                        transform={`rotate(${a} ${n.x + W - 16} ${TOP + 44})`} />
                    ))}
                  </g>
                  <line x1={n.x + 12} x2={n.x + W - 12} y1={TOP + H - 7} y2={TOP + H - 7} stroke="var(--f-brand)" strokeWidth={3}
                    strokeLinecap="round" strokeDasharray="6 6" className="belt-move" />
                </g>
              )}
              {st === "done" && (
                <g className="stamp-pop" aria-hidden>
                  <circle cx={n.x + W - 15} cy={TOP + 44} r={7.5} fill="var(--f-good)" opacity={0.14} />
                  <path d={`M ${n.x + W - 19} ${TOP + 44} l 3 3 l 5.5 -6`} fill="none" stroke="var(--f-good)" strokeWidth={2}
                    strokeLinecap="round" strokeLinejoin="round" />
                </g>
              )}
              <title>{`${n.label}: ${word}${l1 ? ` — ${l1}` : ""}${l2 ? `, ${l2}` : ""}`}</title>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
