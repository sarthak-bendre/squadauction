import asyncio
import uuid
from collections import Counter
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.auction import engine, rules
from app.auction.errors import GameError
from app.core.timeutil import utcnow
from app.models import Bid, Cricketer, Lot, LotStatus, Role, SquadEntry, Team
from tests.helpers import setup_running_room, team_id_of, wait_open_lot

LONG = {"lot_seconds": 30, "extension_seconds": 5, "max_lot_seconds": 60}


def rid() -> str:
    return uuid.uuid4().hex


async def bid_count(db, lot_id: int) -> int:
    async with db.session() as s:
        return (await s.execute(select(func.count()).select_from(Bid).where(Bid.lot_id == lot_id))).scalar_one()


async def test_simultaneous_equal_bids_accept_exactly_one(make_player, db):
    room_id, players = await setup_running_room(make_player, 4, max_players=4, **LONG)
    lot = await wait_open_lot(players[0], room_id)
    amount = lot["cricketer"]["base_price_units"] + 2

    async def attempt(p):
        try:
            await engine.place_bid(db, room_id, p.user_id, lot["id"], amount, rid())
            return "accepted"
        except GameError as err:
            return err.code

    outcomes = await asyncio.gather(*(attempt(p) for p in players for _ in range(3)))
    assert outcomes.count("accepted") == 1, outcomes
    assert set(outcomes) - {"accepted"} <= {"below_minimum", "already_highest"}
    assert await bid_count(db, lot["id"]) == 1
    snap = await players[0].room(room_id)
    assert snap["lot"]["highest_bid"]["amount_units"] == amount


async def test_websocket_race_converges_on_one_winner(make_player):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    amount = lot["cricketer"]["base_price_units"] + 2
    await asyncio.gather(
        a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": amount, "request_id": "ra"}),
        b.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": amount, "request_id": "rb"}),
    )
    async def collect(p):
        reply, updates = None, []
        while reply is None or not updates:
            m = await p.recv()
            if m["type"] in ("bid_ack", "bid_rejected"):
                reply = m
            elif m["type"] == "bid_updated":
                updates.append(m)
        return reply, updates

    (ra, ua), (rb, ub) = await asyncio.gather(collect(a), collect(b))
    assert sorted(r["type"] for r in (ra, rb)) == ["bid_ack", "bid_rejected"]
    winner = ra if ra["type"] == "bid_ack" else rb
    for updates in (ua, ub):
        assert [(u["version"], u["bid"]["amount_units"]) for u in updates] == [(winner["version"], amount)]


async def test_bid_below_minimum_increment_is_rejected(make_player):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    base = lot["cricketer"]["base_price_units"]
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base - 1, "request_id": rid()})
    rej = await a.wait_for("bid_rejected")
    assert rej["code"] == "below_minimum" and rej["minimum_units"] == base
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base, "request_id": rid()})
    await a.wait_for("bid_ack")
    await b.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base, "request_id": rid()})
    rej = await b.wait_for("bid_rejected")
    assert rej["code"] == "below_minimum" and rej["minimum_units"] == base + 1
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base + 5, "request_id": rid()})
    assert (await a.wait_for("bid_rejected"))["code"] == "already_highest"


async def test_bid_exceeding_budget_is_rejected_without_state_change(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    before = await a.room(room_id)
    # 100 crore budget, 10 more slots to fill at 1 crore minimum: the cap is 90 crore = 360 units.
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": 361, "request_id": rid()})
    rej = await a.wait_for("bid_rejected")
    assert rej["code"] == "insufficient_budget" and rej["maximum_units"] == 360
    after = await a.room(room_id)
    assert after["version"] == before["version"]
    assert [t["budget_units"] for t in after["teams"]] == [t["budget_units"] for t in before["teams"]]
    assert await bid_count(db, lot["id"]) == 0


async def test_bid_after_deadline_is_rejected(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    async with db.session() as s, s.begin():  # the browser may still show time left
        await s.execute(update(Lot).where(Lot.id == lot["id"]).values(deadline=utcnow() - timedelta(milliseconds=1)))
    with pytest.raises(GameError) as err:
        await engine.place_bid(db, room_id, a.user_id, lot["id"], lot["cricketer"]["base_price_units"], rid())
    # Either we beat the worker (deadline check) or it already settled the lot.
    assert err.value.code in ("deadline_passed", "lot_closed")
    assert await bid_count(db, lot["id"]) == 0


async def test_final_seconds_bid_extends_deadline_within_cap(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, lot_seconds=3, extension_seconds=2, max_lot_seconds=4)
    lot = await wait_open_lot(a, room_id)
    base = lot["cricketer"]["base_price_units"]
    await asyncio.sleep(1.4)  # ~1.6s left: inside the 2s extension window
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base, "request_id": rid()})
    first = await a.wait_for("bid_updated")
    assert first["extended"] is True
    await asyncio.sleep(1.2)
    await b.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": base + 1, "request_id": rid()})
    second = await b.wait_for(lambda m: m["type"] == "bid_updated" and m["bid"]["amount_units"] == base + 1)
    async with db.session() as s:
        stored = await s.get(Lot, lot["id"])
    cap = stored.opened_at + timedelta(seconds=4)
    assert stored.deadline <= cap
    assert second["deadline"] == cap.isoformat(timespec="milliseconds") + "Z"  # clamped to the 4s cap
    sold = await a.wait_for("player_sold", timeout=5)
    assert sold["team_id"] == team_id_of(a.snapshot, b.user_id) and sold["price_units"] == base + 1


async def test_repeated_request_id_does_not_duplicate(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    base = lot["cricketer"]["base_price_units"]
    msg = {"type": "place_bid", "lot_id": lot["id"], "amount_units": base, "request_id": "same-id"}
    await a.send(msg)
    first = await a.wait_for("bid_ack")
    await a.send(msg)
    second = await a.wait_for("bid_ack")
    assert second["duplicate"] is True and second["bid_id"] == first["bid_id"]
    await a.send({**msg, "amount_units": base + 3})
    assert (await a.wait_for("bid_rejected"))["code"] == "request_id_reused"
    assert await bid_count(db, lot["id"]) == 1


async def test_repeated_settlement_is_harmless(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    price = lot["cricketer"]["base_price_units"]
    await engine.place_bid(db, room_id, a.user_id, lot["id"], price, rid())
    async with db.session() as s, s.begin():
        await s.execute(update(Lot).where(Lot.id == lot["id"]).values(deadline=utcnow()))
    # several settles at once, plus the worker
    await asyncio.gather(*(engine.settle_lot(db, room_id, lot["id"]) for _ in range(5)))
    await asyncio.sleep(0.3)
    async with db.session() as s:
        entries = (await s.execute(select(SquadEntry).where(SquadEntry.lot_id == lot["id"]))).scalars().all()
        team = (await s.execute(select(Team).where(Team.room_id == room_id, Team.user_id == a.user_id))).scalar_one()
    assert len(entries) == 1
    assert team.budget_units == 400 - price


async def test_reconnect_restores_authoritative_state(make_player):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    await b.close()
    await a.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": lot["cricketer"]["base_price_units"] + 1, "request_id": rid()})
    await a.wait_for("bid_ack")
    snap = await b.connect(room_id)  # new ticket, new socket
    assert snap["lot"]["id"] == lot["id"]
    assert snap["lot"]["highest_bid"]["team_id"] == team_id_of(snap, a.user_id)
    assert snap["me"]["team_id"] == team_id_of(snap, b.user_id)
    assert snap["version"] >= 1 and snap["server_time"].endswith("Z")


async def test_sync_request_returns_snapshot(make_player):
    room_id, (a, _) = await setup_running_room(make_player, 2, **LONG)
    await a.send({"type": "sync"})
    snap = await a.wait_for("state_snapshot")
    assert snap["room"]["status"] == "RUNNING"
    await a.send({"type": "ping", "client_time": 123.0})
    pong = await a.wait_for("pong")
    assert pong["client_time"] == 123.0


async def test_non_member_actions_denied(make_player, db):
    room_id, (a, _) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    outsider = await make_player("out")
    with pytest.raises(GameError) as err:
        await engine.place_bid(db, room_id, outsider.user_id, lot["id"], 50, rid())
    assert err.value.status == 403


async def test_two_rooms_do_not_leak_events(make_player):
    room1, (a1, b1) = await setup_running_room(make_player, 2, **LONG)
    room2, (a2, b2) = await setup_running_room(make_player, 2, **LONG)
    lot1 = await wait_open_lot(a1, room1)
    await wait_open_lot(a2, room2)
    await a1.send({"type": "place_bid", "lot_id": lot1["id"], "amount_units": lot1["cricketer"]["base_price_units"], "request_id": rid()})
    await b1.wait_for("bid_updated")
    with pytest.raises(TimeoutError):
        await b2.wait_for(lambda m: m.get("room_id") == room1, timeout=0.8)
    await a2.send({"type": "place_bid", "lot_id": lot1["id"], "amount_units": 50, "request_id": rid()})
    assert (await a2.wait_for("bid_rejected"))["code"] == "lot_closed"


async def test_restart_during_open_lot_recovers(make_player, server, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, lot_seconds=2, extension_seconds=1, max_lot_seconds=2)
    lot = await wait_open_lot(a, room_id)
    price = lot["cricketer"]["base_price_units"]
    await engine.place_bid(db, room_id, a.user_id, lot["id"], price, rid())
    await a.close()
    await b.close()
    server.stop()  # the only worker is down while the deadline passes
    await asyncio.sleep(2.2)
    async with db.session() as s:
        assert (await s.get(Lot, lot["id"])).status == "OPEN"  # nothing settled it meanwhile
    server.start()
    for _ in range(60):
        async with db.session() as s:
            if (await s.get(Lot, lot["id"])).status == "SOLD":
                break
        await asyncio.sleep(0.05)
    async with db.session() as s:
        stored = await s.get(Lot, lot["id"])
        entry = (await s.execute(select(SquadEntry).where(SquadEntry.lot_id == lot["id"]))).scalar_one()
    assert stored.status == "SOLD" and entry.price_units == price


async def test_pass_closes_lot_early_and_unsold_when_everyone_passes(make_player):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    for p in (a, b):
        await p.send({"type": "pass", "lot_id": lot["id"]})
    unsold = await a.wait_for("player_unsold", timeout=3)
    assert unsold["lot_id"] == lot["id"]
    nxt = await a.wait_for("new_player", timeout=3)
    assert nxt["lot"]["id"] != lot["id"]


async def test_full_auction_scores_and_history(make_player):
    room_id, players = await setup_running_room(make_player, 2, **LONG)
    snap = players[0].snapshot
    settings = (await players[0].room(room_id))["room"]["settings"]
    team_of = {p.user_id: team_id_of(snap, p.user_id) for p in players}
    roles: dict[int, Counter] = {tid: Counter() for tid in team_of.values()}
    budget = {tid: 400 for tid in team_of.values()}

    def can_bid(tid: int, lot: dict) -> bool:
        c = lot["cricketer"]
        cap = rules.max_affordable_bid(budget[tid], sum(roles[tid].values()), 11, settings["reserve_price_units"])
        return rules.can_add_role(roles[tid], c["role"], 11, settings["role_minimums"]) and cap >= c["base_price_units"]

    completed = None
    lots_seen = 0
    while completed is None:
        msg = await players[0].wait_for(lambda m: m["type"] in ("new_player", "auction_completed"), timeout=10)
        if msg["type"] == "auction_completed":
            completed = msg
            break
        lots_seen += 1
        lot = msg["lot"]
        # whoever has fewer players buys at base, the other passes
        order = sorted(players, key=lambda p: sum(roles[team_of[p.user_id]].values()))
        buyer = next((p for p in order if can_bid(team_of[p.user_id], lot)), None)
        if buyer:
            await buyer.send({"type": "place_bid", "lot_id": lot["id"], "amount_units": lot["cricketer"]["base_price_units"], "request_id": rid()})
            reply = await buyer.wait_for(lambda m: m["type"] in ("bid_ack", "bid_rejected"))
            assert reply["type"] == "bid_ack", reply
        for p in players:
            if p is not buyer:
                await p.send({"type": "pass", "lot_id": lot["id"]})
        result = await players[0].wait_for(lambda m: m["type"] in ("player_sold", "player_unsold"), timeout=5)
        if result["type"] == "player_sold":
            roles[result["team_id"]][result["entry"]["cricketer"]["role"]] += 1
            assert "budget_units" not in result
            budget[result["team_id"]] -= result["price_units"]

    assert all(sum(c.values()) == 11 for c in roles.values()), roles
    results = completed["results"]
    assert all(r["eligible"] for r in results) and {r["rank"] for r in results} <= {1, 2}
    for r in results:
        assert float(r["score"]) == pytest.approx(r["rating_total"] / 11 + 5, abs=0.006)

    rest = await players[1].get(f"/rooms/{room_id}/results")
    assert rest.status_code == 200 and rest.json()["results"] == results
    history = (await players[1].get("/users/me/matches")).json()
    assert history[0]["room_id"] == room_id and history[0]["status"] == "COMPLETED" and history[0]["rank"] is not None
    squads = (await players[1].get(f"/rooms/{room_id}/squads")).json()
    for t in squads["teams"]:
        assert 400 - sum(e["price_units"] for e in t["squad"]) == t["budget_units"]


async def test_overseas_limit_blocks_a_fifth_overseas_player(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    lot = await wait_open_lot(a, room_id)
    team_a = team_id_of(await a.room(room_id), a.user_id)
    async with db.session() as s, s.begin():
        used = set((await s.execute(select(Lot.cricketer_id).where(Lot.room_id == room_id))).scalars())
        bowlers = (
            await s.execute(select(Cricketer).where(Cricketer.overseas.is_(True), Cricketer.role == Role.BOWLER, Cricketer.id.not_in(used)).limit(4))
        ).scalars().all()
        batter = (
            await s.execute(select(Cricketer).where(Cricketer.overseas.is_(True), Cricketer.role == Role.BATTER, Cricketer.id.not_in(used)).limit(1))
        ).scalar_one()
        now = utcnow()
        for i, c in enumerate(bowlers):
            done = Lot(room_id=room_id, cricketer_id=c.id, sequence=1000 + i, round=1, status=LotStatus.SOLD, closed_at=now)
            s.add(done)
            await s.flush()
            s.add(SquadEntry(team_id=team_a, room_id=room_id, cricketer_id=c.id, lot_id=done.id, price_units=4, created_at=now))
        await s.execute(update(Lot).where(Lot.id == lot["id"]).values(cricketer_id=batter.id))

    with pytest.raises(GameError) as err:
        await engine.place_bid(db, room_id, a.user_id, lot["id"], batter.base_price_units, rid())
    assert err.value.code == "overseas_limit"
    await engine.place_bid(db, room_id, b.user_id, lot["id"], batter.base_price_units, rid())


async def test_late_bid_puts_clock_back_to_fifteen_seconds_by_default(make_player, db):
    room_id, (a, b) = await setup_running_room(make_player, 2, lot_seconds=10)
    lot = await wait_open_lot(a, room_id)
    out = await engine.place_bid(db, room_id, a.user_id, lot["id"], lot["cricketer"]["base_price_units"], rid())
    event = out.events[0]
    assert event["extended"] is True
    async with db.session() as s:
        deadline = (await s.get(Lot, lot["id"])).deadline
    assert timedelta(seconds=14) < deadline - utcnow() <= timedelta(seconds=15)


async def test_managers_only_see_their_own_purse_during_the_auction(make_player):
    room_id, (a, b) = await setup_running_room(make_player, 2, **LONG)
    await wait_open_lot(a, room_id)
    for p, other in ((a, b), (b, a)):
        teams = {t["user_id"]: t for t in (await p.room(room_id))["teams"]}
        assert teams[p.user_id]["budget_units"] == 400
        assert teams[other.user_id]["budget_units"] is None
        teams = {t["user_id"]: t for t in (await p.get(f"/rooms/{room_id}/squads")).json()["teams"]}
        assert teams[other.user_id]["budget_units"] is None
    await a.send({"type": "sync"})
    snap = await a.wait_for(lambda m: m["type"] == "state_snapshot")
    assert {t["user_id"]: t["budget_units"] for t in snap["teams"]} == {a.user_id: 400, b.user_id: None}
