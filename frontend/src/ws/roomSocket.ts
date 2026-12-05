import { api, ApiError } from "../api/client";
import { useRoom, type ServerMessage } from "../store/room";

const FATAL_CODES: Record<number, string> = {
  4403: "You are not a member of this room.",
  4429: "This account has too many open tabs for this room. Close one and reload.",
};

// gets a new ticket on every reconnect (tickets are single use)
export class RoomSocket {
  private ws: WebSocket | null = null;
  private attempt = 0;
  private stopped = false;
  private retryTimer: number | undefined;
  private pingTimer: number | undefined;

  constructor(private roomId: number) {}

  start(): void {
    void this.open();
  }

  stop(): void {
    this.stopped = true;
    window.clearTimeout(this.retryTimer);
    window.clearInterval(this.pingTimer);
    this.ws?.close(1000);
    this.ws = null;
  }

  send(message: Record<string, unknown>): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false;
    this.ws.send(JSON.stringify(message));
    return true;
  }

  private async open(): Promise<void> {
    if (this.stopped) return;
    const store = useRoom.getState();
    store.setConnection(this.attempt === 0 ? "connecting" : "reconnecting");
    let ticket: string;
    try {
      ticket = (await api<{ ticket: string }>(`/rooms/${this.roomId}/ws-ticket`, { body: {} })).ticket;
    } catch (err) {
      if (err instanceof ApiError && (err.status === 403 || err.status === 404 || err.status === 401)) {
        store.setFatal(err.message);
        store.setConnection("closed");
        return;
      }
      this.scheduleRetry();
      return;
    }
    if (this.stopped) return;

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/rooms/${this.roomId}?ticket=${encodeURIComponent(ticket)}`);
    this.ws = ws;

    ws.onopen = () => {
      this.attempt = 0;
      useRoom.getState().setConnection("open");
      this.ping();
      window.clearInterval(this.pingTimer);
      this.pingTimer = window.setInterval(() => this.ping(), 15000);
    };
    ws.onmessage = (ev) => {
      let msg: ServerMessage;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === "pong" && typeof msg.client_time === "number") {
        const now = performance.now();
        const rtt = now - msg.client_time;
        if (rtt < 2000) {
          const serverAtReceipt = Date.parse(msg.server_time) + rtt / 2;
          useRoom.getState().setOffset(serverAtReceipt - Date.now());
        }
      }
      if (useRoom.getState().apply(msg)) this.send({ type: "sync" });
    };
    ws.onclose = (ev) => {
      window.clearInterval(this.pingTimer);
      if (this.ws !== ws) return;
      this.ws = null;
      if (this.stopped) return;
      const fatal = FATAL_CODES[ev.code];
      if (fatal) {
        useRoom.getState().setFatal(fatal);
        useRoom.getState().setConnection("closed");
        return;
      }
      this.scheduleRetry();
    };
  }

  private ping(): void {
    this.send({ type: "ping", client_time: performance.now() });
  }

  private scheduleRetry(): void {
    if (this.stopped) return;
    useRoom.getState().setConnection("reconnecting");
    const delay = Math.min(10000, 500 * 2 ** this.attempt) * (0.7 + Math.random() * 0.6);
    this.attempt += 1;
    this.retryTimer = window.setTimeout(() => void this.open(), delay);
  }
}
