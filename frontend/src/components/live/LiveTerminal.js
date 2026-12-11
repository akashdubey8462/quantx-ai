import { useEffect, useRef, useState } from "react";
import { CandlestickSeries, ColorType, createChart } from "lightweight-charts";
import ScorecardPanel from "../common/ScorecardPanel";
import { formatMarketTime, formatMoney, formatNumber, getAssetMeta } from "../../utils/formatters";

const FEED_BADGE = {
  live: { text: "Live", tone: "text-emerald-300" },
  delayed: { text: "Delayed", tone: "text-amber-300" },
  historical: { text: "Historical", tone: "text-sky-300" },
  setup: { text: "Credentials required", tone: "text-amber-300" },
  offline: { text: "Offline", tone: "text-rose-300" },
  connecting: { text: "Connecting", tone: "text-slate-300" },
};

export default function LiveTerminal({ symbol, apiBase }) {
  const container = useRef(null);
  const [quote, setQuote] = useState(null);
  const [status, setStatus] = useState({ state: "connecting", message: "Connecting to feed" });
  const [historyMeta, setHistoryMeta] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [ledger, setLedger] = useState(null);
  const [ledgerError, setLedgerError] = useState(false);
  const [inspectedOrigin, setInspectedOrigin] = useState(null);

  const meta = getAssetMeta(symbol);
  const provider = meta.isCrypto
    ? "Binance Spot"
    : meta.isIndia
    ? "Yahoo Finance (NSE)"
    : "Alpaca IEX";
  const base = apiBase + "/live/" + symbol;

  useEffect(() => {
    setInspectedOrigin(null);
  }, [symbol]);

  useEffect(() => {
    let disposed = false;
    let socket;
    let reconnect;
    let delay = 1000;
    let lastBarEvent = 0;
    let lastQuoteEvent = 0;
    let loadingHistory = false;
    let streamGeneration = 0;
    let feedState = "connecting";
    const abort = new AbortController();
    const points = new Map();
    const chart = createChart(container.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#101824" }, textColor: "#9dabbe" },
      grid: { vertLines: { visible: false }, horzLines: { color: "#243044" } },
      timeScale: { timeVisible: true, secondsVisible: false, borderVisible: false },
      rightPriceScale: { borderVisible: false },
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#44d6b2",
      downColor: "#f8808b",
      wickUpColor: "#44d6b2",
      wickDownColor: "#f8808b",
      borderVisible: false,
    });
    let latestBar = 0;

    function redraw() {
      const rows = [...points.values()].sort((a, b) => a.time - b.time);
      for (const row of rows.slice(0, -240)) points.delete(row.time);
      series.setData(rows.slice(-240));
      latestBar = rows.length ? rows[rows.length - 1].time : 0;
    }

    function price(value, time, kind) {
      if (time < lastQuoteEvent) return;
      lastQuoteEvent = time;
      setQuote({ value, time, kind });
    }

    async function history() {
      if (loadingHistory || feedState === "setup") return;
      loadingHistory = true;
      const generation = streamGeneration;
      try {
        const r = await fetch(base + "/history", { signal: abort.signal });
        if (!r.ok) return;
        const payload = await r.json();
        const bars = payload.bars;
        if (disposed || generation !== streamGeneration) return;
        setHistoryMeta(payload);
        if (!bars?.length) return;
        for (const row of bars) {
          if (!points.has(row.time) || row.time > lastBarEvent) points.set(row.time, row);
        }
        redraw();
        const last = bars[bars.length - 1];
        if (!lastQuoteEvent || last.time > lastQuoteEvent) price(last.close, last.time, "snapshot");
      } catch {
        /* A stream can run while history is unavailable. */
      } finally {
        loadingHistory = false;
      }
    }

    function connect() {
      socket = new WebSocket(base.replace(/^http/, "ws") + "/stream");
      socket.onmessage = ({ data }) => {
        if (disposed) return;
        const e = JSON.parse(data);
        if (e.type === "status") {
          const before = feedState;
          feedState = e.state;
          setStatus(e);
          if ((e.state === "connected" || e.state === "delayed" || e.state === "historical") && before !== e.state) {
            delay = 1000;
            history();
          }
        } else if (e.type === "price") {
          price(e.price, e.time, "stream");
        } else if (e.type === "bar") {
          const row = e.candle;
          points.set(row.time, row);
          lastBarEvent = Math.max(lastBarEvent, row.time);
          if (row.time < latestBar || points.size > 240) redraw();
          else {
            series.update(row);
            latestBar = row.time;
          }
          if (!meta.isCrypto && e.time > lastQuoteEvent) price(row.close, e.time - 0.001, "stream");
        }
      };
      socket.onclose = () => {
        if (disposed) return;
        streamGeneration++;
        feedState = "offline";
        setStatus({ state: "offline", message: "Terminal disconnected · reconnecting" });
        reconnect = setTimeout(connect, delay);
        delay = Math.min(30000, delay * 2);
      };
      socket.onerror = () => socket.close();
    }

    connect();
    history();
    const refresh = setInterval(() => {
      if (meta.isIndia || !lastBarEvent || Date.now() / 1000 - lastBarEvent > 120 || feedState !== "connected") {
        history();
      }
    }, 30000);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      disposed = true;
      abort.abort();
      clearTimeout(reconnect);
      clearInterval(refresh);
      clearInterval(tick);
      socket.onclose = null;
      socket.onerror = null;
      socket.close();
      chart.remove();
    };
  }, [base, meta.isCrypto, meta.isIndia]);

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const r = await fetch(base + "/forecasts", { signal: abort.signal });
        if (!r.ok) throw new Error();
        const data = await r.json();
        if (!abort.signal.aborted) {
          setLedger(data);
          setLedgerError(false);
        }
      } catch {
        if (!abort.signal.aborted) setLedgerError(true);
      }
    }
    load();
    const timer = setInterval(load, 30000);
    return () => {
      abort.abort();
      clearInterval(timer);
    };
  }, [base]);

  const age = quote ? now / 1000 - quote.time : Infinity;
  const isWsLive = status.state === "connected" && quote?.kind === "stream" && age >= -10 && age < 90;

  let badgeKey = "connecting";
  let statusMessage = status.message;
  if (meta.isIndia) {
    const mode = historyMeta?.feed_mode || ledger?.feed_mode || (status.state === "delayed" ? "delayed" : "historical");
    badgeKey = status.state === "offline" ? "offline" : mode;
    statusMessage =
      badgeKey === "delayed"
        ? "Delayed · Yahoo Finance NSE 1m snapshots"
        : badgeKey === "historical"
        ? "Historical · Latest closed NSE session"
        : status.message;
  } else if (status.state === "setup") {
    badgeKey = "setup";
  } else if (status.state === "offline") {
    badgeKey = "offline";
  } else if (isWsLive) {
    badgeKey = "live";
    statusMessage = "Live · Real-time WebSocket stream";
  } else if (status.state === "connected" && quote) {
    badgeKey = quote.kind === "snapshot" && age < 90 ? "delayed" : "historical";
    statusMessage =
      badgeKey === "delayed"
        ? "Delayed · REST snapshot"
        : meta.isCrypto
        ? "Awaiting fresh WebSocket tick"
        : "Historical · US market closed or quiet on IEX";
  }

  const badge = FEED_BADGE[badgeKey] || FEED_BADGE.connecting;
  const inspectedRow = inspectedOrigin && ledger?.rows?.find((r) => String(r.origin) === String(inspectedOrigin));
  const setupNote = historyMeta?.setup_note || ledger?.setup_note;

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-700 bg-[#101824] p-4 sm:p-6">
        <div className="flex flex-wrap justify-between items-start gap-4 mb-4">
          <div>
            <h2 className="text-xl font-bold">{symbol} · 1-minute candles</h2>
            <span className="text-sm text-slate-400">
              {provider} · Currency: {meta.currency} · Market timezone: {meta.tzLabel}
            </span>
          </div>
          <div className="text-right">
            <strong className="text-3xl font-mono">
              {quote?.value != null ? formatMoney(quote.value, symbol, meta.isCrypto ? 4 : 2) : "—"}
            </strong>
            <span className="ml-2 text-sm text-slate-400">{meta.currency}</span>
            <div role="status" className={`${badge.tone} text-sm font-medium`}>
              <span className="inline-block px-2 py-0.5 mr-2 rounded bg-slate-900 border border-slate-700 text-xs uppercase">
                {badge.text}
              </span>
              {statusMessage}
            </div>
          </div>
        </div>
        <div ref={container} role="img" aria-label={symbol + " streaming candlestick chart"} className="h-72 sm:h-96" />
        <div className="mt-3 flex flex-wrap justify-between gap-2 text-xs text-slate-400">
          <span>Last price update: {quote ? formatMarketTime(quote.time, symbol) : "—"}</span>
          {setupNote && <span>{setupNote}</span>}
        </div>
      </section>

      <section className="rounded-xl border border-slate-700 bg-[#101824] p-4 sm:p-6 space-y-4">
        <div>
          <h2 className="text-xl font-bold">Daily forecast log · Recorded in advance ({symbol})</h2>
          <p className="text-sm text-slate-400 mt-1">
            Forecasts, 80% ranges, model version, source, and previous-close baselines are locked after the{" "}
            {meta.isCrypto ? "UTC daily" : meta.isIndia ? "NSE/BSE (15:30 IST)" : "regular US trading session"} close
            before the target session closes (kept separate from historical replay). Prices in {meta.currency}.
          </p>
          {ledger?.coverage?.text && (
            <p className="text-sm text-cyan-300 mt-2 font-medium">{ledger.coverage.text}</p>
          )}
          {ledger?.scorecard?.groups?.All && ledger.scorecard.groups.All.sessions > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3 text-xs font-mono bg-slate-900/70 border border-slate-800 rounded-lg p-3">
              <div>
                <span className="text-slate-400 block">Scored samples</span>
                <strong className="text-white text-sm">{ledger.scorecard.groups.All.sessions}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">QuantX avg error</span>
                <strong className="text-white text-sm">{formatMoney(ledger.scorecard.groups.All.model_mae, symbol, 4)}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">Baseline avg error</span>
                <strong className="text-white text-sm">{formatMoney(ledger.scorecard.groups.All.baseline_mae, symbol, 4)}</strong>
              </div>
              <div>
                <span className="text-slate-400 block">Model closer</span>
                <strong className="text-emerald-300 text-sm">
                  {ledger.scorecard.groups.All.wins} / {ledger.scorecard.groups.All.sessions}
                </strong>
              </div>
            </div>
          )}
        </div>

        {ledgerError && <p role="status" className="text-amber-300">Forecast log unavailable · retrying</p>}

        {inspectedRow && (
          <div className="rounded-lg border border-amber-400/50 bg-amber-500/10 p-4 text-sm space-y-1">
            <div className="flex items-center justify-between">
              <strong className="text-amber-200">
                Inspected miss · Origin {inspectedRow.origin} → Target {inspectedRow.target} ({inspectedRow.regime || "Sideways"})
              </strong>
              <button type="button" onClick={() => setInspectedOrigin(null)} className="text-xs underline text-slate-300">
                Dismiss
              </button>
            </div>
            <p className="text-slate-200 font-mono text-xs">
              Forecast: {formatMoney(inspectedRow.predicted, symbol)} · 80% Range:{" "}
              {inspectedRow.range_low != null
                ? `${formatMoney(inspectedRow.range_low, symbol)} – ${formatMoney(inspectedRow.range_high, symbol)}`
                : "Calibrating"}{" "}
              · Previous close: {formatMoney(inspectedRow.baseline, symbol)} · Actual close:{" "}
              {formatMoney(inspectedRow.actual, symbol)} · Model miss: {formatMoney(inspectedRow.model_error, symbol)}
            </p>
          </div>
        )}

        {ledger?.rows.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left whitespace-nowrap">
              <thead className="text-slate-400">
                <tr>
                  {[
                    `Locked (${meta.tzLabel})`,
                    "Target session",
                    "Condition",
                    "Forecast",
                    "80% range",
                    "Previous close",
                    "Actual close",
                    "In range",
                    "Model miss",
                    "Baseline miss",
                  ].map((h) => (
                    <th key={h} className="pr-4 py-2">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ledger.rows.map((r) => {
                  const isHighlighted = inspectedOrigin && String(r.origin) === String(inspectedOrigin);
                  return (
                    <tr
                      key={r.origin}
                      className={`border-t border-slate-700 ${isHighlighted ? "bg-amber-500/15" : ""}`}
                    >
                      <td className="py-2 pr-4" title={r.model}>{formatMarketTime(r.locked_at, symbol)}</td>
                      <td className="pr-4">{r.target}</td>
                      <td className="pr-4 text-cyan-300">{r.regime || "—"}</td>
                      <td className="pr-4 font-mono">{formatMoney(r.predicted, symbol)}</td>
                      <td className="pr-4 font-mono text-slate-300">
                        {r.range_low != null && r.range_high != null
                          ? `${formatNumber(r.range_low, symbol)} – ${formatNumber(r.range_high, symbol)}`
                          : "Calibrating"}
                      </td>
                      <td className="pr-4 font-mono">{formatMoney(r.baseline, symbol)}</td>
                      <td className="pr-4 font-mono">{r.actual == null ? "Pending" : formatMoney(r.actual, symbol)}</td>
                      <td className="pr-4">
                        {r.in_range == null ? "—" : r.in_range ? "Yes" : "No"}
                      </td>
                      <td className="pr-4 font-mono">{r.model_error == null ? "—" : formatMoney(r.model_error, symbol, 4)}</td>
                      <td className="pr-4 font-mono">{r.baseline_error == null ? "—" : formatMoney(r.baseline_error, symbol, 4)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          ledger && (
            <p className="text-slate-300">
              {ledger.empty_reason || `No live forecast locked yet for ${symbol}.`}
            </p>
          )
        )}

        {ledger?.next_check && (
          <p className="text-xs text-slate-400">
            Next scheduled close check · {formatMarketTime(ledger.next_check, symbol)}
          </p>
        )}
      </section>

      {ledger?.scorecard?.groups && (
        <ScorecardPanel
          title={`Live scorecard · ${symbol}`}
          subtitle={`Live forward forecasts only (separate from historical replay) · Evaluated in ${meta.currency}`}
          groups={ledger.scorecard.groups}
          regimeRule={ledger.scorecard.regime_rule}
          symbol={symbol}
          inspectLabel="Inspect largest miss"
          onInspectOrigin={(originDate) => setInspectedOrigin(originDate)}
          footerNote={`${provider} · ${meta.currency}`}
        />
      )}
    </div>
  );
}
