import React, { useState, useEffect } from "react";
import { PieChart } from "lucide-react";

const API_BASE = "http://127.0.0.1:8000/api/v1";

const PortfolioView = () => {
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchAnalytics = async () => {
    try {
      const res = await fetch(`${API_BASE}/portfolio/analytics`);
      if (res.ok) {
        const data = await res.json();
        setAnalytics(data);
      }
    } catch (err) {
      console.error("Portfolio analytics fetch error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAnalytics();
  }, []);

  if (loading || !analytics) {
    return (
      <div className="py-20 text-center text-slate-500 font-mono text-xs">
        Loading Portfolio Analytics...
      </div>
    );
  }

  const closedCount = analytics.closed_trades_count ?? 0;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="text-xs text-slate-400 font-medium">Total Portfolio Value (USD)</div>
          <div className="text-2xl font-bold font-mono text-white mt-1">
            ${analytics.total_portfolio_value.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-[11px] text-slate-500 font-mono mt-1">
            Cash + Open Position Equity
          </div>
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="text-xs text-slate-400 font-medium">Total Net Profit / Loss</div>
          <div
            className={`text-2xl font-bold font-mono mt-1 ${
              analytics.total_profit_loss >= 0 ? "text-emerald-400" : "text-red-400"
            }`}
          >
            {analytics.total_profit_loss >= 0 ? "+" : ""}$
            {analytics.total_profit_loss.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-[11px] font-mono mt-1 text-slate-400">
            Return: {analytics.total_return_pct >= 0 ? "+" : ""}{analytics.total_return_pct.toFixed(2)}%
          </div>
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="text-xs text-slate-400 font-medium">Closed-Trade Win Rate (Net of Fees)</div>
          {closedCount === 0 || analytics.win_rate == null ? (
            <>
              <div className="text-2xl font-bold font-mono text-slate-300 mt-1">— · 0 closed trades</div>
              <div className="text-[11px] text-slate-500 font-mono mt-1">
                {analytics.open_positions_count} open position(s) · {analytics.total_trades_count} total execution(s)
              </div>
            </>
          ) : (
            <>
              <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">
                {analytics.win_rate.toFixed(1)}%
              </div>
              <div className="text-[11px] text-slate-400 font-mono mt-1">
                {analytics.winning_trades_count} Wins / {closedCount} Closed Trades
              </div>
            </>
          )}
        </div>

        <div className="bg-[#121620] border border-slate-800 rounded-xl p-5 shadow-lg">
          <div className="text-xs text-slate-400 font-medium">Available Cash Reserves (USD)</div>
          <div className="text-2xl font-bold font-mono text-white mt-1">
            ${analytics.cash_balance.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-[11px] text-slate-500 font-mono mt-1">
            Unallocated Virtual Capital
          </div>
        </div>
      </div>

      <div className="bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl">
        <h3 className="text-base font-semibold text-white mb-4 flex items-center gap-2">
          <PieChart className="w-4 h-4 text-emerald-400" />
          Capital Allocation (USD Account Basis)
        </h3>

        <div className="space-y-4">
          {analytics.allocations.map((alloc) => (
            <div key={alloc.symbol} className="space-y-1.5 font-mono text-xs">
              <div className="flex justify-between items-center text-slate-300">
                <span className="font-semibold text-white">{alloc.symbol}</span>
                <span className="text-slate-400">
                  ${alloc.value.toLocaleString("en-US", { minimumFractionDigits: 2 })} ({alloc.percentage}%)
                </span>
              </div>
              <div className="w-full bg-slate-900 rounded-full h-2 overflow-hidden border border-slate-800">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    alloc.symbol === "USD_CASH"
                      ? "bg-slate-500"
                      : "bg-gradient-to-r from-emerald-500 to-teal-400"
                  }`}
                  style={{ width: `${Math.min(100, alloc.percentage)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default PortfolioView;
