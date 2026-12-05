# Closes expired lots and opens the next one. Everything it needs is read from the DB on each
# tick, so a restart just carries on. Only run one of these per database.

from __future__ import annotations

import asyncio
import contextlib
import logging

from sqlalchemy import and_, exists, or_, select

from app.auction import engine
from app.core.db import Database
from app.core.timeutil import utcnow
from app.models import Lot, LotStatus, Room, RoomStatus
from app.ws.manager import ConnectionManager

log = logging.getLogger("squadauction.worker")


class AuctionWorker:
    def __init__(self, db: Database, manager: ConnectionManager, interval: float) -> None:
        self.db = db
        self.manager = manager
        self.interval = interval
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="auction-worker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def wake(self) -> None:
        self._wake.set()

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # keep the loop alive; the next tick retries from the database
                log.exception("worker tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), timeout=self.interval)
            self._wake.clear()

    async def tick(self) -> None:
        now = utcnow()
        async with self.db.session() as s:
            due = (
                await s.execute(select(Lot.room_id, Lot.id).where(Lot.status == LotStatus.OPEN, Lot.deadline <= now))
            ).all()
        for room_id, lot_id in due:
            await self._publish(room_id, await engine.settle_lot(self.db, room_id, lot_id))

        now = utcnow()
        open_lot = exists().where(and_(Lot.room_id == Room.id, Lot.status == LotStatus.OPEN))
        async with self.db.session() as s:
            ready = (
                await s.execute(
                    select(Room.id).where(
                        Room.status == RoomStatus.RUNNING,
                        or_(Room.next_lot_at.is_(None), Room.next_lot_at <= now),
                        ~open_lot,
                    )
                )
            ).scalars().all()
        for room_id in ready:
            await self._publish(room_id, await engine.advance_room(self.db, room_id))

    async def _publish(self, room_id: int, outcome: engine.Outcome) -> None:
        for event in outcome.events:
            self.manager.broadcast(room_id, event)
