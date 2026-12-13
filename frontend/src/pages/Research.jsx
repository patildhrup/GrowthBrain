import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  FlaskConical,
  Info,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { WORKFLOW_STATUS } from "../lib/constants";
import {
  Badge,
  ErrorBlock,
  Field,
  InlineNote,
  LoadingBlock,
  PageHeader,
  Section,
  Spinner,
  StatusBadge,
} from "../components/ui";

const DEPTH_LABELS = {
  1: "Quick scan",
  2: "Standard",
  3: "Deep",
  4: "Exhaustive",
  5: "Maximum",
};

const SAMPLE_QUERY =
  "Should a mid-market B2B SaaS company build its agent orchestration layer on LangGraph or a managed workflow platform in 2026?";

export default function Research() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [depth, setDepth] = useState(2);
  const [focusAreas, setFocusAreas] = useState([]);
  const [focusInput, setFocusInput] = useState("");
  const [maxIterations, setMaxIterations] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [touched, setTouched] = useState(false);

  const { data: history, loading: historyLoading } = useApi(
    () => endpoints.researchHistory({ limit: 8 }),
    [],
    { pollMs: 15000 },
  );

  const addFocus = () => {
    const value = focusInput.trim();
    if (!value) return;
    if (!focusAreas.includes(value) && focusAreas.length < 8) {
      setFocusAreas((current) => [...current, value]);
    }
    setFocusInput("");
  };

  const submit = async (event) => {
    event.preventDefault();
    setTouched(true);
    if (query.trim().length < 8) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await endpoints.startResearch({
        query: query.trim(),
        depth,
        focus_areas: focusAreas,
        max_iterations: maxIterations ? Number(maxIterations) : null,
      });
      navigate(`/workflows/${result.workflow_id}`);
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Research workflow"
        title="Ask a hard question"
        description="Specialist research agents gather evidence, cross-check sources and synthesise a cited report with explicit limitations."
        actions={
          <>
            <button
              type="button"
              onClick={() => setQuery(SAMPLE_QUERY)}
              className="btn-ghost btn-sm"
            >
              <Sparkles className="size-3.5" /> Use sample question
            </button>
            <Link to="/research-history" className="btn-ghost btn-sm">
              <BookOpen className="size-3.5" /> Report library
            </Link>
          </>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
        <form onSubmit={submit} className="panel" noValidate>
          <div className="panel-head">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Research brief</h2>
              <p className="mt-0.5 text-xs text-slate-ink">Be specific — the planner decomposes the question.</p>
            </div>
            <Badge tone="blue">Research</Badge>
          </div>

          <div className="space-y-5 p-5">
            <Field
              label="Research question"
              hint="Minimum 8 characters. A decision or trade-off works best."
              error={touched && query.trim().length < 8 ? "Please enter at least 8 characters." : null}
            >
              <textarea
                rows={4}
                className={`input resize-y ${touched && query.trim().length < 8 ? "input-error" : ""}`}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Should we build on LangGraph or buy a managed workflow platform?"
                maxLength={4000}
              />
            </Field>

            <Field label="Depth" hint="Controls how many evidence passes the planner schedules.">
              <div className="grid grid-cols-5 gap-1.5 rounded-xl border border-white/8 bg-ink-900/60 p-1.5">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setDepth(value)}
                    className={`rounded-lg px-2 py-2 text-center transition ${
                      depth === value
                        ? "bg-mint-400 text-ink-950 shadow-[0_6px_18px_-8px_rgba(62,224,174,0.9)]"
                        : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                    }`}
                  >
                    <span className="block font-mono text-sm font-bold">{value}</span>
                    <span className="mt-0.5 block text-[9px] uppercase tracking-wide opacity-80">
                      {DEPTH_LABELS[value]}
                    </span>
                  </button>
                ))}
              </div>
            </Field>

            <Field
              label="Focus areas"
              hint="Optional. Press Enter to add up to 8 areas."
            >
              <div className="flex gap-2">
                <input
                  className="input"
                  value={focusInput}
                  onChange={(event) => setFocusInput(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === ",") {
                      event.preventDefault();
                      addFocus();
                    }
                  }}
                  placeholder="e.g. ecosystem maturity, operational risk"
                />
                <button type="button" onClick={addFocus} className="btn-ghost shrink-0">
                  <Plus className="size-4" /> Add
                </button>
              </div>
              {focusAreas.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {focusAreas.map((area) => (
                    <span key={area} className="chip">
                      {area}
                      <button
                        type="button"
                        onClick={() => setFocusAreas((current) => current.filter((item) => item !== area))}
                        className="text-slate-500 hover:text-rose-glow"
                        aria-label={`Remove ${area}`}
                      >
                        <X className="size-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </Field>

            <Field label="Max iterations" hint="Optional hard cap. Defaults to the server policy.">
              <input
                type="number"
                min={1}
                max={8}
                className="input max-w-[180px]"
                value={maxIterations}
                onChange={(event) => setMaxIterations(event.target.value)}
                placeholder="Auto"
              />
            </Field>

            {error && <ErrorBlock error={error} />}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/6 pt-4">
              <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <Info className="size-3.5" /> Sources are deduplicated by canonical URL + content hash.
              </p>
              <button type="submit" disabled={submitting} className="btn-primary">
                {submitting ? <Spinner className="size-4" /> : <Search className="size-4" />}
                {submitting ? "Planning research…" : "Start research"}
              </button>
            </div>
          </div>
        </form>

        <div className="space-y-5">
          <Section title="Research roster" description="Each agent owns a distinct evidence lane.">
            <div className="space-y-2.5">
              {[
                ["Planner", "Decomposes the question, sequences evidence"],
                ["Competitor", "Maps players, positioning, moves"],
                ["Ecosystem", "GitHub repos, releases, momentum"],
                ["Framework", "Technical trade-offs and fit"],
                ["Partner", "Integration and channel candidates"],
                ["Synthesis", "Cited report + limitations"],
              ].map(([title, text], index) => (
                <div key={title} className="flex gap-3">
                  <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border border-white/10 bg-white/[0.03] font-mono text-[10px] text-slate-400">
                    {index + 1}
                  </span>
                  <div>
                    <p className="text-[13px] font-medium text-slate-200">{title}</p>
                    <p className="text-[11px] leading-5 text-slate-500">{text}</p>
                  </div>
                </div>
              ))}
            </div>
          </Section>

          <InlineNote tone="amber">
            When <span className="font-mono">MOCK_EXTERNAL_APIS=true</span>, every source is synthetic and labelled.
            Reports still run through the real graph, memory and persistence layers.
          </InlineNote>

          <Section
            title="Recent research"
            description="Latest briefs and their reports."
            actions={
              <Link to="/research-history" className="text-xs text-mint-400 hover:text-mint-300">
                All <ArrowRight className="inline size-3" />
              </Link>
            }
            bodyClass="p-4"
          >
            {historyLoading && !history ? (
              <LoadingBlock rows={3} />
            ) : (
              <div className="space-y-2">
                {(history || []).slice(0, 8).map((item) => (
                  <Link
                    key={item.id}
                    to={`/workflows/${item.workflow_id}`}
                    className="block rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5 transition hover:border-sky-400/25 hover:bg-white/[0.04]"
                  >
                    <p className="line-clamp-2 text-[12.5px] font-medium text-slate-200">{item.query}</p>
                    <div className="mt-1.5 flex items-center justify-between gap-2 text-[10.5px] text-slate-600">
                      <span className="flex items-center gap-1.5">
                        <FlaskConical className="size-3" /> depth {item.depth} · {item.source_count || 0} sources
                      </span>
                      <StatusBadge status={item.status} map={WORKFLOW_STATUS} />
                    </div>
                  </Link>
                ))}
                {history && history.length === 0 && (
                  <p className="py-6 text-center text-xs text-slate-500">No research yet.</p>
                )}
              </div>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}
