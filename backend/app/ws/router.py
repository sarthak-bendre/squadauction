from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.auction import engine
from app.auction.engine import Outcome
from app.auction.errors import GameError
from app.auction.state import build_snapshot
from app.core.config import get_settings
from app.core.timeutil import iso, utcnow
from app.models import Room, Team
from app.rooms import service
from app.schemas import ClientMessage, PassMsg, PingMsg, PlaceBidMsg, ReadyMsg, SyncMsg
from app.ws.manager import Connection

log = logging.getLogger("squadauction.ws")
router = APIRouter()

CLOSE_BAD_TICKET = 4401
CLOSE_NOT_MEMBER = 4403
CLOSE_TOO_MANY = 4429


async def _snapshot(db, conn: Connection) -> dict:
    async with db.session() as s:
        room = await s.get(Room, conn.room_id)
        snap = await build_snapshot(s, room, conn.user_id)
    snap["me"] = {"user_id": conn.user_id, "team_id": conn.team_id}
    return snap


@router.websocket("/ws/rooms/{room_id}")
async def room_socket(websocket: WebSocket, room_id: int, ticket: str = "") -> None:
    app = websocket.app
    cfg = get_settings()
    db, manager, worker = app.state.db, app.state.manager, app.state.worker

    origin = websocket.headers.get("origin")
    if origin is not None and origin not in cfg.allowed_origins:
        await websocket.close(code=1008)  # rejected during the handshake
        return

    user_id = await service.consume_ticket(db, ticket, room_id) if ticket else None
    await websocket.accept()
    if user_id is None:
        await websocket.close(code=CLOSE_BAD_TICKET, reason="Invalid, expired or reused ticket")
        return
    async with db.session() as s:
        team_id = (await s.execute(select(Team.id).where(Team.room_id == room_id, Team.user_id == user_id))).scalar_one_or_none()
    if team_id is None:
        await websocket.close(code=CLOSE_NOT_MEMBER, reason="Not a member of this room")
        return
    if manager.user_connection_count(user_id) >= cfg.ws_max_connections_per_user:
        await websocket.close(code=CLOSE_TOO_MANY, reason="Too many open connections")
        return

    burst = max(4.0, cfg.ws_messages_per_second * 2)
    conn = manager.new_connection(websocket, room_id, user_id, team_id, burst)
    manager.register(conn)
    try:
        manager.send(conn, await _snapshot(db, conn))
        while not conn.closed:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            text = message.get("text")
            if text is None:
                manager.send(conn, {"type": "error", "code": "invalid_message", "message": "Send JSON text frames"})
                continue
            if len(text.encode()) > cfg.ws_max_message_bytes:
                await websocket.close(code=1009, reason="Message too large")
                break
            if not conn.allow(cfg.ws_messages_per_second, burst):
                manager.send(conn, {"type": "error", "code": "rate_limited", "message": "Too many messages, slow down"})
                continue
            try:
                msg = ClientMessage.validate_json(text)
            except ValidationError as exc:
                manager.send(conn, {"type": "error", "code": "invalid_message", "message": exc.errors()[0]["msg"]})
                continue
            await _handle(msg, conn, db, manager, worker)
    except RuntimeError:
        pass  # socket already closed underneath us
    finally:
        await manager.unregister(conn)


async def _handle(msg, conn: Connection, db, manager, worker) -> None:
    def publish(outcome: Outcome) -> None:
        for event in outcome.events:
            manager.broadcast(conn.room_id, event)
        if outcome.wake_worker:
            worker.wake()

    try:
        if isinstance(msg, PlaceBidMsg):
            try:
                outcome = await engine.place_bid(db, conn.room_id, conn.user_id, msg.lot_id, msg.amount_units, msg.request_id)
            except GameError as err:
                manager.send(conn, {"type": "bid_rejected", "request_id": msg.request_id, "lot_id": msg.lot_id, **err.as_dict()})
                return
            publish(outcome)
            manager.send(conn, outcome.reply)
        elif isinstance(msg, PassMsg):
            publish(await engine.pass_lot(db, conn.room_id, conn.user_id, msg.lot_id))
        elif isinstance(msg, ReadyMsg):
            publish(await service.set_ready(db, conn.room_id, conn.user_id, msg.ready))
        elif isinstance(msg, SyncMsg):
            manager.send(conn, await _snapshot(db, conn))
        elif isinstance(msg, PingMsg):
            manager.send(conn, {"type": "pong", "client_time": msg.client_time, "server_time": iso(utcnow())})
    except GameError as err:
        manager.send(conn, {"type": "error", "action": msg.type, **err.as_dict()})
    except SQLAlchemyError:
        log.exception("database error handling %s", msg.type)
        # Never confirm anything that did not commit.
        manager.send(conn, {"type": "error", "action": msg.type, "code": "unavailable", "message": "Server busy, try again"})
