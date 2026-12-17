from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.dependencies import get_db
from schemas.market_historical_data_schemas import (
    ExpiredContractQuery,
    ExpiredHistoricalCandleInterval,
    ExpiredHistoricalCandleQuery,
    ExpiriesQuery,
    HistoricalCandleQuery,
    HistoricalCandleUnit,
    IntradayCandleQuery,
    IntradayCandleUnit,
)
from services.market_historical_data_service import (
    MarketHistoricalDataService,
)


router = APIRouter(
    prefix="/api/upstox/market-historical-data",
    tags=["Market Historical Data"],
)


def get_historical_candle_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Upstox instrument key, for example NSE_EQ|INE848E01016.",
    ),
    unit: HistoricalCandleUnit = Query(...),
    interval: int = Query(..., ge=1),
    to_date: date = Query(..., description="YYYY-MM-DD"),
    from_date: date | None = Query(default=None, description="YYYY-MM-DD"),
) -> HistoricalCandleQuery:
    try:
        return HistoricalCandleQuery(
            instrument_key=instrument_key,
            unit=unit,
            interval=interval,
            to_date=to_date,
            from_date=from_date,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def get_intraday_candle_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Upstox instrument key, for example NSE_EQ|INE848E01016.",
    ),
    unit: IntradayCandleUnit = Query(...),
    interval: int = Query(..., ge=1),
) -> IntradayCandleQuery:
    try:
        return IntradayCandleQuery(
            instrument_key=instrument_key,
            unit=unit,
            interval=interval,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


# Expired Instruments API query dependencies.
def get_expiries_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Underlying instrument key, for example NSE_INDEX|Nifty 50.",
    ),
) -> ExpiriesQuery:
    return ExpiriesQuery(instrument_key=instrument_key)


def get_expired_contract_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Underlying instrument key, for example NSE_INDEX|Nifty 50.",
    ),
    expiry_date: date = Query(..., description="YYYY-MM-DD"),
) -> ExpiredContractQuery:
    return ExpiredContractQuery(
        instrument_key=instrument_key,
        expiry_date=expiry_date,
    )


def get_expired_historical_candle_query(
    expired_instrument_key: str = Query(
        ...,
        min_length=1,
        description="Expired instrument key returned by the expired contract API.",
    ),
    interval: ExpiredHistoricalCandleInterval = Query(...),
    to_date: date = Query(..., description="YYYY-MM-DD"),
    from_date: date = Query(..., description="YYYY-MM-DD"),
) -> ExpiredHistoricalCandleQuery:
    try:
        return ExpiredHistoricalCandleQuery(
            expired_instrument_key=expired_instrument_key,
            interval=interval,
            to_date=to_date,
            from_date=from_date,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


@router.get("/historical-candle/{upstox_user_id}")
async def get_historical_candles(
    upstox_user_id: str,
    query: HistoricalCandleQuery = Depends(get_historical_candle_query),
    db: Session = Depends(get_db),
):
    """Get historical OHLC candles using Upstox Historical Candle Data V3."""
    return await MarketHistoricalDataService.get_historical_candles(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/intraday-candle/{upstox_user_id}")
async def get_intraday_candles(
    upstox_user_id: str,
    query: IntradayCandleQuery = Depends(get_intraday_candle_query),
    db: Session = Depends(get_db),
):
    """Get current-trading-day OHLC candles using Upstox Intraday Candle V3."""
    return await MarketHistoricalDataService.get_intraday_candles(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


# Expired Instruments API routes.
@router.get("/expired-instruments/expiries/{upstox_user_id}")
async def get_expiries(
    upstox_user_id: str,
    query: ExpiriesQuery = Depends(get_expiries_query),
    db: Session = Depends(get_db),
):
    """Get available expiry dates for an underlying instrument."""
    return await MarketHistoricalDataService.get_expiries(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/expired-instruments/option-contract/{upstox_user_id}")
async def get_expired_option_contracts(
    upstox_user_id: str,
    query: ExpiredContractQuery = Depends(get_expired_contract_query),
    db: Session = Depends(get_db),
):
    """Get expired option contracts for an underlying and expiry date."""
    return await MarketHistoricalDataService.get_expired_option_contracts(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/expired-instruments/future-contract/{upstox_user_id}")
async def get_expired_future_contracts(
    upstox_user_id: str,
    query: ExpiredContractQuery = Depends(get_expired_contract_query),
    db: Session = Depends(get_db),
):
    """Get expired future contracts for an underlying and expiry date."""
    return await MarketHistoricalDataService.get_expired_future_contracts(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/expired-instruments/historical-candle/{upstox_user_id}")
async def get_expired_historical_candles(
    upstox_user_id: str,
    query: ExpiredHistoricalCandleQuery = Depends(
        get_expired_historical_candle_query
    ),
    db: Session = Depends(get_db),
):
    """Get historical OHLC candles for an expired option or future contract."""
    return await MarketHistoricalDataService.get_expired_historical_candles(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )
