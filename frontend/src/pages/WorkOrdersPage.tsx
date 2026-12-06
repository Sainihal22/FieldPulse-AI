import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, CheckCircle2, ClipboardList, Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Badge, Button, Card } from "@/components/ui";
import { getHubCityName } from "@/constants/hubs";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import type { WorkOrderStatus } from "@/types/api";

const createWorkOrderSchema = z.object({
  rack_id: z.string().min(2),
  asset_id: z.string().min(2),
  issue_description: z.string().min(4),
  diagnosed_issue: z.string().min(4),
  recommended_action: z.string().min(4),
  required_spare_part: z.string().min(2),
  quantity: z.coerce.number().int().min(1).max(20),
  warehouse: z.string().min(2),
});

type CreateWorkOrderValues = z.infer<typeof createWorkOrderSchema>;

export function WorkOrdersPage() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const statusFilter = searchParams.get("status") ?? "";
  const viewFilter = searchParams.get("view") ?? "";
  const [showForm, setShowForm] = useState(false);

  const apiStatus =
    statusFilter && statusFilter !== "active" ? statusFilter : undefined;

  const { data: rawWorkOrders = [] } = useQuery({
    queryKey: ["work-orders", apiStatus ?? ""],
    queryFn: () => fieldpulseApi.listWorkOrders(apiStatus),
  });

  const workOrders =
    statusFilter === "active"
      ? rawWorkOrders.filter((wo) =>
          ["open", "assigned", "in_progress"].includes(wo.status),
        )
      : rawWorkOrders;

  function handleStatusFilterChange(nextStatus: string) {
    const next = new URLSearchParams(searchParams);
    if (nextStatus) {
      next.set("status", nextStatus);
    } else {
      next.delete("status");
    }
    setSearchParams(next, { replace: true });
  }

  function clearPendingViewFilter() {
    const next = new URLSearchParams(searchParams);
    next.delete("view");
    setSearchParams(next, { replace: true });
  }

  const { data: rawPendingActions = [] } = useQuery({
    queryKey: ["actions", "PENDING"],
    queryFn: () => fieldpulseApi.listPendingActions("PENDING"),
  });
  const pendingActions = (Array.isArray(rawPendingActions) ? rawPendingActions : []).filter(
    (act) => act.action_type !== "stock_adjustment" && act.action_type !== "inventory_entry",
  );

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CreateWorkOrderValues>({
    resolver: zodResolver(createWorkOrderSchema),
    defaultValues: {
      rack_id: "Rack 6",
      asset_id: "AST-RACK-06",
      issue_description: "Amber LED blinking on PSU Bay 1",
      diagnosed_issue: "Primary PSU failure (SOP-402 Page 14)",
      recommended_action: "Replace PSU-750W and verify green LED",
      required_spare_part: "PSU-750W",
      quantity: 1,
      warehouse: "HYD",
    },
  });

  const createMutation = useMutation({
    mutationFn: (values: CreateWorkOrderValues) =>
      fieldpulseApi.createWorkOrder({
        ...values,
        idempotency_key: `ui-wo-${Date.now()}`,
      }),
    onSuccess: () => {
      setShowForm(false);
      reset();
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: WorkOrderStatus }) =>
      fieldpulseApi.updateWorkOrder(id, { status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const escalateMutation = useMutation({
    mutationFn: (id: string) => fieldpulseApi.escalateWorkOrder(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const escalatedOrders = workOrders.filter(
    (wo) => wo.escalation_level && wo.escalation_level !== "none",
  );

  const confirmPendingMutation = useMutation({
    mutationFn: (actionId: string) => fieldpulseApi.confirmAction(actionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">
            Work Order Management
          </h2>
          <p className="text-sm text-slate-500">
            Voice-generated and operator-created maintenance work orders linked
            to spare-part reservations and audit records.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            aria-label="Work order status filter"
            value={statusFilter}
            onChange={(e) => handleStatusFilterChange(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="active">Open &amp; Active</option>
            <option value="open">Open</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <Button size="sm" onClick={() => setShowForm((s) => !s)}>
            <Plus className="h-4 w-4" />
            New Work Order
          </Button>
        </div>
      </div>

      {/* Stage SLA Escalation & Admin Alerts */}
      {escalatedOrders.length > 0 && (
        <Card className="p-4 border-amber-300 bg-amber-50/60 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-bold text-amber-950 uppercase flex items-center gap-1.5">
              <BellRing className="h-4 w-4 text-rose-600" />
              Stage SLA Escalation Alerts ({escalatedOrders.length})
            </p>
            <Badge tone="rose">Admin Notified</Badge>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {escalatedOrders.map((wo) => (
              <div
                key={wo.work_order_id}
                className="rounded-lg border border-amber-200 bg-white px-3 py-2 text-xs flex items-center justify-between gap-2"
              >
                <div>
                  <p className="font-bold text-slate-900">
                    {wo.work_order_id} · {wo.rack_id} ({wo.status}, {wo.age_hours ?? 0}h)
                  </p>
                  <p className="text-[11px] text-slate-600">{wo.escalation_message}</p>
                </div>
                <Badge tone={wo.escalation_level === "critical" ? "rose" : "amber"}>
                  {wo.escalation_level === "critical" ? "Critical" : "Warning"}
                </Badge>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Pending Confirmation Queue */}
      {(pendingActions.length > 0 || viewFilter === "pending") && (
        <Card
          id="pending-confirmations"
          className="p-4 border-amber-300 bg-amber-50/70 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-bold text-amber-900 uppercase">
              Pending Voice Confirmation Queue ({pendingActions.length})
            </p>
            {viewFilter === "pending" && (
              <Button size="sm" variant="ghost" onClick={clearPendingViewFilter}>
                Dismiss Filter
              </Button>
            )}
          </div>
          {pendingActions.length === 0 ? (
            <p className="text-xs text-amber-900/90">
              No pending voice confirmations right now — all safety-gated
              actions have been resolved.
            </p>
          ) : (
            pendingActions.map((act) => (
              <div
                key={act.action_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-white border border-amber-200 p-3 text-xs"
              >
                <div>
                  <p className="font-bold text-slate-900">{act.action_id}</p>
                  <p className="text-slate-600">{act.read_back_summary}</p>
                </div>
                <Button
                  size="sm"
                  variant="success"
                  onClick={() => confirmPendingMutation.mutate(act.action_id)}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Confirm &amp; Execute
                </Button>
              </div>
            ))
          )}
        </Card>
      )}

      {showForm && (
        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">
            Create Enterprise Work Order
          </h3>
          <form
            onSubmit={handleSubmit((vals) => createMutation.mutate(vals))}
            className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs"
          >
            <div>
              <label className="font-semibold block mb-1">Rack ID</label>
              <input {...register("rack_id")} className="w-full rounded border border-slate-300 px-3 py-2" />
              {errors.rack_id && <p className="text-rose-600 mt-1">{errors.rack_id.message}</p>}
            </div>
            <div>
              <label className="font-semibold block mb-1">Asset ID</label>
              <input {...register("asset_id")} className="w-full rounded border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="font-semibold block mb-1">Required Spare Part</label>
              <input {...register("required_spare_part")} className="w-full rounded border border-slate-300 px-3 py-2" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="font-semibold block mb-1">Quantity</label>
                <input type="number" {...register("quantity")} className="w-full rounded border border-slate-300 px-3 py-2" />
              </div>
              <div>
                <label className="font-semibold block mb-1">Warehouse</label>
                <input {...register("warehouse")} className="w-full rounded border border-slate-300 px-3 py-2" />
              </div>
            </div>
            <div className="md:col-span-2">
              <label className="font-semibold block mb-1">Issue Description</label>
              <input {...register("issue_description")} className="w-full rounded border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="font-semibold block mb-1">Diagnosed Issue</label>
              <input {...register("diagnosed_issue")} className="w-full rounded border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="font-semibold block mb-1">Recommended Action</label>
              <input {...register("recommended_action")} className="w-full rounded border border-slate-300 px-3 py-2" />
            </div>
            <div className="md:col-span-2 flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setShowForm(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={createMutation.isPending}>
                Create Work Order
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Card className="p-5 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="py-2 pr-3">Work Order ID</th>
              <th className="py-2 pr-3">Rack / Asset</th>
              <th className="py-2 pr-3">Diagnosis &amp; Action</th>
              <th className="py-2 pr-3">Spare Part</th>
              <th className="py-2 pr-3">Technician</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 text-right">Workflow</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {workOrders.map((wo) => (
              <tr key={wo.work_order_id}>
                <td className="py-3 pr-3 font-mono font-bold text-blue-700">
                  <span className="inline-flex items-center gap-1">
                    <ClipboardList className="h-3.5 w-3.5" />
                    {wo.work_order_id}
                  </span>
                </td>
                <td className="py-3 pr-3">
                  <p className="font-semibold text-slate-900">{wo.rack_id}</p>
                  <p className="text-[11px] text-slate-500 font-mono">{wo.asset_id}</p>
                </td>
                <td className="py-3 pr-3 max-w-xs">
                  <p className="font-medium text-slate-800">{wo.diagnosed_issue}</p>
                  <p className="text-[11px] text-slate-500">{wo.recommended_action}</p>
                </td>
                <td className="py-3 pr-3 font-mono">
                  {wo.quantity}x {wo.required_spare_part} ({wo.warehouse} · {getHubCityName(wo.warehouse)})
                </td>
                <td className="py-3 pr-3">{wo.technician_id}</td>
                <td className="py-3 pr-3 space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      tone={
                        wo.status === "completed"
                          ? "emerald"
                          : wo.status === "cancelled"
                            ? "rose"
                            : "blue"
                      }
                    >
                      {wo.status}
                    </Badge>
                    {typeof wo.age_hours === "number" && wo.status !== "completed" && (
                      <span className="text-[10px] font-mono text-slate-500">
                        {wo.age_hours}h
                      </span>
                    )}
                  </div>
                  {wo.escalation_level && wo.escalation_level !== "none" && (
                    <Badge tone={wo.escalation_level === "critical" ? "rose" : "amber"}>
                      {wo.escalation_level === "critical" ? "Admin Escalated" : "SLA Warning"}
                    </Badge>
                  )}
                </td>
                <td className="py-3 text-right space-x-1.5 whitespace-nowrap">
                  {wo.status === "open" && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        updateStatusMutation.mutate({
                          id: wo.work_order_id,
                          status: "assigned",
                        })
                      }
                    >
                      Assign
                    </Button>
                  )}
                  {(wo.status === "open" || wo.status === "assigned") && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        updateStatusMutation.mutate({
                          id: wo.work_order_id,
                          status: "in_progress",
                        })
                      }
                    >
                      Start
                    </Button>
                  )}
                  {(wo.status === "open" || wo.status === "assigned" || wo.status === "in_progress") && (
                    <>
                      <Button
                        size="sm"
                        variant="success"
                        onClick={() =>
                          updateStatusMutation.mutate({
                            id: wo.work_order_id,
                            status: "completed",
                          })
                        }
                      >
                        Complete
                      </Button>
                      {wo.escalation_level !== "critical" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => escalateMutation.mutate(wo.work_order_id)}
                        >
                          Escalate
                        </Button>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
