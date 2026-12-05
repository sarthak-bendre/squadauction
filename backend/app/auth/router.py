from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import DB, CurrentUser, Limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(tags=["auth"])


def user_out(u: User) -> UserOut:
    return UserOut(id=u.id, username=u.username, email=u.email, is_admin=u.is_admin)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
async def register(data: RegisterIn, db: DB, limiter: Limiter, request: Request) -> UserOut:
    limiter.check_ip(request, "register", limit=10, window_seconds=600)
    email = data.email.lower()
    async with db.session() as s:
        clash = (
            await s.execute(select(User.username, User.email).where(or_(func.lower(User.username) == data.username.lower(), User.email == email)))
        ).first()
    if clash is not None:
        field = "username" if clash.username.lower() == data.username.lower() else "email"
        raise HTTPException(409, detail={"code": f"{field}_taken", "message": f"That {field} is already registered"})
    try:
        async with db.session() as s, s.begin():
            user = User(username=data.username, email=email, password_hash=hash_password(data.password))
            s.add(user)
    except IntegrityError:  # lost a race with a concurrent registration
        raise HTTPException(409, detail={"code": "already_registered", "message": "Username or email already registered"})
    return user_out(user)


@router.post("/auth/login", response_model=TokenOut)
async def login(data: LoginIn, db: DB, limiter: Limiter, request: Request) -> TokenOut:
    ident = data.username.lower()
    limiter.check_ip(request, "login", limit=20, window_seconds=300)
    limiter.check(f"login-user:{ident}", limit=8, window_seconds=300)
    async with db.session() as s:
        user = (
            await s.execute(select(User).where(or_(func.lower(User.username) == ident, User.email == ident)))
        ).scalar_one_or_none()
    if not verify_password(data.password, user.password_hash if user else None):
        raise HTTPException(401, detail={"code": "invalid_credentials", "message": "Incorrect username or password"})
    token, expires_in = create_access_token(user.id)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.get("/users/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return user_out(user)
