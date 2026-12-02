# FieldPulse AI – Database Schema (Firestore Collections & SQLite Mirror)

All 11 collections are implemented behind repository interfaces (`app/repositories/interfaces.py`) with two adapters:
- **Stage 1 (`DB_BACKEND=sqlite`)**: Local async SQLite (`aiosqlite`) with `BEGIN IMMEDIATE` transactional locking.
- **Stage 2 (`DB_BACKEND=firestore`)**: Google Cloud Firestore (`google-cloud-firestore`) with `@firestore.async_transactional` mutations.

## Collections

1. **`technicians`** (`technician_id`)
   - `technician_id` (PK, string, e.g. `TECH-101`), `name` (string), `email` (string, unique), `password_hash` (string, PBKDF2-SHA256), `role` (`technician | lead_engineer | admin`), `assigned_hub` (string, e.g. `HYD`), `preferred_languages` (list[string]), `is_active` (bool), `created_at` (ISO-8601 UTC).
2. **`assets`** (`asset_id`)
   - `asset_id` (PK, string, e.g. `AST-RACK-06`), `rack_id` (string, e.g. `Rack 6`), `site_hub` (string, `HYD`), `hardware_model` (string, `Dell PowerEdge R750`), `serial_number` (string), `status` (`operational | fault_reported | maintenance`), `primary_psu_part_id` (string, `PSU-750W`), `metadata` (map), `updated_at` (ISO-8601 UTC).
3. **`inventory`** (`part_id`)
   - `part_id` (PK, string, e.g. `PSU-750W`), `part_name` (string), `part_description` (string), `hardware_compatibility` (list[string]), `warehouse_location` (string, `HYD`), `available_quantity` (int >= 0), `reserved_quantity` (int >= 0), `minimum_stock_level` (int), `last_updated` (ISO-8601 UTC).
4. **`work_orders`** (`work_order_id`)
   - `work_order_id` (PK, string, e.g. `WO-9842`), `technician_id` (FK -> technicians), `incident_id` (nullable FK -> incident_tickets), `rack_id` (string), `asset_id` (FK -> assets), `issue_description` (string), `diagnosed_issue` (string), `recommended_action` (string), `required_spare_part` (FK -> inventory), `quantity` (int > 0), `warehouse` (string), `status` (`open | assigned | in_progress | completed | cancelled`), `created_at`, `confirmation_timestamp`, `audit_reference` (FK -> audit_logs), `idempotency_key` (unique string).
5. **`incident_tickets`** (`incident_id`)
   - `incident_id` (PK, string, e.g. `INC-7712`), `rack_id`, `hardware_model`, `symptom`, `root_cause`, `resolution_steps`, `replaced_part_id`, `resolution_time_minutes`, `source_system` (`ServiceNow | Jira`), `created_at`.
6. **`knowledge_documents`** (`document_id`) + `knowledge_chunks` (`chunk_id`)
   - `document_id` (PK, e.g. `SOP-402`), `document_name` (`SOP-402_ServerPowerSupply.pdf`), `title`, `category` (`sop | hardware_manual | network_doc | rca`), `file_path`, `mime_type`, `file_size_bytes`, `total_pages`, `storage_uri`, `is_demo_seeded`, `uploaded_by`, `created_at`.
   - `knowledge_chunks`: `chunk_id`, `document_id`, `document_name`, `page_number`, `section_title`, `content`, `keywords`.
7. **`voice_sessions`** (`session_id`)
   - `session_id` (PK), `technician_id` (FK), `status` (`active | closed | error`), `ui_state` (`idle | connecting | listening | processing | retrieving_knowledge | checking_inventory | speaking | awaiting_confirmation | executing_action | completed | error`), `detected_language`, `active_asset_id`, `active_rack_id`, `resumption_handle`, `started_at`, `ended_at`.
8. **`conversation_messages`** (`message_id`)
   - `message_id` (PK), `session_id` (FK), `speaker` (`technician | ai | system`), `text`, `language`, `was_interrupted` (bool), `is_read_back` (bool), `timestamp`.
9. **`pending_actions`** (`action_id`)
   - `action_id` (PK), `session_id` (FK), `technician_id` (FK), `action_type` (`create_work_order_and_reserve | reserve_spare_part | update_work_order`), `payload` (map), `payload_hash` (SHA-256), `read_back_summary` (string), `status` (`PENDING | CONFIRMED | REJECTED | EXPIRED | SUPERSEDED`), `idempotency_key` (unique string), `created_at`, `expires_at`, `resolved_at`, `resolution_source` (`voice | ui`).
10. **`audit_logs`** (`audit_id`)
    - `audit_id` (PK), `session_id`, `technician_id`, `user_query`, `detected_language`, `retrieved_documents`, `citations`, `tools_invoked`, `tool_execution_status`, `proposed_operation`, `confirmation_status`, `final_db_changes`, `ai_latency_ms`, `rag_latency_ms`, `inventory_latency_ms`, `work_order_latency_ms`, `total_latency_ms`, `error_details`, `audit_hash` (SHA-256), `previous_hash`, `created_at`.
11. **`inventory_transactions`** (`transaction_id`)
    - `transaction_id` (PK), `part_id` (FK), `warehouse_location`, `delta_available` (int), `delta_reserved` (int), `reason` (`reservation | release | restock | adjustment`), `reference_id` (reservation/work-order ID), `performed_by` (technician_id), `created_at`.
