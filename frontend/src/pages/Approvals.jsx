import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  Check,
  Clock,
  FileCheck2,
  Lock,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
  X,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { APPROVAL_STATUS } from "../lib/constants";
import { countdown, errorMessage, formatDate, parseDate, platformLabel, shortId, timeAgo } from "../lib/format";
import {
  Badge,
  EmptyState,
  ErrorBlock,
  InlineNote,
  LoadingBlock,
  PageHeader,
  Spinner,
  StatusBadge,
} from "../components/ui";

const TABS = [
  { id: "pending", label: "Pending" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
  { id: "expired", label: "Expired" },
  { id: "", label: "All" },
];

export default function Approvals() {
  const [tab, setTab] = useState("pending");
  const [now, setNow] = useState(Date.now());

  const { data, loading, error, refetch } = useApi(
    () => endpoints.approvals({ status: tab || undefined, limit: 100 }),
    [tab],
    { pollMs: tab === "pending" ? 8000 : 30000 },
  );

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  const counts = useMemo(() => {
    if (tab === "pending" || tab === "") {
      return data?.length || 0;
    }
    return data?.length || 0;
  }, [data, tab]);

  return (
    <div>
      <PageHeader
        eyebrow="Human in the loop"
        title="Approval queue"
        description="Nothing is published without a recorded human decision. Approvals are pinned to the exact content hash shown here."
        actions={
          <button type="button" onClick={() => refetch()} className="btn-ghost btn-sm">
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        }
      />

      <div className="mb-5 flex flex-wrap items-center gap-2">
        {TABS.map((item) => (
          <button
            key={item.id || "all"}
            type="button"
            onClick={() => setTab(item.id)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              tab === item.id
                ? "border-mint-400/35 bg-mint-400/10 text-mint-300"
                : "border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/20 hover:text-slate-200"
            }`}
          >
            {item.label}
          </button>
        ))}
        <span className="ml-auto text-[11px] text-slate-600">{counts} item(s)</span>
      </div>

      {error && <ErrorBlock error={error} onRetry={refetch} className="mb-5" />}

      {loading && !data ? (
        <div className="space-y-4">
          <div className="skeleton h-40 rounded-2xl" />
          <div className="skeleton h-40 rounded-2xl" />
        </div>
      ) : !data?.length ? (
        <div className="panel">
          <EmptyState
            icon={ShieldCheck}
            title={tab === "pending" ? "Queue is clear" : "Nothing here"}
            description={
              tab === "pending"
                ? "No drafts are waiting for review. Launch a campaign to generate an approval request."
                : "No approvals with this status yet."
            }
            action={
              <Link to="/marketing" className="btn-ghost btn-sm">
                Go to marketing
              </Link>
            }
          />
        </div>
      ) : (
        <div className="space-y-4">
          {data.map((approval) => (
            <ApprovalCard key={approval.id} approval={approval} now={now} onDecided={refetch} />
          ))}
        </div>
      )}
    </div>
  );
}

function ApprovalCard({ approval, now, onDecided }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [resolved, setResolved] = useState(null);
  const [expanded, setExpanded] = useState(approval.status === "pending");

  const pending = approval.status === "pending";
  const expiresAt = parseDate(approval.expires_at)?.getTime() || 0;
  const remaining = expiresAt - now;
  const isExpiring = pending && remaining < 5 * 60 * 1000;

  const decide = async (decision) => {
    if (decision === "reject" && reason.trim().length < 3) {
      setError("Add a short reason so the copywriter knows what to change.");
      return;
    }
    setBusy(decision);
    setError(null);
    try {
      await endpoints.decideApproval(approval.id, {
        decision,
        reason: reason.trim() || null,
        decided_by: "demo-reviewer",
      });
      setResolved(decision);
      setBusy(null);
      setTimeout(() => onDecided(), 400);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  };

  return (
    <article className={`panel overflow-hidden ${pending ? "border-amber-glow/20" : ""}`}>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/6 px-5 py-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={approval.status} map={APPROVAL_STATUS} />
            {pending && (
              <Badge tone={isExpiring ? "rose" : "amber"}>
                <Clock className="size-3" /> {countdown(approval.expires_at)}
              </Badge>
            )}
            {approval.meta?.revision > 1 && <Badge tone="slate">revision {approval.meta.revision}</Badge>}
          </div>
          <h2 className="mt-2 text-[15px] font-semibold text-slate-100">
            {approval.workflow_title || "Untitled workflow"}
          </h2>
          <p className="mt-1 text-[11px] text-slate-600">
            Requested {formatDate(approval.requested_at)} · expires {formatDate(approval.expires_at)} ·{" "}
            <span className="font-mono">hash {shortId(approval.content_hash, 12)}</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to={`/workflows/${approval.workflow_id}`} className="btn-ghost btn-sm">
            Open run <ArrowUpRight className="size-3.5" />
          </Link>
          <button type="button" onClick={() => setExpanded((value) => !value)} className="btn-ghost btn-sm">
            {expanded ? "Hide drafts" : `Drafts (${approval.drafts?.length || 0})`}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="space-y-4 px-5 py-4">
          {(approval.drafts || []).map((draft) => (
            <DraftReview key={draft.id} draft={draft} />
          ))}
          {!approval.drafts?.length && (
            <p className="text-xs text-slate-500">No draft snapshots attached to this approval.</p>
          )}
        </div>
      )}

      <div className="border-t border-white/6 bg-ink-900/40 px-5 py-4">
        {resolved ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <InlineNote tone={resolved === "approve" ? "mint" : "amber"} icon={resolved === "approve" ? Check : FileCheck2}>
              {resolved === "approve"
                ? "Decision recorded. The graph is resuming — the publisher will re-verify the approval before acting."
                : "Rejection recorded. The workflow will revise drafts and request approval again."}
            </InlineNote>
            <Link to={`/workflows/${approval.workflow_id}`} className="btn-ghost btn-sm">
              Follow the run <ArrowUpRight className="size-3.5" />
            </Link>
          </div>
        ) : pending ? (
          <div className="space-y-3">
            <label className="block">
              <span className="label">Reviewer note {approval.status === "pending" ? "(required to reject)" : ""}</span>
              <textarea
                rows={2}
                className="input resize-y"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="What should change? Reference the hook, claim or CTA."
                maxLength={2000}
              />
            </label>
            {error && (
              <div className="flex items-start gap-2 rounded-lg border border-rose-glow/25 bg-rose-glow/[0.06] p-2.5 text-xs text-rose-glow">
                <TriangleAlert className="mt-0.5 size-3.5 shrink-0" /> {error}
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <Lock className="size-3.5" /> Decision is written to the database first, then resumes the LangGraph interrupt.
              </p>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={Boolean(busy)}
                  onClick={() => decide("reject")}
                  className="btn-danger btn-sm"
                >
                  {busy === "reject" ? <Spinner className="size-3.5" /> : <X className="size-3.5" />} Reject & revise
                </button>
                <button
                  type="button"
                  disabled={Boolean(busy)}
                  onClick={() => decide("approve")}
                  className="btn-primary btn-sm"
                >
                  {busy === "approve" ? <Spinner className="size-3.5" /> : <Check className="size-3.5" />} Approve
                </button>
              </div>
            </div>
          </div>
        ) : approval.status === "expired" ? (
          <InlineNote tone="rose" icon={Lock}>
            This approval expired before a human responded. Publishing remains blocked. Start a new campaign or
            generate a fresh approval request.
          </InlineNote>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-slate-500">
            <span>
              {approval.status === "approved" ? "Approved" : "Rejected"} by{" "}
              <span className="text-slate-300">{approval.decided_by || "reviewer"}</span>{" "}
              {approval.decided_at ? timeAgo(approval.decided_at) : ""}
              {approval.decision_reason ? ` · “${approval.decision_reason}”` : ""}
            </span>
            <span className="font-mono">approval {shortId(approval.id, 12)}</span>
          </div>
        )}
      </div>
    </article>
  );
}

function DraftReview({ draft }) {
  return (
    <div className="rounded-xl border border-white/8 bg-ink-900/50 p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Badge tone="blue">{platformLabel(draft.platform)}</Badge>
        <span className="text-[11px] text-slate-500">revision {draft.revision}</span>
        <span className="font-mono text-[10px] text-slate-600">hash {shortId(draft.content_hash, 10)}</span>
      </div>
      {draft.title && <p className="mb-1 text-[13px] font-semibold text-slate-200">{draft.title}</p>}
      <p className="max-h-64 overflow-y-auto whitespace-pre-wrap text-[12.5px] leading-6 text-slate-400">
        {draft.body}
      </p>
      {draft.hashtags?.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {draft.hashtags.map((tag) => (
            <span key={tag} className="chip">
              {tag.replace(/^#/, "")}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
