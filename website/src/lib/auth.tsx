import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type User } from "./api";

interface AuthState {
  user: User | null;
  profile: string | null;
  loading: boolean;
  signupOpen: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [signupOpen, setSignupOpen] = useState(true);

  useEffect(() => {
    api<{ user: User | null; profile: string; signup_open?: boolean }>("/auth/session")
      .then((r) => { setUser(r.user); setProfile(r.profile); setSignupOpen(r.signup_open !== false); })
      .catch(() => { /* gateway unreachable: stay signed out */ })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ user: User }>("/auth/login", { body: { email, password } });
    setUser(r.user);
  }, []);
  const signup = useCallback(async (name: string, email: string, password: string) => {
    const r = await api<{ user: User }>("/auth/signup", { body: { name, email, password } });
    setUser(r.user);
  }, []);
  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, profile, loading, signupOpen, login, signup, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
