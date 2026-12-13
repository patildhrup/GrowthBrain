import { Link } from "react-router-dom";
import {
  ArrowRight,
  ChartNoAxesColumn,
  Database,
  FlaskConical,
  Megaphone,
  Radio,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Workflow,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { agentLabel, WORKFLOW_STATUS } from "../lib/constants";
import { pct, timeAgo } from "../lib/format";
import {
  Badge,
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  Section,
  Spinner,
  StatCard,
  StatusBadge,
} from "../components/ui";
import WorkflowTable from "../components/WorkflowTable";

const STATUS_COLORS = {
  completed: "bg-mint-400",
  running: "bg-sky-400",
  awaiting_approval: "bg-amber-glow",
  failed: "bg-rose-glow",
  blocked: "bg-rose-glow",
  approval_expired: "bg-rose-glow",
  cancelled: "bg-slate-600",
  pending: "bg-slate-500",
};

export default function Dashboard() {
  const { data, loading, error, refetch } = useApi(() => endpoints.dashboard(), [], { pollMs: 15000 });

  const workflows = data?.workflows || {};
  const content = data?.content || {};
  const runtime = data?.runtime;

  return (
    <div>
      <PageHeader
        eyebrow="Command center"
        title="Dashboard"
        description="Live posture across marketing runs, research briefs, approvals and published content."
        actions={
          <>
            <button type="button" onClick={() => refetch()} className="btn-ghost btn-sm">
              <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <Link to="/marketing" className="btn-primary btn-sm">
              <Megaphone className="size-3.5" /> New campaign
            </Link>
          </>
        }
      />

      {error && <ErrorBlock error={error} onRetry={refetch} className="mb-5" />}

      {loading && !data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="skeleton h-28 rounded-2xl" />
          ))}
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Total workflows"
              value={workflows.total ?? 0}
              hint={`${workflows.marketing ?? 0} marketing · ${workflows.research ?? 0} research`}
              icon={Workflow}
            />
            <StatCard
              label="Active now"
              value={workflows.running ?? 0}
              hint={`${workflows.awaiting_approval ?? 0} waiting on a human`}
              icon={Radio}
              tone="blue"
            />
            <StatCard
              label="Pending approvals"
              value={data?.approvals?.pending ?? 0}
              hint="Publishing is blocked until approved"
              icon={ShieldCheck}
              tone="amber"
            />
            <StatCard
              label="Published posts"
              value={content.published ?? 0}
              hint={`${content.scheduled ?? 0} scheduled · ${content.drafts ?? 0} drafts`}
              icon={Send}
            />
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MiniStat label="Completed runs" value={workflows.completed ?? 0} icon={TrendingUp} />
            <MiniStat label="Research sources" value={content.sources ?? 0} icon={FlaskConical} hint={`${content.mock_sources ?? 0} mock`} />
            <MiniStat label="Memory items" value={content.memory_items ?? 0} icon={Database} />
            <MiniStat label="Blocked / failed" value={(workflows.blocked ?? 0) + (workflows.failed ?? 0)} icon={ShieldCheck} tone="rose" />
          </div>

          <div className="mt-6 grid gap-5 xl:grid-cols-[1.65fr_1fr]">
            <div className="space-y-5">
              <Section
                title="Recent workflows"
                description="Every agent run is persisted and replayable."
                actions={
                  <Link to="/campaigns" className="text-xs font-medium text-mint-400 hover:text-mint-300">
                    Campaigns <ArrowRight className="inline size-3" />
                  </Link>
                }
                bodyClass="p-4"
              >
                {loading && !data ? (
                  <LoadingBlock rows={4} />
                ) : (
                  <WorkflowTable workflows={data?.recent_workflows || []} />
                )}
              </Section>

              <Section title="Status breakdown" description="Distribution of workflow states.">
                <StatusBreakdown data={data?.status_breakdown || []} total={workflows.total || 0} />
              </Section>
            </div>

            <div className="space-y-5">
              <Section
                title="Live activity"
                description="Latest agent, tool and approval events."
                actions={<Radio className="size-3.5 text-mint-400" />}
                bodyClass="p-4"
              >
                <ActivityFeed events={data?.recent_events || []} />
              </Section>

              <Section title="Runtime" description="Resolved from server-side configuration.">
                {runtime ? (
                  <dl className="space-y-2.5 text-xs">
                    <Row label="Environment" value={runtime.environment} />
                    <Row label="Search" value={runtime.search_provider} mono />
                    <Row label="Publishing" value={runtime.publishing_mode} mono />
                    <Row label="Checkpointer" value={runtime.checkpointer} mono />
                    <Row label="Database" value={runtime.database_backend} mono />
                    <Row
                      label="External APIs"
                      value={runtime.mock_external_apis ? "mock" : "live"}
                      mono
                      tone={runtime.mock_external_apis ? "amber" : "mint"}
                    />
                    <Row label="Approval TTL" value={`${runtime.approval_ttl_minutes} min`} mono />
                  </dl>
                ) : (
                  <LoadingBlock rows={3} />
                )}
                <Link
                  to="/settings"
                  className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-mint-400 hover:text-mint-300"
                >
                  Manage providers & tools <ArrowRight className="size-3" />
                </Link>
              </Section>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function MiniStat({ label, value, icon: Icon, hint, tone = "mint" }) {
  const toneClass =
    tone === "rose"
      ? "text-rose-glow border-rose-glow/20 bg-rose-glow/[0.05]"
      : "text-mint-400 border-mint-400/15 bg-mint-400/[0.05]";
  return (
    <div className="panel flex items-center gap-3 p-3.5">
      <span className={`grid size-8 place-items-center rounded-lg border ${toneClass}`}>
        <Icon className="size-4" />
      </span>
      <div className="min-w-0">
        <p className="font-mono text-lg font-semibold leading-none text-slate-100">{value}</p>
        <p className="mt-1 truncate text-[11px] text-slate-500">
          {label}
          {hint ? ` · ${hint}` : ""}
        </p>
      </div>
    </div>
  );
}

function StatusBreakdown({ data, total }) {
  if (!data.length) {
    return <EmptyState icon={ChartNoAxesColumn} title="No runs yet" description="Statuses appear once workflows start." />;
  }
  return (
    <div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-white/5">
        {data.map((row) => (
          <div
            key={row.status}
            className={STATUS_COLORS[row.status] || "bg-slate-600"}
            style={{ width: `${Math.max((row.count / Math.max(total, 1)) * 100, 2)}%` }}
            title={`${row.status}: ${row.count}`}
          />
        ))}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {data.map((row) => (
          <div key={row.status} className="flex items-center justify-between rounded-lg border border-white/6 bg-white/[0.02] px-2.5 py-2">
            <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <span className={`size-1.5 rounded-full ${STATUS_COLORS[row.status] || "bg-slate-600"}`} />
              {WORKFLOW_STATUS[row.status]?.label || row.status}
            </span>
            <span className="font-mono text-xs text-slate-300">
              {row.count} <span className="text-slate-600">/ {pct(row.count, total)}</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ActivityFeed({ events }) {
  if (!events.length) {
    return <EmptyState icon={Radio} title="No activity yet" description="Start a workflow to see events stream in." />;
  }
  return (
    <ol className="space-y-3">
      {events.map((event) => (
        <li key={event.id} className="flex items-start gap-2.5">
          <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-mint-400/70" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12.5px] text-slate-300">{event.message || event.type}</p>
            <p className="mt-0.5 flex items-center gap-1.5 text-[10.5px] text-slate-600">
              <span className="font-mono">{event.type}</span>
              {event.agent && <span>· {agentLabel(event.agent)}</span>}
              <span>· {timeAgo(event.created_at)}</span>
            </p>
          </div>
          <Link
            to={`/workflows/${event.workflow_id}`}
            className="shrink-0 text-slate-600 transition hover:text-mint-400"
            title="Open workflow"
          >
            <ArrowRight className="size-3.5" />
          </Link>
        </li>
      ))}
    </ol>
  );
}

function Row({ label, value, mono, tone }) {
  const toneClass =
    tone === "amber" ? "text-amber-glow" : tone === "mint" ? "text-mint-300" : "text-slate-300";
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-slate-ink">{label}</dt>
      <dd className={`${mono ? "font-mono" : ""} truncate ${toneClass}`}>
        {tone === "amber" ? <Badge tone="amber">{value}</Badge> : value}
      </dd>
    </div>
  );
}
