from sqlalchemy import BigInteger, Column, String

from app.database.base import Base


class ReplayRound(Base):
    __tablename__ = "replay_rounds"

    id = Column(String(32), primary_key=True)
    book_version = Column(String(64), nullable=False)
    origin = Column(String(10), nullable=False)
    guess_cents = Column(BigInteger, nullable=True)
