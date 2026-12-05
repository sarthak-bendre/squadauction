import { create } from "zustand";
import type { User } from "../api/types";

const KEY = "squadauction.session";

interface Saved {
  token: string;
  expiresAt: number;
  user: User;
}

function load(): Saved | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const saved = JSON.parse(raw) as Saved;
    return saved.expiresAt > Date.now() ? saved : null;
  } catch {
    return null;
  }
}

interface AuthState {
  token: string | null;
  user: User | null;
  login: (token: string, expiresIn: number, user: User) => void;
  logout: () => void;
}

const initial = load();

export const useAuth = create<AuthState>((set) => ({
  token: initial?.token ?? null,
  user: initial?.user ?? null,
  login: (token, expiresIn, user) => {
    try {
      localStorage.setItem(KEY, JSON.stringify({ token, user, expiresAt: Date.now() + expiresIn * 1000 }));
    } catch {
      /* private mode: session lasts until reload */
    }
    set({ token, user });
  },
  logout: () => {
    try {
      localStorage.removeItem(KEY);
    } catch {
      /* ignore */
    }
    set({ token: null, user: null });
  },
}));
