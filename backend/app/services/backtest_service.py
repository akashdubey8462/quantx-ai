from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from uuid import uuid4
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.backtest import BacktestChallenge
from app.schemas.backtest import (
    BacktestRequest,
    BacktestResponse,
    BacktestTradeItem,
    BacktestEquityPoint,
    ChallengeSetupRequest,
    ChallengeSetupResponse,
    ChallengeRevealRequest,
    ChallengeRevealResponse,
)
from app.schemas.market_data import CandleItem
from app.services.market_data_service import MarketDataService
from app.services.technical_analysis_service import RSI_OVERBOUGHT, RSI_OVERSOLD


def _max_drawdown_pct(series: List[float]) -> float:
    if not series:
        return 0.0
    peak = series[0]
    max_dd = 0.0
    for eq in series:
        if eq > peak:
            peak = eq
        if peak > 0:
            dd = (peak - eq) / peak * 100.0
            if dd > max_dd:
                max_dd = dd
    return max_dd


def _generate_causal_signals(close: pd.Series, strategy: str, parameters: Optional[Dict[str, Any]]) -> np.ndarray:
    """Generate causal 0/1 long signals where index i depends strictly on bars <= i."""
    strat = strategy.upper()
    if strat == "SMA_CROSSOVER":
        fast_p = parameters.get("fast_period", 5) if parameters else 5
        slow_p = parameters.get("slow_period", 20) if parameters else 20
        fast_ma = close.rolling(fast_p).mean()
        slow_ma = close.rolling(slow_p).mean()
        return np.where(fast_ma > slow_ma, 1, 0)
    if strat == "RSI_MOMENTUM":
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / (loss + 1e-9)
        rsi = 100 - (100 / (1 + rs))
        pos = 0
        sig_list = []
        for r in rsi:
            if pd.notna(r):
                if r < RSI_OVERSOLD:
                    pos = 1
                elif r > RSI_OVERBOUGHT:
                    pos = 0
            sig_list.append(pos)
        return np.array(sig_list)

    # Default: MACD Trend Strategy
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    return np.where(macd > signal, 1, 0)


class BacktestService:
    @classmethod
    def simulate_candles(
        cls,
        candles: List[CandleItem],
        symbol: str,
        strategy: str,
        requested_interval: str,
        returned_interval: str,
        interval_note: Optional[str],
        initial_capital: float,
        parameters: Optional[Dict[str, Any]] = None,
        warmup_count: int = 0,
    ) -> BacktestResponse:
        if len(candles) - warmup_count < 20:
            raise ValueError(f"Insufficient historical candles ({len(candles) - warmup_count}) to run backtest simulation.")

        meta = MarketDataService.get_asset_meta(symbol)
        df = pd.DataFrame([{
            "time": c.time,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
        } for c in candles])
        df = df.sort_values("time").reset_index(drop=True)

        close = df["close"]
        time_col = df["time"]
        signals = _generate_causal_signals(close, strategy, parameters)

        sim_df = df.iloc[warmup_count:].reset_index(drop=True)
        sim_signals = signals[warmup_count:]

        cash = float(initial_capital)
        position_qty = 0.0
        equity_curve: List[BacktestEquityPoint] = []
        trades: List[BacktestTradeItem] = []

        entry_price = 0.0
        entry_ref_price = 0.0
        entry_fee = 0.0
        entry_slippage = 0.0
        entry_time = 0

        fee_rate = settings.SIMULATED_COMMISSION_RATE
        slippage_rate = settings.SIMULATED_SLIPPAGE_RATE
        benchmark_initial_price = float(sim_df["close"].iloc[0])

        for i in range(len(sim_df)):
            t = int(sim_df["time"].iloc[i])
            c_price = float(sim_df["close"].iloc[i])
            sig = int(sim_signals[i]) if i < len(sim_signals) else 0

            # Execute Buy
            if sig == 1 and position_qty == 0.0:
                exec_price = c_price * (1.0 + slippage_rate)
                investable = cash * 0.98
                entry_fee = investable * fee_rate
                position_qty = (investable - entry_fee) / exec_price
                cash -= investable
                entry_price = exec_price
                entry_ref_price = c_price
                entry_slippage = position_qty * (exec_price - c_price)
                entry_time = t

            # Execute Sell
            elif sig == 0 and position_qty > 0.0:
                exec_price = c_price * (1.0 - slippage_rate)
                proceeds = position_qty * exec_price
                exit_fee = proceeds * fee_rate
                net_proceeds = proceeds - exit_fee
                cash += net_proceeds

                exit_slippage = position_qty * (c_price - exec_price)
                slippage_cost = entry_slippage + exit_slippage
                gross_pnl = position_qty * (c_price - entry_ref_price)
                trade_net_pnl = net_proceeds - (position_qty * entry_price) - entry_fee
                trade_pnl_pct = (trade_net_pnl / (position_qty * entry_price + entry_fee)) * 100.0

                trades.append(BacktestTradeItem(
                    entry_time=entry_time,
                    exit_time=t,
                    side="BUY",
                    entry_price=round(entry_price, 2),
                    exit_price=round(exec_price, 2),
                    quantity=round(position_qty, 4),
                    gross_pnl=round(gross_pnl, 2),
                    entry_fee=round(entry_fee, 2),
                    exit_fee=round(exit_fee, 2),
                    fee=round(entry_fee + exit_fee, 2),
                    slippage_cost=round(slippage_cost, 2),
                    pnl=round(trade_net_pnl, 2),
                    pnl_pct=round(trade_pnl_pct, 2),
                    forced_close=False,
                ))
                position_qty = 0.0
                entry_fee = 0.0
                entry_slippage = 0.0

            # Mark to market equity
            total_equity = cash + (position_qty * c_price)
            benchmark_equity = initial_capital * (c_price / benchmark_initial_price)
            equity_curve.append(BacktestEquityPoint(
                time=t,
                equity=round(total_equity, 2),
                benchmark_equity=round(benchmark_equity, 2),
            ))

        # Close any lingering open position at the final close so every trade cost is reconciled once
        if position_qty > 0.0:
            c_price = float(sim_df["close"].iloc[-1])
            final_price = c_price * (1.0 - slippage_rate)
            proceeds = position_qty * final_price
            exit_fee = proceeds * fee_rate
            net_proceeds = proceeds - exit_fee
            cash += net_proceeds

            exit_slippage = position_qty * (c_price - final_price)
            slippage_cost = entry_slippage + exit_slippage
            gross_pnl = position_qty * (c_price - entry_ref_price)
            trade_net_pnl = net_proceeds - (position_qty * entry_price) - entry_fee
            trade_pnl_pct = (trade_net_pnl / (position_qty * entry_price + entry_fee)) * 100.0

            trades.append(BacktestTradeItem(
                entry_time=entry_time,
                exit_time=int(sim_df["time"].iloc[-1]),
                side="BUY",
                entry_price=round(entry_price, 2),
                exit_price=round(final_price, 2),
                quantity=round(position_qty, 4),
                gross_pnl=round(gross_pnl, 2),
                entry_fee=round(entry_fee, 2),
                exit_fee=round(exit_fee, 2),
                fee=round(entry_fee + exit_fee, 2),
                slippage_cost=round(slippage_cost, 2),
                pnl=round(trade_net_pnl, 2),
                pnl_pct=round(trade_pnl_pct, 2),
                forced_close=True,
            ))
            # Update final equity point to reflect exit fee/slippage after closing
            equity_curve[-1] = BacktestEquityPoint(
                time=equity_curve[-1].time,
                equity=round(cash, 2),
                benchmark_equity=equity_curve[-1].benchmark_equity,
            )

        final_capital = cash
        total_return_pct = ((final_capital - initial_capital) / initial_capital) * 100.0
        benchmark_return_pct = ((float(sim_df["close"].iloc[-1]) - benchmark_initial_price) / benchmark_initial_price) * 100.0

        total_net_trade_pnl = round(sum(tr.pnl for tr in trades), 2)
        total_entry_fees = round(sum(tr.entry_fee for tr in trades), 2)
        total_exit_fees = round(sum(tr.exit_fee for tr in trades), 2)
        total_fees = round(total_entry_fees + total_exit_fees, 2)
        total_slippage_cost = round(sum(tr.slippage_cost for tr in trades), 2)

        profitable_trades = [tr for tr in trades if tr.pnl > 0]
        losing_trades = [tr for tr in trades if tr.pnl <= 0]
        win_rate = (len(profitable_trades) / len(trades) * 100.0) if trades else 0.0

        gross_profit = sum(tr.pnl for tr in profitable_trades)
        gross_loss = abs(sum(tr.pnl for tr in losing_trades))
        profit_factor = round(gross_profit / (gross_loss + 1e-9), 2) if gross_loss > 0 else 1.0

        max_dd = _max_drawdown_pct([pt.equity for pt in equity_curve])
        benchmark_max_dd = _max_drawdown_pct([pt.benchmark_equity for pt in equity_curve])

        daily_returns = pd.Series([pt.equity for pt in equity_curve]).pct_change().dropna()
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            sharpe = float((daily_returns.mean() / daily_returns.std()) * np.sqrt(252))
        else:
            sharpe = 0.0

        start_date = datetime.fromtimestamp(int(sim_df["time"].iloc[0]), timezone.utc).date().isoformat()
        end_date = datetime.fromtimestamp(int(sim_df["time"].iloc[-1]), timezone.utc).date().isoformat()

        return BacktestResponse(
            strategy_name=strategy,
            symbol=symbol,
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            interval=returned_interval,
            requested_interval=requested_interval,
            interval_note=interval_note,
            start_date=start_date,
            end_date=end_date,
            candles_count=len(sim_df),
            initial_capital=round(initial_capital, 2),
            final_capital=round(final_capital, 2),
            total_net_trade_pnl=total_net_trade_pnl,
            total_entry_fees=total_entry_fees,
            total_exit_fees=total_exit_fees,
            total_fees=total_fees,
            total_slippage_cost=total_slippage_cost,
            open_position_value=0.0,
            total_return_pct=round(total_return_pct, 2),
            benchmark_return_pct=round(benchmark_return_pct, 2),
            benchmark_max_drawdown_pct=round(benchmark_max_dd, 2),
            sharpe_ratio=round(sharpe, 2),
            max_drawdown_pct=round(max_dd, 2),
            win_rate_pct=round(win_rate, 1),
            total_trades=len(trades),
            profitable_trades=len(profitable_trades),
            losing_trades=len(losing_trades),
            profit_factor=profit_factor,
            rsi_thresholds={"oversold": RSI_OVERSOLD, "overbought": RSI_OVERBOUGHT} if strategy.upper() == "RSI_MOMENTUM" else None,
            equity_curve=equity_curve,
            trades=trades,
        )

    @classmethod
    async def run_backtest(cls, req: BacktestRequest) -> BacktestResponse:
        candles_res = await MarketDataService.get_candles(
            symbol=req.symbol,
            interval=req.interval,
            range_str=req.range,
        )
        candles = candles_res.candles
        if len(candles) < 30:
            raise ValueError(f"Insufficient historical candles ({len(candles)}) to run backtest simulation.")
        return cls.simulate_candles(
            candles=candles,
            symbol=req.symbol,
            strategy=req.strategy,
            requested_interval=req.interval,
            returned_interval=candles_res.interval,
            interval_note=candles_res.interval_note,
            initial_capital=req.initial_capital,
            parameters=req.parameters,
        )

    @classmethod
    async def setup_challenge(cls, db: Session, req: ChallengeSetupRequest) -> ChallengeSetupResponse:
        candles_res = await MarketDataService.get_candles(symbol=req.symbol, interval="1d", range_str=req.range)
        candles = sorted(candles_res.candles, key=lambda c: c.time)
        if len(candles) < 60:
            raise ValueError(f"Need at least 60 daily candles for Unseen Data Challenge (got {len(candles)}).")

        split_idx = int(len(candles) * 0.6)
        earlier = candles[:split_idx]
        unseen_count = len(candles) - split_idx
        split_time = int(candles[split_idx].time)

        # Check if this unseen window was already revealed previously -> repeat attempts marked practice
        already_revealed = db.query(BacktestChallenge).filter(
            BacktestChallenge.symbol == req.symbol,
            BacktestChallenge.range_str == req.range,
            BacktestChallenge.split_time == split_time,
            BacktestChallenge.is_revealed == True,
        ).first() is not None

        earlier_res = cls.simulate_candles(
            candles=earlier,
            symbol=req.symbol,
            strategy=req.strategy,
            requested_interval="1d",
            returned_interval=candles_res.interval,
            interval_note=candles_res.interval_note,
            initial_capital=req.initial_capital,
            parameters=req.parameters,
            warmup_count=0,
        )

        cid = uuid4().hex
        record = BacktestChallenge(
            challenge_id=cid,
            symbol=req.symbol,
            range_str=req.range,
            interval="1d",
            initial_capital=req.initial_capital,
            strategy_name=req.strategy,
            parameters_json=req.parameters,
            split_time=split_time,
            is_locked=False,
            is_revealed=False,
            is_practice=already_revealed,
        )
        db.add(record)
        db.commit()

        return ChallengeSetupResponse(
            challenge_id=cid,
            symbol=req.symbol,
            strategy_name=req.strategy,
            range=req.range,
            earlier_start=earlier_res.start_date,
            earlier_end=earlier_res.end_date,
            earlier_candles_count=len(earlier),
            unseen_candles_count=unseen_count,
            is_practice=already_revealed,
            earlier_result=earlier_res,
        )

    @classmethod
    async def reveal_challenge(cls, db: Session, req: ChallengeRevealRequest) -> ChallengeRevealResponse:
        row = db.query(BacktestChallenge).filter(BacktestChallenge.challenge_id == req.challenge_id).first()
        if not row:
            raise ValueError("Challenge not found. Start a new challenge on the earlier period.")

        candles_res = await MarketDataService.get_candles(symbol=row.symbol, interval="1d", range_str=row.range_str)
        candles = sorted(candles_res.candles, key=lambda c: c.time)

        earlier = [c for c in candles if c.time < row.split_time]
        unseen = [c for c in candles if c.time >= row.split_time]
        if len(earlier) < 30 or len(unseen) < 20:
            raise ValueError("Insufficient history around the challenge split boundary.")

        # Re-check whether a different attempt already revealed this window before this row
        prior_reveal = db.query(BacktestChallenge).filter(
            BacktestChallenge.symbol == row.symbol,
            BacktestChallenge.range_str == row.range_str,
            BacktestChallenge.split_time == row.split_time,
            BacktestChallenge.is_revealed == True,
            BacktestChallenge.challenge_id != row.challenge_id,
        ).first() is not None

        if not row.is_revealed:
            row.is_locked = True
            row.is_revealed = True
            if prior_reveal:
                row.is_practice = True
            db.commit()
            db.refresh(row)

        earlier_res = cls.simulate_candles(
            candles=earlier,
            symbol=row.symbol,
            strategy=row.strategy_name,
            requested_interval="1d",
            returned_interval=candles_res.interval,
            interval_note=candles_res.interval_note,
            initial_capital=row.initial_capital,
            parameters=row.parameters_json,
            warmup_count=0,
        )
        # Causal warm-up uses earlier candles only as lookback history; trading starts at split_time.
        unseen_res = cls.simulate_candles(
            candles=earlier + unseen,
            symbol=row.symbol,
            strategy=row.strategy_name,
            requested_interval="1d",
            returned_interval=candles_res.interval,
            interval_note=candles_res.interval_note,
            initial_capital=row.initial_capital,
            parameters=row.parameters_json,
            warmup_count=len(earlier),
        )

        return ChallengeRevealResponse(
            challenge_id=row.challenge_id,
            symbol=row.symbol,
            strategy_name=row.strategy_name,
            locked=row.is_locked,
            is_practice=row.is_practice,
            unseen_start=unseen_res.start_date,
            unseen_end=unseen_res.end_date,
            earlier_result=earlier_res,
            unseen_result=unseen_res,
        )
