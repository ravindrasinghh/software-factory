import type { ReactNode } from "react";
import type { RawGate, RunDetail } from "../api";
import { cx, fmtK, fmtSecs, TONE_TEXT, verdictLook } from "../format";
import { runElapsed } from "./TopBar";

const failing = (g: RawGate | null): number | null =>
  g && Object.keys(g).length ? (g.failed ?? 0) + (g.errors ?? 0) : null;

function Tile({ label, value, hint, valueClass }: { label: string; value: ReactNode; hint: ReactNode; valueClass?: string }) {
  return (
    <div className="card flex min-h-[112px] flex-col justify-between p-4">
      <div className="text-xs font-medium text-dim">{label}</div>
      <div className={cx("num mt-1 text-[26px] font-semibold leading-tight tracking-tight", valueClass)}>{value}</div>
      <div className="mt-1 text-xs text-dim">{hint}</div>
    </div>
  );
}

export function Kpis({ run, now }: { run: RunDetail; now: number }) {
  const base = run.baseline;
  const passing = run.tests_current;
  const delta = passing != null && run.tests_baseline != null ? passing - run.tests_baseline : null;
  const redFail = failing(run.red);
  const nowFail = failing(run.latest_gate);
  const verdict = verdictLook(run.review_verdict, run.state);
  const t = run.tokens;

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Tile
        label="Tests passing"
        value={passing ?? "–"}
        hint={
          delta != null && delta !== 0 ? (
            <span>
              <span className={delta > 0 ? "text-good" : "text-bad"}>{delta > 0 ? "▲ +" : "▼ "}{delta}</span> vs baseline {run.tests_baseline}
            </span>
          ) : `baseline ${base?.passed ?? run.tests_baseline ?? "–"}`
        }
      />
      <Tile
        label="Red → green"
        value={
          <span>
            <span className={redFail ? "text-bad" : undefined}>{redFail ?? "–"}</span>
            <span className="mx-1.5 text-dim">→</span>
            <span className={nowFail === 0 ? "text-good" : nowFail ? "text-bad" : undefined}>{nowFail ?? "–"}</span>
          </span>
        }
        hint="failing at red gate → latest gate"
      />
      <Tile label="Fix attempts" value={run.fix_attempts} hint={`guardrail reverts: ${run.guardrail_reverts}`} />
      <Tile
        label="Review verdict"
        value={<span className="text-[20px]"><span aria-hidden>{verdict.icon} </span>{verdict.word}</span>}
        valueClass={TONE_TEXT[verdict.tone]}
        hint="from the reviewer agent"
      />
      <Tile
        label="Tokens"
        value={fmtK(t.input + t.output)}
        hint={`in ${fmtK(t.input)} · out ${fmtK(t.output)} · ${run.agent_calls} calls`}
      />
      <Tile label="Cost" value={`$${run.cost.toFixed(2)}`} hint={`elapsed ${fmtSecs(runElapsed(run, now))}`} />
    </div>
  );
}
