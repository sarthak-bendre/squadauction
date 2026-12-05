import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { MatchSummary } from "../api/types";
import { AppHeader } from "../components/AppHeader";

function CreateRoom() {
  const [name, setName] = useState("Weekend Auction");
  const [players, setPlayers] = useState(4);
  const [seconds, setSeconds] = useState(20);
  const [lateBid, setLateBid] = useState(15);
  const [teamName, setTeamName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ref = await api<{ room_id: number }>("/rooms", {
        body: { name, max_players: players, lot_seconds: seconds, extension_seconds: lateBid, ...(teamName.trim() ? { team_name: teamName.trim() } : {}) },
      });
      navigate(`/rooms/${ref.room_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the room.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel space-y-4 p-5">
      <h2 className="font-board text-3xl font-extrabold">Host a room</h2>
      <label className="block space-y-1">
        <span className="text-sm text-chalk-dim">Room name</span>
        <input className="field" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required />
      </label>
      <label className="block space-y-1">
        <span className="text-sm text-chalk-dim">Your team name (optional)</span>
        <input className="field" value={teamName} onChange={(e) => setTeamName(e.target.value)} maxLength={40} placeholder="e.g. Nagpur Nawabs" />
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label className="block space-y-1">
          <span className="text-sm text-chalk-dim">Players</span>
          <select className="field" value={players} onChange={(e) => setPlayers(Number(e.target.value))}>
            {[2, 3, 4, 5, 6, 7, 8].map((n) => (
              <option key={n} value={n}>
                {n} managers
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-sm text-chalk-dim">Clock per player</span>
          <select className="field" value={seconds} onChange={(e) => setSeconds(Number(e.target.value))}>
            {[15, 20, 30, 45].map((n) => (
              <option key={n} value={n}>
                {n} seconds
              </option>
            ))}
          </select>
        </label>
        <label className="col-span-2 block space-y-1">
          <span className="text-sm text-chalk-dim">Clock after a late bid</span>
          <select className="field" value={lateBid} onChange={(e) => setLateBid(Number(e.target.value))}>
            {[10, 15, 20].map((n) => (
              <option key={n} value={n}>
                Back to {n} seconds
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && <p role="alert" className="text-sm text-leather">{error}</p>}
      <button className="btn-primary w-full" disabled={busy || name.trim().length < 2}>
        {busy ? "Creating…" : "Create room"}
      </button>
    </form>
  );
}

function JoinRoom() {
  const [code, setCode] = useState("");
  const [teamName, setTeamName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ref = await api<{ room_id: number }>("/rooms/join", {
        body: { code: code.trim().toUpperCase(), ...(teamName.trim() ? { team_name: teamName.trim() } : {}) },
      });
      navigate(`/rooms/${ref.room_id}`);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 404 ? "No room uses that code. Check it with your host." : err instanceof ApiError ? err.message : "Could not join.",
      );
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel space-y-4 p-5">
      <h2 className="font-board text-3xl font-extrabold">Join with a code</h2>
      <input
        className="field numerals text-center text-4xl font-extrabold tracking-[0.3em] uppercase"
        value={code}
        onChange={(e) => setCode(e.target.value.replace(/[^a-z0-9]/gi, "").slice(0, 6))}
        placeholder="CRK482"
        aria-label="Room code"
        autoCapitalize="characters"
      />
      <label className="block space-y-1">
        <span className="text-sm text-chalk-dim">Your team name (optional)</span>
        <input className="field" value={teamName} onChange={(e) => setTeamName(e.target.value)} maxLength={40} />
      </label>
      {error && <p role="alert" className="text-sm text-leather">{error}</p>}
      <button className="btn-primary w-full" disabled={busy || code.length !== 6}>
        {busy ? "Joining…" : "Join room"}
      </button>
    </form>
  );
}

const STATUS_TEXT = { LOBBY: "In the lobby", RUNNING: "Auction live", COMPLETED: "Finished", CANCELLED: "Cancelled" } as const;

function History() {
  const [matches, setMatches] = useState<MatchSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<MatchSummary[]>("/users/me/matches")
      .then(setMatches)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your matches."));
  }, []);

  return (
    <section className="space-y-3">
      <h2 className="font-board text-3xl font-extrabold">Your matches</h2>
      {error && <p className="text-sm text-leather">{error}</p>}
      {matches === null && !error && <p className="text-chalk-dim">Loading…</p>}
      {matches?.length === 0 && (
        <p className="text-chalk-dim">No matches yet. Host a room or join one with a code from a friend.</p>
      )}
      <ul className="divide-y divide-line overflow-hidden rounded-md border border-line empty:hidden">
        {matches?.map((m) => (
          <li key={m.room_id}>
            <Link to={`/rooms/${m.room_id}`} className="flex items-center gap-4 bg-board px-4 py-3 hover:bg-board-raised">
              <div className="w-14 text-center">
                {m.rank ? (
                  <span className="numerals text-3xl font-black text-straw">#{m.rank}</span>
                ) : (
                  <span className="numerals text-xl text-chalk-dim">{m.code}</span>
                )}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-bold">{m.name}</p>
                <p className="truncate text-sm text-chalk-dim">
                  {m.team_name}, {STATUS_TEXT[m.status].toLowerCase()}
                  {m.score && `, ${m.score} points`}
                  {m.status === "COMPLETED" && m.eligible === false && ", incomplete squad"}
                </p>
              </div>
              <span className="text-sm text-chalk-dim">{new Date(m.created_at).toLocaleDateString()}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Dashboard() {
  return (
    <>
      <AppHeader />
      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 py-8 lg:grid-cols-[1fr_1fr_1.3fr]">
        <CreateRoom />
        <JoinRoom />
        <History />
      </main>
    </>
  );
}
