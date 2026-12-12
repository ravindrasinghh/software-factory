import type { RunSummary } from "../api";
import { fmtSecs, parseTs, runLook } from "../format";
import { useNow, useTheme } from "../hooks/misc";
import { Menu, Moon, Plus, Sun, Timer } from "lucide-react";
import { Button } from "@/components/shadcn/button";
import { FactoryMark } from "./FactoryMark";
import { Pill } from "./ui";

export function runElapsed(run: Pick<RunSummary, "state" | "started_at" | "elapsed_s">, now: number): number {
  if (run.state !== "running") return run.elapsed_s;
  const start = parseTs(run.started_at);
  return start == null ? run.elapsed_s : Math.max(run.elapsed_s, (now - start) / 1000);
}

export function TopBar({ run, onNewRun, onToggleSidebar }: { run: RunSummary | undefined; onNewRun: () => void; onToggleSidebar: () => void }) {
  const now = useNow(run?.state === "running");
  const [theme, toggleTheme] = useTheme();
  return (
    <header
      className="fixed inset-x-0 top-0 z-30 flex items-center justify-between gap-4 bg-bg/90 px-4 backdrop-blur-md sm:px-6"
      style={{ height: "var(--topbar-h)" }}
    >
      <div className="flex min-w-0 items-center gap-3">
        <Button variant="outline" size="icon-sm" onClick={onToggleSidebar} className="lg:hidden" aria-label="Toggle run list">
          <Menu />
        </Button>
        <FactoryMark working={run?.state === "running"} />
        <div className="min-w-0">
          <div className="font-heading truncate text-xl font-extrabold tracking-tight">
            Bedrock <span className="text-brand">Factory</span>
          </div>
          <div className="hidden truncate text-xs text-dim sm:block">Autonomous agents · deterministic pipeline · open models</div>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        {run && (
          <>
            <Pill look={runLook(run.state)} className="hidden sm:inline-flex" />
            <span className="num hidden rounded-full border border-line bg-panel-2 px-3 py-1 text-[13px] text-ink sm:inline-block" title="Elapsed">
              <Timer aria-hidden className="mr-1 inline size-3.5 -translate-y-px" />{fmtSecs(runElapsed(run, now))}
            </span>
          </>
        )}
        <Button
          variant="outline"
          size="icon"
          onClick={toggleTheme}
          aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          title={theme === "dark" ? "Light theme" : "Dark theme"}
          className="border-line bg-panel text-dim hover:text-ink"
        >
          {theme === "dark" ? <Sun /> : <Moon />}
        </Button>
        <Button onClick={onNewRun} className="font-semibold">
          <Plus aria-hidden />
          New run
        </Button>
      </div>
      <div aria-hidden className={`hazard absolute inset-x-0 bottom-0 h-[5px] ${run?.state === "running" ? "moving" : ""}`} />
    </header>
  );
}
