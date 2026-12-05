import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowDown,
  Bot,
  CheckCircle2,
  ClipboardCheck,
  Download,
  FileSpreadsheet,
  Link2,
  Lock,
  Mic,
  Package,
  PackagePlus,
  PlusCircle,
  RefreshCw,
  Search,
  ShieldCheck,
  Truck,
  Upload,
  UserCog,
  UserPlus,
  Warehouse,
  X,
  XCircle,
} from "lucide-react";
import { type ChangeEvent, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Button, Card } from "@/components/ui";
import { CITY_HUBS, getHubCityName } from "@/constants/hubs";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";
import type {
  InventoryCheckResult,
  InventoryImportResult,
  InventoryItem,
  StockAdjustmentType,
  TechnicianRole,
} from "@/types/api";

const ALLOWED_SPREADSHEET_EXTENSIONS = [".csv", ".xlsx", ".tsv"];

function formatSpreadsheetSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function deriveTxSource(
  reason: string,
  referenceId: string,
): { label: string; tone: "blue" | "indigo" | "amber" | "emerald" | "slate" } | null {
  if (reason.startsWith("[CSV/EXCEL IMPORT]")) {
    return { label: "Spreadsheet", tone: "blue" };
  }
  if (reason.startsWith("[ERP SYNC:")) {
    return { label: "ERP Batch (Simulated)", tone: "indigo" };
  }
  if (reason.startsWith("[DISCREPANCY]") || reason.startsWith("[DELIVERY]") || reason.startsWith("[QUANTITY_UPDATE]")) {
    return { label: "Manual Edit", tone: "slate" };
  }
  if (referenceId.startsWith("ACT-")) {
    return { label: "Approved Action", tone: "amber" };
  }
  if (referenceId.startsWith("WO-")) {
    return { label: "Work Order", tone: "emerald" };
  }
  return null;
}

const ROLE_LABELS: Record<
  TechnicianRole,
  { label: string; summary: string; tone: "blue" | "emerald" | "amber" | "indigo" }
> = {
  technician: {
    label: "Field Technician (Read & Request)",
    summary:
      "Check available parts, ask AI to verify stock, enter product requests via voice for higher approval, request parts for a work order, and reserve stock after approval.",
    tone: "blue",
  },
  inventory_manager: {
    label: "Inventory Manager (Add & Edit Stock)",
    summary:
      "Bring stock in via Manual Entry, CSV/Excel upload, or simulated ERP batch sync, update quantities, correct discrepancies, view movement history, and approve lower-designation requests.",
    tone: "emerald",
  },
  operations_manager: {
    label: "Operations Manager",
    summary:
      "Manage inventory managers, approve stock adjustments & inventory manager voice requests, view all warehouses, and review inventory reports.",
    tone: "amber",
  },
  admin: {
    label: "Admin (Top-Tier Approval & Control)",
    summary:
      "Full inventory & designation governance: approve requests from all lower designations, manage inventory managers/staff, audit all warehouses, and review reports.",
    tone: "amber",
  },
  lead_engineer: {
    label: "Lead Engineer (Stock & Ops Oversight)",
    summary:
      "Check and adjust regional stock, monitor warehouse movement logs, and review team operations.",
    tone: "indigo",
  },
};

function getApproverRolesFor(requesterRole: string): string[] {
  if (requesterRole === "technician" || requesterRole === "lead_engineer") {
    return ["inventory_manager", "operations_manager", "admin"];
  }
  if (requesterRole === "inventory_manager") {
    return ["operations_manager", "admin"];
  }
  return ["admin"];
}

export function InventoryPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const technician = useAuthStore((s) => s.technician);
  const role = technician?.role ?? "technician";

  const isTechnicianOnly = role === "technician";
  const isOpsOrAdmin = role === "operations_manager" || role === "admin";
  const canEditStock =
    role === "inventory_manager" ||
    role === "lead_engineer" ||
    role === "operations_manager" ||
    role === "admin";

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

  const [checkPartId, setCheckPartId] = useState(partFilter || "");
  const [checkModel, setCheckModel] = useState("");
  const [checkHub, setCheckHub] = useState("");
  const [showAllPermutations, setShowAllPermutations] = useState(true);
  const [checkResult, setCheckResult] = useState<InventoryCheckResult | null>(null);
  const [actionBanner, setActionBanner] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<
    "part_id" | "available_asc" | "available_desc" | "reserved_desc" | "low_stock"
  >("part_id");
  const [pendingDirectAdjustment, setPendingDirectAdjustment] = useState<{
    partId: string;
    warehouse: string;
    delta: number;
    reason: string;
    type: StockAdjustmentType;
  } | null>(null);
  const adjustmentInFlightRef = useRef(false);

  const showSuccess = (text: string) => setActionBanner({ tone: "success", text });
  const showError = (text: string) => setActionBanner({ tone: "error", text });

  // 3-Method Inventory Data Ingestion state (Manual | CSV/Excel | External ERP)
  const [showIngestion, setShowIngestion] = useState(false);
  const [ingestMethod, setIngestMethod] = useState<"manual" | "csv_excel" | "erp">("manual");

  // Manual Entry state
  const [newPartId, setNewPartId] = useState("");
  const [newPartName, setNewPartName] = useState("");
  const [newPartDesc, setNewPartDesc] = useState("");
  const [newPartCompat, setNewPartCompat] = useState("Dell PowerEdge R750");
  const [newPartHub, setNewPartHub] = useState(technician?.assigned_hub || "HYD");
  const [newPartQty, setNewPartQty] = useState(5);
  const [newPartMin, setNewPartMin] = useState(2);

  // CSV / Excel Upload state
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<InventoryImportResult | null>(null);
  const importFileInputRef = useRef<HTMLInputElement | null>(null);
  const importInFlightRef = useRef(false);

  const resetImportFile = () => {
    setImportFile(null);
    if (importFileInputRef.current) {
      importFileInputRef.current.value = "";
    }
  };

  const handleImportFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    setImportError(null);
    setImportResult(null);
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      resetImportFile();
      return;
    }
    const lowerName = file.name.toLowerCase();
    if (!ALLOWED_SPREADSHEET_EXTENSIONS.some((ext) => lowerName.endsWith(ext))) {
      setImportError(
        "Unsupported file format. Please choose a .csv, .xlsx, or .tsv file.",
      );
      resetImportFile();
      return;
    }
    if (file.size === 0) {
      setImportError(
        "Selected file is empty (0 bytes). Choose a non-empty .csv, .xlsx, or .tsv file.",
      );
      resetImportFile();
      return;
    }
    setImportFile(file);
  };

  const handleClearImportFile = () => {
    resetImportFile();
    setImportError(null);
    setImportResult(null);
  };

  // External ERP Integration state
  const [erpSystem, setErpSystem] = useState("SAP_S4HANA");
  const [erpBatchPart, setErpBatchPart] = useState("PSU-750W");
  const [erpBatchName, setErpBatchName] = useState("Dell 750W Platinum Hot-Plug PSU");
  const [erpBatchHub, setErpBatchHub] = useState("HYD");
  const [erpBatchQty, setErpBatchQty] = useState(4);

  // Voice Message Product Entry state (ALL roles -> above-designation approval)
  const [showVoiceEntry, setShowVoiceEntry] = useState(false);
  const [voiceMessageText, setVoiceMessageText] = useState(
    "Add 5 units of PSU-1200W-PLAT for CCU Kolkata warehouse",
  );
  const [voicePartId, setVoicePartId] = useState("PSU-1200W-PLAT");
  const [voicePartName, setVoicePartName] = useState("1200W Platinum High-Output PSU");
  const [voiceHub, setVoiceHub] = useState(technician?.assigned_hub || "CCU");
  const [voiceQty, setVoiceQty] = useState(5);

  // Selected part stock edit / delivery / discrepancy state (Inventory Manager / Ops / Admin)
  const [editingPart, setEditingPart] = useState<InventoryItem | null>(null);
  const [adjType, setAdjType] = useState<StockAdjustmentType>("delivery");
  const [adjDelta, setAdjDelta] = useState(2);
  const [adjReason, setAdjReason] = useState("Vendor shipment received");

  // Field Technician part request inline state
  const [requestingPart, setRequestingPart] = useState<InventoryItem | null>(null);
  const [reqWorkOrderId, setReqWorkOrderId] = useState("");
  const [reqQuantity, setReqQuantity] = useState(1);
  const [reqReason, setReqReason] = useState("Work order replacement part needed");

  // Operations Manager / Admin: Add Inventory Manager form
  const [newMgrId, setNewMgrId] = useState("");
  const [newMgrName, setNewMgrName] = useState("");
  const [newMgrEmail, setNewMgrEmail] = useState("");
  const [newMgrHub, setNewMgrHub] = useState("HYD");

  const {
    data: rawItems = [],
    isLoading: itemsLoading,
    isError: itemsIsError,
    error: itemsError,
    refetch: refetchItems,
    isFetching: itemsFetching,
  } = useQuery({
    queryKey: ["inventory", warehouseFilter, lowStockOnly],
    queryFn: () => fieldpulseApi.listInventory(warehouseFilter || undefined, lowStockOnly),
  });

  const { data: allHubItems = [] } = useQuery({
    queryKey: ["inventory", "all-hubs"],
    queryFn: () => fieldpulseApi.listInventory(),
  });

  const safeAllHubItems = Array.isArray(allHubItems) ? allHubItems : [];

  const distinctPartOptions = Array.from(
    safeAllHubItems
      .reduce((acc, item) => {
        if (!acc.has(item.part_id)) {
          acc.set(item.part_id, item.part_name);
        }
        return acc;
      }, new Map<string, string>())
      .entries(),
  ).sort(([a], [b]) => a.localeCompare(b));

  const distinctModelOptions = Array.from(
    new Set(
      safeAllHubItems.flatMap((item) =>
        Array.isArray(item.hardware_compatibility) ? item.hardware_compatibility : [],
      ),
    ),
  ).sort((a, b) => a.localeCompare(b));

  const activeCheckHub = checkHub || warehouseFilter;

  const compatibilityPermutations = safeAllHubItems
    .flatMap((item) => {
      const models =
        Array.isArray(item.hardware_compatibility) && item.hardware_compatibility.length > 0
          ? item.hardware_compatibility
          : ["General Data Center Hardware"];
      return models.map((model) => ({
        key: `${item.part_id}::${item.warehouse_location}::${model}`,
        item,
        model,
      }));
    })
    .filter(({ item, model }) => {
      if (checkPartId && item.part_id !== checkPartId) return false;
      if (checkModel && model !== checkModel) return false;
      if (activeCheckHub && item.warehouse_location.toUpperCase() !== activeCheckHub.toUpperCase()) {
        return false;
      }
      return true;
    });

  const hubTotals = CITY_HUBS.map((hub) => {
    const hubRows = (Array.isArray(allHubItems) ? allHubItems : []).filter(
      (it) => it.warehouse_location.toUpperCase() === hub.code,
    );
    const availableUnits = hubRows.reduce((sum, it) => sum + Number(it.available_quantity || 0), 0);
    const lowCount = hubRows.filter((it) => it.is_low_stock).length;
    return {
      code: hub.code,
      city: hub.city,
      skuCount: hubRows.length,
      availableUnits,
      lowCount,
    };
  });

  const filteredItems = rawItems.filter((item) => {
    if (partFilter && !item.part_id.toLowerCase().includes(partFilter.trim().toLowerCase())) {
      return false;
    }
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      item.part_id.toLowerCase().includes(q) ||
      item.part_name.toLowerCase().includes(q) ||
      item.part_description.toLowerCase().includes(q)
    );
  });

  const items = [...filteredItems].sort((a, b) => {
    if (sortBy === "available_asc") return a.available_quantity - b.available_quantity;
    if (sortBy === "available_desc") return b.available_quantity - a.available_quantity;
    if (sortBy === "reserved_desc") return b.reserved_quantity - a.reserved_quantity;
    if (sortBy === "low_stock") {
      if (a.is_low_stock !== b.is_low_stock) return a.is_low_stock ? -1 : 1;
      return a.available_quantity - b.available_quantity;
    }
    return a.part_id.localeCompare(b.part_id);
  });

  const lowStockItems = items.filter((item) => item.is_low_stock);

  const {
    data: transactions = [],
    isLoading: txLoading,
    isError: txIsError,
    error: txError,
    refetch: refetchTx,
    isFetching: txFetching,
  } = useQuery({
    queryKey: ["inventory", "transactions"],
    queryFn: () => fieldpulseApi.listInventoryTransactions(),
  });

  const { data: pendingActions = [] } = useQuery({
    queryKey: ["actions", "PENDING"],
    queryFn: () => fieldpulseApi.listPendingActions("PENDING"),
  });

  const { data: workOrders = [] } = useQuery({
    queryKey: ["work-orders"],
    queryFn: () => fieldpulseApi.listWorkOrders(),
  });

  const { data: inventoryReport } = useQuery({
    queryKey: ["inventory", "report"],
    queryFn: () => fieldpulseApi.getInventoryReport(),
    enabled: canEditStock,
  });

  const { data: staffList = [] } = useQuery({
    queryKey: ["technicians"],
    queryFn: () => fieldpulseApi.listTechnicians(),
    enabled: isOpsOrAdmin,
  });

  const safePending = Array.isArray(pendingActions) ? pendingActions : [];
  const pendingPartRequests = safePending.filter(
    (act) =>
      (act.action_type === "reserve_spare_part" ||
        act.action_type === "create_work_order_and_reserve") &&
      (act.technician_id === technician?.technician_id || isOpsOrAdmin),
  );
  const pendingStockAdjustments = safePending.filter(
    (act) => act.action_type === "stock_adjustment",
  );
  const pendingVoiceEntries = safePending.filter(
    (act) => act.action_type === "inventory_entry",
  );

  const checkMutation = useMutation({
    mutationFn: (override?: { partId?: string; model?: string; hub?: string }) => {
      const targetPart = override?.partId ?? checkPartId;
      const targetModel = override?.model ?? checkModel;
      const targetHub = override?.hub ?? activeCheckHub;
      return fieldpulseApi.checkInventory({
        part_id: targetPart || undefined,
        query: !targetPart ? targetModel || "spare part" : undefined,
        hardware_model: targetModel || undefined,
        warehouse_location: targetHub || undefined,
      });
    },
    onSuccess: (res) => setCheckResult(res),
  });

  const createPartMutation = useMutation({
    mutationFn: () =>
      fieldpulseApi.createInventoryPart({
        part_id: newPartId.trim().toUpperCase(),
        part_name: newPartName.trim(),
        part_description: newPartDesc.trim(),
        hardware_compatibility: newPartCompat
          .split(",")
          .map((v) => v.trim())
          .filter(Boolean),
        warehouse_location: newPartHub,
        available_quantity: Number(newPartQty),
        minimum_stock_level: Number(newPartMin),
      }),
    onSuccess: (created) => {
      showSuccess(
        `Added spare part ${created.part_id} (${created.available_quantity} units in ${created.warehouse_location}).`,
      );
      setNewPartId("");
      setNewPartName("");
      setNewPartDesc("");
      setShowIngestion(false);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to add spare part");
    },
  });

  const spreadsheetMutation = useMutation({
    mutationFn: (file: File) => fieldpulseApi.importInventorySpreadsheet(file),
    onSuccess: (res) => {
      setImportError(null);
      setImportResult(res);
      resetImportFile();
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      setImportResult(null);
      setImportError(err instanceof Error ? err.message : "CSV / Excel import failed");
    },
    onSettled: () => {
      importInFlightRef.current = false;
    },
  });

  const handleStartSpreadsheetImport = () => {
    if (!importFile || spreadsheetMutation.isPending || importInFlightRef.current) {
      return;
    }
    importInFlightRef.current = true;
    setImportError(null);
    setImportResult(null);
    spreadsheetMutation.mutate(importFile);
  };

  const erpSyncMutation = useMutation({
    mutationFn: () =>
      fieldpulseApi.syncExternalErp({
        source_system: erpSystem,
        reference_batch_id: `ERP-${Date.now().toString(36).toUpperCase()}`,
        records: [
          {
            part_id: erpBatchPart.trim().toUpperCase(),
            part_name: erpBatchName.trim(),
            warehouse_location: erpBatchHub,
            quantity_delta: Number(erpBatchQty),
            minimum_stock_level: 2,
          },
        ],
      }),
    onSuccess: (res) => {
      showSuccess(
        `Simulated ${res.source} batch sync complete: ${res.imported_count} SKU(s) updated in inventory.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "ERP sync failed");
    },
  });

  const voiceEntryMutation = useMutation({
    mutationFn: () =>
      fieldpulseApi.createVoiceInventoryEntry({
        part_id: voicePartId.trim().toUpperCase(),
        part_name: voicePartName.trim(),
        warehouse_location: voiceHub,
        quantity: Number(voiceQty),
        spoken_summary: voiceMessageText.trim() || `Add ${voiceQty}x ${voicePartId} in ${voiceHub}`,
      }),
    onSuccess: (proposal) => {
      showSuccess(
        `Submitted voice entry ${proposal.action_id}. Requires above-designation approval before stock changes.`,
      );
      setShowVoiceEntry(false);
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to submit voice entry");
    },
  });

  const restockMutation = useMutation({
    mutationFn: ({
      partId,
      delta,
      reason,
      type,
    }: {
      partId: string;
      delta: number;
      reason: string;
      type: StockAdjustmentType;
    }) => fieldpulseApi.adjustStock(partId, delta, reason, type),
    onSuccess: (updated) => {
      showSuccess(
        `Updated ${updated.part_id} (available: ${updated.available_quantity}) and logged stock movement.`,
      );
      setEditingPart(null);
      setPendingDirectAdjustment(null);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Stock update failed");
      setPendingDirectAdjustment(null);
    },
    onSettled: () => {
      adjustmentInFlightRef.current = false;
    },
  });

  const handleConfirmDirectAdjustment = () => {
    if (!pendingDirectAdjustment || restockMutation.isPending || adjustmentInFlightRef.current) {
      return;
    }
    adjustmentInFlightRef.current = true;
    restockMutation.mutate(pendingDirectAdjustment);
  };

  const proposeAdjustmentMutation = useMutation({
    mutationFn: ({
      partId,
      delta,
      reason,
      type,
    }: {
      partId: string;
      delta: number;
      reason: string;
      type: StockAdjustmentType;
    }) => fieldpulseApi.requestStockAdjustmentApproval(partId, delta, reason, type),
    onSuccess: (proposal) => {
      showSuccess(
        `Submitted stock adjustment ${proposal.action_id} for Operations Manager / Admin approval.`,
      );
      setEditingPart(null);
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to submit adjustment proposal");
    },
  });

  const requestPartMutation = useMutation({
    mutationFn: (part: InventoryItem) =>
      fieldpulseApi.requestPartForWorkOrder({
        part_id: part.part_id,
        warehouse_location: part.warehouse_location,
        quantity: Number(reqQuantity),
        work_order_id: reqWorkOrderId || undefined,
        reason: reqReason,
      }),
    onSuccess: (proposal) => {
      showSuccess(
        `Created part request ${proposal.action_id}. Review and approve below to reserve stock.`,
      );
      setRequestingPart(null);
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to request spare part");
    },
  });

  const confirmActionMutation = useMutation({
    mutationFn: (actionId: string) => fieldpulseApi.confirmAction(actionId),
    onSuccess: (res) => {
      showSuccess(res.message);
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Approval failed");
    },
  });

  const rejectActionMutation = useMutation({
    mutationFn: (actionId: string) =>
      fieldpulseApi.rejectAction(actionId, "Declined from Inventory Console"),
    onSuccess: (res) => {
      showSuccess(res.message);
      void queryClient.invalidateQueries({ queryKey: ["actions"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Rejection failed");
    },
  });

  const createManagerMutation = useMutation({
    mutationFn: () =>
      fieldpulseApi.createTechnician({
        technician_id: newMgrId.trim().toUpperCase(),
        name: newMgrName.trim(),
        email: newMgrEmail.trim(),
        role: "inventory_manager",
        assigned_hub: newMgrHub,
      }),
    onSuccess: (created) => {
      showSuccess(
        `Added Inventory Manager ${created.name} (${created.technician_id} · ${created.assigned_hub}).`,
      );
      setNewMgrId("");
      setNewMgrName("");
      setNewMgrEmail("");
      void queryClient.invalidateQueries({ queryKey: ["technicians"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to add manager");
    },
  });

  const updateStaffMutation = useMutation({
    mutationFn: ({
      techId,
      role: nextRole,
      hub,
      isActive,
    }: {
      techId: string;
      role?: TechnicianRole;
      hub?: string;
      isActive?: boolean;
    }) =>
      fieldpulseApi.updateTechnician(techId, {
        role: nextRole,
        assigned_hub: hub,
        is_active: isActive,
      }),
    onSuccess: (updated) => {
      showSuccess(
        `Updated ${updated.name} (${updated.technician_id}) -> ${updated.role} @ ${updated.assigned_hub}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["technicians"] });
    },
    onError: (err) => {
      showError(err instanceof Error ? err.message : "Failed to update staff account");
    },
  });

  const exportReportCsv = () => {
    const header = "Part ID,Part Name,Warehouse,Available,Reserved,Min Level,Low Stock\n";
    const rows = items
      .map(
        (i) =>
          `"${i.part_id}","${i.part_name.replace(/"/g, '""')}","${i.warehouse_location}",${i.available_quantity},${i.reserved_quantity},${i.minimum_stock_level},${i.is_low_stock}`,
      )
      .join("\n");
    const blob = new Blob([header + rows], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `fieldpulse-inventory-report-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const downloadCsvTemplate = () => {
    const sample =
      "part_id,part_name,part_description,warehouse_location,available_quantity,minimum_stock_level,hardware_compatibility\n" +
      "PSU-1400W-DELL,1400W Titanium Server PSU,Incoming vendor replenishment batch,HYD,6,2,Dell PowerEdge R750|Dell PowerEdge R740\n" +
      "SFP28-25G-SR,25GbE SFP28 Optical Transceiver,Stock refill shipment,HYD,4,3,Arista 7050X3-48YC12|Cisco Catalyst 9300-48P\n";
    const blob = new Blob([sample], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "fieldpulse-inventory-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  const roleMeta = ROLE_LABELS[role] ?? ROLE_LABELS.technician;

  return (
    <div className="space-y-6">
      {/* Header, Provenance, Filters & Consolidated Action Bar */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold text-slate-900">
              Spare-Part Inventory Management
            </h2>
            <p className="text-sm text-slate-500">
              Role-governed regional warehouse stock, CSV/Excel &amp; simulated ERP batch sync,
              voice entry approvals, and transaction ledger.
            </p>
            <p className="text-[11px] text-slate-500 mt-1">
              Baseline inventory includes seeded demonstration data. External ERP Sync is a
              simulated batch sync (not a live SAP or Oracle integration).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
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

        {/* Single Consolidated Action Bar inside Spare-Part Inventory Management */}
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 shadow-xs">
          {canEditStock && (
            <>
              <Button
                size="sm"
                variant={showIngestion && ingestMethod === "manual" ? "primary" : "secondary"}
                onClick={() => {
                  if (showIngestion && ingestMethod === "manual") {
                    setShowIngestion(false);
                  } else {
                    setIngestMethod("manual");
                    setShowIngestion(true);
                  }
                }}
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Manual Entry
              </Button>
              <Button
                size="sm"
                variant={showIngestion && ingestMethod === "csv_excel" ? "primary" : "secondary"}
                onClick={() => {
                  if (showIngestion && ingestMethod === "csv_excel") {
                    setShowIngestion(false);
                  } else {
                    setIngestMethod("csv_excel");
                    setShowIngestion(true);
                  }
                }}
              >
                <FileSpreadsheet className="h-3.5 w-3.5" />
                Import CSV / Excel
              </Button>
              <Button
                size="sm"
                variant={showIngestion && ingestMethod === "erp" ? "primary" : "secondary"}
                onClick={() => {
                  if (showIngestion && ingestMethod === "erp") {
                    setShowIngestion(false);
                  } else {
                    setIngestMethod("erp");
                    setShowIngestion(true);
                  }
                }}
              >
                <Link2 className="h-3.5 w-3.5" />
                ERP Sync
              </Button>
            </>
          )}
          <Button size="sm" variant="ghost" onClick={exportReportCsv}>
            <Download className="h-3.5 w-3.5 text-slate-700" />
            Export CSV
          </Button>
          <Button
            size="sm"
            variant={showVoiceEntry ? "primary" : "ghost"}
            onClick={() => setShowVoiceEntry((v) => !v)}
          >
            <Mic className="h-3.5 w-3.5" />
            Voice Product Entry
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              navigate(
                `/voice?prompt=${encodeURIComponent(
                  `Check stock availability across warehouses`,
                )}`,
              )
            }
          >
            <Bot className="h-3.5 w-3.5 text-cyan-600" />
            Ask AI Stock
          </Button>
        </div>
      </div>

      {/* Active Access Role Banner */}
      <Card className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Active Access Role
            </span>
            <Badge tone={roleMeta.tone}>{roleMeta.label}</Badge>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">{roleMeta.summary}</p>
        </div>
        {isTechnicianOnly && (
          <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900 shrink-0">
            <Lock className="h-3.5 w-3.5 shrink-0 text-amber-700" />
            <span>
              Read &amp; Request only — technicians cannot directly change warehouse stock quantities.
            </span>
          </div>
        )}
      </Card>

      {actionBanner && (
        <div
          role={actionBanner.tone === "error" ? "alert" : "status"}
          className={
            actionBanner.tone === "error"
              ? "rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800 flex items-center justify-between gap-2"
              : "rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 flex items-center justify-between gap-2"
          }
        >
          <span className="inline-flex items-center gap-2">
            {actionBanner.tone === "error" ? (
              <XCircle className="h-4 w-4 shrink-0 text-rose-600" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            )}
            <span>{actionBanner.text}</span>
          </span>
          <button
            type="button"
            aria-label="Dismiss status message"
            onClick={() => setActionBanner(null)}
            className="opacity-75 hover:opacity-100 cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Voice Message Inventory Entry Panel (All Roles -> Hierarchical Approval) */}
      {showVoiceEntry && (
        <Card className="p-5 border-indigo-200 bg-indigo-50/40 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Mic className="h-4 w-4 text-indigo-600" />
                Enter Product via Voice Message (Requires Above-Designation Approval)
              </h3>
              <p className="text-xs text-slate-600">
                Requests raised by Technician/Lead require Inventory Manager / Operations Manager /
                Admin sign-off. Requests raised by Inventory Manager require Operations Manager / Admin
                sign-off.
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                navigate(
                  `/voice?prompt=${encodeURIComponent(
                    `Add ${voiceQty} units of ${voicePartId} (${voicePartName}) to ${voiceHub} warehouse`,
                  )}`,
                )
              }
            >
              <Mic className="h-3.5 w-3.5" />
              Speak Live in Voice Agent
            </Button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 text-xs">
            <input
              value={voicePartId}
              onChange={(e) => setVoicePartId(e.target.value)}
              placeholder="Part SKU (e.g. PSU-1200W-PLAT)"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
            <input
              value={voicePartName}
              onChange={(e) => setVoicePartName(e.target.value)}
              placeholder="Part Name"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
            <select
              aria-label="Voice entry warehouse"
              value={voiceHub}
              onChange={(e) => setVoiceHub(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            >
              {CITY_HUBS.map((hub) => (
                <option key={hub.code} value={hub.code}>
                  {hub.code} · {hub.city}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              value={voiceQty}
              onChange={(e) => setVoiceQty(Number(e.target.value))}
              placeholder="Qty"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
            <Button
              size="sm"
              disabled={!voicePartId.trim() || voiceQty < 1 || voiceEntryMutation.isPending}
              onClick={() => voiceEntryMutation.mutate()}
            >
              <PlusCircle className="h-3.5 w-3.5" />
              Queue for Approval
            </Button>
          </div>
          <input
            value={voiceMessageText}
            onChange={(e) => setVoiceMessageText(e.target.value)}
            placeholder="Voice transcript note..."
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          />
        </Card>
      )}

      {/* Designation-Wise Above-Designation Inventory Entry Approval Queue */}
      {pendingVoiceEntries.length > 0 && (
        <Card className="p-5 border-indigo-200 bg-indigo-50/30 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-indigo-600" />
              Hierarchical Voice Inventory Approvals ({pendingVoiceEntries.length})
            </h3>
            <Badge tone="indigo">Above-Designation Gate</Badge>
          </div>
          <div className="space-y-2">
            {pendingVoiceEntries.map((act) => {
              const reqRole = String(act.payload?.requested_role ?? "technician");
              const allowedApprovers = Array.isArray(act.payload?.required_approver_roles)
                ? (act.payload.required_approver_roles as string[])
                : getApproverRolesFor(reqRole);
              const canApprove = allowedApprovers.includes(role);
              const canReject = canApprove || act.technician_id === technician?.technician_id;
              return (
                <div
                  key={act.action_id}
                  className="rounded-lg border border-indigo-200 bg-white p-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-900">
                        {act.action_id}
                      </span>
                      <Badge tone="slate">
                        Raised by {act.technician_id} ({reqRole})
                      </Badge>
                      <Badge tone={canApprove ? "emerald" : "amber"}>
                        Approvers: {allowedApprovers.join(" / ")}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-700">{act.read_back_summary}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    {canApprove ? (
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={confirmActionMutation.isPending}
                        onClick={() => confirmActionMutation.mutate(act.action_id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Approve &amp; Add Stock
                      </Button>
                    ) : (
                      <Badge tone="amber">
                        <Lock className="h-3 w-3" />
                        Needs Higher Role ({allowedApprovers.join(" / ")})
                      </Badge>
                    )}
                    {canReject && (
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={rejectActionMutation.isPending}
                        onClick={() => rejectActionMutation.mutate(act.action_id)}
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Operations Manager / Admin: Approve Stock Adjustments Queue */}
      {isOpsOrAdmin && (
        <Card className="p-5 border-amber-200 bg-amber-50/40 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4 text-amber-600" />
              Approve Stock Adjustments ({pendingStockAdjustments.length} Pending)
            </h3>
            <Badge tone={pendingStockAdjustments.length > 0 ? "amber" : "emerald"}>
              {pendingStockAdjustments.length > 0 ? "Action Required" : "All Clear"}
            </Badge>
          </div>
          {pendingStockAdjustments.length === 0 ? (
            <p className="text-xs text-slate-500">
              No pending stock discrepancy or adjustment proposals from Inventory Managers.
            </p>
          ) : (
            <div className="space-y-2">
              {pendingStockAdjustments.map((act) => (
                <div
                  key={act.action_id}
                  className="rounded-lg border border-amber-200 bg-white p-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-900">
                        {act.action_id}
                      </span>
                      <Badge tone="amber">Requested by {act.technician_id}</Badge>
                    </div>
                    <p className="text-xs text-slate-700">{act.read_back_summary}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={confirmActionMutation.isPending}
                      onClick={() => confirmActionMutation.mutate(act.action_id)}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve Adjustment
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={rejectActionMutation.isPending}
                      onClick={() => rejectActionMutation.mutate(act.action_id)}
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Reject
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Pending Part Reservation Requests (Reserve Stock After Approval) */}
      {pendingPartRequests.length > 0 && (
        <Card className="p-5 border-blue-200 bg-blue-50/40 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-blue-600" />
              Pending Spare-Part Reservation Approvals ({pendingPartRequests.length})
            </h3>
            <Badge tone="blue">Approve to Reserve</Badge>
          </div>
          <div className="space-y-2">
            {pendingPartRequests.map((act) => (
              <div
                key={act.action_id}
                className="rounded-lg border border-blue-200 bg-white p-3 flex flex-wrap items-center justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {act.action_id}
                    </span>
                    <Badge tone="indigo">{act.action_type}</Badge>
                  </div>
                  <p className="text-xs text-slate-700">{act.read_back_summary}</p>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={confirmActionMutation.isPending}
                    onClick={() => confirmActionMutation.mutate(act.action_id)}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve &amp; Reserve Stock
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={rejectActionMutation.isPending}
                    onClick={() => rejectActionMutation.mutate(act.action_id)}
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Inventory Manager / Admin: 3-Method Inventory Data Ingestion Panel */}
      {canEditStock && showIngestion && (
        <Card className="p-5 border-emerald-200 bg-emerald-50/30 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <PackagePlus className="h-4 w-4 text-emerald-600" />
              Bring Inventory Data In (Manual · CSV/Excel · External ERP)
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {[
                { key: "manual" as const, label: "Manual Entry", icon: PlusCircle },
                { key: "csv_excel" as const, label: "CSV / Excel Import", icon: FileSpreadsheet },
                { key: "erp" as const, label: "External ERP Sync", icon: Link2 },
              ].map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setIngestMethod(key)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                    ingestMethod === key
                      ? "bg-emerald-600 text-white"
                      : "bg-white border border-slate-200 text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          {ingestMethod === "manual" && (
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
              <input
                value={newPartId}
                onChange={(e) => setNewPartId(e.target.value)}
                placeholder="Part ID (e.g. PSU-1600W)"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2"
              />
              <input
                value={newPartName}
                onChange={(e) => setNewPartName(e.target.value)}
                placeholder="Part Name"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2"
              />
              <select
                aria-label="New part warehouse"
                value={newPartHub}
                onChange={(e) => setNewPartHub(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2"
              >
                {CITY_HUBS.map((hub) => (
                  <option key={hub.code} value={hub.code}>
                    {hub.code} · {hub.city}
                  </option>
                ))}
              </select>
              <div className="flex gap-2">
                <input
                  type="number"
                  min={0}
                  value={newPartQty}
                  onChange={(e) => setNewPartQty(Number(e.target.value))}
                  placeholder="Initial Qty"
                  className="w-1/2 rounded-lg border border-slate-300 bg-white px-3 py-2"
                />
                <input
                  type="number"
                  min={0}
                  value={newPartMin}
                  onChange={(e) => setNewPartMin(Number(e.target.value))}
                  placeholder="Min Level"
                  className="w-1/2 rounded-lg border border-slate-300 bg-white px-3 py-2"
                />
              </div>
              <input
                value={newPartCompat}
                onChange={(e) => setNewPartCompat(e.target.value)}
                placeholder="Compatible models (comma separated)"
                className="md:col-span-2 rounded-lg border border-slate-300 bg-white px-3 py-2"
              />
              <input
                value={newPartDesc}
                onChange={(e) => setNewPartDesc(e.target.value)}
                placeholder="Technical description / notes"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2"
              />
              <Button
                size="sm"
                disabled={!newPartId.trim() || !newPartName.trim() || createPartMutation.isPending}
                onClick={() => createPartMutation.mutate()}
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Save Spare Part
              </Button>
            </div>
          )}

          {ingestMethod === "csv_excel" && (
            <div className="space-y-3 text-xs">
              <p className="text-slate-600">
                Upload an inventory <code>.csv</code>, <code>.xlsx</code>, or <code>.tsv</code>{" "}
                file with columns:{" "}
                <code>part_id, part_name, warehouse_location, available_quantity, minimum_stock_level</code>.
              </p>

              {importError && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
                >
                  <XCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
                  <span>{importError}</span>
                </div>
              )}

              {spreadsheetMutation.isPending && (
                <div
                  role="status"
                  className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-800"
                >
                  Uploading and importing inventory records...
                </div>
              )}

              {importResult && !spreadsheetMutation.isPending && (
                <div
                  role="status"
                  className={
                    importResult.errors.length > 0
                      ? "rounded-lg border border-amber-300 bg-amber-50 px-3 py-2.5 text-xs text-amber-950 space-y-2"
                      : "rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs text-emerald-900 space-y-1.5"
                  }
                >
                  <div className="flex items-start gap-2">
                    {importResult.errors.length > 0 ? (
                      <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-600" />
                    )}
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <p className="font-semibold">
                        {importResult.errors.length > 0
                          ? `Partial import complete (${importResult.source}) — ${importResult.errors.length} ${importResult.errors.length === 1 ? "row" : "rows"} rejected`
                          : `Inventory import complete (${importResult.source})`}
                      </p>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone={importResult.errors.length > 0 ? "amber" : "emerald"}>
                          {importResult.imported_count} imported
                        </Badge>
                        <Badge tone="blue">{importResult.created_count} created</Badge>
                        <Badge tone="indigo">{importResult.updated_count} updated</Badge>
                        {importResult.errors.length > 0 && (
                          <Badge tone="rose">{importResult.errors.length} rejected</Badge>
                        )}
                      </div>
                      {importResult.errors.length > 0 && (
                        <ul className="list-disc pl-4 space-y-0.5 text-amber-900">
                          {importResult.errors.map((rowErr, idx) => (
                            <li key={`${idx}-${rowErr}`}>{rowErr}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </div>
              )}

              <div className="space-y-2">
                <input
                  ref={importFileInputRef}
                  id="inventory-spreadsheet-file-input"
                  type="file"
                  accept=".csv,.xlsx,.tsv"
                  aria-label="Choose CSV, Excel, or TSV File"
                  onChange={handleImportFileChange}
                  className="sr-only"
                />
                <label
                  htmlFor="inventory-spreadsheet-file-input"
                  className="flex items-center justify-between gap-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5 text-xs text-slate-700 hover:border-blue-400 hover:bg-blue-50/40 focus-within:ring-2 focus-within:ring-blue-500 transition-colors cursor-pointer"
                >
                  <span className="inline-flex items-center gap-2 font-semibold text-blue-700">
                    <FileSpreadsheet className="h-3.5 w-3.5" />
                    Choose CSV, Excel, or TSV File
                  </span>
                  <span className="text-[11px] text-slate-500">.csv, .xlsx, or .tsv</span>
                </label>

                {importFile && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileSpreadsheet className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                      <span className="font-medium text-slate-800 truncate">
                        {importFile.name}
                      </span>
                      <Badge tone="slate">{formatSpreadsheetSize(importFile.size)}</Badge>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label="Clear selected spreadsheet"
                      disabled={spreadsheetMutation.isPending}
                      onClick={handleClearImportFile}
                      className="px-2 py-1 text-[11px]"
                    >
                      <X className="h-3 w-3" />
                      Clear
                    </Button>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Button
                  size="sm"
                  disabled={!importFile || spreadsheetMutation.isPending}
                  onClick={handleStartSpreadsheetImport}
                >
                  <Upload className="h-3.5 w-3.5" />
                  {spreadsheetMutation.isPending
                    ? "Uploading & Importing..."
                    : "Upload & Import Sheet"}
                </Button>
                <Button size="sm" variant="secondary" onClick={downloadCsvTemplate}>
                  <Download className="h-3.5 w-3.5" />
                  Download CSV Template
                </Button>
              </div>
            </div>
          )}

          {ingestMethod === "erp" && (
            <div className="space-y-3 text-xs">
              <p className="text-slate-600">
                Simulated batch sync — queues a sample ERP/WMS delivery payload against the local
                backend (not a live SAP or Oracle connection).
              </p>
              <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5">
                <select
                  aria-label="External ERP system"
                  value={erpSystem}
                  onChange={(e) => setErpSystem(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2"
                >
                  <option value="SAP_S4HANA">SAP S/4HANA Material Mgmt</option>
                  <option value="ORACLE_WMS">Oracle Fusion Cloud WMS</option>
                  <option value="NETSUITE_ERP">NetSuite ERP Inventory</option>
                </select>
                <input
                  value={erpBatchPart}
                  onChange={(e) => setErpBatchPart(e.target.value)}
                  placeholder="ERP Part SKU"
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2"
                />
                <input
                  value={erpBatchName}
                  onChange={(e) => setErpBatchName(e.target.value)}
                  placeholder="ERP Item Description"
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2"
                />
                <div className="flex gap-2">
                  <select
                    aria-label="ERP target hub"
                    value={erpBatchHub}
                    onChange={(e) => setErpBatchHub(e.target.value)}
                    className="w-1/2 rounded-lg border border-slate-300 bg-white px-2 py-2"
                  >
                    {CITY_HUBS.map((hub) => (
                      <option key={hub.code} value={hub.code}>
                        {hub.code}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    value={erpBatchQty}
                    onChange={(e) => setErpBatchQty(Number(e.target.value))}
                    className="w-1/2 rounded-lg border border-slate-300 bg-white px-2 py-2"
                  />
                </div>
                <Button
                  size="sm"
                  disabled={!erpBatchPart.trim() || erpBatchQty < 1 || erpSyncMutation.isPending}
                  onClick={() => erpSyncMutation.mutate()}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Sync ERP Batch
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Dropdown Compatibility Explorer, Permutations & Stock Check (+ Ask AI Shortcut) */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Auto-Read Compatibility &amp; Stock Check
            </h3>
            <p className="text-[11px] text-slate-500">
              Pick a spare part, hardware model, or hub from the dropdowns to inspect all available
              permutations and combinations ({compatibilityPermutations.length} matching).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setShowAllPermutations((prev) => !prev)}
            >
              {showAllPermutations
                ? `Hide Combinations (${compatibilityPermutations.length})`
                : `View All Combinations (${compatibilityPermutations.length})`}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                navigate(
                  `/voice?prompt=${encodeURIComponent(
                    `Check stock availability for ${checkPartId || "all spare parts"} compatible with ${checkModel || "any hardware model"}${activeCheckHub ? ` in ${activeCheckHub} warehouse` : ""}`,
                  )}`,
                )
              }
            >
              <Bot className="h-3.5 w-3.5 text-indigo-600" />
              Ask AI to Check Stock
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
          <div>
            <label
              htmlFor="compat-part-select"
              className="block text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1"
            >
              Spare Part SKU
            </label>
            <select
              id="compat-part-select"
              aria-label="Select spare part"
              value={checkPartId}
              onChange={(e) => setCheckPartId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800"
            >
              <option value="">All Spare Parts ({distinctPartOptions.length} SKUs)</option>
              {distinctPartOptions.map(([partId, partName]) => (
                <option key={partId} value={partId}>
                  {partId} — {partName}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="compat-model-select"
              className="block text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1"
            >
              Hardware Model
            </label>
            <select
              id="compat-model-select"
              aria-label="Select hardware model"
              value={checkModel}
              onChange={(e) => setCheckModel(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800"
            >
              <option value="">All Hardware Models ({distinctModelOptions.length})</option>
              {distinctModelOptions.map((model) => (
                <option key={model} value={model}>
                  {model}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="compat-hub-select"
              className="block text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1"
            >
              Warehouse Hub
            </label>
            <select
              id="compat-hub-select"
              aria-label="Select check hub"
              value={checkHub}
              onChange={(e) => setCheckHub(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800"
            >
              <option value="">
                {warehouseFilter ? `Header Filter (${warehouseFilter})` : "All Warehouse Hubs"}
              </option>
              {CITY_HUBS.map((hub) => (
                <option key={hub.code} value={hub.code}>
                  {hub.code} — {hub.city}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end gap-2">
            <Button size="sm" className="flex-1" onClick={() => checkMutation.mutate(undefined)}>
              <RefreshCw className="h-3.5 w-3.5" />
              Check Availability
            </Button>
            {(checkPartId || checkModel || checkHub) && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setCheckPartId("");
                  setCheckModel("");
                  setCheckHub("");
                  setCheckResult(null);
                }}
              >
                Reset
              </Button>
            )}
          </div>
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

        {showAllPermutations && (
          <div className="rounded-lg border border-slate-200 overflow-hidden">
            <div className="bg-slate-50 px-3 py-2 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-slate-700">
              <span>
                Compatible Permutations &amp; Combinations ({compatibilityPermutations.length} rows
                across {distinctPartOptions.length} SKUs × {distinctModelOptions.length} hardware
                models)
              </span>
              <span className="text-slate-500 font-normal">
                Click any combination to verify live stock or request for a work order
              </span>
            </div>
            {compatibilityPermutations.length === 0 ? (
              <div className="p-4 text-xs text-slate-500 text-center">
                No matching Part × Hardware Model × Hub combination found for the current dropdown
                filters. Click Reset to view all permutations.
              </div>
            ) : (
              <div className="max-h-64 overflow-y-auto divide-y divide-slate-100">
                {compatibilityPermutations.map(({ key, item, model }) => (
                  <div
                    key={key}
                    className={`px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2 ${
                      item.is_low_stock ? "bg-amber-50/50" : "bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <span className="font-mono font-semibold text-slate-900">{item.part_id}</span>
                      <span className="text-slate-600">{item.part_name}</span>
                      <span className="text-slate-400">×</span>
                      <Badge tone="blue">{model}</Badge>
                      <Badge tone="slate">
                        {item.warehouse_location} · {getHubCityName(item.warehouse_location)}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={item.is_low_stock ? "amber" : "emerald"}>
                        {item.available_quantity} avail / {item.reserved_quantity} res
                        {item.is_low_stock ? " · Low" : ""}
                      </Badge>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setCheckPartId(item.part_id);
                          setCheckModel(model);
                          setCheckHub(item.warehouse_location);
                          checkMutation.mutate({
                            partId: item.part_id,
                            model,
                            hub: item.warehouse_location,
                          });
                        }}
                      >
                        Verify
                      </Button>
                      {!canEditStock && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => setRequestingPart(item)}
                        >
                          Request
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      {/* Inventory Manager: Inline Stock Delivery / Quantity / Discrepancy Editor */}
      {canEditStock && editingPart && (
        <Card className="p-5 border-emerald-200 bg-emerald-50/30 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Truck className="h-4 w-4 text-emerald-600" />
              Manage Stock: {editingPart.part_id} ({editingPart.warehouse_location} · Current:{" "}
              {editingPart.available_quantity} avail)
            </h3>
            <button
              type="button"
              onClick={() => setEditingPart(null)}
              className="text-xs text-slate-500 hover:text-slate-800 cursor-pointer"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
            <select
              aria-label="Stock operation type"
              value={adjType}
              onChange={(e) => setAdjType(e.target.value as StockAdjustmentType)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            >
              <option value="delivery">Record Incoming Delivery (+Qty)</option>
              <option value="quantity_update">Update Quantity (+/-)</option>
              <option value="discrepancy">Correct Stock Discrepancy (+/-)</option>
            </select>
            <input
              type="number"
              value={adjDelta}
              onChange={(e) => setAdjDelta(Number(e.target.value))}
              placeholder="Quantity delta (e.g. 5 or -1)"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
            <input
              value={adjReason}
              onChange={(e) => setAdjReason(e.target.value)}
              placeholder="Reason / Delivery Chalan / Audit Note"
              className="md:col-span-2 rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              disabled={!adjReason.trim() || adjDelta === 0 || restockMutation.isPending}
              onClick={() =>
                setPendingDirectAdjustment({
                  partId: editingPart.part_id,
                  warehouse: editingPart.warehouse_location,
                  delta: adjDelta,
                  reason: adjReason,
                  type: adjType,
                })
              }
            >
              <PlusCircle className="h-3.5 w-3.5" />
              Apply Stock Change Now
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={!adjReason.trim() || adjDelta === 0 || proposeAdjustmentMutation.isPending}
              onClick={() =>
                proposeAdjustmentMutation.mutate({
                  partId: editingPart.part_id,
                  delta: adjDelta,
                  reason: adjReason,
                  type: adjType,
                })
              }
            >
              <ClipboardCheck className="h-3.5 w-3.5" />
              Submit Adjustment for Ops Approval
            </Button>
          </div>
        </Card>
      )}

      {/* Field Technician: Inline Request Spare Part for Work Order */}
      {requestingPart && (
        <Card className="p-5 border-blue-200 bg-blue-50/40 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Package className="h-4 w-4 text-blue-600" />
              Request {requestingPart.part_id} ({requestingPart.warehouse_location}) for Work Order
            </h3>
            <button
              type="button"
              onClick={() => setRequestingPart(null)}
              className="text-xs text-slate-500 hover:text-slate-800 cursor-pointer"
            >
              Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <select
              aria-label="Target work order"
              value={reqWorkOrderId}
              onChange={(e) => setReqWorkOrderId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            >
              <option value="">General Hub Work Order</option>
              {workOrders.map((wo) => (
                <option key={wo.work_order_id} value={wo.work_order_id}>
                  {wo.work_order_id} · {wo.rack_id} ({wo.status})
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              max={requestingPart.available_quantity}
              value={reqQuantity}
              onChange={(e) => setReqQuantity(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
            <input
              value={reqReason}
              onChange={(e) => setReqReason(e.target.value)}
              placeholder="Replacement justification"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            />
          </div>
          <Button
            size="sm"
            disabled={requestPartMutation.isPending || requestingPart.available_quantity < reqQuantity}
            onClick={() => requestPartMutation.mutate(requestingPart)}
          >
            <ArrowDown className="h-3.5 w-3.5" />
            Submit Part Request (Requires Approval Before Reserve)
          </Button>
        </Card>
      )}

      {/* Total Count of Stocks Available in Each Hub */}
      <Card className="p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
            <Warehouse className="h-3.5 w-3.5 text-blue-600" />
            Total Available Stock per Hub
          </h3>
          {warehouseFilter && (
            <button
              type="button"
              onClick={() => updateInventoryFilters("", lowStockOnly)}
              className="text-xs font-medium text-blue-600 hover:underline cursor-pointer"
            >
              Show All {CITY_HUBS.length} Hubs
            </button>
          )}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
          {hubTotals.map((hub) => {
            const active = warehouseFilter.toUpperCase() === hub.code;
            return (
              <button
                key={hub.code}
                type="button"
                onClick={() => updateInventoryFilters(active ? "" : hub.code, lowStockOnly)}
                className={`rounded-lg border p-2.5 text-left transition-colors cursor-pointer ${
                  active
                    ? "border-blue-500 bg-blue-50"
                    : hub.lowCount > 0
                      ? "border-amber-300 bg-amber-50/50 hover:bg-amber-50"
                      : "border-slate-200 bg-slate-50 hover:bg-slate-100"
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-xs font-bold text-slate-900">{hub.code}</span>
                  {hub.lowCount > 0 && (
                    <Badge tone="amber">{hub.lowCount} Low</Badge>
                  )}
                </div>
                <p className="text-[11px] text-slate-500 truncate">{hub.city}</p>
                <p className="text-sm font-mono font-bold text-blue-700 mt-1">
                  {hub.availableUnits} units
                </p>
                <p className="text-[10px] text-slate-500">{hub.skuCount} SKUs</p>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Yellow Warning Banner When Low Stock Components Exist */}
      {lowStockItems.length > 0 && (
        <div
          role="alert"
          className="rounded-xl border-2 border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950 flex flex-wrap items-center justify-between gap-2"
        >
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            <span>
              <strong>Low Stock Warning:</strong> {lowStockItems.length} component(s) are at or
              below minimum stock threshold (
              {lowStockItems
                .slice(0, 4)
                .map((i) => `${i.part_id}: ${i.available_quantity}`)
                .join(", ")}
              {lowStockItems.length > 4 ? "..." : ""}).
            </span>
          </div>
          {!lowStockOnly && (
            <button
              type="button"
              onClick={() => updateInventoryFilters(warehouseFilter, true)}
              className="rounded-md bg-amber-200/80 hover:bg-amber-300 px-2.5 py-1 text-[11px] font-semibold text-amber-950 cursor-pointer"
            >
              Filter Low Stock
            </button>
          )}
        </div>
      )}

      {/* Inventory Table */}
      <Card className="p-5 space-y-4 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              aria-label="Search inventory"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search part ID, name, or description..."
              className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div className="flex items-center gap-2 text-xs">
            <label htmlFor="inventory-sort-select" className="text-slate-500 font-medium">
              Sort:
            </label>
            <select
              id="inventory-sort-select"
              aria-label="Sort inventory"
              value={sortBy}
              onChange={(e) =>
                setSortBy(
                  e.target.value as
                    | "part_id"
                    | "available_asc"
                    | "available_desc"
                    | "reserved_desc"
                    | "low_stock",
                )
              }
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="part_id">Part ID (A–Z)</option>
              <option value="available_desc">Available (High–Low)</option>
              <option value="available_asc">Available (Low–High)</option>
              <option value="reserved_desc">Reserved (High–Low)</option>
              <option value="low_stock">Low Stock First</option>
            </select>
          </div>
        </div>

        {itemsLoading ? (
          <p className="text-xs text-slate-500 py-6 text-center">
            Loading spare-part inventory...
          </p>
        ) : itemsIsError ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
          >
            <span>
              Unable to load inventory:{" "}
              {itemsError instanceof Error ? itemsError.message : "Request failed"}
            </span>
            <Button
              size="sm"
              variant="secondary"
              disabled={itemsFetching}
              onClick={() => void refetchItems()}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${itemsFetching ? "animate-spin" : ""}`} />
              {itemsFetching ? "Retrying..." : "Retry"}
            </Button>
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500 space-y-2">
            <p>No spare parts match your current search or filters.</p>
            {(searchQuery || warehouseFilter || lowStockOnly || partFilter) && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setSearchQuery("");
                  updateInventoryFilters("", false, "");
                }}
              >
                Clear Search &amp; Filters
              </Button>
            )}
          </div>
        ) : (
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
                <tr
                  key={item.part_id}
                  className={item.is_low_stock ? "bg-amber-50/70" : undefined}
                >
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
                      <Badge tone="amber">
                        <AlertTriangle className="h-3 w-3" />
                        Low Stock Warning
                      </Badge>
                    ) : (
                      <Badge tone="emerald">
                        <CheckCircle2 className="h-3 w-3" />
                        Healthy
                      </Badge>
                    )}
                  </td>
                  <td className="py-3 text-right space-x-2 whitespace-nowrap">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={item.available_quantity < 1}
                      onClick={() => {
                        setRequestingPart(item);
                        setReqQuantity(1);
                      }}
                    >
                      <Package className="h-3.5 w-3.5" />
                      Request Part
                    </Button>
                    {canEditStock && (
                      <>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setEditingPart(item);
                            setAdjType("delivery");
                            setAdjDelta(2);
                            setAdjReason("Incoming delivery logged");
                          }}
                        >
                          <Truck className="h-3.5 w-3.5" />
                          Edit Stock
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={restockMutation.isPending}
                          onClick={() =>
                            setPendingDirectAdjustment({
                              partId: item.part_id,
                              warehouse: item.warehouse_location,
                              delta: 2,
                              reason: "Warehouse replenishment (+2)",
                              type: "delivery",
                            })
                          }
                        >
                          <PlusCircle className="h-3.5 w-3.5" />
                          +2
                        </Button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {/* Operations Manager / Inventory Manager: Cross-Warehouse & Inventory Report */}
      {canEditStock && inventoryReport && (
        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Warehouse className="h-4 w-4 text-indigo-600" />
                All Warehouses &amp; Inventory Health Report
              </h3>
              <p className="text-xs text-slate-500">
                {inventoryReport.total_skus} SKUs · {inventoryReport.total_available_units}{" "}
                available · {inventoryReport.total_reserved_units} reserved ·{" "}
                {inventoryReport.total_low_stock} low stock ·{" "}
                {inventoryReport.recent_movements_count} logged movements
              </p>
            </div>
            <Button size="sm" variant="secondary" onClick={exportReportCsv}>
              <Download className="h-3.5 w-3.5" />
              Export Inventory CSV Report
            </Button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
            {inventoryReport.warehouses.map((wh) => (
              <button
                key={wh.warehouse}
                type="button"
                onClick={() => updateInventoryFilters(wh.warehouse, false)}
                className="text-left rounded-lg border border-slate-200 bg-slate-50 hover:border-blue-400 hover:bg-blue-50/40 p-3 transition-colors cursor-pointer"
              >
                <p className="text-xs font-bold text-slate-900">
                  {wh.warehouse} · {wh.city}
                </p>
                <p className="text-[11px] text-slate-600 mt-1">
                  {wh.total_skus} SKUs · {wh.available_units} avail
                </p>
                <p className="text-[11px] text-amber-700">
                  {wh.reserved_units} reserved · {wh.low_stock_count} low
                </p>
              </button>
            ))}
          </div>
        </Card>
      )}

      {/* Operations Manager / Admin: Manage Inventory Managers & Team Roster */}
      {isOpsOrAdmin && (
        <Card className="p-5 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <UserCog className="h-4 w-4 text-amber-600" />
            Manage Inventory Managers &amp; Hub Personnel
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-2 text-xs">
            <input
              value={newMgrId}
              onChange={(e) => setNewMgrId(e.target.value)}
              placeholder="Staff ID (e.g. INV-203)"
              className="rounded-lg border border-slate-300 px-3 py-2"
            />
            <input
              value={newMgrName}
              onChange={(e) => setNewMgrName(e.target.value)}
              placeholder="Full Name"
              className="rounded-lg border border-slate-300 px-3 py-2"
            />
            <input
              value={newMgrEmail}
              onChange={(e) => setNewMgrEmail(e.target.value)}
              placeholder="Email address"
              className="rounded-lg border border-slate-300 px-3 py-2"
            />
            <select
              aria-label="Manager hub assignment"
              value={newMgrHub}
              onChange={(e) => setNewMgrHub(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            >
              {CITY_HUBS.map((hub) => (
                <option key={hub.code} value={hub.code}>
                  {hub.code} · {hub.city}
                </option>
              ))}
            </select>
            <Button
              size="sm"
              disabled={
                !newMgrId.trim() ||
                !newMgrName.trim() ||
                !newMgrEmail.trim() ||
                createManagerMutation.isPending
              }
              onClick={() => createManagerMutation.mutate()}
            >
              <UserPlus className="h-3.5 w-3.5" />
              Add Inventory Manager
            </Button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Hub</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Manage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {staffList.map((member) => (
                  <tr key={member.technician_id}>
                    <td className="py-2 pr-3 font-mono font-semibold">{member.technician_id}</td>
                    <td className="py-2 pr-3">{member.name}</td>
                    <td className="py-2 pr-3">
                      <select
                        aria-label={`Role for ${member.technician_id}`}
                        value={member.role}
                        onChange={(e) =>
                          updateStaffMutation.mutate({
                            techId: member.technician_id,
                            role: e.target.value as TechnicianRole,
                          })
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                      >
                        <option value="technician">Field Technician</option>
                        <option value="inventory_manager">Inventory Manager</option>
                        <option value="operations_manager">Operations Manager</option>
                        <option value="lead_engineer">Lead Engineer</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="py-2 pr-3">
                      <select
                        aria-label={`Hub for ${member.technician_id}`}
                        value={member.assigned_hub}
                        onChange={(e) =>
                          updateStaffMutation.mutate({
                            techId: member.technician_id,
                            hub: e.target.value,
                          })
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                      >
                        {CITY_HUBS.map((hub) => (
                          <option key={hub.code} value={hub.code}>
                            {hub.code}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-2 pr-3">
                      <Badge tone={member.is_active ? "emerald" : "rose"}>
                        {member.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </td>
                    <td className="py-2 text-right">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          updateStaffMutation.mutate({
                            techId: member.technician_id,
                            isActive: !member.is_active,
                          })
                        }
                      >
                        {member.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Stock Movement History */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-bold text-slate-900">
          Stock Movement History
        </h3>
        {txLoading ? (
          <p className="text-xs text-slate-500 py-4">Loading stock movement history...</p>
        ) : txIsError ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
          >
            <span>
              Unable to load stock movement history:{" "}
              {txError instanceof Error ? txError.message : "Request failed"}
            </span>
            <Button
              size="sm"
              variant="secondary"
              disabled={txFetching}
              onClick={() => void refetchTx()}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${txFetching ? "animate-spin" : ""}`} />
              {txFetching ? "Retrying..." : "Retry"}
            </Button>
          </div>
        ) : transactions.length === 0 ? (
          <p className="text-xs text-slate-500 py-4">
            No stock movements recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">TX ID</th>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Part ID</th>
                  <th className="py-2 pr-3">Warehouse</th>
                  <th className="py-2 pr-3">Delta Avail</th>
                  <th className="py-2 pr-3">Delta Reserved</th>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2 pr-3">Reason</th>
                  <th className="py-2 pr-3">Reference</th>
                  <th className="py-2">By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {transactions.map((tx) => {
                  const sourceMeta = deriveTxSource(tx.reason, tx.reference_id);
                  return (
                    <tr key={tx.transaction_id}>
                      <td className="py-2 pr-3 font-mono">{tx.transaction_id}</td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                        {tx.created_at ? new Date(tx.created_at).toLocaleString() : "—"}
                      </td>
                      <td className="py-2 pr-3 font-semibold">{tx.part_id}</td>
                      <td className="py-2 pr-3 font-semibold">{tx.warehouse_location}</td>
                      <td className="py-2 pr-3 font-mono">{tx.delta_available}</td>
                      <td className="py-2 pr-3 font-mono">{tx.delta_reserved}</td>
                      <td className="py-2 pr-3">
                        {sourceMeta ? (
                          <Badge tone={sourceMeta.tone}>{sourceMeta.label}</Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-2 pr-3">{tx.reason}</td>
                      <td className="py-2 pr-3 font-mono">{tx.reference_id}</td>
                      <td className="py-2">{tx.performed_by}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {pendingDirectAdjustment && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-stock-adj-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <Card className="w-full max-w-md p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 id="confirm-stock-adj-title" className="text-base font-bold text-slate-900">
                  Confirm Direct Stock Adjustment
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  This confirms your immediate stock edit (not an Operations Manager or Admin
                  approval workflow).
                </p>
              </div>
              <button
                type="button"
                aria-label="Close stock adjustment confirmation"
                disabled={restockMutation.isPending}
                onClick={() => setPendingDirectAdjustment(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
              <p>
                <span className="text-slate-500">Part ID:</span>{" "}
                <strong className="font-mono text-slate-900">
                  {pendingDirectAdjustment.partId}
                </strong>
              </p>
              <p>
                <span className="text-slate-500">Warehouse:</span>{" "}
                <strong className="text-slate-900">{pendingDirectAdjustment.warehouse}</strong>
              </p>
              <p>
                <span className="text-slate-500">Quantity Change:</span>{" "}
                <strong className="font-mono text-blue-700">
                  {pendingDirectAdjustment.delta > 0
                    ? `+${pendingDirectAdjustment.delta}`
                    : pendingDirectAdjustment.delta}
                </strong>
              </p>
              <p>
                <span className="text-slate-500">Reason:</span>{" "}
                <span className="text-slate-700">{pendingDirectAdjustment.reason}</span>
              </p>
            </div>

            <div className="flex items-center justify-end gap-2">
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={restockMutation.isPending}
                onClick={() => setPendingDirectAdjustment(null)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={restockMutation.isPending}
                onClick={handleConfirmDirectAdjustment}
              >
                {restockMutation.isPending ? "Applying..." : "Confirm Stock Update"}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
