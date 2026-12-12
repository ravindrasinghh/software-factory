import { useState } from "react";
import { api, type RunDetail, type RunSummary } from "../../api";
import { cx, fmtDateTime, fmtInt, fmtK, fmtSecs, firstLine, runLook, TONE_TEXT, verdictLook } from "../../format";
import { usePoll } from "../../hooks/usePoll";
import { Collapsible, Empty, ErrorNote, Loading, Markdown } from "../ui";

export function StatusReportsTab({ run }: { run: RunDetail }) {
  const live = run.state === "running";
  const { data, error, loading, reload } = usePoll(() => api.statusReports(run.run_id), run.run_id, live ? 15000 : 0);
  if (loading && !data) return <Loading rows={4} />;
  if (error && !data) return <ErrorNote error={error} onRetry={reload} />;
  if (!data?.length) return <Empty icon="⏰">No status reports yet.</Empty>;
  return (
    <div className="space-y-2">
      {data.map((r, i) => (
        <Collapsible key={r.name} title={<span className="num">{r.name}</span>} defaultOpen={i === 0}>
          <Markdown text={r.content} />
        </Collapsible>
      ))}
    </div>
  );
}

export function TranscriptsTab({ run }: { run: RunDetail }) {
  const live = run.state === "running";
  const refs = usePoll(() => api.transcripts(run.run_id), run.run_id, live ? 10000 : 0);
  const [sel, setSel] = useState<string | null>(null);
  const list = refs.data ?? [];
  const current = sel && list.some((r) => r.id === sel) ? sel : list[list.length - 1]?.id ?? null;

  const tx = usePoll(
    () => (current ? api.transcript(run.run_id, current) : Promise.resolve(null)),
    `${run.run_id}|${current ?? ""}`,
    live && current === list[list.length - 1]?.id ? 10000 : 0,
  );

  if (refs.loading && !refs.data) return <Loading rows={4} />;
  if (refs.error && !refs.data) return <ErrorNote error={refs.error} onRetry={refs.reload} />;
  if (!list.length) return <Empty icon="🤖">No agent calls yet.</Empty>;

  const t = tx.data;
  const failedTools = t ? t.tools.filter((x) => x.status === "error").length : 0;

  return (
    <div className="grid gap-5 lg:grid-cols-[230px_1fr]">
      <nav aria-label="Agent calls" className="space-y-1">
        {list.map((r) => (
          <button
            key={r.id}
            onClick={() => setSel(r.id)}
            aria-current={r.id === current ? "true" : undefined}
            className={cx(
              "flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm",
              r.id === current ? "border-brand/60 bg-panel-2" : "border-transparent hover:border-line hover:bg-panel-2/50",
            )}
          >
            <span className="num text-xs text-dim">{String(r.n).padStart(2, "0")}</span>
            <span className="font-medium text-agent">{r.agent}</span>
            <span className="ml-auto text-xs text-dim">{r.stage}</span>
          </button>
        ))}
      </nav>
      <div className="min-w-0 space-y-4">
        {tx.loading && !t ? <Loading rows={6} /> : tx.error && !t ? <ErrorNote error={tx.error} onRetry={tx.reload} /> : t ? (
          <>
            <div className="grid grid-cols-3 gap-3">
              {[["Tool calls", fmtInt(t.tools.length), ""], ["Tokens", fmtInt(t.tokens), ""], ["Failed tools", String(failedTools), failedTools ? "text-bad" : ""]].map(([k, v, c]) => (
                <div key={k} className="rounded-xl border border-line bg-panel-2/60 p-3">
                  <div className="text-xs text-dim">{k}</div>
                  <div className={cx("num mt-1 text-xl font-semibold", c)}>{failedTools && k === "Failed tools" ? `✕ ${v}` : v}</div>
                </div>
              ))}
            </div>
            <Collapsible title="Prompt sent to the agent" right={<span className="num text-xs text-dim">{fmtInt(t.prompt.length)} chars</span>}>
              <pre className="num max-h-[420px] overflow-auto whitespace-pre-wrap text-[12px] leading-relaxed text-ink/90">{t.prompt || "(empty)"}</pre>
            </Collapsible>
            <div className="rounded-xl border border-line bg-panel/60 p-4">
              <h3 className="section-title mb-3">Agent’s final message</h3>
              {t.final_text ? <Markdown text={t.final_text} /> : <p className="text-sm italic text-dim">No text output.</p>}
            </div>
            <div className="rounded-xl border border-line bg-panel/60 p-4">
              <h3 className="section-title mb-3">Tool calls</h3>
              {t.tools.length === 0 ? <p className="text-sm text-dim">No tool calls.</p> : (
                <div className="max-h-[420px] overflow-auto">
                  <table className="w-full text-[13px]">
                    <thead className="sticky top-0 bg-panel">
                      <tr className="border-b border-line text-left text-xs text-dim">
                        <th className="py-2 pr-3 font-medium">Time</th>
                        <th className="py-2 pr-3 font-medium">Tool</th>
                        <th className="py-2 pr-3 font-medium">Target</th>
                        <th className="py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.tools.map((x, i) => (
                        <tr key={i} className="border-b border-line/40 last:border-0 align-top">
                          <td className="num py-1.5 pr-3 text-xs text-dim">{x.time}</td>
                          <td className="py-1.5 pr-3 font-medium">{x.tool}</td>
                          <td className="num max-w-[520px] break-all py-1.5 pr-3 text-xs text-ink/85">{x.target}</td>
                          <td className={cx("py-1.5 text-xs", x.status === "error" ? "text-bad" : x.status === "completed" ? "text-good" : "text-dim")}>
                            {x.status === "error" ? "✕ error" : x.status === "completed" ? "✓ completed" : x.status}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}

export function AllRunsTab({ runs, onSelect, selected }: { runs: RunSummary[] | undefined; onSelect: (id: string) => void; selected: string }) {
  if (!runs) return <Loading rows={5} />;
  if (!runs.length) return <Empty>No runs yet.</Empty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-xs text-dim">
            {["Run", "State", "Repo", "Feature", "Tests", "Fix", "Review", "Tokens", "Cost", "Time", "Started"].map((h) => (
              <th key={h} className="whitespace-nowrap py-2 pr-4 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => {
            const look = runLook(r.state);
            const v = verdictLook(r.review_verdict, r.state);
            return (
              <tr
                key={r.run_id}
                onClick={() => onSelect(r.run_id)}
                className={cx("cursor-pointer border-b border-line/50 last:border-0 hover:bg-panel-2/60", r.run_id === selected && "bg-panel-2/70")}
              >
                <td className="num whitespace-nowrap py-2 pr-4">
                  <a href={`#/runs/${r.run_id}`} className="hover:text-brand" onClick={(e) => e.stopPropagation()}>{r.run_id}</a>
                </td>
                <td className={cx("whitespace-nowrap py-2 pr-4 font-medium", TONE_TEXT[look.tone])}>{look.icon} {look.word}</td>
                <td className="whitespace-nowrap py-2 pr-4 text-agent">{r.repo_name}</td>
                <td className="max-w-[320px] truncate py-2 pr-4 text-dim" title={r.feature}>{firstLine(r.feature, 80)}</td>
                <td className="num whitespace-nowrap py-2 pr-4">{r.tests_baseline ?? "–"} → {r.tests_current ?? "–"}</td>
                <td className="num py-2 pr-4">{r.fix_attempts}</td>
                <td className={cx("whitespace-nowrap py-2 pr-4", TONE_TEXT[v.tone])}>{v.icon} {v.word}</td>
                <td className="num py-2 pr-4">{fmtK(r.tokens_total)}</td>
                <td className="num py-2 pr-4">${r.cost.toFixed(2)}</td>
                <td className="num whitespace-nowrap py-2 pr-4">{fmtSecs(r.elapsed_s)}</td>
                <td className="whitespace-nowrap py-2 text-dim">{fmtDateTime(r.started_at)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
