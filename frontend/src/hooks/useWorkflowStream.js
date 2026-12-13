import { useEffect, useRef, useState } from "react";
import { streamUrl } from "../api/client";

/**
 * Subscribes to the backend's real SSE endpoint. Events are persisted
 * server-side and replayed by id, so remounting never loses progress.
 */
export function useWorkflowStream(workflowId, { enabled = true, onEvent } = {}) {
  const [events, setEvents] = useState([]);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState(null);
  const seen = useRef(new Set());
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    if (!workflowId || !enabled) return undefined;
    seen.current = new Set();
    setEvents([]);
    setError(null);

    const source = new EventSource(streamUrl(workflowId));

    source.onopen = () => setConnected(true);

    source.onmessage = (message) => {
      if (!message.data) return;
      let payload;
      try {
        payload = JSON.parse(message.data);
      } catch {
        return;
      }
      const id = payload.id ?? message.lastEventId;
      const key = String(id ?? `${payload.type}-${payload.created_at}`);
      if (seen.current.has(key)) return;
      seen.current.add(key);
      setEvents((current) => [...current, { ...payload, id: payload.id ?? id }]);
      callbackRef.current?.(payload);
    };

    source.onerror = () => {
      setConnected(false);
      setError("Live stream interrupted — retrying…");
      // EventSource reconnects automatically and sends Last-Event-ID.
    };

    return () => source.close();
  }, [workflowId, enabled]);

  // Allow a manual event injection (e.g. after deciding an approval) so the
  // timeline updates instantly even before the server round-trip.
  const appendEvent = (event) => {
    const key = String(event.id ?? `${event.type}-${event.created_at}-${Math.random()}`);
    if (seen.current.has(key)) return;
    seen.current.add(key);
    setEvents((current) => [...current, event]);
  };

  return { events, connected, error, appendEvent };
}
