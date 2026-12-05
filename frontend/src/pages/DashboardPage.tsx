import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Building2,
  CheckCircle2,
  ClipboardList,
  Clock,
  Layers,
  MapPin,
  Mic,
  Package,
  ShieldAlert,
  TrendingUp,
  Wrench,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";

export function DashboardPage() {
  const { data: summary, isLoading: sumLoading } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: fieldpulseApi.dashboardSummary,
    refetchInterval: 10000,
  });

  const { data: activity } = useQuery({
    queryKey: ["dashboard", "activity"],
    queryFn: fieldpulseApi.dashboardActivity,
    refetchInterval: 10000,
  });

  const topProducts = summary?.top_consumed_products ?? [];
  const cityDemand = summary?.demand_by_city ?? [];
  const topCity = cityDemand[0];

  const kpis = [
    {
      label: "Total Work Orders",
      value: summary?.total_work_orders ?? 0,
      icon: ClipboardList,
      tone: "text-blue-600 bg-blue-50",
      to: "/work-orders",
      hint: "View all work orders",
    },
    {
      label: "Open Work Orders",
      value: summary?.open_work_orders ?? 0,
      icon: Wrench,
      tone: "text-amber-600 bg-amber-50",
      to: "/work-orders?status=active",
      hint: "Filter open & active",
    },
    {
      label: "Completed Work Orders",
      value: summary?.completed_work_orders ?? 0,
      icon: CheckCircle2,
      tone: "text-emerald-600 bg-emerald-50",
      to: "/work-orders?status=completed",
      hint: "Filter completed",
    },
    {
      label: "Pending Confirmations",
      value: summary?.pending_confirmations ?? 0,
      icon: ShieldAlert,
      tone: "text-indigo-600 bg-indigo-50",
      to: "/work-orders?view=pending",
      hint: "Review confirmation queue",
    },
    {
      label: "Available Spare Parts",
      value: summary?.available_spare_parts ?? 0,
      icon: Package,
      tone: "text-slate-700 bg-slate-100",
      to: "/inventory",
      hint: "Browse stock ledger",
    },
    {
      label: "Low-Stock Components",
      value: summary?.low_stock_components ?? 0,
      icon: AlertTriangle,
      tone: "text-rose-600 bg-rose-50",
      to: "/inventory?low_stock=true",
      hint: "Filter low-stock alerts",
    },
    {
      label: "Most Used Product",
      value: summary?.top_used_part ?? "—",
      icon: TrendingUp,
      tone: "text-violet-700 bg-violet-50",
      to: summary?.top_used_part
        ? `/inventory?part=${encodeURIComponent(summary.top_used_part)}`
        : "/inventory",
      hint: `${summary?.top_used_part_units ?? 0} units across WOs`,
    },
    {
      label: "Total Units Deployed",
      value: summary?.total_units_consumed ?? 0,
      icon: Layers,
      tone: "text-sky-700 bg-sky-50",
      to: "/work-orders",
      hint: "View part demand in WOs",
    },
    {
      label: "Onboarded City Hubs",
      value: summary?.active_hubs_count ?? 0,
      icon: MapPin,
      tone: "text-teal-700 bg-teal-50",
      to: "/inventory",
      hint: "Regional warehouse hubs",
    },
    {
      label: "Top Demand City",
      value: topCity?.city ?? "—",
      icon: Building2,
      tone: "text-orange-700 bg-orange-50",
      to: topCity
        ? `/inventory?warehouse=${encodeURIComponent(topCity.hub)}`
        : "/inventory",
      hint: topCity
        ? `${topCity.hub} · ${topCity.work_orders} WOs`
        : "Inspect hub stock",
    },
    {
      label: "Avg AI Response Latency",
      value: `${Math.round(summary?.avg_ai_response_latency_ms ?? 0)} ms`,
      icon: Clock,
      tone: "text-cyan-700 bg-cyan-50",
      to: "/audit",
      hint: "Inspect AI telemetry",
    },
    {
      label: "Voice Session Status",
      value: summary?.voice_session_status ?? "Standby",
      icon: Mic,
      tone: "text-emerald-700 bg-emerald-50",
      to: "/voice",
      hint: "Open voice console",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">
            Operations Dashboard
          </h2>
          <p className="text-sm text-slate-500">
            Live work-order execution, warehouse stock levels, and Gemini Live
            telemetry.
          </p>
        </div>
        <Link to="/voice">
          <Button>
            <Mic className="h-4 w-4" />
            Launch Live Voice Console
          </Button>
        </Link>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.label}
              to={item.to}
              aria-label={`${item.label}: ${item.hint}`}
              className="group block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              <Card className="p-4 flex items-center justify-between transition-all duration-150 hover:border-blue-300 hover:shadow-md group-hover:-translate-y-0.5 cursor-pointer">
                <div>
                  <p className="text-xs font-medium text-slate-500">
                    {item.label}
                  </p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {sumLoading ? "..." : item.value}
                  </p>
                  <p className="text-[11px] text-slate-400 group-hover:text-blue-600 mt-1 inline-flex items-center gap-1 transition-colors">
                    {item.hint}
                    <ArrowUpRight className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                  </p>
                </div>
                <div className={`h-10 w-10 rounded-xl flex items-center justify-center shrink-0 ${item.tone}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-4">
            Regional Warehouse Inventory vs Minimum Stock
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary?.inventory_by_part ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="part_id" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="available" name="Available" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reserved" name="Reserved" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-4">
            End-to-End Interaction Latency (ms)
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={activity?.latency_series ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="audit_id" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="total_latency_ms"
                  name="Total (ms)"
                  stroke="#1d4ed8"
                  fill="#dbeafe"
                />
                <Area
                  type="monotone"
                  dataKey="rag_latency_ms"
                  name="RAG (ms)"
                  stroke="#059669"
                  fill="#d1fae5"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Product Consumption & Regional City Hubs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Most Used Spare Parts (Customer Demand)
              </h3>
              <p className="text-xs text-slate-500">
                Ranked by units deployed across work orders. Click a SKU to inspect stock.
              </p>
            </div>
            <Badge tone="blue">{topProducts.length} SKUs</Badge>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topProducts.slice(0, 8)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="part_id" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="units_used" name="Units Used" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                <Bar dataKey="work_order_count" name="Work Orders" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {topProducts.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {topProducts.slice(0, 6).map((prod) => (
                <Link
                  key={prod.part_id}
                  to={`/inventory?part=${encodeURIComponent(prod.part_id)}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-violet-300 hover:bg-violet-50 hover:text-violet-800 transition-colors"
                >
                  <span className="font-mono font-bold">{prod.part_id}</span>
                  <span className="text-slate-400">·</span>
                  <span>{prod.units_used}u ({prod.work_order_count} WOs)</span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Onboarded Regional City Hubs
              </h3>
              <p className="text-xs text-slate-500">
                Click any city hub to filter spare parts stocked at that location.
              </p>
            </div>
            <Badge tone="emerald">{cityDemand.length} Cities</Badge>
          </div>
          {cityDemand.length === 0 ? (
            <p className="text-xs text-slate-500">No regional hub telemetry yet.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {cityDemand.map((hub) => (
                <Link
                  key={hub.hub}
                  to={`/inventory?warehouse=${encodeURIComponent(hub.hub)}`}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 hover:border-blue-300 hover:bg-blue-50/40 transition-colors block"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">
                      {hub.city}{" "}
                      <span className="font-mono text-slate-500">({hub.hub})</span>
                    </span>
                    {hub.low_stock_parts > 0 ? (
                      <Badge tone="rose">{hub.low_stock_parts} Low</Badge>
                    ) : (
                      <Badge tone="emerald">Healthy</Badge>
                    )}
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-600">
                    <span>{hub.work_orders} WOs · {hub.units_consumed} used</span>
                    <span className="font-mono font-semibold text-blue-700">
                      {hub.available_units} avail
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            Recent Technician Activities
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Audit ID</th>
                  <th className="py-2 pr-3">Technician</th>
                  <th className="py-2 pr-3">Summary</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(activity?.recent_activities ?? []).map((act) => (
                  <tr key={act.id}>
                    <td className="py-2.5 pr-3 font-mono text-slate-700">{act.id}</td>
                    <td className="py-2.5 pr-3">{act.technician_id}</td>
                    <td className="py-2.5 pr-3 max-w-[220px] truncate">{act.summary}</td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        tone={
                          act.status === "CONFIRMED"
                            ? "emerald"
                            : act.status === "REJECTED"
                              ? "rose"
                              : "slate"
                        }
                      >
                        {act.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right font-mono">
                      {Math.round(act.latency_ms)} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            Historical RCA Incident Reference Index
          </h3>
          <div className="space-y-3">
            {(activity?.recent_incidents ?? []).map((inc) => (
              <div
                key={inc.incident_id}
                className="rounded-lg border border-slate-200 bg-slate-50/70 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-blue-700">
                    #{inc.incident_id} · {inc.hardware_model}
                  </span>
                  <Badge tone="blue">{inc.rack_id ?? "Site"}</Badge>
                </div>
                <p className="text-xs text-slate-700 mt-1">{inc.symptom}</p>
                <p className="text-[11px] text-slate-500 mt-1">
                  Resolution ({inc.resolution_time_minutes ?? "-"} mins):{" "}
                  {inc.resolution_steps}
                </p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
