# FieldPulse AI – Backend API Contract (`/api/v1`)

## Health
- `GET /health` & `GET /api/v1/health` — Liveness & active backend adapter info.

## Authentication (`/auth`)
- `POST /api/v1/auth/login` — Authenticate technician (email/technician_id + password or seeded demo login), returns JWT bearer token + technician profile.
- `POST /api/v1/auth/logout` — Revoke/end active session token.
- `GET /api/v1/auth/me` — Return currently authenticated technician profile.

## Dashboard (`/dashboard`)
- `GET /api/v1/dashboard/summary` — Work order counts, pending confirmations, inventory stock/low-stock KPIs, average AI/RAG/DB latency, active voice sessions.
- `GET /api/v1/dashboard/activity` — Recent technician activities, recent incidents, and latency trend series.

## Technicians & Assets
- `GET /api/v1/technicians` — List technicians (RBAC protected).
- `GET /api/v1/technicians/{technician_id}` — Technician profile details.
- `GET /api/v1/assets` — List/filter racks and server assets (`?rack_id=&site_hub=`).
- `GET /api/v1/assets/{asset_id}` — Asset details and hardware compatibility metadata.

## Enterprise Knowledge Base (`/knowledge`)
- `POST /api/v1/knowledge/upload` — Upload PDF SOP/manual (validated MIME, extension, and size), extract page text, index chunks.
- `GET /api/v1/knowledge/documents` — List indexed SOPs, manuals, and document metadata.
- `GET /api/v1/knowledge/documents/{document_id}` — Document details and page chunks.
- `POST /api/v1/knowledge/search` — Cross-language RAG query returning ranked SOP passages (with page citations) and related historical RCA tickets.

## Inventory Management (`/inventory`)
- `GET /api/v1/inventory` — List spare parts (`?warehouse=&low_stock_only=`).
- `GET /api/v1/inventory/{part_id}` — Part details + stock history (`inventory_transactions`).
- `POST /api/v1/inventory/check` — Read-only availability & hardware compatibility check.
- `POST /api/v1/inventory/reservations` — Reserve spare part (requires verified confirmation or authorized direct API call with idempotency key).
- `DELETE /api/v1/inventory/reservations/{reservation_id}` — Release reservation atomically.
- `PATCH /api/v1/inventory/{part_id}/stock` — Lead/admin stock adjustment with transaction log.

## Work Orders (`/work-orders`)
- `GET /api/v1/work-orders` — List/filter work orders.
- `GET /api/v1/work-orders/{work_order_id}` — Work order detail + linked audit record.
- `POST /api/v1/work-orders` — Create work order (connected to confirmation/idempotency service).
- `PATCH /api/v1/work-orders/{work_order_id}` — Update permitted status/assigned technician/notes.

## Voice Gateway & Gated Actions
- `WS /api/v1/voice/session/{session_id}?token=<jwt>` — Full-duplex WebSocket streaming 16kHz/24kHz PCM audio, barge-in events, live transcripts, retrieved citations, inventory checks, pending action read-backs, and audit events.
- `POST /api/v1/actions/{action_id}/confirm` — Confirm a pending action (executes atomic work order + reservation + audit log).
- `POST /api/v1/actions/{action_id}/reject` — Reject/cancel a pending action with zero DB writes.

## Audit Logs & Telemetry (`/audit-logs`, `/telemetry`)
- `GET /api/v1/audit-logs` — Paginated/filterable audit trail with SHA-256 verification hashes.
- `GET /api/v1/telemetry` — Latency breakdown metrics (`ai_latency_ms`, `rag_latency_ms`, `inventory_latency_ms`, `work_order_latency_ms`, `total_latency_ms`).
