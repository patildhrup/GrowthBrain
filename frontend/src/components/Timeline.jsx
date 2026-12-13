import { useState } from "react";
import {
  Ban,
  Check,
  ChevronDown,
  CircleDashed,
  Clock,
  FileText,
  Loader2,
  Send,
  Wrench,
} from "lucide-react";
import { agentLabel, eventTone } from "../lib/constants";
import { formatDate, timeAgo } from "../lib/format";
import { MockBadge } from "./ui";

const TONE_DOT = {
  mint: "bg-mint-400 shadow-[0_0_10px_rgba(62,224,174,0.6)]",
  amber: "bg-amber-glow shadow-[0_0_10px_rgba(245,194,107,0.5)]",
  rose: "bg-rose-glow shadow-[0_0_10px_rgba(251,113,133,0.5)]",
  blue: "bg-sky-400 shadow-[0_0_10px_rgba(56,189,248,0.5)]",
  violet: "bg-violet-400",
  slate: "bg-slate-500",
};

function EventIcon({ type, tone }) {
  const cls = "size-3.5";
  if (type?.startsWith("tool.")) return <Wrench className={`${cls} text-slate-400`} />;
  if (type?.startsWith("approval.")) return <Clock className={`${cls} text-amber-glow`} />;
  if (type?.includes("failed") || type?.includes("expired")) return <Ban className={`${cls} text-rose-glow`} />;
  if (type?.includes("completed") || type?.includes("resolved") || type?.includes("created"))
    return <Check className={`${cls} text-mint-400`} />;
  if (type?.includes("started")) return <Loader2 className={`${cls} animate-spin text-sky-300`} />;
  if (tone === "mint") return <Check className={`${cls} text-mint-400`} />;
  return <CircleDashed className={`${cls} text-slate-500`} />;
}

export default function Timeline({ events = [], compact = false, emptyLabel = "No activity yet." }) {
  const [expanded, setExpanded] = useState({});

  if (!events.length) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 py-12 text-center">
        <CircleDashed className="size-6 text-slate-600" />
        <p className="text-sm text-slate-ink">{emptyLabel}</p>
      </div>
    );
  }

  return (
    <ol className="relative space-y-0">
      <span className="absolute left-[7px] top-2 bottom-2 w-px bg-white/8" aria-hidden="true" />
      {events.map((event, index) => {
        const tone = eventTone(event.type);
        const isOpen = expanded[event.id ?? index];
        const data = event.data || {};
        const hasData = Object.keys(data).length > 0;
        const summary = [event.agent && agentLabel(event.agent), event.type]
          .filter(Boolean)
          .join(" · ");
        return (
          <li key={event.id ?? `${event.type}-${index}`} className="relative pl-7">
            <div className="flex items-start gap-3 py-2">
              <span
                className={`absolute left-0 top-[13px] grid size-[15px] place-items-center rounded-full border border-ink-900 ${
                  TONE_DOT[tone] || TONE_DOT.slate
                }`}
              >
                <EventIcon type={event.type} tone={tone} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <p className="text-[13px] font-medium text-slate-200">
                    {event.message || summary}
                  </p>
                  {data.is_mock && <MockBadge label="mock tool" />}
                  {data.mock && <MockBadge />}
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[11px] text-slate-600">
                  <span className="font-mono">{timeAgo(event.created_at)}</span>
                  {!compact && event.agent && <span>· {agentLabel(event.agent)}</span>}
                  {event.type && <span className="font-mono">· {event.type}</span>}
                  {event.created_at && (
                    <span className="hidden sm:inline" title={formatDate(event.created_at)}>
                      · {formatDate(event.created_at)}
                    </span>
                  )}
                </div>
                {hasData && (
                  <button
                    type="button"
                    onClick={() => setExpanded((current) => ({ ...current, [event.id ?? index]: !isOpen }))}
                    className="mt-1 inline-flex items-center gap-1 text-[11px] text-slate-500 transition hover:text-mint-400"
                  >
                    <FileText className="size-3" /> payload
                    <ChevronDown className={`size-3 transition ${isOpen ? "rotate-180" : ""}`} />
                  </button>
                )}
                {hasData && isOpen && (
                  <pre className="scroll-thin mt-1.5 max-h-56 overflow-auto rounded-lg border border-white/8 bg-ink-950/80 p-3 font-mono text-[11px] leading-5 text-slate-400">
                    {JSON.stringify(data, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function LiveIndicator({ connected }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-ink">
      <span
        className={`dot ${connected ? "bg-mint-400 live-dot" : "bg-slate-600"}`}
        title={connected ? "SSE connected" : "SSE reconnecting"}
      />
      {connected ? "Live" : "Reconnecting"}
      <Send className="size-3 text-slate-600" />
    </span>
  );
}
