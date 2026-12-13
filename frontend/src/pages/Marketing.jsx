import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import {
  ArrowRight,
  Check,
  Clock,
  Info,
  Layers,
  Lock,
  Megaphone,
  Play,
  Sparkles,
  Wand2,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { PLATFORMS } from "../lib/constants";
import { errorMessage, formatDay } from "../lib/format";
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
import { WORKFLOW_STATUS } from "../lib/constants";
import WorkflowTable from "../components/WorkflowTable";

const DEFAULT_FORM = {
  product_name: "",
  product_description: "",
  objective: "",
  target_audience: "",
  brand_voice: "",
  platforms: ["linkedin"],
  website: "",
  campaign_name: "",
  duration_days: 30,
  max_iterations: "",
  posting_timezone: "UTC",
  schedule_posts: false,
};

const SAMPLES = {
  product_name: "SignalForge",
  product_description:
    "SignalForge helps B2B revenue teams turn messy market signals into prioritised account plays with a complete audit trail.",
  objective: "Book 20 qualified discovery calls in 6 weeks from organic social.",
  target_audience:
    "Revenue operations leaders and heads of demand gen at 100–800 person B2B SaaS companies.",
  brand_voice: "Direct, evidence-led and allergic to hype. Short sentences. No buzzwords.",
  campaign_name: "SignalForge Q1 demand test",
};

export default function Marketing() {
  const navigate = useNavigate();
  const [form, setForm] = useState(DEFAULT_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [touched, setTouched] = useState(false);

  const { data: runs, loading: runsLoading } = useApi(
    () => endpoints.workflows({ kind: "marketing", limit: 8 }),
    [],
    { pollMs: 12000 },
  );

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const togglePlatform = (id) => {
    setForm((current) => {
      const exists = current.platforms.includes(id);
      const platforms = exists
        ? current.platforms.filter((platform) => platform !== id)
        : [...current.platforms, id];
      return { ...current, platforms };
    });
  };

  const validation = validate(form);

  const submit = async (event) => {
    event.preventDefault();
    setTouched(true);
    if (Object.keys(validation).length) return;
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        ...form,
        duration_days: Number(form.duration_days),
        max_iterations: form.max_iterations ? Number(form.max_iterations) : null,
        website: form.website || null,
        campaign_name: form.campaign_name || null,
      };
      const result = await endpoints.startMarketing(payload);
      navigate(`/workflows/${result.workflow_id}`);
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  };

  const applySample = () => setForm((current) => ({ ...current, ...SAMPLES }));

  return (
    <div>
      <PageHeader
        eyebrow="Marketing workflow"
        title="Launch a campaign"
        description="The planner builds a task graph, agents research and draft, and a human must approve before the publisher can act."
        actions={
          <>
            <button type="button" onClick={applySample} className="btn-ghost btn-sm">
              <Sparkles className="size-3.5" /> Fill sample brief
            </button>
            <Link to="/approvals" className="btn-ghost btn-sm">
              <Lock className="size-3.5" /> Approval queue
            </Link>
          </>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
        <form onSubmit={submit} className="panel" noValidate>
          <div className="panel-head">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Campaign brief</h2>
              <p className="mt-0.5 text-xs text-slate-ink">Shared with every agent as the source of truth.</p>
            </div>
            <Badge tone="mint">Marketing</Badge>
          </div>

          <div className="space-y-5 p-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Product name" error={touched && validation.product_name}>
                <input
                  className={`input ${touched && validation.product_name ? "input-error" : ""}`}
                  value={form.product_name}
                  onChange={(event) => set("product_name", event.target.value)}
                  placeholder="SignalForge"
                  maxLength={120}
                />
              </Field>
              <Field label="Campaign name" hint="Optional — defaults to the product name.">
                <input
                  className="input"
                  value={form.campaign_name}
                  onChange={(event) => set("campaign_name", event.target.value)}
                  placeholder="Q1 demand test"
                  maxLength={200}
                />
              </Field>
            </div>

            <Field
              label="Product description"
              hint="What it does, for whom, and why it matters. Minimum 20 characters."
              error={touched && validation.product_description}
            >
              <textarea
                rows={3}
                className={`input resize-y ${touched && validation.product_description ? "input-error" : ""}`}
                value={form.product_description}
                onChange={(event) => set("product_description", event.target.value)}
                placeholder="SignalForge turns messy market signals into prioritised account plays…"
                maxLength={8000}
              />
            </Field>

            <Field label="Objective" hint="One measurable outcome for this campaign." error={touched && validation.objective}>
              <input
                className={`input ${touched && validation.objective ? "input-error" : ""}`}
                value={form.objective}
                onChange={(event) => set("objective", event.target.value)}
                placeholder="Book 20 qualified discovery calls in 6 weeks"
                maxLength={1000}
              />
            </Field>

            <Field
              label="Target audience"
              hint="Role, company size, context and pain."
              error={touched && validation.target_audience}
            >
              <textarea
                rows={2}
                className={`input resize-y ${touched && validation.target_audience ? "input-error" : ""}`}
                value={form.target_audience}
                onChange={(event) => set("target_audience", event.target.value)}
                placeholder="Revenue operations leaders at 100–800 person B2B SaaS companies"
                maxLength={2000}
              />
            </Field>

            <Field label="Brand voice" hint="Tone, do's and don'ts." error={touched && validation.brand_voice}>
              <textarea
                rows={2}
                className={`input resize-y ${touched && validation.brand_voice ? "input-error" : ""}`}
                value={form.brand_voice}
                onChange={(event) => set("brand_voice", event.target.value)}
                placeholder="Direct, evidence-led, allergic to hype"
                maxLength={1000}
              />
            </Field>

            <Field
              label="Platforms"
              hint="Each platform gets its own native draft."
              error={touched && validation.platforms}
            >
              <div className="flex flex-wrap gap-2">
                {PLATFORMS.map((platform) => {
                  const active = form.platforms.includes(platform.id);
                  return (
                    <button
                      key={platform.id}
                      type="button"
                      onClick={() => togglePlatform(platform.id)}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                        active
                          ? "border-mint-400/40 bg-mint-400/10 text-mint-300"
                          : "border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/20 hover:text-slate-200"
                      }`}
                    >
                      {active ? <Check className="size-3" /> : <span className="size-3 rounded-sm border border-current opacity-40" />}
                      {platform.label}
                    </button>
                  );
                })}
              </div>
            </Field>

            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Website" hint="Optional.">
                <input
                  className="input"
                  value={form.website}
                  onChange={(event) => set("website", event.target.value)}
                  placeholder="https://example.com"
                  maxLength={500}
                />
              </Field>
              <Field label="Duration (days)" hint="7–90.">
                <input
                  type="number"
                  min={7}
                  max={90}
                  className="input"
                  value={form.duration_days}
                  onChange={(event) => set("duration_days", event.target.value)}
                />
              </Field>
              <Field label="Max iterations" hint="Optional cap.">
                <input
                  type="number"
                  min={1}
                  max={8}
                  className="input"
                  value={form.max_iterations}
                  onChange={(event) => set("max_iterations", event.target.value)}
                  placeholder="Auto"
                />
              </Field>
            </div>

            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-white/8 bg-white/[0.02] p-3.5">
              <input
                type="checkbox"
                checked={form.schedule_posts}
                onChange={(event) => set("schedule_posts", event.target.checked)}
                className="mt-0.5 size-4 accent-mint-400"
              />
              <span>
                <span className="flex items-center gap-1.5 text-sm font-medium text-slate-200">
                  <Clock className="size-3.5 text-slate-ink" /> Schedule instead of publishing immediately
                </span>
                <span className="mt-0.5 block text-xs text-slate-ink">
                  Approved posts are spaced one day apart. Each scheduled post is re-verified before it goes out.
                </span>
              </span>
            </label>

            {error && <ErrorBlock error={error} />}

            {touched && Object.keys(validation).length > 0 && (
              <InlineNote tone="rose">
                Fix {Object.keys(validation).length} field(s) above before launching.
              </InlineNote>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/6 pt-4">
              <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <Info className="size-3.5" /> The run pauses at the approval gate. Nothing publishes automatically.
              </p>
              <button type="submit" disabled={submitting} className="btn-primary">
                {submitting ? <Spinner className="size-4" /> : <Play className="size-4" />}
                {submitting ? "Starting graph…" : "Launch campaign"}
              </button>
            </div>
          </div>
        </form>

        <div className="space-y-5">
          <Section title="Agent pipeline" description="Graph nodes, in execution order.">
            <div className="space-y-2.5">
              {[
                ["Planner", "Creates and re-orders tasks from the brief"],
                ["Trend watcher", "Scans competitor and category signals"],
                ["Strategist", "Positioning, messaging, content calendar"],
                ["Copywriter", "Platform-native drafts — no publish rights"],
                ["Approval gate", "Real LangGraph interrupt · human decides"],
                ["Publisher", "Re-verifies approval + content hash"],
                ["Analyst", "Collects outcomes, writes memory"],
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

          <InlineNote tone="amber" icon={Lock}>
            <strong className="font-semibold">Copywriter cannot publish.</strong> Tool permissions are enforced in the
            backend registry, not by prompt instructions.
          </InlineNote>

          <Section
            title="Recent marketing runs"
            description="Latest eight campaigns."
            actions={
              <Link to="/campaigns" className="text-xs text-mint-400 hover:text-mint-300">
                All <ArrowRight className="inline size-3" />
              </Link>
            }
            bodyClass="p-4"
          >
            {runsLoading && !runs ? (
              <LoadingBlock rows={3} />
            ) : (
              <div className="space-y-2">
                {(runs?.items || []).map((run) => (
                  <Link
                    key={run.id}
                    to={`/workflows/${run.id}`}
                    className="flex items-center justify-between gap-3 rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5 transition hover:border-mint-400/25 hover:bg-white/[0.04]"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-[12.5px] font-medium text-slate-200">{run.title}</p>
                      <p className="mt-0.5 text-[10.5px] text-slate-600">
                        {run.current_agent ? `${run.current_agent.replace(/_/g, " ")} · ` : ""}
                        {run.updated_at ? formatDay(run.updated_at) : ""}
                      </p>
                    </div>
                    <StatusBadge status={run.status} map={WORKFLOW_STATUS} />
                  </Link>
                ))}
                {runs && !runs.items?.length && (
                  <p className="py-6 text-center text-xs text-slate-500">No marketing runs yet.</p>
                )}
              </div>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}

function validate(form) {
  const errors = {};
  if (form.product_name.trim().length < 2) errors.product_name = "At least 2 characters.";
  if (form.product_description.trim().length < 20) errors.product_description = "At least 20 characters.";
  if (form.objective.trim().length < 5) errors.objective = "Describe the outcome you want.";
  if (form.target_audience.trim().length < 5) errors.target_audience = "Who is this for?";
  if (form.brand_voice.trim().length < 3) errors.brand_voice = "Give the agents a voice to follow.";
  if (!form.platforms.length) errors.platforms = "Pick at least one platform.";
  return errors;
}
