from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.auction.state import cricketer_dict
from app.core.deps import DB, AdminUser
from app.models import Cricketer, Room
from app.schemas import CricketerIn

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/cricketers", status_code=status.HTTP_201_CREATED)
async def create_cricketer(data: CricketerIn, db: DB, admin: AdminUser) -> dict:
    try:
        async with db.session() as s, s.begin():
            c = Cricketer(**data.model_dump())
            s.add(c)
    except IntegrityError:
        raise HTTPException(409, detail={"code": "duplicate", "message": "A cricketer with that name exists"})
    return cricketer_dict(c)


@router.get("/stats")
async def stats(db: DB, admin: AdminUser, request: Request) -> dict:
    async with db.session() as s:
        rows = (await s.execute(select(Room.status, func.count()).group_by(Room.status))).all()
        catalogue = (await s.execute(select(func.count()).select_from(Cricketer).where(Cricketer.active.is_(True)))).scalar_one()
    return {
        "rooms": {status: n for status, n in rows},
        "cricketers": catalogue,
        "live_connections": request.app.state.manager.total_connections(),
    }
