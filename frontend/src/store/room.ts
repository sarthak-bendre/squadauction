import { create } from "zustand";
import type { Bid, HistoryItem, Lot, Progress, ResultRow, Room, Snapshot, SquadEntry, Team } from "../api/types";
import { crore } from "../lib/rules";

export type Connection = "connecting" | "open" | "reconnecting" | "closed";

export interface FeedItem {
  key: string;
  kind: "bid" | "sold" | "unsold" | "pass" | "info" | "extend";
  text: string;
}

export interface Notice {
  key: number;
  tone: "error" | "info";
  text: string;
}

interface RoomState {
  roomId: number | null;
  version: number;
  /** server clock minus local clock, in ms */
  offsetMs: number;
  room: Room | null;
  teams: Team[];
  lot: Lot | null;
  history: HistoryItem[];
  progress: Progress | null;
  results: ResultRow[];
  me: { user_id: number; team_id: number } | null;
  connection: Connection;
  feed: FeedItem[];
  pending: { requestId: string; amount: number } | null;
  notice: Notice | null;
  /** set when the socket reported a fatal condition (e.g. not a member) */
  fatal: string | null;

  reset: (roomId: number) => void;
  setConnection: (c: Connection) => void;
  setOffset: (ms: number) => void;
  setPending: (p: RoomState["pending"]) => void;
  notify: (tone: Notice["tone"], text: string) => void;
  setFatal: (text: string) => void;
  // returns true when we need to ask for a new snapshot
  apply: (msg: ServerMessage) => boolean;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type ServerMessage = { type: string; version?: number; [k: string]: any };

const MAX_FEED = 40;
let noticeKey = 0;

export const useRoom = create<RoomState>((set, get) => ({
  roomId: null,
  version: -1,
  offsetMs: 0,
  room: null,
  teams: [],
  lot: null,
  history: [],
  progress: null,
  results: [],
  me: null,
  connection: "connecting",
  feed: [],
  pending: null,
  notice: null,
  fatal: null,

  reset: (roomId) =>
    set({
      roomId,
      version: -1,
      room: null,
      teams: [],
      lot: null,
      history: [],
      progress: null,
      results: [],
      me: null,
      connection: "connecting",
      feed: [],
      pending: null,
      notice: null,
      fatal: null,
    }),
  setConnection: (connection) => set({ connection }),
  setOffset: (offsetMs) => set({ offsetMs }),
  setPending: (pending) => set({ pending }),
  notify: (tone, text) => set({ notice: { key: ++noticeKey, tone, text } }),
  setFatal: (fatal) => set({ fatal }),

  apply: (msg) => {
    const s = get();
    switch (msg.type) {
      case "state_snapshot": {
        const snap = msg as unknown as Snapshot;
        set({
          version: snap.version,
          offsetMs: Date.parse(snap.server_time) - Date.now(),
          room: snap.room,
          teams: snap.teams,
          lot: snap.lot,
          history: snap.history,
          progress: snap.progress,
          results: snap.results,
          me: snap.me,
          pending: null,
        });
        return false;
      }
      case "bid_ack":
        if (s.pending?.requestId === msg.request_id) set({ pending: null });
        return false;
      case "bid_rejected":
        if (s.pending?.requestId === msg.request_id) set({ pending: null });
        get().notify("error", msg.message);
        return false;
      case "error":
        get().notify("error", msg.message);
        return false;
      case "pong":
        return false;
    }

    // room events must arrive in version order, otherwise resync
    if (typeof msg.version !== "number") return false;
    if (msg.version <= s.version) return false;
    if (msg.version !== s.version + 1) return true;

    const lot = s.lot && s.lot.id === msg.lot_id ? s.lot : null;
    const teamName = (id: number | null | undefined) => s.teams.find((t) => t.id === id)?.name ?? "A team";
    const feed = (item: FeedItem) => [item, ...s.feed].slice(0, MAX_FEED);
    const patch: Partial<RoomState> = { version: msg.version };

    switch (msg.type) {
      case "player_joined":
      case "room_updated":
        patch.room = msg.room;
        patch.teams = msg.teams;
        break;
      case "auction_started":
        if (s.room) patch.room = { ...s.room, status: "RUNNING", next_lot_at: msg.next_lot_at };
        patch.progress = { total: msg.total_lots, pending: msg.total_lots, sold: 0, unsold: 0 };
        // from here on other managers' purses are private
        patch.teams = s.teams.map((t) => (t.id === s.me?.team_id ? t : { ...t, budget_units: null }));
        patch.feed = feed({ key: `start-${msg.version}`, kind: "info", text: `Auction started with ${msg.total_lots} players` });
        break;
      case "new_player": {
        const lot = msg.lot as Lot;
        patch.lot = lot;
        if (s.room) patch.room = { ...s.room, next_lot_at: null };
        patch.feed = feed({
          key: `lot-${lot.id}`,
          kind: "info",
          text: `${lot.cricketer.name} is up, base ${crore(lot.cricketer.base_price_units)} cr${lot.round > 1 ? " (re-offered)" : ""}`,
        });
        break;
      }
      case "bid_updated": {
        const bid = msg.bid as Bid;
        if (lot) patch.lot = { ...lot, highest_bid: bid, deadline: msg.deadline, bids: [bid, ...lot.bids].slice(0, 25) };
        const items: FeedItem[] = [
          { key: `bid-${bid.id}`, kind: "bid", text: `${teamName(bid.team_id)} bids ${crore(bid.amount_units)} cr` },
        ];
        if (msg.extended) items.unshift({ key: `ext-${bid.id}`, kind: "extend", text: `Late bid: clock back to ${s.room?.settings.extension_seconds ?? 15}s` });
        patch.feed = [...items, ...s.feed].slice(0, MAX_FEED);
        break;
      }
      case "team_passed":
        if (lot) patch.lot = { ...lot, deadline: msg.deadline, passed_team_ids: [...lot.passed_team_ids, msg.team_id] };
        patch.feed = feed({ key: `pass-${msg.lot_id}-${msg.team_id}`, kind: "pass", text: `${teamName(msg.team_id)} passes` });
        break;
      case "player_sold": {
        const entry = msg.entry as SquadEntry;
        patch.teams = s.teams.map((t) =>
          t.id === msg.team_id
            ? { ...t, budget_units: t.budget_units === null ? null : t.budget_units - msg.price_units, squad: [...t.squad, entry] }
            : t,
        );
        if (lot) patch.lot = { ...lot, status: "SOLD" };
        if (s.room) patch.room = { ...s.room, next_lot_at: msg.next_lot_at };
        patch.history = [
          { lot_id: msg.lot_id, status: "SOLD" as const, round: s.lot?.round ?? 1, cricketer: entry.cricketer, team_id: msg.team_id, price_units: msg.price_units, closed_at: null },
          ...s.history,
        ].slice(0, 15);
        if (s.progress) patch.progress = { ...s.progress, sold: s.progress.sold + 1, pending: Math.max(0, s.progress.pending - 1) };
        patch.feed = feed({
          key: `sold-${msg.lot_id}`,
          kind: "sold",
          text: `Sold: ${entry.cricketer.name} to ${teamName(msg.team_id)} for ${crore(msg.price_units)} cr`,
        });
        break;
      }
      case "player_unsold":
        if (lot) patch.lot = { ...lot, status: "UNSOLD" };
        if (s.room) patch.room = { ...s.room, next_lot_at: msg.next_lot_at };
        patch.history = [
          { lot_id: msg.lot_id, status: "UNSOLD" as const, round: s.lot?.round ?? 1, cricketer: msg.cricketer, team_id: null, price_units: null, closed_at: null },
          ...s.history,
        ].slice(0, 15);
        if (s.progress) patch.progress = { ...s.progress, unsold: s.progress.unsold + 1, pending: Math.max(0, s.progress.pending - 1) };
        patch.feed = feed({ key: `unsold-${msg.lot_id}`, kind: "unsold", text: `Unsold: ${msg.cricketer.name}` });
        break;
      case "auction_completed":
        if (s.room) patch.room = { ...s.room, status: "COMPLETED" };
        patch.results = msg.results;
        patch.lot = null;
        patch.feed = feed({ key: "done", kind: "info", text: "Auction complete" });
        break;
      default:
        return true;
    }
    set(patch);
    return false;
  },
}));
