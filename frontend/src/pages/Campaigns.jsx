import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  CalendarDays,
  Layers,
  Megaphone,
  Target,
  TrendingUp,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { formatDay } from "../lib/format";
import { Badge, EmptyState, ErrorBlock, LoadingBlock, PageHeader, StatusBadge } from "../components/ui";
import { WORKFLOW_STATUS } from "../lib/constants";

const CAMPAIGN_TONE = {
  planning: "blue",
  approved: "mint",
  revision: "amber",
  publishing: "blue",
  completed: "mint",
  blocked: "rose",
};

export default function Campaigns() {
  const { data, loading, error, refetch } = useApi(() => endpoints.campaigns(), [], { pollMs: 20000 });

  return (
    <div>
      <PageHeader
        eyebrow="Library"
        title="Campaigns"
        description="Campaign records created by marketing workflows. Strategy and status stay linked to the run that produced them."
        actions={
          <Link to="/marketing" className="btn-primary btn-sm">
            <Megaphone className="size-3.5" /> New campaign
          </Link>
        }
      />

      {error && <ErrorBlock error={error} onRetry={refetch} className="mb-5" />}

      {loading && !data ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="skeleton h-44 rounded-2xl" />
          ))}
        </div>
      ) : !data?.length ? (
        <div className="panel">
          <EmptyState
            icon={Layers}
            title="No campaigns yet"
            description="Launch a marketing workflow to create your first campaign record."
            action={
              <Link to="/marketing" className="btn-primary btn-sm">
                Configure a campaign
              </Link>
            }
          />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((campaign) => (
            <article key={campaign.id} className="panel panel-hover flex flex-col p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="mono text-[10px] uppercase tracking-wide text-slate-600">
                    {campaign.id}
                  </p>
                  <h2 className="mt-1.5 line-clamp-2 text-[15px] font-semibold text-slate-100">
                    {campaign.name}
                  </h2>
                </div>
                <StatusBadge
                  status={campaign.status}
                  map={WORKFLOW_STATUS}
                  className={`border ${CAMPAIGN_TONE[campaign.status] ? "" : ""}`}
                />
              </div>

              <p className="mt-2 line-clamp-2 text-[12.5px] leading-5 text-slate-400">
                {campaign.objective || "No objective recorded."}
              </p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {(campaign.platforms || []).map((platform) => (
                  <Badge key={platform} tone="slate">
                    {platform}
                  </Badge>
                ))}
                {!campaign.platforms?.length && <span className="text-[11px] text-slate-600">No platforms</span>}
              </div>

              <div className="mt-auto flex items-center justify-between gap-2 border-t border-white/6 pt-3.5 text-[10.5px] text-slate-600">
                <span className="flex items-center gap-1.5">
                  <CalendarDays className="size-3" /> {formatDay(campaign.created_at)}
                </span>
                <Link
                  to={`/workflows/${campaign.workflow_id}`}
                  className="inline-flex items-center gap-1 font-medium text-mint-400 hover:text-mint-300"
                >
                  Open run <ArrowUpRight className="size-3" />
                </Link>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
