
import asyncio
from contextvars import ContextVar
import hashlib
import hmac
import time
from datetime import datetime
from models.upstox_user_login import AccessToken, IST
import json
import logging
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


_accepting_index = ContextVar("accepting_index", default=False)


def _keep_index_log(record):
    # Browser refreshes don't open a new upstream subscription.
    if not _accepting_index.get() or record.levelno != logging.INFO:
        return True
    message = record.getMessage()
    return message != "connection open" and not message.endswith("[accepted]")


logger.addFilter(_keep_index_log)

MARKET_STATUS_URL = "https://api.upstox.com/v2/market/status/{}"
MARKET_STATUS_POLL_SECONDS = 5
LOGOUT_CHECK_SECONDS = 1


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
            for status in (segment_status.get("NSE_INDEX"), segment_status.get("BSE_INDEX"))
        )

    @staticmethod
    async def monitor_exchange_status(
        access_token: str,
        segment_status: dict,
        stop_event: asyncio.Event,
    ):
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

        last_errors = {}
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
                        last_errors.pop(exchange, None)

                    except (httpx.HTTPError, ValueError) as exc:
                        error = (exc.response.status_code if isinstance(exc, httpx.HTTPStatusError)
                                 else type(exc).__name__)
                        if error in {401, 403}:
                            stop_event.set()
                            return
                        if last_errors.get(exchange) != error:
                            last_errors[exchange] = error
                            logger.warning("Could not refresh %s market status [%s]", exchange, error)

                await asyncio.gather(
                    fetch_status("NSE", "NSE_INDEX"),
                    fetch_status("BSE", "BSE_INDEX"),
                )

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
                # Refresh closes the current browser socket before the
                # reloaded page opens a new WebSocket connection.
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
    def session_end_reason(
        upstox_user_id: str,
        access_token: str,
    ) -> bool:
        logout_check_db = SessionLocal()

        try:
            row = logout_check_db.query(AccessToken).filter_by(upstox_user_id=upstox_user_id).first()
            if not row or not row.access_token:
                return "logout"
            if row.access_token != access_token:
                return "token_changed"
            if not row.token_expiry_at or row.token_expiry_at <= datetime.now(IST).replace(tzinfo=None):
                return "token_expired"

        finally:
            logout_check_db.close()

class _SharedIndexFeed:
    """One upstream subscription per user and token in this worker."""

    def __init__(self, user_id: str, token: str):
        self.user_id = user_id
        self.token = token
        self.subscribers = {}
        self.disconnect_log = None
        self.snapshot = {}
        self.timestamp = None
        self.status = {}
        self.market_open = False
        self.connected = False
        self.stop = asyncio.Event()
        self.reason = None
        self.upstream = None
        self.login_state = None

    def close(self, reason):
        self.reason = self.reason or reason
        self.stop.set()

    async def watch_session(self):
        last = time.time()
        last_error = None
        while not self.stop.is_set():
            try:
                reason = await asyncio.to_thread(IndexDataService.session_end_reason, self.user_id, self.token)
                last_error = None
            except Exception as exc:
                # Keep the feed alive during a temporary DB outage.
                if last_error != type(exc):
                    last_error = type(exc)
                    logger.warning("Unable to verify login for %s (%s)", self.user_id, last_error.__name__)
                reason = None
            if reason:
                self.close(reason)
                return
            now = time.time()
            # After system sleep an apparently open TCP socket may be stale.
            if now - last > 3 and self.upstream:
                socket = self.upstream
                try:
                    pong = await asyncio.wait_for(socket.ping(), 0.5)
                    await asyncio.wait_for(pong, 0.5)
                except Exception:
                    if self.upstream is socket:
                        socket.transport.abort()
            last = now
            await asyncio.sleep(LOGOUT_CHECK_SECONDS)

    async def send_to(self, websocket: WebSocket, message: dict):
        send_lock = self.subscribers.get(websocket)
        if send_lock is None:
            return

        try:
            async with send_lock:
                await websocket.send_json(message)
        except Exception:
            # The browser-disconnect task will remove this subscriber.
            pass

    async def broadcast(self, message: dict):
        subscribers = tuple(self.subscribers)
        if not subscribers:
            return

        await asyncio.gather(
            *(self.send_to(websocket, message) for websocket in subscribers),
            return_exceptions=True,
        )

    async def close_subscribers(self, code: int = 1000):
        subscribers = tuple(self.subscribers)
        if not subscribers:
            return

        await asyncio.gather(
            *(websocket.close(code=code, reason=self.reason) for websocket in subscribers),
            return_exceptions=True,
        )

    async def run(self):
        # Monitor logout even during authorization, handshake and retry sleep.
        stream = asyncio.create_task(self.stream())
        logout = asyncio.create_task(self.watch_session())
        status = asyncio.create_task(IndexDataService.monitor_exchange_status(
            self.token, self.status, self.stop
        ))
        stopped = asyncio.create_task(self.stop.wait())
        tasks = (stream, logout, status, stopped)
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self.close("authorization_failed" if self.stop.is_set() or stream.done() else "server_shutdown")
            if IndexFeedConnectionManager._feeds.get(self.user_id) is self:
                IndexFeedConnectionManager._feeds.pop(self.user_id)
            for task in tasks:
                task.cancel()
            logger.info("Index WebSocket closed for user %s [reason=%s]", self.user_id, self.reason)
            if self.subscribers:
                await self.broadcast({
                    "type": "connection", "status": "closed",
                    "reason": self.reason,
                    "message": f"WebSocket closed ({self.reason}). Please login first.",
                })
                await self.close_subscribers(1001 if self.reason == "server_shutdown" else 1000)
            await asyncio.gather(*tasks, return_exceptions=True)

    async def stream(self):
        delay = 0
        last_error = None
        while not self.stop.is_set():
            try:
                url = await WebsocketMarketDataService.get_authorized_websocket_url(self.token)
                async with websockets.connect(
                    url, ping_interval=None, ping_timeout=None,
                    close_timeout=1, open_timeout=20, max_size=None,
                ) as upstream:
                    self.upstream = upstream
                    await upstream.send(json.dumps({
                        "guid": str(uuid.uuid4()),
                        "method": "sub",
                        "data": {
                            "mode": MARKET_DATA_MODE,
                            "instrumentKeys": list(DEFAULT_INDICES.values()),
                        },
                    }).encode())
                    self.connected = True
                    last_error = None
                    logger.info("Upstox WebSocket connected for user %s", self.user_id)
                    logger.info("Index subscription request sent for user %s: %s",
                                self.user_id, list(DEFAULT_INDICES))
                    await self.broadcast({"type": "connection", "status": "connected"})
                    await self.broadcast({
                        "type": "subscription", "status": "request_sent",
                        "indices": list(DEFAULT_INDICES),
                    })
                    while True:
                        raw = await upstream.recv()
                        delay = 0
                        await self.forward(raw)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    return
                if last_error != exc.response.status_code:
                    last_error = exc.response.status_code
                    logger.warning("Index authorization HTTP %s", last_error)
            except Exception as exc:
                if last_error != type(exc):
                    last_error = type(exc)
                    logger.warning("Index feed interrupted for %s (%s)", self.user_id, last_error.__name__)
            finally:
                self.upstream = None
                self.connected = False

            await self.broadcast({
                "type": "connection", "status": "reconnecting",
                "message": f"Retrying in {delay} seconds...",
            })
            await asyncio.sleep(delay)
            delay = min(max(1, delay * 2), 30)

    async def forward(self, raw):
        if isinstance(raw, str):
            try:
                await self.broadcast(json.loads(raw))
            except json.JSONDecodeError:
                await self.broadcast({"type": "message", "data": raw})
            return

        data = WebsocketMarketDataService.decode_market_data(raw)
        self.status.update(data.get("marketInfo", {}).get("segmentStatus", {}))
        if IndexDataService.has_open_index_market(self.status):
            if not self.market_open:
                self.market_open = True
                self.snapshot.clear()
                self.timestamp = None
                await self.broadcast({"type": "market_session", "status": "open"})
        elif IndexDataService.are_all_index_markets_closed(self.status):
            self.market_open = False

        if data.get("type") == "market_info":
            return

        if isinstance(data.get("feeds"), dict):
            # Keep one closing snapshot per index until trading resumes.
            visible = {
                key: value for key, value in data["feeds"].items()
                if key not in self.snapshot
                or self.status.get(key.split("|", 1)[0]) == "NORMAL_OPEN"
            }
            if not visible:
                return
            data["feeds"] = visible
            self.snapshot.update(visible)
            self.timestamp = data.get("currentTs", self.timestamp)
        await self.broadcast(data)


class IndexFeedConnectionManager:
    _feeds: dict[str, _SharedIndexFeed] = {}
    _last_rejections = {}

    @classmethod
    async def restore_active_feeds(cls):
        def active_tokens():
            db = SessionLocal()
            try:
                rows = db.query(AccessToken).filter(
                    AccessToken.access_token.isnot(None),
                    AccessToken.access_token != "",
                    AccessToken.token_expiry_at > datetime.now(IST).replace(tzinfo=None),
                ).all()
                return [(row.upstox_user_id, row.access_token) for row in rows]
            finally:
                db.close()

        for user_id, token in await asyncio.to_thread(active_tokens):
            if user_id and token and token.strip():
                cls.start(user_id, token)

    @staticmethod
    def session_key(user, token):
        signature = hmac.digest(token.encode(), f"index:{user}".encode(), "sha256").hex()
        return f"{user}.{signature}"

    @staticmethod
    def proof_digest(proof):
        return hashlib.sha256(proof.encode()).hexdigest()

    @classmethod
    def authenticated_user(cls, db, requested, cookie, proof=""):
        # Only a completed OAuth callback binds the initiating browser to a feed.
        if proof:
            digest = cls.proof_digest(proof)
            for feed in cls._feeds.values():
                if (feed.login_state and not feed.stop.is_set()
                        and hmac.compare_digest(digest, feed.login_state)):
                    cookie = cls.session_key(feed.user_id, feed.token)
                    break
        user, _, signature = cookie.rpartition(".")
        if not cookie:
            raise ValueError("login_required")
        if not user or not signature or not signature.isascii():
            raise ValueError("invalid_session")
        if requested not in ("current", user):
            raise ValueError("user_mismatch")
        row = db.query(AccessToken).filter_by(upstox_user_id=user).first()
        if not row or not row.access_token:
            raise ValueError("token_missing")
        expected = cls.session_key(row.upstox_user_id, row.access_token)
        if not hmac.compare_digest(cookie.encode(), expected.encode()):
            raise ValueError("invalid_session")
        if not row.token_expiry_at or row.token_expiry_at <= datetime.now(IST).replace(tzinfo=None):
            raise ValueError("token_expired")
        return row.upstox_user_id, row.access_token

    @classmethod
    def dashboard_user(cls, db, requested, connection):
        # Only the direct, single-account local index viewer may reuse the
        # server's login. Never select a global "latest user" over a tunnel.
        local = {"127.0.0.1", "localhost", "::1"}
        headers = connection.headers
        origin = headers.get("origin")
        host = headers.get("host")
        # Opening the local viewer from a bookmark or external link is a
        # document navigation. Keep cross-origin fetches and sockets blocked.
        navigation = (
            connection.scope["type"] == "http"
            and connection.method == "GET"
            and headers.get("sec-fetch-mode") == "navigate"
            and headers.get("sec-fetch-dest") == "document"
        )
        if (
            requested == "current"
            and connection.client and connection.client.host in local
            and connection.url.hostname in local
            and host and (not origin or origin in {f"http://{host}", f"https://{host}"})
            and (navigation or headers.get("sec-fetch-site") in {None, "none", "same-origin"})
            and not any(h == "forwarded" or h.startswith("x-forwarded-") for h in headers)
        ):
            active = db.query(AccessToken).filter(
                AccessToken.token_expiry_at > datetime.now(IST).replace(tzinfo=None),
                AccessToken.access_token != "",
            ).limit(2).all()
            if len(active) == 1:
                return active[0].upstox_user_id, active[0].access_token
        return cls.authenticated_user(
            db, requested, connection.cookies.get("index_session", ""),
            connection.cookies.get("index_login", ""),
        )

    @classmethod
    def logout(cls, user):
        feed = cls._feeds.get(user)
        if feed:
            feed.close("logout")

    @classmethod
    async def shutdown(cls):
        feeds = list(cls._feeds.values())
        for feed in feeds:
            feed.close("server_shutdown")
        await asyncio.gather(*(feed.task for feed in feeds), return_exceptions=True)

    @classmethod
    def start(cls, upstox_user_id, token, login_state=None):
        # No await during lookup and registration, so simultaneous tabs share a feed.
        feed = cls._feeds.get(upstox_user_id)
        if feed is None or feed.stop.is_set() or feed.token != token:
            if feed:
                feed.close("token_changed")
            feed = _SharedIndexFeed(upstox_user_id, token)
            cls._feeds[upstox_user_id] = feed
            feed.task = asyncio.create_task(feed.run())
        if login_state:
            feed.login_state = login_state
        return feed

    @classmethod
    async def stream_indices(cls, websocket: WebSocket, upstox_user_id: str, db: Session):
        # A retry uses a new TCP port. Only track the host and requested feed.
        key = (websocket.client.host if websocket.client else None, upstox_user_id)
        try:
            upstox_user_id, token = cls.dashboard_user(db, upstox_user_id, websocket)
        except ValueError as reason:
            if cls._last_rejections.get(key) != str(reason):
                if len(cls._last_rejections) >= 1024:
                    cls._last_rejections.pop(next(iter(cls._last_rejections)))
                cls._last_rejections[key] = str(reason)
                logger.info("Index WebSocket rejected [reason=%s]. Please login first.", reason)
            await websocket.close(code=1008, reason="login_required")
            return
        finally:
            db.close()
        cls._last_rejections.pop(key, None)
        feed = cls.start(upstox_user_id, token)
        marker = _accepting_index.set(True)
        try:
            await websocket.accept()
        finally:
            _accepting_index.reset(marker)
        if feed.stop.is_set():
            await websocket.close(code=1000, reason=feed.reason or "login_required")
            return
        if feed.disconnect_log:
            feed.disconnect_log.cancel()
            feed.disconnect_log = None
        feed.subscribers[websocket] = asyncio.Lock()

        async def heartbeat():
            await feed.send_to(websocket, {"type": "heartbeat"})

        try:
            if feed.connected:
                logger.info(
                    "Dashboard joined existing index subscription for user %s: %s",
                    upstox_user_id, list(DEFAULT_INDICES),
                )
                await feed.send_to(websocket, {"type": "connection", "status": "connected"})
                await feed.send_to(websocket, {
                    "type": "subscription", "status": "reused",
                    "indices": list(DEFAULT_INDICES),
                })
            if feed.snapshot:
                await feed.send_to(websocket, {
                    "type": "cached_market_data",
                    "feeds": feed.snapshot.copy(),
                    "currentTs": feed.timestamp,
                })
            await IndexDataService.wait_for_browser_disconnect(websocket, heartbeat)
        finally:
            # Keep the server feed running until logout, even with no open tabs.
            feed.subscribers.pop(websocket, None)
            if not feed.subscribers and not feed.stop.is_set():
                # A refresh briefly disconnects the last browser too.
                def log_disconnect():
                    feed.disconnect_log = None
                    if not feed.subscribers and not feed.stop.is_set():
                        logger.info("Dashboard WebSocket closed for user %s [reason=browser_disconnected]",
                                    upstox_user_id)

                feed.disconnect_log = asyncio.get_running_loop().call_later(2, log_disconnect)
