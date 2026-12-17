
import asyncio
from copy import deepcopy
import json
import logging
import threading
import uuid

import httpx
import websockets
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from config.index_data_config import (
    DEFAULT_INDICES,
    MARKET_DATA_MODE,
)
from database.database import SessionLocal

from services.websocket_data_service import (
    WebsocketMarketDataService,
)


logger = logging.getLogger("uvicorn.error")

MARKET_STATUS_URL = "https://api.upstox.com/v2/market/status/{}"
MARKET_STATUS_POLL_SECONDS = 5
LOGOUT_CHECK_SECONDS = 1
CONNECTION_LOG_LOCK = threading.Lock()
CLOSED_CONNECTION_USERS = set()


class IndexMarketDataCache:
    """Keep the latest index values available while the exchanges are closed."""

    _lock = threading.RLock()
    _snapshots = {}

    @classmethod
    def update(
        cls,
        upstox_user_id: str,
        feeds: dict,
        current_ts,
    ):
        if not feeds:
            return

        with cls._lock:
            snapshot = cls._snapshots.setdefault(
                upstox_user_id,
                {
                    "feeds": {},
                    "currentTs": None,
                },
            )
            snapshot["feeds"].update(deepcopy(feeds))

            if current_ts is not None:
                snapshot["currentTs"] = current_ts

    @classmethod
    def get(cls, upstox_user_id: str):
        with cls._lock:
            snapshot = cls._snapshots.get(upstox_user_id)
            return deepcopy(snapshot) if snapshot else None

    @classmethod
    def clear(cls, upstox_user_id: str):
        with cls._lock:
            cls._snapshots.pop(upstox_user_id, None)


class IndexDataService:

    @staticmethod
    def are_all_index_markets_closed(segment_status: dict) -> bool:
        index_segments = {"NSE_INDEX", "BSE_INDEX"}

        return (
            index_segments.issubset(segment_status)
            and all(
                segment_status[segment] != "NORMAL_OPEN"
                for segment in index_segments
            )
        )

    @staticmethod
    def has_open_index_market(segment_status: dict) -> bool:
        return any(
            status == "NORMAL_OPEN"
            for status in segment_status.values()
        )

    @staticmethod
    async def wait_for_market_open(
        segment_status: dict,
        disconnect_task: asyncio.Task,
        logout_task: asyncio.Task,
    ) -> str | None:
        """Keep the browser socket alive until the market-status poll sees an open exchange."""

        while IndexDataService.are_all_index_markets_closed(segment_status):
            done, _ = await asyncio.wait(
                {
                    disconnect_task,
                    logout_task,
                },
                timeout=MARKET_STATUS_POLL_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )

            if logout_task in done:
                return "logout"

            if disconnect_task in done:
                return disconnect_task.result()

        return None

    @staticmethod
    def mark_connection_open(upstox_user_id: str):
        with CONNECTION_LOG_LOCK:
            CLOSED_CONNECTION_USERS.discard(upstox_user_id)
            CLOSED_CONNECTION_USERS.discard("current")

    @staticmethod
    def log_connection_closed(
        upstox_user_id: str,
        reason: str,
    ):
        with CONNECTION_LOG_LOCK:
            if (
                upstox_user_id in CLOSED_CONNECTION_USERS
                or "current" in CLOSED_CONNECTION_USERS
            ):
                return

            CLOSED_CONNECTION_USERS.update({
                upstox_user_id,
                "current",
            })

        logger.info(
            "WebSocket connection closed for user %s [reason=%s]",
            upstox_user_id,
            reason,
        )

    @staticmethod
    async def monitor_exchange_status(
        access_token: str,
        segment_status: dict,
        stop_event: asyncio.Event,
        status_ready_event: asyncio.Event | None = None,
    ):
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

        async with httpx.AsyncClient(timeout=5.0) as client:
            while not stop_event.is_set():
                async def fetch_status(exchange: str, segment: str):
                    try:
                        response = await client.get(
                            MARKET_STATUS_URL.format(exchange),
                            headers=headers,
                        )
                        response.raise_for_status()
                        response_data = response.json()
                        status = (
                            response_data.get("data", {}).get("status")
                            if response_data.get("status") == "success"
                            else None
                        )

                        if status:
                            segment_status[segment] = status

                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code in {401, 403}:
                            # Logout invalidates the token before this
                            # background poll is cancelled. Stop quietly: the
                            # logout task owns the WebSocket close sequence.
                            stop_event.set()
                            return

                        logger.warning(
                            "Could not refresh %s market status "
                            "[%s]: %r",
                            exchange,
                            type(exc).__name__,
                            exc,
                        )

                    except (httpx.HTTPError, ValueError) as exc:
                        logger.warning(
                            "Could not refresh %s market status "
                            "[%s]: %r",
                            exchange,
                            type(exc).__name__,
                            exc,
                        )

                await asyncio.gather(
                    fetch_status("NSE", "NSE_INDEX"),
                    fetch_status("BSE", "BSE_INDEX"),
                )

                if status_ready_event is not None:
                    status_ready_event.set()

                try:
                    await asyncio.wait_for(
                        stop_event.wait(),
                        timeout=MARKET_STATUS_POLL_SECONDS,
                    )
                except asyncio.TimeoutError:
                    pass

    @staticmethod
    async def wait_for_browser_disconnect(
        websocket: WebSocket,
        acknowledge_heartbeat,
    ) -> str:
        try:
            while True:
                # Browser timers can pause while a tab is backgrounded or the
                # laptop sleeps. Heartbeats are acknowledged when received,
                # but a missed heartbeat alone must not close a live feed.
                message = await websocket.receive()

                if message.get("type") == "websocket.disconnect":
                    return "browser_disconnect"

                raw_message = message.get("text")
                if not raw_message:
                    continue

                try:
                    browser_message = json.loads(raw_message)
                except json.JSONDecodeError:
                    continue

                if browser_message.get("type") == "heartbeat":
                    try:
                        await acknowledge_heartbeat()
                    except Exception:
                        return "browser_disconnect"

        except WebSocketDisconnect:
            return "browser_disconnect"

        except RuntimeError:
            return "browser_disconnect"

    @staticmethod
    def is_access_token_active(
        upstox_user_id: str,
        access_token: str,
    ) -> bool:
        logout_check_db = SessionLocal()

        try:
            current_access_token = (
                WebsocketMarketDataService.get_access_token(
                    upstox_user_id,
                    logout_check_db,
                )
            )
            return current_access_token == access_token

        except ValueError:
            return False

        except Exception as exc:
            logger.warning(
                "Unable to verify login state for user %s: %s",
                upstox_user_id,
                exc,
            )
            # A temporary database error must not close a live market feed.
            return True

        finally:
            logout_check_db.close()

    @staticmethod
    async def wait_for_logout(
        upstox_user_id: str,
        access_token: str,
    ):
        while await asyncio.to_thread(
            IndexDataService.is_access_token_active,
            upstox_user_id,
            access_token,
        ):
            await asyncio.sleep(LOGOUT_CHECK_SECONDS)

    @staticmethod
    async def send_logout_closed_status(send_browser_message):
        try:
            await send_browser_message({
                "type": "connection",
                "status": "closed",
                "message": (
                    "Upstox logout completed. "
                    "WebSocket connection closed."
                ),
            })
        except Exception:
            pass

    @staticmethod
    async def stream_indices(
        websocket: WebSocket,
        upstox_user_id: str,
        db: Session,
    ):
        await websocket.accept()

        browser_send_lock = asyncio.Lock()

        async def send_browser_message(message: dict):
            async with browser_send_lock:
                await websocket.send_json(message)

        async def send_browser_text(message: str):
            async with browser_send_lock:
                await websocket.send_text(message)

        async def acknowledge_browser_heartbeat():
            await send_browser_message({"type": "heartbeat"})

        retry_delay = 2
        max_retry_delay = 30
        first_connection = True
        browser_disconnected = False
        browser_disconnect_reason = None
        market_status_by_segment = {}
        initial_snapshot_seen = set()
        market_status_stop = asyncio.Event()
        market_status_ready = asyncio.Event()
        market_status_task = None
        logout_task = None
        logout_detected = False
        market_session_open = False
        disconnect_task = asyncio.create_task(
            IndexDataService.wait_for_browser_disconnect(
                websocket,
                acknowledge_browser_heartbeat,
            )
        )

        try:
            if upstox_user_id == "current":
                upstox_user_id = (
                    WebsocketMarketDataService
                    .get_latest_access_token_user_id(db)
                )

            # Step 1: Get saved Upstox access token
            access_token = (
                WebsocketMarketDataService.get_access_token(
                    upstox_user_id,
                    db,
                )
            )

            if not access_token:
                await send_browser_message({
                    "type": "error",
                    "success": False,
                    "status": "closed",
                    "message": (
                        "WebSocket connection closed. "
                        "Please login to Upstox first."
                    ),
                })
                await websocket.close(code=1000)
                return

            logout_task = asyncio.create_task(
                IndexDataService.wait_for_logout(
                    upstox_user_id,
                    access_token,
                )
            )

            market_status_task = asyncio.create_task(
                IndexDataService.monitor_exchange_status(
                    access_token,
                    market_status_by_segment,
                    market_status_stop,
                    market_status_ready,
                )
            )

            cached_snapshot = IndexMarketDataCache.get(upstox_user_id)
            if cached_snapshot:
                await send_browser_message({
                    "type": "cached_market_data",
                    **cached_snapshot,
                })

            # When the status endpoint confirms that every index market is
            # closed, retain the browser socket and cached closing values
            # instead of opening/reopening an unnecessary Upstox connection.
            market_status_ready_task = asyncio.create_task(
                market_status_ready.wait()
            )
            done, _ = await asyncio.wait(
                {
                    market_status_ready_task,
                    disconnect_task,
                    logout_task,
                },
                timeout=MARKET_STATUS_POLL_SECONDS + 1,
                return_when=asyncio.FIRST_COMPLETED,
            )

            if not market_status_ready_task.done():
                market_status_ready_task.cancel()
                await asyncio.gather(
                    market_status_ready_task,
                    return_exceptions=True,
                )

            if logout_task in done:
                logout_detected = True
                await IndexDataService.send_logout_closed_status(
                    send_browser_message
                )
                return

            if disconnect_task in done:
                browser_disconnect_reason = disconnect_task.result()
                return

            if (
                cached_snapshot
                and IndexDataService.are_all_index_markets_closed(
                    market_status_by_segment
                )
            ):
                pause_result = await IndexDataService.wait_for_market_open(
                    market_status_by_segment,
                    disconnect_task,
                    logout_task,
                )

                if pause_result == "logout":
                    logout_detected = True
                    await IndexDataService.send_logout_closed_status(
                        send_browser_message
                    )
                    return

                if pause_result is not None:
                    browser_disconnect_reason = pause_result
                    return

            # Step 2: Automatically reconnect when Upstox disconnects
            while not browser_disconnected:

                try:
                    # Get fresh authorized WebSocket URL
                    ws_url = await (
                        WebsocketMarketDataService
                        .get_authorized_websocket_url(access_token)
                    )

                    if not ws_url:
                        raise ConnectionError(
                            "Upstox authorized WebSocket URL not received."
                        )

                    # Step 3: Connect to Upstox WebSocket
                    async with websockets.connect(
                        ws_url,
                        # Upstox sends heartbeat pings; the WebSocket client
                        # replies with pong automatically. Avoid client pings
                        # that can time out against the Upstox feed endpoint.
                        ping_interval=None,
                        ping_timeout=None,
                        close_timeout=10,
                        open_timeout=20,
                        max_size=None,
                    ) as upstox_ws:

                        IndexDataService.mark_connection_open(
                            upstox_user_id,
                        )

                        logger.info(
                            "WebSocket connection successfully established "
                            "for user %s",
                            upstox_user_id,
                        )

                        message = (
                            "Upstox WebSocket connected successfully."
                            if first_connection
                            else "Upstox WebSocket reconnected successfully."
                        )

                        await send_browser_message({
                            "type": "connection",
                            "status": "connected",
                            "message": message,
                        })

                        # Step 4: Subscribe all six indices
                        subscription_message = {
                            "guid": str(uuid.uuid4()),
                            "method": "sub",
                            "data": {
                                "mode": MARKET_DATA_MODE,
                                "instrumentKeys": list(
                                    DEFAULT_INDICES.values()
                                ),
                            },
                        }

                        await upstox_ws.send(
                            json.dumps(subscription_message).encode("utf-8")
                        )

                        logger.info(
                            "Index subscription request sent for user %s: %s",
                            upstox_user_id,
                            list(DEFAULT_INDICES.keys()),
                        )

                        await send_browser_message({
                            "type": "subscription",
                            "status": "request_sent",
                            "indices": list(DEFAULT_INDICES.keys()),
                            "message": (
                                "Subscription request sent for all six indices. "
                                "Waiting for live data."
                            ),
                        })

                        first_connection = False
                        retry_delay = 2

                        # Step 5: Receive and forward continuous live data
                        upstox_receive_task = asyncio.create_task(
                            upstox_ws.recv()
                        )

                        try:
                            while True:
                                done, _ = await asyncio.wait(
                                    {
                                        upstox_receive_task,
                                        disconnect_task,
                                        logout_task,
                                    },
                                    return_when=asyncio.FIRST_COMPLETED,
                                )

                                if logout_task in done:
                                    logout_detected = True
                                    browser_disconnected = True

                                    logger.info(
                                        "Upstox logout detected for user %s",
                                        upstox_user_id,
                                    )

                                    await (
                                        IndexDataService
                                        .send_logout_closed_status(
                                            send_browser_message
                                        )
                                    )
                                    break

                                if disconnect_task in done:
                                    browser_disconnect_reason = (
                                        disconnect_task.result()
                                    )
                                    browser_disconnected = True
                                    break

                                raw_message = upstox_receive_task.result()
                                upstox_receive_task = asyncio.create_task(
                                    upstox_ws.recv()
                                )

                                if isinstance(raw_message, bytes):

                                    market_data = (
                                        WebsocketMarketDataService
                                        .decode_market_data(raw_message)
                                    )

                                    market_info = market_data.get("marketInfo", {})
                                    feed_status = market_info.get("segmentStatus", {})
                                    market_status_by_segment.update(feed_status)

                                    if IndexDataService.has_open_index_market(
                                        market_status_by_segment
                                    ):
                                        if not market_session_open:
                                            # The next live snapshot belongs to a
                                            # new/open session, so no prior closing
                                            # values may remain visible in the browser.
                                            IndexMarketDataCache.clear(upstox_user_id)
                                            initial_snapshot_seen.clear()
                                            await send_browser_message({
                                                "type": "market_session",
                                                "status": "open",
                                            })
                                            market_session_open = True
                                    elif (
                                        IndexDataService
                                        .are_all_index_markets_closed(
                                            market_status_by_segment
                                        )
                                    ):
                                        market_session_open = False

                                    # Upstox sends this status message once per
                                    # connection. It has no index prices to show.
                                    if market_data.get("type") == "market_info":
                                        continue

                                    feeds = market_data.get("feeds")
                                    if isinstance(feeds, dict):
                                        visible_feeds = {}

                                        for instrument_key, instrument_feed in feeds.items():
                                            segment = instrument_key.split("|", 1)[0]
                                            status = market_status_by_segment.get(segment)

                                            # A closed market still sends one
                                            # initial snapshot. Keep that closing
                                            # value, then ignore further ticks
                                            # until the exchange opens again.
                                            if (
                                                status == "NORMAL_OPEN"
                                                or instrument_key not in initial_snapshot_seen
                                            ):
                                                visible_feeds[instrument_key] = instrument_feed
                                                initial_snapshot_seen.add(instrument_key)

                                        if not visible_feeds:
                                            continue

                                        market_data["feeds"] = visible_feeds

                                        IndexMarketDataCache.update(
                                            upstox_user_id,
                                            visible_feeds,
                                            market_data.get("currentTs"),
                                        )

                                    await send_browser_message(market_data)

                                elif isinstance(raw_message, str):

                                    try:
                                        await send_browser_message(
                                            json.loads(raw_message)
                                        )
                                    except json.JSONDecodeError:
                                        await send_browser_text(raw_message)

                        finally:
                            if not upstox_receive_task.done():
                                upstox_receive_task.cancel()

                            await asyncio.gather(
                                upstox_receive_task,
                                return_exceptions=True,
                            )

                except WebSocketDisconnect:
                    browser_disconnected = True
                    browser_disconnect_reason = "browser_disconnect"

                    logger.info(
                        "Browser disconnected for user %s",
                        upstox_user_id,
                    )

                    break

                except websockets.ConnectionClosed as exc:

                    logger.warning(
                        "Upstox WebSocket disconnected for %s: %s",
                        upstox_user_id,
                        exc,
                    )

                except (OSError, asyncio.TimeoutError, ConnectionError) as exc:

                    logger.warning(
                        "Upstox connection error for %s: %s",
                        upstox_user_id,
                        exc,
                    )

                except Exception as exc:

                    logger.exception(
                        "Index feed error for user %s",
                        upstox_user_id,
                    )

                    # Do not retry permanent application errors forever
                    if isinstance(exc, ValueError):
                        try:
                            await send_browser_message({
                                "type": "error",
                                "message": str(exc),
                            })
                        except Exception:
                            pass
                        break

                # Step 6: Check whether browser is still connected
                if browser_disconnected:
                    break

                if logout_task.done():
                    logout_detected = True
                    browser_disconnected = True

                    logger.info(
                        "Upstox logout detected for user %s",
                        upstox_user_id,
                    )

                    await (
                        IndexDataService
                        .send_logout_closed_status(send_browser_message)
                    )
                    break

                if IndexDataService.are_all_index_markets_closed(
                    market_status_by_segment
                ):
                    pause_result = await IndexDataService.wait_for_market_open(
                        market_status_by_segment,
                        disconnect_task,
                        logout_task,
                    )

                    if pause_result == "logout":
                        logout_detected = True
                        browser_disconnected = True
                        await IndexDataService.send_logout_closed_status(
                            send_browser_message
                        )
                        break

                    if pause_result is not None:
                        browser_disconnect_reason = pause_result
                        browser_disconnected = True
                        break

                    # The market-status poll detected an open exchange. Reconnect
                    # to Upstox now; the browser socket remained open throughout.
                    retry_delay = 2
                    continue

                try:
                    await send_browser_message({
                        "type": "connection",
                        "status": "reconnecting",
                        "message": (
                            f"Upstox connection lost. Retrying in "
                            f"{retry_delay} seconds..."
                        ),
                    })

                except Exception:
                    logger.info(
                        "Browser connection lost for user %s",
                        upstox_user_id,
                    )
                    browser_disconnect_reason = "browser_send_failed"
                    browser_disconnected = True
                    break

                try:
                    done, _ = await asyncio.wait(
                        {
                            disconnect_task,
                            logout_task,
                        },
                        timeout=retry_delay,
                        return_when=asyncio.FIRST_COMPLETED,
                    )

                    if logout_task in done:
                        logout_detected = True
                        browser_disconnected = True

                        logger.info(
                            "Upstox logout detected for user %s",
                            upstox_user_id,
                        )

                        await (
                            IndexDataService
                            .send_logout_closed_status(send_browser_message)
                        )
                        break

                    if disconnect_task in done:
                        browser_disconnect_reason = disconnect_task.result()
                        browser_disconnected = True
                        break

                except Exception:
                    logger.info(
                        "Unable to wait for WebSocket close event for user %s",
                        upstox_user_id,
                    )
                    browser_disconnect_reason = "browser_disconnect_wait_failed"
                    browser_disconnected = True
                    break

                retry_delay = min(
                    retry_delay * 2,
                    max_retry_delay,
                )

        except WebSocketDisconnect:

            browser_disconnect_reason = "browser_disconnect"

            logger.info(
                "Browser disconnected from index feed: %s",
                upstox_user_id,
            )

        except ValueError:

            try:
                await send_browser_message({
                    "type": "error",
                    "success": False,
                    "status": "closed",
                    "message": (
                        "WebSocket connection closed. "
                        "Please login to Upstox first."
                    ),
                })
                await websocket.close(code=1000)
            except Exception:
                pass

        except Exception as exc:

            logger.exception(
                "Index WebSocket error for user %s",
                upstox_user_id,
            )

            try:
                await send_browser_message({
                    "type": "error",
                    "message": "Market data connection failed.",
                    "detail": str(exc),
                })
            except Exception:
                pass

        finally:

            market_status_stop.set()

            if market_status_task is not None and not market_status_task.done():
                market_status_task.cancel()
                await asyncio.gather(
                    market_status_task,
                    return_exceptions=True,
                )

            if logout_task is not None and not logout_task.done():
                logout_task.cancel()
                await asyncio.gather(
                    logout_task,
                    return_exceptions=True,
                )

            if not disconnect_task.done():
                disconnect_task.cancel()
                await asyncio.gather(
                    disconnect_task,
                    return_exceptions=True,
                )

            if logout_detected:
                try:
                    await websocket.close(code=1000)
                except Exception:
                    pass

            IndexDataService.log_connection_closed(
                upstox_user_id,
                (
                    "logout"
                    if logout_detected
                    else browser_disconnect_reason or "stream_stopped"
                ),
            )
