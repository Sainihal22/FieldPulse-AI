import { apiFetch } from "./apiClient";
import type {
  ActionExecutionResult,
  AssetItem,
  AuditLog,
  DashboardActivity,
  DashboardSummary,
  InventoryCheckResult,
  InventoryItem,
  InventoryTransaction,
  KnowledgeChunk,
  KnowledgeDocument,
  KnowledgeSearchResponse,
  PendingAction,
  RecordedConversationMessage,
  TelemetrySummary,
  TokenResponse,
  VoiceSessionRecord,
  WorkOrder,
  WorkOrderStatus,
} from "@/types/api";
import type { HealthResponse } from "@/types/common";

export const fieldpulseApi = {
  health: () => apiFetch<HealthResponse>("/health"),

  login: (identifier: string, password: string) =>
    apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    }),

  demoLogin: (technician_id = "TECH-101") =>
    apiFetch<TokenResponse>("/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ technician_id }),
    }),

  logout: () => apiFetch<{ status: string }>("/auth/logout", { method: "POST" }),

  dashboardSummary: () => apiFetch<DashboardSummary>("/dashboard/summary"),
  dashboardActivity: () => apiFetch<DashboardActivity>("/dashboard/activity"),

  listAssets: (rackId?: string) =>
    apiFetch<AssetItem[]>(rackId ? `/assets?rack_id=${encodeURIComponent(rackId)}` : "/assets"),

  listInventory: (warehouse?: string, lowStockOnly = false) => {
    const params = new URLSearchParams();
    if (warehouse) params.set("warehouse", warehouse);
    if (lowStockOnly) params.set("low_stock_only", "true");
    const qs = params.toString();
    return apiFetch<InventoryItem[]>(qs ? `/inventory?${qs}` : "/inventory");
  },

  listInventoryTransactions: (partId?: string) =>
    apiFetch<InventoryTransaction[]>(
      partId ? `/inventory/transactions?part_id=${encodeURIComponent(partId)}` : "/inventory/transactions",
    ),

  checkInventory: (payload: {
    part_id?: string;
    query?: string;
    warehouse_location?: string;
    hardware_model?: string;
    required_quantity?: number;
  }) =>
    apiFetch<InventoryCheckResult>("/inventory/check", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reserveInventory: (payload: {
    part_id: string;
    warehouse_location: string;
    quantity: number;
    work_order_id?: string;
    idempotency_key: string;
  }) =>
    apiFetch("/inventory/reservations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adjustStock: (partId: string, delta_available: number, reason: string) =>
    apiFetch<InventoryItem>(`/inventory/${encodeURIComponent(partId)}/stock`, {
      method: "PATCH",
      body: JSON.stringify({ delta_available, reason }),
    }),

  listWorkOrders: (status?: string) =>
    apiFetch<WorkOrder[]>(status ? `/work-orders?status=${encodeURIComponent(status)}` : "/work-orders"),

  createWorkOrder: (payload: {
    rack_id: string;
    asset_id: string;
    issue_description: string;
    diagnosed_issue: string;
    recommended_action: string;
    required_spare_part: string;
    quantity: number;
    warehouse: string;
    idempotency_key: string;
  }) =>
    apiFetch<WorkOrder>("/work-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateWorkOrder: (
    workOrderId: string,
    payload: { status?: WorkOrderStatus; technician_id?: string; recommended_action?: string },
  ) =>
    apiFetch<WorkOrder>(`/work-orders/${encodeURIComponent(workOrderId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listDocuments: () => apiFetch<KnowledgeDocument[]>("/knowledge/documents"),

  getDocument: (documentId: string) =>
    apiFetch<{ document: KnowledgeDocument; chunks: KnowledgeChunk[] }>(
      `/knowledge/documents/${encodeURIComponent(documentId)}`,
    ),

  uploadDocument: (file: File, title: string, category: KnowledgeDocument["category"]) => {
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    form.append("category", category);
    return apiFetch<KnowledgeDocument>("/knowledge/upload", {
      method: "POST",
      body: form,
    });
  },

  searchKnowledge: (payload: {
    query: string;
    rack_id?: string;
    hardware_model?: string;
    top_k?: number;
  }) =>
    apiFetch<KnowledgeSearchResponse>("/knowledge/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPendingActions: (status?: string) =>
    apiFetch<PendingAction[]>(status ? `/actions?status=${encodeURIComponent(status)}` : "/actions"),

  confirmAction: (actionId: string, session_id?: string) =>
    apiFetch<ActionExecutionResult>(`/actions/${encodeURIComponent(actionId)}/confirm`, {
      method: "POST",
      body: JSON.stringify({ session_id, source: "ui" }),
    }),

  rejectAction: (actionId: string, reason = "Rejected by technician in console") =>
    apiFetch<ActionExecutionResult>(`/actions/${encodeURIComponent(actionId)}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason, source: "ui" }),
    }),

  listAuditLogs: (limit = 100) => apiFetch<AuditLog[]>(`/audit-logs?limit=${limit}`),
  getTelemetry: () => apiFetch<TelemetrySummary>("/telemetry"),

  listVoiceSessions: () => apiFetch<VoiceSessionRecord[]>("/voice/sessions"),

  getVoiceSessionMessages: (sessionId: string) =>
    apiFetch<RecordedConversationMessage[]>(
      `/voice/sessions/${encodeURIComponent(sessionId)}/messages`,
    ),
};
