import { useCallback, useEffect, useRef } from "react";
import { api, ApiError, type RunSummary } from "../api";
import { useNow } from "../hooks/misc";
import { usePoll } from "../hooks/usePoll";
import { useEventStream } from "../hooks/useEventStream";
import { ActivityFeed } from "./ActivityFeed";
import { AgentFlow } from "./AgentFlow";
import { AgentTable } from "./AgentTable";
import { DefinitionOfDone } from "./DefinitionOfDone";
import { DeployCard } from "./DeployCard";
import { FeatureCard } from "./FeatureCard";
import { FloorStrip } from "./FloorStrip";
import { GateChart } from "./GateChart";
import { Kpis } from "./Kpis";
import { RunTabs } from "./RunTabs";
import { Stepper } from "./Stepper";
import { Timeline } from "./Timeline";
import { Empty, ErrorNote, Section, Skeleton } from "./ui";

interface Props {
  runId: string;
  runs: RunSummary[] | undefined;
  onSelect: (id: string) => void;
  onRunState: () => void;
}

export function RunView({ runId, runs, onSelect, onRunState }: Props) {
  // Poll detail every 5 s while running (stage timers, agent stats); refetch on SSE `state` events.
  const summaryState = runs?.find((r) => r.run_id === runId)?.state;
  const detail = usePoll(() => api.run(runId), runId, summaryState === "running" || !summaryState ? 5000 : 0);
  const run = detail.data?.run_id === runId ? detail.data : undefined;
  const live = run?.state === "running";
  const now = useNow(live);

  const { reload } = detail;
  const onState = useCallback(() => {
    reload();
    onRunState();
  }, [reload, onRunState]);
  const { events, mode } = useEventStream(run ? runId : null, live, onState);

  // When the sidebar summary says the state changed (e.g. finished), refresh detail once.
  const lastState = useRef(summaryState);
  useEffect(() => {
    if (summaryState && lastState.current && summaryState !== lastState.current) reload();
    lastState.current = summaryState;
  }, [summaryState, reload]);

  if (detail.error && !run) {
    if (detail.error instanceof ApiError && detail.error.status === 404) {
      return (
        <Empty icon="⏳">
          Run <span className="num">{runId}</span> has no state yet — waiting for it to start (checking every 5 s).
        </Empty>
      );
    }
    return <ErrorNote error={detail.error} onRetry={detail.reload} />;
  }
  if (!run) {
    return (
      <div className="space-y-5" role="status" aria-label="Loading run">
        <Skeleton className="h-36" />
        <Skeleton className="h-40" />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">{[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-28" />)}</div>
        <Skeleton className="h-80" />
      </div>
    );
  }

  const arbitrated = events.some((e) => e.kind === "arbitration");

  return (
    <div className="space-y-5">
      <FloorStrip run={run} />
      <FeatureCard run={run} />
      <Stepper stages={run.stages} now={now} runState={run.state} />
      <Kpis run={run} now={now} />

      <Section title="Agent flow" right={<span className="text-xs text-dim">Explorer → Planner → Test-writer → Coder ⇄ Gate → Reviewer → Docs → Smoke test → Publish</span>}>
        <AgentFlow run={run} arbitrated={arbitrated} />
        <div className="mt-4 border-t border-line pt-4">
          <AgentTable agents={run.agents} />
        </div>
      </Section>

      <div className="grid gap-5 2xl:grid-cols-2">
        <Section title="Agent timeline">
          <Timeline run={run} now={now} />
        </Section>
        <Section title="Test gates">
          <GateChart gates={run.gates} />
        </Section>
      </div>

      <div className="grid gap-5 2xl:grid-cols-2">
        <DefinitionOfDone run={run} />
        <DeployCard run={run} />
      </div>

      <ActivityFeed events={events} mode={mode} />

      <RunTabs run={run} runs={runs} onSelect={onSelect} />
    </div>
  );
}
