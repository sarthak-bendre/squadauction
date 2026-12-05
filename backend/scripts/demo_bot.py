"""Simple bot opponent so you can test an auction on your own.

    python scripts/demo_bot.py CRK482 --user rohan                                  # local dev API on :8000
    python scripts/demo_bot.py CRK482 --user rohan --api http://localhost:8080/api  # Docker Compose stack
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import uuid
from collections import Counter
from pathlib import Path

import httpx
import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.auction import rules  # noqa: E402


class Bot:
    def __init__(self, api: str, aggression: float) -> None:
        self.api = api.rstrip("/")
        self.aggression = aggression
        self.teams: dict[int, dict] = {}
        self.settings: dict = {}
        self.me: int | None = None
        self.lot: dict | None = None

    def counts(self) -> Counter:
        return Counter(e["cricketer"]["role"] for e in self.teams[self.me]["squad"])

    def cap(self) -> int:
        team = self.teams[self.me]
        return rules.max_affordable_bid(team["budget_units"], len(team["squad"]), self.settings["squad_size"], self.settings["reserve_price_units"])

    def wants(self, lot: dict) -> bool:
        c = lot["cricketer"]
        if c["overseas"] and sum(e["cricketer"]["overseas"] for e in self.teams[self.me]["squad"]) >= rules.overseas_limit(self.settings):
            return False
        return rules.can_add_role(self.counts(), c["role"], self.settings["squad_size"], self.settings["role_minimums"])

    def price_limit(self, lot: dict) -> int:
        c = lot["cricketer"]
        value = c["base_price_units"] + max(0, c["rating"] - 60) // 3
        return min(self.cap(), int(value * (0.8 + self.aggression * random.random())))

    async def act(self, ws, lot: dict) -> None:
        await asyncio.sleep(random.uniform(1.0, 3.0))
        if self.lot is None or self.lot["id"] != lot["id"] or self.lot["status"] != "OPEN":
            return
        lot = self.lot
        highest = lot["highest_bid"]
        if highest and highest["team_id"] == self.me:
            return
        need = rules.minimum_next_bid(lot["cricketer"]["base_price_units"], highest["amount_units"] if highest else None, self.settings["min_increment_units"])
        if self.wants(lot) and need <= self.price_limit(lot):
            await ws.send(json.dumps({"type": "place_bid", "lot_id": lot["id"], "amount_units": need, "request_id": uuid.uuid4().hex}))
        elif self.me not in lot["passed_team_ids"]:
            await ws.send(json.dumps({"type": "pass", "lot_id": lot["id"]}))

    async def run(self, code: str, username: str, password: str, team: str | None = None) -> None:
        async with httpx.AsyncClient(base_url=self.api, timeout=10) as http:
            tok = (await http.post("/auth/login", json={"username": username, "password": password})).raise_for_status().json()["access_token"]
            headers = {"Authorization": f"Bearer {tok}"}
            join = {"code": code, **({"team_name": team} if team else {})}
            room = (await http.post("/rooms/join", json=join, headers=headers)).raise_for_status().json()
            room_id = room["room_id"]
            ticket = (await http.post(f"/rooms/{room_id}/ws-ticket", headers=headers)).raise_for_status().json()["ticket"]
        # behind nginx the API is under /api but sockets are at /ws
        origin = self.api[: -len("/api")] if self.api.endswith("/api") else self.api
        ws_url = origin.replace("http", "ws", 1) + f"/ws/rooms/{room_id}?ticket={ticket}"
        async with websockets.connect(ws_url, max_queue=None) as ws:
            async for raw in ws:
                msg = json.loads(raw)
                kind = msg["type"]
                if kind == "state_snapshot":
                    self.settings = msg["room"]["settings"]
                    self.me = msg["me"]["team_id"]
                    self.teams = {t["id"]: t for t in msg["teams"]}
                    self.lot = msg["lot"]
                    if msg["room"]["status"] == "LOBBY":
                        await ws.send(json.dumps({"type": "ready", "ready": True}))
                    print(f"[bot] joined room {code} as team {self.me}")
                elif kind in ("player_joined", "room_updated"):
                    self.teams = {t["id"]: t for t in msg["teams"]}
                elif kind == "new_player":
                    self.lot = msg["lot"]
                    asyncio.create_task(self.act(ws, self.lot))
                elif kind == "bid_updated" and self.lot and self.lot["id"] == msg["lot_id"]:
                    self.lot["highest_bid"] = msg["bid"]
                    if msg["bid"]["team_id"] != self.me:
                        asyncio.create_task(self.act(ws, self.lot))
                elif kind == "team_passed" and self.lot and self.lot["id"] == msg["lot_id"]:
                    self.lot["passed_team_ids"].append(msg["team_id"])
                elif kind in ("player_sold", "player_unsold"):
                    if self.lot:
                        self.lot["status"] = "SOLD" if kind == "player_sold" else "UNSOLD"
                    if kind == "player_sold":
                        t = self.teams[msg["team_id"]]
                        if t["budget_units"] is not None:  # only our own purse is visible
                            t["budget_units"] -= msg["price_units"]
                        t["squad"].append(msg["entry"])
                        print(f"[bot] {msg['entry']['cricketer']['name']} -> {t['name']} for {rules.units_to_crore(msg['price_units'])} cr")
                elif kind == "bid_rejected":
                    print(f"[bot] bid rejected: {msg['message']}")
                elif kind == "auction_completed":
                    for r in msg["results"]:
                        print(f"[bot] #{r['rank']} {r['team_name']} {r['score']} pts")
                    return


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("code")
    p.add_argument("--user", default="rohan")
    p.add_argument("--password", default="squad-demo-2027")
    p.add_argument("--team", help="team name to join with")
    p.add_argument("--api", default="http://127.0.0.1:8000")
    p.add_argument("--aggression", type=float, default=0.6)
    a = p.parse_args()
    asyncio.run(Bot(a.api, a.aggression).run(a.code.upper(), a.user, a.password, a.team))


if __name__ == "__main__":
    main()
