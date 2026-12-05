"""Enterprise knowledge base and cross-language RAG endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.core.config import get_settings
from app.dependencies.auth import get_current_technician, get_repository, require_roles
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.schemas.knowledge import (
    DocumentCategory,
    KnowledgeDocumentDeleteResponse,
    KnowledgeDocumentResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services.rag_service import RagService

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


@router.get("/documents", response_model=list[KnowledgeDocumentResponse])
async def list_documents(
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[KnowledgeDocumentResponse]:
    """List all indexed enterprise SOPs, hardware manuals, and RCA docs."""
    return await RagService(repo, get_settings()).list_documents()


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Return document metadata and extracted page chunks."""
    return await RagService(repo, get_settings()).get_document_with_chunks(document_id)


@router.post("/upload", response_model=KnowledgeDocumentResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    category: DocumentCategory = Form(default="sop"),
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> KnowledgeDocumentResponse:
    """Upload and index an enterprise PDF SOP or maintenance manual."""
    data = await file.read()
    return await RagService(repo, get_settings()).ingest_pdf(
        filename=file.filename or "uploaded.pdf",
        content=data,
        title=title,
        category=category,
        uploaded_by=current.technician_id,
    )


@router.post("/search", response_model=KnowledgeSearchResponse)
async def search_knowledge(
    payload: KnowledgeSearchRequest,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> KnowledgeSearchResponse:
    """Perform cross-language RAG search across English SOPs and historical RCAs."""
    return await RagService(repo, get_settings()).search(payload)


@router.delete("/documents/{document_id}", response_model=KnowledgeDocumentDeleteResponse)
async def delete_document(
    document_id: str,
    current: TechnicianProfile = Depends(require_roles("admin")),
    repo: FieldPulseRepository = Depends(get_repository),
) -> KnowledgeDocumentDeleteResponse:
    """Admin-only deletion of a Knowledge Base document, its RAG chunks, and stored PDF."""
    return await RagService(repo, get_settings()).delete_document(
        document_id=document_id,
        admin_id=current.technician_id,
    )
