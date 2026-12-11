import { useState, useEffect } from "react";
import { Sparkles, SlidersHorizontal, AlertCircle } from "lucide-react";
import { getAssetMeta } from "../../utils/formatters";

const PredictionForm = ({ onPredict, isLoading, selectedCandle, modelName, symbol = "BTCUSDT" }) => {
  const { currencySymbol, currency } = getAssetMeta(symbol);
  const [formData, setFormData] = useState({
    open: "",
    high: "",
    low: "",
    close: "",
  });

  // When a candle is clicked or selected from the chart
  useEffect(() => {
    if (selectedCandle) {
      setFormData({
        open: selectedCandle.open ?? "",
        high: selectedCandle.high ?? "",
        low: selectedCandle.low ?? "",
        close: selectedCandle.close ?? "",
      });
    }
  }, [selectedCandle]);

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  // Real-time OHLC validation logic
  const openVal = formData.open !== "" ? Number(formData.open) : null;
  const highVal = formData.high !== "" ? Number(formData.high) : null;
  const lowVal = formData.low !== "" ? Number(formData.low) : null;
  const closeVal = formData.close !== "" ? Number(formData.close) : null;

  let validationError = "";
  if (highVal !== null && lowVal !== null && lowVal > highVal) {
    validationError = `Invalid Data: Low Price (${currencySymbol}${lowVal}) cannot be higher than High Price (${currencySymbol}${highVal}).`;
  } else if (
    highVal !== null &&
    ((openVal !== null && highVal < openVal) || (closeVal !== null && highVal < closeVal))
  ) {
    validationError = "Invalid Data: High Price must be greater than or equal to both Open and Close prices.";
  } else if (
    lowVal !== null &&
    ((openVal !== null && lowVal > openVal) || (closeVal !== null && lowVal > closeVal))
  ) {
    validationError = "Invalid Data: Low Price must be less than or equal to both Open and Close prices.";
  }

  const handleSubmit = (e) => {
    e.preventDefault();
    if (validationError) return;

    onPredict({
      open: Number(formData.open),
      high: Number(formData.high),
      low: Number(formData.low),
      close: Number(formData.close),
      as_of: selectedCandle?.time,
      volume: selectedCandle?.volume,
      symbol,
    });
  };

  return (
    <div className="bg-[#121620] border border-slate-800 rounded-xl p-6 shadow-xl h-full flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-800">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-emerald-400" />
            AI Prediction Parameters
          </h2>
          <span className="text-xs px-2.5 py-0.5 rounded-full bg-slate-800 text-emerald-400 font-mono font-bold border border-slate-700">
            {symbol}
          </span>
        </div>

        <p className="text-xs text-slate-400 mb-4">
          Test custom OHLC price scenarios or click any candle directly on the chart above to auto-populate.
        </p>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          {[
            { name: "open", label: `Open Price (${currency})` },
            { name: "high", label: `High Price (${currency})` },
            { name: "low", label: `Low Price (${currency})` },
            { name: "close", label: `Close Price (${currency})` },
          ].map((field) => (
            <div key={field.name}>
              <div className="flex justify-between items-center mb-1">
                <label className="text-xs text-slate-300 font-medium">
                  {field.label}
                </label>
              </div>
              <input
                type="number"
                step="any"
                name={field.name}
                value={formData[field.name]}
                onChange={handleChange}
                required
                className={`w-full rounded-lg bg-slate-900/90 border px-3.5 py-2 text-white text-sm font-mono focus:outline-none transition-all placeholder:text-slate-600 ${
                  validationError && (field.name === "high" || field.name === "low")
                    ? "border-red-500/80 focus:ring-1 focus:ring-red-500"
                    : "border-slate-700/80 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500"
                }`}
                placeholder={`Enter ${field.name} price`}
              />
            </div>
          ))}

          {/* Validation Warning Alert */}
          {validationError && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/40 text-red-400 text-xs flex items-start gap-2 animate-fadeIn">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-400" />
              <span>{validationError}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading || Boolean(validationError)}
            className="w-full mt-4 flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black font-bold py-2.5 shadow-lg transition-all disabled:opacity-40 disabled:cursor-not-allowed active:scale-[0.99]"
          >
            <Sparkles className="w-4 h-4 fill-black" />
            {isLoading ? "Running ML Model..." : "Forecast Next Candle Price"}
          </button>
        </form>
      </div>

      <div className="mt-4 pt-3 border-t border-slate-800/80 text-[11px] text-slate-500 flex items-center justify-between">
        <span>{modelName || "Daily return model · Ridge"}</span>
        <span className="text-emerald-500 font-mono">Real-time inference</span>
      </div>
    </div>
  );
};

export default PredictionForm;
