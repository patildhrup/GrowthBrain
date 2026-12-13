import { Link } from "react-router-dom";
import { ArrowUpRight, Bot } from "lucide-react";
import { agentLabel, WORKFLOW_STATUS } from "../lib/constants";
import { shortId, timeAgo } from "../lib/format";
import { Badge, EmptyState, StatusBadge } from "./ui";

export default function WorkflowTable({ workflows = [], emptyTitle = "No workflows yet", emptyDescription }) {
  if (!workflows.length) {
    return (
      <EmptyState
        icon={Bot}
        title={emptyTitle}
        description={emptyDescription || "Launch a campaign or a research brief to see agent runs here."}
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] border-collapse text-sm">
        <thead>
          <tr className="border-b border-white/6 text-left text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-600">
            <th className="pb-2 pl-1 pr-4 font-semibold">Workflow</th>
            <th className="px-3 pb-2 font-semibold">Kind</th>
            <th className="px-3 pb-2 font-semibold">Status</th>
            <th className="px-3 pb-2 font-semibold">Active agent</th>
            <th className="px-3 pb-2 font-semibold">Updated</th>
            <th className="pb-2 pl-3 pr-1" />
          </tr>
        </thead>
        <tbody>
          {workflows.map((workflow) => (
            <tr
              key={workflow.id}
              className="group border-b border-white/[0.04] transition hover:bg-white/[0.02]"
            >
              <td className="py-3 pl-1 pr-4">
                <Link to={`/workflows/${workflow.id}`} className="block min-w-0">
                  <p className="truncate font-medium text-slate-200 group-hover:text-mint-300">
                    {workflow.title}
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-slate-600">
                    {shortId(workflow.id, 12)}
                  </p>
                </Link>
              </td>
              <td className="px-3 py-3">
                <Badge tone={workflow.kind === "marketing" ? "mint" : "blue"}>
                  {workflow.kind}
                </Badge>
              </td>
              <td className="px-3 py-3">
                <StatusBadge status={workflow.status} map={WORKFLOW_STATUS} />
              </td>
              <td className="px-3 py-3 text-[13px] text-slate-400">
                {workflow.current_agent ? agentLabel(workflow.current_agent) : "—"}
              </td>
              <td className="px-3 py-3 text-[12px] text-slate-500">{timeAgo(workflow.updated_at)}</td>
              <td className="py-3 pl-3 pr-1 text-right">
                <Link
                  to={`/workflows/${workflow.id}`}
                  className="inline-grid size-7 place-items-center rounded-lg text-slate-500 transition hover:bg-white/5 hover:text-mint-400"
                  aria-label={`Open ${workflow.title}`}
                >
                  <ArrowUpRight className="size-4" />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
