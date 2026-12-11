import time
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.paper_trading import PaperAccount, Order, Position, Trade
from app.schemas.paper_trading import (
    OrderCreate,
    OrderResponse,
    PositionResponse,
    AccountSummaryResponse,
    ClosedJournalItem,
    ReasonSummaryItem,
    PaperJournalResponse,
)
from app.services.market_data_service import MarketDataService
from app.services.ml_prediction_service import MLPredictionService
from app.core.config import settings

REASON_LABELS = {
    "model_signal": "Model signal",
    "my_analysis": "My analysis",
    "practice": "Practice",
    "unspecified": "Unspecified (legacy / none)",
}


def _normalize_reason(reason: Optional[str]) -> Optional[str]:
    if not reason:
        return None
    cleaned = reason.strip().lower().replace(" ", "_")
    aliases = {
        "model_signal": "model_signal",
        "model": "model_signal",
        "my_analysis": "my_analysis",
        "analysis": "my_analysis",
        "practice": "practice",
    }
    return aliases.get(cleaned, cleaned[:40])


def compute_closed_trade_cycles(trades: List[Trade], orders_by_id: Dict[int, Order] | None = None) -> List[Dict[str, Any]]:
    """Reconstruct closed trade cycles (handling partial exits and legacy rows) from chronological trades."""
    ordered = sorted(trades, key=lambda t: (t.timestamp, t.id))
    lots: Dict[str, Dict[str, Any]] = {}
    closed: List[Dict[str, Any]] = []

    for tr in ordered:
        sym = tr.symbol
        state = lots.setdefault(sym, {
            "qty": 0.0,
            "cost_usd": 0.0,
            "entry_fee_usd": 0.0,
            "quote_cost": 0.0,
            "reason": None,
            "reason_note": None,
            "forecast_price": None,
        })
        if tr.side == "BUY":
            state["qty"] += tr.quantity
            state["cost_usd"] += tr.quantity * tr.execution_price
            state["entry_fee_usd"] += tr.fee
            q_price = tr.quote_price if tr.quote_price is not None else tr.execution_price
            state["quote_cost"] += tr.quantity * q_price
            if tr.reason:
                state["reason"] = tr.reason
            if tr.reason_note:
                state["reason_note"] = tr.reason_note
            if orders_by_id and tr.order_id in orders_by_id and orders_by_id[tr.order_id].forecast_price is not None:
                state["forecast_price"] = orders_by_id[tr.order_id].forecast_price
        elif tr.side == "SELL" and state["qty"] > 0:
            sell_qty = min(tr.quantity, state["qty"])
            fraction = sell_qty / state["qty"]
            alloc_cost_usd = state["cost_usd"] * fraction
            alloc_entry_fee = state["entry_fee_usd"] * fraction
            alloc_quote_cost = state["quote_cost"] * fraction

            entry_usd = alloc_cost_usd / sell_qty
            entry_asset = alloc_quote_cost / sell_qty
            exit_usd = tr.execution_price
            exit_asset = tr.quote_price if tr.quote_price is not None else exit_usd

            if tr.realized_net_pnl_usd is not None:
                net_pnl = float(tr.realized_net_pnl_usd)
                total_fees = float(tr.total_cycle_fees_usd if tr.total_cycle_fees_usd is not None else (alloc_entry_fee + tr.fee))
            else:
                gross_proceeds = sell_qty * exit_usd
                net_pnl = (gross_proceeds - tr.fee) - (alloc_cost_usd + alloc_entry_fee)
                total_fees = alloc_entry_fee + tr.fee

            used_entry_usd = tr.entry_price_snapshot if tr.entry_price_snapshot is not None else entry_usd
            used_entry_asset = tr.entry_quote_price_snapshot if tr.entry_quote_price_snapshot is not None else entry_asset
            move_pct = ((exit_asset - used_entry_asset) / used_entry_asset * 100.0) if used_entry_asset > 0 else 0.0

            reason_key = tr.entry_reason_snapshot or tr.reason or state["reason"] or "unspecified"
            reason_note = tr.reason_note or state["reason_note"]
            forecast_price = state["forecast_price"]
            if forecast_price is None and orders_by_id and tr.order_id in orders_by_id:
                forecast_price = orders_by_id[tr.order_id].forecast_price

            closed.append({
                "trade_id": tr.id,
                "symbol": sym,
                "asset_currency": tr.quote_currency or MarketDataService.get_asset_meta(sym)["currency"],
                "reason": reason_key,
                "reason_label": REASON_LABELS.get(reason_key, reason_key.replace("_", " ").title()),
                "reason_note": reason_note,
                "quantity": round(sell_qty, 4),
                "entry_price_usd": round(used_entry_usd, 2),
                "exit_price_usd": round(exit_usd, 2),
                "entry_asset_price": round(used_entry_asset, 2),
                "exit_asset_price": round(exit_asset, 2),
                "price_move_pct": round(move_pct, 2),
                "total_fees_usd": round(total_fees, 2),
                "net_pnl_usd": round(net_pnl, 2),
                "forecast_price": forecast_price,
                "closed_at": tr.timestamp,
            })

            state["qty"] -= sell_qty
            state["cost_usd"] -= alloc_cost_usd
            state["entry_fee_usd"] -= alloc_entry_fee
            state["quote_cost"] -= alloc_quote_cost
            if state["qty"] <= 1e-6:
                state["qty"] = 0.0
                state["cost_usd"] = 0.0
                state["entry_fee_usd"] = 0.0
                state["quote_cost"] = 0.0
                state["reason"] = None
                state["reason_note"] = None
                state["forecast_price"] = None

    return closed


class PaperTradingService:
    @staticmethod
    def get_or_create_account(db: Session, user_id: str = "default_trader") -> PaperAccount:
        account = db.query(PaperAccount).filter(PaperAccount.user_id == user_id).first()
        if not account:
            account = PaperAccount(
                user_id=user_id,
                starting_balance=settings.INITIAL_PAPER_BALANCE,
                available_balance=settings.INITIAL_PAPER_BALANCE,
                realized_pnl=0.0,
                status="ACTIVE",
            )
            db.add(account)
            db.commit()
            db.refresh(account)
        return account

    @classmethod
    async def place_order(cls, db: Session, order_in: OrderCreate, user_id: str = "default_trader") -> OrderResponse:
        account = cls.get_or_create_account(db, user_id)
        symbol = order_in.symbol.upper()
        meta = MarketDataService.get_asset_meta(symbol)
        asset_currency = meta["currency"]
        qty = order_in.quantity

        # Get latest market price & 1y history for quote provenance + forecast snapshot
        candles_res = await MarketDataService.get_candles(symbol=symbol, interval="1d", range_str="1y")
        candles = candles_res.candles
        if not candles:
            raise ValueError(f"Unable to retrieve current market price for asset {symbol}")
        native_market_price = candles[-1].close
        quote_ts = candles_res.market_timestamp or candles[-1].time

        # Documented FX conversion if asset trades in INR while virtual cash is USD
        fx_rate_to_usd = 1.0
        fx_source = None
        fx_timestamp = None
        if asset_currency == "INR":
            fx = await MarketDataService.get_usd_inr_rate()
            fx_rate_to_usd = round(1.0 / fx["rate"], 8)
            fx_source = fx["source"]
            fx_timestamp = fx["timestamp"]

        native_exec_price = order_in.price if (order_in.order_type == "LIMIT" and order_in.price) else native_market_price
        usd_market_price = native_market_price * fx_rate_to_usd
        usd_exec_price = native_exec_price * fx_rate_to_usd

        # Snapshot current model forecast visible at order time
        forecast_price = None
        forecast_low = None
        forecast_high = None
        forecast_signal = None
        ml_res = MLPredictionService.train_and_predict(candles)
        if "error" not in ml_res and ml_res.get("predicted_price") is not None:
            forecast_price = ml_res["predicted_price"]
            forecast_low = ml_res.get("range_low") if ml_res.get("range_calibrated") else None
            forecast_high = ml_res.get("range_high") if ml_res.get("range_calibrated") else None
            if forecast_price > native_market_price * 1.008:
                forecast_signal = "BUY"
            elif forecast_price < native_market_price * 0.992:
                forecast_signal = "SELL"
            else:
                forecast_signal = "HOLD"

        norm_reason = _normalize_reason(order_in.reason)
        fee = usd_exec_price * qty * settings.SIMULATED_COMMISSION_RATE
        total_cost = (usd_exec_price * qty) + fee

        entry_price_snapshot = None
        entry_quote_snapshot = None
        entry_reason_snapshot = None
        total_cycle_fees = None
        realized_net_pnl_usd = None

        if order_in.side == "BUY":
            if account.available_balance < total_cost:
                raise ValueError(
                    f"Insufficient virtual buying power. Required: ${total_cost:,.2f} USD, Available: ${account.available_balance:,.2f} USD"
                )

            account.available_balance -= total_cost

            position = db.query(Position).filter(
                Position.account_id == account.id,
                Position.symbol == symbol,
            ).first()

            if position:
                new_qty = position.quantity + qty
                new_avg_entry = ((position.quantity * position.average_entry_price) + (qty * usd_exec_price)) / new_qty
                position.quantity = new_qty
                position.average_entry_price = new_avg_entry
                position.current_market_price = usd_market_price
                position.total_fees_usd = (position.total_fees_usd or 0.0) + fee
                position.asset_currency = asset_currency
                if norm_reason:
                    position.entry_reason = norm_reason
            else:
                position = Position(
                    account_id=account.id,
                    symbol=symbol,
                    quantity=qty,
                    average_entry_price=usd_exec_price,
                    current_market_price=usd_market_price,
                    realized_pnl=0.0,
                    total_fees_usd=fee,
                    asset_currency=asset_currency,
                    entry_reason=norm_reason,
                )
                db.add(position)

        elif order_in.side == "SELL":
            position = db.query(Position).filter(
                Position.account_id == account.id,
                Position.symbol == symbol,
            ).first()

            if not position or position.quantity < qty:
                avail = position.quantity if position else 0.0
                raise ValueError(
                    f"Cannot sell {qty} units of {symbol}. Available position holdings: {avail}"
                )

            fraction = qty / position.quantity
            entry_fee_share = (position.total_fees_usd or 0.0) * fraction
            gross_proceeds = usd_exec_price * qty
            net_proceeds = gross_proceeds - fee
            cost_basis = position.average_entry_price * qty
            trade_realized_pnl = net_proceeds - cost_basis - entry_fee_share

            entry_price_snapshot = position.average_entry_price
            entry_quote_snapshot = position.average_entry_price / fx_rate_to_usd if fx_rate_to_usd > 0 else position.average_entry_price
            entry_reason_snapshot = position.entry_reason or norm_reason
            total_cycle_fees = entry_fee_share + fee
            realized_net_pnl_usd = trade_realized_pnl

            account.available_balance += net_proceeds
            account.realized_pnl += trade_realized_pnl

            position.quantity -= qty
            position.total_fees_usd = max(0.0, (position.total_fees_usd or 0.0) - entry_fee_share)
            position.realized_pnl += trade_realized_pnl
            position.current_market_price = usd_market_price
            if position.quantity <= 1e-6:
                db.delete(position)

        order_record = Order(
            account_id=account.id,
            symbol=symbol,
            side=order_in.side,
            order_type=order_in.order_type,
            quantity=qty,
            price=order_in.price,
            status="FILLED",
            filled_price=usd_exec_price,
            filled_quantity=qty,
            fee=fee,
            reason=norm_reason,
            reason_note=order_in.reason_note,
            quote_price=native_exec_price,
            quote_currency=asset_currency,
            quote_source=candles_res.source,
            quote_status=candles_res.quote_status,
            quote_timestamp=quote_ts,
            forecast_price=forecast_price,
            forecast_range_low=forecast_low,
            forecast_range_high=forecast_high,
            forecast_signal=forecast_signal,
            fx_rate_to_usd=fx_rate_to_usd,
            fx_source=fx_source,
            fx_timestamp=fx_timestamp,
        )
        db.add(order_record)
        db.flush()

        trade_record = Trade(
            account_id=account.id,
            order_id=order_record.id,
            symbol=symbol,
            side=order_in.side,
            quantity=qty,
            execution_price=usd_exec_price,
            fee=fee,
            timestamp=int(time.time()),
            reason=norm_reason,
            reason_note=order_in.reason_note,
            quote_price=native_exec_price,
            quote_currency=asset_currency,
            fx_rate_to_usd=fx_rate_to_usd,
            entry_price_snapshot=entry_price_snapshot,
            entry_quote_price_snapshot=entry_quote_snapshot,
            entry_reason_snapshot=entry_reason_snapshot,
            total_cycle_fees_usd=total_cycle_fees,
            realized_net_pnl_usd=realized_net_pnl_usd,
        )
        db.add(trade_record)

        db.commit()
        db.refresh(order_record)
        return OrderResponse.model_validate(order_record)

    @classmethod
    async def _position_usd_market_price(cls, pos: Position) -> float:
        meta = MarketDataService.get_asset_meta(pos.symbol)
        try:
            c_res = await MarketDataService.get_candles(symbol=pos.symbol, interval="1d", range_str="1mo")
            if c_res.candles:
                native_price = c_res.candles[-1].close
                if meta["currency"] == "INR":
                    fx = await MarketDataService.get_usd_inr_rate()
                    return native_price / fx["rate"]
                return native_price
        except Exception:
            pass
        return pos.current_market_price

    @classmethod
    async def get_account_summary(cls, db: Session, user_id: str = "default_trader") -> AccountSummaryResponse:
        account = cls.get_or_create_account(db, user_id)
        positions = db.query(Position).filter(Position.account_id == account.id).all()
        orders = db.query(Order).filter(Order.account_id == account.id).all()

        invested_capital = 0.0
        total_unrealized_pnl = 0.0

        for pos in positions:
            pos.current_market_price = await cls._position_usd_market_price(pos)
            mkt_val = pos.quantity * pos.current_market_price
            cost = pos.quantity * pos.average_entry_price
            invested_capital += mkt_val
            total_unrealized_pnl += (mkt_val - cost)

        total_portfolio_value = account.available_balance + invested_capital
        total_pnl = (total_portfolio_value - account.starting_balance)
        total_return_pct = (total_pnl / account.starting_balance * 100.0)

        db.commit()

        return AccountSummaryResponse(
            id=account.id,
            user_id=account.user_id,
            account_currency="USD",
            starting_balance=round(account.starting_balance, 2),
            available_balance=round(account.available_balance, 2),
            invested_capital=round(invested_capital, 2),
            total_portfolio_value=round(total_portfolio_value, 2),
            total_unrealized_pnl=round(total_unrealized_pnl, 2),
            total_realized_pnl=round(account.realized_pnl, 2),
            total_pnl=round(total_pnl, 2),
            total_return_pct=round(total_return_pct, 2),
            positions_count=len(positions),
            open_orders_count=len([o for o in orders if o.status == "PENDING"]),
        )

    @classmethod
    async def get_positions(cls, db: Session, user_id: str = "default_trader") -> List[PositionResponse]:
        account = cls.get_or_create_account(db, user_id)
        positions = db.query(Position).filter(Position.account_id == account.id).all()
        res = []
        for p in positions:
            p.current_market_price = await cls._position_usd_market_price(p)
            mkt_val = p.quantity * p.current_market_price
            cost = p.quantity * p.average_entry_price
            unrealized = mkt_val - cost
            unrealized_pct = ((p.current_market_price - p.average_entry_price) / p.average_entry_price * 100.0) if p.average_entry_price > 0 else 0.0

            res.append(PositionResponse(
                id=p.id,
                symbol=p.symbol,
                quantity=round(p.quantity, 4),
                average_entry_price=round(p.average_entry_price, 2),
                current_market_price=round(p.current_market_price, 2),
                market_value=round(mkt_val, 2),
                unrealized_pnl=round(unrealized, 2),
                unrealized_pnl_pct=round(unrealized_pct, 2),
                realized_pnl=round(p.realized_pnl, 2),
                asset_currency=p.asset_currency or MarketDataService.get_asset_meta(p.symbol)["currency"],
                entry_reason=p.entry_reason,
            ))
        db.commit()
        return res

    @staticmethod
    def get_orders(db: Session, user_id: str = "default_trader") -> List[OrderResponse]:
        account = PaperTradingService.get_or_create_account(db, user_id)
        orders = db.query(Order).filter(Order.account_id == account.id).order_by(Order.id.desc()).all()
        return [OrderResponse.model_validate(o) for o in orders]

    @staticmethod
    def get_journal(db: Session, user_id: str = "default_trader") -> PaperJournalResponse:
        account = PaperTradingService.get_or_create_account(db, user_id)
        trades = db.query(Trade).filter(Trade.account_id == account.id).all()
        orders = db.query(Order).filter(Order.account_id == account.id).all()
        orders_by_id = {o.id: o for o in orders}

        closed_raw = compute_closed_trade_cycles(trades, orders_by_id)
        closed_items = [ClosedJournalItem(**item) for item in reversed(closed_raw)]

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for item in closed_raw:
            grouped.setdefault(item["reason"], []).append(item)

        by_reason: List[ReasonSummaryItem] = []
        for reason_key in ("model_signal", "my_analysis", "practice", "unspecified", *sorted(k for k in grouped if k not in ("model_signal", "my_analysis", "practice", "unspecified"))):
            rows = grouped.get(reason_key, [])
            if not rows and reason_key not in ("model_signal", "my_analysis", "practice"):
                continue
            count = len(rows)
            wins = sum(1 for r in rows if r["net_pnl_usd"] > 0)
            total_pnl = sum(r["net_pnl_usd"] for r in rows)
            by_reason.append(ReasonSummaryItem(
                reason=reason_key,
                reason_label=REASON_LABELS.get(reason_key, reason_key.replace("_", " ").title()),
                closed_trades=count,
                wins=wins,
                win_rate_pct=round((wins / count) * 100.0, 1) if count > 0 else None,
                total_net_pnl_usd=round(total_pnl, 2),
                avg_net_pnl_usd=round(total_pnl / count, 2) if count > 0 else 0.0,
            ))

        return PaperJournalResponse(closed_trades=closed_items, by_reason=by_reason)

    @staticmethod
    def reset_account(db: Session, user_id: str = "default_trader") -> AccountSummaryResponse:
        account = PaperTradingService.get_or_create_account(db, user_id)
        db.query(Trade).filter(Trade.account_id == account.id).delete()
        db.query(Order).filter(Order.account_id == account.id).delete()
        db.query(Position).filter(Position.account_id == account.id).delete()
        account.available_balance = settings.INITIAL_PAPER_BALANCE
        account.starting_balance = settings.INITIAL_PAPER_BALANCE
        account.realized_pnl = 0.0
        db.commit()
        return AccountSummaryResponse(
            id=account.id,
            user_id=account.user_id,
            account_currency="USD",
            starting_balance=account.starting_balance,
            available_balance=account.available_balance,
            invested_capital=0.0,
            total_portfolio_value=account.starting_balance,
            total_unrealized_pnl=0.0,
            total_realized_pnl=0.0,
            total_pnl=0.0,
            total_return_pct=0.0,
            positions_count=0,
            open_orders_count=0,
        )
