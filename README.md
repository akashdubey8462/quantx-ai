# QUANTX AI — Institutional-Grade Financial Market Intelligence & Simulated Paper-Trading Platform

[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?style=flat&logo=FastAPI&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19.0+-61DAFB.svg?style=flat&logo=React&logoColor=black)](https://react.dev)
[![TradingView](https://img.shields.io/badge/Lightweight--Charts-5.3+-2962FF.svg?style=flat)](https://tradingview.github.io/lightweight-charts/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1+-D71F00.svg?style=flat)](https://www.sqlalchemy.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**QUANTX AI** is a full-stack financial market analytics, machine learning price forecasting, and virtual paper-trading terminal. It pairs an asynchronous **FastAPI** backend and **SQLAlchemy** ORM persistence with a high-performance **React 19** frontend featuring TradingView's GPU-accelerated **Lightweight Charts** canvas engine.

## Start on Windows

Extract the entire ZIP, open the QuantX folder and double-click **Start QuantX.cmd**. The launcher uses Python 3.11 or newer and the included React build. On the first run it creates a local environment and installs the backend dependencies. Leave the window open while using QuantX. It opens the dashboard after both the frontend and the API pass a readiness check. Press Ctrl+C to stop. If another program occupies port 3000 or 8000, the launcher shows the affected port and exits.

## Run the live terminal

Start the backend and open **Terminal → Live market**. It streams BTCUSDT, ETHUSDT and SOLUSDT from the Binance public spot feed. Select a symbol to see its one-minute candles, latest price, provider and timestamp. The chart loads up to 180 historical minutes and applies incoming bar updates. A dropped connection reconnects automatically. When the quote is old or the provider is unavailable, the terminal shows its current state. **History & scenarios** opens the original multi-interval analytics screen.

**US stocks.** AAPL, NVDA, TSLA and MSFT use the Alpaca IEX feed. Copy `backend/.env.example` to `backend/.env` and set `ALPACA_API_KEY` and `ALPACA_API_SECRET` to keys with IEX market-data access. For a Python launch, start the backend from the backend directory. For Docker, run the following from the project root:

```sh
docker compose --env-file backend/.env up --build
```

Crypto-only Docker launch: `docker compose up --build`. Use one backend worker per deployment to share the upstream subscription across browser clients. Browser credentials are unnecessary. Stock events depend on trading activity on IEX. The last update timestamp is visible throughout.

**Indian stocks (NSE).** `RELIANCE.NS`, `TCS.NS`, and `INFY.NS` work out of the box using Yahoo Finance (`INR`, `₹`, `Asia/Kolkata` / IST) and the Indian exchange calendar (`XBOM`, 09:15–15:30 IST) for daily forecasts. Because Yahoo Finance does not provide a real-time WebSocket stream, the terminal honestly labels the NSE feed as **Delayed** during market hours (1-minute snapshots polled every 30 seconds) or **Historical** after the close. True tick-by-tick NSE live streaming would require configuring a licensed Indian broker feed key (such as Zerodha Kite or Upstox) on the backend.

**Prediction range & market-condition scorecard.** Every forecast pairs the predicted close with an estimated 80% prediction range computed from past out-of-sample validation errors available at the forecast date (frozen with the forecast so later candles never change it). Observed coverage is reported in plain language (e.g., *“Actual close fell inside the range on X of the last Y scored forecasts.”*) or marked as calibrating when fewer than 5 scored samples exist. Scorecards split results into **All**, **Trending**, **Sideways**, and **High Volatility** (High Volatility checked first: 10-session return std > 1.25× 60-session baseline; Trending: close ≥ 2.0% from its 20-session SMA; Sideways otherwise), keeping live and historical replay results separate.

**Daily forecast log.** Leave the backend running. It checks every 45 seconds, with a one-minute publication delay and a ten-minute window after each session closes. Crypto sessions end at 00:00 UTC. Stock sessions follow the US exchange calendar, including holidays and early closes. Stock model inputs use regular-session IEX bars, built from 15-minute bars with the opening and final intervals present. The Ridge model only receives completed sessions through the forecast origin. QuantX skips a forecast if the provider bars or a usable prediction are unavailable.

Each saved row contains its actual lock time, origin, target session, model version, forecast and previous-close baseline. The next completed target bar supplies the actual price and the two errors. A restart recovers pending scores. Missed forecast windows stay empty. The live log and historical replay use separate tables and data sources. Keep the database or Docker volume to preserve the log.

## Play Forecast Replay

Open **Forecast Replay** in the QuantX navigation. Choose an AAPL session or **Surprise me**, inspect the last 30 daily candles, and enter the next closing price. The reveal ranks your guess, QuantX and the previous close by absolute dollar error. A saved round resumes when you return to the tab. Each round accepts one guess. The scorecard includes the model’s biggest miss for a repeatable demo.

| Method | Mean absolute error per share |
| --- | ---: |
| Original uploaded price-level RidgeCV | $34.5465 |
| Updated next-return Ridge | $2.4692 |
| Previous close | $2.4648 |

These retrospective results use the last 100 next-session closes in the bundled AAPL CSV, July 24 through December 12, 2025. Both models were evaluated over identical rolling cutoffs. QuantX was closer on 56 sessions, the baseline on 43, with one tie. Average error includes the size of each miss. The CSV is a single historical snapshot. This comparison evaluates that snapshot and does not measure live trading performance or profitability.

The updated model standardizes seven trailing candle features and fits Ridge with a fixed penalty of 100 to next-session returns. A chronological holdout provides the terminal’s directional hit rate. For each replay cutoff the model refits on every label available by that close. The server stores frozen forecasts in integer cents alongside the model version and dataset hash. It withholds each round’s forecast and outcome until the guess is recorded. The included ledger also allows replay without a market-data connection. From the backend directory, rebuild it after an intentional model or dataset change with `python -m app.services.replay_service` and restart the server.

**Quick local demo.** In the extracted project folder, run `docker compose up --build`, then open `http://localhost:3000`. For a Python-only launch, install the backend dependencies and run the API as shown below. In a second terminal at the extracted project root, run `python -m http.server 3000 --bind 127.0.0.1 --directory frontend/build`. The ZIP includes the compiled React app. Stop any older project instance occupying ports 3000 or 8000 before launching this copy.

---

## 🌟 Key Platform Modules

### 1. High-Performance Financial Terminal
- **Interactive Candlestick Engine**: Render thousands of k-lines with smooth 60 FPS panning, zooming, and crosshair tracking powered by TradingView's `lightweight-charts`.
- **Multi-Timeframe Analysis**: Instant switching between `15m`, `1h`, `4h`, `1d`, and `1w` intervals with date spans from `1M` to `5Y`.
- **Live Market Feeds**: Aggregates cryptocurrency data from Binance Public REST/WebSockets and equity data from Yahoo Finance with an in-memory 15-second TTL cache.
- **Dynamic OHLC Status Bar**: Real-time inspection of open, high, low, close, percentage change, and intraday amplitude.

### 2. Walk-Forward Machine Learning Forecasting
- **No-Lookahead Machine Learning**: Uses chronological walk-forward validation (80/20 train/validation split) rather than randomized shuffle splits.
- **Multi-Factor Feature Pipeline**: Extracts lagged returns, intraday volatility ratios, moving average divergences, and candlestick wick asymmetries (shadow pressure).
- **Directional accuracy** shows the measured fraction of correct up/down/flat forecasts on a chronological holdout, together with its sample count and history source.
- **Interactive Scenario Simulator**: Click any historical candle on the chart or enter hypothetical OHLC values to run instant predictive simulations.

### 3. Quantitative Technical Analysis & Signals
- **Indicator Suite**: Real-time calculations of SMA (5, 10, 20, 50), EMA (12, 26), Wilder RSI (14), MACD (12, 26, 9), Bollinger Bands (20, 2σ), and ATR (14).
- **Composite Signal Engine**: Generates BUY, SELL, or HOLD recommendations based on multi-factor quantitative scores with risk classification.

### 4. Virtual Paper Trading System
- **Risk-Free Simulated Brokerage**: Start with **$100,000.00 USD** in virtual buying power.
- **Realistic Execution**: Simulates market and limit orders with modeled slippage (0.05%) and commission fees (0.10%).
- **Position & Balance Management**: Real-time mark-to-market valuations, average entry price calculations, and realized/unrealized P&L tracking.
- **Account Reset**: Single-click virtual account reset to re-test trading strategies.

### 5. Algorithmic Strategy Backtesting
- **Strategy Library**: Test SMA Crossovers, RSI Mean Reversion, and MACD Trend strategies across historical market data.
- **Comprehensive Scorecard**: Computes Total Return %, Benchmark Return %, Sharpe Ratio, Maximum Drawdown %, Win Rate %, and Profit Factor.
- **Interactive Equity Curve**: Compares strategy performance over time against the benchmark buy & hold curve.

### 6. AI Market Research Assistant
- **Automated Market Briefings**: Synthesizes macro trends, technical indicators, forecast targets, and risk conditions into factual executive summaries.
- **Zero-Config Offline Operation**: Fully functional out-of-the-box using algorithmic intelligence, with optional LLM API key support for enriched summaries.

---

## 🛠️ Architecture Overview

```
                                  ┌────────────────────────────────────────┐
                                  │           Browser Client               │
                                  │      React 19 + CRA + Tailwind         │
                                  │  TradingView Charts + fetch            │
                                  └──────────────────┬─────────────────────┘
                                                     │ HTTP / WebSocket
                                                     ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       FastAPI Backend Service                                           │
│                                                                                                         │
│  ┌───────────────────────┐   ┌────────────────────────┐   ┌───────────────────┐   ┌──────────────────┐  │
│  │    Market Data Engine │   │  ML Prediction Engine  │   │  Technical Engine │   │   Signal Engine  │  │
│  │ (Binance WS/REST,     │   │ (Feature Engineering,  │   │ (SMA, EMA, RSI,   │   │ (Configurable    │  │
│  │  Yahoo, Normalizer)   │   │  Ridge on returns)     │   │  MACD, ATR, BB)   │   │  Multi-Factor)   │  │
│  └───────────┬───────────┘   └───────────┬────────────┘   └─────────┬─────────┘   └────────┬─────────┘  │
│              │                           │                          │                      │            │
│  ┌───────────┴───────────┐   ┌───────────┴────────────┐   ┌─────────┴─────────┐   ┌────────┴─────────┐  │
│  │   Paper Trading Core  │   │  Backtesting Engine    │   │ Portfolio Manager │   │ AI Assistant     │  │
│  │ (Virtual Balances,    │   │ (Walk-forward, Slippage│   │ (P&L Analytics,   │   │ (Market Context, │  │
│  │  Orders, Risk Checks) │   │  Metrics, Drawdown)    │   │  Allocations)     │   │  Factual Synthesis│ │
│  └───────────┬───────────┘   └───────────┬────────────┘   └─────────┬─────────┘   └────────┬─────────┘  │
│              │                           │                          │                      │            │
│  ┌───────────┴───────────────────────────┴──────────────────────────┴──────────────────────┴─────────┐  │
│  │                                  Database & Storage Layer                                         │  │
│  │           PostgreSQL / SQLite via SQLAlchemy ORM (Assets, Orders, Positions, Trades, Backtests)   │  │
│  │           In-Memory Caching Layer (High-speed market k-line caching with 15s TTL)                 │  │
│  └───────────────────────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start Guide

### Prerequisites
- **Python**: 3.11+ (tested on Python 3.13)
- **Node.js**: 18+ (tested on Node v24)
- **Git**

---

### 1. Backend Setup

```bash
# 1. Navigate to the backend directory
cd backend

# 2. (Optional) Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the FastAPI development server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*The interactive API documentation is available at: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).*

---

### 2. Frontend Setup

Open a second terminal window:

```bash
# 1. Navigate to the frontend directory
cd frontend

# 2. Install Node dependencies
npm ci

# 3. Start the React development server
npm start
```
*The web application will open automatically at: [http://localhost:3000](http://localhost:3000).*

---

### 3. Docker Deployment (Optional)

Run the entire platform with a single command:

```bash
docker compose up --build
```

---

## 🧪 Automated Testing

### Backend tests
```bash
python -m pytest backend/tests -v
```

### Frontend React Component Tests (Passing)
```bash
npm test --prefix frontend -- --watchAll=false
```

---

## 🛡️ Disclaimer

QUANTX AI is an educational and analytical paper-trading platform. **All trades, balances, positions, and orders are 100% simulated.** This platform does not connect to real brokerage accounts or execute actual financial transactions. Predictions and technical indicators are analytical estimates and do not constitute financial advice.
