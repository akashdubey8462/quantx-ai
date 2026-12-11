import React, { useEffect, useRef, useState, useCallback } from "react";
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  ColorType,
  LineStyle,
  CrosshairMode,
  createSeriesMarkers,
} from "lightweight-charts";
import {
  Camera,
  Maximize2,
  Minimize2,
  Sparkles,
  RefreshCw,
  Clock,
} from "lucide-react";
import { formatMarketTime, formatMoney, formatNumber, getAssetMeta, quoteStatusLabel } from "../../utils/formatters";

const INTERVALS = ["15m", "1h", "4h", "1d", "1w"];
const RANGES = [
  { label: "1M", value: "1mo" },
  { label: "3M", value: "3mo" },
  { label: "6M", value: "6mo" },
  { label: "1Y", value: "1y" },
  { label: "5Y", value: "5y" },
  { label: "All", value: "all" },
];

const CandleChart = ({
  symbol = "BTCUSDT",
  onSymbolChange,
  symbols = [],
  prediction = null,
  onCandleSelect,
  onTriggerPredict,
  isPredicting = false,
}) => {
  const chartContainerRef = useRef(null);
  const chartInstanceRef = useRef(null);
  const candleSeriesRef = useRef(null);
  const volumeSeriesRef = useRef(null);
  const ma5SeriesRef = useRef(null);
  const ma10SeriesRef = useRef(null);
  const ma20SeriesRef = useRef(null);
  const markersPluginRef = useRef(null);
  const priceLineRef = useRef(null);
  const targetLineRef = useRef(null);
  const rangeLowLineRef = useRef(null);
  const rangeHighLineRef = useRef(null);

  const [interval, setInterval] = useState("1d");
  const [range, setRange] = useState("1y");
  const [viewMode, setViewMode] = useState("Original"); // "Original" | "TradingView"
  const [showIndicators, setShowIndicators] = useState(false);
  const [showAiTarget, setShowAiTarget] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [rawCandles, setRawCandles] = useState([]);
  const [summaryData, setSummaryData] = useState(null);
  const [feedMeta, setFeedMeta] = useState(null);

  // Hover state for the Binance/TradingView OHLC status bar
  const [hoverInfo, setHoverInfo] = useState({
    timeStr: "--",
    open: 0,
    high: 0,
    low: 0,
    close: 0,
    volume: 0,
    changeRate: 0,
    changePercent: 0,
    amplitude: 0,
  });

  // Helper to format prices cleanly based on asset currency and scale
  const formatPrice = useCallback((val) => {
    if (val === undefined || val === null || isNaN(val)) return "--";
    const num = Number(val);
    return formatNumber(num, symbol, Math.abs(num) >= 1000 ? 2 : 4);
  }, [symbol]);

  const formatTimestamp = useCallback((ts) => formatMarketTime(ts, symbol), [symbol]);

  // Calculate Simple Moving Average
  const calculateSMA = (data, period) => {
    const smaData = [];
    for (let i = 0; i < data.length; i++) {
      if (i < period - 1) continue;
      let sum = 0;
      for (let j = 0; j < period; j++) {
        sum += data[i - j].close;
      }
      smaData.push({
        time: data[i].time,
        value: Number((sum / period).toFixed(2)),
      });
    }
    return smaData;
  };

  // Fetch candle data from API
  const fetchCandles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(
        `http://127.0.0.1:8000/api/v1/market/candles?symbol=${symbol}&interval=${interval}&range=${range}`
      );
      if (!res.ok) throw new Error("Failed to fetch candle data");
      const data = await res.json();
      setRawCandles(data.candles || []);
      setSummaryData(data.summary || null);
      setFeedMeta({
        source: data.source,
        quote_status: data.quote_status,
        interval: data.interval,
        requested_interval: data.requested_interval || interval,
        range: data.range,
        interval_note: data.interval_note,
        market_timestamp: data.market_timestamp,
        currency: data.currency || getAssetMeta(symbol).currency,
      });

      if (data.summary) {
        setHoverInfo({
          timeStr: formatTimestamp(data.summary.time),
          open: data.summary.open,
          high: data.summary.high,
          low: data.summary.low,
          close: data.summary.close,
          volume: data.summary.volume,
          changeRate: data.summary.change_rate,
          changePercent: data.summary.change_percent,
          amplitude: data.summary.amplitude,
        });
      }
    } catch (err) {
      console.error("Error fetching candle data:", err);
    } finally {
      setLoading(false);
    }
  }, [symbol, interval, range, formatTimestamp]);

  useEffect(() => {
    fetchCandles();
  }, [fetchCandles]);

  // Initialize and mount Lightweight Charts instance
  useEffect(() => {
    if (!chartContainerRef.current) return;

    // Create chart
    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#131722" },
        textColor: "#848e9c",
        fontSize: 12,
        fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(43, 47, 58, 0.4)", style: LineStyle.Dotted },
        horzLines: { color: "rgba(43, 47, 58, 0.4)", style: LineStyle.Dotted },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: "#758696",
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: "#2a2e39",
        },
        horzLine: {
          color: "#758696",
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: "#2a2e39",
        },
      },
      rightPriceScale: {
        borderColor: "#2b2f3a",
        visible: true,
        scaleMargins: {
          top: 0.1,
          bottom: 0.2,
        },
      },
      timeScale: {
        borderColor: "#2b2f3a",
        timeVisible: true,
        secondsVisible: false,
        barSpacing: 8,
        minBarSpacing: 3,
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: false,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
      },
    });

    chartInstanceRef.current = chart;

    // 1. Candlestick series
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#0ecb81",
      downColor: "#f6465d",
      borderVisible: false,
      wickUpColor: "#0ecb81",
      wickDownColor: "#f6465d",
      priceLineVisible: true,
      priceLineWidth: 1,
      priceLineStyle: LineStyle.Dashed,
      lastValueVisible: true,
    });
    candleSeriesRef.current = candleSeries;

    // 2. Volume series as overlay
    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "",
      lastValueVisible: false,
      priceLineVisible: false,
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.82,
        bottom: 0,
      },
    });
    volumeSeriesRef.current = volumeSeries;

    // 3. Technical indicator series (MA5, MA10, MA20)
    const ma5Series = chart.addSeries(LineSeries, {
      color: "#f59e0b",
      lineWidth: 1,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
    });
    const ma10Series = chart.addSeries(LineSeries, {
      color: "#a855f7",
      lineWidth: 1,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
    });
    const ma20Series = chart.addSeries(LineSeries, {
      color: "#06b6d4",
      lineWidth: 1,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
    });
    ma5SeriesRef.current = ma5Series;
    ma10SeriesRef.current = ma10Series;
    ma20SeriesRef.current = ma20Series;

    // Subscribe to crosshair move for real-time OHLC info bar update
    chart.subscribeCrosshairMove((param) => {
      if (!param || !param.time || !param.seriesData) {
        // Reset to latest summary data when cursor leaves
        return;
      }
      const data = param.seriesData.get(candleSeries);
      if (data && data.open !== undefined) {
        const cRate = data.close - data.open;
        const cPct = data.open !== 0 ? (cRate / data.open) * 100 : 0;
        const amp = data.low !== 0 ? ((data.high - data.low) / data.low) * 100 : 0;
        
        // Find volume for this candle
        const vData = param.seriesData.get(volumeSeries);
        const vol = vData && vData.value !== undefined ? vData.value : 0;

        setHoverInfo({
          timeStr: formatTimestamp(param.time),
          open: data.open,
          high: data.high,
          low: data.low,
          close: data.close,
          volume: vol,
          changeRate: cRate,
          changePercent: cPct,
          amplitude: amp,
        });
      }
    });

    // Subscribe to candle click to auto-populate form
    chart.subscribeClick((param) => {
      if (!param || !param.time || !param.seriesData) return;
      const data = param.seriesData.get(candleSeries);
      if (data && data.open !== undefined && onCandleSelect) {
        onCandleSelect({
          time: param.time,
          open: data.open,
          high: data.high,
          low: data.low,
          close: data.close,
          symbol,
        });
      }
    });

    // Handle container resize
    const handleResize = () => {
      if (chartContainerRef.current && chartInstanceRef.current) {
        chartInstanceRef.current.applyOptions({
          width: chartContainerRef.current.clientWidth,
          height: chartContainerRef.current.clientHeight || 520,
        });
      }
    };

    const resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(chartContainerRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartInstanceRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []); // Run once on mount

  // Update chart data whenever rawCandles or viewMode changes
  useEffect(() => {
    if (!candleSeriesRef.current || !volumeSeriesRef.current || rawCandles.length === 0) return;

    // Set candlestick data
    const candleData = rawCandles.map((c) => ({
      time: c.time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    candleSeriesRef.current.setData(candleData);

    // Set volume histogram data with dynamic colors
    const volumeData = rawCandles.map((c) => ({
      time: c.time,
      value: c.volume,
      color:
        c.close >= c.open
          ? "rgba(14, 203, 129, 0.4)"
          : "rgba(246, 70, 93, 0.4)",
    }));
    volumeSeriesRef.current.setData(volumeData);

    // Calculate and apply Moving Averages for TradingView mode or indicators
    const isTV = viewMode === "TradingView" || showIndicators;
    if (isTV && rawCandles.length >= 20) {
      ma5SeriesRef.current?.setData(calculateSMA(rawCandles, 5));
      ma10SeriesRef.current?.setData(calculateSMA(rawCandles, 10));
      ma20SeriesRef.current?.setData(calculateSMA(rawCandles, 20));
      ma5SeriesRef.current?.applyOptions({ visible: true });
      ma10SeriesRef.current?.applyOptions({ visible: true });
      ma20SeriesRef.current?.applyOptions({ visible: true });
    } else {
      ma5SeriesRef.current?.applyOptions({ visible: false });
      ma10SeriesRef.current?.applyOptions({ visible: false });
      ma20SeriesRef.current?.applyOptions({ visible: false });
    }

    // High and Low peak markers
    let highest = rawCandles[0];
    let lowest = rawCandles[0];
    for (const c of rawCandles) {
      if (c.high > highest.high) highest = c;
      if (c.low < lowest.low) lowest = c;
    }

    const markers = [
      {
        time: highest.time,
        position: "aboveBar",
        color: "#0ecb81",
        shape: "arrowDown",
        text: `${formatPrice(highest.high)} ↱ Peak`,
      },
      {
        time: lowest.time,
        position: "belowBar",
        color: "#f6465d",
        shape: "arrowUp",
        text: `${formatPrice(lowest.low)} ↳ Trough`,
      },
    ];

    // If ML prediction target is available, add target marker
    const targetPrice = prediction?.predicted_price ?? prediction?.predicted;
    if (prediction && showAiTarget && targetPrice) {
      const lastCandle = rawCandles[rawCandles.length - 1];
      const isUp = targetPrice >= lastCandle.close;
      markers.push({
        time: lastCandle.time,
        position: isUp ? "aboveBar" : "belowBar",
        color:
          prediction.signal === "BUY"
            ? "#10b981"
            : prediction.signal === "SELL"
            ? "#ef4444"
            : "#eab308",
        shape: "circle",
        text: `Forecast: ${formatMoney(targetPrice, symbol)} (${prediction.signal})`,
      });
    }

    // Set markers on candle series
    if (markersPluginRef.current) {
      markersPluginRef.current.setMarkers(markers);
    } else {
      markersPluginRef.current = createSeriesMarkers(
        candleSeriesRef.current,
        markers
      );
    }

    // Render / update last price horizontal dashed line across the chart
    const lastCandle = rawCandles[rawCandles.length - 1];
    if (lastCandle) {
      if (priceLineRef.current) {
        candleSeriesRef.current.removePriceLine(priceLineRef.current);
      }
      const isUp = lastCandle.close >= lastCandle.open;
      priceLineRef.current = candleSeriesRef.current.createPriceLine({
        price: lastCandle.close,
        color: isUp ? "#0ecb81" : "#f6465d",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "Latest",
      });
    }

    // Fit content across time scale
    chartInstanceRef.current?.timeScale().fitContent();
  }, [rawCandles, viewMode, showIndicators, prediction, showAiTarget, formatPrice, symbol]);

  // AI Target Price Line & 80% Range overlay
  useEffect(() => {
    if (!candleSeriesRef.current) return;
    if (targetLineRef.current) {
      candleSeriesRef.current.removePriceLine(targetLineRef.current);
      targetLineRef.current = null;
    }
    if (rangeLowLineRef.current) {
      candleSeriesRef.current.removePriceLine(rangeLowLineRef.current);
      rangeLowLineRef.current = null;
    }
    if (rangeHighLineRef.current) {
      candleSeriesRef.current.removePriceLine(rangeHighLineRef.current);
      rangeHighLineRef.current = null;
    }

    const targetPrice = prediction?.predicted_price ?? prediction?.predicted;
    if (prediction && showAiTarget && targetPrice) {
      const color =
        prediction.signal === "BUY"
          ? "#10b981"
          : prediction.signal === "SELL"
          ? "#ef4444"
          : "#eab308";
      targetLineRef.current = candleSeriesRef.current.createPriceLine({
        price: targetPrice,
        color: color,
        lineWidth: 2,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: `Forecast (${prediction.signal})`,
      });
      if (prediction.range_80?.calibrated && prediction.range_80.low != null && prediction.range_80.high != null) {
        rangeLowLineRef.current = candleSeriesRef.current.createPriceLine({
          price: prediction.range_80.low,
          color: "#22d3ee",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "80% Low",
        });
        rangeHighLineRef.current = candleSeriesRef.current.createPriceLine({
          price: prediction.range_80.high,
          color: "#22d3ee",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "80% High",
        });
      }
    }
  }, [prediction, showAiTarget]);

  // Take screenshot of chart canvas (Camera icon feature from screenshot)
  const handleScreenshot = () => {
    if (!chartInstanceRef.current) return;
    try {
      const canvas = chartInstanceRef.current.takeScreenshot(true, true);
      const dataUrl = canvas.toDataURL("image/png");
      const a = document.createElement("a");
      a.href = dataUrl;
      a.download = `${symbol}_candlestick_${interval}_${Date.now()}.png`;
      a.click();
    } catch (err) {
      console.error("Screenshot error:", err);
    }
  };

  // Fullscreen toggle
  const toggleFullscreen = () => {
    const el = document.getElementById("candlestick-main-container");
    if (!el) return;
    if (!document.fullscreenElement) {
      el.requestFullscreen().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      document.exitFullscreen().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  return (
    <div
      id="candlestick-main-container"
      className="bg-[#121620] border border-slate-800 rounded-xl overflow-hidden shadow-2xl transition-all"
    >
      {/* 1️⃣ Top Control Toolbar (Matching user's screenshot) */}
      <div className="flex flex-wrap items-center justify-between px-4 py-2.5 bg-[#0e121b] border-b border-slate-800 gap-2">
        {/* Left Toolbar: Symbol, Time, Intervals, Spans */}
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          {/* Symbol Selector */}
          <div className="relative">
            <select
              value={symbol}
              onChange={(e) => onSymbolChange && onSymbolChange(e.target.value)}
              className="bg-slate-800/90 text-white font-semibold text-xs sm:text-sm px-3 py-1.5 rounded-lg border border-slate-700 hover:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 cursor-pointer"
            >
              {symbols.map((s) => (
                <option key={s.symbol} value={s.symbol}>
                  {s.icon} {s.symbol} ({s.category})
                </option>
              ))}
            </select>
          </div>

          <div className="h-4 w-px bg-slate-700 hidden sm:block" />

          {/* Time Label */}
          <span className="text-slate-400 text-xs font-semibold uppercase tracking-wider flex items-center gap-1">
            <Clock className="w-3 h-3 text-slate-500" />
            Time
          </span>

          {/* Interval Buttons (15m, 1h, 4h, 1d, 1w) */}
          <div className="flex items-center bg-slate-900/80 rounded-lg p-0.5 border border-slate-800">
            {INTERVALS.map((int) => (
              <button
                key={int}
                onClick={() => setInterval(int)}
                className={`px-2.5 py-1 text-xs rounded-md font-medium transition-all ${
                  interval === int
                    ? "bg-slate-700 text-white font-bold shadow-sm"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
                }`}
              >
                {int}
              </button>
            ))}
          </div>

          <div className="h-4 w-px bg-slate-700 hidden md:block" />

          {/* Long Term Date Span Selectors (1M, 3M, 6M, 1Y, 5Y, All) */}
          <div className="flex items-center bg-slate-900/80 rounded-lg p-0.5 border border-slate-800">
            <span className="px-2 text-[10px] text-slate-500 font-semibold uppercase hidden lg:inline">
              Span:
            </span>
            {RANGES.map((r) => (
              <button
                key={r.value}
                onClick={() => setRange(r.value)}
                className={`px-2 py-1 text-xs rounded-md font-medium transition-all ${
                  range === r.value
                    ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 font-bold"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>

          {/* Camera / Screenshot Button */}
          <button
            onClick={handleScreenshot}
            title="Download Chart Screenshot (PNG)"
            className="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
          >
            <Camera className="w-4 h-4" />
          </button>

          {/* Fullscreen Button */}
          <button
            onClick={toggleFullscreen}
            title={isFullscreen ? "Exit Fullscreen" : "Fullscreen View"}
            className="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
          >
            {isFullscreen ? (
              <Minimize2 className="w-4 h-4" />
            ) : (
              <Maximize2 className="w-4 h-4" />
            )}
          </button>
        </div>

        {/* Right Toolbar: Original / TradingView toggle & AI Predict */}
        <div className="flex items-center gap-2">
          {/* Mode Toggles: Original | TradingView (From Screenshot) */}
          <div className="flex items-center bg-slate-900/90 rounded-lg p-0.5 border border-slate-800 text-xs">
            <button
              onClick={() => {
                setViewMode("Original");
                setShowIndicators(false);
              }}
              className={`px-3 py-1 rounded-md transition font-medium ${
                viewMode === "Original"
                  ? "bg-slate-700 text-white font-semibold shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Original
            </button>
            <button
              onClick={() => {
                setViewMode("TradingView");
                setShowIndicators(true);
              }}
              className={`px-3 py-1 rounded-md transition font-medium ${
                viewMode === "TradingView"
                  ? "bg-slate-700 text-white font-semibold shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              TradingView
            </button>
          </div>

          {/* AI Predict Action Button */}
          <button
            onClick={onTriggerPredict}
            disabled={isPredicting}
            className="flex items-center gap-1.5 px-3 py-1 bg-gradient-to-r from-emerald-500 to-teal-600 hover:from-emerald-400 hover:to-teal-500 text-black font-semibold text-xs rounded-lg transition shadow-md disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5 fill-black" />
            <span>{isPredicting ? "Analyzing..." : "AI Forecast"}</span>
          </button>

          {/* Refresh Button */}
          <button
            onClick={fetchCandles}
            title="Refresh Data"
            className="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {/* 2️⃣ OHLC Status Bar (Exact format from user's uploaded image) */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 bg-[#10141e] border-b border-slate-800/80 font-mono text-xs sm:text-[13px] text-slate-300">
        <span className="text-slate-400 font-semibold">{hoverInfo.timeStr}</span>

        <span>
          Open:{" "}
          <span className="text-white font-medium">
            {formatPrice(hoverInfo.open)}
          </span>
        </span>

        <span>
          High:{" "}
          <span className="text-white font-medium">
            {formatPrice(hoverInfo.high)}
          </span>
        </span>

        <span>
          Low:{" "}
          <span className="text-white font-medium">
            {formatPrice(hoverInfo.low)}
          </span>
        </span>

        <span>
          Close:{" "}
          <span className="text-white font-medium">
            {formatPrice(hoverInfo.close)}
          </span>
        </span>

        <span>
          Change rate:{" "}
          <span
            className={
              hoverInfo.changeRate >= 0
                ? "text-[#0ecb81] font-semibold"
                : "text-[#f6465d] font-semibold"
            }
          >
            {hoverInfo.changeRate >= 0 ? "+" : ""}
            {formatPrice(hoverInfo.changeRate)} (
            {hoverInfo.changeRate >= 0 ? "+" : ""}
            {hoverInfo.changePercent.toFixed(2)}%)
          </span>
        </span>

        <span>
          Amplitude:{" "}
          <span className="text-cyan-400 font-medium">
            {hoverInfo.amplitude.toFixed(2)}%
          </span>
        </span>

        {/* Moving Average legend in TradingView mode */}
        {(viewMode === "TradingView" || showIndicators) && (
          <div className="flex items-center gap-3 ml-auto text-[11px]">
            <span className="text-[#f59e0b]">MA(5)</span>
            <span className="text-[#a855f7]">MA(10)</span>
            <span className="text-[#06b6d4]">MA(20)</span>
          </div>
        )}
      </div>

      {/* 3️⃣ Candlestick Chart Canvas */}
      <div className="relative w-full h-[540px] bg-[#131722]">
        {loading && (
          <div className="absolute inset-0 bg-[#131722]/80 backdrop-blur-sm z-20 flex items-center justify-center">
            <div className="flex flex-col items-center gap-2 text-slate-300">
              <RefreshCw className="w-8 h-8 text-emerald-400 animate-spin" />
              <p className="text-xs font-mono">Loading long-term candlestick market data...</p>
            </div>
          </div>
        )}

        <div ref={chartContainerRef} className="w-full h-full" />
      </div>

      {/* 4️⃣ Chart Footer Indicators & Stats Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 bg-[#0e121b] border-t border-slate-800 text-[11px] text-slate-400 font-mono">
        <div className="flex flex-wrap items-center gap-4">
          <span>
            Series:{" "}
            <span className="text-slate-200 font-semibold">
              {feedMeta?.interval || interval} · {feedMeta?.range || range} ({rawCandles.length} candles)
            </span>
          </span>
          <span>
            Period High:{" "}
            <span className="text-[#0ecb81] font-semibold">
              {formatMoney(summaryData?.highest, symbol)}
            </span>
          </span>
          <span>
            Period Low:{" "}
            <span className="text-[#f6465d] font-semibold">
              {formatMoney(summaryData?.lowest, symbol)}
            </span>
          </span>
          <span className="text-cyan-300">
            {feedMeta ? `${quoteStatusLabel(feedMeta.quote_status)} · ${feedMeta.source} · ${feedMeta.currency}` : getAssetMeta(symbol).currency}
          </span>
          {feedMeta?.market_timestamp && (
            <span className="text-slate-400">{formatTimestamp(feedMeta.market_timestamp)}</span>
          )}
        </div>

        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 cursor-pointer text-slate-300 hover:text-white">
            <input
              type="checkbox"
              checked={showAiTarget}
              onChange={(e) => setShowAiTarget(e.target.checked)}
              className="rounded bg-slate-800 border-slate-700 text-emerald-500 focus:ring-0"
            />
            <span>Show AI Target Line</span>
          </label>
          <span className="text-slate-600">|</span>
          <span className="text-slate-500">
            Click any candle to load into Prediction Form
          </span>
        </div>
        {feedMeta?.interval_note && (
          <div className="w-full text-amber-300 pt-1 border-t border-slate-800/70">
            Note: {feedMeta.interval_note}
          </div>
        )}
      </div>
    </div>
  );
};

export default CandleChart;
