from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.dependencies import get_db
from schemas.market_information_schemas import (
    BucketOptionMarketRequest,
    ChangeOIRequest,
    DIIActivityRequest,
    FuturesSmartlistRequest,
    InstitutionalActivityRequest,
    MarketHolidayRequest,
    MarketStatusRequest,
    MarketTimingRequest,
    MTFSmartlistRequest,
    OptionMarketRequest,
    OptionsSmartlistRequest,
    SmartlistAssetType,
    SmartlistCategory,
)
from services.market_information_service import MarketInformationService


router = APIRouter(
    prefix="/api/upstox/market-information",
    tags=["Market Information"],
)


def _validation_error(exc: ValidationError) -> RequestValidationError:
    return RequestValidationError(exc.errors())


def get_options_smartlist_query(
    asset_type: SmartlistAssetType = Query(...),
    category: SmartlistCategory = Query(...),
    page_number: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> OptionsSmartlistRequest:
    try:
        return OptionsSmartlistRequest(
            asset_type=asset_type,
            category=category,
            page_number=page_number,
            page_size=page_size,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_futures_smartlist_query(
    asset_type: SmartlistAssetType = Query(...),
    category: SmartlistCategory = Query(...),
    page_number: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> FuturesSmartlistRequest:
    try:
        return FuturesSmartlistRequest(
            asset_type=asset_type,
            category=category,
            page_number=page_number,
            page_size=page_size,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_mtf_smartlist_query(
    page_number: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> MTFSmartlistRequest:
    return MTFSmartlistRequest(
        page_number=page_number,
        page_size=page_size,
    )


def get_fii_query(
    data_type: str = Query(..., min_length=1),
    interval: str = Query(...),
    from_date: date | None = Query(default=None, alias="from"),
) -> InstitutionalActivityRequest:
    try:
        return InstitutionalActivityRequest(
            data_type=data_type,
            interval=interval,
            from_date=from_date,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_dii_query(
    interval: str = Query(...),
    from_date: date | None = Query(default=None, alias="from"),
) -> DIIActivityRequest:
    try:
        return DIIActivityRequest(
            interval=interval,
            from_date=from_date,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_option_market_query(
    instrument_key: str = Query(..., min_length=1),
    expiry: str = Query(...),
    data_date: date = Query(..., alias="date"),
) -> OptionMarketRequest:
    try:
        return OptionMarketRequest(
            instrument_key=instrument_key,
            expiry=expiry,
            data_date=data_date,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_change_oi_query(
    instrument_key: str = Query(..., min_length=1),
    expiry: str = Query(...),
    data_date: date = Query(..., alias="date"),
    interval: int = Query(..., ge=1),
) -> ChangeOIRequest:
    try:
        return ChangeOIRequest(
            instrument_key=instrument_key,
            expiry=expiry,
            data_date=data_date,
            interval=interval,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_bucket_option_market_query(
    instrument_key: str = Query(..., min_length=1),
    expiry: str = Query(...),
    data_date: date = Query(..., alias="date"),
    bucket_interval: int = Query(..., ge=1),
) -> BucketOptionMarketRequest:
    try:
        return BucketOptionMarketRequest(
            instrument_key=instrument_key,
            expiry=expiry,
            data_date=data_date,
            bucket_interval=bucket_interval,
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def get_holiday_query(
    data_date: date | None = Query(default=None, alias="date"),
) -> MarketHolidayRequest:
    return MarketHolidayRequest(data_date=data_date)


@router.get("/smartlist/options/{upstox_user_id}")
async def get_options_smartlist(
    upstox_user_id: str,
    query: OptionsSmartlistRequest = Depends(get_options_smartlist_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_options_smartlist(
        upstox_user_id, query, db
    )


@router.get("/smartlist/futures/{upstox_user_id}")
async def get_futures_smartlist(
    upstox_user_id: str,
    query: FuturesSmartlistRequest = Depends(get_futures_smartlist_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_futures_smartlist(
        upstox_user_id, query, db
    )


@router.get("/smartlist/mtf/{upstox_user_id}")
async def get_mtf_smartlist(
    upstox_user_id: str,
    query: MTFSmartlistRequest = Depends(get_mtf_smartlist_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_mtf_smartlist(
        upstox_user_id, query, db
    )


@router.get("/fii/{upstox_user_id}")
async def get_fii_activity(
    upstox_user_id: str,
    query: InstitutionalActivityRequest = Depends(get_fii_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_fii_activity(
        upstox_user_id, query, db
    )


@router.get("/dii/{upstox_user_id}")
async def get_dii_activity(
    upstox_user_id: str,
    query: DIIActivityRequest = Depends(get_dii_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_dii_activity(
        upstox_user_id, query, db
    )


@router.get("/oi/{upstox_user_id}")
async def get_open_interest(
    upstox_user_id: str,
    query: OptionMarketRequest = Depends(get_option_market_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_open_interest(
        upstox_user_id, query, db
    )


@router.get("/change-oi/{upstox_user_id}")
async def get_change_open_interest(
    upstox_user_id: str,
    query: ChangeOIRequest = Depends(get_change_oi_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_change_open_interest(
        upstox_user_id, query, db
    )


@router.get("/max-pain/{upstox_user_id}")
async def get_max_pain(
    upstox_user_id: str,
    query: BucketOptionMarketRequest = Depends(get_bucket_option_market_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_max_pain(
        upstox_user_id, query, db
    )


@router.get("/pcr/{upstox_user_id}")
async def get_put_call_ratio(
    upstox_user_id: str,
    query: BucketOptionMarketRequest = Depends(get_bucket_option_market_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_put_call_ratio(
        upstox_user_id, query, db
    )


@router.get("/holidays/{upstox_user_id}")
async def get_market_holidays(
    upstox_user_id: str,
    query: MarketHolidayRequest = Depends(get_holiday_query),
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_market_holidays(
        upstox_user_id, query, db
    )


@router.get("/timings/{upstox_user_id}/{data_date}")
async def get_market_timings(
    upstox_user_id: str,
    data_date: date,
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_market_timings(
        upstox_user_id,
        MarketTimingRequest(data_date=data_date),
        db,
    )


@router.get("/status/{upstox_user_id}/{exchange}")
async def get_exchange_status(
    upstox_user_id: str,
    exchange: str,
    db: Session = Depends(get_db),
):
    return await MarketInformationService.get_exchange_status(
        upstox_user_id,
        MarketStatusRequest(exchange=exchange),
        db,
    )
