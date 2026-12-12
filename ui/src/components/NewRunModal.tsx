import { useEffect, useState, type FormEvent } from "react";
import { Play } from "lucide-react";
import { api } from "../api";
import { Button } from "@/components/shadcn/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/shadcn/dialog";
import { Input } from "@/components/shadcn/input";
import { Label } from "@/components/shadcn/label";
import { Switch } from "@/components/shadcn/switch";
import { Textarea } from "@/components/shadcn/textarea";

interface Props { open: boolean; defaultRepo: string; onClose: () => void; onStarted: (id: string) => void }

const GITHUB = /^(https:\/\/github\.com\/)?[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+?(\.git)?\/?$/;

export function NewRunModal({ open, defaultRepo, onClose, onStarted }: Props) {
  const [repo, setRepo] = useState("");
  const [feature, setFeature] = useState("");
  const [createIssue, setCreateIssue] = useState(true);
  const [createJira, setCreateJira] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setTouched(false);
    setRepo((r) => r || (defaultRepo.startsWith("/") ? "" : defaultRepo));
  }, [open, defaultRepo]);

  const value = repo.trim();
  const isLocal = value.startsWith("/") || value.startsWith("~");
  const isGithub = !isLocal && GITHUB.test(value);
  const repoErr = !value ? "Enter the GitHub repository URL." : !isLocal && !isGithub ? "Use https://github.com/owner/repo.git, owner/repo, or a local path." : null;
  const featErr = feature.trim().length < 10 ? "Describe what to build (at least 10 characters)." : null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (repoErr || featErr) return;
    setBusy(true);
    setError(null);
    try {
      const { run_id } = await api.startRun(value, feature.trim(), { createIssue: isGithub && createIssue, createJira });
      setFeature("");
      onStarted(run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="border-line bg-panel sm:max-w-xl">
        <form onSubmit={submit} noValidate className="grid gap-5">
          <DialogHeader>
            <DialogTitle>Start a new run</DialogTitle>
            <DialogDescription>
              The factory clones the repository, writes tests first, codes until the gate is green and pushes to main.
              The GitHub token comes from <code className="num text-xs">.env</code> (GITHUB_TOKEN), never from this form.
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-2">
            <Label htmlFor="repo">GitHub repository</Label>
            <Input
              id="repo"
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              placeholder="https://github.com/owner/repo.git"
              spellCheck={false}
              autoComplete="off"
              aria-invalid={touched && !!repoErr}
              className="num h-10"
            />
            {touched && repoErr
              ? <p className="text-xs text-bad">✕ {repoErr}</p>
              : <p className="text-xs text-dim">{isLocal ? "Local repository: works on a factory/<feature> branch, no push." : "Private repositories work: the factory uses the token in .env."}</p>}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="feature">Prompt</Label>
            <Textarea
              id="feature"
              autoFocus
              value={feature}
              onChange={(e) => setFeature(e.target.value)}
              rows={7}
              placeholder="What should the factory build? Paste the problem statement, with acceptance details…"
              aria-invalid={touched && !!featErr}
              className="min-h-40 resize-y leading-relaxed"
            />
            <div className="flex justify-between text-xs">
              <span className="text-bad">{touched && featErr ? `✕ ${featErr}` : ""}</span>
              <span className="num text-dim">{feature.trim().length} chars</span>
            </div>
          </div>

          <div className="grid gap-3 rounded-lg border border-line bg-panel-2/60 p-3">
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-dim">Track it</span>
            <label className="flex items-center justify-between gap-3 text-sm">
              <span>Open a GitHub issue in the repository <span className="text-dim">(comments per stage, closed when done)</span></span>
              <Switch checked={createIssue && !isLocal} disabled={isLocal} onCheckedChange={setCreateIssue} aria-label="Open a GitHub issue" />
            </label>
            <label className="flex items-center justify-between gap-3 text-sm">
              <span>Open a Jira ticket <span className="text-dim">(moved to In Progress, then Done)</span></span>
              <Switch checked={createJira} onCheckedChange={setCreateJira} aria-label="Open a Jira ticket" />
            </label>
          </div>

          {error && <div role="alert" className="rounded-lg border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">✕ {error}</div>}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy} className="font-semibold">
              <Play aria-hidden />
              {busy ? "Starting…" : "Run factory"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
