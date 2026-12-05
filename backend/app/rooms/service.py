from __future__ import annotations

import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.auction import rules
from app.auction.engine import Outcome, bump, lock_room, team_for_user
from app.auction.errors import GameError, forbidden, not_found
from app.auction.state import room_dict, team_dicts
from app.core.config import get_settings
from app.core.db import Database
from app.core.security import new_ticket, ticket_digest
from app.core.timeutil import utcnow
from app.models import Room, RoomStatus, Team, User, WsTicket
from app.schemas import RoomCreateIn, RoomJoinIn

CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O
CODE_DIGITS = "23456789"  # no 0 or 1


def _new_code() -> str:
    return "".join(secrets.choice(CODE_LETTERS) for _ in range(3)) + "".join(secrets.choice(CODE_DIGITS) for _ in range(3))


def _default_team_name(user: User) -> str:
    return f"{user.username[:1].upper()}{user.username[1:]} XI"


def _validated_settings(data: RoomCreateIn) -> dict:
    cfg = get_settings()
    if data.lot_seconds < cfg.min_lot_seconds:
        raise GameError("invalid_settings", f"lot_seconds must be at least {cfg.min_lot_seconds}", status=400)
    if data.max_lot_seconds < data.lot_seconds:
        raise GameError("invalid_settings", "max_lot_seconds cannot be shorter than lot_seconds", status=400)
    settings = rules.default_settings(data.max_players)
    settings.update(
        lot_seconds=data.lot_seconds, extension_seconds=data.extension_seconds, max_lot_seconds=data.max_lot_seconds
    )
    return settings


async def _lobby_event(s, room: Room, event_type: str, **extra) -> dict:
    return bump(room, event_type, room=room_dict(room), teams=await team_dicts(s, room), **extra)


async def create_room(db: Database, user: User, data: RoomCreateIn) -> Room:
    settings = _validated_settings(data)
    for _ in range(10):  # in case the code is taken
        try:
            async with db.session() as s, s.begin():
                room = Room(host_id=user.id, code=_new_code(), name=data.name, settings=settings, version=0)
                s.add(room)
                await s.flush()
                s.add(Team(room_id=room.id, user_id=user.id, name=data.team_name or _default_team_name(user), budget_units=settings["budget_units"], is_ready=True))
            return room
        except IntegrityError as exc:
            if "code" not in str(exc.orig):
                raise
    raise GameError("code_exhausted", "Could not allocate a room code, try again", status=503)


async def join_room(db: Database, user: User, data: RoomJoinIn) -> tuple[Room, Team, Outcome]:
    async with db.session() as s:
        room_id = (await s.execute(select(Room.id).where(Room.code == data.code))).scalar_one_or_none()
    if room_id is None:
        raise not_found("Room")
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        existing = (await s.execute(select(Team).where(Team.room_id == room.id, Team.user_id == user.id))).scalar_one_or_none()
        if existing is not None:  # rejoin
            return room, existing, Outcome()
        if room.status != RoomStatus.LOBBY:
            raise GameError("room_started", "This room is no longer accepting players")
        teams = (await s.execute(select(Team).where(Team.room_id == room.id))).scalars().all()
        if len(teams) >= room.settings["max_players"]:
            raise GameError("room_full", "This room is full")
        name = data.team_name or _default_team_name(user)
        if any(t.name.lower() == name.lower() for t in teams):
            raise GameError("team_name_taken", "Another team in this room already uses that name")
        team = Team(room_id=room.id, user_id=user.id, name=name, budget_units=room.settings["budget_units"])
        s.add(team)
        await s.flush()
        event = await _lobby_event(s, room, "player_joined", team_id=team.id)
    return room, team, Outcome(events=[event])


async def leave_room(db: Database, room_id: int, user_id: int) -> Outcome:
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        team = await team_for_user(s, room_id, user_id, lock=True)
        if room.status != RoomStatus.LOBBY:
            raise GameError("room_started", "You can only leave a room before the auction starts")
        await s.execute(delete(Team).where(Team.id == team.id))
        remaining = (await s.execute(select(Team).where(Team.room_id == room.id).order_by(Team.joined_at, Team.id))).scalars().all()
        if not remaining:
            room.status = RoomStatus.CANCELLED
        elif room.host_id == user_id:
            room.host_id = remaining[0].user_id
            remaining[0].is_ready = True
        event = await _lobby_event(s, room, "room_updated", left_user_id=user_id)
    return Outcome(events=[event])


async def set_ready(db: Database, room_id: int, user_id: int, ready: bool) -> Outcome:
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        team = await team_for_user(s, room_id, user_id, lock=True)
        if room.status != RoomStatus.LOBBY:
            raise GameError("room_started", "The auction has already started")
        if team.is_ready == ready:
            return Outcome()
        team.is_ready = ready
        await s.flush()
        event = await _lobby_event(s, room, "room_updated")
    return Outcome(events=[event])


async def cancel_room(db: Database, room_id: int, user_id: int) -> Outcome:
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        if room.host_id != user_id:
            raise forbidden("Only the host can cancel the room")
        if room.status != RoomStatus.LOBBY:
            raise GameError("room_started", "Only a room in the lobby can be cancelled")
        room.status = RoomStatus.CANCELLED
        event = await _lobby_event(s, room, "room_updated")
    return Outcome(events=[event])


async def issue_ticket(db: Database, room_id: int, user_id: int) -> tuple[str, int]:
    ttl = get_settings().ws_ticket_seconds
    async with db.session() as s, s.begin():
        if await s.get(Room, room_id) is None:
            raise not_found()
        await team_for_user(s, room_id, user_id)
        token, digest = new_ticket()
        now = utcnow()
        await s.execute(delete(WsTicket).where(WsTicket.user_id == user_id, WsTicket.expires_at < now))
        s.add(WsTicket(token_hash=digest, user_id=user_id, room_id=room_id, expires_at=now + timedelta(seconds=ttl)))
    return token, ttl


async def consume_ticket(db: Database, token: str, room_id: int) -> int | None:
    """Atomically mark a ticket used. Returns the user id, or None if invalid, expired or replayed."""
    digest = ticket_digest(token)
    now = utcnow()
    async with db.session() as s, s.begin():
        result = await s.execute(
            update(WsTicket)
            .where(WsTicket.token_hash == digest, WsTicket.room_id == room_id, WsTicket.used_at.is_(None), WsTicket.expires_at > now)
            .values(used_at=now)
        )
        if result.rowcount != 1:
            return None
        return (await s.execute(select(WsTicket.user_id).where(WsTicket.token_hash == digest))).scalar_one()
