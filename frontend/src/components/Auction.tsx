import { useEffect, useMemo, useState } from "react";
import type { Lot, Settings, Team } from "../api/types";
import {
  canAddRole,
  crore,
  franchiseName,
  heldUnits,
  maxBid,
  overseasCount,
  overseasLimit,
  reserveUnits,
  ROLE_LABEL,
  ROLE_SHORT,
  ROLES,
  roleCounts,
} from "../lib/rules";
import { useRoom } from "../store/room";

type Send = (m: Record<string, unknown>) => boolean;

function useRemaining(iso: string | null | undefined): number {
  const offset = useRoom((s) => s.offsetMs);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 100);
    return () => window.clearInterval(t);
  }, []);
  if (!iso) return 0;
  return Math.max(0, Date.parse(iso) - (now + offset));
}

function newRequestId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function Countdown({ lot, settings }: { lot: Lot; settings: Settings }) {
  const remaining = useRemaining(lot.deadline);
  const fraction = Math.min(1, remaining / (Math.max(settings.lot_seconds, settings.extension_seconds) * 1000));
  const urgent = remaining <= 5000;
  const secs = Math.ceil(remaining / 1000);
  return (
    <div>
      <div
        className="h-2.5 overflow-hidden rounded-full bg-board-raised"
        role="progressbar"
        aria-label="Time left"
        aria-valuemin={0}
        aria-valuemax={settings.lot_seconds}
        aria-valuenow={secs}
      >
        <div
          className={`h-full rounded-full transition-[width] duration-100 ease-linear ${urgent ? "bg-leather" : "bg-straw"}`}
          style={{ width: `${fraction * 100}%` }}
        />
      </div>
      <p className="mt-2 text-right text-sm text-chalk-dim">
        {remaining > 0 ? (
          <>
            <span className={`numerals text-2xl ${urgent ? "text-leather" : "text-chalk"}`}>{secs}</span>{" "}
            {secs === 1 ? "second" : "seconds"} left
          </>
        ) : (
          "Closing…"
        )}
      </p>
    </div>
  );
}

function NextLotCountdown({ at }: { at: string | null }) {
  const remaining = useRemaining(at);
  return <>{remaining > 0 ? `Next player in ${Math.ceil(remaining / 1000)}s` : "Next player coming up…"}</>;
}

function Board({ send }: { send: Send }) {
  const { lot, room, teams, me, progress } = useRoom();
  if (!room || !me) return null;
  const s = room.settings;

  if (!lot) {
    return (
      <section className="panel flex min-h-80 flex-col items-center justify-center gap-2 p-6 text-center">
        <p className="font-board text-4xl font-extrabold">The auctioneer is getting ready</p>
        <p className="text-chalk-dim">
          <NextLotCountdown at={room.next_lot_at} />
        </p>
      </section>
    );
  }

  const c = lot.cricketer;
  const highest = lot.highest_bid;
  const leader = teams.find((t) => t.id === highest?.team_id);
  const closed = lot.status !== "OPEN";
  const lotNumber = progress ? progress.sold + progress.unsold + (closed ? 0 : 1) : lot.sequence;

  return (
    <section className="panel relative overflow-hidden p-5 sm:p-6" aria-live="polite">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm text-chalk-dim">
        <span>
          Player {lotNumber}
          {progress ? ` of ${progress.total}` : ""}
          {lot.round > 1 && ", re-offered"}
        </span>
        <span>
          {franchiseName(c.franchise)}, {c.tier.toLowerCase()} tier
        </span>
      </div>
      <h2 className="mt-1 font-board text-5xl font-black leading-none sm:text-6xl">{c.name}</h2>
      <p className="mt-1 text-sm text-chalk-dim">
        {c.nation}
        {c.overseas && <span className="ml-2 rounded border border-straw/60 px-1.5 py-0.5 text-xs text-straw">Overseas</span>}
      </p>
      <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span>
          <span className="text-chalk-dim">Role </span>
          <span className="font-bold">{ROLE_LABEL[c.role]}</span>
        </span>
        <span>
          <span className="text-chalk-dim">Rating </span>
          <span className="numerals text-xl font-bold text-straw">{c.rating}</span>
        </span>
        <span>
          <span className="text-chalk-dim">Batting </span>
          <span className="numerals text-lg">{c.batting}</span>
        </span>
        <span>
          <span className="text-chalk-dim">Bowling </span>
          <span className="numerals text-lg">{c.bowling}</span>
        </span>
        <span>
          <span className="text-chalk-dim">Base </span>
          <span className="numerals text-lg">{crore(c.base_price_units)}</span> cr
        </span>
      </div>

      <div className="mt-6 grid grid-cols-1 items-end gap-4 sm:grid-cols-[1fr_auto]">
        <div style={{ perspective: "600px" }}>
          <p className="text-sm text-chalk-dim">{highest ? "Highest bid" : "Opening bid"}</p>
          <p key={highest?.id ?? "base"} className="numerals flip-in text-[5.5rem] font-black leading-[0.82] sm:text-[9rem]">
            {crore(highest?.amount_units ?? c.base_price_units)}
          </p>
          <p className="mt-1 text-sm">
            crore
            {leader ? (
              <>
                , {closed ? "winning bid by " : ""}
                <span className={`font-bold ${leader.id === me.team_id ? "text-straw" : ""}`}>
                  {leader.id === me.team_id ? (closed ? "you" : "you lead") : leader.name}
                </span>
              </>
            ) : closed ? (
              ", no bids"
            ) : (
              ", no bids yet"
            )}
          </p>
        </div>
        {closed && (
          <div
            className={`w-fit justify-self-start rotate-[-4deg] rounded border-4 px-4 py-2 text-center font-board text-4xl font-black sm:justify-self-end ${
              lot.status === "SOLD" ? "border-leather text-leather" : "border-chalk-dim text-chalk-dim"
            }`}
          >
            {lot.status === "SOLD" ? "Sold" : "Unsold"}
            {lot.status === "SOLD" && leader && <p className="text-base font-bold text-chalk">to {leader.name}</p>}
          </div>
        )}
      </div>

      <div className="mt-6">
        {closed ? (
          <p className="text-right text-sm text-chalk-dim">
            <NextLotCountdown at={room.next_lot_at} />
          </p>
        ) : (
          <Countdown lot={lot} settings={s} />
        )}
      </div>
      {!closed && <BidControls lot={lot} send={send} />}
    </section>
  );
}

function BidControls({ lot, send }: { lot: Lot; send: Send }) {
  const { room, teams, me, pending, setPending, notify } = useRoom();
  const remaining = useRemaining(lot.deadline);
  const [custom, setCustom] = useState("");
  const myTeam = teams.find((t) => t.id === me?.team_id);
  if (!room || !me || !myTeam) return null;
  const s = room.settings;

  const highest = lot.highest_bid;
  const minBid = highest ? highest.amount_units + s.min_increment_units : lot.cricketer.base_price_units;
  const cap = maxBid(myTeam, s);
  const passed = lot.passed_team_ids.includes(myTeam.id);

  let blocked: string | null = null;
  if (remaining <= 0) blocked = "Bidding has closed for this player.";
  else if (passed) blocked = "You passed on this player.";
  else if (highest?.team_id === myTeam.id) blocked = "You hold the highest bid.";
  else if (myTeam.squad.length >= s.squad_size) blocked = "Your squad is full.";
  else if (lot.cricketer.overseas && overseasCount(myTeam) >= overseasLimit(s))
    blocked = `You already have ${overseasLimit(s)} overseas players, the most a squad can have.`;
  else if (!canAddRole(myTeam, lot.cricketer.role, s)) blocked = "Your open slots are needed for required roles.";
  else if (cap < minBid) blocked = "You can't cover this bid and still fill your squad.";

  const quick = [minBid, minBid + 1, minBid + 2, minBid + 4].filter((a, i, arr) => a <= cap && arr.indexOf(a) === i);

  function bid(amount: number) {
    if (pending) return;
    const requestId = newRequestId();
    if (send({ type: "place_bid", lot_id: lot.id, amount_units: amount, request_id: requestId })) {
      setPending({ requestId, amount });
    } else {
      notify("error", "You're offline. Your bid was not sent.");
    }
  }

  function submitCustom() {
    const units = Math.round(Number(custom) * 4);
    if (!Number.isFinite(units) || units <= 0) return notify("error", "Enter an amount in crore, like 3.25.");
    if (units < minBid) return notify("error", `Bid at least ${crore(minBid)} crore.`);
    if (units > cap) return notify("error", `You can bid at most ${crore(cap)} crore and still fill your squad.`);
    bid(units);
    setCustom("");
  }

  return (
    <div className="mt-5 space-y-3 border-t border-line pt-5">
      {blocked ? (
        <p className="text-chalk-dim">{blocked}</p>
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            {quick.map((amount, i) => (
              <button
                key={amount}
                className={i === 0 ? "btn-bid text-lg" : "btn-quiet"}
                disabled={!!pending}
                onClick={() => bid(amount)}
              >
                {i === 0 ? `Bid ${crore(amount)} cr` : `${crore(amount)} cr`}
              </button>
            ))}
          </div>
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              submitCustom();
            }}
          >
            <label className="sr-only" htmlFor="custom-bid">
              Custom bid in crore
            </label>
            <input
              id="custom-bid"
              className="field w-32"
              inputMode="decimal"
              placeholder={crore(minBid)}
              value={custom}
              onChange={(e) => setCustom(e.target.value)}
            />
            <button className="btn-quiet" disabled={!!pending || !custom}>
              Bid this amount
            </button>
            <span className="text-sm text-chalk-dim">Up to {crore(cap)} cr</span>
          </form>
        </>
      )}
      <div className="flex flex-wrap items-center gap-3">
        {!passed && highest?.team_id !== myTeam.id && remaining > 0 && (
          <button className="btn-quiet" onClick={() => send({ type: "pass", lot_id: lot.id })}>
            Pass on this player
          </button>
        )}
        {pending && <span className="text-sm text-straw">Sending your {crore(pending.amount)} cr bid…</span>}
      </div>
    </div>
  );
}

function RoleTally({ team, settings }: { team: Team; settings: Settings }) {
  const counts = roleCounts(team);
  return (
    <span className="flex gap-2 text-xs">
      {ROLES.map((r) => {
        const short = counts[r] < settings.role_minimums[r];
        return (
          <span key={r} className={short ? "text-chalk-dim" : "text-seam"} title={`${ROLE_LABEL[r]}: ${counts[r]} of ${settings.role_minimums[r]} required`}>
            {ROLE_SHORT[r]} {counts[r]}
          </span>
        );
      })}
      <span title={`Overseas players: ${overseasCount(team)} of ${overseasLimit(settings)} allowed`}>OS {overseasCount(team)}</span>
    </span>
  );
}

function TeamsPanel() {
  const { teams, lot, me, room } = useRoom();
  if (!room) return null;
  const s = room.settings;
  return (
    <section className="panel p-4">
      <h3 className="font-board text-2xl font-extrabold">Managers</h3>
      <ul className="mt-2 divide-y divide-line">
        {teams.map((t) => {
          const leading = lot?.status === "OPEN" && lot.highest_bid?.team_id === t.id;
          const passed = lot?.status === "OPEN" && lot.passed_team_ids.includes(t.id);
          const held = heldUnits(t, lot);
          return (
            <li key={t.id} className={`py-2.5 ${leading ? "-mx-2 rounded bg-leather/15 px-2" : ""}`}>
              <div className="flex items-baseline justify-between gap-3">
                <span className={`truncate font-bold ${t.id === me?.team_id ? "text-straw" : ""}`}>
                  {t.name}
                  {t.id === me?.team_id && <span className="font-normal text-chalk-dim"> (you)</span>}
                </span>
                {t.budget_units !== null && (
                  <span className="shrink-0 text-right">
                    <span className="numerals text-xl">{crore(t.budget_units - held)}</span>
                    {held > 0 && <span className="block text-xs text-leather">{crore(held)} on hold</span>}
                  </span>
                )}
              </div>
              <div className="mt-0.5 flex items-center justify-between gap-3 text-sm text-chalk-dim">
                <span>
                  {t.squad.length}/{s.squad_size}
                  {leading && <span className="ml-2 font-bold text-leather">Leading</span>}
                  {passed && <span className="ml-2">Passed</span>}
                </span>
                <RoleTally team={t} settings={s} />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Feed() {
  const { feed, history, teams } = useRoom();
  const teamName = (id: number | null) => teams.find((t) => t.id === id)?.name ?? "";
  const items = feed.length
    ? feed
    : history.map((h) => ({
        key: `h-${h.lot_id}`,
        kind: h.status === "SOLD" ? "sold" : "unsold",
        text: h.status === "SOLD" ? `Sold: ${h.cricketer.name} to ${teamName(h.team_id)} for ${crore(h.price_units ?? 0)} cr` : `Unsold: ${h.cricketer.name}`,
      }));
  const color: Record<string, string> = { bid: "text-chalk", sold: "text-straw", unsold: "text-chalk-dim", pass: "text-chalk-dim", info: "text-chalk-dim", extend: "text-leather" };
  return (
    <section className="panel p-4">
      <h3 className="font-board text-2xl font-extrabold">Live feed</h3>
      {items.length === 0 ? (
        <p className="mt-2 text-sm text-chalk-dim">Bids and results will appear here.</p>
      ) : (
        <ol className="mt-2 max-h-72 space-y-1.5 overflow-y-auto pr-1 text-sm" aria-live="polite">
          {items.map((f) => (
            <li key={f.key} className={color[f.kind]}>
              {f.text}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function MySquad() {
  const { teams, me, room, lot } = useRoom();
  const team = teams.find((t) => t.id === me?.team_id);
  const sorted = useMemo(
    () => (team ? [...team.squad].sort((a, b) => ROLES.indexOf(a.cricketer.role) - ROLES.indexOf(b.cricketer.role) || b.cricketer.rating - a.cricketer.rating) : []),
    [team],
  );
  if (!team || !room) return null;
  const s = room.settings;
  const counts = roleCounts(team);
  const open = s.squad_size - team.squad.length;
  const held = heldUnits(team, lot);
  const overseas = overseasCount(team);

  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h3 className="font-board text-3xl font-extrabold">{team.name}</h3>
          <p className="text-sm text-chalk-dim">
            {team.squad.length} of {s.squad_size} signed
          </p>
        </div>
        <div className="text-right">
          <p className="numerals text-5xl font-black leading-none">{crore((team.budget_units ?? 0) - held)}</p>
          <p className="text-sm text-chalk-dim">crore left{held > 0 && ` if you win ${lot?.cricketer.name}`}</p>
        </div>
      </div>
      {held > 0 && (
        <p className="mt-3 rounded border border-leather/50 bg-leather/10 px-3 py-2 text-sm">
          {crore(held)} cr is on hold while you lead. Get outbid and it goes back into your purse ({crore(team.budget_units ?? 0)} cr).
        </p>
      )}
      {open > 0 && (
        <p className="mt-3 text-sm text-chalk-dim">
          Keep {crore(reserveUnits(team, s))} cr for your {open} open {open === 1 ? "slot" : "slots"}. Your biggest possible bid right
          now is <span className="text-chalk">{crore(Math.max(0, maxBid(team, s)))} cr</span>.
        </p>
      )}
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
        {ROLES.map((r) => {
          const need = s.role_minimums[r];
          const met = counts[r] >= need;
          return (
            <div key={r} className={`rounded border px-3 py-2 ${met ? "border-seam/60" : "border-line"}`}>
              <p className="text-xs text-chalk-dim">{ROLE_LABEL[r]}s</p>
              <p className="numerals text-2xl">
                {counts[r]}
                <span className="text-base text-chalk-dim"> / {need} needed</span>
              </p>
            </div>
          );
        })}
        <div className={`rounded border px-3 py-2 ${overseas >= overseasLimit(s) ? "border-leather/60" : "border-line"}`}>
          <p className="text-xs text-chalk-dim">Overseas</p>
          <p className="numerals text-2xl">
            {overseas}
            <span className="text-base text-chalk-dim"> / {overseasLimit(s)} max</span>
          </p>
        </div>
      </div>
      {sorted.length > 0 ? (
        <ul className="mt-4 divide-y divide-line text-sm">
          {sorted.map((e) => (
            <li key={e.lot_id} className="flex items-center gap-3 py-2">
              <span className="w-10 text-xs text-chalk-dim">{ROLE_SHORT[e.cricketer.role]}</span>
              <span className="flex-1 truncate">
                {e.cricketer.name}
                {e.cricketer.overseas && <span className="text-chalk-dim"> (overseas)</span>}
              </span>
              <span className="numerals w-8 text-right text-lg text-straw">{e.cricketer.rating}</span>
              <span className="numerals w-14 text-right text-lg">{crore(e.price_units)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-sm text-chalk-dim">No players yet. Your first signing will show up here.</p>
      )}
    </section>
  );
}

export function Auction({ send }: { send: Send }) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
      <div className="space-y-6">
        <Board send={send} />
        <MySquad />
      </div>
      <div className="space-y-6">
        <TeamsPanel />
        <Feed />
      </div>
    </div>
  );
}
