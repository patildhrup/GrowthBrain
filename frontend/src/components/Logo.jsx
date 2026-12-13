export default function Logo({ compact = false, size = "md" }) {
  const box = size === "lg" ? "size-11" : "size-9";
  const glyph = size === "lg" ? "size-6" : "size-5";
  return (
    <div className="flex items-center gap-2.5">
      <span
        className={`relative grid ${box} place-items-center rounded-xl bg-gradient-to-br from-mint-300 via-mint-400 to-mint-600 text-ink-950 shadow-[0_8px_24px_-8px_rgba(62,224,174,0.8)]`}
      >
        <svg viewBox="0 0 24 24" className={glyph} fill="none" aria-hidden="true">
          <path
            d="M12 3v4m0 10v4M3 12h4m10 0h4M6.3 6.3l2.8 2.8m5.8 5.8 2.8 2.8m0-11.4-2.8 2.8m-5.8 5.8-2.8 2.8"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <circle cx="12" cy="12" r="3.1" fill="currentColor" />
        </svg>
      </span>
      {!compact && (
        <span className="leading-tight">
          <span className="block text-[15px] font-bold tracking-tight text-slate-50">GrowthBrain</span>
          <span className="block text-[10px] font-medium uppercase tracking-[0.16em] text-mint-400/80">
            Agentic growth OS
          </span>
        </span>
      )}
    </div>
  );
}
