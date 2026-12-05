from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable

import httpx
import websockets

PASSWORD = "correct-horse-battery"


class Player:
    def __init__(self, http: httpx.AsyncClient, ws_base: str, username: str) -> None:
        self.http = http
        self.ws_base = ws_base
        self.username = username
        self.token: str | None = None
        self.user_id: int | None = None
        self.ws = None
        self.snapshot: dict | None = None

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    async def register(self) -> None:
        r = await self.http.post(
            "/auth/register", json={"username": self.username, "email": f"{self.username}@example.com", "password": PASSWORD}
        )
        assert r.status_code == 201, r.text
        self.user_id = r.json()["id"]
        r = await self.http.post("/auth/login", json={"username": self.username, "password": PASSWORD})
        assert r.status_code == 200, r.text
        self.token = r.json()["access_token"]

    async def post(self, path: str, body: dict | None = None) -> httpx.Response:
        return await self.http.post(path, json=body or {}, headers=self.headers)

    async def get(self, path: str) -> httpx.Response:
        return await self.http.get(path, headers=self.headers)

    async def create_room(self, **settings) -> dict:
        r = await self.post("/rooms", {"name": "Test Auction", "max_players": 4, **settings})
        assert r.status_code == 201, r.text
        return r.json()

    async def join(self, code: str) -> dict:
        r = await self.post("/rooms/join", {"code": code})
        assert r.status_code == 200, r.text
        return r.json()

    async def ticket(self, room_id: int) -> str:
        r = await self.post(f"/rooms/{room_id}/ws-ticket")
        assert r.status_code == 200, r.text
        return r.json()["ticket"]

    async def connect(self, room_id: int) -> dict:
        ticket = await self.ticket(room_id)
        self.ws = await websockets.connect(f"{self.ws_base}/ws/rooms/{room_id}?ticket={ticket}", max_queue=None)
        self.snapshot = await self.wait_for("state_snapshot")
        return self.snapshot

    async def send(self, message: dict) -> None:
        await self.ws.send(json.dumps(message))

    async def recv(self, timeout: float = 5) -> dict:
        return json.loads(await asyncio.wait_for(self.ws.recv(), timeout))

    async def wait_for(self, match: str | Callable[[dict], bool], timeout: float = 5) -> dict:
        pred = (lambda m: m.get("type") == match) if isinstance(match, str) else match
        end = time.monotonic() + timeout
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{self.username}: no message matching {match!r}")
            msg = await self.recv(remaining)
            if pred(msg):
                return msg

    async def close(self) -> None:
        if self.ws is not None:
            await self.ws.close()
            self.ws = None

    async def room(self, room_id: int) -> dict:
        r = await self.get(f"/rooms/{room_id}")
        assert r.status_code == 200, r.text
        return r.json()


async def setup_running_room(make_player, players: int = 2, **settings) -> tuple[int, list[Player]]:
    host = await make_player("host")
    ref = await host.create_room(**settings)
    room_id = ref["room_id"]
    guests = [await make_player("guest") for _ in range(players - 1)]
    for g in guests:
        await g.join(ref["code"])
    everyone = [host, *guests]
    for p in everyone:
        await p.connect(room_id)
    for g in guests:
        await g.send({"type": "ready", "ready": True})
        await g.wait_for(lambda m, g=g: m["type"] == "room_updated" and any(t["user_id"] == g.user_id and t["is_ready"] for t in m["teams"]))
    r = await host.post(f"/rooms/{room_id}/start")
    assert r.status_code == 202, r.text
    return room_id, everyone


async def wait_open_lot(player: Player, room_id: int, timeout: float = 5, not_id: int | None = None) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        snap = await player.room(room_id)
        lot = snap["lot"]
        if lot and lot["status"] == "OPEN" and lot["id"] != not_id:
            return lot
        await asyncio.sleep(0.05)
    raise TimeoutError("no open lot")


def team_id_of(snapshot: dict, user_id: int) -> int:
    return next(t["id"] for t in snapshot["teams"] if t["user_id"] == user_id)
