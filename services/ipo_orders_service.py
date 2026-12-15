from urllib.parse import quote

import requests
from sqlalchemy.orm import Session

from config.order_trading_config import order_trading_settings
from services.order_trading_service import OrderTradingService
from schemas.ipo_orders_schemas import (
    IPOApplyRequestSchema,
    IPOOrderListQuerySchema,
)


class IPOOrdersService:

    @staticmethod
    def _request_upstox(
        upstox_user_id: str,
        db: Session,
        method: str,
        url: str,
        params: dict | None = None,
        payload: dict | None = None,
        filters: dict | None = None,
        request_error_message: str = "Upstox IPO API request failed",
        include_user_id_on_error: bool = True,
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
            response = requests.request(
                method=method,
                url=url,
                params=params,
                json=payload,
                headers=headers,
                timeout=30,
            )

            try:
                response_data = response.json()
            except ValueError:
                response_data = {"message": response.text}

            if not isinstance(response_data, dict):
                response_data = {"data": response_data}

            if (
                response.ok
                and response_data.get("status") == "success"
            ):
                result = {
                    "status": "success",
                    "upstox_user_id": upstox_user_id,
                    "data": response_data.get("data"),
                }

                if "meta_data" in response_data or filters is not None:
                    result["meta_data"] = response_data.get("meta_data")

                if filters is not None:
                    result["filters"] = filters

                return result

            return {
                "status": "failed",
                "upstox_user_id": upstox_user_id,
                "upstox_http_status": response.status_code,
                "data": response_data,
            }

        except requests.RequestException as exc:
            result = {
                "status": "error",
                "message": request_error_message,
                "error": str(exc),
            }
            if include_user_id_on_error:
                result["upstox_user_id"] = upstox_user_id
            return result

# Get_ipos

    @staticmethod
    def get_ipos(
        upstox_user_id: str,
        db: Session,
        status: str = "open",
        issue_type: str | None = None,
        page_number: int = 1,
        records: int = 20,
    ):
        # 2. Upstox API ke query parameters
        params = {
            "status": status,
            "page_number": page_number,
            "records": records,
        }

        if issue_type is not None:
            params["issue_type"] = issue_type

        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=order_trading_settings.UPSTOX_IPO_LIST_URL,
            params=params,
            filters=params,
            request_error_message="Unable to fetch IPO list from Upstox",
            include_user_id_on_error=False,
        )

    @staticmethod
    def get_ipo_details(
        upstox_user_id: str,
        ipo_id: str,
        db: Session,
    ) -> dict:
        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=order_trading_settings.UPSTOX_IPO_DETAILS_URL.format(
                ipo_id=quote(ipo_id, safe=""),
            ),
        )

    @staticmethod
    def apply_ipo(
        upstox_user_id: str,
        request: IPOApplyRequestSchema,
        db: Session,
    ) -> dict:
        payload = request.model_dump(exclude_none=True)

        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="POST",
            url=order_trading_settings.UPSTOX_IPO_APPLY_URL,
            payload=payload,
        )

    @staticmethod
    def get_ipo_orders(
        upstox_user_id: str,
        query: IPOOrderListQuerySchema,
        db: Session,
    ) -> dict:
        params = query.model_dump()

        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=order_trading_settings.UPSTOX_IPO_ORDERS_URL,
            params=params,
            filters=params,
        )

    @staticmethod
    def get_ipo_order_details(
        upstox_user_id: str,
        order_id: str,
        db: Session,
    ) -> dict:
        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="GET",
            url=order_trading_settings.UPSTOX_IPO_ORDER_DETAILS_URL.format(
                order_id=quote(order_id, safe=""),
            ),
        )

    @staticmethod
    def cancel_ipo_order(
        upstox_user_id: str,
        order_id: str,
        db: Session,
    ) -> dict:
        return IPOOrdersService._request_upstox(
            upstox_user_id=upstox_user_id,
            db=db,
            method="DELETE",
            url=order_trading_settings.UPSTOX_IPO_CANCEL_ORDER_URL.format(
                order_id=quote(order_id, safe=""),
            ),
        )
