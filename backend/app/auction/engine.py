# Every change takes row locks in the same order (room, lot, team) inside one transaction.
# Locking the room serialises everything that happens in it, which is fine for 8 players and
# avoids deadlocks. Events are only broadcast by the caller after the commit succeeds.

from __future__ import annotations

import logging
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auction import rules
from app.auction.errors import GameError, forbidden, not_found
from app.auction.state import bid_dict, cricketer_dict, lot_dict, results_list, squad_entry_dict
from app.core.config import get_settings
from app.core.db import Database
from app.core.timeutil import iso, utcnow
from app.models import Bid, Cricketer, Lot, LotPass, LotStatus, Result, Room, RoomStatus, SquadEntry, Team

log = logging.getLogger("squadauction.engine")


@dataclass
class Outcome:
    events: list[dict] = field(default_factory=list)
    reply: dict | None = None
    # True when the open lot's deadline was pulled forward and the worker should run now.
    wake_worker: bool = False


async def lock_room(s: AsyncSession, room_id: int) -> Room:
    room = (await s.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one_or_none()
    if room is None:
        raise not_found()
    return room


def bump(room: Room, event_type: str, /, **payload) -> dict:
    room.version += 1
    return {"type": event_type, "room_id": room.id, "version": room.version, **payload}


async def team_for_user(s: AsyncSession, room_id: int, user_id: int, *, lock: bool = False) -> Team:
    stmt = select(Team).where(Team.room_id == room_id, Team.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    team = (await s.execute(stmt)).scalar_one_or_none()
    if team is None:
        raise forbidden()
    return team


@dataclass
class SquadCounts:
    roles: Counter = field(default_factory=Counter)
    overseas: int = 0


async def squad_counts(s: AsyncSession, room_id: int) -> dict[int, SquadCounts]:
    rows = (
        await s.execute(
            select(SquadEntry.team_id, Cricketer.role, Cricketer.overseas, func.count())
            .join(Cricketer, Cricketer.id == SquadEntry.cricketer_id)
            .where(SquadEntry.room_id == room_id)
            .group_by(SquadEntry.team_id, Cricketer.role, Cricketer.overseas)
        )
    ).all()
    counts: dict[int, SquadCounts] = defaultdict(SquadCounts)
    for team_id, role, overseas, n in rows:
        counts[team_id].roles[role] += n
        if overseas:
            counts[team_id].overseas += n
    return counts


def _team_can_bid(team: Team, counts: SquadCounts, cricketer: Cricketer, min_bid: int, settings: dict) -> bool:
    if cricketer.overseas and counts.overseas >= rules.overseas_limit(settings):
        return False
    if not rules.can_add_role(counts.roles, cricketer.role, settings["squad_size"], settings["role_minimums"]):
        return False
    size = sum(counts.roles.values())
    cap = rules.max_affordable_bid(team.budget_units, size, settings["squad_size"], settings["reserve_price_units"])
    return cap >= min_bid


async def _maybe_close_early(s: AsyncSession, room: Room, lot: Lot, cricketer: Cricketer, now: datetime) -> bool:
    """Close the lot now if nobody except the current leader can (or wants to) bid any more."""
    settings = room.settings
    highest = await s.get(Bid, lot.highest_bid_id) if lot.highest_bid_id else None
    min_bid = rules.minimum_next_bid(
        cricketer.base_price_units, highest.amount_units if highest else None, settings["min_increment_units"]
    )
    passed = set((await s.execute(select(LotPass.team_id).where(LotPass.lot_id == lot.id))).scalars())
    teams = (await s.execute(select(Team).where(Team.room_id == room.id))).scalars().all()
    counts = await squad_counts(s, room.id)
    contenders = [
        t
        for t in teams
        if t.id not in passed
        and (highest is None or t.id != highest.team_id)
        and _team_can_bid(t, counts[t.id], cricketer, min_bid, settings)
    ]
    if contenders or lot.deadline <= now:
        return False
    lot.deadline = now
    return True


async def start_room(db: Database, room_id: int, user_id: int) -> Outcome:
    settings = get_settings()
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        if room.host_id != user_id:
            raise forbidden("Only the host can start the auction")
        if room.status != RoomStatus.LOBBY:
            raise GameError("bad_state", f"Room is {room.status.lower()}, not in the lobby")
        teams = (await s.execute(select(Team).where(Team.room_id == room.id))).scalars().all()
        if len(teams) < 2:
            raise GameError("not_enough_players", "At least two teams are needed to start", status=400)
        waiting = [t.name for t in teams if t.user_id != room.host_id and not t.is_ready]
        if waiting:
            raise GameError("not_ready", "Waiting for: " + ", ".join(waiting))

        rows = await s.execute(select(Cricketer.id, Cricketer.role, Cricketer.overseas).where(Cricketer.active.is_(True)))
        candidates = [rules.PoolCandidate(id=cid, role=role, overseas=bool(ovs)) for cid, role, ovs in rows.all()]
        pool = rules.build_pool(candidates, len(teams), seed=random.SystemRandom().randrange(2**31))
        by_id = {c.id: c for c in candidates}
        if not rules.pool_is_viable(
            Counter(by_id[i].role for i in pool),
            len(teams),
            room.settings["squad_size"],
            room.settings["role_minimums"],
            overseas=sum(by_id[i].overseas for i in pool),
            max_overseas=rules.overseas_limit(room.settings),
        ):
            raise GameError("catalog_too_small", "The player catalogue cannot supply this many teams", status=400)

        s.add_all(Lot(room_id=room.id, cricketer_id=cid, sequence=i, round=1) for i, cid in enumerate(pool, start=1))
        now = utcnow()
        room.status = RoomStatus.RUNNING
        room.started_at = now
        room.next_lot_at = now + timedelta(seconds=settings.lot_gap_seconds)
        event = bump(room, "auction_started", status=room.status, total_lots=len(pool), next_lot_at=iso(room.next_lot_at))
    return Outcome(events=[event], wake_worker=True)


async def place_bid(db: Database, room_id: int, user_id: int, lot_id: int, amount_units: int, request_id: str) -> Outcome:
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        settings = room.settings
        await team_for_user(s, room_id, user_id)  # membership check before touching the lot
        lot = (await s.execute(select(Lot).where(Lot.id == lot_id, Lot.room_id == room_id).with_for_update())).scalar_one_or_none()
        team = await team_for_user(s, room_id, user_id, lock=True)

        # Idempotency: a repeated request id returns the stored result instead of bidding twice.
        previous = (await s.execute(select(Bid).where(Bid.team_id == team.id, Bid.request_id == request_id))).scalar_one_or_none()
        if previous is not None:
            if previous.lot_id != lot_id or previous.amount_units != amount_units:
                raise GameError("request_id_reused", "This request id was already used for a different bid")
            return Outcome(reply=_ack(request_id, previous, room.version, duplicate=True))

        if room.status != RoomStatus.RUNNING:
            raise GameError("not_running", "The auction is not running")
        if lot is None or lot.status != LotStatus.OPEN:
            raise GameError("lot_closed", "This player is no longer open for bidding")
        now = utcnow()
        if now >= lot.deadline:  # checked after the lock: the browser clock is never trusted
            raise GameError("deadline_passed", "Bidding for this player has closed")
        if (await s.get(LotPass, (lot.id, team.id))) is not None:
            raise GameError("already_passed", "You passed on this player")

        cricketer = await s.get(Cricketer, lot.cricketer_id)
        highest = await s.get(Bid, lot.highest_bid_id) if lot.highest_bid_id else None
        if highest is not None and highest.team_id == team.id:
            raise GameError("already_highest", "You already hold the highest bid")
        min_bid = rules.minimum_next_bid(
            cricketer.base_price_units, highest.amount_units if highest else None, settings["min_increment_units"]
        )
        if amount_units < min_bid:
            raise GameError(
                "below_minimum",
                f"Bid must be at least {rules.units_to_crore(min_bid)} crore",
                minimum_units=min_bid,
            )

        counts = (await squad_counts(s, room_id))[team.id]
        size = sum(counts.roles.values())
        squad_size = settings["squad_size"]
        if size >= squad_size:
            raise GameError("squad_full", "Your squad is already full")
        limit = rules.overseas_limit(settings)
        if cricketer.overseas and counts.overseas >= limit:
            raise GameError("overseas_limit", f"You already have {limit} overseas players")
        if not rules.can_add_role(counts.roles, cricketer.role, squad_size, settings["role_minimums"]):
            raise GameError("role_constraint", "Your remaining slots are needed for required roles")
        cap = rules.max_affordable_bid(team.budget_units, size, squad_size, settings["reserve_price_units"])
        if amount_units > cap:
            raise GameError(
                "insufficient_budget",
                f"You can bid at most {rules.units_to_crore(max(cap, 0))} crore and still fill your squad",
                maximum_units=max(cap, 0),
            )

        bid = Bid(lot_id=lot.id, team_id=team.id, amount_units=amount_units, request_id=request_id, created_at=now)
        s.add(bid)
        await s.flush()
        lot.highest_bid_id = bid.id

        extended = False
        remaining = (lot.deadline - now).total_seconds()
        if remaining < settings["extension_seconds"]:
            cap_at = lot.opened_at + timedelta(seconds=settings["max_lot_seconds"])
            new_deadline = min(now + timedelta(seconds=settings["extension_seconds"]), cap_at)
            if new_deadline > lot.deadline:
                lot.deadline = new_deadline
                extended = True
        closing = await _maybe_close_early(s, room, lot, cricketer, now)

        event = bump(
            room,
            "bid_updated",
            lot_id=lot.id,
            bid=bid_dict(bid),
            deadline=iso(lot.deadline),
            extended=extended,
            closing=closing,
        )
        reply = _ack(request_id, bid, room.version)
    return Outcome(events=[event], reply=reply, wake_worker=closing)


def _ack(request_id: str, bid: Bid, version: int, *, duplicate: bool = False) -> dict:
    return {
        "type": "bid_ack",
        "request_id": request_id,
        "lot_id": bid.lot_id,
        "amount_units": bid.amount_units,
        "bid_id": bid.id,
        "version": version,
        "duplicate": duplicate,
    }


async def pass_lot(db: Database, room_id: int, user_id: int, lot_id: int) -> Outcome:
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        await team_for_user(s, room_id, user_id)
        lot = (await s.execute(select(Lot).where(Lot.id == lot_id, Lot.room_id == room_id).with_for_update())).scalar_one_or_none()
        team = await team_for_user(s, room_id, user_id, lock=True)
        if room.status != RoomStatus.RUNNING or lot is None or lot.status != LotStatus.OPEN:
            raise GameError("lot_closed", "This player is no longer open for bidding")
        now = utcnow()
        if now >= lot.deadline:
            raise GameError("deadline_passed", "Bidding for this player has closed")
        if (await s.get(LotPass, (lot.id, team.id))) is not None:
            return Outcome()  # passing twice is harmless
        highest = await s.get(Bid, lot.highest_bid_id) if lot.highest_bid_id else None
        if highest is not None and highest.team_id == team.id:
            raise GameError("already_highest", "You hold the highest bid and cannot pass")
        s.add(LotPass(lot_id=lot.id, team_id=team.id, created_at=now))
        await s.flush()
        cricketer = await s.get(Cricketer, lot.cricketer_id)
        closing = await _maybe_close_early(s, room, lot, cricketer, now)
        event = bump(room, "team_passed", lot_id=lot.id, team_id=team.id, deadline=iso(lot.deadline), closing=closing)
    return Outcome(events=[event], wake_worker=closing)


async def settle_lot(db: Database, room_id: int, lot_id: int) -> Outcome:
    """Close an expired lot. Safe to call repeatedly: only an OPEN, expired lot is settled."""
    settings = get_settings()
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        lot = (await s.execute(select(Lot).where(Lot.id == lot_id, Lot.room_id == room_id).with_for_update())).scalar_one_or_none()
        now = utcnow()
        if lot is None or lot.status != LotStatus.OPEN or lot.deadline > now:
            return Outcome()
        cricketer = await s.get(Cricketer, lot.cricketer_id)
        lot.closed_at = now
        room.next_lot_at = now + timedelta(seconds=settings.lot_gap_seconds)

        bid = await s.get(Bid, lot.highest_bid_id) if lot.highest_bid_id else None
        if bid is None:
            lot.status = LotStatus.UNSOLD
            event = bump(room, "player_unsold", lot_id=lot.id, cricketer=cricketer_dict(cricketer), next_lot_at=iso(room.next_lot_at))
            return Outcome(events=[event])

        team = (await s.execute(select(Team).where(Team.id == bid.team_id).with_for_update())).scalar_one()
        if team.budget_units < bid.amount_units:  # cannot happen: bids are validated against the budget
            log.error("settlement budget invariant violated lot=%s team=%s", lot.id, team.id)
            raise GameError("invariant", "Budget invariant violated", status=500)
        team.budget_units -= bid.amount_units
        entry = SquadEntry(
            team_id=team.id, room_id=room.id, cricketer_id=cricketer.id, lot_id=lot.id, price_units=bid.amount_units, created_at=now
        )
        s.add(entry)
        lot.status = LotStatus.SOLD
        event = bump(
            room,
            "player_sold",
            lot_id=lot.id,
            team_id=team.id,
            price_units=bid.amount_units,
            entry=squad_entry_dict(entry, cricketer),
            next_lot_at=iso(room.next_lot_at),
        )
    return Outcome(events=[event])


async def advance_room(db: Database, room_id: int) -> Outcome:
    """Open the next useful lot, or finish the auction when nothing useful is left."""
    async with db.session() as s, s.begin():
        room = await lock_room(s, room_id)
        now = utcnow()
        if room.status != RoomStatus.RUNNING:
            return Outcome()
        if room.next_lot_at is not None and room.next_lot_at > now:
            return Outcome()
        if (await s.execute(select(Lot.id).where(Lot.room_id == room.id, Lot.status == LotStatus.OPEN))).first():
            return Outcome()

        settings = room.settings
        teams = (await s.execute(select(Team).where(Team.room_id == room.id))).scalars().all()
        counts = await squad_counts(s, room.id)

        def wanted(c: Cricketer) -> bool:
            return any(_team_can_bid(t, counts[t.id], c, c.base_price_units, settings) for t in teams)

        lot = await _next_wanted_lot(s, room, wanted, now)
        if lot is None and settings.get("reoffer_unsold", True) and await _create_reoffer_round(s, room):
            lot = await _next_wanted_lot(s, room, wanted, now)

        if lot is None:
            return Outcome(events=[await _complete(s, room, teams, now)])

        lot.status = LotStatus.OPEN
        lot.opened_at = now
        lot.deadline = now + timedelta(seconds=settings["lot_seconds"])
        room.next_lot_at = None
        await s.flush()
        event = bump(room, "new_player", lot=await lot_dict(s, lot))
    return Outcome(events=[event])


async def _next_wanted_lot(s: AsyncSession, room: Room, wanted, now: datetime) -> Lot | None:
    pending = (
        await s.execute(
            select(Lot, Cricketer)
            .join(Cricketer, Cricketer.id == Lot.cricketer_id)
            .where(Lot.room_id == room.id, Lot.status == LotStatus.PENDING)
            .order_by(Lot.round, Lot.sequence)
            .with_for_update(of=Lot)
        )
    ).all()
    for lot, cricketer in pending:
        if wanted(cricketer):
            return lot
        # Nobody can use this player any more: close it without ever opening it.
        lot.status = LotStatus.UNSOLD
        lot.closed_at = now
    return None


async def _create_reoffer_round(s: AsyncSession, room: Room) -> bool:
    """Re-offer round-1 players that went unsold after being offered, once."""
    if (await s.execute(select(Lot.id).where(Lot.room_id == room.id, Lot.round == 2).limit(1))).first():
        return False
    unsold = (
        (
            await s.execute(
                select(Lot)
                .where(Lot.room_id == room.id, Lot.round == 1, Lot.status == LotStatus.UNSOLD, Lot.opened_at.is_not(None))
                .order_by(Lot.sequence)
            )
        )
        .scalars()
        .all()
    )
    if not unsold:
        return False
    last_seq = (await s.execute(select(func.max(Lot.sequence)).where(Lot.room_id == room.id))).scalar_one()
    s.add_all(
        Lot(room_id=room.id, cricketer_id=lot.cricketer_id, sequence=last_seq + i, round=2)
        for i, lot in enumerate(unsold, start=1)
    )
    await s.flush()
    return True


async def _complete(s: AsyncSession, room: Room, teams: list[Team], now: datetime) -> dict:
    settings = room.settings
    rows = (
        await s.execute(
            select(SquadEntry.team_id, Cricketer.role, Cricketer.rating)
            .join(Cricketer, Cricketer.id == SquadEntry.cricketer_id)
            .where(SquadEntry.room_id == room.id)
        )
    ).all()
    by_team: dict[int, list[tuple[str, int]]] = defaultdict(list)
    for team_id, role, rating in rows:
        by_team[team_id].append((role, rating))
    squads = [
        rules.TeamSquad(
            team_id=t.id,
            budget_units=t.budget_units,
            roles=tuple(r for r, _ in by_team[t.id]),
            ratings=tuple(x for _, x in by_team[t.id]),
        )
        for t in teams
    ]
    scores = rules.rank_teams(squads, settings["squad_size"], settings["role_minimums"])
    for sc in scores:
        await s.merge(
            Result(room_id=room.id, team_id=sc.team_id, score=sc.score, rating_total=sc.rating_total, rank=sc.rank, eligible=sc.eligible)
        )
    await s.execute(
        update(Lot).where(Lot.room_id == room.id, Lot.status == LotStatus.PENDING).values(status=LotStatus.UNSOLD, closed_at=now)
    )
    room.status = RoomStatus.COMPLETED
    room.completed_at = now
    room.next_lot_at = None
    await s.flush()
    results = await results_list(s, room.id)
    return bump(room, "auction_completed", status=room.status, results=results, practice=not any(r["eligible"] for r in results))
