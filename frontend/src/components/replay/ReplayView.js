import { useEffect, useState } from "react";
import { ArrowRight, LockKeyhole } from "lucide-react";
import ScorecardPanel from "../common/ScorecardPanel";
import ReplayChart from "./ReplayChart";

const STORAGE = "quantx.replay.round";
const money = (value) => "$" + value.toFixed(2);
const dateLabel = (date) => new Date(date + "T12:00:00Z").toLocaleDateString("en-US",
  { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const panel = "rounded-xl bg-[#111824] border border-slate-700/70 p-5 sm:p-6";
const action = "rounded-lg bg-emerald-400 px-4 py-2.5 font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-50";
const field = "rounded-lg border border-slate-600 bg-slate-950 px-3 py-2 text-slate-100";

function remember(value) {
  try {
    if (value) localStorage.setItem(STORAGE, value);
    else localStorage.removeItem(STORAGE);
  } catch { /* A round still works in memory when storage is disabled. */ }
}

async function request(base, path, body, signal) {
  const response = await fetch(base + "/replay/" + path, {
    signal, ...(body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }),
  });
  if (!response.ok) {
    const error = new Error("Could not reach the replay. Check the backend and try again.");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export default function ReplayView({ apiBase }) {
  const [card, setCard] = useState(null);
  const [round, setRound] = useState(null);
  const [origin, setOrigin] = useState("");
  const [guess, setGuess] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      setBusy(true);
      setError("");
      try {
        setCard(await request(apiBase, "scorecard", undefined, abort.signal));
        let saved;
        try { saved = localStorage.getItem(STORAGE); } catch { /* optional storage */ }
        if (saved) {
          try { setRound(await request(apiBase, "rounds/" + saved, undefined, abort.signal)); }
          catch (e) {
            if (e.status !== 404 && e.status !== 410) throw e;
            remember(null);
            setRound(null);
          }
        }
      } catch (e) { if (!abort.signal.aborted) setError(e.message); }
      finally { if (!abort.signal.aborted) setBusy(false); }
    }
    load();
    return () => abort.abort();
  }, [apiBase, retry]);

  async function start(selected) {
    setBusy(true);
    setError("");
    try {
      const next = await request(apiBase, "rounds", { origin: selected || null });
      remember(next.id);
      setRound(next);
      setGuess("");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function reveal(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      setRound(await request(apiBase, "rounds/" + round.id + "/guess", { price: guess }));
    } catch (e) {
      if (e.status === 409) setRetry(n => n + 1);
      else setError(e.message);
    } finally { setBusy(false); }
  }

  const result = round?.result;
  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <header className="space-y-2">
        <p className="text-emerald-300 text-xs font-mono uppercase tracking-widest">AAPL / Historical daily replay</p>
        <h1 className="text-3xl sm:text-4xl font-bold text-white">Can you beat QuantX?</h1>
        <p className="text-slate-300">Read the chart, call the next close, then reveal the model’s forecast, 80% range, and how both performed.</p>
      </header>
      {error && <div role="alert" className="text-rose-300">{error} <button className="underline" onClick={() => setRetry(n => n + 1)}>Retry connection</button></div>}
      {!card && busy && <p role="status">Loading the AAPL replay…</p>}
      {card && <>
        <div className={panel + " flex flex-wrap items-end gap-3"}>
          <label className="flex flex-col gap-1 text-sm text-slate-300" htmlFor="replay-date">Last visible session
            <select id="replay-date" className={field} value={origin} onChange={e => setOrigin(e.target.value)}>
              <option value="">Surprise me</option>
              {card.origins.map(d => (
                <option key={d} value={d}>
                  {dateLabel(d)}{card.origin_regimes?.[d] ? ` · ${card.origin_regimes[d]}` : ""}
                </option>
              ))}
            </select>
          </label>
          <button className={action} disabled={busy} onClick={() => start(origin)}>
            {round ? "Start another round" : "Start replay"} <ArrowRight size={16} className="inline" />
          </button>
          <p className="text-xs text-slate-400 sm:ml-auto">Historical replay · Apple Inc. · USD (separate from live)</p>
        </div>

        {round && <div className="grid gap-4 lg:grid-cols-3">
          <section className={panel + " lg:col-span-2 min-w-0"}>
            <div className="flex flex-wrap justify-between items-start gap-3 mb-4">
              <div>
                <h2 className="text-xl font-bold">AAPL candlesticks</h2>
                <p className="text-sm text-slate-400">
                  Origin {dateLabel(round.origin)} · Target {dateLabel(round.target)} ·{" "}
                  <span className="text-cyan-300 font-medium">{round.regime}</span>
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-400">Previous close</div>
                <strong className="font-mono">{money(round.candles[round.candles.length - 1].close)}</strong>
              </div>
            </div>
            <ReplayChart round={round} />
          </section>
          <section className={panel} aria-live="polite">
            {result ? <>
              <p className="text-xs text-slate-400">Next close · {dateLabel(result.candle.time)}</p>
              <div className="mt-1 text-3xl font-mono text-white">{money(result.candle.close)}</div>
              <h2 className="mt-4 mb-3 font-semibold text-emerald-300">{result.winners.length > 1 ? "Tied: " : "Closest: "}{result.winners.join(" & ")}</h2>
              <table className="w-full text-sm text-left"><thead className="text-slate-400">
                <tr><th>Entry</th><th className="text-right">Price</th><th className="text-right">Miss</th></tr></thead>
                <tbody>{result.scores.map(s => <tr key={s.name} className="border-t border-slate-700">
                  <th scope="row" className="py-2">{s.name}</th><td className="text-right font-mono">{money(s.price)}</td>
                  <td className="text-right font-mono">{money(s.error)}</td></tr>)}</tbody>
              </table>
              {result.quantx_range && (
                <div className="mt-4 rounded-lg border border-slate-700 bg-slate-900/70 p-3 text-xs space-y-1">
                  <div className="text-slate-400">QuantX 80% prediction range</div>
                  <div className="font-mono text-sm text-cyan-300">
                    {money(result.quantx_range.low)} – {money(result.quantx_range.high)}
                  </div>
                  <div className={result.quantx_range.inside ? "text-emerald-300" : "text-amber-300"}>
                    {result.quantx_range.inside ? "Actual close landed inside this range." : "Actual close landed outside this range."}
                  </div>
                </div>
              )}
            </> : <form onSubmit={reveal} className="space-y-4">
              <LockKeyhole className="text-emerald-300" size={21} />
              <h2 className="text-xl font-bold">Your forecast</h2>
              <p className="text-sm text-slate-300">
                QuantX’s predicted close and 80% range are withheld until you lock your guess for {dateLabel(round.target)}.
              </p>
              <label className="flex flex-col gap-2 text-sm" htmlFor="replay-guess">Your closing price (USD)
                <input id="replay-guess" type="number" inputMode="decimal" required min="0.01" max="10000000" step="0.01"
                  placeholder="0.00" value={guess} onChange={e => setGuess(e.target.value)} className={field} /></label>
              <button className={action + " w-full"} disabled={busy}>Lock guess &amp; reveal</button>
            </form>}
          </section>
        </div>}

        <ScorecardPanel
          title="Historical replay scorecard"
          subtitle={`${card.sessions} AAPL next-session closes · ${dateLabel(card.first_target)} – ${dateLabel(card.last_target)}`}
          groups={card.groups}
          regimeRule={card.regime_rule}
          symbol="AAPL"
          busy={busy}
          inspectLabel="Replay largest miss"
          onInspectOrigin={(selectedOrigin) => {
            setOrigin(selectedOrigin);
            start(selectedOrigin);
          }}
          footerNote={`${card.model} · bundled AAPL snapshot (USD)`}
        />
      </>}
    </div>
  );
}
