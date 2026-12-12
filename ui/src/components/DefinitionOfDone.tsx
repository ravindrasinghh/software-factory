import { CircleCheck, CircleX } from "lucide-react";
import type { RunDetail } from "../api";
import { Section } from "./ui";

/** Definition of Done: computed by the orchestrator at publish time from real run data (not an LLM's claim). */
export function DefinitionOfDone({ run }: { run: RunDetail }) {
  const items = run.definition_of_done ?? [];
  const done = items.filter((i) => i.ok).length;
  const right = items.length ? (
    <span className={done === items.length ? "text-sm font-semibold text-good" : "text-sm font-semibold text-warn"}>
      {done}/{items.length} met
    </span>
  ) : null;

  return (
    <Section title="Definition of Done" right={right}>
      {items.length === 0 ? (
        <p className="text-sm text-dim">
          {run.state === "running"
            ? "Checked automatically when the run publishes."
            : "Not recorded for this run (it predates the Definition of Done check)."}
        </p>
      ) : (
        <ul className="grid gap-x-8 gap-y-2.5 md:grid-cols-2">
          {items.map((i) => (
            <li key={i.item} className="flex items-start gap-2.5 text-sm">
              {i.ok
                ? <CircleCheck aria-label="Met" className="mt-0.5 size-4 shrink-0 text-good" />
                : <CircleX aria-label="Not met" className="mt-0.5 size-4 shrink-0 text-bad" />}
              <span>{i.item}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-xs text-dim">Every item is computed from the run's own data (gates, commits, review verdict), never from an agent's claim.</p>
    </Section>
  );
}
