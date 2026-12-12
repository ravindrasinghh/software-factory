import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { RunDetail } from "../api";
import { fmtDateTime } from "../format";

const LONG = 320;

export function FeatureCard({ run }: { run: RunDetail }) {
  const [open, setOpen] = useState(false);
  const long = run.feature.length > LONG;
  const text = long && !open ? `${run.feature.slice(0, LONG).trimEnd()}…` : run.feature;
  const meta: [string, string, string?][] = [
    ["Repo", run.repo_name, run.repo],
    ["Branch", run.branch ?? "–"],
    ["Model", run.model],
    ["Started", fmtDateTime(run.started_at), run.started_at],
  ];
  return (
    <section className="card p-5 sm:p-6">
      <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="section-title">Feature request</h2>
        <span className="num text-xs text-dim">run {run.run_id}</span>
        {(run.tickets?.length ? run.tickets : run.ticket ? [run.ticket] : []).filter((t) => t.url).map((t) => (
          <a
            key={t.url}
            href={t.url}
            target="_blank"
            rel="noreferrer"
            className="num inline-flex items-center gap-1 rounded-md border border-brand/40 bg-brand/10 px-2 py-0.5 text-xs font-semibold text-brand hover:underline"
            title={`Open ${t.key} in ${t.system === "github" ? "GitHub" : "Jira"}`}
          >
            {t.system === "github" ? "GitHub issue" : "Jira"} {t.key}
            <ExternalLink aria-hidden className="size-3" />
          </a>
        ))}
      </div>
      <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-ink">{text}</p>
      {long && (
        <button onClick={() => setOpen(!open)} className="mt-2 text-xs font-medium text-brand hover:underline" aria-expanded={open}>
          {open ? "Show less ▴" : "Show full request ▾"}
        </button>
      )}
      <dl className="mt-4 flex flex-wrap gap-x-6 gap-y-2 border-t border-line pt-4 text-xs">
        {meta.map(([k, v, title]) => (
          <div key={k} className="flex min-w-0 items-center gap-2">
            <dt className="text-dim">{k}</dt>
            <dd className="num max-w-[22rem] truncate rounded-md bg-panel-2 px-2 py-0.5 text-ink" title={title ?? v}>{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
