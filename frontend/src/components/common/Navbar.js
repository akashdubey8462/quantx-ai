import React from "react";
import {
  TrendingUp,
  LayoutDashboard,
  Crosshair,
  Coins,
  History,
  Bot,
  PieChart,
  Bell,
  RefreshCw,
  Wallet,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "dashboard", label: "Terminal", icon: LayoutDashboard },
  { id: "replay", label: "Forecast Replay", icon: Crosshair },
  { id: "paper", label: "Paper Trading", icon: Coins },
  { id: "backtest", label: "Backtesting", icon: History },
  { id: "signals", label: "Signals & Alerts", icon: Bell },
  { id: "portfolio", label: "Portfolio", icon: PieChart },
  { id: "research", label: "AI Research", icon: Bot },
];

const Navbar = ({
  activeTab,
  onTabChange,
  accountSummary,
  onRefresh,
  isRefreshing = false,
}) => {
  return (
    <header className="bg-[#0e121b] border-b border-slate-800/80 sticky top-0 z-50 backdrop-blur-md">
      <div className="max-w-[1600px] mx-auto px-4 sm:px-6">
        <div className="flex items-center justify-between h-16">
          {/* Brand Logo & Identity */}
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-emerald-500 to-teal-400 flex items-center justify-center shadow-lg shadow-emerald-500/20">
              <TrendingUp className="w-5 h-5 text-black font-extrabold" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xl font-black tracking-wider text-white">
                  QUANT<span className="text-emerald-400">X</span>
                </span>
                <span className="text-[10px] font-mono uppercase bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 px-1.5 py-0.5 rounded">
                  v2.0 Pro
                </span>
              </div>
              <p className="text-[10px] text-slate-400 font-medium tracking-tight hidden sm:block">
                Market Intelligence & Paper Trading
              </p>
            </div>
          </div>

          {/* Center Navigation Tabs */}
          <nav className="hidden xl:flex items-center gap-1 bg-slate-900/90 border border-slate-800 rounded-xl p-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onTabChange(item.id)}
                  className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                    isActive
                      ? "bg-slate-800 text-white shadow-sm border border-slate-700/80 text-emerald-400"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? "text-emerald-400" : "text-slate-400"}`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right Section: Virtual Balance & Status */}
          <div className="flex items-center gap-3">
            {/* Virtual Cash Display */}
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-900/90 border border-slate-800 font-mono">
              <Wallet className="w-3.5 h-3.5 text-emerald-400" />
              <div className="text-right">
                <div className="text-[10px] text-slate-400 font-medium leading-none">
                  Virtual Balance
                </div>
                <div className="text-xs font-bold text-white mt-0.5">
                  $
                  {accountSummary
                    ? accountSummary.available_balance.toLocaleString("en-US", {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })
                    : "100,000.00"}
                </div>
              </div>
            </div>

            {/* Global Refresh Button */}
            {onRefresh && (
              <button
                onClick={onRefresh}
                title="Refresh Market Data"
                className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition border border-slate-800"
              >
                <RefreshCw className={`w-4 h-4 ${isRefreshing ? "animate-spin text-emerald-400" : ""}`} />
              </button>
            )}
          </div>
        </div>

        {/* Mobile Navigation Bar */}
        <div className="xl:hidden flex items-center justify-between overflow-x-auto py-2 border-t border-slate-800/60 scrollbar-none">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onTabChange(item.id)}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                  isActive
                    ? "bg-slate-800 text-emerald-400 font-semibold"
                    : "text-slate-400"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </header>
  );
};

export default Navbar;
