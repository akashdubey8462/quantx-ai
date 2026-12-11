from sqlalchemy import Column, String, Float, BigInteger, JSON, Boolean
from app.database.base import Base, TimestampMixin


class PredictionRecord(Base, TimestampMixin):
    __tablename__ = "prediction_records"

    symbol = Column(String(20), index=True, nullable=False)
    timestamp = Column(BigInteger, nullable=False)
    current_price = Column(Float, nullable=False)
    predicted_price = Column(Float, nullable=False)
    expected_change_percent = Column(Float, nullable=False)
    signal = Column(String(10), nullable=False)  # BUY, SELL, HOLD
    confidence = Column(Float, nullable=False)
    horizon = Column(String(20), default="next_candle", nullable=False)
    model_name = Column(String(50), default="LassoCV", nullable=False)
    features_json = Column(JSON, nullable=True)


class ModelVersion(Base, TimestampMixin):
    __tablename__ = "model_versions"

    name = Column(String(50), index=True, nullable=False)
    version = Column(String(20), nullable=False)
    asset_symbol = Column(String(20), nullable=False)
    algorithm = Column(String(50), nullable=False)
    parameters = Column(JSON, nullable=True)
    metrics = Column(JSON, nullable=True)  # MAE, RMSE, R2, Directional Accuracy
    artifact_path = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
