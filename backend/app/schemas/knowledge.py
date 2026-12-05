"""Knowledge base, RAG retrieval, and historical incident schemas."""

from typing import Literal

from pydantic import BaseModel, Field

DocumentCategory = Literal[
    "sop",
    "hardware_manual",
    "network_doc",
    "rca",
    "technical_manual",
    "incident_report",
    "maintenance_checklist",
    "safety_guideline",
    "inventory_catalogue",
    "warranty_agreement",
    "network_diagram",
    "troubleshooting_faq",
]


class KnowledgeDocumentResponse(BaseModel):
    """Metadata for an indexed enterprise SOP or manual."""

    document_id: str
    document_name: str
    title: str
    category: DocumentCategory
    mime_type: str
    file_size_bytes: int
    total_pages: int
    storage_uri: str
    is_demo_seeded: bool
    uploaded_by: str
    created_at: str


class KnowledgeDocumentDeleteResponse(BaseModel):
    """Result of an Admin-authorized Knowledge Base document deletion."""

    status: str
    document_id: str
    title: str
    category: DocumentCategory
    storage_cleaned: bool
    audit_id: str
    message: str


class KnowledgeChunkResponse(BaseModel):
    """Page-level chunk with relevance score and citation metadata."""

    chunk_id: str
    document_id: str
    document_name: str
    document_title: str = ""
    page_number: int
    section_title: str
    content: str
    relevance_score: float = 0.0


class IncidentTicketResponse(BaseModel):
    """Historical RCA incident record."""

    incident_id: str
    rack_id: str | None = None
    hardware_model: str
    symptom: str
    root_cause: str
    resolution_steps: str
    replaced_part_id: str | None = None
    resolution_time_minutes: int | None = None
    source_system: str
    created_at: str
    relevance_score: float = 0.0


class KnowledgeSearchRequest(BaseModel):
    """Cross-language enterprise knowledge search payload."""

    query: str = Field(..., min_length=2)
    rack_id: str | None = None
    hardware_model: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class KnowledgeSearchResponse(BaseModel):
    """Grounded RAG search output with page citations and related RCAs."""

    query: str
    normalized_english_query: str
    passages: list[KnowledgeChunkResponse]
    related_incidents: list[IncidentTicketResponse]
    rag_latency_ms: float
    found: bool
