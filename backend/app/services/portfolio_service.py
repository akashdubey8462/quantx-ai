from typing import List
from sqlalchemy.orm import Session
from app.models.paper_trading import Trade
from app.schemas.portfolio import AllocationItem, PortfolioAnalyticsResponse
from app.services.paper_trading_service import PaperTradingService, compute_closed_trade_cycles


class PortfolioService:
    @classmethod
    async def get_portfolio_analytics(cls, db: Session, user_id: str = "default_trader") -> PortfolioAnalyticsResponse:
        account_summary = await PaperTradingService.get_account_summary(db, user_id)
        positions = await PaperTradingService.get_positions(db, user_id)

        account = PaperTradingService.get_or_create_account(db, user_id)
        trades = db.query(Trade).filter(Trade.account_id == account.id).all()

        total_val = account_summary.total_portfolio_value
        allocations: List[AllocationItem] = []

        # Cash allocation
        cash_pct = (account_summary.available_balance / total_val * 100.0) if total_val > 0 else 100.0
        allocations.append(AllocationItem(
            symbol="USD_CASH",
            value=round(account_summary.available_balance, 2),
            percentage=round(cash_pct, 1),
        ))

        for pos in positions:
            pos_pct = (pos.market_value / total_val * 100.0) if total_val > 0 else 0.0
            allocations.append(AllocationItem(
                symbol=pos.symbol,
                value=round(pos.market_value, 2),
                percentage=round(pos_pct, 1),
            ))

        # Closed-trade win rate net of entry + exit fees (None when 0 closed trades)
        closed_cycles = compute_closed_trade_cycles(trades)
        closed_count = len(closed_cycles)
        wins = sum(1 for c in closed_cycles if c["net_pnl_usd"] > 0)
        losses = closed_count - wins
        win_rate = round((wins / closed_count) * 100.0, 1) if closed_count > 0 else None

        return PortfolioAnalyticsResponse(
            account_currency="USD",
            total_portfolio_value=round(total_val, 2),
            cash_balance=round(account_summary.available_balance, 2),
            invested_capital=round(account_summary.invested_capital, 2),
            total_profit_loss=round(account_summary.total_pnl, 2),
            total_return_pct=round(account_summary.total_return_pct, 2),
            allocations=allocations,
            win_rate=win_rate,
            closed_trades_count=closed_count,
            open_positions_count=len(positions),
            total_trades_count=len(trades),
            winning_trades_count=wins,
            losing_trades_count=losses,
        )
