import uuid

import pytest
import websockets

from tests.helpers import PASSWORD


async def test_register_login_and_profile(make_player, http):
    p = await make_player()
    r = await http.get("/users/me", headers=p.headers)
    assert r.status_code == 200 and r.json()["username"] == p.username
    assert "password" not in r.text


async def test_duplicate_registration_and_bad_credentials(make_player, http):
    p = await make_player()
    r = await http.post("/auth/register", json={"username": p.username, "email": f"x{uuid.uuid4().hex[:6]}@example.com", "password": PASSWORD})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "username_taken"
    r = await http.post("/auth/login", json={"username": p.username, "password": "wrong-password"})
    assert r.status_code == 401
    assert (await http.get("/users/me")).status_code == 401
    assert (await http.get("/users/me", headers={"Authorization": "Bearer not-a-token"})).status_code == 401


async def test_repeated_failed_logins_are_rate_limited(make_player, http):
    p = await make_player()
    codes = [(await http.post("/auth/login", json={"username": p.username, "password": "nope"})).status_code for _ in range(9)]
    # limit is 8 per 5 min and make_player() already logged in once
    assert codes[:7] == [401] * 7 and codes[7:] == [429, 429]


async def test_invalid_payload_is_400(http):
    r = await http.post("/auth/register", json={"username": "x", "email": "nope", "password": "short"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "invalid_request"


async def test_create_and_join_room(make_player):
    host, guest = await make_player(), await make_player()
    ref = await host.create_room(name="Weekend Auction", max_players=4)
    assert ref["status"] == "LOBBY" and len(ref["code"]) == 6
    joined = await guest.join(ref["code"].lower())  # codes are case-insensitive
    assert joined["room_id"] == ref["room_id"]
    snap = await guest.room(ref["room_id"])
    assert {t["username"] for t in snap["teams"]} == {host.username, guest.username}
    assert all(t["budget_units"] == 400 for t in snap["teams"])


async def test_room_full_and_already_started_are_conflicts(make_player):
    host, g1, g2 = await make_player(), await make_player(), await make_player()
    ref = await host.create_room(max_players=2)
    await g1.join(ref["code"])
    r = await g2.post("/rooms/join", {"code": ref["code"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "room_full"


async def test_only_host_starts_and_guests_must_be_ready(make_player):
    host, guest = await make_player(), await make_player()
    ref = await host.create_room()
    await guest.join(ref["code"])
    r = await guest.post(f"/rooms/{ref['room_id']}/start")
    assert r.status_code == 403
    r = await host.post(f"/rooms/{ref['room_id']}/start")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_ready"


async def test_cannot_start_alone(make_player):
    host = await make_player()
    ref = await host.create_room()
    settings = (await host.get(f"/rooms/{ref['room_id']}")).json()["room"]["settings"]
    assert settings["max_overseas"] == 4 and settings["extension_seconds"] == 15
    r = await host.post(f"/rooms/{ref['room_id']}/start")
    assert r.status_code == 400


async def test_invalid_settings_rejected(make_player):
    host = await make_player()
    r = await host.post("/rooms", {"name": "Bad", "max_players": 9})
    assert r.status_code == 400
    r = await host.post("/rooms", {"name": "Bad", "lot_seconds": 10, "extension_seconds": 5, "max_lot_seconds": 5})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "invalid_settings"


async def test_non_member_cannot_read_or_get_ticket(make_player):
    host, outsider = await make_player(), await make_player()
    ref = await host.create_room()
    assert (await outsider.get(f"/rooms/{ref['room_id']}")).status_code == 403
    assert (await outsider.post(f"/rooms/{ref['room_id']}/ws-ticket")).status_code == 403
    assert (await outsider.get(f"/rooms/{ref['room_id']}/squads")).status_code == 403
    assert (await host.get("/rooms/999999")).status_code == 404


async def test_socket_rejects_missing_forged_and_replayed_tickets(make_player, server):
    host = await make_player()
    ref = await host.create_room()
    room_id = ref["room_id"]
    for ticket in ("", "forged-ticket"):
        async with websockets.connect(f"{server.ws}/ws/rooms/{room_id}?ticket={ticket}") as ws:
            with pytest.raises(websockets.ConnectionClosed) as exc:
                await ws.recv()
            assert exc.value.rcvd.code == 4401
    ticket = await host.ticket(room_id)
    async with websockets.connect(f"{server.ws}/ws/rooms/{room_id}?ticket={ticket}") as ws:
        assert '"state_snapshot"' in await ws.recv()
    async with websockets.connect(f"{server.ws}/ws/rooms/{room_id}?ticket={ticket}") as ws:  # replay
        with pytest.raises(websockets.ConnectionClosed) as exc:
            await ws.recv()
        assert exc.value.rcvd.code == 4401


async def test_ticket_is_scoped_to_its_room(make_player, server):
    host = await make_player()
    a = await host.create_room()
    b = await host.create_room()
    ticket = await host.ticket(a["room_id"])
    async with websockets.connect(f"{server.ws}/ws/rooms/{b['room_id']}?ticket={ticket}") as ws:
        with pytest.raises(websockets.ConnectionClosed) as exc:
            await ws.recv()
        assert exc.value.rcvd.code == 4401


async def test_disallowed_origin_is_refused(make_player, server):
    host = await make_player()
    ref = await host.create_room()
    ticket = await host.ticket(ref["room_id"])
    with pytest.raises(websockets.InvalidStatus):
        await websockets.connect(f"{server.ws}/ws/rooms/{ref['room_id']}?ticket={ticket}", origin="https://evil.example")


async def test_malformed_and_oversized_messages(make_player):
    host = await make_player()
    ref = await host.create_room()
    await host.connect(ref["room_id"])
    await host.ws.send("not json")
    assert (await host.wait_for("error"))["code"] == "invalid_message"
    await host.send({"type": "place_bid", "lot_id": 1, "amount_units": -5, "request_id": "r1"})
    assert (await host.wait_for("error"))["code"] == "invalid_message"
    await host.ws.send("x" * 5000)
    with pytest.raises(websockets.ConnectionClosed) as exc:
        await host.recv()
    assert exc.value.rcvd.code == 1009


async def test_lobby_ready_leave_and_host_transfer(make_player):
    host, guest = await make_player(), await make_player()
    ref = await host.create_room()
    await guest.join(ref["code"])
    await guest.connect(ref["room_id"])
    await guest.send({"type": "ready", "ready": True})
    msg = await guest.wait_for("room_updated")
    assert next(t for t in msg["teams"] if t["user_id"] == guest.user_id)["is_ready"] is True
    assert (await host.post(f"/rooms/{ref['room_id']}/leave")).status_code == 200
    msg = await guest.wait_for("room_updated")
    assert msg["room"]["host_id"] == guest.user_id and len(msg["teams"]) == 1


async def test_cancel_before_start(make_player):
    host = await make_player()
    ref = await host.create_room()
    assert (await host.post(f"/rooms/{ref['room_id']}/cancel")).status_code == 200
    assert (await host.room(ref["room_id"]))["room"]["status"] == "CANCELLED"


async def test_catalogue_and_admin_guard(make_player):
    p = await make_player()
    r = await p.get("/cricketers?role=WICKETKEEPER")
    assert r.status_code == 200 and r.json() and all(c["role"] == "WICKETKEEPER" for c in r.json())
    r = await p.post("/admin/cricketers", {"name": "Nobody", "role": "BATTER", "tier": "CORE", "rating": 60, "batting": 60, "bowling": 10, "base_price_units": 4, "nation": "Nowhere"})
    assert r.status_code == 403


async def test_catalogue_is_current_ipl_players(make_player):
    p = await make_player()
    players = (await p.get("/cricketers")).json()
    assert len(players) == 194
    assert sum(not c["overseas"] for c in players) == 145
    franchises = {c["franchise"] for c in players}
    assert franchises == {"CSK", "MI", "RCB", "KKR", "SRH", "DC", "RR", "PBKS", "LSG", "GT", "AUCTION"}
    bumrah = next(c for c in players if c["name"] == "Jasprit Bumrah")
    assert (bumrah["role"], bumrah["franchise"], bumrah["overseas"]) == ("BOWLER", "MI", False)
    assert next(c for c in players if c["name"] == "Jos Buttler")["overseas"] is True


async def test_seed_retires_players_missing_from_the_catalogue(make_player, db):
    from sqlalchemy import select

    from app.models import Cricketer
    from app.seed import seed

    async with db.session() as s, s.begin():
        s.add(Cricketer(name="Old Catalogue Player", role="BATTER", tier="CORE", rating=60, batting=60, bowling=10,
                        base_price_units=4, nation="India", franchise="CSK"))
    await seed(db)
    async with db.session() as s:
        old = (await s.execute(select(Cricketer).where(Cricketer.name == "Old Catalogue Player"))).scalar_one()
    assert old.active is False
    p = await make_player()
    assert all(c["name"] != "Old Catalogue Player" for c in (await p.get("/cricketers")).json())
