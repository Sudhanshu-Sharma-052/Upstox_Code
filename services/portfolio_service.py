from urllib.parse import quote

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from config.portfolio_config import portfolio_settings
from schemas.portfolio_schemas import ConvertPositionRequestSchema
from services.order_trading_service import OrderTradingService


class PortfolioService:

    @staticmethod
    async def _request_upstox(
        upstox_user_id: str,
        db: Session,
        method: str,
        url: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> dict:
        access_token = OrderTradingService.get_access_token(
            upstox_user_id=upstox_user_id,
            db=db,
        )

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
        }

        if payload is not None:
            headers["Content-Type"] = "application/json"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    json=payload,
                    params=params,
                )
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=504,
                detail="Upstox portfolio request timed out.",
            ) from exc
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the Upstox portfolio API.",
            ) from exc

        try:
            response_data = response.json()
        except ValueError:
            response_data = {
                "message": "Upstox returned an invalid JSON response.",
                "raw_response": response.text,
            }

        if not response.is_success:
            raise HTTPException(
                status_code=response.status_code,
                detail={
                    "message": "Upstox portfolio request failed.",
                    "upstox_response": response_data,
                },
            )

        if (
            not isinstance(response_data, dict)
            or response_data.get("status") != "success"
        ):
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Upstox returned an unsuccessful portfolio response.",
                    "upstox_response": response_data,
                },
            )

        return response_data

    @staticmethod
    async def get_positions(
        upstox_user_id: str,
        db: Session,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_PORTFOLIO_POSITIONS_URL,
        )

    @staticmethod
    async def get_mtf_positions(
        upstox_user_id: str,
        db: Session,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_PORTFOLIO_MTF_POSITIONS_URL,
        )

    @staticmethod
    async def convert_position(
        upstox_user_id: str,
        request: ConvertPositionRequestSchema,
        db: Session,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="PUT",
            url=portfolio_settings.UPSTOX_PORTFOLIO_CONVERT_POSITION_URL,
            payload=request.model_dump(),
        )

    @staticmethod
    async def get_long_term_holdings(
        upstox_user_id: str,
        db: Session,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_PORTFOLIO_LONG_TERM_HOLDINGS_URL,
        )

    # Mutual Funds
    @staticmethod
    async def get_mutual_fund_orders(
        upstox_user_id: str,
        db: Session,
        status: str,
        transaction_type: str,
        page_number: int,
        records: int,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_MUTUAL_FUND_ORDERS_URL,
            params={
                "status": status,
                "transaction_type": transaction_type,
                "page_number": page_number,
                "records": records,
            },
        )

    @staticmethod
    async def get_mutual_fund_order_details(
        upstox_user_id: str,
        order_id: str,
        db: Session,
    ) -> dict:
        url = portfolio_settings.UPSTOX_MUTUAL_FUND_ORDER_DETAILS_URL.format(
            order_id=quote(order_id, safe=""),
        )
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=url,
        )

    @staticmethod
    async def get_mutual_fund_sips(
        upstox_user_id: str,
        db: Session,
        page_number: int,
        records: int,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_MUTUAL_FUND_SIPS_URL,
            params={
                "page_number": page_number,
                "records": records,
            },
        )

    @staticmethod
    async def get_mutual_fund_holdings(
        upstox_user_id: str,
        db: Session,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_MUTUAL_FUND_HOLDINGS_URL,
        )

    # Trade Profit and Loss
    @staticmethod
    def _trade_profit_loss_params(
        from_date: str | None,
        to_date: str | None,
        segment: str,
        financial_year: str,
    ) -> dict:
        params = {
            "segment": segment,
            "financial_year": financial_year,
        }
        if from_date is not None:
            params["from_date"] = from_date
        if to_date is not None:
            params["to_date"] = to_date
        return params

    @staticmethod
    async def get_trade_profit_loss_metadata(
        upstox_user_id: str,
        db: Session,
        from_date: str | None,
        to_date: str | None,
        segment: str,
        financial_year: str,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_TRADE_PROFIT_LOSS_METADATA_URL,
            params=PortfolioService._trade_profit_loss_params(
                from_date=from_date,
                to_date=to_date,
                segment=segment,
                financial_year=financial_year,
            ),
        )

    @staticmethod
    async def get_trade_profit_loss_report(
        upstox_user_id: str,
        db: Session,
        from_date: str | None,
        to_date: str | None,
        segment: str,
        financial_year: str,
        page_number: int,
        page_size: int,
    ) -> dict:
        params = PortfolioService._trade_profit_loss_params(
            from_date=from_date,
            to_date=to_date,
            segment=segment,
            financial_year=financial_year,
        )
        params.update({"page_number": page_number, "page_size": page_size})
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_TRADE_PROFIT_LOSS_DATA_URL,
            params=params,
        )

    @staticmethod
    async def get_trade_profit_loss_charges(
        upstox_user_id: str,
        db: Session,
        from_date: str | None,
        to_date: str | None,
        segment: str,
        financial_year: str,
    ) -> dict:
        return await PortfolioService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=portfolio_settings.UPSTOX_TRADE_PROFIT_LOSS_CHARGES_URL,
            params=PortfolioService._trade_profit_loss_params(
                from_date=from_date,
                to_date=to_date,
                segment=segment,
                financial_year=financial_year,
            ),
        )
