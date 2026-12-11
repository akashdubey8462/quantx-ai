import React, { useState, useEffect } from "react";
import { Bot, AlertTriangle, FileText } from "lucide-react";
import { toast } from "sonner";
import { formatMarketTime, formatMoney, getAssetMeta, quoteStatusLabel } from "../../utils/formatters";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const ResearchView = ({ symbol = "BTCUSDT", symbols = [] }) => {
  const [selectedSymbol, setSelectedSymbol] = useState(symbol);
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);

  const fetchBriefing = async (sym) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/research/brief/${sym}`);
      if (!res.ok) throw new Error("Failed to generate AI research brief");
      const result = await res.json();
      setData(result);
    } catch (err) {
      toast.error("Research Assistant Unavailable", { description: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBriefing(selectedSymbol);
  }, [selectedSymbol]);

  const meta = getAssetMeta(selectedSymbol);
  const rsiOversold = data?.rsi_thresholds?.oversold ?? 35;
  const rsiOverbought = data?.rsi_thresholds?.overbought ?? 65;

  return (
    <div className="space-y-6">
      <div className="bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Bot className="w-5 h-5 text-emerald-400" />
              Quantitative Market Research Assistant
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Technical synthesis, walk-forward forecast range, and verified quote provenance.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-400 font-medium">Asset:</span>
            <select
              value={selectedSymbol}
              onChange={(e) => setSelectedSymbol(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-1.5 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
            >
              {symbols.map((s) => (
                <option key={s.symbol} value={s.symbol}>
                  {s.icon} {s.symbol} ({s.category})
                </option>
              ))}
            </select>
            <button
              onClick={() => fetchBriefing(selectedSymbol)}
              disabled={loading}
              className="px-3.5 py-1.5 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 text-xs font-semibold rounded-lg transition disabled:opacity-50"
            >
              {loading ? "Generating..." : "Re-Analyze"}
            </button>
          </div>
        </div>
      </div>

      {data && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl flex flex-col justify-between">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800 mb-4">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <FileText className="w-4 h-4 text-emerald-400" />
                  Executive Intelligence Briefing
                </h3>
                <span className="text-xs font-mono text-cyan-300 bg-slate-900 px-2.5 py-0.5 rounded border border-slate-700">
                  {quoteStatusLabel(data.quote_status)} · {data.quote_source} ·{" "}
                  {formatMarketTime(data.market_timestamp, selectedSymbol)}
                </span>
              </div>

              <div className="prose prose-invert max-w-none text-slate-300 text-xs leading-relaxed font-mono space-y-3 whitespace-pre-line">
                {data.briefing}
              </div>
            </div>

            <div className="mt-6 pt-4 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
              <span className="flex items-center gap-1.5 text-yellow-400/80">
                <AlertTriangle className="w-3.5 h-3.5" />
                {data.disclaimer}
              </span>
              <span className="font-mono">
                RSI thresholds: Oversold &lt; {rsiOversold}, Overbought &gt; {rsiOverbought}
              </span>
            </div>
          </div>

          <div className="space-y-4">
            <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
              <div className="text-xs text-slate-400 font-medium mb-1">
                Rule Signal
              </div>
              <div className="flex items-center justify-between mt-2">
                <span
                  className={`text-2xl font-black font-mono ${
                    data.metrics.signal === "BUY"
                      ? "text-emerald-400"
                      : data.metrics.signal === "SELL"
                      ? "text-red-400"
                      : "text-yellow-400"
                  }`}
                >
                  {data.metrics.signal}
                </span>
                <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-200 border border-slate-700 font-mono">
                  Rule score {data.metrics.confidence}/100
                </span>
              </div>
              <div className="mt-3 text-[11px] text-slate-400 font-mono flex items-center justify-between">
                <span>Risk Assessment:</span>
                <span className="text-white font-semibold">{data.metrics.risk_level}</span>
              </div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl font-mono space-y-2">
              <div className="text-xs text-slate-400 font-medium font-sans">
                Quantitative Forecast ({data.currency || meta.currency})
              </div>
              <div className="text-xl font-bold text-white">
                {formatMoney(data.metrics.target_price, selectedSymbol)}
              </div>
              {data.metrics.range_low != null && data.metrics.range_high != null && (
                <div className="text-[11px] text-cyan-300">
                  80% range: {formatMoney(data.metrics.range_low, selectedSymbol)} –{" "}
                  {formatMoney(data.metrics.range_high, selectedSymbol)}
                </div>
              )}
              {data.metrics.interpretation && (
                <p className="text-[11px] text-slate-300 font-sans leading-relaxed">
                  {data.metrics.interpretation}
                </p>
              )}
              <div className="text-[11px] text-slate-500 pt-2 border-t border-slate-800 space-y-1">
                <div className="flex justify-between">
                  <span>{quoteStatusLabel(data.quote_status)}:</span>
                  <span className="text-slate-300">{formatMoney(data.metrics.latest_close, selectedSymbol)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Macro Trend:</span>
                  <span className="text-emerald-400">{data.metrics.trend}</span>
                </div>
                <div className="flex justify-between">
                  <span>RSI(14):</span>
                  <span className="text-slate-300">
                    {data.metrics.rsi_14.toFixed(1)} ({data.metrics.rsi_interpretation})
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default ResearchView;
