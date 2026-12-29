import React from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";

const NAV_GROUPS: Array<{ title: string; items: Array<{ to: string; label: string }> }> = [
  {
    title: "Overview",
    items: [
      { to: "/", label: "Dashboard" },
      { to: "/workspaces", label: "Workspaces" },
    ],
  },
  {
    title: "Knowledge Base",
    items: [
      { to: "/documents", label: "Documents" },
      { to: "/documents/upload", label: "Upload Document" },
    ],
  },
  {
    title: "RAG & Answers",
    items: [
      { to: "/ask", label: "Ask AI" },
      { to: "/conversations", label: "Conversations" },
      { to: "/answers", label: "Watched Answers" },
      { to: "/revisions", label: "Revision History" },
    ],
  },
  {
    title: "Defeater Engine",
    items: [
      { to: "/claims", label: "Claim Explorer" },
      { to: "/defeaters", label: "Defeater Explorer" },
      { to: "/alerts", label: "Alert Inbox" },
      { to: "/graph", label: "Dependency Graph" },
    ],
  },
  {
    title: "Research",
    items: [
      { to: "/research/benchmarks", label: "Benchmarks" },
      { to: "/research/experiments", label: "Experiments" },
    ],
  },
  {
    title: "Platform",
    items: [
      { to: "/integrations", label: "Integrations" },
      { to: "/admin/jobs", label: "Background Jobs" },
      { to: "/admin/audit", label: "Audit Logs" },
      { to: "/admin", label: "Administration" },
      { to: "/settings/user", label: "User Settings" },
      { to: "/settings/system", label: "System Settings" },
      { to: "/help", label: "Help & Docs" },
    ],
  },
];

export const Layout: React.FC = () => {
  const { user, workspaces, workspaceId, setWorkspaceId, logout } = useAuth();
  const { dark, toggle } = useTheme();

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 flex-shrink-0 border-r border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900 md:block">
        <div className="mb-4 flex items-center gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-violet-600 font-bold text-white">
            O
          </div>
          <div>
            <div className="text-sm font-bold">Overturn</div>
            <div className="text-xs text-slate-500">Defeater Index v0.1</div>
          </div>
        </div>
        <nav className="space-y-4">
          {NAV_GROUPS.map((g) => (
            <div key={g.title}>
              <div className="mb-1 px-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                {g.title}
              </div>
              {g.items.map((it) => (
                <NavLink
                  key={it.to}
                  to={it.to}
                  end={it.to === "/"}
                  className={({ isActive }) =>
                    `block rounded-lg px-2.5 py-1.5 text-sm font-medium ${
                      isActive
                        ? "bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                        : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                    }`
                  }
                >
                  {it.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-5 py-3 dark:border-slate-800 dark:bg-slate-900">
          <select
            className="input w-auto min-w-[220px]"
            value={workspaceId || ""}
            onChange={(e) => setWorkspaceId(e.target.value)}
            aria-label="Select workspace"
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} ({w.role})
              </option>
            ))}
          </select>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-slate-500">{user?.email}</span>
            <button onClick={toggle} className="btn-secondary">
              {dark ? "Light" : "Dark"}
            </button>
            <button onClick={logout} className="btn-secondary">
              Sign Out
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
