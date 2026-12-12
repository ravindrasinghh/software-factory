import { useEffect, useRef, useState } from "react";
import { api, type FactoryEvent, type RunSummary } from "../api";

export type StreamMode = "connecting" | "live" | "polling" | "idle";

const MAX_EVENTS = 5000;

/**
 * Live events for one run. Loads history via /events, then follows /stream (SSE).
 * On SSE failure, falls back to polling /events every 3 s.
 * `onState` is called when the stream reports a state.json change.
 */
export function useEventStream(runId: string | null, live: boolean, onState: (s: RunSummary) => void) {
  const [events, setEvents] = useState<FactoryEvent[]>([]);
  const [mode, setMode] = useState<StreamMode>("idle");
  const onStateRef = useRef(onState);
  onStateRef.current = onState;

  useEffect(() => {
    setEvents([]);
    if (!runId) {
      setMode("idle");
      return;
    }
    let alive = true;
    let last = -1;
    let es: EventSource | null = null;
    let pollTimer: number | undefined;

    const append = (batch: FactoryEvent[]) => {
      const fresh = batch.filter((e) => e.seq > last);
      if (!fresh.length) return;
      last = fresh[fresh.length - 1].seq;
      setEvents((prev) => {
        const next = prev.concat(fresh);
        return next.length > MAX_EVENTS ? next.slice(next.length - MAX_EVENTS) : next;
      });
    };

    // Page through history (500 per call) until caught up.
    const catchUp = async () => {
      for (let i = 0; i < 40 && alive; i++) {
        const page = await api.events(runId, last, 500);
        if (!alive) return;
        append(page.events);
        if (page.events.length < 500) break;
      }
    };

    const poll = async () => {
      try {
        await catchUp();
      } catch { /* keep trying */ }
      if (alive && live) pollTimer = window.setTimeout(poll, 3000);
    };

    const startStream = () => {
      setMode("connecting");
      es = new EventSource(api.streamUrl(runId, last));
      es.onopen = () => alive && setMode("live");
      es.onmessage = (m: MessageEvent<string>) => {
        try {
          append([JSON.parse(m.data) as FactoryEvent]);
        } catch { /* ignore malformed */ }
      };
      es.addEventListener("state", (m) => {
        try {
          onStateRef.current(JSON.parse((m as MessageEvent<string>).data) as RunSummary);
        } catch { /* ignore */ }
      });
      es.onerror = () => {
        if (!alive) return;
        es?.close();
        es = null;
        setMode("polling");
        void poll();
      };
    };

    (async () => {
      try {
        await catchUp();
      } catch { /* the run view shows the API error */ }
      if (!alive) return;
      if (!live) {
        setMode("idle");
        return;
      }
      if (typeof EventSource === "undefined") {
        setMode("polling");
        void poll();
      } else {
        startStream();
      }
    })();

    return () => {
      alive = false;
      es?.close();
      if (pollTimer !== undefined) window.clearTimeout(pollTimer);
    };
  }, [runId, live]);

  return { events, mode };
}
