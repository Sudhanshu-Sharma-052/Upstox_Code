from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)

from database.base import Base


IST = ZoneInfo("Asia/Kolkata")


def current_ist_time():
    return datetime.now(IST).replace(tzinfo=None)


class MarketHistoricalCandle(Base):
    """A candle retrieved from Upstox Historical Candle Data V3."""

    __tablename__ = "market_historical_candle"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_key",
            "candle_type",
            "unit",
            "interval",
            "candle_timestamp",
            name="uq_market_historical_candle_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_key = Column(String(255), nullable=False, index=True)
    candle_type = Column(String(20), nullable=False)
    unit = Column(String(20), nullable=False)
    interval = Column(Integer, nullable=False)

    # Kept as the ISO-8601 timestamp supplied by Upstox so its timezone
    # offset is preserved exactly.
    candle_timestamp = Column(String(40), nullable=False)

    open_price = Column(Numeric(20, 6), nullable=False)
    high_price = Column(Numeric(20, 6), nullable=False)
    low_price = Column(Numeric(20, 6), nullable=False)
    close_price = Column(Numeric(20, 6), nullable=False)
    volume = Column(BigInteger, nullable=True)
    open_interest = Column(BigInteger, nullable=True)

    created_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


class MarketIntradayCandle(Base):
    """A candle retrieved from Upstox Intraday Candle Data V3."""

    __tablename__ = "market_intraday_candle"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_key",
            "candle_type",
            "unit",
            "interval",
            "candle_timestamp",
            name="uq_market_intraday_candle_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_key = Column(String(255), nullable=False, index=True)
    candle_type = Column(String(20), nullable=False)
    unit = Column(String(20), nullable=False)
    interval = Column(Integer, nullable=False)

    # Kept as the ISO-8601 timestamp supplied by Upstox so its timezone
    # offset is preserved exactly.
    candle_timestamp = Column(String(40), nullable=False)

    open_price = Column(Numeric(20, 6), nullable=False)
    high_price = Column(Numeric(20, 6), nullable=False)
    low_price = Column(Numeric(20, 6), nullable=False)
    close_price = Column(Numeric(20, 6), nullable=False)
    volume = Column(BigInteger, nullable=True)
    open_interest = Column(BigInteger, nullable=True)

    created_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )
