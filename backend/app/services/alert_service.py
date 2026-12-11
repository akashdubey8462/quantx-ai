import time
from typing import List
from sqlalchemy.orm import Session
from app.models.alert import PriceAlert
from app.schemas.alert import AlertCreate, AlertResponse
from app.services.market_data_service import MarketDataService


class AlertService:
    @staticmethod
    def create_alert(db: Session, alert_in: AlertCreate) -> AlertResponse:
        alert = PriceAlert(
            symbol=alert_in.symbol.upper(),
            alert_type=alert_in.alert_type,
            target_value=alert_in.target_value,
            condition=alert_in.condition,
            is_active=True,
            is_triggered=False,
            note=alert_in.note,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return AlertResponse.model_validate(alert)

    @staticmethod
    def get_alerts(db: Session, symbol: str = None) -> List[AlertResponse]:
        query = db.query(PriceAlert).order_by(PriceAlert.id.desc())
        if symbol:
            query = query.filter(PriceAlert.symbol == symbol.upper())
        alerts = query.all()
        return [AlertResponse.model_validate(a) for a in alerts]

    @classmethod
    async def evaluate_alerts(cls, db: Session, symbol: str) -> List[AlertResponse]:
        """Check active alerts against fresh market prices."""
        alerts = db.query(PriceAlert).filter(
            PriceAlert.symbol == symbol.upper(),
            PriceAlert.is_active == True,
            PriceAlert.is_triggered == False
        ).all()
        if not alerts:
            return []

        candles_res = await MarketDataService.get_candles(symbol=symbol, interval="1d", range_str="1mo")
        if not candles_res.candles:
            return []
        current_price = candles_res.candles[-1].close

        triggered = []
        for alert in alerts:
            is_hit = False
            if alert.condition == "ABOVE" and current_price >= alert.target_value:
                is_hit = True
            elif alert.condition == "BELOW" and current_price <= alert.target_value:
                is_hit = True

            if is_hit:
                alert.is_triggered = True
                alert.triggered_at = int(time.time())
                triggered.append(alert)

        if triggered:
            db.commit()
        return [AlertResponse.model_validate(a) for a in alerts]
