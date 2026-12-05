import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { crore, overseasLimit, ROLE_LABEL, ROLES } from "../lib/rules";
import { useRoom } from "../store/room";

export function Lobby({ send }: { send: (m: Record<string, unknown>) => boolean }) {
  const { room, teams, me, notify } = useRoom();
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const navigate = useNavigate();
  if (!room || !me) return null;

  const s = room.settings;
  const isHost = room.host_id === me.user_id;
  const myTeam = teams.find((t) => t.id === me.team_id);
  const waitingOn = teams.filter((t) => !t.is_host && !t.is_ready);
  const canStart = teams.length >= 2 && waitingOn.length === 0;

  async function call(path: string, after?: () => void) {
    setBusy(true);
    try {
      await api(`/rooms/${room!.id}/${path}`, { body: {} });
      after?.();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.4fr_1fr]">
      <section className="panel p-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm text-chalk-dim">Share this code so friends can join</p>
            <button
              className="numerals text-5xl font-black tracking-[0.2em] text-straw sm:text-6xl"
              title="Copy code"
              onClick={() => {
                navigator.clipboard?.writeText(room.code).then(() => {
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1500);
                });
              }}
            >
              {room.code}
            </button>
            <p className="h-5 text-sm text-chalk-dim">{copied ? "Copied" : ""}</p>
          </div>
          <p className="text-chalk-dim">
            <span className="numerals text-3xl text-chalk">{teams.length}</span> of {s.max_players} managers
          </p>
        </div>

        <ul className="mt-4 divide-y divide-line border-y border-line">
          {teams.map((t) => (
            <li key={t.id} className="flex items-center gap-3 py-3">
              <span className={`h-2.5 w-2.5 rounded-full ${t.is_host || t.is_ready ? "bg-seam" : "bg-line"}`} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className={`truncate font-bold ${t.id === me.team_id ? "text-straw" : ""}`}>{t.name}</p>
                <p className="text-sm text-chalk-dim">{t.username}</p>
              </div>
              <span className="text-sm text-chalk-dim">{t.is_host ? "Host" : t.is_ready ? "Ready" : "Not ready"}</span>
            </li>
          ))}
          {Array.from({ length: Math.max(0, s.max_players - teams.length) }).map((_, i) => (
            <li key={`empty-${i}`} className="py-3 text-sm text-chalk-dim/60">
              Open seat
            </li>
          ))}
        </ul>

        <div className="mt-5 flex flex-wrap gap-3">
          {isHost ? (
            <>
              <button className="btn-bid" disabled={busy || !canStart} onClick={() => call("start")}>
                Start the auction
              </button>
              <button className="btn-quiet" disabled={busy} onClick={() => call("cancel")}>
                Cancel room
              </button>
            </>
          ) : (
            <button
              className={myTeam?.is_ready ? "btn-quiet" : "btn-primary"}
              onClick={() => send({ type: "ready", ready: !myTeam?.is_ready })}
            >
              {myTeam?.is_ready ? "I'm not ready" : "I'm ready"}
            </button>
          )}
          <button className="btn-quiet" disabled={busy} onClick={() => call("leave", () => navigate("/play"))}>
            Leave room
          </button>
        </div>
        {isHost && !canStart && (
          <p className="mt-3 text-sm text-chalk-dim">
            {teams.length < 2
              ? "You need at least one more manager to start."
              : `Waiting for ${waitingOn.map((t) => t.name).join(", ")} to get ready.`}
          </p>
        )}
      </section>

      <section className="panel space-y-4 p-5">
        <h2 className="font-board text-3xl font-extrabold">How this room plays</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-chalk-dim">Budget</dt>
          <dd>{crore(s.budget_units)} crore each</dd>
          <dt className="text-chalk-dim">Squad</dt>
          <dd>{s.squad_size} players</dd>
          <dt className="text-chalk-dim">Must include</dt>
          <dd>{ROLES.map((r) => `${s.role_minimums[r]} ${ROLE_LABEL[r].toLowerCase()}${s.role_minimums[r] > 1 ? "s" : ""}`).join(", ")}</dd>
          <dt className="text-chalk-dim">Clock</dt>
          <dd>
            {s.lot_seconds}s per player. A bid with less than {s.extension_seconds}s left puts the clock back to{" "}
            {s.extension_seconds}s, so everyone has time to answer.
          </dd>
          <dt className="text-chalk-dim">Overseas</dt>
          <dd>At most {overseasLimit(s)} per squad</dd>
          <dt className="text-chalk-dim">Raises</dt>
          <dd>At least {crore(s.min_increment_units)} crore over the current bid</dd>
        </dl>
        <p className="text-sm text-chalk-dim">
          Your score is the sum of your players' ratings divided by 11, plus 5 if every role minimum is met. Only full,
          balanced squads can win. Ties go to whoever has more credits left.
        </p>
      </section>
    </div>
  );
}
