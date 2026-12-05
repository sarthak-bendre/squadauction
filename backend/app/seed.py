"""Load the IPL player catalogue and (optionally) local demo accounts.

    python -m app.seed               # sync cricketers with data/cricketers.json
    python -m app.seed --demo-users  # also create demo accounts for local play
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import Database
from app.core.security import hash_password
from app.models import Cricketer, User

CATALOG = Path(os.environ.get("CATALOG_PATH", Path(__file__).resolve().parents[2] / "data" / "cricketers.json"))
DEMO_USERS = [("aarav", False), ("priya", False), ("rohan", False), ("admin", True)]
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "squad-demo-2027")


async def seed(db: Database, *, demo_users: bool = False) -> tuple[int, int]:
    players = json.loads(CATALOG.read_text(encoding="utf-8"))
    added = 0
    async with db.session() as s, s.begin():
        existing = {c.name: c for c in (await s.execute(select(Cricketer))).scalars()}
        for p in players:
            if p["name"] in existing:
                for key, value in p.items():
                    setattr(existing[p["name"]], key, value)
                existing[p["name"]].active = True
            else:
                s.add(Cricketer(**p, active=True))
                added += 1
        # players dropped from the file are deactivated (old lots still reference them)
        current = {p["name"] for p in players}
        for name, c in existing.items():
            if name not in current:
                c.active = False
    users = 0
    if demo_users:
        async with db.session() as s, s.begin():
            names = set((await s.execute(select(User.username))).scalars())
            for username, is_admin in DEMO_USERS:
                if username not in names:
                    s.add(User(username=username, email=f"{username}@example.com", password_hash=hash_password(DEMO_PASSWORD), is_admin=is_admin))
                    users += 1
    return added, users


async def _main(demo_users: bool) -> None:
    db = Database(get_settings().database_url, pool_size=2)
    try:
        added, users = await seed(db, demo_users=demo_users)
        print(f"catalogue: {added} new cricketers; demo users created: {users}")
    finally:
        await db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo-users", action="store_true")
    asyncio.run(_main(parser.parse_args().demo_users))
