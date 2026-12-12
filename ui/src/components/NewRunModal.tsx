import { useEffect, useState, type FormEvent } from "react";
import { Play } from "lucide-react";
import { api } from "../api";
import { Button } from "@/components/shadcn/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/shadcn/dialog";
import { Input } from "@/components/shadcn/input";
import { Label } from "@/components/shadcn/label";
import { Textarea } from "@/components/shadcn/textarea";

interface Props { open: boolean; defaultRepo: string; onClose: () => void; onStarted: (id: string) => void }

export function NewRunModal({ open, defaultRepo, onClose, onStarted }: Props) {
  const [repo, setRepo] = useState(defaultRepo);
  const [feature, setFeature] = useState("");
  const [ticket, setTicket] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setTouched(false);
    setRepo((r) => r || defaultRepo);
  }, [open, defaultRepo]);

  const repoErr = !repo.trim() ? "Enter the repository path." : !repo.trim().startsWith("/") && !repo.trim().startsWith("~") ? "Use an absolute path." : null;
  const ticketKey = ticket.trim().toUpperCase();
  const ticketErr = ticketKey && !/^[A-Z][A-Z0-9_]+-\d+$/.test(ticketKey) ? "Use a Jira key like KAN-7." : null;
  const featErr = ticketKey ? null : feature.trim().length < 10 ? "Describe the feature, or give a Jira ticket." : null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (repoErr || featErr || ticketErr) return;
    setBusy(true);
    setError(null);
    try {
      const { run_id } = await api.startRun(repo.trim(), feature.trim(), ticketKey);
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
            <DialogDescription>The factory branches the repo, writes tests first, then codes until the gate is green.</DialogDescription>
          </DialogHeader>

          <div className="grid gap-2">
            <Label htmlFor="repo">Repository path</Label>
            <Input
              id="repo"
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              placeholder="/path/to/repo"
              spellCheck={false}
              aria-invalid={touched && !!repoErr}
              className="num h-10"
            />
            {touched && repoErr && <p className="text-xs text-bad">✕ {repoErr}</p>}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="ticket">Jira ticket <span className="font-normal text-dim">(optional — the factory reads the feature from it)</span></Label>
            <Input
              id="ticket"
              value={ticket}
              onChange={(e) => setTicket(e.target.value)}
              placeholder="KAN-7"
              spellCheck={false}
              aria-invalid={touched && !!ticketErr}
              className="num h-10"
            />
            {touched && ticketErr && <p className="text-xs text-bad">✕ {ticketErr}</p>}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="feature">Feature request {ticketKey && <span className="font-normal text-dim">(not needed with a ticket)</span>}</Label>
            <Textarea
              id="feature"
              autoFocus
              disabled={!!ticketKey}
              value={feature}
              onChange={(e) => setFeature(e.target.value)}
              rows={7}
              placeholder="Describe the feature to build, with acceptance details…"
              aria-invalid={touched && !!featErr}
              className="min-h-40 resize-y leading-relaxed"
            />
            <div className="flex justify-between text-xs">
              <span className="text-bad">{touched && featErr ? `✕ ${featErr}` : ""}</span>
              <span className="num text-dim">{feature.trim().length} chars</span>
            </div>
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
