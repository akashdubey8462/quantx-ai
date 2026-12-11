import { useState } from "react";
import { Crosshair } from "lucide-react";
import { formatMoney } from "../../utils/formatters";

const GROUPS = ["All", "Trending", "Sideways", "High Volatility"];

export default function ScorecardPanel({
  title,
  subtitle,
  groups,
  regimeRule,
  symbol,
  busy = false,
  inspectLabel = "Inspect largest miss",
  onInspectOrigin,
  footerNote,
}) {
  const [selectedGroup, setSelectedGroup] = useState("All");

  if (!groups) return null;
  const active = groups[selectedGroup] || groups.All;
  const hasSamples = active && active.sessions > 0;

  return (
    <section className="rounded-xl bg-[#111824] border border-slate-700/70 p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2 text-white">
            <Crosshair size={20} className="text-emerald-300" />
            {title}
          </h2>
          {subtitle && <p className="text-sm text-slate-400 mt-1">{subtitle}</p>}
        </div>

        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Market condition filters">
          {GROUPS.map((group) => {
            const count = groups[group]?.sessions ?? 0;
            const isSelected = selectedGroup === group;
            return (
              <button
                key={group}
                type="button"
                role="tab"
                aria-selected={isSelected}
                onClick={() => setSelectedGroup(group)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition border ${
                  isSelected
                    ? "bg-emerald-400 text-slate-950 border-emerald-300"
                    : "bg-slate-900/70 text-slate-300 border-slate-700 hover:border-slate-500"
                }`}
              >
                {group} ({count})
              </button>
            );
          })}
        </div>
      </div>

      {hasSamples ? (
        <>
          <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
            <div className="border-l-2 border-slate-600 pl-3">
              <p className="text-xs text-slate-400">Scored forecasts</p>
              <strong className="font-mono text-2xl text-white">{active.sessions}</strong>
              <p className="text-xs text-slate-400 mt-0.5">
                QuantX closer: {active.wins} / {active.sessions}
                {active.ties > 0 ? ` (${active.ties} tied)` : ""}
              </p>
            </div>

            <div className="border-l-2 border-emerald-500/70 pl-3">
              <p className="text-xs text-slate-400">QuantX avg error / share</p>
              <strong className="font-mono text-2xl text-white">
                {formatMoney(active.model_mae, symbol, 4)}
              </strong>
            </div>

            <div className="border-l-2 border-slate-500 pl-3">
              <p className="text-xs text-slate-400">Previous-close avg error</p>
              <strong className="font-mono text-2xl text-white">
                {formatMoney(active.baseline_mae, symbol, 4)}
              </strong>
            </div>

            <div className="border-l-2 border-cyan-500/70 pl-3">
              <p className="text-xs text-slate-400">80% range coverage</p>
              <strong className="font-mono text-2xl text-white">
                {active.coverage_pct != null ? `${active.coverage_pct}%` : "—"}
              </strong>
              <p className="text-xs text-slate-400 mt-0.5">
                {active.coverage_hits} of {active.coverage_total} inside range
              </p>
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/70 border border-slate-800 p-3.5 space-y-1.5">
            <p className="text-sm text-slate-100 font-medium">{active.takeaway}</p>
            <p className="text-xs text-cyan-300">{active.coverage_text}</p>
          </div>
        </>
      ) : (
        <div className="rounded-lg bg-slate-900/70 border border-slate-800 p-4 text-sm text-slate-300">
          {active?.takeaway || `No scored forecasts in ${selectedGroup} yet.`}
        </div>
      )}

      {regimeRule && <p className="text-xs text-slate-400">{regimeRule}</p>}

      <div className="pt-1 flex flex-wrap gap-3 justify-between items-center">
        <span className="text-xs font-mono text-slate-400">{footerNote}</span>
        {onInspectOrigin && (
          <button
            type="button"
            disabled={busy || !active?.worst_origin}
            onClick={() => active?.worst_origin && onInspectOrigin(active.worst_origin, selectedGroup)}
            className="text-sm text-emerald-300 underline disabled:opacity-40 disabled:no-underline"
          >
            {inspectLabel} ({selectedGroup})
          </button>
        )}
      </div>
    </section>
  );
}
