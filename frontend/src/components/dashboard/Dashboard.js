import React, { useState, useEffect, useCallback, useRef } from "react";
import LiveTerminal from "../live/LiveTerminal";
import ReplayView from "../replay/ReplayView";
import Navbar from "../common/Navbar";
import StatCard from "./StatCard";
import CandleChart from "./CandleChart";
import PredictionForm from "./PredictionForm";
import SignalAlert from "./SignalAlert";
import PaperTradingView from "../trading/PaperTradingView";
import BacktestingView from "../backtesting/BacktestingView";
import AlertsView from "../alerts/AlertsView";
import ResearchView from "../research/ResearchView";
import PortfolioView from "../portfolio/PortfolioView";
import { formatMarketTime, formatMoney, getAssetMeta, quoteStatusLabel } from "../../utils/formatters";
import { toast } from "sonner";
import {
  DollarSign,
  Target,
  BarChart3,
  ShieldCheck,
  TrendingUp,
  TrendingDown,
  Info,
} from "lucide-react";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const Dashboard = () => {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [terminalMode, setTerminalMode] = useState("live");
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [symbols, setSymbols] = useState([]);
  const [result, setResult] = useState(null);
  const [selectedCandle, setSelectedCandle] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [liveRefresh, setLiveRefresh] = useState(0);

  const forecastRequest = useRef(0);
  const selectedSymbol = useRef(symbol);

  // Global Virtual Account State
  const [accountSummary, setAccountSummary] = useState(null);
  const [positions, setPositions] = useState([]);
  const [orders, setOrders] = useState([]);

  // Fetch Supported Symbols
  useEffect(() => {
    const fetchSymbols = async () => {
      try {
        const res = await fetch(`${API_BASE}/market/symbols`);
        if (res.ok) {
          const data = await res.json();
          setSymbols(data);
        }
      } catch (err) {
        console.error("Error fetching symbols:", err);
      }
    };
    fetchSymbols();
  }, []);

  // Fetch Paper Account Details
  const fetchAccountData = useCallback(async () => {
    try {
      const [accRes, posRes, ordRes] = await Promise.all([
        fetch(`${API_BASE}/paper/account`),
        fetch(`${API_BASE}/paper/positions`),
        fetch(`${API_BASE}/paper/orders`),
      ]);
      if (accRes.ok) setAccountSummary(await accRes.json());
      if (posRes.ok) setPositions(await posRes.json());
      if (ordRes.ok) setOrders(await ordRes.json());
    } catch (err) {
      console.error("Error fetching paper account:", err);
    }
  }, []);

  useEffect(() => {
    fetchAccountData();
  }, [fetchAccountData]);

  // Handle Predict Call
  const handlePredict = async (data, notify = true) => {
    const requestId = ++forecastRequest.current;
    setIsLoading(true);
    try {
      const payload = {
        as_of: data.as_of,
        open: Number(data.open),
        high: Number(data.high),
        low: Number(data.low),
        close: Number(data.close),
        volume: data.volume ? Number(data.volume) : null,
        symbol: data.symbol || symbol,
      };

      const response = await fetch(`${API_BASE}/predictions/predict`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        throw new Error("Prediction API call failed");
      }

      const prediction = await response.json();

      if (requestId !== forecastRequest.current) return;
      const targetSym = prediction.symbol || symbol;
      const finalResult = {
        symbol: targetSym,
        currency: prediction.currency || getAssetMeta(targetSym).currency,
        current: Number(payload.close),
        predicted: Number(prediction.predicted_price),
        predicted_price: Number(prediction.predicted_price),
        target_session: prediction.target_session,
        signal: prediction.signal,
        expected_change_percent: Number(prediction.expected_change_percent || 0),
        accuracy: prediction.directional_accuracy,
        sampleSize: prediction.validation_count,
        historySource: prediction.history_source,
        quote_status: prediction.quote_status,
        market_timestamp: prediction.market_timestamp,
        modelName: prediction.model_name,
        regime: prediction.regime,
        regime_reason: prediction.regime_reason,
        range_80: prediction.range_80,
        interpretation: prediction.interpretation,
        interpretation_rule: prediction.interpretation_rule,
        range_explanation: prediction.range_explanation,
        uncertainty_range: prediction.uncertainty_range,
        contributing_factors: prediction.contributing_factors,
      };

      setResult(finalResult);

      if (notify) toast(`Forecast: ${prediction.signal} Signal`, {
        description: `Target: ${formatMoney(finalResult.predicted, targetSym)} (${finalResult.expected_change_percent >= 0 ? "+" : ""}${finalResult.expected_change_percent.toFixed(2)}%)`,
      });
    } catch (error) {
      console.error(error);
      if (requestId !== forecastRequest.current) return;
      toast.error("Prediction failed: Backend service unreachable");
    } finally {
      if (requestId === forecastRequest.current) setIsLoading(false);
    }
  };

  // Trigger quick prediction from the latest candle
  const triggerQuickPredict = useCallback(async () => {
    try {
      const res = await fetch(
        `${API_BASE}/market/candles?symbol=${symbol}&interval=1d&range=1mo`
      );
      if (res.ok) {
        const data = await res.json();
        if (data.summary?.close > 0 && selectedSymbol.current === symbol) {
          await handlePredict({
            as_of: data.summary.time,
            open: data.summary.open,
            high: data.summary.high,
            low: data.summary.low,
            close: data.summary.close,
            volume: data.summary.volume,
            symbol,
          }, false);
        }
      }
    } catch (err) {
      console.error(err);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol]);

  // When symbol changes, auto-trigger a forecast for the new asset
  useEffect(() => {
    if (terminalMode === "history" && activeTab === "dashboard") triggerQuickPredict();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, terminalMode, activeTab]);

  const selectSymbol = (next) => {
    if (next === selectedSymbol.current) return;
    selectedSymbol.current = next;
    ++forecastRequest.current;
    setIsLoading(false);
    setSelectedCandle(null);
    setResult(null);
    setSymbol(next);
  };

  // When user clicks a candle on the chart
  const handleCandleSelect = (candle) => {
    setSelectedCandle(candle);
    toast.info(`Selected Candle: ${formatMoney(candle.close, symbol)} close`, {
      description: "Loaded into scenario parameters.",
    });
  };

  // Global Refresh Handler
  const handleGlobalRefresh = async () => {
    setIsRefreshing(true);
    if (activeTab === "dashboard" && terminalMode === "live") setLiveRefresh(n => n + 1);
    await Promise.all([fetchAccountData(), terminalMode === "history" ? triggerQuickPredict() : Promise.resolve()]);
    setIsRefreshing(false);
    toast.success("Market & Account Data Refreshed");
  };

  return (
    <div className="min-h-screen bg-[#0b0e14] text-slate-100 antialiased selection:bg-emerald-500 selection:text-black">
      {/* Top Professional Navigation Bar */}
      <Navbar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        accountSummary={accountSummary}
        onRefresh={handleGlobalRefresh}
        isRefreshing={isRefreshing}
      />

      <main className="max-w-[1600px] mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* VIEW 1: TERMINAL / DASHBOARD */}
        {activeTab === "dashboard" && (
          <div className="space-y-6 animate-fadeIn">
            {/* Quick Symbol Switcher Pill Bar */}
            <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
              <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider whitespace-nowrap mr-1">
                Markets:
              </span>
              {symbols.map((s) => (
                <button
                  key={s.symbol}
                  onClick={() => selectSymbol(s.symbol)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-all border ${
                    symbol === s.symbol
                      ? "bg-slate-800 text-white border-emerald-500/80 shadow-md shadow-emerald-500/10"
                      : "bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700"
                  }`}
                >
                  <span>{s.icon}</span>
                  <span>{s.symbol}</span>
                  <span className="text-[10px] text-slate-500 hidden sm:inline">
                    ({s.category})
                  </span>
                </button>
              ))}
            </div>

            <div className="flex gap-2">
              {[["live", "Live market"], ["history", "History & scenarios"]].map(([id, label]) =>
                <button key={id} aria-pressed={terminalMode === id} onClick={() => setTerminalMode(id)}
                  className={"rounded-lg px-4 py-2 text-sm font-semibold " + (terminalMode === id ? "bg-emerald-400 text-slate-950" : "bg-slate-800 text-slate-200")}>{label}</button>)}
            </div>
            {terminalMode === "live" ? <LiveTerminal key={symbol + liveRefresh} symbol={symbol} apiBase={API_BASE} /> : <>
            {/* Key KPI Metric Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <StatCard
                title={`Latest ${symbol} Close`}
                value={result ? result.current : "--"}
                symbol={symbol}
                subtitle={
                  result
                    ? `${result.currency} · ${quoteStatusLabel(result.quote_status)} (${result.historySource}) · ${formatMarketTime(result.market_timestamp, symbol)}`
                    : `${getAssetMeta(symbol).currency} · Awaiting history`
                }
                icon={<DollarSign className="w-5 h-5 text-emerald-400" />}
              />

              <StatCard
                title={result?.target_session ? `Predicted Close (${result.target_session})` : "Predicted Next Close"}
                value={result ? result.predicted : "--"}
                symbol={symbol}
                change={result ? result.expected_change_percent : null}
                subtitle={
                  result?.range_80
                    ? result.range_80.calibrated && result.range_80.low != null
                      ? `80% range: ${formatMoney(result.range_80.low, symbol)} – ${formatMoney(result.range_80.high, symbol)}`
                      : result.range_80.note
                    : "Awaiting calibration"
                }
                icon={<Target className="w-5 h-5 text-teal-400" />}
              />

              <StatCard
                title="Rule Signal"
                value={result ? result.signal : "--"}
                signal={result?.signal}
                subtitle="Based on ±0.8% predicted move"
                icon={<BarChart3 className="w-5 h-5 text-purple-400" />}
              />

              <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col justify-between">
                <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
                  <span>Directional hit rate (holdout) &amp; condition</span>
                  <ShieldCheck className="w-4 h-4 text-emerald-400" />
                </div>
                <div className="flex items-baseline gap-2 mt-2 flex-wrap">
                  <span className="text-2xl font-bold font-mono text-white">
                    {result?.accuracy != null ? `${result.accuracy}%` : "—"}
                  </span>
                  <span className="text-xs text-cyan-300 font-medium">
                    {result?.regime || "—"}
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-2">
                  {result
                    ? result.sampleSize > 0
                      ? `Direction hit rate over ${result.sampleSize} out-of-sample sessions (separate from 80% range coverage)`
                      : `No holdout score (${result.modelName})`
                    : "Awaiting forecast"}
                </p>
              </div>
            </div>

            {result?.interpretation && (
              <div className="bg-[#121620] border border-slate-800 rounded-xl p-4 shadow-lg space-y-1.5">
                <div className="text-sm text-slate-100 font-medium">{result.interpretation}</div>
                <div className="text-xs text-slate-400">
                  {result.range_explanation} {result.interpretation_rule}
                </div>
              </div>
            )}

            {/* Interactive Candlestick Chart */}
            <div>
              <CandleChart
                key={symbol}
                symbol={symbol}
                symbols={symbols}
                onSymbolChange={selectSymbol}
                prediction={result}
                onCandleSelect={handleCandleSelect}
                onTriggerPredict={triggerQuickPredict}
                isPredicting={isLoading}
              />
            </div>

            {/* Signal Alert Banner */}
            {result && <SignalAlert signal={result.signal} />}

            {/* Bottom Row: Prediction Scenario Form & Signal Intelligence Rules */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-1">
                <PredictionForm
                  key={symbol}
                  modelName={result?.modelName}
                  onPredict={handlePredict}
                  isLoading={isLoading}
                  selectedCandle={selectedCandle}
                  symbol={symbol}
                />
              </div>

              <div className="lg:col-span-2 bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
                    <h3 className="text-base font-semibold text-white flex items-center gap-2">
                      <Info className="w-4 h-4 text-emerald-400" />
                      Quantitative Signal & Walk-Forward Rules
                    </h3>
                    <span className="text-xs text-slate-400 font-mono">
                      QuantX Alpha Core
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
                    <div className="p-3.5 rounded-lg bg-slate-900/80 border border-slate-800">
                      <div className="flex items-center gap-2 text-emerald-400 text-xs font-semibold mb-1">
                        <TrendingUp className="w-4 h-4" />
                        BUY Signal Rule
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">
                        Forecasted target exceeds close by{" "}
                        <span className="text-emerald-400 font-mono font-medium">+0.8%</span>{" "}
                        confirmed by positive momentum and lower wick rejection.
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-900/80 border border-slate-800">
                      <div className="flex items-center gap-2 text-red-400 text-xs font-semibold mb-1">
                        <TrendingDown className="w-4 h-4" />
                        SELL Signal Rule
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">
                        Forecasted target drops below close by{" "}
                        <span className="text-red-400 font-mono font-medium">-0.8%</span>{" "}
                        signaling impending downward pressure.
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-900/80 border border-slate-800">
                      <div className="flex items-center gap-2 text-yellow-400 text-xs font-semibold mb-1">
                        <BarChart3 className="w-4 h-4" />
                        HOLD Consolidation
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">
                        Anticipated variance within{" "}
                        <span className="text-yellow-400 font-mono font-medium">±0.8%</span>{" "}
                        indicating sideways market consolidation.
                      </p>
                    </div>
                  </div>

                  {/* Active Features */}
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Active Walk-Forward Input Features
                    </h4>
                    <div className="flex flex-wrap gap-2 text-xs">
                      <span className="px-2.5 py-1 rounded bg-slate-800/90 text-slate-300 border border-slate-700/60 font-mono">
                        Lagged Returns (1d, 5d)
                      </span>
                      <span className="px-2.5 py-1 rounded bg-slate-800/90 text-slate-300 border border-slate-700/60 font-mono">
                        Intraday Volatility: (H - L) / C
                      </span>
                      <span className="px-2.5 py-1 rounded bg-slate-800/90 text-slate-300 border border-slate-700/60 font-mono">
                        Moving Average Ratios (5d, 10d)
                      </span>
                      <span className="px-2.5 py-1 rounded bg-slate-800/90 text-slate-300 border border-slate-700/60 font-mono">
                        Wick Asymmetry (Shadow Pressure)
                      </span>
                    </div>
                  </div>
                </div>

                <div className="mt-6 pt-4 border-t border-slate-800 flex flex-wrap items-center justify-between text-xs text-slate-500">
                  <span>Historical snapshots · {result?.historySource || "Awaiting source"}</span>
                  <span>Execution: Simulated In-Memory & SQLite</span>
                </div>
              </div>
            </div>
            </>}
          </div>
        )}

        {activeTab === "replay" && <ReplayView apiBase={API_BASE} />}

        {/* VIEW 2: PAPER TRADING TERMINAL */}
        {activeTab === "paper" && (
          <div className="animate-fadeIn">
            <PaperTradingView
              symbol={symbol}
              symbols={symbols}
              accountSummary={accountSummary}
              positions={positions}
              orders={orders}
              onRefreshData={fetchAccountData}
            />
          </div>
        )}

        {/* VIEW 3: HISTORICAL STRATEGY BACKTESTING */}
        {activeTab === "backtest" && (
          <div className="animate-fadeIn">
            <BacktestingView symbol={symbol} symbols={symbols} />
          </div>
        )}

        {/* VIEW 4: SIGNALS & TARGET ALERTS */}
        {activeTab === "signals" && (
          <div className="animate-fadeIn">
            <AlertsView symbol={symbol} symbols={symbols} />
          </div>
        )}

        {/* VIEW 5: PORTFOLIO ANALYTICS */}
        {activeTab === "portfolio" && (
          <div className="animate-fadeIn">
            <PortfolioView accountSummary={accountSummary} />
          </div>
        )}

        {/* VIEW 6: AI RESEARCH ASSISTANT */}
        {activeTab === "research" && (
          <div className="animate-fadeIn">
            <ResearchView symbol={symbol} symbols={symbols} />
          </div>
        )}

        {/* Unified Application Footer */}
        <footer className="pt-8 pb-4 text-center text-xs text-slate-500 border-t border-slate-900 space-y-1">
          <p>
            QUANTX AI • Educational Market Forecasting, Replay &amp; Paper Trading Platform
          </p>
          <p className="text-slate-600 text-[11px]">
            Educational simulation terminal. All orders and portfolios are virtual. Not financial advice.
          </p>
        </footer>
      </main>
    </div>
  );
};

export default Dashboard;
