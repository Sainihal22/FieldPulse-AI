import { useQuery } from "@tanstack/react-query";
import { Activity, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Card } from "@/components/ui";
import { RecordedConversationsPanel } from "@/components/RecordedConversationsPanel";
import { fieldpulseApi } from "@/services/fieldpulseApi";

export function AuditTelemetryPage() {
  const { data: telemetry } = useQuery({
    queryKey: ["telemetry"],
    queryFn: fieldpulseApi.getTelemetry,
    refetchInterval: 8000,
  });

  const { data: logs = [] } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => fieldpulseApi.listAuditLogs(100),
    refetchInterval: 8000,
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">
          Audit Logs &amp; Latency Telemetry
        </h2>
        <p className="text-sm text-slate-500">
          Tamper-evident SHA-256 hash-chained compliance ledger and stage
          latency breakdown.
        </p>
      </div>

      {/* Latency Breakdown Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {[
          { label: "Avg AI Response", val: `${telemetry?.avg_ai_latency_ms ?? 0} ms` },
          { label: "Avg RAG Retrieval", val: `${telemetry?.avg_rag_latency_ms ?? 0} ms` },
          { label: "Avg Inventory API", val: `${telemetry?.avg_inventory_latency_ms ?? 0} ms` },
          { label: "Avg Work Order Write", val: `${telemetry?.avg_work_order_latency_ms ?? 0} ms` },
          { label: "Avg Total Turn", val: `${telemetry?.avg_total_latency_ms ?? 0} ms` },
        ].map((item) => (
          <Card key={item.label} className="p-4">
            <p className="text-xs text-slate-500">{item.label}</p>
            <p className="text-xl font-bold font-mono text-slate-900 mt-1">
              {item.val}
            </p>
          </Card>
        ))}
      </div>

      <Card className="p-5">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
          <Activity className="h-4 w-4 text-blue-600" />
          Stage Latency Breakdown (Recent Events)
        </h3>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={telemetry?.recent_samples ?? []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="audit_id" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="ai_latency_ms" name="AI (ms)" stackId="a" fill="#2563eb" />
              <Bar dataKey="rag_latency_ms" name="RAG (ms)" stackId="a" fill="#10b981" />
              <Bar dataKey="inventory_latency_ms" name="Inventory (ms)" stackId="a" fill="#f59e0b" />
              <Bar dataKey="work_order_latency_ms" name="Work Order (ms)" stackId="a" fill="#6366f1" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card className="p-5 overflow-x-auto">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-3">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          Immutable Compliance Audit Trail ({logs.length})
        </h3>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="py-2 pr-3">Audit ID</th>
              <th className="py-2 pr-3">Technician</th>
              <th className="py-2 pr-3">Tools &amp; Citations</th>
              <th className="py-2 pr-3">Confirmation</th>
              <th className="py-2 pr-3">Latency</th>
              <th className="py-2">SHA-256 Chain Hash</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.map((log) => (
              <tr key={log.audit_id}>
                <td className="py-2.5 pr-3 font-mono font-semibold">{log.audit_id}</td>
                <td className="py-2.5 pr-3">{log.technician_id}</td>
                <td className="py-2.5 pr-3 max-w-xs">
                  <p className="font-medium text-slate-800">
                    {log.tools_invoked.join(", ") || "—"}
                  </p>
                  <p className="text-[11px] text-slate-500 truncate">
                    {log.citations.join(" · ") || log.user_query || "—"}
                  </p>
                </td>
                <td className="py-2.5 pr-3">
                  <Badge
                    tone={
                      log.confirmation_status === "CONFIRMED"
                        ? "emerald"
                        : log.confirmation_status === "REJECTED"
                          ? "rose"
                          : "slate"
                    }
                  >
                    {log.confirmation_status}
                  </Badge>
                </td>
                <td className="py-2.5 pr-3 font-mono">
                  {Math.round(log.total_latency_ms)} ms
                </td>
                <td className="py-2.5 font-mono text-[11px] text-slate-500">
                  {log.audit_hash.slice(0, 22)}...
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <RecordedConversationsPanel />
    </div>
  );
}
