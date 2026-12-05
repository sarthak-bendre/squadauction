import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { User } from "../api/types";
import { Wordmark } from "../components/AppHeader";
import { useAuth } from "../store/auth";

function SampleBoard() {
  const bids = [
    { team: "Kabir XI", amount: "2.00" },
    { team: "Meera's Mavericks", amount: "2.25" },
    { team: "Kabir XI", amount: "2.50" },
  ];
  return (
    <div className="panel relative overflow-hidden p-6 shadow-[0_30px_80px_-30px_rgb(0_0_0/0.7)]" aria-label="Example lot">
      <div className="flex items-baseline justify-between gap-4 text-sm text-chalk-dim">
        <span>Lot 14 of 52</span>
        <span>All-rounder, Kolkata Knight Riders</span>
      </div>
      <p className="mt-2 font-board text-4xl font-extrabold leading-none">Sunil Narine</p>
      <div className="mt-6 flex items-end justify-between gap-6">
        <div>
          <p className="text-sm text-chalk-dim">Highest bid</p>
          <p className="numerals text-7xl font-black leading-[0.85] text-chalk sm:text-9xl">2.50</p>
          <p className="mt-1 text-sm">
            crore, <span className="font-bold text-straw">Kabir XI</span>
          </p>
        </div>
        <ol className="space-y-1 text-right text-sm text-chalk-dim">
          {bids.map((b, i) => (
            <li key={i} className={i === bids.length - 1 ? "text-chalk" : ""}>
              {b.team} <span className="numerals text-lg">{b.amount}</span>
            </li>
          ))}
        </ol>
      </div>
      <div className="mt-6 h-2 rounded-full bg-board-raised">
        <div className="h-2 w-[38%] rounded-full bg-leather" />
      </div>
      <p className="mt-2 text-right text-sm text-chalk-dim">
        <span className="numerals text-lg text-chalk">7</span> seconds left
      </p>
    </div>
  );
}

function AuthForm() {
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const login = useAuth((s) => s.login);
  const navigate = useNavigate();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "register") {
        await api("/auth/register", { body: { username, email, password } });
      }
      const tok = await api<{ access_token: string; expires_in: number }>("/auth/login", { body: { username, password } });
      useAuth.setState({ token: tok.access_token });
      const me = await api<User>("/users/me");
      login(tok.access_token, tok.expires_in, me);
      navigate("/play");
    } catch (err) {
      useAuth.setState({ token: null });
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel space-y-4 p-6" noValidate>
      <div className="flex gap-1 rounded bg-board-raised p-1" role="tablist">
        {(["signin", "register"] as const).map((m) => (
          <button
            key={m}
            type="button"
            role="tab"
            aria-selected={mode === m}
            onClick={() => {
              setMode(m);
              setError(null);
            }}
            className={`flex-1 rounded px-3 py-1.5 text-sm font-bold ${mode === m ? "bg-board text-chalk" : "text-chalk-dim hover:text-chalk"}`}
          >
            {m === "signin" ? "Sign in" : "Create account"}
          </button>
        ))}
      </div>
      <label className="block space-y-1">
        <span className="text-sm text-chalk-dim">{mode === "signin" ? "Username or email" : "Username"}</span>
        <input className="field" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
      </label>
      {mode === "register" && (
        <label className="block space-y-1">
          <span className="text-sm text-chalk-dim">Email</span>
          <input className="field" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
        </label>
      )}
      <label className="block space-y-1">
        <span className="text-sm text-chalk-dim">Password</span>
        <input
          className="field"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete={mode === "signin" ? "current-password" : "new-password"}
          required
        />
        {mode === "register" && <span className="text-xs text-chalk-dim">At least 8 characters.</span>}
      </label>
      {error && (
        <p role="alert" className="rounded border border-leather/60 bg-leather/15 px-3 py-2 text-sm">
          {error}
        </p>
      )}
      <button className="btn-primary w-full" disabled={busy || !username || !password}>
        {busy ? "One moment…" : mode === "signin" ? "Sign in" : "Create account"}
      </button>
    </form>
  );
}

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col px-4 py-6">
      <Wordmark />
      <main className="grid flex-1 grid-cols-1 items-center gap-10 py-10 lg:grid-cols-[1.25fr_1fr]">
        <section className="space-y-8">
          <div className="space-y-4">
            <h1 className="max-w-xl font-board text-5xl font-black leading-[0.95] sm:text-6xl">
              Run a live cricket auction with your friends.
            </h1>
            <p className="max-w-lg text-lg text-chalk-dim">
              Everyone starts with 100 crore in virtual credits. Bid against each other for today's IPL stars, fill
              eleven slots with the right mix of roles, and finish with the strongest squad.
            </p>
          </div>
          <SampleBoard />
        </section>
        <section className="space-y-4">
          <AuthForm />
          <ul className="space-y-2 px-1 text-sm text-chalk-dim">
            <li>2 to 8 players per private room, joined with a six-character code.</li>
            <li>The server keeps the clock and decides every bid, so everyone sees the same result.</li>
            <li>Squads follow the IPL 2027 retention lists. Player ratings are game ratings, not official stats.</li>
            <li>Credits are play money. Nothing is bought, sold or paid out.</li>
          </ul>
        </section>
      </main>
    </div>
  );
}
