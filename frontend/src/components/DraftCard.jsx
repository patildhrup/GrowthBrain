import { useState } from "react";
import { Check, Clock, Copy, Hash } from "lucide-react";
import { platformLabel } from "../lib/format";
import { formatDate } from "../lib/format";
import { MockBadge } from "./ui";

const PLATFORM_TONE = {
  linkedin: "bg-[#0A66C2]/15 text-[#6cb2f0] border-[#0A66C2]/30",
  x: "bg-white/5 text-slate-200 border-white/20",
  instagram: "bg-pink-500/10 text-pink-300 border-pink-500/25",
  facebook: "bg-blue-500/10 text-blue-300 border-blue-500/25",
  blog: "bg-mint-400/10 text-mint-300 border-mint-400/25",
};

export default function DraftCard({ draft, defaultOpen = false }) {
  const [copied, setCopied] = useState(false);
  const [open, setOpen] = useState(defaultOpen);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draft.body);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <article className="panel panel-hover overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/6 px-4 py-3">
        <div className="flex items-center gap-2">
          <span
            className={`badge border ${PLATFORM_TONE[draft.platform] || "bg-white/5 text-slate-300 border-white/15"}`}
          >
            {platformLabel(draft.platform)}
          </span>
          <span className="text-[11px] text-slate-ink">rev {draft.revision}</span>
          <span className="text-[11px] text-slate-600">·</span>
          <span className="text-[11px] capitalize text-slate-ink">{draft.status?.replace(/_/g, " ")}</span>
        </div>
        <div className="flex items-center gap-1.5">
          {draft.scheduled_for && (
            <span className="chip">
              <Clock className="size-3" /> {formatDate(draft.scheduled_for)}
            </span>
          )}
          <button type="button" onClick={copy} className="btn-ghost btn-sm" title="Copy draft body">
            {copied ? <Check className="size-3.5 text-mint-400" /> : <Copy className="size-3.5" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>
      <div className="p-4">
        {draft.title && <h3 className="mb-2 text-base font-semibold text-slate-100">{draft.title}</h3>}
        <p
          className={`whitespace-pre-wrap text-[13.5px] leading-6 text-slate-300 ${
            !open && draft.body?.length > 420 ? "line-clamp-6" : ""
          }`}
        >
          {draft.body}
        </p>
        {draft.body?.length > 420 && (
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            className="mt-2 text-xs text-mint-400 hover:text-mint-300"
          >
            {open ? "Show less" : "Show full draft"}
          </button>
        )}
        {draft.hashtags?.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <Hash className="size-3 text-slate-600" />
            {draft.hashtags.map((tag) => (
              <span key={tag} className="chip">
                {tag.replace(/^#/, "")}
              </span>
            ))}
          </div>
        )}
        {draft.cta && (
          <p className="mt-3 rounded-lg border border-mint-400/15 bg-mint-400/[0.04] px-3 py-2 text-xs text-mint-300">
            CTA · {draft.cta}
          </p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[10px] text-slate-600">
          <span className="font-mono">hash {draft.content_hash?.slice(0, 12)}</span>
          {draft.published_at && <span>published {formatDate(draft.published_at)}</span>}
          {draft.mock && <MockBadge />}
        </div>
      </div>
    </article>
  );
}
