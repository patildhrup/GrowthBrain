import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  BookOpen,
  CalendarDays,
  ExternalLink,
  FlaskConical,
  Layers,
  Search,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { WORKFLOW_STATUS } from "../lib/constants";
import { formatDate, formatDay } from "../lib/format";
import {
  Badge,
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  Modal,
  PageHeader,
  Spinner,
  StatusBadge,
} from "../components/ui";
import MarkdownView from "../components/MarkdownView";

export default function ResearchHistory() {
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [report, setReport] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState(null);

  const { data, loading, error, refetch } = useApi(
    () => endpoints.researchHistory({ limit: 100 }),
    [],
    { pollMs: 20000 },
  );

  const items = (data || []).filter((item) => {
    if (!filter.trim()) return true;
    return item.query.toLowerCase().includes(filter.trim().toLowerCase());
  });

  const openReport = async (item) => {
    setSelected(item);
    setReport(null);
    setReportError(null);
    if (!item.report_id) {
      setReportError("This research run has not produced a report yet.");
      return;
    }
    setReportLoading(true);
    try {
      const result = await endpoints.researchReport(item.workflow_id);
      setReport(result);
    } catch (err) {
      setReportError(
        err?.friendlyMessage || err?.response?.data?.detail || "Could not load the report.",
      );
    } finally {
      setReportLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Library"
        title="Research history"
        description="Every brief, its status, source count and final report. Reports remain linked to their originating workflow."
        actions={
          <Link to="/research" className="btn-primary btn-sm">
            <FlaskConical className="size-3.5" /> New research
          </Link>
        }
      />

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="relative min-w-[240px] flex-1 sm:max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-600" />
          <input
            className="input pl-9"
            placeholder="Filter by question…"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          />
        </div>
        <Badge tone="slate">{items.length} briefs</Badge>
        <span className="text-[11px] text-slate-600">Sorted newest first</span>
      </div>

      {error && <ErrorBlock error={error} onRetry={refetch} className="mb-5" />}

      <div className="panel overflow-hidden">
        {loading && !data ? (
          <div className="p-5">
            <LoadingBlock rows={5} />
          </div>
        ) : !items.length ? (
          <EmptyState
            icon={BookOpen}
            title={filter ? "No briefs match that filter" : "No research history yet"}
            description={
              filter
                ? "Try a different keyword."
                : "Run a research brief and its cited report will appear here."
            }
            action={
              !filter && (
                <Link to="/research" className="btn-primary btn-sm">
                  Start research
                </Link>
              )
            }
          />
        ) : (
          <ul className="divide-y divide-white/[0.05]">
            {items.map((item) => (
              <li key={item.id} className="group flex flex-col gap-3 p-4 transition hover:bg-white/[0.02] sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => openReport(item)}
                    className="text-left text-[13.5px] font-medium text-slate-200 transition group-hover:text-mint-300"
                  >
                    <span className="line-clamp-2">{item.query}</span>
                  </button>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10.5px] text-slate-600">
                    <span className="flex items-center gap-1">
                      <Layers className="size-3" /> depth {item.depth}
                    </span>
                    <span className="flex items-center gap-1">
                      <BookOpen className="size-3" /> {item.source_count || 0} sources
                    </span>
                    <span className="flex items-center gap-1">
                      <CalendarDays className="size-3" /> {formatDay(item.created_at)}
                    </span>
                    {item.completed_at && <span>completed {formatDate(item.completed_at)}</span>}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <StatusBadge status={item.status} map={WORKFLOW_STATUS} />
                  <button
                    type="button"
                    onClick={() => openReport(item)}
                    disabled={!item.report_id}
                    className="btn-ghost btn-sm disabled:opacity-40"
                  >
                    <BookOpen className="size-3.5" /> Report
                  </button>
                  <Link to={`/workflows/${item.workflow_id}`} className="btn-ghost btn-sm" title="Open workflow">
                    <ArrowUpRight className="size-3.5" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={report?.title || selected?.query || "Research report"}
        width="max-w-3xl"
        footer={
          selected && (
            <Link to={`/workflows/${selected.workflow_id}`} className="btn-ghost btn-sm">
              Open full workflow <ArrowUpRight className="size-3.5" />
            </Link>
          )
        }
      >
        {reportLoading ? (
          <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-400">
            <Spinner /> Loading report…
          </div>
        ) : reportError ? (
          <ErrorBlock error={{ message: reportError }} />
        ) : report ? (
          <div>
            <div className="mb-5 flex flex-wrap items-center gap-2">
              <Badge tone="blue">{report.source_count} sources</Badge>
              <Badge tone="slate">{formatDay(report.created_at)}</Badge>
              {report.sources?.some((source) => source.is_mock) && (
                <Badge tone="amber">contains mock sources</Badge>
              )}
            </div>
            <div className="mb-5 rounded-xl border border-white/6 bg-white/[0.02] p-4">
              <p className="eyebrow mb-1.5">Executive summary</p>
              <p className="text-[13.5px] leading-6 text-slate-300">{report.executive_summary}</p>
            </div>
            <MarkdownView content={report.report_markdown} />
            {report.sources?.length > 0 && (
              <div className="mt-6 border-t border-white/6 pt-5">
                <h3 className="mb-3 text-sm font-semibold text-slate-100">Sources</h3>
                <ul className="space-y-2">
                  {report.sources.map((source, index) => (
                    <li key={`${source.url}-${index}`} className="flex items-start gap-2 text-[12px]">
                      <span className="mt-0.5 font-mono text-[10px] text-slate-600">{index + 1}.</span>
                      <span className="min-w-0">
                        <a
                          href={source.url}
                          target="_blank"
                          rel="noreferrer"
                          className="link inline-flex items-center gap-1 break-all"
                        >
                          {source.title || source.url} <ExternalLink className="size-3 shrink-0" />
                        </a>
                        {source.is_mock && (
                          <span className="ml-2 align-middle">
                            <Badge tone="amber">mock</Badge>
                          </span>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
