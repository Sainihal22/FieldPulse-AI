"""Cross-language RAG retrieval and PDF ingestion service."""

import io
import logging
import math
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.core.config import Settings
from app.core.exceptions import (
    AppException,
    ConflictError,
    NotFoundError,
    ValidationAppError,
)
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.knowledge import (
    DocumentCategory,
    IncidentTicketResponse,
    KnowledgeChunkResponse,
    KnowledgeDocumentDeleteResponse,
    KnowledgeDocumentResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services.audit_service import AuditService

logger = logging.getLogger(__name__)
_VALID_DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{2,64}$")

CATEGORY_ID_PREFIXES: dict[DocumentCategory, tuple[str, int]] = {
    "technical_manual": ("TECHM", 400),
    "incident_report": ("INCR", 400),
    "maintenance_checklist": ("MCHK", 400),
    "safety_guideline": ("SAFE", 400),
    "inventory_catalogue": ("INVC", 400),
    "warranty_agreement": ("WARR", 400),
    "network_diagram": ("NDIAG", 400),
    "troubleshooting_faq": ("TFAQ", 400),
    "sop": ("SOP", 400),
    "hardware_manual": ("HWM", 100),
    "network_doc": ("NET", 200),
    "rca": ("RCA", 300),
}

# Cross-language Hinglish / Hindi / Nepali / Telugu technical synonym expansion map
_VERNACULAR_SYNONYMS: dict[str, str] = {
    "amber": "amber led blinking psu power supply fault",
    "peeli": "amber yellow led blinking fault",
    "pahelo": "amber yellow led blinking fault",
    "blink": "blinking led fault",
    "blinking": "amber led blinking fault",
    "light": "led indicator fault",
    "batti": "led indicator power",
    "baleko": "blinking led glowing amber",
    "baliraheko": "blinking led glowing amber",
    "bijli": "power supply psu ac dc",
    "bijuli": "power supply psu ac dc",
    "power": "power supply psu 750w",
    "psu": "psu-750w power supply amber led",
    "smps": "psu power supply",
    "pankha": "fan module cooling thermal rpm",
    "fan": "fan-mod-r750 cooling thermal rpm",
    "garam": "thermal temperature cooling fan",
    "tato": "thermal temperature cooling fan",
    "heat": "thermal temperature cooling fan",
    "network": "sfp28 uplink switch link flapping",
    "fiber": "sfp28 optical transceiver",
    "port": "uplink interface link flapping crc",
    "kharab": "failure fault replace swap",
    "bigriyeko": "failure fault replace swap",
    "band": "down failure fault off",
    "bando": "down failure fault off",
    "pani": "fault issue",
    "velugutundi": "blinking led glowing",
    "velugu": "led light",
    "marpu": "replace swap",
    "kavali": "need replacement",
    "check": "diagnose verify inspect",
    "dekho": "check inspect verify",
    "hernuhos": "check inspect verify",
    "janch": "check inspect diagnose",
    "karo": "check procedure sop",
    "garnuhos": "check procedure sop",
    "phernuhos": "replace swap",
}

_DEVANAGARI_TECH_SYNONYMS: dict[str, str] = {
    "बत्ती": "led light indicator",
    "बलेको": "blinking led glowing",
    "बलिरहेको": "blinking led glowing",
    "पहेंलो": "amber yellow",
    "पहेलो": "amber yellow",
    "बिजुली": "power supply psu",
    "बिजली": "power supply psu",
    "पावर": "power supply psu",
    "पंखा": "fan cooling thermal",
    "तातो": "thermal temperature cooling fan",
    "गर्म": "thermal temperature cooling fan",
    "खराब": "failure fault replace",
    "बिग्रिएको": "failure fault replace",
    "जाँच": "check inspect diagnose",
    "जांच": "check inspect diagnose",
    "हेर्नुहोस्": "check inspect verify",
    "फेर्नुहोस्": "replace swap",
    "रैक": "rack",
}

_STOP_WORDS = {
    "hai",
    "ho",
    "raha",
    "rahi",
    "pe",
    "par",
    "mein",
    "me",
    "ma",
    "cha",
    "chha",
    "ka",
    "ki",
    "ke",
    "ko",
    "aur",
    "kar",
    "karo",
    "doon",
    "kya",
    "nahi",
    "garnuhos",
    "hunchha",
    "sorry",
    "the",
    "and",
    "for",
    "with",
    "this",
    "that",
    "lo",
    "undi",
}


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-zA-Z0-9\-]+", " ", text.lower())
    return [tok for tok in cleaned.split() if len(tok) > 1 and tok not in _STOP_WORDS]


def normalize_cross_language_query(query: str) -> str:
    """Translate common Hinglish/Hindi/Nepali/Telugu terms into English search terms."""
    tokens = _tokenize(query)
    expanded: list[str] = list(tokens)
    for dev_word, eng_terms in _DEVANAGARI_TECH_SYNONYMS.items():
        if dev_word in query:
            expanded.extend(_tokenize(eng_terms))
    for tok in tokens:
        if tok in _VERNACULAR_SYNONYMS:
            expanded.extend(_tokenize(_VERNACULAR_SYNONYMS[tok]))
    deduped = list(dict.fromkeys(expanded))
    return " ".join(deduped) if deduped else query.lower()


class RagService:
    """Handles PDF ingestion, local BM25 cross-language RAG, and Stage 2 Vertex AI Search."""

    def __init__(self, repo: FieldPulseRepository, settings: Settings) -> None:
        self.repo = repo
        self.settings = settings

    async def list_documents(self) -> list[KnowledgeDocumentResponse]:
        docs = await self.repo.list_knowledge_documents()
        return [
            KnowledgeDocumentResponse(
                document_id=d["document_id"],
                document_name=d["document_name"],
                title=d["title"],
                category=d["category"],
                mime_type=d["mime_type"],
                file_size_bytes=d["file_size_bytes"],
                total_pages=d["total_pages"],
                storage_uri=d["storage_uri"],
                is_demo_seeded=d["is_demo_seeded"],
                uploaded_by=d["uploaded_by"],
                created_at=d["created_at"],
            )
            for d in docs
        ]

    async def get_document_with_chunks(
        self, document_id: str
    ) -> dict[str, Any]:
        doc = await self.repo.get_knowledge_document(document_id)
        if not doc:
            raise NotFoundError("KnowledgeDocument", document_id)
        chunks = await self.repo.list_knowledge_chunks(document_id=document_id)
        return {
            "document": KnowledgeDocumentResponse(**{
                k: doc[k] for k in KnowledgeDocumentResponse.model_fields
            }),
            "chunks": [
                KnowledgeChunkResponse(
                    chunk_id=c["chunk_id"],
                    document_id=c["document_id"],
                    document_name=c["document_name"],
                    page_number=c["page_number"],
                    section_title=c["section_title"],
                    content=c["content"],
                    relevance_score=1.0,
                )
                for c in chunks
            ],
        }

    async def ingest_pdf(
        self,
        filename: str,
        content: bytes,
        title: str,
        category: DocumentCategory,
        uploaded_by: str,
    ) -> KnowledgeDocumentResponse:
        """Validate, store, parse page-by-page, and index an uploaded PDF document."""
        safe_name = Path(filename).name
        if not safe_name.lower().endswith(".pdf"):
            raise ValidationAppError("Only .pdf enterprise documents are supported")
        max_bytes = self.settings.max_upload_file_size_mb * 1024 * 1024
        if len(content) == 0 or len(content) > max_bytes:
            raise ValidationAppError(
                f"File size must be between 1 byte and {self.settings.max_upload_file_size_mb} MB"
            )
        if not content.startswith(b"%PDF-"):
            raise ValidationAppError("Uploaded file failed PDF header validation")

        try:
            reader = PdfReader(io.BytesIO(content))
            total_pages = len(reader.pages)
        except Exception as exc:
            raise ValidationAppError(f"Unable to parse PDF file: {exc}") from exc

        if total_pages == 0:
            raise ValidationAppError("Uploaded PDF has zero readable pages")

        if category not in CATEGORY_ID_PREFIXES:
            raise ValidationAppError(f"Unsupported document category: {category}")
        prefix, initial_number = CATEGORY_ID_PREFIXES[category]

        parsed_pages: list[dict[str, Any]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if not text:
                text = f"(No extractable text on page {idx})"
            first_line = text.splitlines()[0].strip() if text.splitlines() else f"Page {idx}"
            parsed_pages.append(
                {
                    "page_number": idx,
                    "section_title": first_line[:140],
                    "content": " ".join(text.split()),
                    "keywords": list(dict.fromkeys(_tokenize(text)))[:60],
                }
            )

        now = datetime.now(UTC).isoformat()
        resolved_title = title.strip() or safe_name
        use_gcs = self.settings.storage_backend == "gcs"
        upload_dir = self.settings.resolve_path(self.settings.local_upload_dir)

        def _build_bundle(doc_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
            stored_name = f"{doc_id}_{safe_name}"
            if use_gcs:
                storage_uri = f"gs://{self.settings.gcs_sop_bucket}/{stored_name}"
                file_path = storage_uri
            else:
                file_path = str(upload_dir / stored_name)
                storage_uri = f"local://{stored_name}"

            chunks = [
                {
                    "chunk_id": f"{doc_id}-P{page['page_number']:02d}",
                    "document_id": doc_id,
                    "document_name": safe_name,
                    "page_number": page["page_number"],
                    "section_title": page["section_title"],
                    "content": page["content"],
                    "keywords": page["keywords"],
                }
                for page in parsed_pages
            ]
            doc_record = {
                "document_id": doc_id,
                "document_name": safe_name,
                "title": resolved_title,
                "category": category,
                "file_path": file_path,
                "mime_type": "application/pdf",
                "file_size_bytes": len(content),
                "total_pages": total_pages,
                "storage_uri": storage_uri,
                "is_demo_seeded": False,
                "uploaded_by": uploaded_by,
                "created_at": now,
            }
            return doc_record, chunks

        created_doc = await self.repo.create_knowledge_document_sequential(
            prefix=prefix,
            initial_number=initial_number,
            build_bundle=_build_bundle,
        )
        stored_name = f"{created_doc['document_id']}_{safe_name}"

        try:
            if use_gcs:
                from app.integrations.storage.gcs_storage import GCSStorageAdapter

                gcs = GCSStorageAdapter(
                    bucket_name=self.settings.gcs_sop_bucket,
                    project_id=self.settings.gcp_project_id,
                )
                await gcs.upload_bytes(stored_name, content, "application/pdf")
            else:
                upload_dir.mkdir(parents=True, exist_ok=True)
                dest = upload_dir / stored_name
                dest.write_bytes(content)
        except Exception:
            if not use_gcs:
                dest = upload_dir / stored_name
                if dest.exists():
                    dest.unlink()
            await self.repo.delete_knowledge_document(created_doc["document_id"])
            raise

        return KnowledgeDocumentResponse(**created_doc)

    async def _delete_stored_pdf(self, doc: dict[str, Any]) -> bool:
        """Safely delete the stored PDF for a non-seeded document without path traversal."""
        storage_uri = str(doc.get("storage_uri") or "").strip()
        file_path_str = str(doc.get("file_path") or "").strip()

        if storage_uri.startswith("local://"):
            object_name = storage_uri.removeprefix("local://")
            if (
                not object_name
                or object_name in {".", ".."}
                or Path(object_name).name != object_name
                or ".." in object_name
            ):
                raise ValidationAppError(
                    "Invalid local storage reference; path traversal is not permitted"
                )
            upload_dir = self.settings.resolve_path(self.settings.local_upload_dir).resolve()
            sample_dir = self.settings.resolve_path(self.settings.sample_data_dir).resolve()
            target = (upload_dir / object_name).resolve()
            if (
                not target.is_relative_to(upload_dir)
                or target.parent != upload_dir
                or target.is_relative_to(sample_dir)
            ):
                raise ValidationAppError(
                    "Refusing to delete file outside the configured upload directory"
                )
            if file_path_str:
                resolved_path = Path(file_path_str).resolve()
                if not resolved_path.is_relative_to(upload_dir) or resolved_path.is_relative_to(
                    sample_dir
                ):
                    raise ValidationAppError(
                        "Document file_path points outside the configured upload directory"
                    )
            if not target.exists():
                return False
            try:
                target.unlink()
                return True
            except OSError as exc:
                logger.error("Failed to delete local PDF %s: %s", target, exc)
                raise AppException(
                    500,
                    "STORAGE_DELETE_FAILED",
                    "Failed to delete stored PDF file; document record was preserved",
                ) from exc

        if storage_uri.startswith("gs://"):
            if self.settings.storage_backend != "gcs" or not self.settings.gcs_sop_bucket:
                logger.warning(
                    "Cannot delete GCS PDF %s when storage_backend=%s",
                    storage_uri,
                    self.settings.storage_backend,
                )
                raise AppException(
                    500,
                    "STORAGE_DELETE_UNAVAILABLE",
                    "GCS storage is not configured; stored PDF and document record were preserved",
                )
            gs_path = storage_uri.removeprefix("gs://")
            if "/" not in gs_path:
                raise ValidationAppError("Invalid GCS storage URI")
            bucket_name, object_name = gs_path.split("/", 1)
            if (
                not object_name
                or ".." in object_name
                or bucket_name != self.settings.gcs_sop_bucket
            ):
                raise ValidationAppError("GCS object target does not match configured bucket")
            from app.integrations.storage.gcs_storage import GCSStorageAdapter

            gcs = GCSStorageAdapter(
                bucket_name=bucket_name,
                project_id=self.settings.gcp_project_id,
            )
            try:
                return await gcs.delete_bytes(object_name)
            except Exception as exc:
                logger.error("Failed to delete GCS PDF %s: %s", storage_uri, exc)
                raise AppException(
                    500,
                    "STORAGE_DELETE_FAILED",
                    "Failed to delete GCS PDF object; document record was preserved",
                ) from exc

        logger.warning("Unsupported storage_uri '%s' during document delete", storage_uri)
        raise AppException(
            500,
            "STORAGE_DELETE_UNSUPPORTED",
            "Cannot safely identify stored PDF target; document record was preserved",
        )

    async def delete_document(
        self, document_id: str, admin_id: str
    ) -> KnowledgeDocumentDeleteResponse:
        """Delete a non-seeded Knowledge Base document, its chunks, PDF file, and log audit."""
        clean_id = document_id.strip()
        if not _VALID_DOC_ID_RE.match(clean_id):
            raise ValidationAppError("Invalid document ID format")

        doc = await self.repo.get_knowledge_document(clean_id)
        if not doc:
            raise NotFoundError("KnowledgeDocument", clean_id)

        if bool(doc.get("is_demo_seeded")) or str(doc.get("uploaded_by")) == "SYSTEM_SEED":
            raise ConflictError(
                f"Seeded demo document '{clean_id}' is protected and cannot be deleted"
            )

        storage_cleaned = await self._delete_stored_pdf(doc)
        await self.repo.delete_knowledge_document(clean_id)

        audit = await AuditService(self.repo).record_event(
            technician_id=admin_id,
            session_id=None,
            user_query=f"Admin delete knowledge document {clean_id}",
            tools_invoked=["delete_knowledge_document"],
            tool_execution_status="SUCCESS",
            proposed_operation={
                "action": "delete_knowledge_document",
                "document_id": clean_id,
                "title": doc["title"],
                "category": doc["category"],
            },
            confirmation_status="CONFIRMED",
            final_db_changes={
                "deleted_document_id": clean_id,
                "title": doc["title"],
                "category": doc["category"],
                "storage_cleaned": storage_cleaned,
            },
        )
        return KnowledgeDocumentDeleteResponse(
            status="deleted",
            document_id=clean_id,
            title=str(doc["title"]),
            category=doc["category"],
            storage_cleaned=storage_cleaned,
            audit_id=audit.audit_id,
            message=f"Deleted Knowledge Base document '{doc['title']}' ({clean_id}).",
        )

    async def search(self, req: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
        """Search SOP passages and historical RCA tickets across languages."""
        started = time.perf_counter()
        normalized_query = normalize_cross_language_query(req.query)
        if req.hardware_model:
            normalized_query = f"{normalized_query} {req.hardware_model.lower()}"

        if self.settings.rag_backend == "vertex_search":
            from app.integrations.vertex_search.vertex_rag import VertexAISearchAdapter

            adapter = VertexAISearchAdapter(
                project_id=self.settings.gcp_project_id,
                location=self.settings.vertex_search_location,
                data_store_id=self.settings.vertex_search_data_store_id,
            )
            passages = await adapter.search(normalized_query, top_k=req.top_k)
        else:
            passages = await self._local_search_chunks(normalized_query, req.top_k)

        incidents = await self._search_incidents(
            normalized_query, rack_id=req.rack_id, hardware_model=req.hardware_model
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        return KnowledgeSearchResponse(
            query=req.query,
            normalized_english_query=normalized_query,
            passages=passages,
            related_incidents=incidents,
            rag_latency_ms=elapsed_ms,
            found=bool(passages or incidents),
        )

    async def _local_search_chunks(
        self, normalized_query: str, top_k: int
    ) -> list[KnowledgeChunkResponse]:
        chunks = await self.repo.list_knowledge_chunks()
        if not chunks:
            return []

        q_tokens = _tokenize(normalized_query)
        if not q_tokens:
            return []

        # Compute IDF across chunks for accurate technical ranking
        num_docs = len(chunks)
        df: dict[str, int] = {}
        chunk_tokens_map: list[list[str]] = []
        for chunk in chunks:
            toks = _tokenize(f"{chunk['section_title']} {chunk['content']} {chunk['document_id']}")
            chunk_tokens_map.append(toks)
            for unique_tok in set(toks):
                df[unique_tok] = df.get(unique_tok, 0) + 1

        scored: list[tuple[float, dict[str, Any]]] = []
        for chunk, toks in zip(chunks, chunk_tokens_map, strict=True):
            if not toks:
                continue
            tf_counts: dict[str, int] = {}
            for t in toks:
                tf_counts[t] = tf_counts.get(t, 0) + 1

            score = 0.0
            matched_terms = 0
            for qt in q_tokens:
                freq = tf_counts.get(qt, 0)
                if freq > 0:
                    matched_terms += 1
                    idf = math.log(1.0 + (num_docs - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
                    score += idf * (1.0 + math.log(freq))

            content_lower = chunk["content"].lower()
            if "amber led blinking" in content_lower and "amber" in q_tokens:
                score += 4.5
            if "psu-750w" in content_lower and ("psu" in q_tokens or "psu-750w" in q_tokens):
                score += 3.5
            if "recommended replacement component" in content_lower and matched_terms >= 2:
                score += 2.0
            if matched_terms >= 2 and score >= 1.5:
                scored.append((round(score, 3), chunk))

        docs = await self.repo.list_knowledge_documents()
        title_by_doc_id = {d["document_id"]: d["title"] for d in docs}
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            KnowledgeChunkResponse(
                chunk_id=chunk["chunk_id"],
                document_id=chunk["document_id"],
                document_name=chunk["document_name"],
                document_title=title_by_doc_id.get(
                    chunk["document_id"], chunk["document_name"]
                ),
                page_number=chunk["page_number"],
                section_title=chunk["section_title"],
                content=chunk["content"],
                relevance_score=score,
            )
            for score, chunk in scored[:top_k]
        ]

    async def _search_incidents(
        self,
        normalized_query: str,
        rack_id: str | None = None,
        hardware_model: str | None = None,
        limit: int = 3,
    ) -> list[IncidentTicketResponse]:
        incidents = await self.repo.list_incidents(limit=50)
        q_tokens = set(_tokenize(normalized_query))
        scored: list[tuple[float, dict[str, Any]]] = []
        for inc in incidents:
            haystack = (
                f"{inc['incident_id']} {inc.get('rack_id') or ''} {inc['hardware_model']} "
                f"{inc['symptom']} {inc['root_cause']} {inc.get('replaced_part_id') or ''}"
            )
            inc_tokens = set(_tokenize(haystack))
            overlap = len(q_tokens & inc_tokens)
            score = float(overlap)
            if rack_id and inc.get("rack_id") and inc["rack_id"].lower() == rack_id.lower():
                score += 3.0
            if hardware_model and hardware_model.lower() in inc["hardware_model"].lower():
                score += 1.5
            if score >= 2.0:
                scored.append((round(score, 2), inc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            IncidentTicketResponse(**inc, relevance_score=score)
            for score, inc in scored[:limit]
        ]
