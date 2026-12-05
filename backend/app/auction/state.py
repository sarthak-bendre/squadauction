from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import iso, utcnow
from app.models import Bid, Cricketer, Lot, LotPass, LotStatus, Result, Room, RoomStatus, SquadEntry, Team, User


def cricketer_dict(c: Cricketer) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "role": c.role,
        "tier": c.tier,
        "rating": c.rating,
        "batting": c.batting,
        "bowling": c.bowling,
        "base_price_units": c.base_price_units,
        "nation": c.nation,
        "franchise": c.franchise,
        "overseas": c.overseas,
    }


def bid_dict(b: Bid) -> dict:
    return {"id": b.id, "team_id": b.team_id, "amount_units": b.amount_units, "created_at": iso(b.created_at)}


def squad_entry_dict(e: SquadEntry, c: Cricketer) -> dict:
    return {"lot_id": e.lot_id, "price_units": e.price_units, "cricketer": cricketer_dict(c)}


def room_dict(room: Room) -> dict:
    return {
        "id": room.id,
        "code": room.code,
        "name": room.name,
        "status": room.status,
        "host_id": room.host_id,
        "settings": room.settings,
        "created_at": iso(room.created_at),
        "started_at": iso(room.started_at),
        "completed_at": iso(room.completed_at),
        "next_lot_at": iso(room.next_lot_at),
    }


async def team_dicts(s: AsyncSession, room: Room, viewer_id: int | None = None) -> list[dict]:
    # during the auction you only get to see your own purse
    hide = room.status == RoomStatus.RUNNING
    rows = (
        await s.execute(
            select(Team, User.username).join(User, User.id == Team.user_id).where(Team.room_id == room.id).order_by(Team.joined_at, Team.id)
        )
    ).all()
    entries = (
        await s.execute(
            select(SquadEntry, Cricketer)
            .join(Cricketer, Cricketer.id == SquadEntry.cricketer_id)
            .where(SquadEntry.room_id == room.id)
            .order_by(SquadEntry.id)
        )
    ).all()
    squads: dict[int, list[dict]] = defaultdict(list)
    for e, c in entries:
        squads[e.team_id].append(squad_entry_dict(e, c))
    return [
        {
            "id": t.id,
            "name": t.name,
            "user_id": t.user_id,
            "username": username,
            "budget_units": None if hide and t.user_id != viewer_id else t.budget_units,
            "is_ready": t.is_ready,
            "is_host": t.user_id == room.host_id,
            "squad": squads.get(t.id, []),
        }
        for t, username in rows
    ]


async def lot_dict(s: AsyncSession, lot: Lot, cricketer: Cricketer | None = None, *, bid_limit: int = 25) -> dict:
    if cricketer is None:
        cricketer = await s.get(Cricketer, lot.cricketer_id)
    bids = (
        (await s.execute(select(Bid).where(Bid.lot_id == lot.id).order_by(Bid.id.desc()).limit(bid_limit))).scalars().all()
    )
    passes = (await s.execute(select(LotPass.team_id).where(LotPass.lot_id == lot.id))).scalars().all()
    highest = next((b for b in bids if b.id == lot.highest_bid_id), None)
    if highest is None and lot.highest_bid_id is not None:
        highest = await s.get(Bid, lot.highest_bid_id)
    return {
        "id": lot.id,
        "sequence": lot.sequence,
        "round": lot.round,
        "status": lot.status,
        "cricketer": cricketer_dict(cricketer),
        "opened_at": iso(lot.opened_at),
        "deadline": iso(lot.deadline),
        "closed_at": iso(lot.closed_at),
        "highest_bid": bid_dict(highest) if highest else None,
        "passed_team_ids": sorted(passes),
        "bids": [bid_dict(b) for b in bids],
    }


async def history(s: AsyncSession, room_id: int, limit: int = 15) -> list[dict]:
    rows = (
        await s.execute(
            select(Lot, Cricketer, SquadEntry)
            .join(Cricketer, Cricketer.id == Lot.cricketer_id)
            .outerjoin(SquadEntry, SquadEntry.lot_id == Lot.id)
            .where(Lot.room_id == room_id, Lot.status.in_([LotStatus.SOLD, LotStatus.UNSOLD]), Lot.opened_at.is_not(None))
            .order_by(Lot.closed_at.desc(), Lot.id.desc())
            .limit(limit)
        )
    ).all()
    return [
        {
            "lot_id": lot.id,
            "status": lot.status,
            "round": lot.round,
            "cricketer": cricketer_dict(c),
            "team_id": e.team_id if e else None,
            "price_units": e.price_units if e else None,
            "closed_at": iso(lot.closed_at),
        }
        for lot, c, e in rows
    ]


async def progress(s: AsyncSession, room_id: int) -> dict:
    rows = (await s.execute(select(Lot.status, func.count()).where(Lot.room_id == room_id).group_by(Lot.status))).all()
    counts = Counter({status: n for status, n in rows})
    return {
        "total": sum(counts.values()),
        "pending": counts[LotStatus.PENDING],
        "sold": counts[LotStatus.SOLD],
        "unsold": counts[LotStatus.UNSOLD],
    }


async def results_list(s: AsyncSession, room_id: int) -> list[dict]:
    rows = (
        await s.execute(
            select(Result, Team.name, Team.budget_units, Team.user_id)
            .join(Team, Team.id == Result.team_id)
            .where(Result.room_id == room_id)
        )
    ).all()
    out = [
        {
            "team_id": r.team_id,
            "team_name": name,
            "user_id": user_id,
            "score": f"{r.score:.2f}",
            "rating_total": r.rating_total,
            "rank": r.rank,
            "eligible": r.eligible,
            "budget_units": budget,
        }
        for r, name, budget, user_id in rows
    ]
    out.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, -float(r["score"])))
    return out


async def build_snapshot(s: AsyncSession, room: Room, viewer_id: int | None = None) -> dict:
    open_lot = (
        await s.execute(select(Lot).where(Lot.room_id == room.id, Lot.status == LotStatus.OPEN))
    ).scalar_one_or_none()
    return {
        "type": "state_snapshot",
        "room_id": room.id,
        "version": room.version,
        "server_time": iso(utcnow()),
        "room": room_dict(room),
        "teams": await team_dicts(s, room, viewer_id),
        "lot": await lot_dict(s, open_lot) if open_lot else None,
        "history": await history(s, room.id),
        "progress": await progress(s, room.id),
        "results": await results_list(s, room.id),
    }
