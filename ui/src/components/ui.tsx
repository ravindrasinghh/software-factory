import { useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cx, TONE_TEXT, type StatusLook } from "../format";
import { Switch } from "@/components/shadcn/switch";

export function StatusText({ look, className }: { look: Pick<StatusLook, "icon" | "word" | "tone">; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 font-medium", TONE_TEXT[look.tone], className)}>
      <span aria-hidden className={cx(look.tone === "run" && "pulse")}>{look.icon}</span>
      <span>{look.word}</span>
    </span>
  );
}

const PILL_TONE: Record<StatusLook["tone"], string> = {
  good: "border-good/40 bg-good/10 text-good",
  bad: "border-bad/40 bg-bad/10 text-bad",
  warn: "border-warn/40 bg-warn/10 text-warn",
  run: "border-brand/50 bg-brand/10 text-brand",
  muted: "border-line bg-panel-2 text-dim",
};

export function Pill({ look, children, className }: { look: Pick<StatusLook, "icon" | "word" | "tone">; children?: ReactNode; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[13px] font-semibold", PILL_TONE[look.tone], className)}>
      <span aria-hidden className={cx(look.tone === "run" && "pulse")}>{look.icon}</span>
      {look.word}
      {children}
    </span>
  );
}

export function Section({ title, right, children, className }: { title: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("card p-5", className)}>
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="section-title">{title}</h2>
        {right}
      </header>
      {children}
    </section>
  );
}

export function Empty({ children, icon = "○" }: { children: ReactNode; icon?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line px-6 py-10 text-center text-sm text-dim">
      <span aria-hidden className="text-2xl opacity-60">{icon}</span>
      <div>{children}</div>
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("skeleton", className)} aria-hidden />;
}

export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className={cx("h-4", i % 2 ? "w-2/3" : "w-full")} />)}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between gap-3 rounded-xl border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-bad">
      <span><span aria-hidden>✕ </span>{error.message}</span>
      {onRetry && <button onClick={onRetry} className="rounded-lg border border-bad/40 px-3 py-1 text-xs hover:bg-bad/15">Retry</button>}
    </div>
  );
}

export function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  const id = `toggle-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <span className="inline-flex select-none items-center gap-2 text-xs text-dim">
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
      <label htmlFor={id} className="cursor-pointer">{label}</label>
    </span>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border border-line bg-panel-2 p-0.5 text-xs">
      {options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx("rounded-md px-2.5 py-1 font-medium transition-colors", value === o.value ? "bg-panel text-ink shadow" : "text-dim hover:text-ink")}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Collapsible block with a chevron. */
export function Collapsible({ title, children, defaultOpen = false, right }: { title: ReactNode; children: ReactNode; defaultOpen?: boolean; right?: ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-panel/60">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm font-medium hover:bg-panel-2/60"
      >
        <span className="flex items-center gap-2">
          <span aria-hidden className={cx("inline-block text-dim transition-transform", open && "rotate-90")}>▸</span>
          {title}
        </span>
        {right}
      </button>
      {open && <div className="border-t border-line px-4 py-4">{children}</div>}
    </div>
  );
}

/** Floating tooltip positioned relative to a `relative` container. */
export interface TipState { x: number; y: number; content: ReactNode }

export function Tip({ tip }: { tip: TipState | null }) {
  if (!tip) return null;
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute z-20 max-w-xs -translate-x-1/2 -translate-y-full rounded-lg border border-line bg-[var(--f-tip)] px-3 py-2 text-xs text-ink shadow-xl"
      style={{ left: tip.x, top: tip.y - 10 }}
    >
      {tip.content}
    </div>
  );
}
