import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { ResultRow, Team } from "../api/types";
import { crore, ROLE_SHORT, ROLES, roleCounts } from "../lib/rules";
import { useRoom } from "../store/room";

interface ResultsResponse {
  practice: boolean;
  results: ResultRow[];
  teams: Team[];
}

export function Results() {
  const { room, me, results: liveResults, teams: liveTeams } = useRoom();
  const [data, setData] = useState<ResultsResponse | null>(null);
  const [open, setOpen] = useState<number | null>(me?.team_id ?? null);

  useEffect(() => {
    if (room) api<ResultsResponse>(`/rooms/${room.id}/results`).then(setData).catch(() => undefined);
  }, [room]);

  if (!room) return null;
  const results = data?.results ?? liveResults;
  const teams = data?.teams ?? liveTeams;
  const practice = data?.practice ?? !results.some((r) => r.eligible);
  const s = room.settings;
  const winner = results.find((r) => r.rank === 1);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <section className="panel p-6">
        {practice ? (
          <>
            <h2 className="font-board text-5xl font-black leading-none">No complete squads</h2>
            <p className="mt-2 text-chalk-dim">
              Nobody filled all {s.squad_size} slots with the required roles, so this auction counts as a practice round. Scores are shown
              for reference.
            </p>
          </>
        ) : (
          <>
            <p className="text-sm text-chalk-dim">Winner</p>
            <h2 className="font-board text-5xl font-black leading-none break-words text-straw sm:text-6xl">{winner?.team_name}</h2>
            <p className="mt-2">
              <span className="numerals text-3xl">{winner?.score}</span> points
            </p>
          </>
        )}
      </section>

      <section className="panel overflow-hidden">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Final standings</caption>
          <thead className="border-b border-line text-chalk-dim">
            <tr>
              <th className="px-4 py-3 font-normal">Rank</th>
              <th className="px-4 py-3 font-normal">Team</th>
              <th className="px-4 py-3 text-right font-normal">Points</th>
              <th className="hidden px-4 py-3 text-right font-normal sm:table-cell">Rating total</th>
              <th className="hidden px-4 py-3 text-right font-normal sm:table-cell">Spent</th>
              <th className="px-4 py-3 text-right font-normal">Left</th>
            </tr>
          </thead>
          <tbody>
            {results.map((r) => {
              const team = teams.find((t) => t.id === r.team_id);
              const isOpen = open === r.team_id;
              return (
                <ResultRows
                  key={r.team_id}
                  r={r}
                  team={team}
                  mine={r.team_id === me?.team_id}
                  open={isOpen}
                  budget={s.budget_units}
                  toggle={() => setOpen(isOpen ? null : r.team_id)}
                />
              );
            })}
          </tbody>
        </table>
      </section>
      <p className="text-center">
        <Link to="/play" className="btn-primary">
          Back to your rooms
        </Link>
      </p>
    </div>
  );
}

function ResultRows({ r, team, mine, open, budget, toggle }: { r: ResultRow; team?: Team; mine: boolean; open: boolean; budget: number; toggle: () => void }) {
  const counts = team ? roleCounts(team) : null;
  return (
    <>
      <tr className="cursor-pointer border-b border-line hover:bg-board-raised" onClick={toggle} aria-expanded={open}>
        <td className="px-4 py-3">
          <span className="numerals text-2xl font-black">{r.rank ?? "–"}</span>
        </td>
        <td className="px-4 py-3">
          <button className={`text-left font-bold ${mine ? "text-straw" : ""}`} onClick={(e) => (e.stopPropagation(), toggle())}>
            {r.team_name}
          </button>
          {!r.eligible && <p className="text-xs text-chalk-dim">Incomplete or unbalanced squad</p>}
        </td>
        <td className="numerals px-4 py-3 text-right text-2xl">{r.score}</td>
        <td className="numerals hidden px-4 py-3 text-right text-lg sm:table-cell">{r.rating_total}</td>
        <td className="numerals hidden px-4 py-3 text-right text-lg sm:table-cell">{crore(budget - r.budget_units)}</td>
        <td className="numerals px-4 py-3 text-right text-lg">{crore(r.budget_units)}</td>
      </tr>
      {open && team && (
        <tr className="border-b border-line bg-board-raised/50">
          <td colSpan={6} className="px-4 py-3">
            <p className="mb-2 text-xs text-chalk-dim">
              {ROLES.map((role) => `${ROLE_SHORT[role]} ${counts![role]}`).join("   ")}
            </p>
            <ul className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
              {team.squad.map((e) => (
                <li key={e.lot_id} className="flex gap-3">
                  <span className="w-10 text-xs text-chalk-dim">{ROLE_SHORT[e.cricketer.role]}</span>
                  <span className="flex-1 truncate">{e.cricketer.name}</span>
                  <span className="numerals text-straw">{e.cricketer.rating}</span>
                  <span className="numerals w-12 text-right">{crore(e.price_units)}</span>
                </li>
              ))}
            </ul>
          </td>
        </tr>
      )}
    </>
  );
}
