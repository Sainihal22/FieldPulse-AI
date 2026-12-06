export type TechnicianRole =
  | "technician"
  | "inventory_manager"
  | "operations_manager"
  | "lead_engineer"
  | "admin";

export type StockAdjustmentType = "quantity_update" | "delivery" | "discrepancy";

export interface TechnicianProfile {
  technician_id: string;
  name: string;
  email: string;
  role: TechnicianRole;
  assigned_hub: string;
  preferred_languages: string[];
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  technician: TechnicianProfile;
}

export interface AssetItem {
  asset_id: string;
  rack_id: string;
  site_hub: string;
  hardware_model: string;
  serial_number: string;
  status: "operational" | "fault_reported" | "maintenance" | "decommissioned";
  primary_psu_part_id: string | null;
  metadata: Record<string, unknown>;
  updated_at: string;
}

export interface InventoryItem {
  part_id: string;
  part_name: string;
  part_description: string;
  hardware_compatibility: string[];
  warehouse_location: string;
  available_quantity: number;
  reserved_quantity: number;
  minimum_stock_level: number;
  is_low_stock: boolean;
  last_updated: string;
}

export interface InventoryCheckResult {
  found: boolean;
  sufficient_stock: boolean;
  compatible: boolean;
  items: InventoryItem[];
  message: string;
}

export interface InventoryTransaction {
  transaction_id: string;
  part_id: string;
  warehouse_location: string;
  delta_available: number;
  delta_reserved: number;
  reason: string;
  reference_id: string;
  performed_by: string;
  created_at: string;
}

export type WorkOrderStatus =
  | "open"
  | "assigned"
  | "in_progress"
  | "completed"
  | "cancelled";

export interface WorkOrder {
  work_order_id: string;
  technician_id: string;
  incident_id: string | null;
  rack_id: string;
  asset_id: string;
  issue_description: string;
  diagnosed_issue: string;
  recommended_action: string;
  required_spare_part: string;
  quantity: number;
  warehouse: string;
  status: WorkOrderStatus;
  created_at: string;
  confirmation_timestamp: string | null;
  audit_reference: string;
  idempotency_key: string;
  age_hours?: number;
  escalation_level?: "none" | "warning" | "critical";
  escalation_message?: string | null;
  notify_admin?: boolean;
}

export type KnowledgeDocumentCategory =
  | "sop"
  | "hardware_manual"
  | "network_doc"
  | "rca"
  | "technical_manual"
  | "incident_report"
  | "maintenance_checklist"
  | "safety_guideline"
  | "inventory_catalogue"
  | "warranty_agreement"
  | "network_diagram"
  | "troubleshooting_faq";

export interface KnowledgeDocument {
  document_id: string;
  document_name: string;
  title: string;
  category: KnowledgeDocumentCategory;
  mime_type: string;
  file_size_bytes: number;
  total_pages: number;
  storage_uri: string;
  is_demo_seeded: boolean;
  uploaded_by: string;
  created_at: string;
}

export interface KnowledgeDocumentDeleteResponse {
  status: string;
  document_id: string;
  title: string;
  category: KnowledgeDocumentCategory;
  storage_cleaned: boolean;
  audit_id: string;
  message: string;
}

export interface KnowledgeChunk {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  section_title: string;
  content: string;
  relevance_score: number;
}

export interface IncidentTicket {
  incident_id: string;
  rack_id: string | null;
  hardware_model: string;
  symptom: string;
  root_cause: string;
  resolution_steps: string;
  replaced_part_id: string | null;
  resolution_time_minutes: number | null;
  source_system: string;
  created_at: string;
  relevance_score?: number;
}

export interface KnowledgeSearchResponse {
  query: string;
  normalized_english_query: string;
  passages: KnowledgeChunk[];
  related_incidents: IncidentTicket[];
  rag_latency_ms: number;
  found: boolean;
}

export interface PendingAction {
  action_id: string;
  session_id: string;
  technician_id: string;
  action_type: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  read_back_summary: string;
  status: "PENDING" | "CONFIRMED" | "REJECTED" | "EXPIRED" | "SUPERSEDED";
  idempotency_key: string;
  created_at: string;
  expires_at: string;
  resolved_at: string | null;
  resolution_source: string | null;
}

export interface WarehouseSummary {
  warehouse: string;
  city: string;
  total_skus: number;
  available_units: number;
  reserved_units: number;
  low_stock_count: number;
}

export interface InventoryReport {
  total_skus: number;
  total_available_units: number;
  total_reserved_units: number;
  total_low_stock: number;
  recent_movements_count: number;
  warehouses: WarehouseSummary[];
}

export interface InventoryImportResult {
  source: string;
  imported_count: number;
  created_count: number;
  updated_count: number;
  errors: string[];
  items: InventoryItem[];
}

export interface ActionExecutionResult {
  action: PendingAction;
  executed: boolean;
  work_order_id: string | null;
  reservation_id: string | null;
  audit_id: string | null;
  audit_hash: string | null;
  message: string;
}

export interface AuditLog {
  audit_id: string;
  session_id: string | null;
  technician_id: string;
  user_query: string | null;
  detected_language: string | null;
  retrieved_documents: Array<Record<string, unknown>>;
  citations: string[];
  tools_invoked: string[];
  tool_execution_status: string;
  proposed_operation: Record<string, unknown> | null;
  confirmation_status: string;
  final_db_changes: Record<string, unknown> | null;
  ai_latency_ms: number;
  rag_latency_ms: number;
  inventory_latency_ms: number;
  work_order_latency_ms: number;
  total_latency_ms: number;
  error_details: string | null;
  audit_hash: string;
  previous_hash: string;
  created_at: string;
}

export interface TelemetrySummary {
  total_events: number;
  avg_ai_latency_ms: number;
  avg_rag_latency_ms: number;
  avg_inventory_latency_ms: number;
  avg_work_order_latency_ms: number;
  avg_total_latency_ms: number;
  confirmed_actions: number;
  rejected_actions: number;
  recent_samples: Array<Record<string, unknown>>;
}

export interface ProductConsumptionMetric {
  part_id: string;
  part_name: string;
  units_used: number;
  work_order_count: number;
  completed_units: number;
  active_units: number;
  primary_hub: string;
}

export interface CityDemandMetric {
  hub: string;
  city: string;
  work_orders: number;
  units_consumed: number;
  inventory_parts: number;
  available_units: number;
  low_stock_parts: number;
}

export interface WorkOrderEscalation {
  work_order_id: string;
  rack_id: string;
  warehouse: string;
  city: string;
  technician_id: string;
  status: WorkOrderStatus;
  age_hours: number;
  escalation_level: "warning" | "critical";
  escalation_message: string;
  notify_admin: boolean;
}

export interface DashboardSummary {
  total_work_orders: number;
  open_work_orders: number;
  completed_work_orders: number;
  pending_confirmations: number;
  available_spare_parts: number;
  low_stock_components: number;
  active_voice_sessions: number;
  avg_ai_response_latency_ms: number;
  voice_session_status: string;
  work_orders_by_status: Array<{ status: string; count: number }>;
  inventory_by_part: Array<{
    part_id: string;
    available: number;
    reserved: number;
    minimum: number;
    warehouse?: string;
  }>;
  active_hubs_count?: number;
  total_units_consumed?: number;
  top_used_part?: string | null;
  top_used_part_units?: number;
  top_consumed_products?: ProductConsumptionMetric[];
  demand_by_city?: CityDemandMetric[];
  escalated_work_orders_count?: number;
  critical_escalations_count?: number;
  escalations?: WorkOrderEscalation[];
}

export interface DashboardActivity {
  recent_activities: Array<{
    id: string;
    technician_id: string;
    summary: string;
    category: string;
    status: string;
    latency_ms: number;
    timestamp: string;
  }>;
  recent_incidents: IncidentTicket[];
  latency_series: Array<Record<string, unknown>>;
}

export type VoiceUiState =
  | "idle"
  | "connecting"
  | "listening"
  | "processing"
  | "retrieving_knowledge"
  | "checking_inventory"
  | "speaking"
  | "awaiting_confirmation"
  | "executing_action"
  | "completed"
  | "error";

export interface VoiceTranscriptEntry {
  id: string;
  speaker: "technician" | "ai" | "system";
  text: string;
  language: string;
  wasInterrupted?: boolean;
  isReadBack?: boolean;
  timestamp: string;
}

export interface VoiceSessionRecord {
  session_id: string;
  technician_id: string;
  status: string;
  ui_state: string;
  detected_language: string;
  active_asset_id: string | null;
  active_rack_id: string | null;
  started_at: string;
  ended_at: string | null;
  message_count?: number;
}

export interface RecordedConversationMessage {
  message_id: string;
  session_id: string;
  speaker: "technician" | "ai" | "system";
  text: string;
  language: string;
  was_interrupted: boolean;
  is_read_back: boolean;
  timestamp: string;
}
