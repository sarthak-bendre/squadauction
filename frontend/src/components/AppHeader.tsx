import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../store/auth";

export function Wordmark() {
  return (
    <Link to="/" className="flex items-center gap-2 font-board text-2xl font-black tracking-wide">
      <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden>
        <circle cx="16" cy="16" r="14" fill="var(--color-leather)" />
        <path d="M9 4.5c3.5 7 3.5 16 0 23M23 4.5c-3.5 7-3.5 16 0 23" fill="none" stroke="var(--color-chalk)" strokeWidth="1.4" strokeDasharray="2 2" />
      </svg>
      SquadAuction
    </Link>
  );
}

export function AppHeader({ children }: { children?: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <header className="border-b border-line bg-board/70 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Wordmark />
        <div className="flex min-w-0 flex-1 items-center gap-4">{children}</div>
        {user && (
          <div className="flex items-center gap-3 text-sm text-chalk-dim">
            <span>
              Signed in as <span className="font-bold text-chalk">{user.username}</span>
            </span>
            <button
              className="underline decoration-line underline-offset-4 hover:text-chalk"
              onClick={() => {
                logout();
                navigate("/");
              }}
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
