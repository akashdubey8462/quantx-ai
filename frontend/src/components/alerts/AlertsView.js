import React, { useState, useEffect } from "react";
import { Bell, PlusCircle, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { formatMarketTime, formatMoney, getAssetMeta, quoteStatusLabel } from "../../utils/formatters";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const AlertsView = ({ symbol = "BTCUSDT", symbols = [] }) => {
  const [selectedSymbol, setSelectedSymbol] = useState(symbol);
  const [alerts, setAlerts] = useState([]);
  const [signal, setSignal] = useState(null);
  const [targetValue, setTargetValue] = useState("");
  const [condition, setCondition] = useState("ABOVE");
  const [note, setNote] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [isEvaluating, setIsEvaluating] = useState(false);

  const meta = getAssetMeta(selectedSymbol);

  const fetchSignal = async (sym) => {
    try {
      const res = await fetch(`${API_BASE}/signals/signals?symbol=${sym}`);
      if (res.ok) {
        const data = await res.json();
        setSignal(data);
      }
    } catch (err) {
      console.error("Signal fetch error:", err);
    }
  };

  const fetchAlerts = async () => {
    try {
      const res = await fetch(`${API_BASE}/alerts/`);
      if (res.ok) {
        const data = await res.json();
        setAlerts(data);
      }
    } catch (err) {
      console.error("Alerts fetch error:", err);
    }
  };

  useEffect(() => {
    fetchSignal(selectedSymbol);
    fetchAlerts();
  }, [selectedSymbol]);

  const handleCreateAlert = async (e) => {
    e.preventDefault();
    const val = parseFloat(targetValue);
    if (!val || val <= 0) {
      toast.error("Please enter a valid target price");
      return;
    }

    setIsCreating(true);
    try {
      const payload = {
        symbol: selectedSymbol,
        alert_type: "PRICE_TARGET",
        target_value: val,
        condition,
        note: note || `Alert when ${selectedSymbol} is ${condition} ${formatMoney(val, selectedSymbol)}`,
      };

      const res = await fetch(`${API_BASE}/alerts/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (res.ok) {
        toast.success(`Price Alert Set for ${selectedSymbol}`, {
          description: `Triggers when price is ${condition} ${formatMoney(val, selectedSymbol)} (${meta.currency})`,
        });
        setTargetValue("");
        setNote("");
        fetchAlerts();
      }
    } catch (err) {
      toast.error("Failed to create alert");
    } finally {
      setIsCreating(false);
    }
  };

  const handleEvaluate = async () => {
    setIsEvaluating(true);
    try {
      const res = await fetch(`${API_BASE}/alerts/evaluate/${selectedSymbol}`, {
        method: "POST",
      });
      if (res.ok) {
        toast.info("Alert Conditions Evaluated", {
          description: `Checked against ${selectedSymbol} (${meta.currency}) quote.`,
        });
        fetchAlerts();
      }
    } catch (err) {
      toast.error("Evaluation failed");
    } finally {
      setIsEvaluating(false);
    }
  };

  const rsiOversold = signal?.rsi_thresholds?.oversold ?? 35;
  const rsiOverbought = signal?.rsi_thresholds?.overbought ?? 65;

  return (
    <div className="space-y-6">
      {signal && (
        <div className="bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-mono uppercase bg-slate-800 text-slate-300 px-2 py-0.5 rounded border border-slate-700">
                  {selectedSymbol} · {signal.currency || meta.currency}
                </span>
                <h2 className="text-base font-semibold text-white">
                  Multi-Factor Signal &amp; Quote Provenance
                </h2>
              </div>
              <p className="text-xs text-slate-400 mt-1 font-mono">
                Reference: <strong className="text-slate-200">{formatMoney(signal.reference_price, selectedSymbol)}</strong> ·{" "}
                {quoteStatusLabel(signal.quote_status)} ({signal.quote_source}) ·{" "}
                {formatMarketTime(signal.market_timestamp, selectedSymbol)}
              </p>
              <p className="text-[11px] text-slate-400 mt-1">
                RSI(14) thresholds: Oversold &lt; {rsiOversold}, Overbought &gt; {rsiOverbought}
              </p>
            </div>

            <div className="flex items-center gap-3">
              <span
                className={`text-2xl font-black font-mono px-4 py-1 rounded-xl border ${
                  signal.signal === "BUY"
                    ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/40"
                    : signal.signal === "SELL"
                    ? "bg-red-500/10 text-red-400 border-red-500/40"
                    : "bg-yellow-500/10 text-yellow-400 border-yellow-500/40"
                }`}
              >
                {signal.signal} SIGNAL
              </span>
              <span className="text-xs font-mono text-slate-300 bg-slate-900 border border-slate-700 px-2.5 py-1.5 rounded-lg">
                Rule score: <strong className="text-white">{signal.confidence}/100</strong>
              </span>
            </div>
          </div>

          {signal.interpretation && (
            <p className="text-xs text-cyan-300 bg-slate-900/70 border border-slate-800 rounded-lg p-3">
              {signal.interpretation}
            </p>
          )}

          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Supporting Market Evidence
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {signal.supporting_conditions.factors?.map((f, i) => (
                <div
                  key={i}
                  className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5 text-xs text-slate-300 font-mono flex items-start gap-2"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mt-1.5 shrink-0" />
                  <span>{f}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <PlusCircle className="w-4 h-4 text-emerald-400" />
              Set Price Target Alert
            </h3>
            <span className="text-xs text-cyan-300 font-mono">{meta.currency}</span>
          </div>

          <form onSubmit={handleCreateAlert} className="space-y-4">
            <div>
              <label className="text-xs text-slate-400 font-medium block mb-1">
                Asset
              </label>
              <select
                value={selectedSymbol}
                onChange={(e) => setSelectedSymbol(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
              >
                {symbols.map((s) => (
                  <option key={s.symbol} value={s.symbol}>
                    {s.icon} {s.symbol} ({s.currency || getAssetMeta(s.symbol).currency})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs text-slate-400 font-medium block mb-1">
                Trigger Condition
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setCondition("ABOVE")}
                  className={`py-1.5 text-xs font-semibold rounded-lg border transition ${
                    condition === "ABOVE"
                      ? "border-emerald-500 bg-emerald-500/10 text-emerald-400"
                      : "border-slate-800 text-slate-400 hover:bg-slate-900"
                  }`}
                >
                  Price Rises Above (≥)
                </button>
                <button
                  type="button"
                  onClick={() => setCondition("BELOW")}
                  className={`py-1.5 text-xs font-semibold rounded-lg border transition ${
                    condition === "BELOW"
                      ? "border-red-500 bg-red-500/10 text-red-400"
                      : "border-slate-800 text-slate-400 hover:bg-slate-900"
                  }`}
                >
                  Price Drops Below (≤)
                </button>
              </div>
            </div>

            <div>
              <label className="text-xs text-slate-400 font-medium block mb-1">
                Target Threshold Price ({meta.currencySymbol} {meta.currency})
              </label>
              <input
                type="number"
                step="any"
                value={targetValue}
                onChange={(e) => setTargetValue(e.target.value)}
                required
                placeholder={meta.isIndia ? "e.g. 1350" : "e.g. 250"}
                className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white font-mono text-xs focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="text-xs text-slate-400 font-medium block mb-1">
                Alert Label / Note
              </label>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="e.g. Take profit level"
                className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={isCreating}
              className="w-full py-2.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-xs transition disabled:opacity-50"
            >
              {isCreating ? "Saving Alert..." : "Create Trigger Alert"}
            </button>
          </form>
        </div>

        <div className="lg:col-span-2 bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Bell className="w-4 h-4 text-emerald-400" />
                Active &amp; Triggered Alerts ({alerts.length})
              </h3>
              <button
                onClick={handleEvaluate}
                disabled={isEvaluating}
                className="flex items-center gap-1.5 px-3 py-1 bg-slate-900 hover:bg-slate-800 text-slate-300 text-xs font-mono rounded-lg border border-slate-700 transition"
              >
                <RefreshCw className={`w-3 h-3 ${isEvaluating ? "animate-spin" : ""}`} />
                <span>Evaluate Triggers</span>
              </button>
            </div>

            {alerts.length === 0 ? (
              <div className="py-12 text-center text-slate-500 text-xs font-mono">
                No active price alerts. Set an alert on the left to monitor market conditions.
              </div>
            ) : (
              <div className="overflow-x-auto max-h-[340px] overflow-y-auto scrollbar-thin">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                      <th className="pb-2">Asset</th>
                      <th className="pb-2">Condition</th>
                      <th className="pb-2">Target Price</th>
                      <th className="pb-2">Note</th>
                      <th className="pb-2 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {alerts.map((al) => (
                      <tr key={al.id} className="hover:bg-slate-900/40 transition">
                        <td className="py-2.5 font-bold text-white">{al.symbol}</td>
                        <td className="py-2.5 text-slate-300">{al.condition}</td>
                        <td className="py-2.5 text-emerald-400 font-bold">
                          {formatMoney(al.target_value, al.symbol)}
                        </td>
                        <td className="py-2.5 text-slate-400 truncate max-w-[180px]">
                          {al.note || "--"}
                        </td>
                        <td className="py-2.5 text-right">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              al.is_triggered
                                ? "bg-red-500/10 text-red-400 border border-red-500/30"
                                : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                            }`}
                          >
                            {al.is_triggered ? "TRIGGERED" : "ACTIVE"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default AlertsView;
