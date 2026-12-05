import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { AppHeader } from "../components/AppHeader";
import { Auction } from "../components/Auction";
import { Lobby } from "../components/Lobby";
import { Results } from "../components/Results";
import { useRoom } from "../store/room";
import { RoomSocket } from "../ws/roomSocket";

const CONNECTION_TEXT = {
  connecting: "Connecting…",
  open: "Live",
  reconnecting: "Reconnecting…",
  closed: "Disconnected",
} as const;

function ConnectionBadge() {
  const connection = useRoom((s) => s.connection);
  const color = connection === "open" ? "bg-seam" : connection === "closed" ? "bg-leather" : "bg-straw animate-pulse";
  return (
    <span className="flex items-center gap-2 text-sm text-chalk-dim" role="status">
      <span className={`h-2.5 w-2.5 rounded-full ${color}`} aria-hidden />
      {CONNECTION_TEXT[connection]}
    </span>
  );
}

function Toast() {
  const notice = useRoom((s) => s.notice);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!notice || !ref.current) return;
    const el = ref.current;
    el.hidden = false;
    const t = window.setTimeout(() => (el.hidden = true), 4000);
    return () => window.clearTimeout(t);
  }, [notice]);
  if (!notice) return null;
  return (
    <div
      ref={ref}
      key={notice.key}
      role="alert"
      className={`fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md rounded-md border px-4 py-3 shadow-lg sm:inset-x-auto sm:right-6 ${
        notice.tone === "error" ? "border-leather bg-[#3a1512]" : "border-line bg-board"
      }`}
    >
      {notice.text}
    </div>
  );
}

export function RoomPage() {
  const roomId = Number(useParams().roomId);
  const socketRef = useRef<RoomSocket | null>(null);
  const room = useRoom((s) => s.room);
  const fatal = useRoom((s) => s.fatal);

  useEffect(() => {
    useRoom.getState().reset(roomId);
    const socket = new RoomSocket(roomId);
    socketRef.current = socket;
    socket.start();
    return () => socket.stop();
  }, [roomId]);

  const send = (msg: Record<string, unknown>) => socketRef.current?.send(msg) ?? false;

  return (
    <>
      <AppHeader>
        {room && (
          <div className="flex min-w-0 items-baseline gap-3">
            <span className="truncate font-bold">{room.name}</span>
            <span className="numerals text-lg tracking-widest text-straw">{room.code}</span>
          </div>
        )}
        <ConnectionBadge />
      </AppHeader>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {fatal ? (
          <div className="panel mx-auto max-w-md space-y-3 p-6 text-center">
            <p>{fatal}</p>
            <Link to="/play" className="btn-primary">
              Back to your rooms
            </Link>
          </div>
        ) : !room ? (
          <p className="text-chalk-dim">Loading the room…</p>
        ) : room.status === "LOBBY" ? (
          <Lobby send={send} />
        ) : room.status === "RUNNING" ? (
          <Auction send={send} />
        ) : room.status === "COMPLETED" ? (
          <Results />
        ) : (
          <div className="panel mx-auto max-w-md space-y-3 p-6 text-center">
            <p>The host cancelled this room before the auction started.</p>
            <Link to="/play" className="btn-primary">
              Back to your rooms
            </Link>
          </div>
        )}
      </main>
      <Toast />
    </>
  );
}
