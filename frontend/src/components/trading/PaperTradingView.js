import React, { useState, useEffect, useCallback } from "react";
import {
  Wallet,
  ArrowUpRight,
  ArrowDownRight,
  RotateCcw,
  Coins,
  Receipt,
  Layers,
  BookOpen,
} from "lucide-react";
import { toast } from "sonner";
import {
  formatMarketTime,
  formatMoney,
  formatUSD,
  getAssetMeta,
  quoteStatusLabel,
} from "../../utils/formatters";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const REASONS = [
  { id: "", label: "Unspecified (optional)" },
  { id: "model_signal", label: "Model signal" },
  { id: "my_analysis", label: "My analysis" },
  { id: "practice", label: "Practice" },
];

const PaperTradingView = ({
  symbol = "BTCUSDT",
  symbols = [],
  accountSummary,
  positions = [],
  orders = [],
  onRefreshData,
}) => {
  const [tradeSymbol, setTradeSymbol] = useState(symbol);
  const [side, setSide] = useState("BUY");
  const [orderType, setOrderType] = useState("MARKET");
  const [quantity, setQuantity] = useState("0.1");
  const [limitPrice, setLimitPrice] = useState("");
  const [reason, setReason] = useState("");
  const [reasonNote, setReasonNote] = useState("");
  const [quoteInfo, setQuoteInfo] = useState(null);
  const [journal, setJournal] = useState({ closed_trades: [], by_reason: [] });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isResetting, setIsResetting] = useState(false);

  const meta = getAssetMeta(tradeSymbol);
  const activePosition = positions.find((p) => p.symbol === tradeSymbol);

  const fetchQuoteAndJournal = useCallback(async (sym) => {
    try {
      const [qRes, jRes] = await Promise.all([
        fetch(`${API_BASE}/paper/quote/${sym}`),
        fetch(`${API_BASE}/paper/journal`),
      ]);
      if (qRes.ok) setQuoteInfo(await qRes.json());
      if (jRes.ok) setJournal(await jRes.json());
    } catch (err) {
      console.error("Paper quote/journal fetch error:", err);
    }
  }, []);

  useEffect(() => {
    fetchQuoteAndJournal(tradeSymbol);
  }, [tradeSymbol, fetchQuoteAndJournal]);

  const handleOrderSubmit = async (e) => {
    e.preventDefault();
    const qty = parseFloat(quantity);
    if (!qty || qty <= 0) {
      toast.error("Please enter a valid positive quantity");
      return;
    }

    setIsSubmitting(true);
    try {
      const payload = {
        symbol: tradeSymbol,
        side,
        order_type: orderType,
        quantity: qty,
        price: orderType === "LIMIT" && limitPrice ? parseFloat(limitPrice) : null,
        reason: reason || null,
        reason_note: reasonNote || null,
      };

      const res = await fetch(`${API_BASE}/paper/orders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Order execution failed");
      }

      const nativeFill = data.quote_price != null ? formatMoney(data.quote_price, tradeSymbol) : formatUSD(data.filled_price);
      toast.success(`Executed ${side} Order for ${qty} ${tradeSymbol}`, {
        description: `Filled at ${nativeFill} (${formatUSD(data.filled_price)} USD · Fee: ${formatUSD(data.fee)})`,
      });

      setReasonNote("");
      if (onRefreshData) onRefreshData();
      fetchQuoteAndJournal(tradeSymbol);
    } catch (err) {
      toast.error("Order Rejected", { description: err.message });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleClosePosition = async (pos) => {
    setIsSubmitting(true);
    try {
      const payload = {
        symbol: pos.symbol,
        side: "SELL",
        order_type: "MARKET",
        quantity: pos.quantity,
        reason: pos.entry_reason || reason || null,
      };

      const res = await fetch(`${API_BASE}/paper/orders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to close position");

      toast.success(`Position Closed: ${pos.symbol}`, {
        description: `Sold ${pos.quantity} units at ${formatUSD(data.filled_price)} USD`,
      });
      if (onRefreshData) onRefreshData();
      fetchQuoteAndJournal(tradeSymbol);
    } catch (err) {
      toast.error("Failed to close position", { description: err.message });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResetAccount = async () => {
    if (!window.confirm("Are you sure you want to reset your paper account back to $100,000 USD?")) return;
    setIsResetting(true);
    try {
      const res = await fetch(`${API_BASE}/paper/reset`, { method: "POST" });
      if (res.ok) {
        toast.success("Paper Trading Account Reset Successfully", {
          description: "Virtual balance restored to $100,000.00 USD.",
        });
        if (onRefreshData) onRefreshData();
        fetchQuoteAndJournal(tradeSymbol);
      }
    } catch (err) {
      toast.error("Failed to reset account");
    } finally {
      setIsResetting(false);
    }
  };

  const fxBlocked = Boolean(meta.isIndia && quoteInfo?.fx_error);

  return (
    <div className="space-y-6">
      {/* 1. Account Summary Scorecard (USD account currency) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Available Buying Power (USD)</span>
            <Wallet className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-white mt-2">
            {accountSummary ? formatUSD(accountSummary.available_balance) : "$100,000.00"}
          </div>
          <div className="text-[11px] text-slate-500 mt-1 font-mono">Unallocated Virtual USD</div>
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Invested Holdings (USD)</span>
            <Layers className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-white mt-2">
            {accountSummary ? formatUSD(accountSummary.invested_capital) : "$0.00"}
          </div>
          <div className="text-[11px] text-slate-500 mt-1 font-mono">
            {positions.length} Active Position(s)
          </div>
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Total Portfolio Value (USD)</span>
            <Coins className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-white mt-2">
            {accountSummary ? formatUSD(accountSummary.total_portfolio_value) : "$100,000.00"}
          </div>
          <div className="text-[11px] text-slate-500 mt-1 font-mono">Cash + Open Market Equity</div>
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Total Performance (USD)</span>
            <Receipt className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="flex items-baseline gap-2 mt-2">
            <span className={`text-2xl font-bold font-mono ${(accountSummary?.total_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
              {(accountSummary?.total_pnl || 0) >= 0 ? "+" : ""}
              {accountSummary ? formatUSD(accountSummary.total_pnl) : "$0.00"}
            </span>
            <span className={`text-xs font-mono ${(accountSummary?.total_return_pct || 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
              ({(accountSummary?.total_return_pct || 0) >= 0 ? "+" : ""}
              {(accountSummary?.total_return_pct || 0).toFixed(2)}%)
            </span>
          </div>
          <div className="flex items-center justify-between mt-2 pt-2 border-t border-slate-800 text-[10px] text-slate-400 font-mono">
            <span>Realized: {formatUSD(accountSummary?.total_realized_pnl ?? 0)}</span>
            <span>Unrealized: {formatUSD(accountSummary?.total_unrealized_pnl ?? 0)}</span>
          </div>
        </div>
      </div>

      {/* 2. Order Entry & Active Positions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <Coins className="w-4 h-4 text-emerald-400" />
                Simulated Order Entry
              </h2>
              <span className="text-[10px] font-mono uppercase bg-slate-800 text-slate-300 px-2 py-0.5 rounded border border-slate-700">
                Account: USD
              </span>
            </div>

            {quoteInfo && (
              <div className="mb-4 rounded-lg bg-slate-900/80 border border-slate-800 p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Asset quote ({quoteInfo.currency})</span>
                  <strong className="font-mono text-white">{formatMoney(quoteInfo.price, tradeSymbol)}</strong>
                </div>
                <div className="text-[11px] text-slate-400 font-mono">
                  {quoteStatusLabel(quoteInfo.quote_status)} · {quoteInfo.source} ·{" "}
                  {formatMarketTime(quoteInfo.market_timestamp, tradeSymbol)}
                </div>
                {quoteInfo.fx && (
                  <div className="text-[11px] text-cyan-300 font-mono">
                    FX: 1 USD = ₹{quoteInfo.fx.rate.toFixed(2)} ({quoteInfo.fx.source} ·{" "}
                    {formatMarketTime(quoteInfo.fx.timestamp, tradeSymbol)})
                  </div>
                )}
                {quoteInfo.fx_error && (
                  <div className="text-[11px] text-amber-300">{quoteInfo.fx_error}</div>
                )}
                {quoteInfo.forecast && (
                  <div className="pt-1 border-t border-slate-800 text-[11px] text-slate-300">
                    Forecast: <strong className="font-mono">{formatMoney(quoteInfo.forecast.predicted_price, tradeSymbol)}</strong>{" "}
                    ({quoteInfo.forecast.expected_change_percent >= 0 ? "+" : ""}
                    {quoteInfo.forecast.expected_change_percent.toFixed(2)}%)
                    {quoteInfo.forecast.range_calibrated &&
                      ` · 80% range ${formatMoney(quoteInfo.forecast.range_low, tradeSymbol)}–${formatMoney(quoteInfo.forecast.range_high, tradeSymbol)}`}
                  </div>
                )}
              </div>
            )}

            <form onSubmit={handleOrderSubmit} className="space-y-3.5">
              <div>
                <label className="text-xs text-slate-400 font-medium block mb-1">Target Market Symbol</label>
                <select
                  value={tradeSymbol}
                  onChange={(e) => setTradeSymbol(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
                >
                  {symbols.map((s) => (
                    <option key={s.symbol} value={s.symbol}>
                      {s.icon} {s.symbol} ({s.currency || getAssetMeta(s.symbol).currency})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2 bg-slate-900/90 p-1 rounded-lg border border-slate-800">
                <button
                  type="button"
                  onClick={() => setSide("BUY")}
                  className={`py-2 text-xs font-bold rounded-md transition-all flex items-center justify-center gap-1.5 ${
                    side === "BUY" ? "bg-emerald-500 text-black shadow-md" : "text-slate-400 hover:text-white"
                  }`}
                >
                  <ArrowUpRight className="w-4 h-4" />
                  BUY (LONG)
                </button>
                <button
                  type="button"
                  onClick={() => setSide("SELL")}
                  className={`py-2 text-xs font-bold rounded-md transition-all flex items-center justify-center gap-1.5 ${
                    side === "SELL" ? "bg-red-500 text-white shadow-md" : "text-slate-400 hover:text-white"
                  }`}
                >
                  <ArrowDownRight className="w-4 h-4" />
                  SELL (CLOSE)
                </button>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setOrderType("MARKET")}
                  className={`py-1.5 text-xs font-medium rounded-lg border transition ${
                    orderType === "MARKET"
                      ? "border-emerald-500 bg-emerald-500/10 text-emerald-400"
                      : "border-slate-800 text-slate-400 hover:bg-slate-900"
                  }`}
                >
                  Market Execution
                </button>
                <button
                  type="button"
                  onClick={() => setOrderType("LIMIT")}
                  className={`py-1.5 text-xs font-medium rounded-lg border transition ${
                    orderType === "LIMIT"
                      ? "border-emerald-500 bg-emerald-500/10 text-emerald-400"
                      : "border-slate-800 text-slate-400 hover:bg-slate-900"
                  }`}
                >
                  Limit Order
                </button>
              </div>

              <div>
                <div className="flex justify-between items-center mb-1 text-xs">
                  <span className="text-slate-400 font-medium">Order Quantity</span>
                  {activePosition && (
                    <span className="text-slate-500 font-mono">
                      Held: {activePosition.quantity} {tradeSymbol}
                    </span>
                  )}
                </div>
                <input
                  type="number"
                  step="any"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  required
                  className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white font-mono text-sm focus:border-emerald-500 focus:outline-none"
                />
              </div>

              {orderType === "LIMIT" && (
                <div>
                  <label className="text-xs text-slate-400 font-medium block mb-1">
                    Limit Target Price ({meta.currency})
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={limitPrice}
                    onChange={(e) => setLimitPrice(e.target.value)}
                    placeholder={`Enter limit price in ${meta.currency}`}
                    className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white font-mono text-sm focus:border-emerald-500 focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="text-xs text-slate-400 font-medium block mb-1">
                  Decision Journal Reason (optional)
                </label>
                <select
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs focus:border-emerald-500 focus:outline-none"
                >
                  {REASONS.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.label}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  value={reasonNote}
                  onChange={(e) => setReasonNote(e.target.value)}
                  maxLength={200}
                  placeholder="Optional note (e.g. breakout above SMA20)"
                  className="mt-2 w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-1.5 text-white text-xs focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div className="bg-slate-900/60 rounded-lg p-3 border border-slate-800/80 text-[11px] font-mono space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>Simulated Commission</span>
                  <span className="text-slate-200">0.10% (USD account)</span>
                </div>
              </div>

              <button
                type="submit"
                disabled={isSubmitting || fxBlocked}
                className={`w-full py-3 rounded-lg font-bold text-sm shadow-lg transition-all active:scale-[0.99] disabled:opacity-50 ${
                  side === "BUY"
                    ? "bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black"
                    : "bg-gradient-to-r from-red-500 to-rose-600 hover:from-red-400 hover:to-rose-500 text-white"
                }`}
              >
                {isSubmitting ? "Processing..." : `Execute ${side} Order (${tradeSymbol})`}
              </button>
            </form>
          </div>

          <div className="mt-5 pt-4 border-t border-slate-800 flex items-center justify-between">
            <span className="text-[11px] text-slate-500">Need a clean slate?</span>
            <button
              onClick={handleResetAccount}
              disabled={isResetting}
              className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-red-400 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Virtual $100k</span>
            </button>
          </div>
        </div>

        <div className="lg:col-span-2 space-y-6">
          <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h3 className="text-base font-semibold text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-emerald-400" />
                Active Open Positions (USD Mark-to-Market)
              </h3>
              <span className="text-xs text-slate-400 font-mono">{positions.length} Active</span>
            </div>

            {positions.length === 0 ? (
              <div className="py-10 text-center text-slate-500 text-xs font-mono">
                No active holdings. Place a simulated BUY order to open a position.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                      <th className="pb-2">Asset</th>
                      <th className="pb-2">Qty</th>
                      <th className="pb-2">Entry (USD)</th>
                      <th className="pb-2">Market (USD)</th>
                      <th className="pb-2">Value (USD)</th>
                      <th className="pb-2">Unrealized P&amp;L</th>
                      <th className="pb-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {positions.map((pos) => (
                      <tr key={pos.id} className="hover:bg-slate-900/40 transition">
                        <td className="py-3 font-bold text-white">{pos.symbol}</td>
                        <td className="py-3 text-slate-200">{pos.quantity}</td>
                        <td className="py-3 text-slate-400">{formatUSD(pos.average_entry_price)}</td>
                        <td className="py-3 text-slate-200">{formatUSD(pos.current_market_price)}</td>
                        <td className="py-3 font-semibold text-white">{formatUSD(pos.market_value)}</td>
                        <td className={`py-3 font-semibold ${pos.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {pos.unrealized_pnl >= 0 ? "+" : ""}{formatUSD(pos.unrealized_pnl)} (
                          {pos.unrealized_pnl_pct >= 0 ? "+" : ""}{pos.unrealized_pnl_pct.toFixed(2)}%)
                        </td>
                        <td className="py-3 text-right">
                          <button
                            onClick={() => handleClosePosition(pos)}
                            disabled={isSubmitting}
                            className="px-2.5 py-1 text-[11px] bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/30 rounded transition"
                          >
                            Close
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h3 className="text-base font-semibold text-white flex items-center gap-2">
                <Receipt className="w-4 h-4 text-cyan-400" />
                Order History
              </h3>
              <span className="text-xs text-slate-400 font-mono">{orders.length} Logged</span>
            </div>

            {orders.length === 0 ? (
              <div className="py-8 text-center text-slate-500 text-xs font-mono">No orders executed yet.</div>
            ) : (
              <div className="overflow-x-auto max-h-[260px] overflow-y-auto scrollbar-thin">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                      <th className="pb-2">ID</th>
                      <th className="pb-2">Asset</th>
                      <th className="pb-2">Side</th>
                      <th className="pb-2">Qty</th>
                      <th className="pb-2">Quote</th>
                      <th className="pb-2">Fill (USD)</th>
                      <th className="pb-2">Fee (USD)</th>
                      <th className="pb-2">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {orders.map((ord) => (
                      <tr key={ord.id} className="hover:bg-slate-900/40 transition">
                        <td className="py-2 text-slate-500">#{ord.id}</td>
                        <td className="py-2 font-bold text-white">{ord.symbol}</td>
                        <td className={`py-2 font-bold ${ord.side === "BUY" ? "text-emerald-400" : "text-red-400"}`}>
                          {ord.side}
                        </td>
                        <td className="py-2 text-slate-200">{ord.quantity}</td>
                        <td className="py-2 text-slate-300">
                          {ord.quote_price != null ? formatMoney(ord.quote_price, ord.symbol) : formatUSD(ord.filled_price)}
                        </td>
                        <td className="py-2 text-slate-200">{formatUSD(ord.filled_price)}</td>
                        <td className="py-2 text-slate-400">{formatUSD(ord.fee)}</td>
                        <td className="py-2 text-cyan-300">{ord.reason || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 3. Paper-Trading Decision Journal */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
          <h3 className="text-base font-semibold text-white flex items-center gap-2 pb-3 border-b border-slate-800 mb-3">
            <BookOpen className="w-4 h-4 text-emerald-400" />
            Journal Results by Reason
          </h3>
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                <th className="pb-2">Reason</th>
                <th className="pb-2">Closed</th>
                <th className="pb-2">Win %</th>
                <th className="pb-2 text-right">Net P&amp;L</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {journal.by_reason.map((row) => (
                <tr key={row.reason}>
                  <td className="py-2 text-white">{row.reason_label}</td>
                  <td className="py-2 text-slate-300">{row.closed_trades}</td>
                  <td className="py-2 text-slate-300">
                    {row.win_rate_pct != null ? `${row.win_rate_pct.toFixed(1)}%` : "—"}
                  </td>
                  <td className={`py-2 text-right font-bold ${row.total_net_pnl_usd >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                    {row.total_net_pnl_usd >= 0 ? "+" : ""}{formatUSD(row.total_net_pnl_usd)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="lg:col-span-2 bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
          <h3 className="text-base font-semibold text-white pb-3 border-b border-slate-800 mb-3">
            Closed Trades Decision Journal ({journal.closed_trades.length})
          </h3>
          {journal.closed_trades.length === 0 ? (
            <div className="py-8 text-center text-slate-500 text-xs font-mono">
              No closed trades yet. Open and close a position to see reason, price movement, fees, and net result.
            </div>
          ) : (
            <div className="overflow-x-auto max-h-[260px] overflow-y-auto scrollbar-thin">
              <table className="w-full text-left text-xs font-mono">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                    <th className="pb-2">Asset</th>
                    <th className="pb-2">Original Reason</th>
                    <th className="pb-2">Move</th>
                    <th className="pb-2">Fees (USD)</th>
                    <th className="pb-2">Entry Forecast</th>
                    <th className="pb-2 text-right">Net P&amp;L (USD)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {journal.closed_trades.map((ct) => (
                    <tr key={ct.trade_id}>
                      <td className="py-2 font-bold text-white">{ct.symbol}</td>
                      <td className="py-2 text-cyan-300">{ct.reason_label}</td>
                      <td className="py-2 text-slate-300">
                        {ct.price_move_pct >= 0 ? "+" : ""}{ct.price_move_pct.toFixed(2)}%
                      </td>
                      <td className="py-2 text-slate-400">{formatUSD(ct.total_fees_usd)}</td>
                      <td className="py-2 text-slate-400">
                        {ct.forecast_price != null ? formatMoney(ct.forecast_price, ct.symbol) : "—"}
                      </td>
                      <td className={`py-2 text-right font-bold ${ct.net_pnl_usd >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {ct.net_pnl_usd >= 0 ? "+" : ""}{formatUSD(ct.net_pnl_usd)}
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
  );
};

export default PaperTradingView;
