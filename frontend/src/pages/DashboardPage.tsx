import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Clock,
  Mic,
  Package,
  ShieldAlert,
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

  const kpis = [
    {
      label: "Total Work Orders",
      value: summary?.total_work_orders ?? 0,
      icon: ClipboardList,
      tone: "text-blue-600 bg-blue-50",
    },
    {
      label: "Open Work Orders",
      value: summary?.open_work_orders ?? 0,
      icon: Wrench,
      tone: "text-amber-600 bg-amber-50",
    },
    {
      label: "Completed Work Orders",
      value: summary?.completed_work_orders ?? 0,
      icon: CheckCircle2,
      tone: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Pending Confirmations",
      value: summary?.pending_confirmations ?? 0,
      icon: ShieldAlert,
      tone: "text-indigo-600 bg-indigo-50",
    },
    {
      label: "Available Spare Parts",
      value: summary?.available_spare_parts ?? 0,
      icon: Package,
      tone: "text-slate-700 bg-slate-100",
    },
    {
      label: "Low-Stock Components",
      value: summary?.low_stock_components ?? 0,
      icon: AlertTriangle,
      tone: "text-rose-600 bg-rose-50",
    },
    {
      label: "Avg AI Response Latency",
      value: `${Math.round(summary?.avg_ai_response_latency_ms ?? 0)} ms`,
      icon: Clock,
      tone: "text-cyan-700 bg-cyan-50",
    },
    {
      label: "Voice Session Status",
      value: summary?.voice_session_status ?? "Standby",
      icon: Mic,
      tone: "text-emerald-700 bg-emerald-50",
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
            <Card key={item.label} className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs font-medium text-slate-500">
                  {item.label}
                </p>
                <p className="text-2xl font-bold text-slate-900 mt-1">
                  {sumLoading ? "..." : item.value}
                </p>
              </div>
              <div className={`h-10 w-10 rounded-xl flex items-center justify-center ${item.tone}`}>
                <Icon className="h-5 w-5" />
              </div>
            </Card>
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
