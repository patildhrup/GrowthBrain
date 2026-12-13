import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  Activity,
  ChartNoAxesColumn,
  FlaskConical,
  History,
  Layers,
  Megaphone,
  Menu,
  Plus,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { endpoints } from "../api/client";
import Logo from "./Logo";
import { Badge, Spinner } from "./ui";

const NAV = [
  {
    section: "Workspace",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: ChartNoAxesColumn },
      { to: "/marketing", label: "Marketing", icon: Megaphone },
      { to: "/research", label: "Research", icon: FlaskConical },
    ],
  },
  {
    section: "Library",
    items: [
      { to: "/campaigns", label: "Campaigns", icon: Layers },
      { to: "/research-history", label: "Research history", icon: History },
      { to: "/approvals", label: "Approvals", icon: ShieldCheck, badgeKey: "approvals" },
    ],
  },
  {
    section: "System",
    items: [{ to: "/settings", label: "Settings", icon: Settings }],
  },
];

function NavItem({ item, pendingApprovals, onNavigate }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      onClick={onNavigate}
      className={({ isActive }) =>
        `group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all ${
          isActive
            ? "border border-mint-400/20 bg-mint-400/[0.08] text-slate-50 shadow-[inset_2px_0_0_0_#3ee0ae]"
            : "border border-transparent text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
        }`
      }
    >
      {({ isActive }) => (
        <>
          <Icon
            className={`size-[17px] shrink-0 transition ${isActive ? "text-mint-400" : "text-slate-500 group-hover:text-slate-300"}`}
          />
          <span className="flex-1 truncate">{item.label}</span>
          {item.badgeKey === "approvals" && pendingApprovals > 0 && (
            <span className="rounded-full bg-amber-glow/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-glow">
              {pendingApprovals}
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

export default function Layout({ children }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const [pending, setPending] = useState(0);
  const location = useLocation();

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([endpoints.health(), endpoints.approvals({ status: "pending", limit: 100 })])
      .then(([healthResult, approvalsResult]) => {
        if (cancelled) return;
        if (healthResult.status === "fulfilled") setHealth(healthResult.value);
        if (approvalsResult.status === "fulfilled") {
          setPending(approvalsResult.value?.length || 0);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [location.pathname]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const runtime = health?.runtime;
  const apiOnline = health?.status === "ok";

  return (
    <div className="min-h-screen">
      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[264px] flex-col border-r border-white/6 bg-ink-900/95 backdrop-blur-xl transition-transform duration-200 lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between px-5">
          <Logo />
          <button
            type="button"
            className="btn-ghost btn-sm lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="size-4" />
          </button>
        </div>

        <div className="px-4 pb-3">
          <NavLink to="/marketing" className="btn-primary w-full text-[13px]">
            <Plus className="size-4" /> New campaign
          </NavLink>
        </div>

        <nav className="scroll-thin flex-1 overflow-y-auto px-3 pb-4">
          {NAV.map((group) => (
            <div key={group.section} className="mb-5">
              <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-600">
                {group.section}
              </p>
              <div className="space-y-1">
                {group.items.map((item) => (
                  <NavItem
                    key={item.to}
                    item={item}
                    pendingApprovals={pending}
                    onNavigate={() => setMobileOpen(false)}
                  />
                ))}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-white/6 p-3">
          <div className="rounded-xl border border-white/6 bg-white/[0.02] p-3">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-xs font-medium text-slate-300">
                <Activity className="size-3.5 text-mint-400" /> System
              </span>
              {health ? (
                <Badge tone={apiOnline ? "mint" : "rose"} dot>
                  {apiOnline ? "Online" : "Degraded"}
                </Badge>
              ) : (
                <Spinner className="size-3.5 text-slate-500" />
              )}
            </div>
            <dl className="mt-2.5 space-y-1.5 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <dt className="text-slate-ink">Model</dt>
                <dd className="truncate font-mono text-slate-300">
                  {runtime ? (runtime.nvidia_configured ? "NVIDIA NIM" : "Local / mock") : "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-slate-ink">Publishing</dt>
                <dd className="font-mono uppercase text-slate-300">
                  {runtime?.publishing_mode || "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-slate-ink">Search</dt>
                <dd className="font-mono uppercase text-slate-300">
                  {runtime?.search_provider || "—"}
                </dd>
              </div>
            </dl>
          </div>
          <p className="mt-3 px-1 text-[10px] leading-4 text-slate-600">
            Demo workspace · no authentication. External calls are labelled when mocked.
          </p>
        </div>
      </aside>

      <div className="lg:pl-[264px]">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-white/6 bg-ink-950/80 px-4 backdrop-blur-xl sm:px-6">
          <button
            type="button"
            className="btn-ghost btn-sm lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
          >
            <Menu className="size-4" />
          </button>

          <div className="flex min-w-0 flex-1 items-center gap-2 text-sm">
            <span className="hidden text-slate-ink sm:inline">GrowthBrain</span>
            <span className="hidden text-slate-600 sm:inline">/</span>
            <span className="truncate font-medium text-slate-200">
              {pathTitle(location.pathname)}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {runtime?.mock_external_apis && (
              <Badge tone="amber" dot className="hidden sm:inline-flex">
                Mock external APIs
              </Badge>
            )}
            {runtime?.publishing_mode === "mock" && (
              <Badge tone="violet" className="hidden md:inline-flex">
                <Sparkles className="size-3" /> Mock publisher
              </Badge>
            )}
            <a
              href="/"
              className="btn-ghost btn-sm hidden sm:inline-flex"
              title="Back to the public home page"
            >
              Home
            </a>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}

function pathTitle(pathname) {
  if (pathname.startsWith("/workflows/")) return "Workflow details";
  const map = {
    "/": "Home",
    "/dashboard": "Dashboard",
    "/marketing": "Marketing",
    "/research": "Research",
    "/campaigns": "Campaigns",
    "/research-history": "Research history",
    "/approvals": "Approvals",
    "/settings": "Settings",
  };
  return map[pathname] || "GrowthBrain";
}
