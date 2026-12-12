import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { NewRunModal } from "./components/NewRunModal";
import { RunView } from "./components/RunView";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { Empty } from "./components/ui";
import { useHashRun } from "./hooks/misc";
import { usePoll } from "./hooks/usePoll";

function ApiDownBanner({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className="card mb-5 flex flex-wrap items-center justify-between gap-3 border-bad/50! bg-bad/10! px-5 py-4">
      <div className="text-sm">
        <span className="mr-2 font-semibold text-bad">✕ Offline</span>
        Factory API not reachable on :8600 — run <code className="num rounded bg-bg/60 px-1.5 py-0.5 text-brand">make api</code>
      </div>
      <button onClick={onRetry} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:bg-panel-2">↻ Retry</button>
    </div>
  );
}

export default function App() {
  const runs = usePoll(api.runs, "runs", 5000);
  const [selected, select] = useHashRun();
  const [modal, setModal] = useState(false);
  const [sidebar, setSidebar] = useState(false);

  // Default to the newest run when none is selected.
  const newest = runs.data?.[0]?.run_id;
  useEffect(() => {
    if (!selected && newest) {
      window.history.replaceState(null, "", `#/runs/${newest}`);
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    }
  }, [selected, newest]);

  const current = runs.data?.find((r) => r.run_id === selected);
  const apiDown = runs.error != null && (!(runs.error instanceof ApiError) || runs.error.status === 0 || runs.error.status >= 500);

  const onSelect = useCallback((id: string) => {
    select(id);
    setSidebar(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [select]);
  const closeModal = useCallback(() => setModal(false), []);
  const { reload } = runs;

  return (
    <>
      <TopBar run={current} onNewRun={() => setModal(true)} onToggleSidebar={() => setSidebar(!sidebar)} />
      <Sidebar runs={runs.data} loading={runs.loading} selected={selected} onSelect={onSelect} open={sidebar} />
      {sidebar && <div className="fixed inset-0 z-10 bg-black/40 lg:hidden" onClick={() => setSidebar(false)} aria-hidden />}

      <main className="px-4 pb-16 sm:px-6 lg:ml-[300px] lg:px-8" style={{ paddingTop: "calc(var(--topbar-h) + 24px)" }}>
        <div className="mx-auto max-w-[1500px]">
          {apiDown && <ApiDownBanner onRetry={reload} />}
          {runs.error && !apiDown && <div className="mb-5 text-sm text-bad">✕ {runs.error.message}</div>}
          {selected ? (
            <RunView key={selected} runId={selected} runs={runs.data} onSelect={onSelect} onRunState={reload} />
          ) : runs.data && runs.data.length === 0 ? (
            <div className="card p-10">
              <Empty icon="🏭">
                <div className="text-base text-ink">No runs yet</div>
                <div className="mt-1">Start the factory on a repository with <b className="text-brand">+ New run</b>.</div>
              </Empty>
            </div>
          ) : !apiDown ? (
            <div className="skeleton h-64" />
          ) : null}
        </div>
      </main>

      <NewRunModal
        open={modal}
        defaultRepo={runs.data?.[0]?.repo ?? ""}
        onClose={closeModal}
        onStarted={(id) => {
          setModal(false);
          reload();
          onSelect(id);
        }}
      />
    </>
  );
}
