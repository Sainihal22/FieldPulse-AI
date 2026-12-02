import {
  Activity,
  BookOpen,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Mic,
  Package,
  Radio,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";
import { cn } from "@/components/ui";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/voice", label: "Live Voice Agent", icon: Mic },
  { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
  { to: "/inventory", label: "Inventory", icon: Package },
  { to: "/work-orders", label: "Work Orders", icon: ClipboardList },
  { to: "/audit", label: "Audit & Telemetry", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const technician = useAuthStore((s) => s.technician);
  const clearSession = useAuthStore((s) => s.clearSession);
  const navigate = useNavigate();

  const handleLogout = async () => {
    try {
      await fieldpulseApi.logout();
    } catch {
      // Clear local session regardless of server logout response
    }
    clearSession();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-slate-100 text-slate-900">
      {/* Left Enterprise Navy Sidebar */}
      <aside className="w-64 shrink-0 bg-gradient-to-b from-[#060d1f] via-[#0b1630] to-[#0f1d3d] text-slate-200 flex flex-col border-r border-slate-800/80">
        <div className="px-5 py-5 border-b border-slate-800/70">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-blue-600/20 border border-blue-400/30 flex items-center justify-center text-blue-400">
              <Radio className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">
                FieldPulse AI
              </h1>
              <p className="text-[11px] text-blue-300/80">
                Enterprise Voice Agent
              </p>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-white/5 hover:text-white",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800/70 bg-slate-950/30">
          <div className="flex items-center gap-2 text-xs text-emerald-300 mb-3">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span>Read-Back Safety Gate Active</span>
          </div>
          {technician && (
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-white truncate">
                  {technician.name}
                </p>
                <p className="text-[11px] text-slate-400 truncate">
                  {technician.technician_id} · {technician.assigned_hub} Hub
                </p>
              </div>
              <button
                onClick={handleLogout}
                title="Logout"
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content Workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-slate-800">
              FieldPulse AI | Enterprise Field Support Console
            </span>
          </div>
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              Role: {technician?.role ?? "guest"}
            </span>
          </div>
        </header>
        <main className="flex-1 p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
