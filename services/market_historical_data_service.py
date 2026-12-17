import logging
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from config.market_historical_data_config import (
    market_historical_data_settings,
)
from models.upstox_user_login import AccessToken
from models.market_historical_data import (
    MarketHistoricalCandle,
    MarketIntradayCandle,
)
from schemas.market_historical_data_schemas import (
    ExpiredContractQuery,
    ExpiredHistoricalCandleQuery,
    ExpiriesQuery,
    HistoricalCandleQuery,
    IntradayCandleQuery,
)


logger = logging.getLogger(__name__)


class MarketHistoricalDataService:
    """Retrieve Historical and Intraday Candle Data V3 from Upstox."""

    @staticmethod
    def get_access_token(
        upstox_user_id: str,
        db: Session,
    ) -> str:
        token_record = (
            db.query(AccessToken)
            .filter(AccessToken.upstox_user_id == upstox_user_id)
            .order_by(AccessToken.id.desc())
            .first()
        )

        if not token_record or not token_record.access_token:
            raise HTTPException(
                status_code=401,
                detail=(
                    "A valid Upstox access token was not found for this user."
                ),
            )

        return token_record.access_token

    @staticmethod
    def _headers(access_token: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _to_decimal(value: object) -> Decimal | None:
        if value is None or value == "":
            return None

        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None

        return decimal_value if decimal_value.is_finite() else None

    @staticmethod
    def _to_integer(value: object) -> int | None:
        decimal_value = MarketHistoricalDataService._to_decimal(value)

        if (
            decimal_value is None
            or decimal_value != decimal_value.to_integral_value()
        ):
            return None

        return int(decimal_value)

    @staticmethod
    def _save_candles(
        *,
        db: Session,
        upstox_user_id: str,
        instrument_key: str,
        candle_type: str,
        candle_model: (
            type[MarketHistoricalCandle] | type[MarketIntradayCandle]
        ),
        unit: str,
        interval: int,
        response_data: dict,
    ) -> int:
        """Synchronize one user/instrument/unit candle series with Upstox."""
        response_body = response_data.get("data", {})
        candles = (
            response_body.get("candles", [])
            if isinstance(response_body, dict)
            else []
        )

        if not isinstance(candles, list):
            return 0

        parsed_candles_by_timestamp = {}

        for candle in candles:
            if not isinstance(candle, (list, tuple)) or len(candle) < 5:
                continue

            candle_timestamp = str(candle[0] or "").strip()
            open_price = MarketHistoricalDataService._to_decimal(candle[1])
            high_price = MarketHistoricalDataService._to_decimal(candle[2])
            low_price = MarketHistoricalDataService._to_decimal(candle[3])
            close_price = MarketHistoricalDataService._to_decimal(candle[4])

            if not candle_timestamp or None in {
                open_price,
                high_price,
                low_price,
                close_price,
            }:
                continue

            parsed_candles_by_timestamp[candle_timestamp] = {
                "candle_timestamp": candle_timestamp,
                "open_price": open_price,
                "high_price": high_price,
                "low_price": low_price,
                "close_price": close_price,
                "volume": (
                    MarketHistoricalDataService._to_integer(candle[5])
                    if len(candle) > 5
                    else None
                ),
                "open_interest": (
                    MarketHistoricalDataService._to_integer(candle[6])
                    if len(candle) > 6
                    else None
                ),
            }

        # Do not delete saved data when Upstox returns malformed candle rows.
        # A valid empty candle array, however, means this series has no rows
        # and must therefore be synchronized to empty.
        if candles and not parsed_candles_by_timestamp:
            logger.warning(
                "Upstox returned no valid %s candle rows for user %s",
                candle_type,
                upstox_user_id,
            )
            return 0

        try:
            existing_candles = (
                db.query(candle_model)
                .filter(
                    candle_model.upstox_user_id == upstox_user_id,
                    candle_model.instrument_key == instrument_key,
                    candle_model.candle_type == candle_type,
                    candle_model.unit == unit,
                )
                .all()
            )
            existing_by_timestamp = {
                candle.candle_timestamp: []
                for candle in existing_candles
            }
            for candle in existing_candles:
                existing_by_timestamp[candle.candle_timestamp].append(candle)

            for candle_values in parsed_candles_by_timestamp.values():
                matching_candles = existing_by_timestamp.pop(
                    candle_values["candle_timestamp"],
                    [],
                )

                if matching_candles:
                    saved_candle = next(
                        (
                            candle
                            for candle in matching_candles
                            if candle.interval == interval
                        ),
                        matching_candles[0],
                    )

                    for field, value in candle_values.items():
                        setattr(saved_candle, field, value)

                    saved_candle.interval = interval

                    for duplicate_candle in matching_candles:
                        if duplicate_candle is not saved_candle:
                            db.delete(duplicate_candle)

                    continue

                db.add(candle_model(
                    upstox_user_id=upstox_user_id,
                    instrument_key=instrument_key,
                    candle_type=candle_type,
                    unit=unit,
                    interval=interval,
                    **candle_values,
                ))

            for saved_candles in existing_by_timestamp.values():
                for saved_candle in saved_candles:
                    db.delete(saved_candle)

            db.commit()

        except Exception as exc:
            db.rollback()
            logger.exception(
                "Unable to save %s candles for upstox_user_id=%s",
                candle_type,
                upstox_user_id,
            )
            raise HTTPException(
                status_code=500,
                detail=(
                    "Upstox candle data was received but could not be "
                    "saved to the database."
                ),
            ) from exc

        return len(parsed_candles_by_timestamp)

    @staticmethod
    async def _get_candles(
        *,
        url: str,
        access_token: str,
        upstox_user_id: str,
    ) -> dict:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    url,
                    headers=MarketHistoricalDataService._headers(access_token),
                )

        except httpx.TimeoutException as exc:
            logger.exception(
                "Historical candle request timed out for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=504,
                detail="The Upstox historical candle request timed out.",
            ) from exc

        except httpx.RequestError as exc:
            logger.exception(
                "Historical candle connection failed for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the Upstox API.",
            ) from exc

        try:
            response_data = response.json()
        except ValueError:
            response_data = {
                "detail": "Upstox returned an invalid JSON response.",
            }

        if not response.is_success:
            logger.warning(
                "Historical candle request failed for upstox_user_id=%s, "
                "status=%s",
                upstox_user_id,
                response.status_code,
            )
            raise HTTPException(
                status_code=response.status_code,
                detail=response_data,
            )

        if not isinstance(response_data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected candle response format.",
            )

        return response_data

    @staticmethod
    async def get_historical_candles(
        upstox_user_id: str,
        query: HistoricalCandleQuery,
        db: Session,
    ) -> dict:
        access_token = MarketHistoricalDataService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )

        instrument_key = quote(query.instrument_key, safe="")
        url = (
            f"{market_historical_data_settings.UPSTOX_HISTORICAL_CANDLE_URL.rstrip('/')}"
            f"/{instrument_key}/{query.unit}/{query.interval}/{query.to_date.isoformat()}"
        )

        if query.from_date:
            url = f"{url}/{query.from_date.isoformat()}"

        response_data = await MarketHistoricalDataService._get_candles(
            url=url,
            access_token=access_token,
            upstox_user_id=upstox_user_id,
        )

        MarketHistoricalDataService._save_candles(
            db=db,
            upstox_user_id=upstox_user_id,
            instrument_key=query.instrument_key,
            candle_type="historical",
            candle_model=MarketHistoricalCandle,
            unit=query.unit,
            interval=query.interval,
            response_data=response_data,
        )

        return response_data

    @staticmethod
    async def get_intraday_candles(
        upstox_user_id: str,
        query: IntradayCandleQuery,
        db: Session,
    ) -> dict:
        access_token = MarketHistoricalDataService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )

        instrument_key = quote(query.instrument_key, safe="")
        url = (
            f"{market_historical_data_settings.UPSTOX_INTRADAY_CANDLE_URL.rstrip('/')}"
            f"/{instrument_key}/{query.unit}/{query.interval}"
        )

        response_data = await MarketHistoricalDataService._get_candles(
            url=url,
            access_token=access_token,
            upstox_user_id=upstox_user_id,
        )

        MarketHistoricalDataService._save_candles(
            db=db,
            upstox_user_id=upstox_user_id,
            instrument_key=query.instrument_key,
            candle_type="intraday",
            candle_model=MarketIntradayCandle,
            unit=query.unit,
            interval=query.interval,
            response_data=response_data,
        )

        return response_data

    # Expired Instruments API service methods.
    @staticmethod
    async def get_expiries(
        upstox_user_id: str,
        query: ExpiriesQuery,
        db: Session,
    ) -> dict:
        access_token = MarketHistoricalDataService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        instrument_key = quote(query.instrument_key, safe="")
        url = (
            f"{market_historical_data_settings.UPSTOX_EXPIRED_INSTRUMENT_EXPIRIES_URL}"
            f"?instrument_key={instrument_key}"
        )

        return await MarketHistoricalDataService._get_candles(
            url=url,
            access_token=access_token,
            upstox_user_id=upstox_user_id,
        )

    @staticmethod
    async def get_expired_option_contracts(
        upstox_user_id: str,
        query: ExpiredContractQuery,
        db: Session,
    ) -> dict:
        return await MarketHistoricalDataService._get_expired_contracts(
            contract_url=(
                market_historical_data_settings.UPSTOX_EXPIRED_OPTION_CONTRACT_URL
            ),
            upstox_user_id=upstox_user_id,
            query=query,
            db=db,
        )

    @staticmethod
    async def get_expired_future_contracts(
        upstox_user_id: str,
        query: ExpiredContractQuery,
        db: Session,
    ) -> dict:
        return await MarketHistoricalDataService._get_expired_contracts(
            contract_url=(
                market_historical_data_settings.UPSTOX_EXPIRED_FUTURE_CONTRACT_URL
            ),
            upstox_user_id=upstox_user_id,
            query=query,
            db=db,
        )

    @staticmethod
    async def _get_expired_contracts(
        contract_url: str,
        upstox_user_id: str,
        query: ExpiredContractQuery,
        db: Session,
    ) -> dict:
        access_token = MarketHistoricalDataService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        instrument_key = quote(query.instrument_key, safe="")
        url = (
            f"{contract_url}?instrument_key={instrument_key}"
            f"&expiry_date={query.expiry_date.isoformat()}"
        )

        return await MarketHistoricalDataService._get_candles(
            url=url,
            access_token=access_token,
            upstox_user_id=upstox_user_id,
        )

    @staticmethod
    async def get_expired_historical_candles(
        upstox_user_id: str,
        query: ExpiredHistoricalCandleQuery,
        db: Session,
    ) -> dict:
        access_token = MarketHistoricalDataService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        expired_instrument_key = quote(query.expired_instrument_key, safe="")
        url = (
            f"{market_historical_data_settings.UPSTOX_EXPIRED_HISTORICAL_CANDLE_URL}"
            f"/{expired_instrument_key}/{query.interval}"
            f"/{query.to_date.isoformat()}/{query.from_date.isoformat()}"
        )

        response_data = await MarketHistoricalDataService._get_candles(
            url=url,
            access_token=access_token,
            upstox_user_id=upstox_user_id,
        )
        unit, interval = _expired_candle_unit_and_interval(query.interval)

        MarketHistoricalDataService._save_candles(
            db=db,
            upstox_user_id=upstox_user_id,
            instrument_key=query.expired_instrument_key,
            candle_type="expired",
            candle_model=MarketHistoricalCandle,
            unit=unit,
            interval=interval,
            response_data=response_data,
        )

        return response_data


def _expired_candle_unit_and_interval(interval: str) -> tuple[str, int]:
    if interval == "day":
        return "days", 1

    return "minutes", int(interval.removesuffix("minute"))
