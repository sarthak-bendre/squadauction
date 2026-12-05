from fastapi import APIRouter, Query, Request, status
from sqlalchemy import select

from app.auction import engine
from app.auction.engine import Outcome
from app.auction.errors import GameError, forbidden, not_found
from app.auction.state import build_snapshot, cricketer_dict, results_list, team_dicts
from app.core.deps import DB, CurrentUser, Limiter
from app.core.timeutil import iso
from app.models import Cricketer, Result, Room, RoomStatus, Team
from app.rooms import service
from app.schemas import RoomCreateIn, RoomJoinIn, RoomRef, TicketOut

router = APIRouter(tags=["rooms"])


def publish(request: Request, room_id: int, outcome: Outcome) -> None:
    """Broadcast committed events to the room's sockets and nudge the worker if needed."""
    for event in outcome.events:
        request.app.state.manager.broadcast(room_id, event)
    if outcome.wake_worker:
        request.app.state.worker.wake()


async def _member_room(db, room_id: int, user_id: int) -> Room:
    async with db.session() as s:
        room = await s.get(Room, room_id)
        if room is None:
            raise not_found()
        member = (await s.execute(select(Team.id).where(Team.room_id == room_id, Team.user_id == user_id))).first()
    if member is None:
        raise forbidden()
    return room


@router.post("/rooms", status_code=status.HTTP_201_CREATED, response_model=RoomRef)
async def create_room(data: RoomCreateIn, db: DB, user: CurrentUser, limiter: Limiter) -> RoomRef:
    limiter.check(f"create-room:{user.id}", limit=10, window_seconds=600)
    room = await service.create_room(db, user, data)
    return RoomRef(room_id=room.id, code=room.code, status=room.status)


@router.post("/rooms/join", response_model=RoomRef)
async def join_room(data: RoomJoinIn, db: DB, user: CurrentUser, limiter: Limiter, request: Request) -> RoomRef:
    limiter.check(f"join:{user.id}", limit=20, window_seconds=60)
    room, team, outcome = await service.join_room(db, user, data)
    publish(request, room.id, outcome)
    return RoomRef(room_id=room.id, code=room.code, status=room.status, team_id=team.id)


@router.get("/rooms/{room_id}")
async def get_room(room_id: int, db: DB, user: CurrentUser) -> dict:
    await _member_room(db, room_id, user.id)
    async with db.session() as s:
        room = await s.get(Room, room_id)
        return await build_snapshot(s, room, user.id)


@router.post("/rooms/{room_id}/start", status_code=status.HTTP_202_ACCEPTED)
async def start_room(room_id: int, db: DB, user: CurrentUser, request: Request) -> dict:
    outcome = await engine.start_room(db, room_id, user.id)
    publish(request, room_id, outcome)
    return {"status": RoomStatus.RUNNING, "version": outcome.events[-1]["version"]}


@router.post("/rooms/{room_id}/cancel")
async def cancel_room(room_id: int, db: DB, user: CurrentUser, request: Request) -> dict:
    outcome = await service.cancel_room(db, room_id, user.id)
    publish(request, room_id, outcome)
    return {"status": RoomStatus.CANCELLED}


@router.post("/rooms/{room_id}/leave")
async def leave_room(room_id: int, db: DB, user: CurrentUser, request: Request) -> dict:
    outcome = await service.leave_room(db, room_id, user.id)
    publish(request, room_id, outcome)
    return {"left": True}


@router.post("/rooms/{room_id}/ws-ticket", response_model=TicketOut)
async def ws_ticket(room_id: int, db: DB, user: CurrentUser, limiter: Limiter) -> TicketOut:
    limiter.check(f"ticket:{user.id}", limit=30, window_seconds=60)
    token, ttl = await service.issue_ticket(db, room_id, user.id)
    return TicketOut(ticket=token, expires_in=ttl)


@router.get("/rooms/{room_id}/squads")
async def squads(room_id: int, db: DB, user: CurrentUser) -> dict:
    room = await _member_room(db, room_id, user.id)
    async with db.session() as s:
        teams = await team_dicts(s, room, user.id)
    return {"room_id": room.id, "settings": room.settings, "teams": teams}


@router.get("/rooms/{room_id}/results")
async def results(room_id: int, db: DB, user: CurrentUser) -> dict:
    room = await _member_room(db, room_id, user.id)
    if room.status != RoomStatus.COMPLETED:
        raise GameError("not_completed", "Results are available once the auction completes")
    async with db.session() as s:
        rows = await results_list(s, room.id)
        teams = await team_dicts(s, room, user.id)
    return {
        "room_id": room.id,
        "completed_at": iso(room.completed_at),
        "practice": not any(r["eligible"] for r in rows),
        "results": rows,
        "teams": teams,
    }


@router.get("/users/me/matches")
async def my_matches(db: DB, user: CurrentUser, limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    async with db.session() as s:
        rows = (
            await s.execute(
                select(Room, Team, Result)
                .join(Team, Team.room_id == Room.id)
                .outerjoin(Result, (Result.room_id == Room.id) & (Result.team_id == Team.id))
                .where(Team.user_id == user.id)
                .order_by(Room.created_at.desc())
                .limit(limit)
            )
        ).all()
    return [
        {
            "room_id": room.id,
            "code": room.code,
            "name": room.name,
            "status": room.status,
            "created_at": iso(room.created_at),
            "completed_at": iso(room.completed_at),
            "team_name": team.name,
            "is_host": room.host_id == user.id,
            "rank": result.rank if result else None,
            "score": f"{result.score:.2f}" if result else None,
            "eligible": result.eligible if result else None,
        }
        for room, team, result in rows
    ]


@router.get("/cricketers")
async def cricketers(
    db: DB,
    user: CurrentUser,
    role: str | None = Query(None, pattern="^(BATTER|BOWLER|WICKETKEEPER|ALL_ROUNDER)$"),
    tier: str | None = Query(None, pattern="^(ELITE|PRIME|CORE)$"),
) -> list[dict]:
    stmt = select(Cricketer).where(Cricketer.active.is_(True)).order_by(Cricketer.rating.desc(), Cricketer.name)
    if role:
        stmt = stmt.where(Cricketer.role == role)
    if tier:
        stmt = stmt.where(Cricketer.tier == tier)
    async with db.session() as s:
        return [cricketer_dict(c) for c in (await s.execute(stmt)).scalars()]
