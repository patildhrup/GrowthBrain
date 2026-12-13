import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowUpRight,
  Ban,
  BarChart3,
  BookOpen,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  Clock,
  Database,
  FileText,
  FlaskConical,
  Layers,
  Lock,
  Megaphone,
  Play,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Target,
  TriangleAlert,
  Users,
  X,
  Zap,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useWorkflowStream } from "../hooks/useWorkflowStream";
import {
  agentLabel,
  APPROVAL_STATUS,
  MARKETING_PIPELINE,
  RESEARCH_PIPELINE,
  TASK_STATUS,
  WORKFLOW_STATUS,
} from "../lib/constants";
import { countdown, formatDate, parseDate, timeAgo } from "../lib/format";
import {
  Badge,
  EmptyState,
  ErrorBlock,
  InlineNote,
  LoadingBlock,
  MockBadge,
  Spinner,
  StatusBadge,
} from "../components/ui";
import Pipeline from "../components/Pipeline";
import Timeline, { LiveIndicator } from "../components/Timeline";
import DraftCard from "../components/DraftCard";
import MarkdownView from "../components/MarkdownView";

const TERMINAL = new Set(["completed", "failed", "blocked", "cancelled", "approval_expired"]);
const ACTIVE = new Set(["pending", "running", "awaiting_approval"]);

const TABS = [
  { id: "overview", label: "Overview", icon: Layers },
  { id: "activity", label: "Activity", icon: Zap },
  { id: "artifacts", label: "Artifacts", icon: FileText },
];

export default function WorkflowDetail() {
  const { id } = useParams();
  const [tab, setTab] = useState("overview");
  const [now, setNow] = useState(Date.now());
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState(null);

  const { data: bundle, loading, error, refetch } = useApi(
    () => endpoints.workflowBundle(id),
    [id],
  );

  const workflow = bundle?.workflow;
  const active = workflow ? ACTIVE.has(workflow.status) : false;
  const isResearch = workflow?.kind === "research";

  // Poll as a safety net while the run is active; SSE is the primary channel.
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(() => refetch(true), 4000);
    return () => clearInterval(timer);
  }, [active, refetch]);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  const { events: liveEvents, connected } = useWorkflowStream(id, { enabled: Boolean(id) });

  useEffect(() => {
    if (liveEvents.length) refetch(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveEvents.length]);

  const events = useMemo(() => {
    const map = new Map();
    [...(bundle?.events || []), ...liveEvents].forEach((event, index) => {
      const key = event.id ?? `${event.type}-${event.created_at}-${index}`;
      if (!map.has(key)) map.set(key, event);
    });
    return Array.from(map.values()).sort(
      (a, b) => Number(a.id ?? 0) - Number(b.id || 0),
    );
  }, [bundle?.events, liveEvents]);

  const steps = useMemo(() => buildPipeline(workflow, bundle), [workflow, bundle]);

  const cancel = async () => {
    if (!window.confirm("Cancel this workflow? Publishing stays blocked and the run cannot be resumed.")) return;
    setCancelling(true);
    setCancelError(null);
    try {
      await endpoints.cancelWorkflow(id);
      await refetch(true);
    } catch (err) {
      setCancelError(err?.friendlyMessage || err?.message || "Could not cancel the workflow.");
    } finally {
      setCancelling(false);
    }
  };

  if (loading && !bundle) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-28 rounded-2xl" />
        <div className="skeleton h-64 rounded-2xl" />
      </div>
    );
  }

  if (error && !bundle) {
    return (
      <div>
        <Link to="/dashboard" className="btn-ghost btn-sm mb-4">
          <ArrowLeft className="size-3.5" /> Dashboard
        </Link>
        <ErrorBlock error={error} onRetry={refetch} />
      </div>
    );
  }

  if (!workflow) return null;

  const approval = bundle?.approval;
  const pendingApproval = approval?.status === "pending";
  const tasks = workflow.tasks || [];

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <Link to="/dashboard" className="btn-ghost btn-sm">
          <ArrowLeft className="size-3.5" /> Back
        </Link>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => refetch()} className="btn-ghost btn-sm">
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
          {active && (
            <button type="button" onClick={cancel} disabled={cancelling} className="btn-danger btn-sm">
              {cancelling ? <Spinner className="size-3.5" /> : <Ban className="size-3.5" />} Cancel run
            </button>
          )}
        </div>
      </div>

      {cancelError && <ErrorBlock error={{ message: cancelError }} className="mb-4" />}
      {workflow.error && (
        <InlineNote tone="rose" icon={TriangleAlert}>
          <span className="font-semibold">Run error:</span> {workflow.error}
        </InlineNote>
      )}

      {/* Header */}
      <div className="panel mb-5 p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={isResearch ? "blue" : "mint"}>
                {isResearch ? <FlaskConical className="size-3" /> : <Megaphone className="size-3" />}
                {workflow.kind}
              </Badge>
              <StatusBadge status={workflow.status} map={WORKFLOW_STATUS} />
              {pendingApproval && (
                <Badge tone="amber" dot>
                  approval expires in {countdown(approval.expires_at)}
                </Badge>
              )}
              {workflow.approval_status === "expired" && <Badge tone="rose">approval expired</Badge>}
            </div>
            <h1 className="mt-3 text-balance text-xl font-bold tracking-tight sm:text-2xl">
              {workflow.title}
            </h1>
            <p className="mt-1.5 max-w-3xl text-sm leading-6 text-slate-400">{workflow.goal}</p>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-600">
              <span className="font-mono">{workflow.id}</span>
              <span>created {formatDate(workflow.created_at)}</span>
              <span>updated {timeAgo(workflow.updated_at)}</span>
              <span>
                iteration {workflow.iteration}/{workflow.max_iterations}
              </span>
              {workflow.current_agent && (
                <span className="inline-flex items-center gap-1 text-slate-400">
                  <Bot className="size-3" /> {agentLabel(workflow.current_agent)}
                </span>
              )}
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            {pendingApproval && (
              <Link to="/approvals" className="btn-primary btn-sm">
                <ShieldCheck className="size-3.5" /> Review approval
              </Link>
            )}
            {bundle?.report && (
              <Link to="/research-history" className="btn-ghost btn-sm">
                <BookOpen className="size-3.5" /> Report library
              </Link>
            )}
            {bundle?.campaign && (
              <Link to={`/campaigns`} className="btn-ghost btn-sm">
                <Layers className="size-3.5" /> Campaign record
              </Link>
            )}
            <LiveIndicator connected={connected} />
          </div>
        </div>

        <div className="mt-5 border-t border-white/6 pt-4">
          <Pipeline steps={steps} />
        </div>
      </div>

      {/* Tabs */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {TABS.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                tab === item.id
                  ? "border-mint-400/35 bg-mint-400/10 text-mint-300"
                  : "border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/20 hover:text-slate-200"
              }`}
            >
              <Icon className="size-3.5" /> {item.label}
              {item.id === "artifacts" && bundle?.drafts?.length > 0 && (
                <span className="font-mono text-[10px] text-slate-500">{bundle.drafts.length}</span>
              )}
              {item.id === "activity" && (
                <span className="font-mono text-[10px] text-slate-500">{events.length}</span>
              )}
            </button>
          );
        })}
        {bundle?.report && (
          <button
            type="button"
            onClick={() => setTab("report")}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              tab === "report"
                ? "border-sky-400/35 bg-sky-400/10 text-sky-300"
                : "border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/20 hover:text-slate-200"
            }`}
          >
            <BookOpen className="size-3.5" /> Report
          </button>
        )}
      </div>

      {tab === "overview" && (
        <Overview
          workflow={workflow}
          bundle={bundle}
          tasks={tasks}
          events={events}
          approval={approval}
          now={now}
          isResearch={isResearch}
          onOpenActivity={() => setTab("activity")}
          onOpenArtifacts={() => setTab("artifacts")}
        />
      )}

      {tab === "activity" && (
        <div className="grid gap-5 xl:grid-cols-[1.5fr_1fr]">
          <div className="panel">
            <div className="panel-head">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Event stream</h2>
                <p className="mt-0.5 text-xs text-slate-ink">
                  Persisted server-side and replayed by event id.
                </p>
              </div>
              <LiveIndicator connected={connected} />
            </div>
            <div className="max-h-[70vh] overflow-y-auto p-4">
              <Timeline events={events} />
            </div>
          </div>
          <div className="space-y-5">
            <TasksCard tasks={tasks} />
            {bundle?.report && (
              <SectionHint
                icon={BookOpen}
                title="Research report ready"
                text="The synthesised report is stored as a separate artifact."
                action={
                  <button type="button" onClick={() => setTab("report")} className="btn-ghost btn-sm">
                    Open report <ArrowUpRight className="size-3.5" />
                  </button>
                }
              />
            )}
          </div>
        </div>
      )}

      {tab === "artifacts" && (
        <Artifacts bundle={bundle} workflow={workflow} onOpenReport={() => setTab("report")} />
      )}

      {tab === "report" && bundle?.report && <ReportView report={bundle.report} />}
    </div>
  );
}

function Overview({ workflow, bundle, tasks, events, approval, now, isResearch, onOpenActivity, onOpenArtifacts }) {
  const completedTasks = tasks.filter((task) => task.status === "completed").length;
  return (
    <div className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
      <div className="space-y-5">
        <div className="panel">
          <div className="panel-head">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Plan & tasks</h2>
              <p className="mt-0.5 text-xs text-slate-ink">
                {completedTasks}/{tasks.length} tasks completed · iteration {workflow.iteration}
              </p>
            </div>
            <Badge tone="slate">{workflow.max_iterations} max iterations</Badge>
          </div>
          <div className="p-4">
            {tasks.length ? (
              <ul className="space-y-2">
                {tasks.map((task) => (
                  <li
                    key={task.id}
                    className="rounded-xl border border-white/6 bg-white/[0.015] px-3.5 py-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-[13px] font-medium text-slate-200">{task.title}</p>
                        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[10.5px] text-slate-600">
                          <span className="inline-flex items-center gap-1">
                            <Bot className="size-3" /> {agentLabel(task.agent)}
                          </span>
                          <span>· iter {task.iteration}</span>
                          <span>· priority {task.priority}</span>
                          <span className="font-mono">· {task.key}</span>
                        </div>
                      </div>
                      <StatusBadge status={task.status} map={TASK_STATUS} />
                    </div>
                    {task.summary && (
                      <p className="mt-1.5 line-clamp-2 text-[11.5px] leading-5 text-slate-500">
                        {task.summary}
                      </p>
                    )}
                    {task.error && (
                      <p className="mt-1.5 text-[11.5px] text-rose-glow">{task.error}</p>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-8 text-center text-xs text-slate-500">The planner has not written tasks yet.</p>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Latest activity</h2>
            <button type="button" onClick={onOpenActivity} className="btn-ghost btn-sm">
              Full stream <ArrowUpRight className="size-3.5" />
            </button>
          </div>
          <div className="p-4">
            <Timeline events={events.slice(-10)} compact emptyLabel="Waiting for the first event…" />
          </div>
        </div>
      </div>

      <div className="space-y-5">
        <ApprovalCard approval={approval} now={now} />

        <BriefCard workflow={workflow} />

        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Artifacts</h2>
            <button type="button" onClick={onOpenArtifacts} className="btn-ghost btn-sm">
              Open <ArrowUpRight className="size-3.5" />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-3 p-4">
            <ArtifactStat label="Drafts" value={bundle?.drafts?.length || 0} icon={FileText} />
            <ArtifactStat label="Outputs" value={bundle?.outputs?.length || 0} icon={Database} />
            <ArtifactStat label="Publications" value={bundle?.publications?.length || 0} icon={Send} />
            <ArtifactStat label="Events" value={events.length} icon={Zap} />
          </div>
        </div>

        {isResearch && (
          <SectionHint
            icon={BookOpen}
            title={bundle?.report ? "Report available" : "Report pending"}
            text={
              bundle?.report
                ? `${bundle.report.source_count} sources · ${bundle.report.limitations?.length || 0} limitations noted.`
                : "The synthesis agent writes the report after evidence collection."
            }
          />
        )}

        {bundle?.publications?.length > 0 && (
          <div className="panel">
            <div className="panel-head">
              <h2 className="text-sm font-semibold text-slate-100">Publications</h2>
              {bundle.publications[0].mode === "mock" && <MockBadge />}
            </div>
            <ul className="divide-y divide-white/[0.05]">
              {bundle.publications.map((publication) => (
                <li key={publication.id} className="flex items-center justify-between gap-3 px-4 py-3">
                  <div>
                    <p className="text-[12.5px] font-medium capitalize text-slate-200">
                      {publication.platform}
                    </p>
                    <p className="mt-0.5 text-[10.5px] text-slate-600">
                      {publication.adapter} · {publication.mode} · {formatDate(publication.published_at || publication.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {publication.status === "published" && (
                      <Badge tone="mint">
                        <Check className="size-3" /> published
                      </Badge>
                    )}
                    {publication.status === "scheduled" && (
                      <Badge tone="amber">
                        <Clock className="size-3" /> scheduled
                      </Badge>
                    )}
                    {publication.status === "failed" && <Badge tone="rose">failed</Badge>}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

function ApprovalCard({ approval, now }) {
  if (!approval) {
    return (
      <div className="panel p-4">
        <div className="flex items-center gap-2 text-slate-400">
          <ShieldCheck className="size-4 text-slate-500" />
          <p className="text-sm font-medium">Approval gate</p>
        </div>
        <p className="mt-2 text-xs leading-5 text-slate-500">
          No approval requested yet. The workflow will pause when drafts are ready for review.
        </p>
      </div>
    );
  }
  const config = APPROVAL_STATUS[approval.status] || { label: approval.status, tone: "slate" };
  const remaining = parseDate(approval.expires_at)?.getTime() - now || 0;
  return (
    <div
      className={`panel p-4 ${
        approval.status === "pending"
          ? "border-amber-glow/25"
          : approval.status === "approved"
            ? "border-mint-400/20"
            : ""
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Lock className={`size-4 ${approval.status === "pending" ? "text-amber-glow" : "text-slate-500"}`} />
          <p className="text-sm font-semibold text-slate-100">Approval gate</p>
        </div>
        <StatusBadge status={approval.status} map={APPROVAL_STATUS} />
      </div>
      <dl className="mt-3 space-y-2 text-[11px]">
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Requested</dt>
          <dd className="text-slate-300">{timeAgo(approval.requested_at)}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Expires</dt>
          <dd className={remaining > 0 && approval.status === "pending" ? "text-amber-glow" : "text-slate-300"}>
            {approval.status === "pending" ? countdown(approval.expires_at) : formatDate(approval.expires_at)}
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Content hash</dt>
          <dd className="font-mono text-slate-400">{approval.content_hash?.slice(0, 16)}…</dd>
        </div>
        {approval.decided_by && (
          <div className="flex justify-between gap-3">
            <dt className="text-slate-500">Decided by</dt>
            <dd className="text-slate-300">{approval.decided_by}</dd>
          </div>
        )}
      </dl>
      {approval.decision_reason && (
        <p className="mt-2 rounded-lg bg-white/[0.03] p-2 text-[11px] italic leading-5 text-slate-400">
          “{approval.decision_reason}”
        </p>
      )}
      <div className="mt-3">
        {approval.status === "pending" ? (
          <Link to="/approvals" className="btn-primary btn-sm w-full">
            <ShieldCheck className="size-3.5" /> Review {approval.meta?.draft_count || approval.draft_ids?.length || 0} draft(s)
          </Link>
        ) : approval.status === "expired" ? (
          <p className="text-[11px] leading-5 text-rose-glow">
            Expired without a human response. Publishing stays blocked.
          </p>
        ) : approval.status === "approved" ? (
          <p className="flex items-center gap-1.5 text-[11px] text-mint-300">
            <CheckCircle2 className="size-3.5" /> Publisher must re-verify this approval at write time.
          </p>
        ) : (
          <p className="text-[11px] leading-5 text-slate-500">
            Rejected — the copywriter will revise and request a fresh approval.
          </p>
        )}
      </div>
    </div>
  );
}

function BriefCard({ workflow }) {
  const input = workflow.input_payload || {};
  const fields = Object.entries(input).filter(
    ([key, value]) =>
      value !== null &&
      value !== "" &&
      !["product_description", "max_iterations", "brand_profile_id"].includes(key) &&
      typeof value !== "object",
  );
  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="text-sm font-semibold text-slate-100">Brief</h2>
        <Badge tone="slate">{workflow.kind}</Badge>
      </div>
      <div className="space-y-3 p-4">
        {input.product_description && (
          <p className="text-[12px] leading-5 text-slate-400">{input.product_description}</p>
        )}
        {input.query && <p className="text-[12px] leading-5 text-slate-400">{input.query}</p>}
        <dl className="space-y-2 text-[11px]">
          {fields.slice(0, 10).map(([key, value]) => (
            <div key={key} className="flex justify-between gap-4">
              <dt className="shrink-0 capitalize text-slate-500">{key.replace(/_/g, " ")}</dt>
              <dd className="truncate text-right text-slate-300">{String(value)}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

function ArtifactStat({ label, value, icon: Icon }) {
  return (
    <div className="rounded-lg border border-white/6 bg-white/[0.02] p-2.5">
      <Icon className="size-3.5 text-slate-500" />
      <p className="mt-1.5 font-mono text-lg font-semibold leading-none text-slate-100">{value}</p>
      <p className="mt-1 text-[10px] text-slate-600">{label}</p>
    </div>
  );
}

function TasksCard({ tasks }) {
  const counts = tasks.reduce((acc, task) => {
    acc[task.status] = (acc[task.status] || 0) + 1;
    return acc;
  }, {});
  return (
    <div className="panel p-4">
      <h2 className="text-sm font-semibold text-slate-100">Task mix</h2>
      <div className="mt-3 space-y-2">
        {Object.keys(counts).length ? (
          Object.entries(counts).map(([status, count]) => (
            <div key={status} className="flex items-center justify-between text-xs">
              <StatusBadge status={status} map={TASK_STATUS} />
              <span className="font-mono text-slate-300">{count}</span>
            </div>
          ))
        ) : (
          <p className="text-xs text-slate-500">No tasks yet.</p>
        )}
      </div>
    </div>
  );
}

function SectionHint({ icon: Icon, title, text, action }) {
  return (
    <div className="panel p-4">
      <div className="flex items-start gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-mint-400/15 bg-mint-400/[0.05] text-mint-400">
          <Icon className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-semibold text-slate-200">{title}</p>
          <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{text}</p>
          {action && <div className="mt-2.5">{action}</div>}
        </div>
      </div>
    </div>
  );
}

function Artifacts({ bundle, workflow, onOpenReport }) {
  const drafts = bundle?.drafts || [];
  const outputs = bundle?.outputs || [];
  const publications = bundle?.publications || [];
  const analytics = bundle?.analytics || [];
  const campaign = bundle?.campaign;

  return (
    <div className="space-y-5">
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Content drafts</h2>
            <p className="mt-0.5 text-xs text-slate-ink">Stored as immutable revisions; approval pins their hashes.</p>
          </div>
          <Badge tone="slate">{drafts.length}</Badge>
        </div>
        <div className="grid gap-4 p-4 lg:grid-cols-2">
          {drafts.length ? (
            drafts.map((draft) => <DraftCard key={draft.id} draft={draft} />)
          ) : (
            <div className="lg:col-span-2">
              <EmptyState
                icon={FileText}
                title="No drafts yet"
                description="Drafts appear after the copywriter node completes."
              />
            </div>
          )}
        </div>
      </div>

      {campaign && (
        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Campaign record</h2>
            <Badge tone="slate">{campaign.status}</Badge>
          </div>
          <div className="grid gap-4 p-4 sm:grid-cols-2">
            <div>
              <p className="label">Objective</p>
              <p className="text-[12.5px] leading-5 text-slate-300">{campaign.objective}</p>
            </div>
            <div>
              <p className="label">Platforms</p>
              <div className="flex flex-wrap gap-1.5">
                {(campaign.platforms || []).map((platform) => (
                  <Badge key={platform} tone="slate">
                    {platform}
                  </Badge>
                ))}
              </div>
            </div>
            {campaign.strategy && Object.keys(campaign.strategy).length > 0 && (
              <div className="sm:col-span-2">
                <p className="label">Strategy</p>
                <pre className="scroll-thin max-h-72 overflow-auto rounded-xl border border-white/8 bg-ink-950/70 p-3 font-mono text-[11px] leading-5 text-slate-400">
                  {JSON.stringify(campaign.strategy, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}

      {bundle?.report && (
        <button
          type="button"
          onClick={onOpenReport}
          className="panel panel-hover flex w-full items-center justify-between gap-3 p-4 text-left"
        >
          <span className="flex items-center gap-3">
            <span className="grid size-9 place-items-center rounded-lg border border-sky-400/20 bg-sky-400/[0.06] text-sky-300">
              <BookOpen className="size-4" />
            </span>
            <span>
              <span className="block text-[13px] font-semibold text-slate-200">Research report</span>
              <span className="mt-0.5 block text-[11px] text-slate-500">
                {bundle.report.source_count} sources · {bundle.report.verified_facts?.length || 0} verified facts
              </span>
            </span>
          </span>
          <ArrowUpRight className="size-4 text-slate-500" />
        </button>
      )}

      <div className="panel">
        <div className="panel-head">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Agent outputs</h2>
            <p className="mt-0.5 text-xs text-slate-ink">
              Large artifacts are stored in the database by ID; the graph state only carries summaries.
            </p>
          </div>
          <Badge tone="slate">{outputs.length}</Badge>
        </div>
        <div className="divide-y divide-white/[0.05]">
          {outputs.length ? (
            outputs.map((output, index) => (
              <details key={output.id} className="group" open={index === 0}>
                <summary className="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 transition hover:bg-white/[0.02]">
                  <div className="min-w-0">
                    <p className="text-[12.5px] font-medium text-slate-200">
                      {output.summary || agentLabel(output.agent)}
                    </p>
                    <p className="mt-0.5 text-[10.5px] text-slate-600">
                      {agentLabel(output.agent)} · {output.content_type} · {timeAgo(output.created_at)}
                    </p>
                  </div>
                  <ChevronDown className="size-4 shrink-0 text-slate-500 transition group-open:rotate-180" />
                </summary>
                <div className="border-t border-white/5 bg-ink-950/40 px-4 py-3">
                  <MarkdownView content={output.content} />
                  {output.meta?.is_mock && (
                    <div className="mt-2">
                      <MockBadge label="generated by mock provider" />
                    </div>
                  )}
                </div>
              </details>
            ))
          ) : (
            <EmptyState icon={Database} title="No agent outputs yet" />
          )}
        </div>
      </div>

      {analytics.length > 0 && (
        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Analytics</h2>
            {analytics.some((item) => item.is_mock) && <MockBadge label="mock metrics" />}
          </div>
          <div className="grid gap-4 p-4 lg:grid-cols-2">
            {analytics.map((item) => (
              <div key={item.id} className="rounded-xl border border-white/6 bg-white/[0.02] p-3">
                <div className="flex items-center justify-between">
                  <p className="text-[12.5px] font-medium capitalize text-slate-200">{item.platform || "all"}</p>
                  <span className="text-[10px] text-slate-600">{formatDate(item.collected_at)}</span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {Object.entries(item.metrics || {}).map(([key, value]) => (
                    <div key={key} className="rounded-lg bg-ink-950/60 px-2 py-1.5">
                      <p className="text-[9.5px] uppercase tracking-wide text-slate-600">{key.replace(/_/g, " ")}</p>
                      <p className="font-mono text-sm text-slate-200">{String(value)}</p>
                    </div>
                  ))}
                </div>
                {item.insights?.length > 0 && (
                  <ul className="mt-2 space-y-1">
                    {item.insights.map((insight, index) => (
                      <li key={index} className="flex items-start gap-1.5 text-[11px] leading-5 text-slate-400">
                        <Sparkles className="mt-0.5 size-3 shrink-0 text-mint-400/70" /> {insight}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {publications.length > 0 && (
        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Publication log</h2>
            {publications.some((item) => item.mode === "mock") && <MockBadge />}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b border-white/6 text-left text-[10px] uppercase tracking-wide text-slate-600">
                  <th className="px-4 py-2.5">Platform</th>
                  <th className="px-4 py-2.5">Adapter</th>
                  <th className="px-4 py-2.5">Mode</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">External id</th>
                  <th className="px-4 py-2.5">Time</th>
                </tr>
              </thead>
              <tbody>
                {publications.map((item) => (
                  <tr key={item.id} className="border-b border-white/[0.04]">
                    <td className="px-4 py-2.5 capitalize text-slate-200">{item.platform}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400">{item.adapter}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={item.mode === "mock" ? "amber" : "mint"}>{item.mode}</Badge>
                    </td>
                    <td className="px-4 py-2.5 capitalize text-slate-300">{item.status}</td>
                    <td className="px-4 py-2.5 font-mono text-[10.5px] text-slate-500">
                      {item.external_id || "—"}
                    </td>
                    <td className="px-4 py-2.5 text-[11px] text-slate-500">
                      {formatDate(item.published_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function ReportView({ report }) {
  return (
    <div className="grid gap-5 xl:grid-cols-[1.7fr_1fr]">
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">{report.title}</h2>
            <p className="mt-0.5 text-xs text-slate-ink">
              {report.source_count} sources · {formatDate(report.created_at)}
            </p>
          </div>
          {report.sources?.some((source) => source.is_mock) && <MockBadge label="mock sources" />}
        </div>
        <div className="p-5">
          <div className="mb-5 rounded-xl border border-mint-400/15 bg-mint-400/[0.03] p-4">
            <p className="eyebrow mb-1.5">Executive summary</p>
            <p className="text-[13.5px] leading-6 text-slate-300">{report.executive_summary}</p>
          </div>
          <MarkdownView content={report.report_markdown} />
        </div>
      </div>

      <div className="space-y-5">
        {report.limitations?.length > 0 && (
          <div className="panel">
            <div className="panel-head">
              <h2 className="text-sm font-semibold text-slate-100">Limitations</h2>
              <TriangleAlert className="size-4 text-amber-glow" />
            </div>
            <ul className="space-y-2 p-4">
              {report.limitations.map((limitation, index) => (
                <li key={index} className="flex items-start gap-2 text-[11.5px] leading-5 text-slate-400">
                  <span className="mt-1.5 size-1 shrink-0 rounded-full bg-amber-glow" />
                  {limitation}
                </li>
              ))}
            </ul>
          </div>
        )}

        {report.verified_facts?.length > 0 && (
          <div className="panel">
            <div className="panel-head">
              <h2 className="text-sm font-semibold text-slate-100">Verified facts</h2>
              <CheckCircle2 className="size-4 text-mint-400" />
            </div>
            <ul className="space-y-2 p-4">
              {report.verified_facts.map((fact, index) => (
                <li key={index} className="rounded-lg border border-white/6 bg-white/[0.02] p-2.5 text-[11.5px] leading-5 text-slate-400">
                  {typeof fact === "string" ? fact : fact.statement || JSON.stringify(fact)}
                  {fact?.source_url && (
                    <a href={fact.source_url} target="_blank" rel="noreferrer" className="mt-1 block text-[10.5px] text-mint-400">
                      {fact.source_url}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="panel">
          <div className="panel-head">
            <h2 className="text-sm font-semibold text-slate-100">Sources</h2>
            <Badge tone="slate">{report.sources?.length || 0}</Badge>
          </div>
          <ul className="divide-y divide-white/[0.05]">
            {(report.sources || []).map((source, index) => (
              <li key={`${source.url}-${index}`} className="px-4 py-2.5">
                <a
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11.5px] font-medium text-slate-300 hover:text-mint-300"
                >
                  {source.title || source.url}
                </a>
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[9.5px] text-slate-600">{source.source_type}</span>
                  {source.is_mock && <MockBadge />}
                </div>
              </li>
            ))}
            {!report.sources?.length && (
              <li className="px-4 py-6 text-center text-xs text-slate-500">No sources recorded.</li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}

function buildPipeline(workflow, bundle) {
  if (!workflow) return [];
  const isResearch = workflow.kind === "research";
  const base = isResearch ? RESEARCH_PIPELINE : MARKETING_PIPELINE;
  const tasks = workflow.tasks || [];
  const doneAgents = new Set(
    tasks.filter((task) => task.status === "completed").map((task) => task.agent),
  );
  const failedAgents = new Set(
    tasks.filter((task) => task.status === "failed").map((task) => task.agent),
  );
  const current = workflow.current_agent;
  const approval = bundle?.approval;

  return base.map((step) => {
    let state = "pending";
    if (step.key === "approval_gate") {
      if (approval?.status === "approved") state = "done";
      else if (approval?.status === "pending" || workflow.status === "awaiting_approval") state = "active";
      else if (approval?.status === "expired" || approval?.status === "rejected") state = "error";
      else if (doneAgents.has("copywriter") || doneAgents.has("research.synthesizer")) state = "pending";
    } else if (step.key === "research.synthesizer") {
      if (bundle?.report) state = "done";
      else if (current === step.key) state = "active";
    } else if (failedAgents.has(step.key)) {
      state = "error";
    } else if (doneAgents.has(step.key)) {
      state = "done";
    } else if (current === step.key) {
      state = "active";
    } else if (workflow.status === "running" && step.key === "planner") {
      state = "active";
    }
    return { ...step, state, locked: step.key === "publisher" && approval?.status !== "approved" };
  });
}
