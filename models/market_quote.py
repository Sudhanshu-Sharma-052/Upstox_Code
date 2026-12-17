from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)

from database.base import Base


IST = ZoneInfo("Asia/Kolkata")


def current_ist_time():
    return datetime.now(IST).replace(tzinfo=None)


class MarketQuoteFull(Base):
    """Latest full market quote, depth, and CAS data returned by Upstox."""

    __tablename__ = "market_quote_full"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_token",
            name="uq_market_quote_full_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_token = Column(String(255), nullable=False, index=True)
    response_key = Column(String(255), nullable=False)
    symbol = Column(String(255), nullable=True)
    quote_timestamp = Column(String(50), nullable=True)

    last_price = Column(Numeric(20, 6), nullable=True)
    volume = Column(BigInteger, nullable=True)
    average_price = Column(Numeric(20, 6), nullable=True)
    oi = Column(BigInteger, nullable=True)
    net_change = Column(Numeric(20, 6), nullable=True)
    total_buy_quantity = Column(BigInteger, nullable=True)
    total_sell_quantity = Column(BigInteger, nullable=True)
    lower_circuit_limit = Column(Numeric(20, 6), nullable=True)
    upper_circuit_limit = Column(Numeric(20, 6), nullable=True)
    last_trade_time = Column(String(30), nullable=True)
    oi_day_high = Column(BigInteger, nullable=True)
    oi_day_low = Column(BigInteger, nullable=True)
    prev_close_price = Column(Numeric(20, 6), nullable=True)
    year_high = Column(Numeric(20, 6), nullable=True)
    year_low = Column(Numeric(20, 6), nullable=True)
    previous_oi = Column(BigInteger, nullable=True)

    ohlc_open = Column(Numeric(20, 6), nullable=True)
    ohlc_high = Column(Numeric(20, 6), nullable=True)
    ohlc_low = Column(Numeric(20, 6), nullable=True)
    ohlc_close = Column(Numeric(20, 6), nullable=True)
    ohlc_volume = Column(BigInteger, nullable=True)
    ohlc_ts = Column(BigInteger, nullable=True)
    buy_depth = Column(JSON, nullable=True)
    sell_depth = Column(JSON, nullable=True)

    indicative_equilibrium_price = Column(Numeric(20, 6), nullable=True)
    reference_price = Column(Numeric(20, 6), nullable=True)
    indicative_equilibrium_quantity = Column(BigInteger, nullable=True)
    indicative_imbalance_quantity_total = Column(BigInteger, nullable=True)
    indicative_imbalance_quantity_market = Column(BigInteger, nullable=True)
    cas_eligible = Column(Boolean, nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


class MarketQuoteOHLC(Base):
    """Latest OHLC quote returned by Upstox for an instrument."""

    __tablename__ = "market_quote_ohlc"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_token",
            name="uq_market_quote_ohlc_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_token = Column(String(255), nullable=False, index=True)
    response_key = Column(String(255), nullable=False)
    interval = Column(String(10), nullable=False)
    last_price = Column(Numeric(20, 6), nullable=True)

    prev_open = Column(Numeric(20, 6), nullable=True)
    prev_high = Column(Numeric(20, 6), nullable=True)
    prev_low = Column(Numeric(20, 6), nullable=True)
    prev_close = Column(Numeric(20, 6), nullable=True)
    prev_volume = Column(BigInteger, nullable=True)
    prev_ts = Column(BigInteger, nullable=True)

    live_open = Column(Numeric(20, 6), nullable=True)
    live_high = Column(Numeric(20, 6), nullable=True)
    live_low = Column(Numeric(20, 6), nullable=True)
    live_close = Column(Numeric(20, 6), nullable=True)
    live_volume = Column(BigInteger, nullable=True)
    live_ts = Column(BigInteger, nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


class MarketQuoteLTP(Base):
    """Latest LTP quote returned by Upstox for an instrument."""

    __tablename__ = "market_quote_ltp"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_token",
            name="uq_market_quote_ltp_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_token = Column(String(255), nullable=False, index=True)
    response_key = Column(String(255), nullable=False)
    last_price = Column(Numeric(20, 6), nullable=True)
    ltq = Column(BigInteger, nullable=True)
    volume = Column(BigInteger, nullable=True)
    cp = Column(Numeric(20, 6), nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


class MarketQuoteOptionGreek(Base):
    """Latest option Greek quote returned by Upstox for an instrument."""

    __tablename__ = "market_quote_option_greek"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_token",
            name="uq_market_quote_option_greek_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_token = Column(String(255), nullable=False, index=True)
    response_key = Column(String(255), nullable=False)
    last_price = Column(Numeric(20, 6), nullable=True)
    ltq = Column(BigInteger, nullable=True)
    volume = Column(BigInteger, nullable=True)
    cp = Column(Numeric(20, 6), nullable=True)
    iv = Column(Numeric(20, 10), nullable=True)
    vega = Column(Numeric(20, 10), nullable=True)
    gamma = Column(Numeric(20, 10), nullable=True)
    theta = Column(Numeric(20, 10), nullable=True)
    delta = Column(Numeric(20, 10), nullable=True)
    oi = Column(BigInteger, nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


# Option Chain APIs tables.
class MarketQuoteOptionContract(Base):
    """Option contracts returned by Upstox for an underlying instrument."""

    __tablename__ = "market_quote_option_contract"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "instrument_key",
            name="uq_market_quote_option_contract_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    instrument_key = Column(String(255), nullable=False, index=True)
    name = Column(String(255), nullable=True)
    segment = Column(String(50), nullable=True)
    exchange = Column(String(20), nullable=True)
    expiry = Column(Date, nullable=True, index=True)
    exchange_token = Column(String(100), nullable=True)
    trading_symbol = Column(String(255), nullable=True)
    tick_size = Column(Numeric(20, 6), nullable=True)
    lot_size = Column(Integer, nullable=True)
    instrument_type = Column(String(10), nullable=True)
    freeze_quantity = Column(BigInteger, nullable=True)
    underlying_key = Column(String(255), nullable=False, index=True)
    underlying_type = Column(String(30), nullable=True)
    underlying_symbol = Column(String(100), nullable=True)
    strike_price = Column(Numeric(20, 6), nullable=True)
    minimum_lot = Column(Integer, nullable=True)
    weekly = Column(Boolean, nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )


class MarketQuoteOptionChain(Base):
    """Put/call option chain values returned by Upstox for one strike."""

    __tablename__ = "market_quote_option_chain"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "underlying_key",
            "expiry",
            "strike_price",
            name="uq_market_quote_option_chain_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(255), nullable=False, index=True)
    underlying_key = Column(String(255), nullable=False, index=True)
    expiry = Column(Date, nullable=False, index=True)
    strike_price = Column(Numeric(20, 6), nullable=False)
    pcr = Column(Numeric(20, 6), nullable=True)
    underlying_spot_price = Column(Numeric(20, 6), nullable=True)

    call_instrument_key = Column(String(255), nullable=True)
    call_ltp = Column(Numeric(20, 6), nullable=True)
    call_volume = Column(BigInteger, nullable=True)
    call_oi = Column(BigInteger, nullable=True)
    call_close_price = Column(Numeric(20, 6), nullable=True)
    call_bid_price = Column(Numeric(20, 6), nullable=True)
    call_bid_qty = Column(BigInteger, nullable=True)
    call_ask_price = Column(Numeric(20, 6), nullable=True)
    call_ask_qty = Column(BigInteger, nullable=True)
    call_prev_oi = Column(BigInteger, nullable=True)
    call_vega = Column(Numeric(20, 10), nullable=True)
    call_theta = Column(Numeric(20, 10), nullable=True)
    call_gamma = Column(Numeric(20, 10), nullable=True)
    call_delta = Column(Numeric(20, 10), nullable=True)
    call_iv = Column(Numeric(20, 10), nullable=True)
    call_pop = Column(Numeric(20, 10), nullable=True)

    put_instrument_key = Column(String(255), nullable=True)
    put_ltp = Column(Numeric(20, 6), nullable=True)
    put_volume = Column(BigInteger, nullable=True)
    put_oi = Column(BigInteger, nullable=True)
    put_close_price = Column(Numeric(20, 6), nullable=True)
    put_bid_price = Column(Numeric(20, 6), nullable=True)
    put_bid_qty = Column(BigInteger, nullable=True)
    put_ask_price = Column(Numeric(20, 6), nullable=True)
    put_ask_qty = Column(BigInteger, nullable=True)
    put_prev_oi = Column(BigInteger, nullable=True)
    put_vega = Column(Numeric(20, 10), nullable=True)
    put_theta = Column(Numeric(20, 10), nullable=True)
    put_gamma = Column(Numeric(20, 10), nullable=True)
    put_delta = Column(Numeric(20, 10), nullable=True)
    put_iv = Column(Numeric(20, 10), nullable=True)
    put_pop = Column(Numeric(20, 10), nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )
