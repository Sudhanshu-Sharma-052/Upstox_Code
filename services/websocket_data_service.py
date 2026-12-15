import asyncio
import json
import logging
from datetime import datetime

import httpx
import upstox_client
import websockets

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from google.protobuf.json_format import MessageToDict

from config.websocket_data_config import (
    websocket_market_data_settings,
)

from models.upstox_user_login import AccessToken, IST

from schemas.websocket_data_schemas import (
    MarketDataSubscriptionRequest,
    PortfolioStreamRequest,
)

from upstox_client.feeder.proto import MarketDataFeedV3_pb2


logger = logging.getLogger(__name__)


class WebsocketMarketDataService:

    @staticmethod
    def get_latest_access_token_user_id(db: Session) -> str:
        now = datetime.now(IST).replace(tzinfo=None)
        token_record = (
            db.query(AccessToken)
            .filter(
                AccessToken.access_token.isnot(None),
                AccessToken.token_expiry_at > now,
            )
            .order_by(
                AccessToken.token_created_at.desc(),
                AccessToken.id.desc(),
            )
            .first()
        )

        if not token_record or not token_record.upstox_user_id:
            raise ValueError(
                "No valid Upstox access token found. Please login first."
            )

        return token_record.upstox_user_id

    @staticmethod
    def get_access_token(
        upstox_user_id: str,
        db: Session,
    ):
        token_record = (
            db.query(AccessToken)
            .filter(
                AccessToken.upstox_user_id == upstox_user_id
            )
            .order_by(AccessToken.id.desc())
            .first()
        )

        if not token_record or not token_record.access_token:
            raise ValueError(
                f"Access token not found for user {upstox_user_id}"
            )

        return token_record.access_token

    @staticmethod
    async def get_authorized_websocket_url(
        access_token: str,
    ):
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                websocket_market_data_settings.UPSTOX_MARKET_DATA_AUTHORIZE_URL,
                headers=headers,
            )

            response.raise_for_status()
            response_data = response.json()

            if response_data.get("status") != "success":
                raise ValueError(
                    "Upstox market data authorization failed"
                )

            authorized_url = (
                response_data
                .get("data", {})
                .get("authorized_redirect_uri")
            )

            if not authorized_url:
                raise ValueError(
                    "authorized_redirect_uri not found in Upstox response"
                )

            if not authorized_url.startswith("wss://"):
                raise ValueError(
                    "Invalid Upstox WebSocket URL"
                )

            return authorized_url

    @staticmethod
    def decode_market_data(raw_message: bytes):
        feed_response = MarketDataFeedV3_pb2.FeedResponse()
        feed_response.ParseFromString(raw_message)

        decoded_data = MessageToDict(feed_response)

        return decoded_data

    @staticmethod
    async def connect_market_data(
        websocket: WebSocket,
        upstox_user_id: str,
        subscription: MarketDataSubscriptionRequest,
        db: Session,
    ):
        try:
            access_token = (
                WebsocketMarketDataService.get_access_token(
                    upstox_user_id=upstox_user_id,
                    db=db,
                )
            )

            authorized_url = (
                await WebsocketMarketDataService
                .get_authorized_websocket_url(access_token)
            )

            async with websockets.connect(
                authorized_url,
                ping_interval=20,
                ping_timeout=20,
            ) as upstox_ws:

                await websocket.send_json({
                    "success": True,
                    "message": "Connected to Upstox Market Data Feed V3",
                    "upstox_user_id": upstox_user_id,
                })

                # Subscription request
                subscription_message = json.dumps(
                    subscription.model_dump()
                ).encode("utf-8")

                await upstox_ws.send(subscription_message)

                while True:
                    raw_message = await upstox_ws.recv()

                    if isinstance(raw_message, bytes):
                        decoded_data = (
                            WebsocketMarketDataService
                            .decode_market_data(raw_message)
                        )

                        await websocket.send_json(decoded_data)

                    elif isinstance(raw_message, str):
                        await websocket.send_text(raw_message)

        except WebSocketDisconnect:
            logger.info(
                "Frontend disconnected for user %s",
                upstox_user_id,
            )

        except websockets.ConnectionClosed:
            logger.info(
                "Upstox WebSocket closed for user %s",
                upstox_user_id,
            )

        except Exception as exc:
            logger.exception(
                "Market data connection failed for user %s",
                upstox_user_id,
            )

            try:
                await websocket.send_json({
                    "success": False,
                    "message": "Market data connection failed",
                    "detail": str(exc),
                })
            except Exception:
                pass
            
            
            
            

