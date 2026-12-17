import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from config.market_quote_config import market_quote_settings
from models.market_quote import (
    MarketQuoteFull,
    MarketQuoteLTP,
    MarketQuoteOHLC,
    MarketQuoteOptionChain,
    MarketQuoteOptionContract,
    MarketQuoteOptionGreek,
)
from models.upstox_user_login import AccessToken
from schemas.market_quote_schemas import (
    FullMarketQuoteRequest,
    LTPQuoteRequest,
    OHLCQuoteRequest,
    OptionChainRequest,
    OptionContractsRequest,
    OptionGreekQuoteRequest,
)


logger = logging.getLogger(__name__)


class MarketQuoteService:
    """Retrieve and synchronize Upstox Market Quote V3 data."""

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
        decimal_value = MarketQuoteService._to_decimal(value)

        if (
            decimal_value is None
            or decimal_value != decimal_value.to_integral_value()
        ):
            return None

        return int(decimal_value)

    @staticmethod
    async def _get_market_data(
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
                    headers=MarketQuoteService._headers(access_token),
                    params=params,
                )
        except httpx.TimeoutException as exc:
            logger.exception(
                "Market quote request timed out for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=504,
                detail="The Upstox market quote request timed out.",
            ) from exc
        except httpx.RequestError as exc:
            logger.exception(
                "Market quote connection failed for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the Upstox market quote API.",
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
        ):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected market quote response format.",
            )

        return response_data

    @staticmethod
    async def _get_quote_data(
        *,
        url: str,
        access_token: str,
        params: dict[str, str],
        upstox_user_id: str,
    ) -> dict[str, Any]:
        response_data = await MarketQuoteService._get_market_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )

        if not isinstance(response_data.get("data"), dict):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected market quote response format.",
            )

        return response_data

    @staticmethod
    async def _get_option_data(
        *,
        url: str,
        access_token: str,
        params: dict[str, str],
        upstox_user_id: str,
    ) -> dict[str, Any]:
        response_data = await MarketQuoteService._get_market_data(
            url=url,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )

        if not isinstance(response_data.get("data"), list):
            raise HTTPException(
                status_code=502,
                detail="Upstox returned an unexpected option response format.",
            )

        return response_data

    @staticmethod
    def _sync_records(
        *,
        db: Session,
        model: (
            type[MarketQuoteFull]
            | type[MarketQuoteOHLC]
            | type[MarketQuoteLTP]
            | type[MarketQuoteOptionGreek]
        ),
        upstox_user_id: str,
        requested_instrument_keys: list[str],
        quote_values_by_token: dict[str, dict[str, object]],
        scope: dict[str, str] | None = None,
    ) -> None:
        """Insert new rows, update returned rows, and delete stale requested rows."""
        scope = scope or {}
        requested_tokens = set(requested_instrument_keys)
        returned_values = {
            token: values
            for token, values in quote_values_by_token.items()
            if token in requested_tokens
        }

        try:
            existing_query = db.query(model).filter(
                model.upstox_user_id == upstox_user_id,
                model.instrument_token.in_(requested_tokens),
            )
            for field_name, value in scope.items():
                existing_query = existing_query.filter(
                    getattr(model, field_name) == value
                )

            existing_by_token = {}
            duplicate_records = []

            for record in existing_query.order_by(
                model.updated_at.desc(),
                model.id.desc(),
            ).all():
                if record.instrument_token in existing_by_token:
                    duplicate_records.append(record)
                    continue

                existing_by_token[record.instrument_token] = record

            for instrument_token, quote_values in returned_values.items():
                record = existing_by_token.pop(instrument_token, None)

                if record is None:
                    db.add(model(
                        upstox_user_id=upstox_user_id,
                        instrument_token=instrument_token,
                        **scope,
                        **quote_values,
                    ))
                    continue

                for field_name, value in quote_values.items():
                    setattr(record, field_name, value)

            for stale_record in existing_by_token.values():
                db.delete(stale_record)

            for duplicate_record in duplicate_records:
                db.delete(duplicate_record)

            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception(
                "Unable to synchronize market quote data for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Upstox quote data was received but could not be saved to the database.",
            ) from exc

    @staticmethod
    def _ohlc_values(response_data: dict[str, Any]) -> dict[str, dict[str, object]]:
        quote_values_by_token = {}

        for response_key, quote in response_data["data"].items():
            if not isinstance(quote, dict):
                continue

            instrument_token = str(quote.get("instrument_token") or "").strip()
            if not instrument_token:
                continue

            previous = quote.get("prev_ohlc")
            live = quote.get("live_ohlc")
            previous = previous if isinstance(previous, dict) else {}
            live = live if isinstance(live, dict) else {}

            quote_values_by_token[instrument_token] = {
                "response_key": str(response_key),
                "last_price": MarketQuoteService._to_decimal(quote.get("last_price")),
                "prev_open": MarketQuoteService._to_decimal(previous.get("open")),
                "prev_high": MarketQuoteService._to_decimal(previous.get("high")),
                "prev_low": MarketQuoteService._to_decimal(previous.get("low")),
                "prev_close": MarketQuoteService._to_decimal(previous.get("close")),
                "prev_volume": MarketQuoteService._to_integer(previous.get("volume")),
                "prev_ts": MarketQuoteService._to_integer(previous.get("ts")),
                "live_open": MarketQuoteService._to_decimal(live.get("open")),
                "live_high": MarketQuoteService._to_decimal(live.get("high")),
                "live_low": MarketQuoteService._to_decimal(live.get("low")),
                "live_close": MarketQuoteService._to_decimal(live.get("close")),
                "live_volume": MarketQuoteService._to_integer(live.get("volume")),
                "live_ts": MarketQuoteService._to_integer(live.get("ts")),
            }

        return quote_values_by_token

    @staticmethod
    def _full_quote_values(
        response_data: dict[str, Any],
    ) -> dict[str, dict[str, object]]:
        quote_values_by_token = {}

        for response_key, quote in response_data["data"].items():
            if not isinstance(quote, dict):
                continue

            instrument_token = str(quote.get("instrument_token") or "").strip()
            if not instrument_token:
                continue

            ohlc = quote.get("ohlc")
            depth = quote.get("depth")
            ohlc = ohlc if isinstance(ohlc, dict) else {}
            depth = depth if isinstance(depth, dict) else {}
            buy_depth = depth.get("buy")
            sell_depth = depth.get("sell")

            quote_values_by_token[instrument_token] = {
                "response_key": str(response_key),
                "symbol": str(quote.get("symbol") or "").strip() or None,
                "quote_timestamp": (
                    str(quote.get("timestamp"))
                    if quote.get("timestamp") is not None
                    else None
                ),
                "last_price": MarketQuoteService._to_decimal(quote.get("last_price")),
                "volume": MarketQuoteService._to_integer(quote.get("volume")),
                "average_price": MarketQuoteService._to_decimal(quote.get("average_price")),
                "oi": MarketQuoteService._to_integer(quote.get("oi")),
                "net_change": MarketQuoteService._to_decimal(quote.get("net_change")),
                "total_buy_quantity": MarketQuoteService._to_integer(quote.get("total_buy_quantity")),
                "total_sell_quantity": MarketQuoteService._to_integer(quote.get("total_sell_quantity")),
                "lower_circuit_limit": MarketQuoteService._to_decimal(quote.get("lower_circuit_limit")),
                "upper_circuit_limit": MarketQuoteService._to_decimal(quote.get("upper_circuit_limit")),
                "last_trade_time": (
                    str(quote.get("last_trade_time"))
                    if quote.get("last_trade_time") is not None
                    else None
                ),
                "oi_day_high": MarketQuoteService._to_integer(quote.get("oi_day_high")),
                "oi_day_low": MarketQuoteService._to_integer(quote.get("oi_day_low")),
                "prev_close_price": MarketQuoteService._to_decimal(quote.get("prev_close_price")),
                "year_high": MarketQuoteService._to_decimal(quote.get("year_high")),
                "year_low": MarketQuoteService._to_decimal(quote.get("year_low")),
                "previous_oi": MarketQuoteService._to_integer(quote.get("previous_oi")),
                "ohlc_open": MarketQuoteService._to_decimal(ohlc.get("open")),
                "ohlc_high": MarketQuoteService._to_decimal(ohlc.get("high")),
                "ohlc_low": MarketQuoteService._to_decimal(ohlc.get("low")),
                "ohlc_close": MarketQuoteService._to_decimal(ohlc.get("close")),
                "ohlc_volume": MarketQuoteService._to_integer(ohlc.get("volume")),
                "ohlc_ts": MarketQuoteService._to_integer(ohlc.get("ts")),
                "buy_depth": buy_depth if isinstance(buy_depth, list) else None,
                "sell_depth": sell_depth if isinstance(sell_depth, list) else None,
                "indicative_equilibrium_price": MarketQuoteService._to_decimal(
                    quote.get("indicative_equilibrium_price")
                ),
                "reference_price": MarketQuoteService._to_decimal(quote.get("reference_price")),
                "indicative_equilibrium_quantity": MarketQuoteService._to_integer(
                    quote.get("indicative_equilibrium_quantity")
                ),
                "indicative_imbalance_quantity_total": MarketQuoteService._to_integer(
                    quote.get("indicative_imbalance_quantity_total")
                ),
                "indicative_imbalance_quantity_market": MarketQuoteService._to_integer(
                    quote.get("indicative_imbalance_quantity_market")
                ),
                "cas_eligible": (
                    quote.get("cas_eligible")
                    if isinstance(quote.get("cas_eligible"), bool)
                    else None
                ),
            }

        return quote_values_by_token

    @staticmethod
    def _ltp_values(response_data: dict[str, Any]) -> dict[str, dict[str, object]]:
        quote_values_by_token = {}

        for response_key, quote in response_data["data"].items():
            if not isinstance(quote, dict):
                continue

            instrument_token = str(quote.get("instrument_token") or "").strip()
            if not instrument_token:
                continue

            quote_values_by_token[instrument_token] = {
                "response_key": str(response_key),
                "last_price": MarketQuoteService._to_decimal(quote.get("last_price")),
                "ltq": MarketQuoteService._to_integer(quote.get("ltq")),
                "volume": MarketQuoteService._to_integer(quote.get("volume")),
                "cp": MarketQuoteService._to_decimal(quote.get("cp")),
            }

        return quote_values_by_token

    @staticmethod
    def _option_greek_values(
        response_data: dict[str, Any],
    ) -> dict[str, dict[str, object]]:
        quote_values_by_token = {}

        for response_key, quote in response_data["data"].items():
            if not isinstance(quote, dict):
                continue

            instrument_token = str(quote.get("instrument_token") or "").strip()
            if not instrument_token:
                continue

            quote_values_by_token[instrument_token] = {
                "response_key": str(response_key),
                "last_price": MarketQuoteService._to_decimal(quote.get("last_price")),
                "ltq": MarketQuoteService._to_integer(quote.get("ltq")),
                "volume": MarketQuoteService._to_integer(quote.get("volume")),
                "cp": MarketQuoteService._to_decimal(quote.get("cp")),
                "iv": MarketQuoteService._to_decimal(quote.get("iv")),
                "vega": MarketQuoteService._to_decimal(quote.get("vega")),
                "gamma": MarketQuoteService._to_decimal(quote.get("gamma")),
                "theta": MarketQuoteService._to_decimal(quote.get("theta")),
                "delta": MarketQuoteService._to_decimal(quote.get("delta")),
                "oi": MarketQuoteService._to_integer(quote.get("oi")),
            }

        return quote_values_by_token

    @staticmethod
    def _to_date(value: object) -> date | None:
        if value is None or value == "":
            return None

        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None

    @staticmethod
    def _option_contract_values(
        response_data: dict[str, Any],
        underlying_key: str,
    ) -> dict[str, dict[str, object]]:
        contract_values_by_key = {}

        for contract in response_data["data"]:
            if not isinstance(contract, dict):
                continue

            instrument_key = str(contract.get("instrument_key") or "").strip()
            contract_underlying_key = str(
                contract.get("underlying_key") or underlying_key
            ).strip()
            if not instrument_key or contract_underlying_key != underlying_key:
                continue

            contract_values_by_key[instrument_key] = {
                "name": str(contract.get("name") or "").strip() or None,
                "segment": str(contract.get("segment") or "").strip() or None,
                "exchange": str(contract.get("exchange") or "").strip() or None,
                "expiry": MarketQuoteService._to_date(contract.get("expiry")),
                "exchange_token": (
                    str(contract.get("exchange_token"))
                    if contract.get("exchange_token") is not None
                    else None
                ),
                "trading_symbol": (
                    str(contract.get("trading_symbol") or "").strip() or None
                ),
                "tick_size": MarketQuoteService._to_decimal(contract.get("tick_size")),
                "lot_size": MarketQuoteService._to_integer(contract.get("lot_size")),
                "instrument_type": (
                    str(contract.get("instrument_type") or "").strip() or None
                ),
                "freeze_quantity": MarketQuoteService._to_integer(
                    contract.get("freeze_quantity")
                ),
                "underlying_key": contract_underlying_key,
                "underlying_type": (
                    str(contract.get("underlying_type") or "").strip() or None
                ),
                "underlying_symbol": (
                    str(contract.get("underlying_symbol") or "").strip() or None
                ),
                "strike_price": MarketQuoteService._to_decimal(
                    contract.get("strike_price")
                ),
                "minimum_lot": MarketQuoteService._to_integer(
                    contract.get("minimum_lot")
                ),
                "weekly": (
                    contract.get("weekly")
                    if isinstance(contract.get("weekly"), bool)
                    else None
                ),
            }

        return contract_values_by_key

    @staticmethod
    def _sync_option_contracts(
        *,
        db: Session,
        upstox_user_id: str,
        query: OptionContractsRequest,
        response_data: dict[str, Any],
    ) -> None:
        contract_values_by_key = MarketQuoteService._option_contract_values(
            response_data,
            query.instrument_key,
        )
        response_expiries = {
            values["expiry"]
            for values in contract_values_by_key.values()
            if values["expiry"] is not None
        }

        try:
            existing_query = db.query(MarketQuoteOptionContract).filter(
                MarketQuoteOptionContract.upstox_user_id == upstox_user_id,
                MarketQuoteOptionContract.underlying_key == query.instrument_key,
            )

            if isinstance(query.expiry_date, date):
                existing_query = existing_query.filter(
                    MarketQuoteOptionContract.expiry == query.expiry_date
                )
            elif query.expiry_date is not None and response_expiries:
                existing_query = existing_query.filter(
                    MarketQuoteOptionContract.expiry.in_(response_expiries)
                )

            existing_by_key = {
                contract.instrument_key: contract
                for contract in existing_query.all()
            }

            for instrument_key, contract_values in contract_values_by_key.items():
                contract = existing_by_key.pop(instrument_key, None)

                if contract is None:
                    db.add(MarketQuoteOptionContract(
                        upstox_user_id=upstox_user_id,
                        instrument_key=instrument_key,
                        **contract_values,
                    ))
                    continue

                for field_name, value in contract_values.items():
                    setattr(contract, field_name, value)

            for stale_contract in existing_by_key.values():
                db.delete(stale_contract)

            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception(
                "Unable to synchronize option contracts for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Upstox option contract data could not be saved to the database.",
            ) from exc

    @staticmethod
    def _option_chain_side_values(
        prefix: str,
        option: object,
    ) -> dict[str, object]:
        option = option if isinstance(option, dict) else {}
        market_data = option.get("market_data")
        option_greeks = option.get("option_greeks")
        market_data = market_data if isinstance(market_data, dict) else {}
        option_greeks = (
            option_greeks if isinstance(option_greeks, dict) else {}
        )

        return {
            f"{prefix}_instrument_key": (
                str(option.get("instrument_key") or "").strip() or None
            ),
            f"{prefix}_ltp": MarketQuoteService._to_decimal(market_data.get("ltp")),
            f"{prefix}_volume": MarketQuoteService._to_integer(
                market_data.get("volume")
            ),
            f"{prefix}_oi": MarketQuoteService._to_integer(market_data.get("oi")),
            f"{prefix}_close_price": MarketQuoteService._to_decimal(
                market_data.get("close_price")
            ),
            f"{prefix}_bid_price": MarketQuoteService._to_decimal(
                market_data.get("bid_price")
            ),
            f"{prefix}_bid_qty": MarketQuoteService._to_integer(
                market_data.get("bid_qty")
            ),
            f"{prefix}_ask_price": MarketQuoteService._to_decimal(
                market_data.get("ask_price")
            ),
            f"{prefix}_ask_qty": MarketQuoteService._to_integer(
                market_data.get("ask_qty")
            ),
            f"{prefix}_prev_oi": MarketQuoteService._to_integer(
                market_data.get("prev_oi")
            ),
            f"{prefix}_vega": MarketQuoteService._to_decimal(option_greeks.get("vega")),
            f"{prefix}_theta": MarketQuoteService._to_decimal(option_greeks.get("theta")),
            f"{prefix}_gamma": MarketQuoteService._to_decimal(option_greeks.get("gamma")),
            f"{prefix}_delta": MarketQuoteService._to_decimal(option_greeks.get("delta")),
            f"{prefix}_iv": MarketQuoteService._to_decimal(option_greeks.get("iv")),
            f"{prefix}_pop": MarketQuoteService._to_decimal(option_greeks.get("pop")),
        }

    @staticmethod
    def _option_chain_values(
        response_data: dict[str, Any],
        underlying_key: str,
    ) -> dict[tuple[str, date, Decimal], dict[str, object]]:
        chain_values_by_identity = {}

        for chain in response_data["data"]:
            if not isinstance(chain, dict):
                continue

            chain_underlying_key = str(
                chain.get("underlying_key") or underlying_key
            ).strip()
            expiry = MarketQuoteService._to_date(chain.get("expiry"))
            strike_price = MarketQuoteService._to_decimal(chain.get("strike_price"))

            if (
                chain_underlying_key != underlying_key
                or expiry is None
                or strike_price is None
            ):
                continue

            chain_values = {
                "pcr": MarketQuoteService._to_decimal(chain.get("pcr")),
                "underlying_spot_price": MarketQuoteService._to_decimal(
                    chain.get("underlying_spot_price")
                ),
                **MarketQuoteService._option_chain_side_values(
                    "call",
                    chain.get("call_options"),
                ),
                **MarketQuoteService._option_chain_side_values(
                    "put",
                    chain.get("put_options"),
                ),
            }
            chain_values_by_identity[
                (chain_underlying_key, expiry, strike_price)
            ] = chain_values

        return chain_values_by_identity

    @staticmethod
    def _sync_option_chain(
        *,
        db: Session,
        upstox_user_id: str,
        query: OptionChainRequest,
        response_data: dict[str, Any],
    ) -> None:
        chain_values_by_identity = MarketQuoteService._option_chain_values(
            response_data,
            query.instrument_key,
        )
        response_expiries = {
            expiry
            for _, expiry, _ in chain_values_by_identity
        }

        try:
            existing_query = db.query(MarketQuoteOptionChain).filter(
                MarketQuoteOptionChain.upstox_user_id == upstox_user_id,
                MarketQuoteOptionChain.underlying_key == query.instrument_key,
            )

            if isinstance(query.expiry_date, date):
                existing_query = existing_query.filter(
                    MarketQuoteOptionChain.expiry == query.expiry_date
                )
            elif response_expiries:
                existing_query = existing_query.filter(
                    MarketQuoteOptionChain.expiry.in_(response_expiries)
                )
            else:
                return

            existing_by_identity = {
                (
                    chain.underlying_key,
                    chain.expiry,
                    chain.strike_price,
                ): chain
                for chain in existing_query.all()
            }

            for identity, chain_values in chain_values_by_identity.items():
                chain = existing_by_identity.pop(identity, None)

                if chain is None:
                    underlying_key, expiry, strike_price = identity
                    db.add(MarketQuoteOptionChain(
                        upstox_user_id=upstox_user_id,
                        underlying_key=underlying_key,
                        expiry=expiry,
                        strike_price=strike_price,
                        **chain_values,
                    ))
                    continue

                for field_name, value in chain_values.items():
                    setattr(chain, field_name, value)

            for stale_chain in existing_by_identity.values():
                db.delete(stale_chain)

            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception(
                "Unable to synchronize option chain for upstox_user_id=%s",
                upstox_user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Upstox option chain data could not be saved to the database.",
            ) from exc

    # Option Chain APIs service methods.
    @staticmethod
    async def get_option_contracts(
        upstox_user_id: str,
        query: OptionContractsRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        params = {"instrument_key": query.instrument_key}
        if query.expiry_date is not None:
            params["expiry_date"] = (
                query.expiry_date.isoformat()
                if isinstance(query.expiry_date, date)
                else query.expiry_date
            )

        response_data = await MarketQuoteService._get_option_data(
            url=market_quote_settings.UPSTOX_OPTION_CONTRACT_URL,
            access_token=access_token,
            params=params,
            upstox_user_id=upstox_user_id,
        )
        MarketQuoteService._sync_option_contracts(
            db=db,
            upstox_user_id=upstox_user_id,
            query=query,
            response_data=response_data,
        )
        return response_data

    @staticmethod
    async def get_option_chain(
        upstox_user_id: str,
        query: OptionChainRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        expiry_date = (
            query.expiry_date.isoformat()
            if isinstance(query.expiry_date, date)
            else query.expiry_date
        )
        response_data = await MarketQuoteService._get_option_data(
            url=market_quote_settings.UPSTOX_OPTION_CHAIN_URL,
            access_token=access_token,
            params={
                "instrument_key": query.instrument_key,
                "expiry_date": expiry_date,
            },
            upstox_user_id=upstox_user_id,
        )
        MarketQuoteService._sync_option_chain(
            db=db,
            upstox_user_id=upstox_user_id,
            query=query,
            response_data=response_data,
        )
        return response_data

    @staticmethod
    async def get_full_market_quotes(
        upstox_user_id: str,
        query: FullMarketQuoteRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        response_data = await MarketQuoteService._get_quote_data(
            url=market_quote_settings.UPSTOX_MARKET_QUOTE_FULL_URL,
            access_token=access_token,
            params={"instrument_key": query.instrument_key},
            upstox_user_id=upstox_user_id,
        )

        MarketQuoteService._sync_records(
            db=db,
            model=MarketQuoteFull,
            upstox_user_id=upstox_user_id,
            requested_instrument_keys=query.instrument_keys,
            quote_values_by_token=MarketQuoteService._full_quote_values(
                response_data
            ),
        )
        return response_data

    @staticmethod
    async def get_ohlc_quotes(
        upstox_user_id: str,
        query: OHLCQuoteRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        response_data = await MarketQuoteService._get_quote_data(
            url=market_quote_settings.UPSTOX_MARKET_QUOTE_OHLC_URL,
            access_token=access_token,
            params={
                "instrument_key": query.instrument_key,
                "interval": query.interval,
            },
            upstox_user_id=upstox_user_id,
        )

        quote_values_by_token = MarketQuoteService._ohlc_values(response_data)
        for quote_values in quote_values_by_token.values():
            quote_values["interval"] = query.interval

        MarketQuoteService._sync_records(
            db=db,
            model=MarketQuoteOHLC,
            upstox_user_id=upstox_user_id,
            requested_instrument_keys=query.instrument_keys,
            quote_values_by_token=quote_values_by_token,
        )
        return response_data

    @staticmethod
    async def get_ltp_quotes(
        upstox_user_id: str,
        query: LTPQuoteRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        response_data = await MarketQuoteService._get_quote_data(
            url=market_quote_settings.UPSTOX_MARKET_QUOTE_LTP_URL,
            access_token=access_token,
            params={"instrument_key": query.instrument_key},
            upstox_user_id=upstox_user_id,
        )

        MarketQuoteService._sync_records(
            db=db,
            model=MarketQuoteLTP,
            upstox_user_id=upstox_user_id,
            requested_instrument_keys=query.instrument_keys,
            quote_values_by_token=MarketQuoteService._ltp_values(response_data),
        )
        return response_data

    @staticmethod
    async def get_option_greek_quotes(
        upstox_user_id: str,
        query: OptionGreekQuoteRequest,
        db: Session,
    ) -> dict[str, Any]:
        access_token = MarketQuoteService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )
        response_data = await MarketQuoteService._get_quote_data(
            url=market_quote_settings.UPSTOX_MARKET_QUOTE_OPTION_GREEK_URL,
            access_token=access_token,
            params={"instrument_key": query.instrument_key},
            upstox_user_id=upstox_user_id,
        )

        MarketQuoteService._sync_records(
            db=db,
            model=MarketQuoteOptionGreek,
            upstox_user_id=upstox_user_id,
            requested_instrument_keys=query.instrument_keys,
            quote_values_by_token=MarketQuoteService._option_greek_values(
                response_data
            ),
        )
        return response_data
