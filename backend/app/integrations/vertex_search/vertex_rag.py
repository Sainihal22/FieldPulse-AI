"""Vertex AI Search (Discovery Engine) adapter for Stage 2 cross-language RAG."""

from google.cloud import discoveryengine_v1 as discoveryengine

from app.schemas.knowledge import KnowledgeChunkResponse


class VertexAISearchAdapter:
    """Queries a Vertex AI Search enterprise data store with extractive page citations."""

    def __init__(
        self,
        project_id: str,
        location: str,
        data_store_id: str,
    ) -> None:
        if not project_id or not data_store_id:
            raise ValueError(
                "GCP_PROJECT_ID and VERTEX_SEARCH_DATA_STORE_ID must be set "
                "when RAG_BACKEND=vertex_search"
            )
        self.project_id = project_id
        self.location = location
        self.data_store_id = data_store_id
        self.client = discoveryengine.SearchServiceAsyncClient()

    async def search(self, query: str, top_k: int = 5) -> list[KnowledgeChunkResponse]:
        """Execute a semantic search against Vertex AI Search and normalize citations."""
        serving_config = self.client.serving_config_path(
            project=self.project_id,
            location=self.location,
            data_store=self.data_store_id,
            serving_config="default_config",
        )
        request = discoveryengine.SearchRequest(
            serving_config=serving_config,
            query=query,
            page_size=top_k,
            content_search_spec=discoveryengine.SearchRequest.ContentSearchSpec(
                snippet_spec=discoveryengine.SearchRequest.ContentSearchSpec.SnippetSpec(
                    return_snippet=True
                ),
                extractive_content_spec=discoveryengine.SearchRequest.ContentSearchSpec.ExtractiveContentSpec(
                    max_extractive_answer_count=2,
                    max_extractive_segment_count=2,
                ),
            ),
        )
        pager = await self.client.search(request=request)
        results: list[KnowledgeChunkResponse] = []
        async for item in pager:
            doc = item.document
            struct = dict(doc.derived_struct_data) if doc.derived_struct_data else {}
            title = str(struct.get("title") or doc.id)
            link = str(struct.get("link") or title)
            doc_name = link.split("/")[-1] if "/" in link else title
            extractive = struct.get("extractive_segments") or struct.get("snippets") or []
            content = ""
            page_num = 1
            if extractive:
                first = dict(extractive[0])
                content = str(first.get("content") or first.get("snippet") or "")
                page_num = int(first.get("pageNumber") or 1)
            results.append(
                KnowledgeChunkResponse(
                    chunk_id=f"vx-{doc.id}-{page_num}",
                    document_id=doc.id,
                    document_name=doc_name,
                    page_number=page_num,
                    section_title=title,
                    content=content,
                    relevance_score=0.9,
                )
            )
            if len(results) >= top_k:
                break
        return results
