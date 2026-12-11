import '@testing-library/jest-dom';

// Mock ResizeObserver for TradingView Lightweight Charts & Recharts
global.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Mock HTMLCanvasElement
HTMLCanvasElement.prototype.getContext = () => ({
  fillRect: () => {},
  clearRect: () => {},
  getImageData: () => {},
  putImageData: () => {},
  createImageData: () => {},
  setTransform: () => {},
  drawImage: () => {},
  save: () => {},
  restore: () => {},
  beginPath: () => {},
  moveTo: () => {},
  lineTo: () => {},
  closePath: () => {},
  stroke: () => {},
  translate: () => {},
  scale: () => {},
  rotate: () => {},
  arc: () => {},
  fill: () => {},
  measureText: () => ({ width: 0 }),
  transform: () => {},
  rect: () => {},
  clip: () => {},
});

// Mock window.fetch
beforeEach(() => {
  global.fetch = jest.fn(async (url) => {
    if (url.endsWith("/forecasts")) return { ok: true, json: async () => ({ rows: [], next_check: 1 }) };
    if (url.endsWith("/history")) return { ok: true, json: async () => ({ bars: [] }) };
    if (url.includes("/account")) return { ok: true, json: async () => ({ available_balance: 100000 }) };
    if (url.includes("/candles")) return { ok: true, json: async () => ({ candles: [], summary: null }) };
    return { ok: true, json: async () => [] };
  });
});

// Mock lightweight-charts (ESM library) for Jest compatibility
jest.mock('lightweight-charts', () => ({
  createChart: () => ({
    addSeries: () => ({
      setData: jest.fn(),
      update: jest.fn(),
      applyOptions: jest.fn(),
      priceScale: () => ({ applyOptions: jest.fn() }),
      createPriceLine: jest.fn(),
      removePriceLine: jest.fn(),
    }),
    subscribeCrosshairMove: jest.fn(),
    subscribeClick: jest.fn(),
    remove: jest.fn(),
    timeScale: () => ({ fitContent: jest.fn() }),
    applyOptions: jest.fn(),
    takeScreenshot: () => ({ toDataURL: () => 'data:image/png;base64,mock' }),
  }),
  CandlestickSeries: 'CandlestickSeries',
  HistogramSeries: 'HistogramSeries',
  LineSeries: 'LineSeries',
  ColorType: { Solid: 'solid' },
  LineStyle: { Dotted: 1, Dashed: 2 },
  CrosshairMode: { Normal: 1 },
  createSeriesMarkers: () => ({ setMarkers: jest.fn() }),
}));
