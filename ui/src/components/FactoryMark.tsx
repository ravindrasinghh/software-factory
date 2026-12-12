/** The factory mark: a small plant with a chimney; the gear turns and smoke rises while a run is working. */
export function FactoryMark({ working }: { working: boolean }) {
  return (
    <svg viewBox="0 0 40 32" width="34" height="28" aria-hidden className="shrink-0">
      {working && (
        <>
          <circle className="smoke" cx="31" cy="5" r="2.4" fill="var(--f-dim)" opacity="0.5" />
          <circle className="smoke smoke-2" cx="32.5" cy="5" r="2" fill="var(--f-dim)" opacity="0.5" />
        </>
      )}
      <path d="M2 30V16l8 5v-5l8 5v-5l8 5V8h8v22z" fill="var(--f-brand)" opacity="0.92" />
      <rect x="2" y="29" width="36" height="2" rx="1" fill="var(--f-ink)" opacity="0.8" />
      <g className={working ? "gear-spin" : undefined}>
        <circle cx="14" cy="24" r="4" fill="none" stroke="#16181D" strokeWidth="1.6" />
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <rect key={a} x="13.3" y="18.6" width="1.4" height="2" rx="0.4" fill="#16181D" transform={`rotate(${a} 14 24)`} />
        ))}
      </g>
      <rect x="27" y="14" width="3" height="3" rx="0.6" fill="#16181D" opacity="0.85" />
      <rect x="27" y="20" width="3" height="3" rx="0.6" fill="#16181D" opacity="0.85" />
    </svg>
  );
}
