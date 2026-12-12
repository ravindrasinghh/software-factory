import { CircleCheck, CircleMinus, CircleX } from "lucide-react";
import type { RunDetail } from "../api";
import { fmtSecs } from "../format";
import { Section } from "./ui";

/** Deploy + smoke test: the app started on a free local port, health-checked, probed, then stopped. */
export function DeployCard({ run }: { run: RunDetail }) {
  const d = run.deploy;
  const right = d ? (
    d.ok === null ? <span className="text-sm font-semibold text-dim">– Skipped</span>
      : d.ok ? <span className="text-sm font-semibold text-good">✓ Healthy</span>
        : <span className="text-sm font-semibold text-bad">✕ Failed</span>
  ) : null;
  return (
    <Section title="Smoke test" right={right}>
      {!d ? (
        <p className="text-sm text-dim">
          {run.state === "running" ? "Runs after docs: builds the app, boots it on a free local port and probes it." : "Not recorded for this run."}
        </p>
      ) : (
        <div className="space-y-3 text-sm">
          <p className="flex items-start gap-2">
            {d.ok === null ? <CircleMinus aria-hidden className="mt-0.5 size-4 shrink-0 text-dim" />
              : d.ok ? <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-good" />
                : <CircleX aria-hidden className="mt-0.5 size-4 shrink-0 text-bad" />}
            <span>{d.reason}{d.seconds != null && <span className="num text-dim"> · {fmtSecs(d.seconds)}</span>}</span>
          </p>
          {(d.checks?.length ?? 0) > 0 && (
            <table className="num w-full text-xs">
              <thead>
                <tr className="border-b border-line text-left text-dim">
                  <th className="py-1.5 pr-3 font-medium">Check</th>
                  <th className="py-1.5 pr-3 font-medium">Expected</th>
                  <th className="py-1.5 pr-3 font-medium">Got</th>
                  <th className="py-1.5 font-medium">Result</th>
                </tr>
              </thead>
              <tbody>
                {d.checks!.map((c) => (
                  <tr key={`${c.method} ${c.path}`} className="border-b border-line/60 last:border-0">
                    <td className="py-1.5 pr-3">{c.method} {c.path}</td>
                    <td className="py-1.5 pr-3">{c.expect.join(" / ")}</td>
                    <td className="py-1.5 pr-3">{c.status ?? "no response"}</td>
                    <td className={c.ok ? "py-1.5 text-good" : "py-1.5 text-bad"}>{c.ok ? "✓ pass" : "✕ fail"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="text-xs text-dim">Local boot on 127.0.0.1 with the project's own start command, stopped after the checks. In production the same checks run against a preview environment.</p>
        </div>
      )}
    </Section>
  );
}
