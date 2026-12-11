import React, { useState } from "react";
import { History, Play, Lock, AlertCircle } from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";
import { toast } from "sonner";
import { formatMoney, getAssetMeta } from "../../utils/formatters";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const STRATEGIES = [
  { id: "SMA_CROSSOVER", name: "Dual Moving Average Crossover (SMA 5/20)" },
  { id: "RSI_MOMENTUM", name: "RSI Mean Reversion (Oversold < 35 / Overbought > 65)" },
  { id: "MACD_TREND", name: "MACD Trend Momentum (12, 26, 9)" },
];

function EquityChartBlock({ res, title, subtitle }) {
  const { currencySymbol, symbol } = { ...getAssetMeta(res.symbol), symbol: res.symbol };
  return (
    <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
      <h3 className="text-sm font-semibold text-white mb-4 flex flex-wrap items-center justify-between gap-2">
        <span>{title}</span>
        <span className="text-xs text-slate-400 font-mono font-normal">{subtitle}</span>
      </h3>
      <div className="w-full h-[300px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={res.equity_curve}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.1} />
            <XAxis
              dataKey="time"
              tickFormatter={(ts) => {
                const d = new Date(ts * 1000);
                return `${d.getMonth() + 1}/${d.getDate()}`;
              }}
              stroke="#64748b"
              fontSize={11}
            />
            <YAxis
              stroke="#64748b"
              fontSize={11}
              tickFormatter={(val) => `${currencySymbol}${(val / 1000).toFixed(0)}k`}
            />
            <Tooltip
              contentStyle={{ backgroundColor: "#0e121b", borderColor: "#1e293b", fontSize: "12px", fontFamily: "monospace" }}
              formatter={(val) => [formatMoney(val, symbol)]}
              labelFormatter={(ts) => new Date(ts * 1000).toLocaleDateString()}
            />
            <Legend />
            <Line
              type="monotone"
              dataKey="equity"
              name={`${res.strategy_name} Strategy`}
              stroke="#10b981"
              strokeWidth={2}
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="benchmark_equity"
              name="Buy & Hold Benchmark"
              stroke="#64748b"
              strokeWidth={1.5}
              strokeDasharray="4 4"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

const BacktestingView = ({ symbol = "BTCUSDT", symbols = [] }) => {
  const [mode, setMode] = useState("standard"); // "standard" | "challenge"
  const [selectedSymbol, setSelectedSymbol] = useState(symbol);
  const [strategy, setStrategy] = useState("SMA_CROSSOVER");
  const [interval, setInterval] = useState("1d");
  const [range, setRange] = useState("1y");
  const [initialCapital, setInitialCapital] = useState("100000");
  const [isRunning, setIsRunning] = useState(false);

  // Standard backtest state
  const [result, setResult] = useState(null);
  const [runSignature, setRunSignature] = useState("");

  // Unseen Data Challenge state
  const [challengeSetup, setChallengeSetup] = useState(null);
  const [challengeReveal, setChallengeReveal] = useState(null);

  const meta = getAssetMeta(selectedSymbol);
  const currentSignature = `${selectedSymbol}|${strategy}|${interval}|${range}|${initialCapital}`;
  const isStale = Boolean(result && runSignature && runSignature !== currentSignature);

  const handleRunBacktest = async (e) => {
    e.preventDefault();
    setIsRunning(true);
    try {
      const payload = {
        symbol: selectedSymbol,
        strategy,
        interval,
        range,
        initial_capital: parseFloat(initialCapital) || 100000.0,
      };
      const res = await fetch(`${API_BASE}/backtest/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Backtest execution failed");

      setResult(data);
      setRunSignature(currentSignature);
      toast.success(`Backtest Completed: ${data.symbol} · ${data.strategy_name}`, {
        description: `Return: ${data.total_return_pct >= 0 ? "+" : ""}${data.total_return_pct}% across ${data.total_trades} closed trade(s).`,
      });
    } catch (err) {
      toast.error("Backtest Failed", { description: err.message });
    } finally {
      setIsRunning(false);
    }
  };

  const handleSetupChallenge = async (e) => {
    e.preventDefault();
    setIsRunning(true);
    try {
      const payload = {
        symbol: selectedSymbol,
        strategy,
        range,
        initial_capital: parseFloat(initialCapital) || 100000.0,
      };
      const res = await fetch(`${API_BASE}/backtest/challenge/setup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Challenge setup failed");

      setChallengeSetup(data);
      setChallengeReveal(null);
      toast.success(`Earlier period evaluated (${data.earlier_start} – ${data.earlier_end})`, {
        description: "Test strategies freely, then lock settings to reveal the unseen later period.",
      });
    } catch (err) {
      toast.error("Challenge Setup Failed", { description: err.message });
    } finally {
      setIsRunning(false);
    }
  };

  const handleRevealChallenge = async () => {
    if (!challengeSetup) return;
    setIsRunning(true);
    try {
      const res = await fetch(`${API_BASE}/backtest/challenge/reveal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_id: challengeSetup.challenge_id }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Challenge reveal failed");

      setChallengeReveal(data);
      toast.success(
        data.is_practice ? "Practice Reveal Complete" : "Unseen Period Revealed",
        { description: `Evaluated ${data.unseen_start} – ${data.unseen_end} with locked settings.` }
      );
    } catch (err) {
      toast.error("Challenge Reveal Failed", { description: err.message });
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <History className="w-5 h-5 text-emerald-400" />
              Strategy Backtesting &amp; Unseen Data Challenge
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Full fee/slippage reconciliation in the asset’s own currency ({meta.currency}). Commission: 0.10%/side · Slippage: 0.05%/side.
            </p>
          </div>

          <div className="flex gap-2">
            {[
              ["standard", "Standard Backtest"],
              ["challenge", "Unseen Data Challenge"],
            ].map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setMode(id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  mode === id
                    ? "bg-emerald-400 text-slate-950"
                    : "bg-slate-900 text-slate-300 border border-slate-700"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <form
          onSubmit={mode === "standard" ? handleRunBacktest : handleSetupChallenge}
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4"
        >
          <div>
            <label className="text-xs text-slate-400 font-medium block mb-1">Asset Symbol</label>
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
            <label className="text-xs text-slate-400 font-medium block mb-1">Trading Strategy</label>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
            >
              {STRATEGIES.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.name}
                </option>
              ))}
            </select>
          </div>

          {mode === "standard" && (
            <div>
              <label className="text-xs text-slate-400 font-medium block mb-1">Interval</label>
              <select
                value={interval}
                onChange={(e) => setInterval(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
              >
                <option value="1d">1d (Daily)</option>
                <option value="4h">4h (4-Hour)</option>
                <option value="1h">1h (Hourly)</option>
                <option value="15m">15m (15-Min)</option>
                <option value="1w">1w (Weekly)</option>
              </select>
            </div>
          )}

          <div>
            <label className="text-xs text-slate-400 font-medium block mb-1">Historical Range</label>
            <select
              value={range}
              onChange={(e) => setRange(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
            >
              {mode === "standard" && <option value="3mo">3 Months</option>}
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="5y">5 Years</option>
            </select>
          </div>

          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label className="text-xs text-slate-400 font-medium block mb-1">
                Starting Capital ({meta.currencySymbol})
              </label>
              <input
                type="number"
                value={initialCapital}
                onChange={(e) => setInitialCapital(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700/80 rounded-lg px-3 py-2 text-white text-xs font-mono focus:border-emerald-500 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={isRunning}
              className="px-4 py-2.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-xs flex items-center gap-1.5 transition disabled:opacity-50 whitespace-nowrap"
            >
              <Play className="w-3.5 h-3.5 fill-black" />
              <span>{isRunning ? "Running..." : mode === "standard" ? "Run" : "Test Earlier"}</span>
            </button>
          </div>
        </form>
      </div>

      {/* MODE 1: STANDARD BACKTEST */}
      {mode === "standard" && result && (
        <div className="space-y-6">
          <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs font-mono text-slate-200 space-y-0.5">
              <div>
                <strong className="text-white">{result.symbol}</strong> · {result.strategy_name} ·{" "}
                <span className="text-cyan-300">
                  {result.start_date} – {result.end_date}
                </span>{" "}
                ({result.candles_count} bars at {result.interval})
              </div>
              <div className="text-slate-400">
                Starting Capital: {formatMoney(result.initial_capital, result.symbol)} ({result.currency})
                {result.rsi_thresholds &&
                  ` · RSI thresholds: Oversold < ${result.rsi_thresholds.oversold}, Overbought > ${result.rsi_thresholds.overbought}`}
              </div>
              {result.interval_note && <div className="text-amber-300">{result.interval_note}</div>}
            </div>
            {isStale && (
              <div className="flex items-center gap-2 text-xs text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded-lg px-3 py-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>Inputs changed — showing previous run. Click Run to update.</span>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Strategy Return</div>
              <div className={`text-xl font-bold font-mono mt-1 ${result.total_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {result.total_return_pct >= 0 ? "+" : ""}{result.total_return_pct.toFixed(2)}%
              </div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                Buy &amp; Hold: {result.benchmark_return_pct >= 0 ? "+" : ""}{result.benchmark_return_pct.toFixed(2)}%
              </div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Max Drawdown</div>
              <div className="text-xl font-bold font-mono text-red-400 mt-1">
                -{result.max_drawdown_pct.toFixed(2)}%
              </div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                Buy &amp; Hold DD: -{result.benchmark_max_drawdown_pct.toFixed(2)}%
              </div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Sharpe Ratio</div>
              <div className="text-xl font-bold font-mono text-white mt-1">{result.sharpe_ratio.toFixed(2)}</div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">Annualized</div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Win Rate</div>
              <div className="text-xl font-bold font-mono text-emerald-400 mt-1">{result.win_rate_pct.toFixed(1)}%</div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                {result.profitable_trades} / {result.total_trades} Trades
              </div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Profit Factor</div>
              <div className="text-xl font-bold font-mono text-cyan-400 mt-1">{result.profit_factor.toFixed(2)}</div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">Gross Profit / Loss</div>
            </div>

            <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg">
              <div className="text-[11px] text-slate-400 font-medium">Final Capital</div>
              <div className="text-xl font-bold font-mono text-white mt-1">
                {formatMoney(result.final_capital, result.symbol)}
              </div>
              <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                Initial: {formatMoney(result.initial_capital, result.symbol)}
              </div>
            </div>
          </div>

          {/* Equity Reconciliation Card */}
          <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
            <h3 className="text-sm font-semibold text-white mb-3">
              Equity Reconciliation ({result.currency} · each cost counted once)
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 text-xs font-mono">
              <div>
                <span className="text-slate-400 block">Starting Capital</span>
                <strong className="text-white">{formatMoney(result.initial_capital, result.symbol)}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">+ Net Trade P&amp;L</span>
                <strong className={result.total_net_trade_pnl >= 0 ? "text-emerald-400" : "text-red-400"}>
                  {result.total_net_trade_pnl >= 0 ? "+" : ""}{formatMoney(result.total_net_trade_pnl, result.symbol)}
                </strong>
              </div>
              <div>
                <span className="text-slate-400 block">+ Open Position Value</span>
                <strong className="text-slate-200">{formatMoney(result.open_position_value, result.symbol)}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">= Final Capital</span>
                <strong className="text-cyan-300">{formatMoney(result.final_capital, result.symbol)}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">Entry + Exit Fees (in Net P&amp;L)</span>
                <strong className="text-slate-300">
                  {formatMoney(result.total_entry_fees, result.symbol)} + {formatMoney(result.total_exit_fees, result.symbol)} ={" "}
                  {formatMoney(result.total_fees, result.symbol)}
                </strong>
              </div>
              <div>
                <span className="text-slate-400 block">Slippage Cost (in fills)</span>
                <strong className="text-slate-300">{formatMoney(result.total_slippage_cost, result.symbol)}</strong>
              </div>
            </div>
          </div>

          <EquityChartBlock
            res={result}
            title="Strategy Equity Curve vs Buy & Hold Benchmark"
            subtitle={`${result.start_date} – ${result.end_date} · Normalized to ${formatMoney(result.initial_capital, result.symbol)}`}
          />

          <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-xl">
            <h3 className="text-sm font-semibold text-white mb-3 flex items-center justify-between">
              <span>Historical Strategy Trades ({result.trades.length})</span>
              <span className="text-xs text-slate-500 font-mono">
                Net P&amp;L = Gross P&amp;L − Entry Fee − Exit Fee − Slippage
              </span>
            </h3>

            {result.trades.length === 0 ? (
              <div className="py-6 text-center text-slate-500 text-xs font-mono">
                No trades triggered by the strategy during this period.
              </div>
            ) : (
              <div className="overflow-x-auto max-h-[300px] overflow-y-auto scrollbar-thin">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-800 text-[11px]">
                      <th className="pb-2 pr-3">Entry Date</th>
                      <th className="pb-2 pr-3">Exit Date</th>
                      <th className="pb-2 pr-3">Entry</th>
                      <th className="pb-2 pr-3">Exit</th>
                      <th className="pb-2 pr-3">Qty</th>
                      <th className="pb-2 pr-3">Gross P&amp;L</th>
                      <th className="pb-2 pr-3">Entry Fee</th>
                      <th className="pb-2 pr-3">Exit Fee</th>
                      <th className="pb-2 pr-3">Slippage</th>
                      <th className="pb-2 text-right">Net P&amp;L</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {result.trades.map((tr, idx) => (
                      <tr key={idx} className="hover:bg-slate-900/40 transition">
                        <td className="py-2 pr-3 text-slate-400">{new Date(tr.entry_time * 1000).toLocaleDateString()}</td>
                        <td className="py-2 pr-3 text-slate-400">
                          {new Date(tr.exit_time * 1000).toLocaleDateString()}
                          {tr.forced_close && <span className="ml-1 text-[10px] text-amber-300">(End)</span>}
                        </td>
                        <td className="py-2 pr-3 text-slate-200">{formatMoney(tr.entry_price, result.symbol)}</td>
                        <td className="py-2 pr-3 text-slate-200">{formatMoney(tr.exit_price, result.symbol)}</td>
                        <td className="py-2 pr-3 text-slate-400">{tr.quantity}</td>
                        <td className="py-2 pr-3 text-slate-300">{formatMoney(tr.gross_pnl, result.symbol)}</td>
                        <td className="py-2 pr-3 text-slate-400">{formatMoney(tr.entry_fee, result.symbol)}</td>
                        <td className="py-2 pr-3 text-slate-400">{formatMoney(tr.exit_fee, result.symbol)}</td>
                        <td className="py-2 pr-3 text-slate-400">{formatMoney(tr.slippage_cost, result.symbol)}</td>
                        <td className={`py-2 text-right font-bold ${tr.pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {tr.pnl >= 0 ? "+" : ""}{formatMoney(tr.pnl, result.symbol)} ({tr.pnl_pct >= 0 ? "+" : ""}{tr.pnl_pct.toFixed(2)}%)
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* MODE 2: UNSEEN DATA CHALLENGE */}
      {mode === "challenge" && challengeSetup && (
        <div className="space-y-6">
          <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white">
                  Unseen Data Challenge · {challengeSetup.symbol} ({challengeSetup.strategy_name})
                </h3>
                {(challengeReveal?.is_practice || challengeSetup.is_practice) && (
                  <span className="px-2 py-0.5 text-[11px] font-mono rounded bg-amber-500/15 text-amber-300 border border-amber-500/40">
                    Practice attempt (unseen period already revealed)
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400">
                Earlier period: {challengeSetup.earlier_start} – {challengeSetup.earlier_end} ({challengeSetup.earlier_candles_count} bars).{" "}
                Unseen later period ({challengeSetup.unseen_candles_count} bars) stays hidden until locked.
              </p>
            </div>

            {!challengeReveal && (
              <button
                type="button"
                disabled={isRunning}
                onClick={handleRevealChallenge}
                className="px-4 py-2.5 rounded-lg bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-bold text-xs flex items-center gap-1.5"
              >
                <Lock className="w-3.5 h-3.5" />
                <span>Lock strategy &amp; reveal unseen period</span>
              </button>
            )}
          </div>

          {!challengeReveal ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-[#121620] border border-slate-800 rounded-xl p-4">
                  <div className="text-xs text-slate-400">Earlier Strategy Return</div>
                  <div className="text-xl font-bold font-mono text-white mt-1">
                    {challengeSetup.earlier_result.total_return_pct >= 0 ? "+" : ""}
                    {challengeSetup.earlier_result.total_return_pct.toFixed(2)}%
                  </div>
                </div>
                <div className="bg-[#121620] border border-slate-800 rounded-xl p-4">
                  <div className="text-xs text-slate-400">Earlier Buy &amp; Hold</div>
                  <div className="text-xl font-bold font-mono text-white mt-1">
                    {challengeSetup.earlier_result.benchmark_return_pct >= 0 ? "+" : ""}
                    {challengeSetup.earlier_result.benchmark_return_pct.toFixed(2)}%
                  </div>
                </div>
                <div className="bg-[#121620] border border-slate-800 rounded-xl p-4">
                  <div className="text-xs text-slate-400">Earlier Strategy Max DD</div>
                  <div className="text-xl font-bold font-mono text-red-400 mt-1">
                    -{challengeSetup.earlier_result.max_drawdown_pct.toFixed(2)}%
                  </div>
                </div>
                <div className="bg-[#121620] border border-slate-800 rounded-xl p-4">
                  <div className="text-xs text-slate-400">Earlier Buy &amp; Hold Max DD</div>
                  <div className="text-xl font-bold font-mono text-slate-300 mt-1">
                    -{challengeSetup.earlier_result.benchmark_max_drawdown_pct.toFixed(2)}%
                  </div>
                </div>
              </div>
              <EquityChartBlock
                res={challengeSetup.earlier_result}
                title="Earlier Period (Strategy Selection Window)"
                subtitle={`${challengeSetup.earlier_start} – ${challengeSetup.earlier_end}`}
              />
            </div>
          ) : (
            <div className="space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {[
                  ["Earlier Period (Selection)", challengeReveal.earlier_result],
                  ["Unseen Later Period (Locked)", challengeReveal.unseen_result],
                ].map(([label, res]) => (
                  <div key={label} className="bg-[#121620] border border-slate-800 rounded-xl p-5 space-y-3">
                    <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                      <h4 className="font-semibold text-white text-sm">{label}</h4>
                      <span className="text-xs font-mono text-slate-400">
                        {res.start_date} – {res.end_date}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                      <div>
                        <span className="text-slate-400 block">Strategy Return</span>
                        <strong className={`text-lg ${res.total_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {res.total_return_pct >= 0 ? "+" : ""}{res.total_return_pct.toFixed(2)}%
                        </strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Buy &amp; Hold Return</span>
                        <strong className="text-lg text-slate-200">
                          {res.benchmark_return_pct >= 0 ? "+" : ""}{res.benchmark_return_pct.toFixed(2)}%
                        </strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Strategy Max Drawdown</span>
                        <strong className="text-red-400">-{res.max_drawdown_pct.toFixed(2)}%</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Buy &amp; Hold Max Drawdown</span>
                        <strong className="text-slate-300">-{res.benchmark_max_drawdown_pct.toFixed(2)}%</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Closed Trades / Win Rate</span>
                        <strong className="text-white">{res.total_trades} / {res.win_rate_pct.toFixed(1)}%</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Final Capital</span>
                        <strong className="text-cyan-300">{formatMoney(res.final_capital, res.symbol)}</strong>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              <EquityChartBlock
                res={challengeReveal.unseen_result}
                title="Unseen Later Period Equity Curve vs Buy & Hold"
                subtitle={`${challengeReveal.unseen_start} – ${challengeReveal.unseen_end} · Strategy locked before reveal`}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default BacktestingView;
