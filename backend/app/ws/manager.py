from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field

from fastapi import WebSocket

log = logging.getLogger("squadauction.ws")


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    room_id: int
    user_id: int
    team_id: int
    queue: asyncio.Queue[str]
    sender: asyncio.Task | None = None
    tokens: float = 0.0
    last_refill: float = field(default_factory=time.monotonic)
    closed: bool = False

    def allow(self, rate: float, burst: float) -> bool:
        now = time.monotonic()
        self.tokens = min(burst, self.tokens + (now - self.last_refill) * rate)
        self.last_refill = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True


class ConnectionManager:
    def __init__(self, queue_size: int = 256) -> None:
        self.queue_size = queue_size
        self._rooms: dict[int, set[Connection]] = defaultdict(set)

    def new_connection(self, websocket: WebSocket, room_id: int, user_id: int, team_id: int, burst: float) -> Connection:
        return Connection(websocket, room_id, user_id, team_id, asyncio.Queue(self.queue_size), tokens=burst)

    def user_connection_count(self, user_id: int) -> int:
        return sum(1 for conns in self._rooms.values() for c in conns if c.user_id == user_id)

    def room_connection_count(self, room_id: int) -> int:
        return len(self._rooms.get(room_id, ()))

    def total_connections(self) -> int:
        return sum(len(conns) for conns in self._rooms.values())

    def register(self, conn: Connection) -> None:
        self._rooms[conn.room_id].add(conn)
        conn.sender = asyncio.create_task(self._pump(conn), name=f"ws-send-{conn.room_id}-{conn.user_id}")

    async def unregister(self, conn: Connection) -> None:
        conn.closed = True
        conns = self._rooms.get(conn.room_id)
        if conns is not None:
            conns.discard(conn)
            if not conns:
                self._rooms.pop(conn.room_id, None)
        if conn.sender and conn.sender is not asyncio.current_task():
            conn.sender.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await conn.sender

    def send(self, conn: Connection, message: dict) -> None:
        self._enqueue(conn, json.dumps(message, separators=(",", ":")))

    def broadcast(self, room_id: int, message: dict) -> None:
        text = json.dumps(message, separators=(",", ":"))  # serialise once per event
        for conn in list(self._rooms.get(room_id, ())):
            self._enqueue(conn, text)

    def _enqueue(self, conn: Connection, text: str) -> None:
        if conn.closed:
            return
        try:
            conn.queue.put_nowait(text)
        except asyncio.QueueFull:
            # too far behind, drop it. It gets a fresh snapshot when it reconnects.
            log.warning("dropping slow consumer room=%s user=%s", conn.room_id, conn.user_id)
            conn.closed = True
            asyncio.create_task(self._close(conn, 1013, "Too slow"))

    async def _pump(self, conn: Connection) -> None:
        try:
            while True:
                text = await conn.queue.get()
                await conn.websocket.send_text(text)
        except asyncio.CancelledError:
            raise
        except Exception:
            conn.closed = True

    async def _close(self, conn: Connection, code: int, reason: str) -> None:
        with contextlib.suppress(Exception):
            await conn.websocket.close(code=code, reason=reason)
