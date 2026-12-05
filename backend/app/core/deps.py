from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.db import Database
from app.core.ratelimit import RateLimiter
from app.core.security import decode_access_token
from app.models import User
from app.ws.manager import ConnectionManager

_bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_manager(request: Request) -> ConnectionManager:
    return request.app.state.manager


def get_limiter(request: Request) -> RateLimiter:
    return request.app.state.limiter


def get_worker(request: Request):
    return request.app.state.worker


DB = Annotated[Database, Depends(get_db)]
Manager = Annotated[ConnectionManager, Depends(get_manager)]
Limiter = Annotated[RateLimiter, Depends(get_limiter)]


async def get_current_user(
    db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "unauthorized", "message": "Missing or invalid credentials"},
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise unauthorized
    async with db.session() as s:
        user = await s.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "Administrators only"})
    return user


AdminUser = Annotated[User, Depends(get_admin)]
