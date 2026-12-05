export type Role = "BATTER" | "BOWLER" | "WICKETKEEPER" | "ALL_ROUNDER";
export type RoomStatus = "LOBBY" | "RUNNING" | "COMPLETED" | "CANCELLED";
export type LotStatus = "PENDING" | "OPEN" | "SOLD" | "UNSOLD";

export interface User {
  id: number;
  username: string;
  email: string;
  is_admin: boolean;
}

export interface Cricketer {
  id: number;
  name: string;
  role: Role;
  tier: "ELITE" | "PRIME" | "CORE";
  rating: number;
  batting: number;
  bowling: number;
  base_price_units: number;
  nation: string;
  franchise: string;
  overseas: boolean;
}

export interface Settings {
  max_players: number;
  budget_units: number;
  squad_size: number;
  lot_seconds: number;
  extension_seconds: number;
  max_lot_seconds: number;
  min_increment_units: number;
  reserve_price_units: number;
  role_minimums: Record<Role, number>;
  max_overseas?: number;
}

export interface Room {
  id: number;
  code: string;
  name: string;
  status: RoomStatus;
  host_id: number;
  settings: Settings;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  next_lot_at: string | null;
}

export interface SquadEntry {
  lot_id: number;
  price_units: number;
  cricketer: Cricketer;
}

export interface Team {
  id: number;
  name: string;
  user_id: number;
  username: string;
  // null for other managers while the auction is running
  budget_units: number | null;
  is_ready: boolean;
  is_host: boolean;
  squad: SquadEntry[];
}

export interface Bid {
  id: number;
  team_id: number;
  amount_units: number;
  created_at: string;
}

export interface Lot {
  id: number;
  sequence: number;
  round: number;
  status: LotStatus;
  cricketer: Cricketer;
  opened_at: string | null;
  deadline: string | null;
  closed_at: string | null;
  highest_bid: Bid | null;
  passed_team_ids: number[];
  bids: Bid[];
}

export interface HistoryItem {
  lot_id: number;
  status: LotStatus;
  round: number;
  cricketer: Cricketer;
  team_id: number | null;
  price_units: number | null;
  closed_at: string | null;
}

export interface ResultRow {
  team_id: number;
  team_name: string;
  user_id: number;
  score: string;
  rating_total: number;
  rank: number | null;
  eligible: boolean;
  budget_units: number;
}

export interface Progress {
  total: number;
  pending: number;
  sold: number;
  unsold: number;
}

export interface Snapshot {
  type: "state_snapshot";
  room_id: number;
  version: number;
  server_time: string;
  room: Room;
  teams: Team[];
  lot: Lot | null;
  history: HistoryItem[];
  progress: Progress;
  results: ResultRow[];
  me: { user_id: number; team_id: number };
}

export interface MatchSummary {
  room_id: number;
  code: string;
  name: string;
  status: RoomStatus;
  created_at: string;
  completed_at: string | null;
  team_name: string;
  is_host: boolean;
  rank: number | null;
  score: string | null;
  eligible: boolean | null;
}
