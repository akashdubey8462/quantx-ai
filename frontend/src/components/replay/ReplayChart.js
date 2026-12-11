import { useEffect, useRef } from "react";
import { CandlestickSeries, ColorType, createChart, createSeriesMarkers } from "lightweight-charts";

export default function ReplayChart({ round }) {
  const container = useRef(null);
  useEffect(() => {
    const chart = createChart(container.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#111824" }, textColor: "#a3b3c6" },
      grid: { vertLines: { visible: false }, horzLines: { color: "#222f40" } },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false, rightOffset: 2 },
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#52d6b1", downColor: "#fa8891", wickUpColor: "#52d6b1",
      wickDownColor: "#fa8891", borderVisible: false,
    });
    const next = round.result?.candle;
    series.setData(next ? [...round.candles, next] : round.candles);
    if (next) {
      const colors = { You: "#eac679", QuantX: "#81a9ff", "Previous close": "#aebdce" };
      for (const score of round.result.scores) {
        series.createPriceLine({ price: score.price, color: colors[score.name], lineWidth: 1,
          lineStyle: 2, axisLabelVisible: true, title: score.name });
      }
      const range = round.result.quantx_range;
      if (range) {
        series.createPriceLine({ price: range.low, color: "#22d3ee", lineWidth: 1, lineStyle: 3, axisLabelVisible: true, title: "80% Low" });
        series.createPriceLine({ price: range.high, color: "#22d3ee", lineWidth: 1, lineStyle: 3, axisLabelVisible: true, title: "80% High" });
      }
      createSeriesMarkers(series, [{
        time: next.time, position: "aboveBar", color: "#f8df9a", shape: "arrowDown", text: "Reveal",
      }]);
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [round]);
  return <div ref={container} className="h-64 sm:h-80" role="img"
    aria-label={`AAPL daily candles through ${round.result?.candle.time || round.origin}`} />;
}
