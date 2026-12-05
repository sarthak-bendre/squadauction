# Starts a real uvicorn server in a thread against the squadauction_test database.

import asyncio
import os
import socket
import threading
import time
import uuid

# must be set before app.core.config is imported
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "mysql+aiomysql://squad:squad@127.0.0.1:3307/squadauction_test")
os.environ.update(
    DATABASE_URL=TEST_DB_URL,
    MIN_LOT_SECONDS="1",
    LOT_GAP_SECONDS="0.1",
    WORKER_INTERVAL_SECONDS="0.05",
    JWT_SECRET="test-secret-test-secret-test-secret-0123",
    IP_RATE_LIMIT_SCALE="1000",
)

from pathlib import Path  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import Database  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed import seed  # noqa: E402
from tests.helpers import Player  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServerThread:
    def __init__(self) -> None:
        self.port = _free_port()
        self.server: uvicorn.Server | None = None
        self.thread: threading.Thread | None = None

    @property
    def http(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def ws(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    def start(self) -> None:
        config = uvicorn.Config(create_app(), host="127.0.0.1", port=self.port, log_level="warning", ws_max_size=65536)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 15
        while not self.server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("test server did not start")
            time.sleep(0.05)

    def stop(self) -> None:
        if self.server:
            self.server.should_exit = True
            self.thread.join(timeout=15)

    def restart(self) -> None:
        self.stop()
        self.start()


async def _reset_database() -> None:
    db = Database(TEST_DB_URL, pool_size=2)
    async with db.engine.begin() as conn:
        tables = (await conn.execute(text("SHOW TABLES"))).scalars().all()
        await conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in tables:
            await conn.execute(text(f"DROP TABLE `{table}`"))
        await conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    await db.dispose()


async def _seed() -> None:
    db = Database(TEST_DB_URL, pool_size=2)
    await seed(db)
    await db.dispose()


@pytest.fixture(scope="session")
def server():
    asyncio.run(_reset_database())
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DB_URL
    command.upgrade(cfg, "head")  # the suite always runs against the real migrations
    asyncio.run(_seed())
    srv = ServerThread()
    srv.start()
    yield srv
    srv.stop()


@pytest.fixture
async def db():
    database = Database(TEST_DB_URL, pool_size=10)
    yield database
    await database.dispose()


@pytest.fixture
async def http(server):
    async with httpx.AsyncClient(base_url=server.http, timeout=15) as client:
        yield client


@pytest.fixture
async def make_player(server, http):
    players: list[Player] = []

    async def factory(prefix: str = "p") -> Player:
        p = Player(http, server.ws, f"{prefix}{uuid.uuid4().hex[:8]}")
        await p.register()
        players.append(p)
        return p

    yield factory
    for p in players:
        await p.close()
