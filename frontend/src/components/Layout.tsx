import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import clsx from "clsx";
import { api, type PilotSession } from "../api/client";
import {
  AlertTriangle,
  BarChart3,
  FileCheck2,
  History,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/upload", label: "Document Upload", icon: Upload, end: false },
  { to: "/exceptions", label: "Exceptions Queue", icon: AlertTriangle, end: false },
  { to: "/review", label: "Invoice Review", icon: FileCheck2, end: false },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3, end: false },
  { to: "/audit", label: "Audit History", icon: History, end: false },
];

export function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);

  const [session, setSession] = useState<PilotSession | null>(null);
  const [failure, setFailure] = useState("");
  useEffect(() => {
    api.getSession().then(setSession).catch((err) => setFailure(err.message));
  }, []);

  const sidebarContent = (
    <div className="flex h-full flex-col bg-navy-900 text-slate-200">
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-600 text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">
              Invoice Intelligence AI
            </div>
            <div className="text-[11px] text-slate-400">PO Reconciliation Platform</div>
          </div>
        </div>
        <button
          type="button"
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              clsx(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-slate-800 text-white border-l-2 border-teal-400"
                  : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-800 px-4 py-3.5 text-xs text-slate-400">
        <div className="flex items-center gap-2 font-medium text-teal-400">
          <span className="h-2 w-2 rounded-full bg-teal-400" aria-hidden="true" />
          Educational Simulation Mode
        </div>
        <p className="mt-1 leading-relaxed text-[11px] text-slate-400">
          Uses fictional vendors &amp; POs only. No real payments or financial accounts are connected.
        </p>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:fixed lg:inset-y-0 lg:flex lg:flex-col">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-slate-900/60"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 flex w-64 max-w-[80vw] flex-col shadow-xl">
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-2.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            aria-label="Open navigation menu"
          >
            <Menu className="h-4 w-4" />
            <span>Menu</span>
          </button>
          <span className="text-sm font-semibold text-slate-900">Invoice Intelligence AI</span>
          <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Simulation
          </span>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {session?.actor && (
            <div className="mb-3 text-xs font-medium text-slate-600">{session.actor} · {session.role}</div>
          )}
          {session ? <Outlet context={session} /> : (
            <div role="status" className="text-sm text-slate-700">
              {failure || "Opening workspace…"}
              {failure && <button className="ml-3 underline" onClick={() => location.reload()}>Retry connection</button>}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
