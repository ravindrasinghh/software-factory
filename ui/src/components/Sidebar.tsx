import type { RunSummary } from "../api";
import { cx, firstLine, relTime, runLook, TONE_TEXT } from "../format";
import { useNow } from "../hooks/misc";
import { Empty, Skeleton } from "./ui";

interface Props {
  runs: RunSummary[] | undefined;
  loading: boolean;
  selected: string | null;
  onSelect: (id: string) => void;
  open: boolean;
}

export function Sidebar({ runs, loading, selected, onSelect, open }: Props) {
  const now = useNow(true, 30_000);
  return (
    <aside
      className={cx(
        "fixed bottom-0 left-0 z-20 w-[300px] overflow-y-auto border-r border-line bg-bg/95 px-3 py-4 backdrop-blur transition-transform lg:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full",
      )}
      style={{ top: "var(--topbar-h)" }}
      aria-label="Runs"
    >
      <div className="mb-3 flex items-center justify-between px-2">
        <h2 className="section-title">Runs</h2>
        {runs && <span className="num text-xs text-dim">{runs.length}</span>}
      </div>
      {loading && !runs && (
        <div className="space-y-2 px-1">
          {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[72px]" />)}
        </div>
      )}
      {runs && runs.length === 0 && <Empty icon="🏭">No runs yet. Start one with “+ New run”.</Empty>}
      <ul className="space-y-1.5">
        {runs?.map((r) => {
          const look = runLook(r.state);
          const active = r.run_id === selected;
          return (
            <li key={r.run_id}>
              <button
                onClick={() => onSelect(r.run_id)}
                aria-current={active ? "true" : undefined}
                className={cx(
                  "group w-full rounded-xl border px-3 py-2.5 text-left transition-colors",
                  active ? "border-brand/60 bg-panel-2" : "border-transparent hover:border-line hover:bg-panel/70",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className={cx("shrink-0 text-sm", TONE_TEXT[look.tone], look.tone === "run" && "pulse")} title={look.word} aria-label={look.word}>
                      {look.icon}
                    </span>
                    <span className="num truncate text-[13px] font-medium">{r.run_id}</span>
                  </span>
                  <span className="shrink-0 text-[11px] text-dim">{relTime(r.started_at, now)}</span>
                </div>
                <div className="mt-1 truncate pl-6 text-xs text-agent">{r.repo_name}</div>
                <div className="mt-0.5 line-clamp-2 pl-6 text-xs leading-snug text-dim">{firstLine(r.feature, 120)}</div>
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
