import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.admin.router import router as admin_router
from app.auction.errors import GameError
from app.auction.worker import AuctionWorker
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.db import Database
from app.core.ratelimit import RateLimiter
from app.rooms.router import router as rooms_router
from app.ws.manager import ConnectionManager
from app.ws.router import router as ws_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

_TICKET = re.compile(r"ticket=[^&\s\"]+")


class RedactTickets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_TICKET.sub("ticket=[redacted]", a) if isinstance(a, str) else a for a in record.args)
        return True


for _name in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(_name).addFilter(RedactTickets())


def create_app(*, run_worker: bool = True) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = Database(settings.database_url)
        app.state.manager = ConnectionManager(settings.ws_send_queue_size)
        app.state.limiter = RateLimiter()
        app.state.worker = AuctionWorker(app.state.db, app.state.manager, settings.worker_interval_seconds)
        if run_worker:
            app.state.worker.start()
        try:
            yield
        finally:
            await app.state.worker.stop()
            await app.state.db.dispose()

    app = FastAPI(title="SquadAuction API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(GameError)
    async def game_error(_: Request, exc: GameError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.as_dict()})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", [])[1:])
        message = f"{where}: {first.get('msg', 'invalid request')}" if where else first.get("msg", "invalid request")
        return JSONResponse(status_code=400, content={"detail": {"code": "invalid_request", "message": message}})

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=exc.headers)

    @app.exception_handler(OperationalError)
    async def db_unavailable(_: Request, exc: OperationalError):
        logging.getLogger("squadauction").error("database unavailable: %s", exc.orig)
        return JSONResponse(status_code=503, content={"detail": {"code": "unavailable", "message": "Database unavailable"}})

    @app.get("/health", tags=["ops"])
    async def health(request: Request) -> dict:
        async with request.app.state.db.session() as s:
            await s.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth_router)
    app.include_router(rooms_router)
    app.include_router(admin_router)
    app.include_router(ws_router)
    return app


app = create_app()
