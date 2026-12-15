import logging

from fastapi import (
    APIRouter,
    Depends,
    WebSocket,
    WebSocketDisconnect,
    HTTPException,
)

from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.dependencies import get_db

from schemas.websocket_data_schemas import (
    MarketDataSubscriptionRequest,
)

from services.websocket_data_service import (
    WebsocketMarketDataService,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/upstox/market-data",
    tags=["WebSocket Market Data"],
)


# --------------------------------------------------
# WEBSOCKET Connection 
# --------------------------------------------------


@router.websocket("/feed/{upstox_user_id}")
async def market_data_feed(
    websocket: WebSocket,
    upstox_user_id: str,
    db: Session = Depends(get_db),
):

    await websocket.accept()

    try:

        raw_request = await websocket.receive_json()

        subscription = (
            MarketDataSubscriptionRequest.model_validate(
                raw_request
            )
        )

        await WebsocketMarketDataService.connect_market_data(
            websocket=websocket,
            upstox_user_id=upstox_user_id,
            subscription=subscription,
            db=db,
        )

    except WebSocketDisconnect:

        logger.info(
            "Frontend disconnected for user %s",
            upstox_user_id,
        )

    except (ValidationError, ValueError) as exc:

        try:
            await websocket.send_json({
                "success": False,
                "message": "Invalid market data request",
                "detail": str(exc),
            })

            await websocket.close(code=1008)

        except Exception:
            pass

    except Exception:

        logger.exception(
            "Market data route failed for user %s",
            upstox_user_id,
        )

        try:
            await websocket.send_json({
                "success": False,
                "message": "Market data connection failed",
            })

            await websocket.close(code=1011)

        except Exception:
            pass
