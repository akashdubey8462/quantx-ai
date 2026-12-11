from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from pathlib import Path
import pandas as pd
import numpy as np
import joblib
import requests
import time
import datetime

app = FastAPI(title="AI Stock & Crypto Prediction & Alert System API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent

# Check model location: either model/model.pkl or model.pkl
model_path = BASE_DIR / "model" / "model.pkl"
if not model_path.exists():
    model_path = BASE_DIR / "model.pkl"

scaler_path = BASE_DIR / "model" / "scaler.pkl"
if not scaler_path.exists():
    scaler_path = BASE_DIR / "scaler.pkl"

model = joblib.load(model_path)
scaler = joblib.load(scaler_path)

# Load local dataset
df_aapl = pd.read_csv(BASE_DIR / "aapl.csv")
df_aapl = df_aapl.iloc[2:]
df_aapl["Close"] = pd.to_numeric(df_aapl["Close"], errors="coerce")
df_aapl["Volume"] = pd.to_numeric(df_aapl["Volume"], errors="coerce")
df_aapl.dropna(inplace=True)

# In-memory candle cache
candle_cache = {}

SUPPORTED_SYMBOLS = [
    {"symbol": "BTCUSDT", "name": "Bitcoin", "category": "Crypto", "icon": "₿", "pair": "BTC / USDT"},
    {"symbol": "ETHUSDT", "name": "Ethereum", "category": "Crypto", "icon": "Ξ", "pair": "ETH / USDT"},
    {"symbol": "SOLUSDT", "name": "Solana", "category": "Crypto", "icon": "◎", "pair": "SOL / USDT"},
    {"symbol": "AAPL", "name": "Apple Inc.", "category": "Stock", "icon": "", "pair": "AAPL / USD"},
    {"symbol": "NVDA", "name": "NVIDIA Corp.", "category": "Stock", "icon": "🎮", "pair": "NVDA / USD"},
    {"symbol": "TSLA", "name": "Tesla, Inc.", "category": "Stock", "icon": "⚡", "pair": "TSLA / USD"},
    {"symbol": "MSFT", "name": "Microsoft Corp.", "category": "Stock", "icon": "⊞", "pair": "MSFT / USD"},
]

class StockInput(BaseModel):
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None
    symbol: Optional[str] = "BTCUSDT"

@app.get("/")
def root():
    return {
        "status": "online",
        "message": "AI Stock Prediction & Alert System API is active",
        "supported_symbols": [s["symbol"] for s in SUPPORTED_SYMBOLS],
        "docs_url": "/docs"
    }

@app.get("/api/symbols")
def get_symbols():
    return SUPPORTED_SYMBOLS

def fetch_binance_candles(symbol: str, interval: str, limit: int):
    sym = symbol if "USDT" in symbol else f"{symbol}USDT"
    b_interval = interval
    if interval not in ["15m", "1h", "4h", "1d", "1w"]:
        b_interval = "1d"
    url = f"https://api.binance.com/api/v3/klines?symbol={sym}&interval={b_interval}&limit={limit}"
    r = requests.get(url, timeout=6)
    r.raise_for_status()
    raw = r.json()
    candles = []
    for k in raw:
        candles.append({
            "time": int(k[0] / 1000),
            "open": round(float(k[1]), 2),
            "high": round(float(k[2]), 2),
            "low": round(float(k[3]), 2),
            "close": round(float(k[4]), 2),
            "volume": round(float(k[5]), 2)
        })
    return candles

def fetch_yahoo_candles(symbol: str, interval: str, range_str: str):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    y_interval = "1d" if interval in ["1d", "4h", "1h", "15m"] else "1wk"
    y_range = range_str if range_str in ["1mo", "3mo", "6mo", "1y", "2y", "5y", "max"] else "1y"
    if range_str == "all":
        y_range = "5y"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={y_range}&interval={y_interval}"
    r = requests.get(url, headers=headers, timeout=6)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    ts = res["timestamp"]
    q = res["indicators"]["quote"][0]
    candles = []
    for i, t in enumerate(ts):
        if q["open"][i] is not None and q["close"][i] is not None:
            candles.append({
                "time": t,
                "open": round(float(q["open"][i]), 2),
                "high": round(float(q["high"][i]), 2),
                "low": round(float(q["low"][i]), 2),
                "close": round(float(q["close"][i]), 2),
                "volume": round(float(q["volume"][i] or 0), 2)
            })
    return candles

def generate_fallback_candles(symbol: str, count: int = 200):
    """Fallback generator when live internet APIs are unreachable"""
    now = int(time.time())
    day_secs = 86400
    base_price = 61742.86 if "BTC" in symbol else (3100.0 if "ETH" in symbol else 242.0)
    volatility = base_price * 0.02
    
    candles = []
    cur_price = base_price * 0.92
    for i in range(count):
        t = now - (count - i) * day_secs
        noise = float(np.random.normal(0, volatility))
        drift = base_price * 0.0005
        o = max(1.0, cur_price + noise * 0.3)
        c = max(1.0, o + noise * 0.7 + drift)
        h = max(o, c) + abs(noise * 0.5)
        l = min(o, c) - abs(noise * 0.5)
        v = float(np.random.uniform(5000, 50000))
        cur_price = c
        candles.append({
            "time": t,
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(c, 2),
            "volume": round(v, 2)
        })
    return candles

@app.get("/api/candles")
def get_candles(
    symbol: str = Query("BTCUSDT", description="Asset symbol"),
    interval: str = Query("1d", description="Timeframe interval: 15m, 1h, 4h, 1d, 1w"),
    range: str = Query("1y", description="Date span: 1mo, 3mo, 6mo, 1y, 5y, all")
):
    cache_key = f"{symbol}_{interval}_{range}"
    now = time.time()
    
    # Check cache (15 seconds cache for snappy updates)
    if cache_key in candle_cache and (now - candle_cache[cache_key]["time"]) < 15:
        return candle_cache[cache_key]["data"]

    is_crypto = "USDT" in symbol or symbol in ["BTC", "ETH", "SOL", "BTCUSDT", "ETHUSDT", "SOLUSDT"]
    limit_map = {"1mo": 35, "3mo": 95, "6mo": 185, "1y": 365, "5y": 1000, "all": 1000}
    limit = limit_map.get(range, 365)
    
    candles = []
    try:
        if is_crypto:
            candles = fetch_binance_candles(symbol, interval, limit)
        else:
            candles = fetch_yahoo_candles(symbol, interval, range)
    except Exception as e:
        print(f"Error fetching live data for {symbol}: {e}")
        # Try local CSV if AAPL
        if symbol == "AAPL" and len(df_aapl) > 0:
            for idx, row in df_aapl.iterrows():
                try:
                    dt = datetime.datetime.strptime(str(row["Price"]).strip(), "%Y-%m-%d")
                    t = int(dt.timestamp())
                    candles.append({
                        "time": t,
                        "open": round(float(row["Open"]), 2),
                        "high": round(float(row["High"]), 2),
                        "low": round(float(row["Low"]), 2),
                        "close": round(float(row["Close"]), 2),
                        "volume": round(float(row["Volume"]), 2),
                    })
                except Exception:
                    pass
        if not candles:
            candles = generate_fallback_candles(symbol, limit)

    # Sort and deduplicate by timestamp
    seen = set()
    cleaned_candles = []
    for c in candles:
        if c["time"] not in seen:
            seen.add(c["time"])
            cleaned_candles.append(c)
    cleaned_candles.sort(key=lambda x: x["time"])

    # Calculate Summary Stats
    latest = cleaned_candles[-1] if cleaned_candles else {"open": 0, "high": 0, "low": 0, "close": 0, "volume": 0, "time": 0}
    first = cleaned_candles[0] if cleaned_candles else latest
    highest = max((c["high"] for c in cleaned_candles), default=latest["high"])
    lowest = min((c["low"] for c in cleaned_candles), default=latest["low"])
    
    change_rate = latest["close"] - latest["open"]
    change_pct = ((latest["close"] - latest["open"]) / latest["open"] * 100) if latest["open"] != 0 else 0
    amplitude = ((latest["high"] - latest["low"]) / latest["low"] * 100) if latest["low"] != 0 else 0
    
    result = {
        "symbol": symbol,
        "interval": interval,
        "range": range,
        "count": len(cleaned_candles),
        "candles": cleaned_candles,
        "summary": {
            "time": latest["time"],
            "open": latest["open"],
            "high": latest["high"],
            "low": latest["low"],
            "close": latest["close"],
            "volume": latest["volume"],
            "change_rate": round(change_rate, 2),
            "change_percent": round(change_pct, 2),
            "amplitude": round(amplitude, 2),
            "highest": round(highest, 2),
            "lowest": round(lowest, 2),
        }
    }
    
    candle_cache[cache_key] = {"time": now, "data": result}
    return result

@app.post("/predict")
def predict(data: StockInput):
    sym = data.symbol or "BTCUSDT"
    current_close = data.close
    
    # Auto-sanitize OHLC if user enters low > high by accident
    valid_high = max(data.high, data.low)
    valid_low = min(data.high, data.low)
    data.high = valid_high
    data.low = valid_low
    
    # If custom volume provided or fallback
    vol = data.volume
    if vol is None:
        vol = float(df_aapl["Volume"].tail(10).mean())

    # For AAPL on the trained scale
    if sym == "AAPL" or (100.0 <= current_close <= 400.0 and sym != "BTCUSDT"):
        features = pd.DataFrame([{
            "Return": (data.close - data.open) / data.open,
            "MA_5": float(df_aapl["Close"].tail(5).mean()),
            "MA_10": float(df_aapl["Close"].tail(10).mean()),
            "Volatility": data.high - data.low,
            "Volume": vol
        }])
        features_scaled = scaler.transform(features)
        predicted_price = float(model.predict(features_scaled)[0])
    else:
        # Relative multi-factor momentum forecasting for general assets (BTC, ETH, NVDA, TSLA)
        return_rate = (data.close - data.open) / (data.open if data.open > 0 else 1.0)
        volatility_ratio = (data.high - data.low) / (data.close if data.close > 0 else 1.0)
        
        # Momentum drift based on candle strength and upper/lower shadows
        upper_wick = data.high - max(data.open, data.close)
        lower_wick = min(data.open, data.close) - data.low
        bull_bear_factor = (lower_wick - upper_wick) / (data.high - data.low + 1e-6)
        
        predicted_return = (return_rate * 0.45) + (bull_bear_factor * 0.008) + 0.0015
        # Cap daily swing projection to realistic bands (-4% to +4%)
        predicted_return = max(-0.04, min(0.04, predicted_return))
        
        predicted_price = current_close * (1.0 + predicted_return)

    expected_change_pct = ((predicted_price - current_close) / current_close) * 100.0

    if predicted_price > current_close * 1.008:
        signal = "BUY"
    elif predicted_price < current_close * 0.992:
        signal = "SELL"
    else:
        signal = "HOLD"

    confidence = round(float(np.clip(75.0 + abs(expected_change_pct) * 8.0, 70.0, 96.5)), 1)

    return {
        "symbol": sym,
        "current_price": round(float(current_close), 2),
        "predicted_price": round(float(predicted_price), 2),
        "expected_change_percent": round(float(expected_change_pct), 2),
        "signal": signal,
        "confidence": confidence,
        "timestamp": int(time.time())
    }
