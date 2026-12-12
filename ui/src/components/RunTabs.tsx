import { useState } from "react";
import { AlarmClock, BookOpenText, Bot, ClipboardList, FileText, FlaskConical, FolderKanban, GitCompareArrows, SearchCheck, type LucideIcon } from "lucide-react";
import type { RunDetail, RunSummary } from "../api";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/shadcn/tabs";
import { DiffTab, MarkdownArtifact, ReviewTab } from "./tabs/ArtifactTabs";
import { AllRunsTab, StatusReportsTab, TranscriptsTab } from "./tabs/RunTabs";

const TABS: { id: string; label: string; icon: LucideIcon }[] = [
  { id: "plan", label: "Plan", icon: ClipboardList },
  { id: "tests", label: "Tests", icon: FlaskConical },
  { id: "review", label: "Review", icon: SearchCheck },
  { id: "diff", label: "Diff", icon: GitCompareArrows },
  { id: "docs", label: "Docs", icon: BookOpenText },
  { id: "report", label: "Report", icon: FileText },
  { id: "status", label: "Status reports", icon: AlarmClock },
  { id: "transcripts", label: "Transcripts", icon: Bot },
  { id: "runs", label: "All runs", icon: FolderKanban },
];

interface Props { run: RunDetail; runs: RunSummary[] | undefined; onSelect: (id: string) => void }

export function RunTabs({ run, runs, onSelect }: Props) {
  const [tab, setTab] = useState("plan");

  return (
    <section className="card overflow-hidden">
      <Tabs value={tab} onValueChange={setTab} className="gap-0">
        <div className="overflow-x-auto border-b border-line px-3 pt-2">
          <TabsList variant="line" aria-label="Run details" className="h-11">
            {TABS.map(({ id, label, icon: Icon }) => (
              <TabsTrigger
                key={id}
                value={id}
                className="h-10 flex-none px-3.5 after:bg-primary data-[state=active]:text-foreground"
              >
                <Icon aria-hidden />
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
        </div>
        <div className="p-5 sm:p-6">
          <TabsContent value="plan">
            <MarkdownArtifact key={run.run_id} run={run} names={["PLAN.md"]} missing="The planner has not written PLAN.md yet." />
          </TabsContent>
          <TabsContent value="tests">
            <div className="space-y-4">
              {run.test_files.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {run.test_files.map((f) => (
                    <span key={f} className="num rounded-md border border-line bg-panel-2 px-2 py-0.5 text-xs">{f}</span>
                  ))}
                </div>
              )}
              <MarkdownArtifact key={run.run_id} run={run} names={["TESTS.md"]} missing="The test-writer has not written TESTS.md yet." />
            </div>
          </TabsContent>
          <TabsContent value="review"><ReviewTab key={run.run_id} run={run} /></TabsContent>
          <TabsContent value="diff"><DiffTab key={run.run_id} run={run} /></TabsContent>
          <TabsContent value="docs">
            <div className="space-y-4">
              {run.docs_files?.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {run.docs_files.map((f) => (
                    <span key={f} className="num rounded-md border border-line bg-panel-2 px-2 py-0.5 text-xs">{f}</span>
                  ))}
                </div>
              )}
              <MarkdownArtifact key={run.run_id} run={run} names={["DOCS.md"]} missing="The docs agent has not run yet — it documents the change after review." />
            </div>
          </TabsContent>
          <TabsContent value="report">
            <MarkdownArtifact key={run.run_id} run={run} names={["run/REPORT.md", "run/STATUS.md", "REPORT.md"]} missing="No report yet — it is written when the run finishes." />
          </TabsContent>
          <TabsContent value="status"><StatusReportsTab key={run.run_id} run={run} /></TabsContent>
          <TabsContent value="transcripts"><TranscriptsTab key={run.run_id} run={run} /></TabsContent>
          <TabsContent value="runs"><AllRunsTab runs={runs} onSelect={onSelect} selected={run.run_id} /></TabsContent>
        </div>
      </Tabs>
    </section>
  );
}
