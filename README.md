# SquadAuction

A multiplayer IPL auction game. 2 to 8 people join a room with a code, everyone gets 100 crore of
play money, and you bid live against each other for IPL players until every squad has 11. Best
squad at the end wins.

Built with React + TypeScript (Vite, Tailwind), FastAPI, MySQL 8 and WebSockets.

![Live bidding in a four-manager room](docs/demo.gif)

## Screenshots

**The auction.** A bidding war for Pat Cummins. Late bids put the clock back, the feed updates
live, and you only see your own purse.

![Auction screen](docs/auction.png)

<table>
  <tr>
    <td width="50%"><img src="docs/lobby.png" alt="Lobby with four managers ready"><br><b>Lobby.</b> Share the code, everyone readies up, the host starts.</td>
    <td width="50%"><img src="docs/results.png" alt="Final standings"><br><b>Results.</b> Squads are scored on ratings and role balance.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/landing.png" alt="Home page"><br><b>Home.</b> Sign in or create an account.</td>
    <td width="50%" align="center"><img src="docs/mobile.png" alt="Bidding on a phone" width="260"><br><b>Phone.</b> The whole game works on mobile.</td>
  </tr>
</table>

## Running it

With Docker:

```bash
cp .env.example .env     # put a long random string in JWT_SECRET
docker compose up --build
```

Then open http://localhost:8080.

If `SEED_DEMO_USERS=true` you get four accounts to play with: `aarav`, `priya`, `rohan` and `admin`.
The password for all of them is `squad-demo-2027`. To try a game by yourself, sign in as `aarav` in
one browser and `priya` in a private window, create a room with one and join with the other.

### Without Docker for the app

You still need MySQL, so start just the database container:

```bash
docker compose up -d db

cd backend
python -m venv .venv
.venv\Scripts\activate          # or source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed --demo-users
uvicorn app.main:app --reload --port 8000

cd ../frontend
npm install
npm run dev                     # http://localhost:5173
```

Settings come from environment variables, see `backend/app/core/config.py`.

### Playing against a bot

There's a small bot in `backend/scripts/demo_bot.py` that joins a room and bids or passes on
every player. Create a room, then run it with the room code:

```bash
cd backend
python scripts/demo_bot.py KLQ623 --user rohan
```

Add `--api http://localhost:8080/api` if you're using the Docker setup.

## Rules

- Budget is 100 crore. Internally money is stored as integers where 1 unit = 0.25 crore.
- A squad is 11 players with at least 3 batters, 3 bowlers, 1 wicketkeeper and 1 all-rounder.
- Base price is 1, 1.5 or 2 crore depending on the player's rating. Bids go up by 0.25 crore.
- Each player is on the clock for 20 seconds (the host can pick 15 to 45). If someone bids with
  less than 15 seconds left the clock goes back to 15, so a bidding war gives everyone time to
  think. The host can make that 10 or 20 instead. A single player is capped at 5 minutes.
- At most 4 overseas players per squad.
- While you're the highest bidder that amount shows as "on hold" in your purse. If someone
  outbids you it goes straight back. It's only actually spent if you win the player.
- You can only see your own purse. Other managers' money stays hidden until the auction ends
  (bids and sale prices are public, like a real auction).
- You can pass. If nobody except the highest bidder can still bid, the lot closes early.
- Players nobody bought come back once at the end.
- You always have to keep 1 crore for each empty slot, and you can't buy a player if it would make
  the role minimums impossible to fill. The server checks this, not just the UI.

Score is the sum of your players' ratings divided by 11, plus 5 if you met the role minimums. Only
full squads get ranked. Ties go to whoever has more money left.

## Player data

`data/cricketers.json` has 194 IPL players (145 Indian) based on the IPL 2027 retention lists,
including a lot of uncapped domestic players, plus released players who are in the auction pool.
Each room gets a shuffled pool where roughly a third of the players are overseas. The ratings are my own numbers for balancing the
game, they aren't official stats.

To change players or ratings, edit `scripts/build_ipl_catalog.py`, run it, then run
`python -m app.seed`. Players removed from the list are marked inactive instead of deleted
because old games still reference them.

## How bidding stays consistent

The server decides everything, the browser just displays it. Each bid runs in a single MySQL
transaction that locks the room row first, then the lot, then the team (`SELECT ... FOR UPDATE`).
So if two people bid the same amount at the same moment, one of them gets the lock, and the other
then sees the new price and gets rejected. Events go out over the socket only after the
transaction commits.

A background worker closes lots when their time runs out. It reads everything it needs from the
database each time, so if the server restarts in the middle of a lot it just picks up where it
left off. Clients reconnect on their own and get a fresh snapshot.

Each room has a version number that goes up with every change. If a client notices it skipped a
version it asks for a full snapshot again.

One MySQL-specific thing: MySQL doesn't support partial indexes, so to allow only one open lot per
room there's a generated column that holds `room_id` only while the lot is open, with a unique
index on it.

## WebSocket

The browser first calls `POST /rooms/{id}/ws-ticket` and then connects to
`/ws/rooms/{id}?ticket=...`. Tickets work once and expire after 30 seconds.

Client messages: `place_bid`, `pass`, `ready`, `sync`, `ping`.

Server messages: `state_snapshot`, `player_joined`, `room_updated`, `auction_started`,
`new_player`, `bid_updated`, `team_passed`, `player_sold`, `player_unsold`, `auction_completed`,
`bid_ack`, `bid_rejected`.

## Tests

```bash
docker compose up -d db
cd backend
pytest
```

The tests start a real server against a separate `squadauction_test` database and talk to it over
HTTP and WebSockets. They cover things like two equal bids at the same time, bids after the
deadline, the clock extension, reconnecting, and restarting the server mid-lot.

## Notes

- Run only one API process. The worker and the socket connections live in that process.
- For a real deployment put HTTPS in front of nginx, set `ALLOWED_ORIGINS`, use a proper
  `JWT_SECRET` and turn off `SEED_DEMO_USERS`.
- It's play money only, nothing is bought or paid out.
