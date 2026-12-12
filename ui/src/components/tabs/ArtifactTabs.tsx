import { useState } from "react";
import { api, ApiError, type RunDetail } from "../../api";
import { verdictLook } from "../../format";
import { usePoll } from "../../hooks/usePoll";
import { Collapsible, Empty, ErrorNote, Loading, Markdown, Pill } from "../ui";

const LIVE_MS = 8000;

/** Fetch an artifact; 404 → null (not written yet). Tries names in order. */
async function fetchFirst(runId: string, names: string[]): Promise<{ name: string; text: string } | null> {
  for (const name of names) {
    try {
      return { name, text: await api.artifact(runId, name) };
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) continue;
      throw e;
    }
  }
  return null;
}

function useArtifact(run: RunDetail, names: string[]) {
  const live = run.state === "running";
  return usePoll(() => fetchFirst(run.run_id, names), `${run.run_id}|${names.join(",")}`, live ? LIVE_MS : 0);
}

export function MarkdownArtifact({ run, names, missing }: { run: RunDetail; names: string[]; missing: string }) {
  const { data, error, loading, reload } = useArtifact(run, names);
  if (loading && data === undefined) return <Loading rows={6} />;
  if (error && !data) return <ErrorNote error={error} onRetry={reload} />;
  if (!data) return <Empty icon="📄">{missing}</Empty>;
  return (
    <div>
      <div className="num mb-3 text-xs text-dim">{data.name}</div>
      <Markdown text={data.text} />
    </div>
  );
}

export function ReviewTab({ run }: { run: RunDetail }) {
  const review = useArtifact(run, ["REVIEW.md"]);
  const arb = useArtifact(run, ["ARBITRATION.md"]);
  const disputes = useArtifact(run, ["DISPUTES.md"]);
  if (review.loading && review.data === undefined) return <Loading rows={6} />;
  if (review.error && !review.data) return <ErrorNote error={review.error} onRetry={review.reload} />;
  const text = review.data?.text;
  const verdict = run.review_verdict ?? (text ? (text.includes("VERDICT: APPROVE") ? "APPROVE" : "CHANGES_REQUESTED") : null);
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-3">
        <span className="text-sm text-dim">Verdict</span>
        <Pill look={verdictLook(verdict)} />
      </div>
      {text ? <Markdown text={text} /> : <Empty icon="🔎">The reviewer has not written REVIEW.md yet.</Empty>}
      {disputes.data && (
        <Collapsible title="Disputed tests (DISPUTES.md)">
          <Markdown text={disputes.data.text} />
        </Collapsible>
      )}
      {arb.data && (
        <Collapsible title="QA arbitration (ARBITRATION.md)" defaultOpen>
          <Markdown text={arb.data.text} />
        </Collapsible>
      )}
    </div>
  );
}

const DIFF_CAP = 3000;

function lineClass(l: string): string {
  if (l.startsWith("diff --git")) return "mt-3 border-t border-line bg-panel-2 font-semibold text-ink";
  if (l.startsWith("+++") || l.startsWith("---")) return "text-dim font-semibold";
  if (l.startsWith("@@")) return "bg-agent/10 text-agent";
  if (l.startsWith("+")) return "bg-good/12 text-[var(--f-diff-add)]";
  if (l.startsWith("-")) return "bg-bad/12 text-[var(--f-diff-del)]";
  if (l.startsWith("index ") || l.startsWith("new file") || l.startsWith("deleted file")) return "text-dim";
  return "text-ink/85";
}

export function DiffTab({ run }: { run: RunDetail }) {
  const { data, error, loading, reload } = useArtifact(run, ["DIFF.patch"]);
  const [all, setAll] = useState(false);
  if (loading && data === undefined) return <Loading rows={8} />;
  if (error && !data) return <ErrorNote error={error} onRetry={reload} />;
  if (!data || !data.text.trim()) return <Empty icon="±">No diff yet.</Empty>;
  const lines = data.text.split("\n");
  const shown = all ? lines : lines.slice(0, DIFF_CAP);
  const adds = lines.filter((l) => l.startsWith("+") && !l.startsWith("+++")).length;
  const dels = lines.filter((l) => l.startsWith("-") && !l.startsWith("---")).length;
  const files = lines.filter((l) => l.startsWith("diff --git")).length;
  return (
    <div>
      <div className="num mb-3 flex gap-4 text-xs">
        <span className="text-dim">{files} file{files === 1 ? "" : "s"}</span>
        <span className="text-good">+{adds} added</span>
        <span className="text-bad">−{dels} removed</span>
      </div>
      <pre className="num max-h-[640px] overflow-auto rounded-xl border border-line bg-[var(--f-code-bg)] py-2 text-[12.5px] leading-[1.55]">
        {shown.map((l, i) => (
          <div key={i} className={`whitespace-pre px-4 ${lineClass(l)}`}>{l || " "}</div>
        ))}
      </pre>
      {lines.length > DIFF_CAP && !all && (
        <button onClick={() => setAll(true)} className="mt-2 text-xs text-brand hover:underline">
          Show all {lines.length.toLocaleString()} lines
        </button>
      )}
    </div>
  );
}
