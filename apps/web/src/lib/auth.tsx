import React, { createContext, useContext, useEffect, useState } from "react";
import { apiRequest } from "./api";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  global_role: string;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  stats: { documents: number; answers: number; unread_alerts: number };
}

interface AuthContextValue {
  token: string | null;
  user: UserProfile | null;
  workspaces: WorkspaceSummary[];
  workspaceId: string | null;
  loading: boolean;
  setWorkspaceId: (id: string) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => void;
  refreshWorkspaces: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("ovt_token"));
  const [user, setUser] = useState<UserProfile | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [workspaceId, setWsIdState] = useState<string | null>(() => localStorage.getItem("ovt_ws"));
  const [loading, setLoading] = useState(true);

  const setWorkspaceId = (id: string) => {
    setWsIdState(id);
    localStorage.setItem("ovt_ws", id);
  };

  const refreshWorkspaces = async (tok = token) => {
    if (!tok) return;
    const data = await apiRequest<{ items: WorkspaceSummary[] }>("/workspaces", {}, tok);
    setWorkspaces(data.items);
    if (!workspaceId || !data.items.some((w) => w.id === workspaceId)) {
      const next = data.items[0]?.id ?? null;
      setWsIdState(next);
      if (next) localStorage.setItem("ovt_ws", next);
    }
  };

  useEffect(() => {
    const boot = async () => {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const me = await apiRequest<UserProfile>("/auth/me", {}, token);
        setUser(me);
        await refreshWorkspaces(token);
      } catch {
        setToken(null);
        setUser(null);
        localStorage.removeItem("ovt_token");
      } finally {
        setLoading(false);
      }
    };
    void boot();
  }, [token]);

  const login = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; default_workspace_id: string }>(
      "/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) }
    );
    localStorage.setItem("ovt_token", res.access_token);
    if (res.default_workspace_id) setWorkspaceId(res.default_workspace_id);
    setToken(res.access_token);
  };

  const register = async (email: string, fullName: string, password: string) => {
    const res = await apiRequest<{ access_token: string; default_workspace_id: string }>(
      "/auth/register",
      { method: "POST", body: JSON.stringify({ email, full_name: fullName, password }) }
    );
    localStorage.setItem("ovt_token", res.access_token);
    if (res.default_workspace_id) setWorkspaceId(res.default_workspace_id);
    setToken(res.access_token);
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setWorkspaces([]);
    setWsIdState(null);
    localStorage.removeItem("ovt_token");
    localStorage.removeItem("ovt_ws");
  };

  return (
    <AuthContext.Provider
      value={{ token, user, workspaces, workspaceId, loading, setWorkspaceId, login, register, logout, refreshWorkspaces }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
