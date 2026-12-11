# QUANTX AI - Existing Project Audit & Rebuild Specification

**Document Version:** 1.0.0  
**Audit Date:** November 2026  
**Auditor:** Senior Full-Stack Software Architect & Quantitative Systems Engineer  
**Status:** COMPLETE AUDIT / COMMENCING REBUILD  

---

## 1. Executive Summary

An exhaustive source-level audit was conducted on the existing `ai-stock-prediction-alert-system` codebase. The project was originally prototyped as a lightweight proof-of-concept demonstrating a React frontend paired with a FastAPI backend and a scikit-learn regression model. 

While the presentation layer features a commendable integration of TradingView's `lightweight-charts` (canvas-based financial k-lines), the underlying systems, machine learning pipeline, data layers, and business logic suffer from severe technical debt, critical execution bugs, architecture gaps, and complete omission of financial risk or trading capabilities.

This audit provides a factual evaluation of the legacy system and defines the architectural blueprint for rebuilding the project into **QUANTX AI**—an institutional-grade financial market intelligence, quantitative analytics, and simulated paper-trading platform.

---

## 2. Legacy Architecture Audit

### 2.1 File & Module Inventory

```
ai-stock-prediction-alert-system/
├── backend/
│   ├── aapl.csv             # Static Apple stock CSV (Jan 2025 - Feb 2025 daily OHLCV)
│   ├── api.py               # Monolithic 302-line FastAPI server (proxy, cache, mock ML)
│   ├── model.py             # Broken exploratory script (causes fatal NameError on launch)
│   ├── trainmodel.py        # LassoCV training script on aapl.csv (produces model.pkl & scaler.pkl)
│   ├── model.pkl            # Serialized LassoCV model artifact (root backend)
│   ├── scaler.pkl           # Serialized StandardScaler artifact (root backend)
│   ├── requirements.txt     # Python dependencies (fastapi, uvicorn, pandas, numpy, scikit-learn, joblib)
│   └── model/
│       ├── 50KB             # 0-byte orphan dummy file
│       ├── model.pkl        # Redundant duplicate of model.pkl
│       └── scaler.pkl       # Redundant duplicate of scaler.pkl
│
├── frontend/
│   ├── package.json         # React 19, lightweight-charts, recharts, lucide-react, sonner, tailwindcss
│   ├── build/               # Stale pre-compiled production build checked into VCS
│   ├── src/
│   │   ├── index.js         # React 19 DOM root bootstrap
│   │   ├── App.js           # App container mounting Dashboard and Sonner Toaster
│   │   ├── App.test.js      # Stale Create-React-App boilerplate test (FAILS out of the box)
│   │   ├── reportWebVitals.js # Unused CRA boilerplate
│   │   ├── components/
│   │   │   ├── dashboard/
│   │   │   │   ├── CandleChart.js     # 773-line TradingView Lightweight Charts component (High Value)
│   │   │   │   ├── Dashboard.js       # Main view coordinator & state manager
│   │   │   │   ├── Header.js          # App header & active badge
│   │   │   │   ├── PredictionForm.js  # OHLC input form with basic boundary validation
│   │   │   │   ├── PriceChart.js      # Orphaned/unused Recharts line chart component
│   │   │   │   ├── SignalAlert.js     # BUY/SELL/HOLD alert banner
│   │   │   │   └── StatCard.js        # KPI metric cards
│   │   │   └── ui/
│   │   │       ├── button.js          # Dead code: never imported or rendered
│   │   │       ├── input.js           # Dead code: never imported or rendered
│   │   │       └── label.js           # Dead code: never imported or rendered
```

### 2.2 Current Feature Inventory

| Feature | Claimed in Documentation | Codebase Reality | Status |
| :--- | :--- | :--- | :--- |
| **Candlestick Charting** | Interactive market charts | Implemented via `lightweight-charts` with 15m, 1h, 4h, 1d, 1w intervals and crosshair OHLC tracking. | **Working** (Good quality) |
| **Asset Coverage** | Stocks and Crypto | 7 hardcoded symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `AAPL`, `NVDA`, `TSLA`, `MSFT`). | **Partial** (Static list) |
| **Market Data Streaming** | Real-time live data | HTTP polling to Binance REST klines and Yahoo Finance Chart API. In-memory 15-second TTL cache. Procedural fallback generator. | **Partial** (No WebSockets) |
| **ML Price Prediction** | Multi-model regression | Only `LassoCV` is trained (exclusively on Apple daily data). Non-AAPL assets bypass ML and run a crude candle wick heuristic formula. Clamped to [-4%, +4%]. | **Mock / Weak** |
| **Trading Signals** | BUY/SELL/HOLD | Simple percentage delta: `> +0.8%` -> BUY, `< -0.8%` -> SELL, else HOLD. Fixed confidence calculation formula `clip(75 + delta*8, 70, 96.5)`. | **Rudimentary** |
| **Alerts** | User notification on swings | Purely on-screen toast (`sonner`) and UI banner (`SignalAlert.js`). No persistence, background daemon, or threshold triggers. | **UI Only** |
| **Database / Persistence** | Full-stack storage | None. Completely stateless. | **Missing** |
| **Backtesting** | Strategy evaluation | None. | **Missing** |
| **Paper Trading** | Virtual simulated trading | None. | **Missing** |
| **Portfolio Analytics** | P&L tracking, asset allocation| None. | **Missing** |
| **AI Market Assistant** | Market intelligence | None. | **Missing** |

---

## 3. Defects, Technical Debt & Vulnerabilities

### Critical Defects (P0 - Immediate Fix Required)
1. **Broken Exploratory Script (`backend/model.py`)**:
   - Lines 64-65 invoke `y_train_pred = model.predict(X_train_scaled)` before `model` is declared or fitted on line 89.
   - Lines 94-97 attempt to print undeclared variables `rmse_train` and `rmse_test`.
   - Running `python model.py` crashes with `NameError: name 'model' is not defined`.
2. **Broken Frontend Test Suite (`frontend/src/App.test.js`)**:
   - Contains boilerplate code expecting `screen.getByText(/learn react/i)`, which does not exist in `App.js`.
   - Running `npm test` fails immediately.
3. **Severe Lookahead & Static Data Leakage in AAPL Inference**:
   - `api.py` lines 258-264 calculate `MA_5` and `MA_10` for live incoming requests using `df_aapl["Close"].tail(5).mean()` from a static CSV dated January 2025. Live incoming prices are evaluated against historical 2025 moving averages regardless of the actual current date or price.
4. **Heuristic Pseudo-ML for Non-AAPL Assets**:
   - `api.py` lines 268-282 compute a hardcoded formula:
     `predicted_return = (return_rate * 0.45) + (bull_bear_factor * 0.008) + 0.0015`
     and arbitrarily clamp it between -4% and +4%. This is presented to the user as "AI Forecast", violating quantitative transparency and academic rigor.

### Security Vulnerabilities (P1)
1. **Wildcard Permissive CORS**: `allow_origins=["*"]` configured in `api.py`.
2. **Insecure Pickle Deserialization**: Arbitrary `.pkl` loading via `joblib.load()` without integrity checks or signatures.
3. **User-Agent Spoofing in Yahoo Queries**: Scraping Yahoo Finance via spoofed browser headers is fragile and subject to sudden IP blocking.

### Architecture Flaws & Code Smells (P2)
1. **Monolithic Backend**: All API endpoints, live data fetchers, caching, fallback generators, and prediction branches are packed into a single 302-line `api.py` file.
2. **Blocking Synchronous I/O in ASGI Server**: Uses synchronous `requests.get` inside FastAPI route handlers, blocking worker threads during network latency.
3. **Dead Code & Orphan Files**:
   - `frontend/src/components/dashboard/PriceChart.js` (unused Recharts component).
   - `frontend/src/components/ui/` (`button.js`, `input.js`, `label.js` unused stubs).
   - `backend/model/50KB` (0-byte empty file).
   - `requirements.txt` duplicated in 3 different directory levels.
   - Pre-compiled production bundle checked into `frontend/build/`.

---

## 4. Components Worth Preserving vs. Requiring Replacement

### Components to Preserve & Refactor
1. **Candlestick Charting Foundation (`CandleChart.js`)**:
   - The TradingView `lightweight-charts` setup, crosshair hover inspection, peak/trough annotations, dynamic intervals (`15m`, `1h`, `4h`, `1d`, `1w`), and screenshot capture functionality are well constructed.
   - *Refactoring required:* Decouple into modular components, extract custom hooks (`useCandleData`, `useChartOptions`), integrate technical indicator overlays (SMA, EMA, Bollinger Bands, RSI, MACD).
2. **Binance K-Lines Integration**:
   - The k-line data transformation logic from Binance public API is sound.
   - *Refactoring required:* Convert from synchronous `requests` to asynchronous `httpx`, add WebSocket streaming for real-time tickers, and normalize data structure across all sources.
3. **Dark-Theme Financial Aesthetics**:
   - Color palette (`#0b0e14`, `#121620`, emerald `#0ecb81`, rose `#f6465d`) provides a solid foundation.
   - *Refactoring required:* Polish typography, eliminate arbitrary margins, standardize spacing tokens via Tailwind.

### Components to Replace / Remove
1. **Replace `api.py` Monolith**:
   - Transition to a modular FastAPI architecture (`core/`, `api/v1/`, `services/`, `models/`, `schemas/`, `ml/`).
2. **Replace Static & Pseudo-ML Pipelines**:
   - Eliminate static CSV lookups.
   - Build a legitimate ML pipeline supporting dynamic historical training, chronological walk-forward validation, feature engineering (RSI, MACD, Bollinger Bands, ATR, Lagged Returns), and multi-asset models (Ridge, Lasso, Random Forest, XGBoost) with proper metrics (RMSE, MAE, Directional Accuracy).
3. **Remove Dead Files**:
   - Purge `PriceChart.js`, `components/ui/*`, `50KB`, duplicate `.pkl` files, and stale CRA files.

---

## 5. Recommended Target Architecture for QUANTX AI

QUANTX AI will be built as a **Modular Monolith** designed for high throughput, maintainability, and clean separation of concerns.

```
                                  ┌────────────────────────────────────────┐
                                  │           Browser Client               │
                                  │      React 19 + Vite + Tailwind        │
                                  │  TradingView Charts + TanStack Query   │
                                  └──────────────────┬─────────────────────┘
                                                     │ HTTP / WebSocket
                                                     ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       FastAPI Backend Service                                           │
│                                                                                                         │
│  ┌───────────────────────┐   ┌────────────────────────┐   ┌───────────────────┐   ┌──────────────────┐  │
│  │    Market Data Engine │   │  ML Prediction Engine  │   │  Technical Engine │   │   Signal Engine  │  │
│  │ (Binance WS/REST,     │   │ (Feature Engineering,  │   │ (SMA, EMA, RSI,   │   │ (Configurable    │  │
│  │  Yahoo, Normalizer)   │   │  XGBoost, LassoCV)     │   │  MACD, ATR, BB)   │   │  Multi-Factor)   │  │
│  └───────────┬───────────┘   └───────────┬────────────┘   └─────────┬─────────┘   └────────┬─────────┘  │
│              │                           │                          │                      │            │
│  ┌───────────┴───────────┐   ┌───────────┴────────────┐   ┌─────────┴─────────┐   ┌────────┴─────────┐  │
│  │   Paper Trading Core  │   │  Backtesting Engine    │   │ Portfolio Manager │   │ AI Assistant     │  │
│  │ (Virtual Balances,    │   │ (Walk-forward, Slippage│   │ (P&L Analytics,   │   │ (Market Context, │  │
│  │  Orders, Risk Checks) │   │  Metrics, Drawdown)    │   │  Allocations)     │   │  LLM Synthesis)  │  │
│  └───────────┬───────────┘   └───────────┬────────────┘   └─────────┬─────────┘   └────────┬─────────┘  │
│              │                           │                          │                      │            │
│  ┌───────────┴───────────────────────────┴──────────────────────────┴──────────────────────┴─────────┐  │
│  │                                  Database & Storage Layer                                         │  │
│  │           PostgreSQL (via SQLAlchemy ORM & Alembic) + SQLite fallback support                     │  │
│  │           In-Memory / Redis Caching Layer (High-speed market k-line caching)                      │  │
│  └───────────────────────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Migration & Rebuild Roadmap

- **Phase 1: Foundation & Target Architecture**: Modular backend structure, SQLite/PostgreSQL database models with SQLAlchemy, Alembic migrations, unified configuration, core schemas, and baseline health endpoints.
- **Phase 2: Market Data Infrastructure**: Asynchronous market data engine (Binance REST + WebSockets + Yahoo Finance), normalized k-lines, in-memory caching with TTL, and historical candle storage.
- **Phase 3: Machine Learning Prediction Engine**: Comprehensive feature engineering pipeline (RSI, MACD, BB, ATR, Lagged Returns), walk-forward chronological train/test split, multiple model support (Lasso, Ridge, Random Forest, XGBoost), versioned model registry, out-of-sample metrics (MAE, RMSE, Directional Accuracy).
- **Phase 4: Technical Analysis & Trading Signals**: Dedicated calculation engine for technical indicators, rule-based signal generator (BUY/SELL/HOLD with risk bounds and supporting conditions).
- **Phase 5: Professional Dashboard Rebuild**: Rebuilt React frontend with Vite/Tailwind, modular TradingView charts with technical overlays, live asset selector, and real-time k-line streams.
- **Phase 6: Historical Backtesting Engine**: Strategy runner (MA Crossover, RSI, MACD, ML-driven), transaction fee & slippage modeling, Sharpe ratio, max drawdown, win rate, and equity curve generation.
- **Phase 7: Virtual Paper Trading**: Complete simulated brokerage: starting with $100,000 virtual USD, atomic transaction processing, order books (market/limit), position tracking, realized/unrealized P&L, stop-loss/take-profit risk checks.
- **Phase 8: Portfolio Analytics & AI Assistant**: Portfolio metrics, asset distribution breakdown, factual AI research assistant summarizing technical context, predictions, and asset profiles.
- **Phase 9: Comprehensive Testing & Deployment**: Pytest test suite (backend API, paper trading, ML pipeline), frontend test fixes, Docker Compose containerization, and comprehensive setup documentation.

---
*Signed and approved for implementation.*
