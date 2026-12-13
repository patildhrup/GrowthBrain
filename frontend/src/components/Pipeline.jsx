import { Check, CircleDashed, Lock, X } from "lucide-react";

const STATE_STYLES = {
  done: "border-mint-400/40 bg-mint-400/15 text-mint-300",
  active: "border-mint-400/60 bg-mint-400 text-ink-950 shadow-[0_0_0_4px_rgba(62,224,174,0.12)]",
  pending: "border-white/10 bg-white/[0.03] text-slate-500",
  error: "border-rose-glow/40 bg-rose-glow/10 text-rose-glow",
};

export default function Pipeline({ steps = [], className = "" }) {
  return (
    <div className={`scroll-thin flex items-center gap-1 overflow-x-auto pb-1 ${className}`}>
      {steps.map((step, index) => {
        const state = step.state || "pending";
        const Icon = step.icon || (state === "done" ? Check : state === "error" ? X : CircleDashed);
        return (
          <div key={step.key || index} className="flex shrink-0 items-center">
            <div className="flex items-center gap-2 rounded-full border border-white/6 bg-ink-900/60 px-2 py-1">
              <span
                className={`grid size-6 place-items-center rounded-full border ${STATE_STYLES[state] || STATE_STYLES.pending}`}
              >
                {step.locked ? <Lock className="size-3" /> : <Icon className="size-3" />}
              </span>
              <span
                className={`whitespace-nowrap pr-1 text-[11px] font-medium ${
                  state === "active" ? "text-slate-100" : state === "done" ? "text-slate-300" : "text-slate-500"
                }`}
              >
                {step.label}
              </span>
            </div>
            {index < steps.length - 1 && (
              <span
                className={`mx-1 h-px w-4 ${state === "done" ? "bg-mint-400/40" : "bg-white/8"}`}
                aria-hidden="true"
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
