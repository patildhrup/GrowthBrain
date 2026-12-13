import {
  ArrowRight,
  CircleAlert,
  CircleCheck,
  CircleX,
  Loader2,
  Lock,
  RefreshCw,
  Sparkles,
  TriangleAlert,
} from "lucide-react";

const TONES = {
  mint: "bg-mint-400/10 text-mint-300 border-mint-400/25",
  amber: "bg-amber-glow/10 text-amber-glow border-amber-glow/25",
  rose: "bg-rose-glow/10 text-rose-glow border-rose-glow/25",
  blue: "bg-sky-400/10 text-sky-300 border-sky-400/25",
  violet: "bg-violet-400/10 text-violet-300 border-violet-400/25",
  slate: "bg-white/[0.04] text-slate-300 border-white/10",
};

const DOT_TONES = {
  mint: "bg-mint-400",
  amber: "bg-amber-glow",
  rose: "bg-rose-glow",
  blue: "bg-sky-400",
  violet: "bg-violet-400",
  slate: "bg-slate-500",
};

export function Badge({ tone = "slate", children, dot = false, className = "" }) {
  return (
    <span className={`badge border ${TONES[tone] || TONES.slate} ${className}`}>
      {dot && <span className={`dot ${DOT_TONES[tone] || DOT_TONES.slate}`} />}
      {children}
    </span>
  );
}

export function StatusBadge({ status, map, className = "" }) {
  const config = map?.[status] || { label: status || "unknown", tone: "slate" };
  return (
    <Badge tone={config.tone} dot className={className}>
      {config.label}
    </Badge>
  );
}

export function MockBadge({ label = "Mock", className = "" }) {
  return (
    <span
      className={`badge border border-amber-glow/30 bg-amber-glow/[0.07] text-amber-glow ${className}`}
      title="Synthetic data generated without contacting the real external service."
    >
      <Sparkles className="size-3" />
      {label}
    </span>
  );
}

export function Spinner({ className = "size-4" }) {
  return <Loader2 className={`animate-spin ${className}`} />;
}

export function LoadingBlock({ label = "Loading…", rows = 3 }) {
  return (
    <div className="space-y-3 p-1" aria-busy="true" aria-label={label}>
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="skeleton h-12 rounded-xl" />
      ))}
    </div>
  );
}

export function ErrorBlock({ error, onRetry, className = "" }) {
  const message =
    error?.friendlyMessage ||
    error?.response?.data?.detail ||
    error?.message ||
    "Something went wrong";
  return (
    <div
      className={`flex items-start gap-3 rounded-xl border border-rose-glow/25 bg-rose-glow/[0.06] p-4 ${className}`}
    >
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-rose-glow" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-rose-glow">Action failed</p>
        <p className="mt-1 text-sm break-words text-slate-300">{message}</p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-ghost btn-sm">
          <RefreshCw className="size-3.5" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action, className = "" }) {
  return (
    <div className={`flex flex-col items-center justify-center px-6 py-14 text-center ${className}`}>
      {Icon && (
        <div className="mb-4 grid size-12 place-items-center rounded-2xl border border-white/8 bg-white/[0.03]">
          <Icon className="size-5 text-slate-ink" />
        </div>
      )}
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      {description && <p className="mt-1.5 max-w-sm text-sm text-slate-ink">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function PageHeader({ eyebrow, title, description, actions, children }) {
  return (
    <header className="animate-rise mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1 className="text-2xl font-bold tracking-tight sm:text-[28px]">{title}</h1>
        {description && (
          <p className="mt-1.5 max-w-2xl text-sm leading-6 text-slate-ink">{description}</p>
        )}
        {children}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function StatCard({ label, value, hint, icon: Icon, tone = "mint" }) {
  return (
    <div className="panel panel-hover p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-ink">
          {label}
        </p>
        {Icon && (
          <span className={`grid size-8 place-items-center rounded-lg border ${TONES[tone]}`}>
            <Icon className="size-4" />
          </span>
        )}
      </div>
      <p className="mt-3 font-mono text-3xl font-semibold tracking-tight text-slate-50">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-ink">{hint}</p>}
    </div>
  );
}

export function Field({ label, hint, error, children, className = "" }) {
  return (
    <label className={`block ${className}`}>
      {label && <span className="label">{label}</span>}
      {children}
      {hint && !error && <span className="mt-1.5 block text-xs text-slate-ink">{hint}</span>}
      {error && <span className="mt-1.5 block text-xs text-rose-glow">{error}</span>}
    </label>
  );
}

export function Section({ title, description, actions, children, className = "", bodyClass = "p-5" }) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <div className="panel-head">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold text-slate-100">{title}</h2>}
            {description && <p className="mt-0.5 text-xs text-slate-ink">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function InlineNote({ tone = "slate", icon: Icon, children }) {
  return (
    <div className={`flex items-start gap-2.5 rounded-xl border p-3 text-xs leading-5 ${TONES[tone]}`}>
      {Icon && <Icon className="mt-0.5 size-3.5 shrink-0" />}
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function ConfirmButton({
  onConfirm,
  children,
  confirmLabel = "Confirm",
  className = "btn-danger",
  disabled = false,
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      className={className}
      onClick={() => {
        if (window.confirm(confirmLabel)) onConfirm();
      }}
    >
      {children}
    </button>
  );
}

export function Modal({ open, onClose, title, children, footer, width = "max-w-2xl" }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm sm:p-8">
      <div className={`panel animate-rise w-full ${width}`}>
        <div className="panel-head">
          <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
          <button type="button" onClick={onClose} className="btn-ghost btn-sm">
            Close
          </button>
        </div>
        <div className="max-h-[70vh] overflow-y-auto p-5">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-white/6 px-5 py-4">{footer}</div>}
      </div>
    </div>
  );
}

export function ToneIcon({ tone = "mint", icon: Icon = CircleCheck, className = "size-3.5" }) {
  return <Icon className={`${className} ${tone === "rose" ? "text-rose-glow" : tone === "amber" ? "text-amber-glow" : "text-mint-400"}`} />;
}

export const Icons = {
  Check: CircleCheck,
  Alert: CircleAlert,
  X: CircleX,
  Lock,
  ArrowRight,
};
