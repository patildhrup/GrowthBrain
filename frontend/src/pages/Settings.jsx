import { useEffect, useMemo, useState } from "react";
import {
  Bot,
  Check,
  Cpu,
  Database,
  FlaskConical,
  KeyRound,
  Lock,
  RefreshCw,
  Save,
  Search,
  Server,
  Settings2,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  Wrench,
  Zap,
} from "lucide-react";
import { endpoints } from "../api/client";
import { useApi } from "../hooks/useApi";
import { agentLabel } from "../lib/constants";
import { errorMessage, timeAgo } from "../lib/format";
import {
  Badge,
  ErrorBlock,
  Field,
  InlineNote,
  LoadingBlock,
  MockBadge,
  PageHeader,
  Section,
  Spinner,
} from "../components/ui";

export default function Settings() {
  const llm = useApi(() => endpoints.llmSettings(), []);
  const tools = useApi(() => endpoints.tools(), []);
  const agents = useApi(() => endpoints.agents(), []);
  const runtime = useApi(() => endpoints.settingsRuntime(), []);
  const providers = useApi(() => endpoints.providers(), []);

  return (
    <div>
      <PageHeader
        eyebrow="System"
        title="Settings"
        description="Provider configuration, the live tool registry, and the server-enforced permission policy. Secrets are read from the backend environment and never returned."
        actions={
          <button
            type="button"
            onClick={() => {
              llm.refetch();
              tools.refetch();
              agents.refetch();
              runtime.refetch();
              providers.refetch();
            }}
            className="btn-ghost btn-sm"
          >
            <RefreshCw className="size-3.5" /> Refresh all
          </button>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[1.15fr_1fr]">
        <div className="space-y-5">
          <LlmPanel data={llm.data} loading={llm.loading} error={llm.error} onSaved={llm.setData} refetch={llm.refetch} />

          <Section
            title="Runtime"
            description="Resolved from the server environment."
            bodyClass="p-4"
          >
            {runtime.data ? (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <RuntimeCell label="Environment" value={runtime.data.environment} icon={Server} />
                <RuntimeCell label="Search" value={runtime.data.search_provider} icon={Search} />
                <RuntimeCell label="Publishing" value={runtime.data.publishing_mode} icon={Zap} />
                <RuntimeCell label="Checkpointer" value={runtime.data.checkpointer} icon={Database} />
                <RuntimeCell label="Database" value={runtime.data.database_backend} icon={Database} />
                <RuntimeCell label="Chroma" value={runtime.data.chroma_enabled ? "on" : "off"} icon={Sparkles} />
                <RuntimeCell
                  label="GitHub"
                  value={runtime.data.github_configured ? "configured" : "not set"}
                  icon={KeyRound}
                />
                <RuntimeCell
                  label="NVIDIA key"
                  value={runtime.data.nvidia_configured ? "configured" : "not set"}
                  icon={KeyRound}
                />
                <RuntimeCell
                  label="External APIs"
                  value={runtime.data.mock_external_apis ? "mock" : "live"}
                  icon={ShieldCheck}
                />
              </div>
            ) : (
              <LoadingBlock rows={3} />
            )}
          </Section>

          <Section
            title="Permission policy"
            description="Reported by the backend, enforced at execution time."
          >
            {tools.data?.policy ? (
              <div className="space-y-2.5">
                <PolicyRow
                  ok={tools.data.policy.permissions_enforced_in_backend}
                  label="Permissions enforced in backend"
                  detail="Agents resolve tools through the registry; prompt text cannot grant permissions."
                />
                <PolicyRow
                  ok={!tools.data.policy.copywriter_can_publish}
                  label="Copywriter cannot publish"
                  detail="The publish tools do not include the copywriter actor."
                />
                <PolicyRow
                  ok={tools.data.policy.publisher_requires_approval}
                  label="Publisher requires approval"
                  detail="Publishing re-verifies the DB approval and content hash before writing."
                />
                <div className="flex items-center justify-between rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2 text-xs">
                  <span className="text-slate-400">Publishing mode</span>
                  <Badge tone={tools.data.policy.publishing_mode === "mock" ? "amber" : "mint"}>
                    {tools.data.policy.publishing_mode}
                  </Badge>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2 text-xs">
                  <span className="text-slate-400">External APIs</span>
                  <Badge tone={tools.data.policy.mock_external_apis ? "amber" : "mint"}>
                    {tools.data.policy.mock_external_apis ? "mock" : "live"}
                  </Badge>
                </div>
              </div>
            ) : (
              <LoadingBlock rows={3} />
            )}
          </Section>
        </div>

        <div className="space-y-5">
          <ProviderStatus data={providers.data} loading={providers.loading} />
          <Providers data={llm.data} />
          <ProviderTest onRun={endpoints.testLlm} />
        </div>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <ToolsPanel data={tools.data} loading={tools.loading} error={tools.error} />
        <AgentsPanel data={agents.data} loading={agents.loading} />
      </div>
    </div>
  );
}

function LlmPanel({ data, loading, error, onSaved, refetch }) {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (data) {
      setForm({
        provider: data.provider,
        model: data.model,
        base_url: data.base_url || "",
        temperature: data.temperature,
        max_tokens: data.max_tokens,
      });
    }
  }, [data]);

  const providerOptions = data?.providers || [];
  const activeProvider = providerOptions.find((item) => item.id === form?.provider);

  const selectProvider = (providerId) => {
    const option = providerOptions.find((item) => item.id === providerId);
    setForm((current) => ({
      ...current,
      provider: providerId,
      model: option?.default_model || current.model,
      base_url: option?.default_base_url || "",
    }));
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setSaveError(null);
    setSaved(false);
    try {
      const result = await endpoints.updateLlm({
        ...form,
        temperature: Number(form.temperature),
        max_tokens: Number(form.max_tokens),
        base_url: form.base_url || null,
      });
      onSaved(result);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  if (loading && !data) {
    return (
      <Section title="Model provider">
        <LoadingBlock rows={4} />
      </Section>
    );
  }

  return (
    <form onSubmit={save} className="panel">
      <div className="panel-head">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Model provider</h2>
          <p className="mt-0.5 text-xs text-slate-ink">
            Saved per demo user. API keys stay in the server environment.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {data?.key_configured ? (
            <Badge tone="mint">
              <KeyRound className="size-3" /> key present
            </Badge>
          ) : (
            <Badge tone="amber">
              <KeyRound className="size-3" /> no key
            </Badge>
          )}
        </div>
      </div>

      <div className="space-y-4 p-5">
        {error && <ErrorBlock error={error} onRetry={refetch} />}
        {form && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              {providerOptions.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => selectProvider(option.id)}
                  className={`rounded-xl border p-3 text-left transition ${
                    form.provider === option.id
                      ? "border-mint-400/40 bg-mint-400/[0.07]"
                      : "border-white/8 bg-white/[0.02] hover:border-white/20"
                  }`}
                >
                  <span className="flex items-center gap-2 text-[12.5px] font-semibold text-slate-200">
                    {option.id === "nvidia" ? <Cpu className="size-3.5 text-mint-400" /> : option.id === "ollama" ? <Server className="size-3.5 text-sky-300" /> : <FlaskConical className="size-3.5 text-amber-glow" />}
                    {option.label}
                  </span>
                  <span className="mt-1 block text-[10.5px] leading-4 text-slate-500">{option.note}</span>
                  {option.id === "mock" && (
                    <span className="mt-1.5 block">
                      <MockBadge />
                    </span>
                  )}
                </button>
              ))}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Model">
                <input
                  className="input font-mono text-[12px]"
                  value={form.model}
                  onChange={(event) => setForm((current) => ({ ...current, model: event.target.value }))}
                  required
                />
              </Field>
              <Field label="Base URL" hint="OpenAI-compatible endpoint.">
                <input
                  className="input font-mono text-[12px]"
                  value={form.base_url}
                  onChange={(event) => setForm((current) => ({ ...current, base_url: event.target.value }))}
                  placeholder={activeProvider?.default_base_url || "provider default"}
                />
              </Field>
              <Field label="Temperature">
                <input
                  type="number"
                  step="0.1"
                  min={0}
                  max={1.5}
                  className="input"
                  value={form.temperature}
                  onChange={(event) => setForm((current) => ({ ...current, temperature: event.target.value }))}
                />
              </Field>
              <Field label="Max tokens">
                <input
                  type="number"
                  min={256}
                  max={8192}
                  className="input"
                  value={form.max_tokens}
                  onChange={(event) => setForm((current) => ({ ...current, max_tokens: event.target.value }))}
                />
              </Field>
            </div>

            {saveError && <ErrorBlock error={{ message: saveError }} />}
            {saved && (
              <InlineNote tone="mint" icon={Check}>
                Provider settings saved. New workflow runs will use them.
              </InlineNote>
            )}
            {form.provider === "mock" && (
              <InlineNote tone="amber" icon={TriangleAlert}>
                Mock mode exercises the full graph, approval and persistence path without a model call. Every
                artifact is labelled as mock.
              </InlineNote>
            )}

            <div className="flex justify-end border-t border-white/6 pt-4">
              <button type="submit" disabled={saving} className="btn-primary btn-sm">
                {saving ? <Spinner className="size-3.5" /> : <Save className="size-3.5" />} Save provider
              </button>
            </div>
          </>
        )}
      </div>
    </form>
  );
}

function ProviderStatus({ data, loading }) {
  return (
    <Section title="Provider health" description="Configuration only — no secrets are returned.">
      {loading && !data ? (
        <LoadingBlock rows={3} />
      ) : (
        <div className="space-y-2.5">
          {data?.providers?.map((provider) => (
            <div key={provider.id} className="flex items-center justify-between gap-2 rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5">
              <div>
                <p className="text-[12.5px] font-medium text-slate-200">{provider.label}</p>
                <p className="font-mono text-[10px] text-slate-600">{provider.default_model}</p>
              </div>
              <Badge tone={provider.key_configured ? "mint" : "amber"}>
                {provider.key_configured ? "ready" : "key missing"}
              </Badge>
            </div>
          ))}
          <div className="flex items-center justify-between rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5">
            <div>
              <p className="text-[12.5px] font-medium text-slate-200">Search · {data?.search?.provider}</p>
              <p className="text-[10px] text-slate-600">
                {data?.search?.mock_external_apis ? "mock fixtures, labelled" : "live provider"}
              </p>
            </div>
            <Badge tone={data?.search?.mock_external_apis ? "amber" : "mint"}>
              {data?.search?.mock_external_apis ? "mock" : "live"}
            </Badge>
          </div>
          <div className="flex items-center justify-between rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5">
            <div>
              <p className="text-[12.5px] font-medium text-slate-200">Publishing</p>
              <p className="text-[10px] text-slate-600">Adapter selected at publish time</p>
            </div>
            <Badge tone={data?.publishing?.mode === "mock" ? "amber" : "mint"}>
              {data?.publishing?.mode}
            </Badge>
          </div>
        </div>
      )}
    </Section>
  );
}

function Providers({ data }) {
  return (
    <Section title="Configured defaults" description="What the server falls back to.">
      <dl className="space-y-2.5 text-[11.5px]">
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Provider</dt>
          <dd className="font-mono text-slate-200">{data?.provider || "—"}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Model</dt>
          <dd className="truncate font-mono text-slate-200">{data?.model || "—"}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Base URL</dt>
          <dd className="truncate font-mono text-slate-400">{data?.base_url || "default"}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Temperature</dt>
          <dd className="font-mono text-slate-200">{data?.temperature}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-slate-500">Max tokens</dt>
          <dd className="font-mono text-slate-200">{data?.max_tokens}</dd>
        </div>
      </dl>
    </Section>
  );
}

function ProviderTest({ onRun }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    setResult(null);
    try {
      setResult(await onRun({}));
    } catch (err) {
      setResult({ ok: false, error: errorMessage(err), latency_ms: 0, provider: "—", model: "—" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Section
      title="Connection test"
      description="Sends one small probe through the resolved provider."
      actions={
        <button type="button" onClick={run} disabled={busy} className="btn-ghost btn-sm">
          {busy ? <Spinner className="size-3.5" /> : <Zap className="size-3.5" />} Test
        </button>
      }
    >
      {!result ? (
        <p className="text-xs text-slate-500">
          Not run yet. A failing test here usually means a missing key or an unavailable model id.
        </p>
      ) : result.ok ? (
        <div className="space-y-2">
          <InlineNote tone="mint" icon={Check}>
            Connected to <span className="font-mono">{result.provider}</span> /{" "}
            <span className="font-mono">{result.model}</span> in {result.latency_ms}ms.
          </InlineNote>
          {result.sample && (
            <pre className="scroll-thin max-h-40 overflow-auto rounded-lg border border-white/8 bg-ink-950/70 p-3 font-mono text-[11px] leading-5 text-slate-400">
              {result.sample}
            </pre>
          )}
        </div>
      ) : (
        <ErrorBlock error={{ message: result.error || "Provider test failed." }} />
      )}
    </Section>
  );
}

function ToolsPanel({ data, loading, error }) {
  const [filter, setFilter] = useState("");
  const [tab, setTab] = useState("registry");
  const tools = data?.tools || [];
  const executions = data?.recent_executions || [];

  const filtered = useMemo(() => {
    if (!filter.trim()) return tools;
    const needle = filter.toLowerCase();
    return tools.filter(
      (tool) =>
        tool.name.toLowerCase().includes(needle) ||
        tool.category?.toLowerCase().includes(needle) ||
        tool.permitted_actors?.some((actor) => actor.toLowerCase().includes(needle)),
    );
  }, [tools, filter]);

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Tool registry</h2>
          <p className="mt-0.5 text-xs text-slate-ink">
            {tools.length} tools with schema, permissions and audit logging.
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setTab("registry")}
            className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium ${
              tab === "registry" ? "bg-white/8 text-slate-100" : "text-slate-500 hover:text-slate-300"
            }`}
          >
            Registry
          </button>
          <button
            type="button"
            onClick={() => setTab("audit")}
            className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium ${
              tab === "audit" ? "bg-white/8 text-slate-100" : "text-slate-500 hover:text-slate-300"
            }`}
          >
            Audit log
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4">
          <ErrorBlock error={error} />
        </div>
      )}

      {tab === "registry" ? (
        <div className="p-4">
          <div className="relative mb-3">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-slate-600" />
            <input
              className="input py-2 pl-8 text-xs"
              placeholder="Filter tools, categories, actors…"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
          </div>
          {loading && !data ? (
            <LoadingBlock rows={5} />
          ) : (
            <div className="scroll-thin max-h-[520px] space-y-2 overflow-y-auto pr-1">
              {filtered.map((tool) => (
                <div key={tool.name} className="rounded-xl border border-white/6 bg-white/[0.015] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-mono text-[11.5px] font-semibold text-slate-200">{tool.name}</p>
                    <div className="flex items-center gap-1.5">
                      <Badge tone="slate">{tool.category}</Badge>
                      {tool.sensitive && (
                        <Badge tone="amber">
                          <Lock className="size-2.5" /> sensitive
                        </Badge>
                      )}
                    </div>
                  </div>
                  <p className="mt-1 text-[11px] leading-5 text-slate-500">{tool.description}</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {tool.permitted_actors?.map((actor) => (
                      <span key={actor} className="chip font-mono text-[10px]">
                        {actor}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
              {!filtered.length && (
                <p className="py-8 text-center text-xs text-slate-500">No tools match that filter.</p>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          {executions.length ? (
            <table className="w-full min-w-[600px] text-sm">
              <thead>
                <tr className="border-b border-white/6 text-left text-[10px] uppercase tracking-wide text-slate-600">
                  <th className="px-4 py-2.5">Tool</th>
                  <th className="px-4 py-2.5">Actor</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Latency</th>
                  <th className="px-4 py-2.5">When</th>
                </tr>
              </thead>
              <tbody>
                {executions.map((row) => (
                  <tr key={row.id} className="border-b border-white/[0.04]">
                    <td className="px-4 py-2.5">
                      <span className="font-mono text-[11px] text-slate-300">{row.tool_name}</span>
                      {row.is_mock && (
                        <span className="ml-1.5">
                          <Badge tone="amber">mock</Badge>
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-[11px] text-slate-500">{agentLabel(row.agent)}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={row.status === "success" ? "mint" : row.status === "denied" ? "rose" : "amber"}>
                        {row.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                      {row.latency_ms ? `${Math.round(row.latency_ms)}ms` : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-[11px] text-slate-500">{timeAgo(row.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-4">
              <p className="py-8 text-center text-xs text-slate-500">
                No tool executions logged yet. Run a workflow to populate the audit trail.
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function AgentsPanel({ data, loading }) {
  const agents = data?.agents || [];
  const marketing = agents.filter((agent) => agent.kind === "marketing");
  const research = agents.filter((agent) => agent.kind === "research");
  return (
    <Section title="Agent catalog" description="Registered runners and their capabilities.">
      {loading && !data ? (
        <LoadingBlock rows={5} />
      ) : (
        <div className="space-y-4">
          {[
            ["Marketing", marketing, "mint"],
            ["Research", research, "blue"],
          ].map(([label, items, tone]) => (
            <div key={label}>
              <div className="mb-2 flex items-center gap-2">
                <Badge tone={tone}>{label}</Badge>
                <span className="text-[10px] text-slate-600">{items.length} agents</span>
              </div>
              <div className="space-y-2">
                {items.map((agent) => (
                  <div key={agent.code} className="rounded-lg border border-white/6 bg-white/[0.02] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[12.5px] font-medium text-slate-200">{agent.label}</p>
                      {agent.dangerous && (
                        <Badge tone="amber">
                          <ShieldCheck className="size-2.5" /> guarded
                        </Badge>
                      )}
                    </div>
                    <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{agent.description}</p>
                    <p className="mt-1 font-mono text-[9.5px] text-slate-600">{agent.code}</p>
                  </div>
                ))}
              </div>
            </div>
          ))}
          <div className="rounded-lg border border-white/6 bg-white/[0.02] p-3">
            <div className="flex items-center gap-2">
              <Bot className="size-3.5 text-slate-500" />
              <p className="text-[12px] font-medium text-slate-300">Planner / orchestrator</p>
            </div>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              Graph-native planning and review nodes. Not a registry agent because it owns control flow,
              not a tool-using role.
            </p>
          </div>
        </div>
      )}
    </Section>
  );
}

function RuntimeCell({ label, value, icon: Icon }) {
  return (
    <div className="rounded-lg border border-white/6 bg-white/[0.02] p-2.5">
      <Icon className="size-3.5 text-slate-500" />
      <p className="mt-1.5 truncate font-mono text-[11.5px] text-slate-200">{value}</p>
      <p className="mt-0.5 text-[9.5px] text-slate-600">{label}</p>
    </div>
  );
}

function PolicyRow({ ok, label, detail }) {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-white/6 bg-white/[0.02] px-3 py-2.5">
      <span
        className={`mt-0.5 grid size-4 shrink-0 place-items-center rounded-full ${
          ok ? "bg-mint-400/15 text-mint-400" : "bg-rose-glow/15 text-rose-glow"
        }`}
      >
        {ok ? <Check className="size-2.5" /> : <TriangleAlert className="size-2.5" />}
      </span>
      <div>
        <p className="text-[12px] font-medium text-slate-200">{label}</p>
        <p className="mt-0.5 text-[10.5px] leading-4 text-slate-500">{detail}</p>
      </div>
    </div>
  );
}
