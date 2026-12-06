import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  BellRing,
  CheckCircle2,
  ClipboardList,
  Clock,
  MapPin,
  Mic,
  Package,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  Wrench,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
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

function formatShortPartTick(value: string): string {
  return value.length > 11 ? `${value.slice(0, 10)}…` : value;
}

export function DashboardPage() {
  const {
    data: summary,
    isLoading: sumLoading,
    isError: sumIsError,
    error: sumError,
    refetch: refetchSummary,
    isFetching: sumFetching,
  } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: fieldpulseApi.dashboardSummary,
    refetchInterval: 10000,
  });

  const {
    data: activity,
    isLoading: actLoading,
    isError: actIsError,
    error: actError,
    refetch: refetchActivity,
    isFetching: actFetching,
  } = useQuery({
    queryKey: ["dashboard", "activity"],
    queryFn: fieldpulseApi.dashboardActivity,
    refetchInterval: 10000,
  });

  const { data: pendingActions = [] } = useQuery({
    queryKey: ["actions", "PENDING"],
    queryFn: () => fieldpulseApi.listPendingActions("PENDING"),
    refetchInterval: 10000,
  });

  const topProducts = summary?.top_consumed_products ?? [];
  const inventoryByPart = summary?.inventory_by_part ?? [];
  const cityDemand = summary?.demand_by_city ?? [];
  const escalations = summary?.escalations ?? [];
  const recentActivities = activity?.recent_activities ?? [];
  const recentIncidents = activity?.recent_incidents ?? [];
  const topCity = cityDemand[0];
  const summaryUnavailable = sumIsError && !summary;

  const inventoryPendingCount = Array.isArray(pendingActions)
    ? pendingActions.filter(
        (act) =>
          act.action_type === "stock_adjustment" || act.action_type === "inventory_entry",
      ).length
    : 0;
  const workOrderPendingCount = Array.isArray(pendingActions)
    ? pendingActions.length - inventoryPendingCount
    : 0;

  let pendingTarget = "/work-orders?view=pending";
  let pendingHint = "Work-order & stock approvals";
  if (inventoryPendingCount > 0 && workOrderPendingCount === 0) {
    pendingTarget = "/inventory";
    pendingHint = `${inventoryPendingCount} stock approval(s) in Inventory`;
  } else if (workOrderPendingCount > 0 && inventoryPendingCount > 0) {
    pendingHint = `${workOrderPendingCount} in Work Orders · ${inventoryPendingCount} in Inventory`;
  } else if (workOrderPendingCount > 0) {
    pendingHint = `${workOrderPendingCount} awaiting confirmation`;
  }

  const kpis = [
    {
      label: "Total Work Orders",
      value: summaryUnavailable ? "—" : (summary?.total_work_orders ?? 0),
      icon: ClipboardList,
      tone: "text-blue-600 bg-blue-50",
      border: "border-t-2 border-t-blue-500",
      to: "/work-orders",
      hint: summaryUnavailable
        ? "Unavailable"
        : `${summary?.total_units_consumed ?? 0} total units requested`,
    },
    {
      label: "Open Work Orders",
      value: summaryUnavailable ? "—" : (summary?.open_work_orders ?? 0),
      icon: Wrench,
      tone: "text-amber-600 bg-amber-50",
      border: "border-t-2 border-t-amber-500",
      to: "/work-orders?status=active",
      hint: "Filter active & open",
    },
    {
      label: "Completed Work Orders",
      value: summaryUnavailable ? "—" : (summary?.completed_work_orders ?? 0),
      icon: CheckCircle2,
      tone: "text-emerald-600 bg-emerald-50",
      border: "border-t-2 border-t-emerald-500",
      to: "/work-orders?status=completed",
      hint: "Resolved tickets",
    },
    {
      label: "Pending Confirmations",
      value: summaryUnavailable ? "—" : (summary?.pending_confirmations ?? 0),
      icon: ShieldAlert,
      tone: "text-indigo-600 bg-indigo-50",
      border: "border-t-2 border-t-indigo-500",
      to: pendingTarget,
      hint: pendingHint,
    },
    {
      label: "Available Spare Parts",
      value: summaryUnavailable ? "—" : (summary?.available_spare_parts ?? 0),
      icon: Package,
      tone: "text-slate-700 bg-slate-100",
      border: "border-t-2 border-t-slate-500",
      to: "/inventory",
      hint: "Browse all hubs",
    },
    {
      label: "Low-Stock Components",
      value: summaryUnavailable ? "—" : (summary?.low_stock_components ?? 0),
      icon: AlertTriangle,
      tone: "text-amber-700 bg-amber-100",
      border: "border-t-2 border-t-amber-500",
      to: "/inventory?low_stock=true",
      hint: "Needs replenishment",
    },
    {
      label: "Most Used Product",
      value: summaryUnavailable ? "—" : (summary?.top_used_part ?? "—"),
      icon: TrendingUp,
      tone: "text-violet-700 bg-violet-50",
      border: "border-t-2 border-t-violet-500",
      to: summary?.top_used_part
        ? `/inventory?part=${encodeURIComponent(summary.top_used_part)}`
        : "/inventory",
      hint: summaryUnavailable
        ? "Unavailable"
        : `${summary?.top_used_part_units ?? 0} units used`,
    },
    {
      label: "SLA Escalations",
      value: summaryUnavailable
        ? "—"
        : (summary?.escalated_work_orders_count ?? escalations.length),
      icon: BellRing,
      tone:
        (summary?.critical_escalations_count ?? 0) > 0
          ? "text-rose-700 bg-rose-50"
          : "text-amber-700 bg-amber-50",
      border:
        (summary?.critical_escalations_count ?? 0) > 0
          ? "border-t-2 border-t-rose-500"
          : "border-t-2 border-t-amber-500",
      to: "/work-orders?status=active",
      hint: summaryUnavailable
        ? "Unavailable"
        : `Review active WOs (${summary?.critical_escalations_count ?? 0} critical)`,
    },
  ];

  return (
    <div className="space-y-5">
      {/* Compact Executive Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-xs">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Operations Dashboard
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Voice-assisted infrastructure diagnostics, knowledge retrieval, and safety-gated
            maintenance operations.
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-teal-600" />
              {summaryUnavailable
                ? "— Regional Hubs"
                : `${summary?.active_hubs_count ?? cityDemand.length} Regional Hubs`}
            </span>
            {topCity && (
              <>
                <span>·</span>
                <span>
                  Top Demand: <strong className="text-slate-700">{topCity.city}</strong> (
                  {topCity.work_orders} WOs)
                </span>
              </>
            )}
            <span>·</span>
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5 text-cyan-600" />
              AI Latency:{" "}
              <strong className="font-mono text-slate-700">
                {summaryUnavailable
                  ? "—"
                  : `${Math.round(summary?.avg_ai_response_latency_ms ?? 0)} ms`}
              </strong>
            </span>
            <Badge
              tone={summary?.voice_session_status === "Active" ? "emerald" : "slate"}
            >
              Voice: {summaryUnavailable ? "Unavailable" : (summary?.voice_session_status ?? "Standby")}
            </Badge>
          </div>
        </div>
        <Link to="/voice">
          <Button>
            <Mic className="h-4 w-4" />
            Launch Live Voice Console
          </Button>
        </Link>
      </div>

      {/* Summary API Error Banner */}
      {sumIsError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
        >
          <div>
            <p className="font-semibold text-rose-900">
              Unable to load live dashboard metrics
            </p>
            <p className="text-rose-700 mt-0.5">
              {sumError instanceof Error ? sumError.message : "Dashboard summary request failed."}
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={sumFetching}
            onClick={() => void refetchSummary()}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${sumFetching ? "animate-spin" : ""}`} />
            {sumFetching ? "Retrying..." : "Retry"}
          </Button>
        </div>
      )}

      {/* Stage SLA Escalation & Admin Alert Panel */}
      {escalations.length > 0 && (
        <Card className="p-4 border-amber-300 bg-amber-50/60 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BellRing className="h-4 w-4 text-rose-600" />
              <h3 className="text-sm font-bold text-slate-900">
                Admin Escalations &amp; Stage SLA Alerts ({escalations.length})
              </h3>
              {escalations.length > 6 && (
                <Badge tone="amber">Showing 6 of {escalations.length}</Badge>
              )}
            </div>
            <Link
              to="/work-orders?status=active"
              className="text-xs font-semibold text-blue-700 hover:underline inline-flex items-center gap-1"
            >
              Review Active Work Orders
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {escalations.slice(0, 6).map((esc) => {
              const targetStatus =
                esc.status === "open" || esc.status === "in_progress" ? esc.status : "active";
              return (
                <Link
                  key={esc.work_order_id}
                  to={`/work-orders?status=${encodeURIComponent(targetStatus)}`}
                  className={`rounded-lg border p-3 text-xs bg-white transition-shadow hover:shadow-sm ${
                    esc.escalation_level === "critical"
                      ? "border-rose-300"
                      : "border-amber-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-mono font-bold text-slate-900">
                      {esc.work_order_id} · {esc.rack_id}
                    </span>
                    <Badge tone={esc.escalation_level === "critical" ? "rose" : "amber"}>
                      {esc.escalation_level === "critical" ? "Admin Alert" : "SLA Warning"} ·{" "}
                      {esc.age_hours}h
                    </Badge>
                  </div>
                  <p className="text-[11px] text-slate-600 leading-snug">
                    {esc.escalation_message}
                  </p>
                  <p className="text-[10px] text-slate-400 mt-1">
                    {esc.city} ({esc.warehouse}) · Stage: {esc.status} · Owner: {esc.technician_id}
                  </p>
                </Link>
              );
            })}
          </div>
        </Card>
      )}

      {/* Clean 4x2 Core KPI Grid */}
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
              <Card
                className={`p-4 flex items-center justify-between transition-all duration-150 hover:border-blue-300 hover:shadow-md cursor-pointer ${item.border}`}
              >
                <div className="min-w-0 pr-2">
                  <p className="text-xs font-medium text-slate-500">{item.label}</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1 truncate">
                    {sumLoading ? "..." : item.value}
                  </p>
                  <p className="text-[11px] text-slate-400 group-hover:text-blue-600 mt-1 inline-flex items-center gap-1">
                    {item.hint}
                    <ArrowUpRight className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity shrink-0" />
                  </p>
                </div>
                <div
                  className={`h-10 w-10 rounded-xl flex items-center justify-center shrink-0 ${item.tone}`}
                >
                  <Icon className="h-5 w-5" />
                </div>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* Balanced 2-Column Visual Analytics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Most Used Spare Parts (Maintenance Demand)
            </h3>
            <Badge tone="blue">
              {topProducts.length > 7
                ? `Showing 7 of ${topProducts.length} SKUs`
                : `${topProducts.length} SKUs`}
            </Badge>
          </div>
          {sumLoading ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              Loading spare-part demand...
            </div>
          ) : summaryUnavailable ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-rose-200 bg-rose-50/40 text-xs text-rose-700">
              Unable to load spare-part demand.
            </div>
          ) : topProducts.length === 0 ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              No spare-part maintenance demand recorded yet.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={224}>
                <BarChart data={topProducts.slice(0, 7)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="part_id"
                    tick={{ fontSize: 10 }}
                    tickFormatter={formatShortPartTick}
                    interval={0}
                  />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip
                    labelFormatter={(label) => `SKU: ${String(label)}`}
                  />
                  <Bar dataKey="units_used" name="Units Used" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                  <Bar
                    dataKey="work_order_count"
                    name="Work Orders"
                    fill="#0ea5e9"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          {topProducts.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              {topProducts.slice(0, 6).map((prod) => (
                <Link
                  key={prod.part_id}
                  to={`/inventory?part=${encodeURIComponent(prod.part_id)}`}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700 hover:border-violet-300 hover:bg-violet-50"
                >
                  <span className="font-mono font-bold">{prod.part_id}</span>
                  <span className="text-slate-400">·</span>
                  <span>{prod.units_used}u</span>
                </Link>
              ))}
              {topProducts.length > 6 && (
                <span className="text-[11px] text-slate-400">
                  Showing 6 of {topProducts.length}
                </span>
              )}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <h3 className="text-sm font-semibold text-slate-900 truncate">
                Top Spare-Part Stock Levels (Available vs. Reserved)
              </h3>
              {inventoryByPart.length > 8 && (
                <Badge tone="slate">Showing 8 of {inventoryByPart.length}</Badge>
              )}
            </div>
            <Link to="/inventory" className="text-xs font-medium text-blue-600 hover:underline shrink-0">
              Open Inventory
            </Link>
          </div>
          {sumLoading ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              Loading spare-part stock levels...
            </div>
          ) : summaryUnavailable ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-rose-200 bg-rose-50/40 text-xs text-rose-700">
              Unable to load spare-part stock levels.
            </div>
          ) : inventoryByPart.length === 0 ? (
            <div className="h-56 flex items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              No spare-part stock records available yet.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={224}>
                <BarChart data={inventoryByPart.slice(0, 8)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="part_id"
                    tick={{ fontSize: 10 }}
                    tickFormatter={formatShortPartTick}
                    interval={0}
                  />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip
                    labelFormatter={(label, payload) => {
                      const wh = payload?.[0]?.payload?.warehouse as string | undefined;
                      return wh ? `SKU: ${String(label)} (${wh})` : `SKU: ${String(label)}`;
                    }}
                  />
                  <Bar dataKey="available" name="Available" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="reserved" name="Reserved" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Compact Onboarded Regional City Hubs */}
      <Card className="p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Onboarded Regional City Hubs
            </h3>
            <p className="text-xs text-slate-500">
              Live spare-part availability and active maintenance load across every city hub.
            </p>
          </div>
          <Badge tone="emerald">
            {summaryUnavailable ? "—" : `${cityDemand.length} Cities`}
          </Badge>
        </div>
        {sumLoading ? (
          <p className="text-xs text-slate-500">Loading regional hub telemetry...</p>
        ) : summaryUnavailable ? (
          <p className="text-xs text-rose-700">Unable to load regional hub telemetry.</p>
        ) : cityDemand.length === 0 ? (
          <p className="text-xs text-slate-500">No regional hub telemetry yet.</p>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
            {cityDemand.map((hub) => (
              <Link
                key={hub.hub}
                to={`/inventory?warehouse=${encodeURIComponent(hub.hub)}`}
                className="rounded-lg border border-slate-200 bg-slate-50/80 p-3 hover:border-blue-300 hover:bg-blue-50/40 transition-colors block"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-xs font-bold text-slate-900">{hub.city}</span>
                  <Badge tone={hub.low_stock_parts > 0 ? "amber" : "emerald"}>
                    {hub.hub}
                  </Badge>
                </div>
                <p className="text-sm font-mono font-bold text-blue-700 mt-1.5">
                  {hub.available_units} avail
                </p>
                <p className="text-[11px] text-slate-500">
                  {hub.work_orders} WOs · {hub.low_stock_parts} low
                </p>
              </Link>
            ))}
          </div>
        )}
      </Card>

      {/* Activity API Error Banner (independent of summary) */}
      {actIsError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
        >
          <div>
            <p className="font-semibold text-rose-900">
              Unable to load recent technician activities and incident reports
            </p>
            <p className="text-rose-700 mt-0.5">
              {actError instanceof Error ? actError.message : "Dashboard activity request failed."}
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={actFetching}
            onClick={() => void refetchActivity()}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${actFetching ? "animate-spin" : ""}`} />
            {actFetching ? "Retrying..." : "Retry"}
          </Button>
        </div>
      )}

      {/* Clean 2-Column Activity & Incident Reference */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Recent Technician Activities
              </h3>
              {recentActivities.length > 5 && (
                <Badge tone="slate">Showing 5 of {recentActivities.length}</Badge>
              )}
            </div>
            <Link to="/audit" className="text-xs text-blue-600 hover:underline">
              Full Audit Log
            </Link>
          </div>
          {actLoading ? (
            <p className="text-xs text-slate-500 py-4">Loading technician activities...</p>
          ) : actIsError && !activity ? (
            <p className="text-xs text-rose-700 py-4">
              Activity feed unavailable. Use Retry above to reload.
            </p>
          ) : recentActivities.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">
              No recent technician activities recorded yet.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3">Audit ID</th>
                    <th className="py-2 pr-3">Staff</th>
                    <th className="py-2 pr-3">Summary</th>
                    <th className="py-2 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recentActivities.slice(0, 5).map((act) => (
                    <tr key={act.id}>
                      <td className="py-2 pr-3 font-mono text-slate-700">{act.id}</td>
                      <td className="py-2 pr-3">{act.technician_id}</td>
                      <td className="py-2 pr-3 max-w-[200px] truncate">{act.summary}</td>
                      <td className="py-2 text-right">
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
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Recent Incident Reports Index
              </h3>
              {recentIncidents.length > 4 && (
                <Badge tone="slate">Showing 4 of {recentIncidents.length}</Badge>
              )}
            </div>
            <Link to="/knowledge" className="text-xs text-blue-600 hover:underline">
              Open Knowledge Base
            </Link>
          </div>
          {actLoading ? (
            <p className="text-xs text-slate-500 py-4">Loading incident reports...</p>
          ) : actIsError && !activity ? (
            <p className="text-xs text-rose-700 py-4">
              Incident reports unavailable. Use Retry above to reload.
            </p>
          ) : recentIncidents.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">
              No incident reports indexed yet.
            </p>
          ) : (
            <div className="space-y-2.5">
              {recentIncidents.slice(0, 4).map((inc) => (
                <div
                  key={inc.incident_id}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-900">
                      #{inc.incident_id} · {inc.hardware_model}
                    </span>
                    <Badge tone="slate">{inc.rack_id ?? "Site"}</Badge>
                  </div>
                  <p className="text-slate-600 mt-1 line-clamp-2">{inc.resolution_steps}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
