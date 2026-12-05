"""Gemini Agent Tool Router separating autonomous read tools from gated write proposals."""

import time
from typing import Any

from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.inventory import InventoryCheckRequest
from app.schemas.knowledge import KnowledgeSearchRequest
from app.services.audit_service import AuditService
from app.services.confirmation_service import ConfirmationService
from app.services.inventory_service import InventoryService
from app.services.rag_service import RagService

WAREHOUSE_CITY_NAMES: dict[str, str] = {
    "HYD": "Hyderabad",
    "BLR": "Bengaluru",
    "MAA": "Chennai",
    "BOM": "Mumbai",
    "MUM": "Mumbai",
    "DEL": "Delhi",
    "PNQ": "Pune",
    "CCU": "Kolkata",
}


def get_warehouse_city(hub_code: str | None) -> str | None:
    """Resolve short regional hub codes (e.g., HYD, BLR) to full spoken city names."""
    if not hub_code:
        return None
    return WAREHOUSE_CITY_NAMES.get(hub_code.strip().upper())


class AssetQueryArgs(BaseModel):
    rack_or_asset_id: str = Field(..., min_length=1)


class SopSearchArgs(BaseModel):
    query: str = Field(..., min_length=2)
    rack_id: str | None = None
    hardware_model: str | None = None


class InventoryQueryArgs(BaseModel):
    part_id: str = Field(..., min_length=1)
    warehouse_location: str | None = "HYD"
    hardware_model: str | None = None
    required_quantity: int = Field(default=1, ge=1, le=50)


class ProposeWorkOrderArgs(BaseModel):
    rack_id: str = Field(..., min_length=1)
    part_id: str = Field(..., min_length=1)
    quantity: int = Field(default=1, ge=1, le=20)
    warehouse: str = Field(default="HYD")
    issue_description: str = Field(..., min_length=3)
    diagnosed_issue: str = Field(..., min_length=3)
    recommended_action: str = Field(..., min_length=3)
    incident_id: str | None = None
    citations: list[str] = Field(default_factory=list)


class ConfirmActionArgs(BaseModel):
    action_id: str = Field(..., min_length=3)
    confirmation_utterance: str = Field(default="Confirmed verbally by technician")


class RejectActionArgs(BaseModel):
    action_id: str = Field(..., min_length=3)
    reason: str = Field(default="Technician declined operation")


def build_gemini_tool_declarations() -> list[types.Tool]:
    """Build official google-genai FunctionDeclarations for Gemini Live API."""
    declarations = [
        types.FunctionDeclaration(
            name="get_asset_details",
            description=(
                "Read-only lookup for a data center rack or asset ID "
                "(e.g., 'Rack 4', 'Rack 6', 'AST-RACK-06')."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "rack_or_asset_id": {
                        "type": "STRING",
                        "description": "Rack label or asset ID.",
                    }
                },
                "required": ["rack_or_asset_id"],
            },
        ),
        types.FunctionDeclaration(
            name="search_sop",
            description=(
                "Cross-language read-only search across English enterprise SOP PDFs, "
                "hardware manuals, and historical RCA tickets. Always cite returned document_name "
                "and page_number."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "description": "English technical search query."},
                    "rack_id": {"type": "STRING", "description": "Optional rack ID."},
                    "hardware_model": {"type": "STRING", "description": "Optional hardware model."},
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="search_incident_history",
            description="Read-only lookup of historical RCA incident tickets (e.g., INC-7712).",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "description": "Fault symptom or part query."},
                    "rack_id": {"type": "STRING"},
                    "hardware_model": {"type": "STRING"},
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="check_inventory",
            description=(
                "Read-only check of regional warehouse spare-part stock and hardware compatibility."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "part_id": {"type": "STRING", "description": "Part SKU e.g. PSU-750W."},
                    "warehouse_location": {"type": "STRING", "description": "Hub code e.g. HYD."},
                    "hardware_model": {"type": "STRING"},
                    "required_quantity": {"type": "INTEGER"},
                },
                "required": ["part_id"],
            },
        ),
        types.FunctionDeclaration(
            name="prepare_work_order_proposal",
            description=(
                "Prepare a pending work-order and spare-part reservation proposal for mandatory "
                "spoken read-back confirmation. Does NOT mutate inventory or create the work order."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "rack_id": {"type": "STRING"},
                    "part_id": {"type": "STRING"},
                    "quantity": {"type": "INTEGER"},
                    "warehouse": {"type": "STRING"},
                    "issue_description": {"type": "STRING"},
                    "diagnosed_issue": {"type": "STRING"},
                    "recommended_action": {"type": "STRING"},
                    "incident_id": {"type": "STRING"},
                    "citations": {"type": "ARRAY", "items": {"type": "STRING"}},
                },
                "required": [
                    "rack_id",
                    "part_id",
                    "quantity",
                    "warehouse",
                    "issue_description",
                    "diagnosed_issue",
                    "recommended_action",
                ],
            },
        ),
        types.FunctionDeclaration(
            name="confirm_pending_action",
            description=(
                "Execute a pending proposal ONLY after the technician explicitly says yes / "
                "confirms the spoken read-back details (e.g., 'Haan, kar do', 'Yes proceed')."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action_id": {"type": "STRING"},
                    "confirmation_utterance": {"type": "STRING"},
                },
                "required": ["action_id"],
            },
        ),
        types.FunctionDeclaration(
            name="reject_pending_action",
            description=(
                "Cancel a pending proposal when the technician declines or says no."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action_id": {"type": "STRING"},
                    "reason": {"type": "STRING"},
                },
                "required": ["action_id"],
            },
        ),
        types.FunctionDeclaration(
            name="cancel_stale_proposals",
            description=(
                "Cancel stale pending proposals immediately when technician corrects Rack ID or "
                "interrupts mid-sentence."
            ),
            parameters={"type": "OBJECT", "properties": {}},
        ),
    ]
    return [types.Tool(function_declarations=declarations)]


class AgentToolRouter:
    """Validates and executes Gemini tool calls while emitting live UI WebSocket events."""

    def __init__(
        self,
        repo: FieldPulseRepository,
        settings: Settings,
        session_id: str,
        technician_id: str,
    ) -> None:
        self.repo = repo
        self.settings = settings
        self.session_id = session_id
        self.technician_id = technician_id
        self.rag = RagService(repo, settings)
        self.inventory = InventoryService(repo)
        self.confirmation = ConfirmationService(repo, settings)
        self.audit = AuditService(repo)
        self.last_rag_latency_ms = 0.0
        self.last_inv_latency_ms = 0.0
        self.last_citations: list[str] = []

    async def execute_tool(
        self, name: str, args: dict[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Execute a named Gemini tool call and return (tool_response, ui_events)."""
        ui_events: list[dict[str, Any]] = []

        if name == "get_asset_details":
            parsed = AssetQueryArgs(**args)
            asset = await self.repo.get_asset(parsed.rack_or_asset_id)
            if not asset:
                return {
                    "found": False,
                    "message": f"Asset '{parsed.rack_or_asset_id}' not found",
                }, []
            await self.repo.upsert_voice_session(
                {
                    "session_id": self.session_id,
                    "technician_id": self.technician_id,
                    "status": "active",
                    "ui_state": "processing",
                    "active_asset_id": asset["asset_id"],
                    "active_rack_id": asset["rack_id"],
                }
            )
            ui_events.append({"type": "asset_context", "data": asset})
            asset_resp: dict[str, Any] = {"found": True, "asset": asset}
            hub_city = get_warehouse_city(asset.get("site_hub"))
            if hub_city:
                asset_resp["site_hub_city"] = hub_city
            return asset_resp, ui_events

        if name in {"search_sop", "search_incident_history"}:
            ui_events.append({"type": "ui_state", "state": "retrieving_knowledge"})
            parsed = SopSearchArgs(**args)
            res = await self.rag.search(
                KnowledgeSearchRequest(
                    query=parsed.query,
                    rack_id=parsed.rack_id,
                    hardware_model=parsed.hardware_model,
                    top_k=4,
                )
            )
            self.last_rag_latency_ms = res.rag_latency_ms
            citations = [
                f"{p.document_name} (Page {p.page_number})" for p in res.passages
            ] + [f"Ticket #{inc.incident_id}" for inc in res.related_incidents]
            self.last_citations = citations

            ui_events.append({"type": "rag_results", "data": res.model_dump()})
            ui_events.append(
                {
                    "type": "latency_metrics",
                    "data": {"rag_latency_ms": res.rag_latency_ms},
                }
            )
            audit_ev = await self.audit.record_event(
                technician_id=self.technician_id,
                session_id=self.session_id,
                user_query=parsed.query,
                retrieved_documents=[
                    {
                        "document_id": p.document_id,
                        "document_name": p.document_name,
                        "page_number": p.page_number,
                    }
                    for p in res.passages
                ],
                citations=citations,
                tools_invoked=[name],
                tool_execution_status="SUCCESS" if res.found else "NO_MATCH",
                confirmation_status="NONE",
                rag_latency_ms=res.rag_latency_ms,
                total_latency_ms=res.rag_latency_ms,
            )
            ui_events.append({"type": "audit_event", "data": audit_ev.model_dump()})
            return res.model_dump(), ui_events

        if name == "check_inventory":
            ui_events.append({"type": "ui_state", "state": "checking_inventory"})
            started = time.perf_counter()
            parsed = InventoryQueryArgs(**args)
            inv_res = await self.inventory.check_inventory(
                InventoryCheckRequest(
                    part_id=parsed.part_id,
                    warehouse_location=parsed.warehouse_location,
                    hardware_model=parsed.hardware_model,
                    required_quantity=parsed.required_quantity,
                )
            )
            inv_ms = round((time.perf_counter() - started) * 1000.0, 2)
            self.last_inv_latency_ms = inv_ms
            ui_events.append({"type": "inventory_result", "data": inv_res.model_dump()})
            ui_events.append(
                {"type": "latency_metrics", "data": {"inventory_latency_ms": inv_ms}}
            )
            audit_ev = await self.audit.record_event(
                technician_id=self.technician_id,
                session_id=self.session_id,
                tools_invoked=["check_inventory"],
                tool_execution_status="SUCCESS" if inv_res.found else "NOT_FOUND",
                confirmation_status="NONE",
                inventory_latency_ms=inv_ms,
                total_latency_ms=inv_ms,
            )
            ui_events.append({"type": "audit_event", "data": audit_ev.model_dump()})
            inv_payload = inv_res.model_dump()
            hub_cities = {
                item["warehouse_location"]: get_warehouse_city(item.get("warehouse_location"))
                for item in inv_payload.get("items", [])
                if item.get("warehouse_location")
                and get_warehouse_city(item.get("warehouse_location"))
            }
            req_city = get_warehouse_city(parsed.warehouse_location)
            if parsed.warehouse_location and req_city:
                hub_cities[parsed.warehouse_location] = req_city
            if hub_cities:
                inv_payload["warehouse_cities"] = hub_cities
            return inv_payload, ui_events

        if name == "prepare_work_order_proposal":
            parsed = ProposeWorkOrderArgs(**args)
            cits = parsed.citations or self.last_citations
            proposal = await self.confirmation.prepare_work_order_proposal(
                session_id=self.session_id,
                technician_id=self.technician_id,
                rack_id=parsed.rack_id,
                part_id=parsed.part_id,
                quantity=parsed.quantity,
                warehouse=parsed.warehouse,
                issue_description=parsed.issue_description,
                diagnosed_issue=parsed.diagnosed_issue,
                recommended_action=parsed.recommended_action,
                incident_id=parsed.incident_id,
                citations=cits,
            )
            ui_events.append({"type": "ui_state", "state": "awaiting_confirmation"})
            ui_events.append({"type": "pending_action", "data": proposal.model_dump()})
            hub_spoken = get_warehouse_city(parsed.warehouse) or parsed.warehouse
            return {
                "status": "AWAITING_CONFIRMATION",
                "action_id": proposal.action_id,
                "work_order_id": proposal.payload["work_order_id"],
                "warehouse": parsed.warehouse,
                "warehouse_city": hub_spoken,
                "read_back_summary": proposal.read_back_summary,
                "instruction": (
                    f"Read back the exact Rack ID, Part ID, quantity, warehouse city "
                    f"({hub_spoken} — never pronounce '{parsed.warehouse}' letter-by-letter), "
                    "and Work Order ID in the technician's active language and ask for explicit "
                    "confirmation."
                ),
            }, ui_events

        if name == "confirm_pending_action":
            ui_events.append({"type": "ui_state", "state": "executing_action"})
            parsed = ConfirmActionArgs(**args)
            exec_res = await self.confirmation.confirm_action(
                action_id=parsed.action_id,
                technician_id=self.technician_id,
                session_id=self.session_id,
                source="voice",
                confirmation_utterance=parsed.confirmation_utterance,
            )
            ui_events.append({"type": "action_executed", "data": exec_res.model_dump()})
            ui_events.append({"type": "ui_state", "state": "completed"})
            return exec_res.model_dump(), ui_events

        if name == "reject_pending_action":
            parsed = RejectActionArgs(**args)
            rej_res = await self.confirmation.reject_action(
                action_id=parsed.action_id,
                technician_id=self.technician_id,
                reason=parsed.reason,
                source="voice",
                session_id=self.session_id,
            )
            ui_events.append({"type": "action_rejected", "data": rej_res.model_dump()})
            ui_events.append({"type": "ui_state", "state": "listening"})
            return rej_res.model_dump(), ui_events

        if name == "cancel_stale_proposals":
            count = await self.confirmation.supersede_session_actions(self.session_id)
            ui_events.append({"type": "proposals_superseded", "count": count})
            return {"superseded_count": count}, ui_events

        return {"error": f"Unknown tool '{name}'"}, ui_events
