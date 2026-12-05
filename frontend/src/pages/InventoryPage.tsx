import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Package, PlusCircle, RefreshCw, X } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card } from "@/components/ui";
import { CITY_HUBS, getHubCityName } from "@/constants/hubs";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";
import type { InventoryCheckResult } from "@/types/api";

export function InventoryPage() {
  const queryClient = useQueryClient();
  const technician = useAuthStore((s) => s.technician);
  const canAdjustStock =
    technician?.role === "lead_engineer" || technician?.role === "admin";

  const [searchParams, setSearchParams] = useSearchParams();
  const warehouseFilter = searchParams.get("warehouse") ?? "";
  const lowStockOnly = searchParams.get("low_stock") === "true";
  const partFilter = searchParams.get("part") ?? "";

  function updateInventoryFilters(
    nextWarehouse: string,
    nextLowStock: boolean,
    nextPart: string = partFilter,
  ) {
    const next = new URLSearchParams(searchParams);
    if (nextWarehouse) {
      next.set("warehouse", nextWarehouse);
    } else {
      next.delete("warehouse");
    }
    if (nextLowStock) {
      next.set("low_stock", "true");
    } else {
      next.delete("low_stock");
    }
    if (nextPart) {
      next.set("part", nextPart);
    } else {
      next.delete("part");
    }
    setSearchParams(next, { replace: true });
  }

  const [checkPartId, setCheckPartId] = useState(partFilter || "PSU-750W");
  const [checkModel, setCheckModel] = useState("Dell PowerEdge R750");
  const [checkResult, setCheckResult] = useState<InventoryCheckResult | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const { data: rawItems = [] } = useQuery({
    queryKey: ["inventory", warehouseFilter, lowStockOnly],
    queryFn: () => fieldpulseApi.listInventory(warehouseFilter || undefined, lowStockOnly),
  });

  const items = partFilter
    ? rawItems.filter((item) =>
        item.part_id.toLowerCase().includes(partFilter.trim().toLowerCase()),
      )
    : rawItems;

  const { data: transactions = [] } = useQuery({
    queryKey: ["inventory", "transactions"],
    queryFn: () => fieldpulseApi.listInventoryTransactions(),
  });

  const checkMutation = useMutation({
    mutationFn: () =>
      fieldpulseApi.checkInventory({
        part_id: checkPartId,
        hardware_model: checkModel || undefined,
        warehouse_location: warehouseFilter || undefined,
      }),
    onSuccess: (res) => setCheckResult(res),
  });

  const reserveMutation = useMutation({
    mutationFn: (item: { part_id: string; warehouse_location: string }) =>
      fieldpulseApi.reserveInventory({
        part_id: item.part_id,
        warehouse_location: item.warehouse_location,
        quantity: 1,
        idempotency_key: `ui-res-${item.part_id}-${Date.now()}`,
      }),
    onSuccess: () => {
      setActionMsg("Reserved 1 spare unit atomically.");
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      setActionMsg(err instanceof Error ? err.message : "Reservation failed");
    },
  });

  const restockMutation = useMutation({
    mutationFn: (partId: string) =>
      fieldpulseApi.adjustStock(partId, 2, "Warehouse replenishment (+2)"),
    onSuccess: () => {
      setActionMsg("Adjusted stock (+2) and logged transaction.");
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
    onError: (err) => {
      setActionMsg(err instanceof Error ? err.message : "Stock adjustment failed");
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">
            Spare-Part Inventory Management
          </h2>
          <p className="text-sm text-slate-500">
            Concurrency-safe regional warehouse stock, hardware compatibility,
            and transaction ledger.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {partFilter && (
            <button
              type="button"
              onClick={() => updateInventoryFilters(warehouseFilter, lowStockOnly, "")}
              className="inline-flex items-center gap-1 rounded-lg border border-violet-200 bg-violet-50 px-2.5 py-1.5 text-xs font-semibold text-violet-800 hover:bg-violet-100 cursor-pointer"
            >
              SKU: {partFilter}
              <X className="h-3.5 w-3.5" />
            </button>
          )}
          <select
            aria-label="Warehouse filter"
            value={warehouseFilter}
            onChange={(e) => updateInventoryFilters(e.target.value, lowStockOnly)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All City Hubs ({CITY_HUBS.length})</option>
            {CITY_HUBS.map((hub) => (
              <option key={hub.code} value={hub.code}>
                {hub.code} ({hub.city})
              </option>
            ))}
          </select>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={lowStockOnly}
              onChange={(e) => updateInventoryFilters(warehouseFilter, e.target.checked)}
            />
            Low Stock Only
          </label>
        </div>
      </div>

      {actionMsg && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs text-blue-900">
          {actionMsg}
        </div>
      )}

      {/* Read-only Compatibility & Availability Check */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-bold text-slate-900">
          Auto-Read Compatibility &amp; Stock Check
        </h3>
        <div className="flex flex-wrap gap-2">
          <input
            value={checkPartId}
            onChange={(e) => setCheckPartId(e.target.value)}
            placeholder="Part ID (e.g. PSU-750W)"
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
          />
          <input
            value={checkModel}
            onChange={(e) => setCheckModel(e.target.value)}
            placeholder="Hardware Model"
            className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-2 text-xs"
          />
          <Button size="sm" onClick={() => checkMutation.mutate()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Check Availability
          </Button>
        </div>
        {checkResult && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
            <span>{checkResult.message}</span>
            <div className="flex gap-2">
              <Badge tone={checkResult.sufficient_stock ? "emerald" : "rose"}>
                {checkResult.sufficient_stock ? "Stock OK" : "Insufficient"}
              </Badge>
              <Badge tone={checkResult.compatible ? "blue" : "amber"}>
                {checkResult.compatible ? "Compatible" : "Check Model"}
              </Badge>
            </div>
          </div>
        )}
      </Card>

      {/* Inventory Table */}
      <Card className="p-5 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="py-2 pr-3">Part ID</th>
              <th className="py-2 pr-3">Component</th>
              <th className="py-2 pr-3">Compatibility</th>
              <th className="py-2 pr-3">Hub</th>
              <th className="py-2 pr-3">Available</th>
              <th className="py-2 pr-3">Reserved</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((item) => (
              <tr key={item.part_id}>
                <td className="py-3 pr-3 font-mono font-bold text-slate-900">
                  {item.part_id}
                </td>
                <td className="py-3 pr-3">
                  <p className="font-semibold text-slate-800">{item.part_name}</p>
                  <p className="text-[11px] text-slate-500 max-w-xs truncate">
                    {item.part_description}
                  </p>
                </td>
                <td className="py-3 pr-3 max-w-[200px] text-slate-600">
                  {item.hardware_compatibility.join(", ")}
                </td>
                <td className="py-3 pr-3 font-semibold">
                  {item.warehouse_location} · {getHubCityName(item.warehouse_location)}
                </td>
                <td className="py-3 pr-3 font-mono font-bold text-blue-700">
                  {item.available_quantity}
                </td>
                <td className="py-3 pr-3 font-mono text-amber-700">
                  {item.reserved_quantity}
                </td>
                <td className="py-3 pr-3">
                  {item.is_low_stock ? (
                    <Badge tone="rose">
                      <AlertTriangle className="h-3 w-3" />
                      Low Stock
                    </Badge>
                  ) : (
                    <Badge tone="emerald">
                      <CheckCircle2 className="h-3 w-3" />
                      Healthy
                    </Badge>
                  )}
                </td>
                <td className="py-3 text-right space-x-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={item.available_quantity < 1 || reserveMutation.isPending}
                    onClick={() => reserveMutation.mutate(item)}
                  >
                    <Package className="h-3.5 w-3.5" />
                    Reserve 1
                  </Button>
                  {canAdjustStock && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => restockMutation.mutate(item.part_id)}
                    >
                      <PlusCircle className="h-3.5 w-3.5" />
                      +2
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {/* Stock History */}
      <Card className="p-5">
        <h3 className="text-sm font-bold text-slate-900 mb-3">
          Stock Movement History
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">TX ID</th>
                <th className="py-2 pr-3">Part ID</th>
                <th className="py-2 pr-3">Delta Avail</th>
                <th className="py-2 pr-3">Delta Reserved</th>
                <th className="py-2 pr-3">Reason</th>
                <th className="py-2 pr-3">Reference</th>
                <th className="py-2">By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transactions.map((tx) => (
                <tr key={tx.transaction_id}>
                  <td className="py-2 pr-3 font-mono">{tx.transaction_id}</td>
                  <td className="py-2 pr-3 font-semibold">{tx.part_id}</td>
                  <td className="py-2 pr-3 font-mono">{tx.delta_available}</td>
                  <td className="py-2 pr-3 font-mono">{tx.delta_reserved}</td>
                  <td className="py-2 pr-3">{tx.reason}</td>
                  <td className="py-2 pr-3 font-mono">{tx.reference_id}</td>
                  <td className="py-2">{tx.performed_by}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
