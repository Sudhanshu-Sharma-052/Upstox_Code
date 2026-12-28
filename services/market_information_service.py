import logging
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from config.market_information_config import market_information_settings
from models.market_information import MarketInformationRecord
from models.upstox_user_login import AccessToken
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
)


logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


class MarketInformationService:
    """Retrieve and synchronize Upstox Market Information API data."""

    @staticmethod
    def get_access_token(upstox_user_id: str, db: Session) -> str:
        token_record = (
            db.query(AccessToken)
            .filter(AccessToken.upstox_user_id == upstox_user_id)
            .order_by(AccessToken.id.desc())
            .first()
        )

        if not token_record or not token_record.access_token:
            raise HTTPException(
                status_code=401,
                detail="A valid Upstox access token was not found for this user.",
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
    async def _get_data(
        *,
        url: str,
        access_token: str,
        params: dict[str, str],
        upstox_user_id: str,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    url,
                    headers=MarketInformationService._headers(access_token),
                    params=params,
                )
        except httpx.TimeoutException as exc:
            logger.exception(
                "Market information request timed out for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=504,
                detail="The Upstox market information request timed out.",
            ) from exc
        except httpx.RequestError as exc:
            logger.exception(
                "Market information connection failed for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the Upstox market information API.",
            ) from exc

        try:
            response_data = response.json()
        except ValueError:
            response_data = {
                "detail": "Upstox returned an invalid JSON response.",
            }

        if not response.is_success:
            raise HTTPException(
                status_code=response.status_code,
                detail=response_data,
            )

        if (
            not isinstance(response_data, dict)
            or response_data.get("status") != "success"
            or "data" not in response_data
        ):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected market information response.",
            )

        return response_data

    @staticmethod
    def _sync_records(
        *,
        db: Session,
        upstox_user_id: str,
        api_name: str,
        scope_key: str,
        records: dict[str, dict[str, Any]],
        metadata: dict[str, Any],
    ) -> None:
        """Insert new records, update existing records, and delete stale scope records."""
        try:
            existing_by_key = {
                record.record_key: record
                for record in db.query(MarketInformationRecord).filter(
                    MarketInformationRecord.upstox_user_id == upstox_user_id,
                    MarketInformationRecord.api_name == api_name,
                    MarketInformationRecord.scope_key == scope_key,
                ).all()
            }

            for record_key, payload in records.items():
                record = existing_by_key.pop(record_key, None)

                if record is None:
                    db.add(MarketInformationRecord(
                        upstox_user_id=upstox_user_id,
                        api_name=api_name,
                        scope_key=scope_key,
                        record_key=record_key,
                        payload=payload,
                        response_metadata=metadata,
                    ))
                    continue

                record.payload = payload
                record.response_metadata = metadata

            for stale_record in existing_by_key.values():
                db.delete(stale_record)

            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception(
                "Unable to synchronize %s for upstox_user_id=%s",
                api_name,
                upstox_user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Upstox data was received but could not be saved to the database.",
            ) from exc

    @staticmethod
    def _scope(*values: object) -> str:
        return "|".join(
            value.isoformat() if isinstance(value, date) else str(value)
            for value in values
        )

    @staticmethod
    def _expiry_value(value: date | str) -> str:
        return value.isoformat() if isinstance(value, date) else value

    @staticmethod
    def _ist_time(timestamp: object) -> str | None:
        """Convert an Upstox millisecond timestamp to Indian Standard Time."""
        try:
            return datetime.fromtimestamp(
                int(timestamp) / 1000,
                IST,
            ).isoformat()
        except (TypeError, ValueError, OSError):
            return None

    @staticmethod
    def _smartlist_records(data: object) -> tuple[dict[str, dict], dict]:
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected smartlist response format.",
            )

        smartlist = data.get("smartlist")
        if not isinstance(smartlist, list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected smartlist response format.",
            )

        records = {}
        for item in smartlist:
            if not isinstance(item, dict):
                continue

            instrument_key = str(item.get("instrument_key") or "").strip()
            if instrument_key:
                records[instrument_key] = item

        metadata = {
            key: value
            for key, value in data.items()
            if key != "smartlist"
        }
        return records, metadata

    @staticmethod
    async def _get_smartlist(
        *,
        upstox_user_id: str,
        db: Session,
        api_name: str,
        url: str,
        asset_type: str | None,
        category: str | None,
        page_number: int,
        page_size: int,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        params = {
            "page_number": str(page_number),
            "page_size": str(page_size),
        }
        if asset_type is not None:
            params["asset_type"] = asset_type
        if category is not None:
            params["category"] = category

        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )
        records, metadata = MarketInformationService._smartlist_records(
            response_data["data"]
        )
        scope_key = MarketInformationService._scope(
            asset_type or "STOCK",
            category or "MTF",
            page_number,
        )
        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name=api_name,
            scope_key=scope_key,
            records=records,
            metadata=metadata,
        )
        return response_data

    @staticmethod
    async def get_options_smartlist(
        upstox_user_id: str,
        query: OptionsSmartlistRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_smartlist(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="options_smartlist",
            url=market_information_settings.UPSTOX_MARKET_SMARTLIST_OPTIONS_URL,
            asset_type=query.asset_type,
            category=query.category,
            page_number=query.page_number,
            page_size=query.page_size,
        )

    @staticmethod
    async def get_futures_smartlist(
        upstox_user_id: str,
        query: FuturesSmartlistRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_smartlist(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="futures_smartlist",
            url=market_information_settings.UPSTOX_MARKET_SMARTLIST_FUTURES_URL,
            asset_type=query.asset_type,
            category=query.category,
            page_number=query.page_number,
            page_size=query.page_size,
        )

    @staticmethod
    async def get_mtf_smartlist(
        upstox_user_id: str,
        query: MTFSmartlistRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_smartlist(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="mtf_smartlist",
            url=market_information_settings.UPSTOX_MARKET_SMARTLIST_MTF_URL,
            asset_type=None,
            category=None,
            page_number=query.page_number,
            page_size=query.page_size,
        )

    @staticmethod
    async def _get_institutional_activity(
        *,
        upstox_user_id: str,
        db: Session,
        api_name: str,
        url: str,
        data_types: list[str],
        interval: str,
        from_date: date | None,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        params = {
            "data_type": ",".join(data_types),
            "interval": interval,
        }
        if from_date is not None:
            params["from"] = from_date.isoformat()

        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )
        activity_data = response_data["data"]
        if not isinstance(activity_data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected institutional activity format.",
            )

        for data_type in data_types:
            activity_records = activity_data.get(data_type, [])
            if not isinstance(activity_records, list):
                activity_records = []

            records = {
                str(item["time_stamp"]): item
                for item in activity_records
                if isinstance(item, dict) and item.get("time_stamp") is not None
            }
            MarketInformationService._sync_records(
                db=db,
                upstox_user_id=upstox_user_id,
                api_name=api_name,
                scope_key=MarketInformationService._scope(
                    data_type,
                    interval,
                    from_date or "all",
                ),
                records=records,
                metadata={
                    "data_type": data_type,
                    "interval": interval,
                    "from": from_date.isoformat() if from_date else None,
                },
            )
        return response_data

    @staticmethod
    async def get_fii_activity(
        upstox_user_id: str,
        query: InstitutionalActivityRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_institutional_activity(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="fii_activity",
            url=market_information_settings.UPSTOX_MARKET_FII_URL,
            data_types=query.data_types,
            interval=query.interval,
            from_date=query.from_date,
        )

    @staticmethod
    async def get_dii_activity(
        upstox_user_id: str,
        query: DIIActivityRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_institutional_activity(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="dii_activity",
            url=market_information_settings.UPSTOX_MARKET_DII_URL,
            data_types=["NSE_EQ|CASH"],
            interval=query.interval,
            from_date=query.from_date,
        )

    @staticmethod
    def _option_market_params(query: OptionMarketRequest) -> dict[str, str]:
        return {
            "instrument_key": query.instrument_key,
            "expiry": MarketInformationService._expiry_value(query.expiry),
            "date": query.data_date.isoformat(),
        }

    @staticmethod
    def _strike_records(data: object) -> tuple[dict[str, dict], dict]:
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected option market response format.",
            )

        strike_list = data.get("call_put_oi_data_list")
        if not isinstance(strike_list, list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected option market response format.",
            )

        records = {
            "summary": {
                key: value
                for key, value in data.items()
                if key != "call_put_oi_data_list"
            }
        }
        for strike in strike_list:
            if not isinstance(strike, dict) or strike.get("strike_price") is None:
                continue

            records[f"strike:{strike['strike_price']}"] = strike

        metadata = {
            "instrument_key": data.get("instrument_key"),
            "expiry": data.get("expiry") or data.get("expiry_date"),
        }
        return records, metadata

    @staticmethod
    async def _get_option_market_data(
        *,
        upstox_user_id: str,
        db: Session,
        api_name: str,
        url: str,
        query: OptionMarketRequest,
        extra_params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        params = MarketInformationService._option_market_params(query)
        if extra_params:
            params.update(extra_params)

        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )
        records, metadata = MarketInformationService._strike_records(
            response_data["data"]
        )
        scope_values = [
            query.instrument_key,
            MarketInformationService._expiry_value(query.expiry),
            query.data_date,
        ]
        if extra_params:
            scope_values.extend(extra_params.values())

        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name=api_name,
            scope_key=MarketInformationService._scope(*scope_values),
            records=records,
            metadata=metadata,
        )
        return response_data

    @staticmethod
    async def get_open_interest(
        upstox_user_id: str,
        query: OptionMarketRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_option_market_data(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="open_interest",
            url=market_information_settings.UPSTOX_MARKET_OI_URL,
            query=query,
        )

    @staticmethod
    async def get_change_open_interest(
        upstox_user_id: str,
        query: ChangeOIRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_option_market_data(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="change_open_interest",
            url=market_information_settings.UPSTOX_MARKET_CHANGE_OI_URL,
            query=query,
            extra_params={"interval": str(query.interval)},
        )

    @staticmethod
    def _insight_records(data: object, value_name: str) -> tuple[dict[str, dict], dict]:
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected insight response format.",
            )

        insights = data.get("insights")
        if not isinstance(insights, list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected insight response format.",
            )

        records = {
            "summary": {
                key: value
                for key, value in data.items()
                if key != "insights"
            }
        }
        for insight in insights:
            if not isinstance(insight, dict) or not insight.get("time"):
                continue

            records[f"insight:{insight['time']}"] = insight

        return records, {
            "instrument_key": data.get("instrument_key"),
            "expiry_date": data.get("expiry_date"),
            "value_name": value_name,
        }

    @staticmethod
    async def _get_insight_data(
        *,
        upstox_user_id: str,
        db: Session,
        api_name: str,
        url: str,
        query: BucketOptionMarketRequest,
        value_name: str,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        params = MarketInformationService._option_market_params(query)
        params["bucket_interval"] = str(query.bucket_interval)
        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )
        records, metadata = MarketInformationService._insight_records(
            response_data["data"],
            value_name,
        )
        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name=api_name,
            scope_key=MarketInformationService._scope(
                query.instrument_key,
                MarketInformationService._expiry_value(query.expiry),
                query.data_date,
                query.bucket_interval,
            ),
            records=records,
            metadata=metadata,
        )
        return response_data

    @staticmethod
    async def get_max_pain(
        upstox_user_id: str,
        query: BucketOptionMarketRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_insight_data(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="max_pain",
            url=market_information_settings.UPSTOX_MARKET_MAX_PAIN_URL,
            query=query,
            value_name="max_pain",
        )

    @staticmethod
    async def get_put_call_ratio(
        upstox_user_id: str,
        query: BucketOptionMarketRequest,
        db: Session,
    ) -> dict[str, Any]:
        return await MarketInformationService._get_insight_data(
            upstox_user_id=upstox_user_id,
            db=db,
            api_name="put_call_ratio",
            url=market_information_settings.UPSTOX_MARKET_PCR_URL,
            query=query,
            value_name="pcr",
        )

    @staticmethod
    async def get_market_holidays(
        upstox_user_id: str,
        query: MarketHolidayRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        url = market_information_settings.UPSTOX_MARKET_HOLIDAYS_URL
        if query.data_date is not None:
            url = f"{url.rstrip('/')}/{query.data_date.isoformat()}"

        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params={},
            upstox_user_id=upstox_user_id,
        )
        holiday_data = response_data["data"]
        if not isinstance(holiday_data, list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected market holidays format.",
            )

        records = {
            str(holiday["date"]): holiday
            for holiday in holiday_data
            if isinstance(holiday, dict) and holiday.get("date")
        }
        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name="market_holidays",
            scope_key=MarketInformationService._scope(
                query.data_date or "current_year"
            ),
            records=records,
            metadata={
                "date": query.data_date.isoformat()
                if query.data_date
                else None,
            },
        )
        return response_data

    @staticmethod
    async def get_market_timings(
        upstox_user_id: str,
        query: MarketTimingRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        url = (
            f"{market_information_settings.UPSTOX_MARKET_TIMINGS_URL.rstrip('/')}"
            f"/{query.data_date.isoformat()}"
        )
        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params={},
            upstox_user_id=upstox_user_id,
        )
        timing_data = response_data["data"]
        if not isinstance(timing_data, list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected market timings format.",
            )

        # Add Indian Standard Time values to the Market Timings API response.
        formatted_timings = []
        for timing in timing_data:
            if not isinstance(timing, dict) or not timing.get("exchange"):
                continue

            formatted_timing = dict(timing)
            formatted_timing["start_time_ist"] = MarketInformationService._ist_time(
                timing.get("start_time")
            )
            formatted_timing["end_time_ist"] = MarketInformationService._ist_time(
                timing.get("end_time")
            )
            formatted_timings.append(formatted_timing)

        response_data["data"] = formatted_timings
        records = {
            str(timing["exchange"]): timing
            for timing in formatted_timings
        }
        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name="market_timings",
            scope_key=query.data_date.isoformat(),
            records=records,
            metadata={"date": query.data_date.isoformat()},
        )
        return response_data

    @staticmethod
    async def get_exchange_status(
        upstox_user_id: str,
        query: MarketStatusRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketInformationService.get_access_token(
            upstox_user_id,
            db,
        )
        url = (
            f"{market_information_settings.UPSTOX_MARKET_STATUS_URL.rstrip('/')}"
            f"/{query.exchange}"
        )
        response_data = await MarketInformationService._get_data(
            url=url,
            access_token=access_token,
            params={},
            upstox_user_id=upstox_user_id,
        )
        status_data = response_data["data"]
        if not isinstance(status_data, dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected exchange status format.",
            )

        # Add Indian Standard Time values to the Exchange Status API response.
        formatted_status = dict(status_data)
        formatted_status["last_updated_ist"] = MarketInformationService._ist_time(
            status_data.get("last_updated")
        )
        cas_status = status_data.get("cas_eligible_status")
        if isinstance(cas_status, dict):
            formatted_cas_status = dict(cas_status)
            formatted_cas_status["last_updated_ist"] = (
                MarketInformationService._ist_time(
                    cas_status.get("last_updated")
                )
            )
            formatted_status["cas_eligible_status"] = formatted_cas_status

        response_data["data"] = formatted_status
        exchange = str(formatted_status.get("exchange") or query.exchange)
        MarketInformationService._sync_records(
            db=db,
            upstox_user_id=upstox_user_id,
            api_name="exchange_status",
            scope_key=query.exchange,
            records={exchange: formatted_status},
            metadata={"exchange": query.exchange},
        )
        return response_data
