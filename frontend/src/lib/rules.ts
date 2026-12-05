import type { Lot, Role, Settings, Team } from "../api/types";

export const ROLE_LABEL: Record<Role, string> = {
  BATTER: "Batter",
  BOWLER: "Bowler",
  WICKETKEEPER: "Wicketkeeper",
  ALL_ROUNDER: "All-rounder",
};

export const ROLE_SHORT: Record<Role, string> = {
  BATTER: "BAT",
  BOWLER: "BOWL",
  WICKETKEEPER: "WK",
  ALL_ROUNDER: "AR",
};

export const FRANCHISES: Record<string, string> = {
  CSK: "Chennai Super Kings",
  MI: "Mumbai Indians",
  RCB: "Royal Challengers Bengaluru",
  KKR: "Kolkata Knight Riders",
  SRH: "Sunrisers Hyderabad",
  DC: "Delhi Capitals",
  RR: "Rajasthan Royals",
  PBKS: "Punjab Kings",
  LSG: "Lucknow Super Giants",
  GT: "Gujarat Titans",
  AUCTION: "2027 auction pool",
};

export function franchiseName(code: string): string {
  return FRANCHISES[code] ?? code;
}

export const ROLES: Role[] = ["BATTER", "BOWLER", "WICKETKEEPER", "ALL_ROUNDER"];

// 1 unit = 0.25 crore
export function crore(units: number): string {
  return (units / 4).toFixed(2);
}

export function overseasLimit(s: Settings): number {
  return s.max_overseas ?? 4;
}

export function overseasCount(team: Team): number {
  return team.squad.filter((e) => e.cricketer.overseas).length;
}

// the bid a team is leading with right now. It only leaves their purse if they win the player.
export function heldUnits(team: Team, lot: Lot | null): number {
  return lot?.status === "OPEN" && lot.highest_bid?.team_id === team.id ? lot.highest_bid.amount_units : 0;
}

export function roleCounts(team: Team): Record<Role, number> {
  const counts = { BATTER: 0, BOWLER: 0, WICKETKEEPER: 0, ALL_ROUNDER: 0 } as Record<Role, number>;
  for (const e of team.squad) counts[e.cricketer.role] += 1;
  return counts;
}

export function rolesStillNeeded(counts: Record<Role, number>, s: Settings): number {
  return ROLES.reduce((n, r) => n + Math.max(0, (s.role_minimums[r] ?? 0) - counts[r]), 0);
}

// same check as can_add_role on the server
export function canAddRole(team: Team, role: Role, s: Settings): boolean {
  const size = team.squad.length;
  if (size >= s.squad_size) return false;
  const after = { ...roleCounts(team) };
  after[role] += 1;
  return rolesStillNeeded(after, s) <= s.squad_size - (size + 1);
}

export function maxBid(team: Team, s: Settings): number {
  const slotsAfter = Math.max(0, s.squad_size - team.squad.length - 1);
  return (team.budget_units ?? 0) - s.reserve_price_units * slotsAfter;
}

export function reserveUnits(team: Team, s: Settings): number {
  return s.reserve_price_units * Math.max(0, s.squad_size - team.squad.length);
}
