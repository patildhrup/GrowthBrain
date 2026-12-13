import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  Check,
  Clock,
  Database,
  FlaskConical,
  GitBranch,
  Layers,
  Lock,
  Megaphone,
  Radio,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  Users,
  Zap,
} from "lucide-react";
import Logo from "../components/Logo";
import { endpoints } from "../api/client";
import { Badge, MockBadge } from "../components/ui";

const NAV = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/marketing", label: "Marketing" },
  { to: "/research", label: "Research" },
  { to: "/approvals", label: "Approvals" },
];

const CONSOLE_EVENTS = [
  { agent: "trend_watcher", message: "Scanned 8 sources · 3 signal clusters", tone: "mint" },
  { agent: "strategist", message: "Positioning + 30-day calendar drafted", tone: "mint" },
  { agent: "copywriter", message: "Wrote LinkedIn, X drafts · 0 publish rights", tone: "mint" },
  { agent: "approval_gate", message: "Interrupt raised — human decision required", tone: "amber" },
  { agent: "publisher", message: "Verified approval hash · publishing locked until approved", tone: "slate" },
];

export default function Home() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let active = true;
    endpoints
      .health()
      .then((data) => active && setHealth(data))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const runtime = health?.runtime;

  return (
    <div className="relative min-h-screen overflow-hidden">
      <header className="sticky top-0 z-30 border-b border-white/6 bg-ink-950/70 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="rounded-lg px-3 py-2 text-sm text-slate-400 transition hover:bg-white/[0.04] hover:text-slate-100"
              >
                {item.label}
              </Link>
            ))}
          </nav>
          <Link to="/dashboard" className="btn-primary btn-sm sm:px-4 sm:py-2.5">
            Open workspace <ArrowRight className="size-3.5" />
          </Link>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-[1.05fr_0.95fr] lg:py-24">
          <div className="animate-rise">
            <div className="mb-5 flex flex-wrap items-center gap-2">
              <Badge tone="mint" dot>
                Multi-agent marketing + research
              </Badge>
              <MockBadge label="Mock integrations labelled" />
            </div>
            <h1 className="text-balance text-4xl font-bold leading-[1.08] tracking-tight sm:text-5xl lg:text-[56px]">
              Your growth team,
              <span className="bg-gradient-to-r from-mint-300 via-mint-400 to-emerald-500 bg-clip-text text-transparent">
                {" "}
                orchestrated.
              </span>
            </h1>
            <p className="mt-5 max-w-xl text-[15px] leading-7 text-slate-400">
              GrowthBrain coordinates specialist agents to research markets, plan campaigns, write
              platform-native copy, and publish — while a non-bypassable human approval gate keeps
              you in control. Built on LangGraph with real checkpoints, streaming progress, and
              durable memory.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link to="/marketing" className="btn-primary">
                <Megaphone className="size-4" /> Launch a campaign
              </Link>
              <Link to="/research" className="btn-ghost">
                <FlaskConical className="size-4" /> Run deep research
              </Link>
            </div>
            <div className="mt-9 grid max-w-xl grid-cols-2 gap-x-6 gap-y-3 text-xs text-slate-500 sm:grid-cols-4">
              {[
                ["LangGraph", "checkpointed"],
                ["NVIDIA NIM", "or local"],
                ["SSE", "live progress"],
                ["Postgres", "or SQLite"],
              ].map(([title, sub]) => (
                <div key={title}>
                  <p className="font-mono text-[11px] font-semibold uppercase tracking-wide text-slate-300">
                    {title}
                  </p>
                  <p className="mt-0.5">{sub}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Console visual */}
          <div className="relative animate-rise" style={{ animationDelay: "120ms" }}>
            <div className="absolute -inset-6 rounded-[32px] bg-mint-400/[0.05] blur-2xl" aria-hidden="true" />
            <div className="panel relative overflow-hidden">
              <div className="flex items-center justify-between border-b border-white/6 px-4 py-3">
                <div className="flex items-center gap-2">
                  <span className="size-2 rounded-full bg-rose-glow/70" />
                  <span className="size-2 rounded-full bg-amber-glow/70" />
                  <span className="size-2 rounded-full bg-mint-400/70" />
                  <span className="ml-2 font-mono text-[11px] text-slate-500">
                    run_7f3a · marketing
                  </span>
                </div>
                <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-mint-400">
                  <Radio className="size-3 live-dot" /> Live
                </span>
              </div>
              <div className="space-y-3 p-4">
                <div className="flex items-center justify-between rounded-xl border border-white/6 bg-ink-900/60 p-3">
                  <div>
                    <p className="text-xs font-semibold text-slate-200">SignalForge Q1 launch</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">Goal · 20 discovery calls in 6 weeks</p>
                  </div>
                  <Badge tone="amber" dot>
                    Awaiting approval
                  </Badge>
                </div>
                <div className="space-y-2.5">
                  {CONSOLE_EVENTS.map((event, index) => (
                    <div key={event.agent} className="flex items-start gap-2.5">
                      <span
                        className={`mt-1 grid size-4 shrink-0 place-items-center rounded-full border ${
                          event.tone === "amber"
                            ? "border-amber-glow/40 bg-amber-glow/15 text-amber-glow"
                            : event.tone === "mint"
                              ? "border-mint-400/40 bg-mint-400/15 text-mint-300"
                              : "border-white/10 bg-white/[0.03] text-slate-500"
                        }`}
                      >
                        {event.tone === "amber" ? <Clock className="size-2.5" /> : <Check className="size-2.5" />}
                      </span>
                      <div className="min-w-0">
                        <p className="font-mono text-[10px] uppercase tracking-wide text-slate-500">
                          {event.agent}
                        </p>
                        <p className="text-[12px] leading-5 text-slate-300">{event.message}</p>
                      </div>
                      <span className="ml-auto shrink-0 font-mono text-[10px] text-slate-600">
                        +{index * 4}s
                      </span>
                    </div>
                  ))}
                </div>
                <div className="rounded-xl border border-amber-glow/20 bg-amber-glow/[0.05] p-3">
                  <p className="flex items-center gap-2 text-[11px] font-semibold text-amber-glow">
                    <Lock className="size-3" /> Publisher blocked by policy
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    Approval is enforced in the database and re-verified at publish time. Expiry keeps
                    the workflow blocked.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Stat strip */}
        <section className="border-y border-white/6 bg-white/[0.015]">
          <div className="mx-auto grid max-w-7xl grid-cols-2 gap-px px-4 py-6 sm:px-6 md:grid-cols-4">
            {[
              { icon: Users, value: "7", label: "specialist agents" },
              { icon: ShieldCheck, value: "1", label: "mandatory approval gate" },
              { icon: Database, value: "2-tier", label: "checkpoint + long-term memory" },
              { icon: Radio, value: "SSE", label: "replayable live progress" },
            ].map(({ icon: Icon, value, label }) => (
              <div key={label} className="flex items-center gap-3 px-3 py-2">
                <span className="grid size-9 place-items-center rounded-xl border border-mint-400/15 bg-mint-400/[0.06] text-mint-400">
                  <Icon className="size-4" />
                </span>
                <div>
                  <p className="font-mono text-lg font-semibold text-slate-100">{value}</p>
                  <p className="text-[11px] text-slate-500">{label}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Two workflows */}
        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <div className="mb-8 max-w-2xl">
            <p className="eyebrow mb-2">Two orchestrated workflows</p>
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              From ambiguous goal to approved output.
            </h2>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              Each run plans its own tasks, re-plans as evidence changes, and stores large artifacts
              outside the graph state. Nothing is published without a human decision.
            </p>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <article className="panel panel-hover p-6">
              <div className="flex items-center justify-between">
                <span className="grid size-10 place-items-center rounded-xl border border-mint-400/20 bg-mint-400/[0.07] text-mint-400">
                  <Megaphone className="size-5" />
                </span>
                <Badge tone="mint">Marketing</Badge>
              </div>
              <h3 className="mt-4 text-lg font-semibold">Campaigns that learn</h3>
              <p className="mt-1.5 text-sm leading-6 text-slate-400">
                Trend scanning, positioning, platform-native copy, human approval, guarded
                publishing and post-publication analytics.
              </p>
              <div className="mt-4 flex flex-wrap gap-1.5">
                {["Planner", "Strategist", "Trend watcher", "Copywriter", "Publisher", "Analyst"].map((agent) => (
                  <span key={agent} className="chip">
                    {agent}
                  </span>
                ))}
              </div>
              <Link to="/marketing" className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-mint-400 hover:text-mint-300">
                Configure a campaign <ArrowRight className="size-4" />
              </Link>
            </article>

            <article className="panel panel-hover p-6">
              <div className="flex items-center justify-between">
                <span className="grid size-10 place-items-center rounded-xl border border-sky-400/20 bg-sky-400/[0.07] text-sky-300">
                  <FlaskConical className="size-5" />
                </span>
                <Badge tone="blue">Research</Badge>
              </div>
              <h3 className="mt-4 text-lg font-semibold">Decision-grade briefs</h3>
              <p className="mt-1.5 text-sm leading-6 text-slate-400">
                Competitor, open-source ecosystem, framework and partner analysis synthesised into a
                cited report with explicit limitations.
              </p>
              <div className="mt-4 flex flex-wrap gap-1.5">
                {["Planner", "Competitor", "Ecosystem", "Framework", "Partner", "Synthesis"].map((agent) => (
                  <span key={agent} className="chip">
                    {agent}
                  </span>
                ))}
              </div>
              <Link to="/research" className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-sky-300 hover:text-sky-200">
                Start a research brief <ArrowRight className="size-4" />
              </Link>
            </article>
          </div>
        </section>

        {/* Approval gate */}
        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
          <div className="panel relative overflow-hidden p-6 sm:p-9">
            <div className="absolute right-0 top-0 size-64 rounded-full bg-amber-glow/5 blur-3xl" aria-hidden="true" />
            <div className="grid gap-8 lg:grid-cols-[1fr_1.1fr]">
              <div>
                <p className="eyebrow mb-2 text-amber-glow/90">Non-bypassable approval</p>
                <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
                  The publisher can’t outrun the reviewer.
                </h2>
                <p className="mt-3 max-w-md text-sm leading-6 text-slate-400">
                  Approval lives outside the agent graph: a real LangGraph interrupt pauses the run,
                  the API records the decision, and only then does the graph resume. The publisher
                  independently re-checks the approval against the exact content hash the reviewer saw.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {[
                  { icon: Lock, title: "Interrupt + checkpoint", text: "Run state is persisted mid-flight. Timeout never publishes." },
                  { icon: Target, title: "Hash-pinned bundle", text: "Editing a draft after review invalidates the approval." },
                  { icon: ShieldCheck, title: "Backend permissions", text: "The copywriter has no publishing tool, enforced server-side." },
                  { icon: Clock, title: "Expiry sweeper", text: "Pending approvals expire and leave the workflow blocked." },
                ].map(({ icon: Icon, title, text }) => (
                  <div key={title} className="rounded-xl border border-white/6 bg-ink-900/50 p-4">
                    <Icon className="size-4 text-mint-400" />
                    <p className="mt-2.5 text-[13px] font-semibold text-slate-200">{title}</p>
                    <p className="mt-1 text-[11.5px] leading-5 text-slate-500">{text}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Architecture strip */}
        <section className="mx-auto max-w-7xl px-4 pb-20 sm:px-6">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="eyebrow mb-2">Under the hood</p>
              <h2 className="text-xl font-bold tracking-tight sm:text-2xl">A real system, not a demo shell.</h2>
            </div>
            <span className="hidden text-xs text-slate-500 sm:block">
              Every step below is persisted and replayable.
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { icon: GitBranch, title: "Planner & replanner", text: "Tasks are generated, reviewed, and re-ordered as results arrive." },
              { icon: Layers, title: "Tool registry", text: "Schema-validated tools with per-agent permissions and audit logs." },
              { icon: Database, title: "Two-tier memory", text: "Checkpointed state for the run; lexical/durable memory across runs." },
              { icon: Zap, title: "Live event bus", text: "Agent and tool events fan out over SSE with replay by event id." },
              { icon: BookOpen, title: "Artifact storage", text: "Large outputs stored by ID; only summaries travel through state." },
              { icon: TrendingUp, title: "Feedback loop", text: "Analytics writes learnings back into long-term memory." },
              { icon: Sparkles, title: "Labelled mocks", text: "Offline fixtures are always marked; never passed off as live." },
              { icon: ShieldCheck, title: "Guarded publishing", text: "Duplicate publication blocked, scheduled posts re-verified." },
            ].map(({ icon: Icon, title, text }) => (
              <div key={title} className="rounded-xl border border-white/6 bg-white/[0.015] p-4">
                <Icon className="size-4 text-mint-400/80" />
                <p className="mt-2.5 text-[13px] font-semibold text-slate-200">{title}</p>
                <p className="mt-1 text-[11.5px] leading-5 text-slate-500">{text}</p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-white/6 bg-ink-950/60">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-8 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex items-center gap-3">
            <Logo compact />
            <p className="text-xs text-slate-500">
              Demo workspace · no auth. Secrets live in backend environment variables only.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-slate-600">
            {runtime && (
              <>
                <span className="inline-flex items-center gap-1.5">
                  <span className="dot bg-mint-400" /> API {health?.database?.ok ? "healthy" : "degraded"}
                </span>
                <span className="font-mono uppercase">publisher: {runtime.publishing_mode}</span>
                <span className="font-mono uppercase">search: {runtime.search_provider}</span>
              </>
            )}
          </div>
        </div>
      </footer>
    </div>
  );
}
