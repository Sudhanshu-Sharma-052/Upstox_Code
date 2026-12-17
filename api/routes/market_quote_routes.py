from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.dependencies import get_db
from schemas.market_quote_schemas import (
    FullMarketQuoteRequest,
    LTPQuoteRequest,
    OHLCQuoteInterval,
    OHLCQuoteRequest,
    OptionChainRequest,
    OptionContractsRequest,
    OptionGreekQuoteRequest,
)
from services.market_quote_service import MarketQuoteService


router = APIRouter(
    prefix="/api/upstox/market-quote",
    tags=["Market Quote"],
)


def get_full_market_quote_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Comma-separated Upstox instrument keys (maximum 500).",
    ),
) -> FullMarketQuoteRequest:
    try:
        return FullMarketQuoteRequest(instrument_key=instrument_key)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def get_ohlc_quote_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Comma-separated Upstox instrument keys (maximum 500).",
    ),
    interval: OHLCQuoteInterval = Query(...),
) -> OHLCQuoteRequest:
    try:
        return OHLCQuoteRequest(
            instrument_key=instrument_key,
            interval=interval,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def get_ltp_quote_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Comma-separated Upstox instrument keys (maximum 500).",
    ),
) -> LTPQuoteRequest:
    try:
        return LTPQuoteRequest(instrument_key=instrument_key)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def get_option_greek_quote_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Comma-separated Upstox option instrument keys (maximum 50).",
    ),
) -> OptionGreekQuoteRequest:
    try:
        return OptionGreekQuoteRequest(instrument_key=instrument_key)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


# Option Chain APIs query dependencies.
def get_option_contracts_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Underlying Upstox instrument key.",
    ),
    expiry_date: str | None = Query(
        default=None,
        description=(
            "YYYY-MM-DD, current_week, next_week, far_week, current_month, "
            "next_month, or far_month."
        ),
    ),
) -> OptionContractsRequest:
    try:
        return OptionContractsRequest(
            instrument_key=instrument_key,
            expiry_date=expiry_date,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def get_option_chain_query(
    instrument_key: str = Query(
        ...,
        min_length=1,
        description="Underlying Upstox instrument key.",
    ),
    expiry_date: str = Query(
        ...,
        description=(
            "YYYY-MM-DD, current_week, next_week, far_week, current_month, "
            "next_month, or far_month."
        ),
    ),
) -> OptionChainRequest:
    try:
        return OptionChainRequest(
            instrument_key=instrument_key,
            expiry_date=expiry_date,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


@router.get("/quotes/{upstox_user_id}")
async def get_full_market_quotes(
    upstox_user_id: str,
    query: FullMarketQuoteRequest = Depends(get_full_market_quote_query),
    db: Session = Depends(get_db),
):
    """Get and synchronize Upstox Full Market Quotes V3."""
    return await MarketQuoteService.get_full_market_quotes(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/ohlc/{upstox_user_id}")
async def get_ohlc_quotes(
    upstox_user_id: str,
    query: OHLCQuoteRequest = Depends(get_ohlc_quote_query),
    db: Session = Depends(get_db),
):
    """Get and synchronize Upstox OHLC Quotes V3."""
    return await MarketQuoteService.get_ohlc_quotes(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/ltp/{upstox_user_id}")
async def get_ltp_quotes(
    upstox_user_id: str,
    query: LTPQuoteRequest = Depends(get_ltp_quote_query),
    db: Session = Depends(get_db),
):
    """Get and synchronize Upstox LTP Quotes V3."""
    return await MarketQuoteService.get_ltp_quotes(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/option-greek/{upstox_user_id}")
async def get_option_greek_quotes(
    upstox_user_id: str,
    query: OptionGreekQuoteRequest = Depends(
        get_option_greek_quote_query
    ),
    db: Session = Depends(get_db),
):
    """Get and synchronize Upstox Option Greek V3 quotes."""
    return await MarketQuoteService.get_option_greek_quotes(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


# Option Chain APIs routes.
@router.get("/option-contract/{upstox_user_id}")
async def get_option_contracts(
    upstox_user_id: str,
    query: OptionContractsRequest = Depends(get_option_contracts_query),
    db: Session = Depends(get_db),
):
    """Get and synchronize Upstox option contracts."""
    return await MarketQuoteService.get_option_contracts(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )


@router.get("/option-chain/{upstox_user_id}")
async def get_option_chain(
    upstox_user_id: str,
    query: OptionChainRequest = Depends(get_option_chain_query),
    db: Session = Depends(get_db),
):
    """Get and synchronize the Upstox put/call option chain."""
    return await MarketQuoteService.get_option_chain(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )
