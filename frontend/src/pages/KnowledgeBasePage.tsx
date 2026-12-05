import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, FileText, Search, Upload } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import type { KnowledgeDocument, KnowledgeSearchResponse } from "@/types/api";

const CATEGORY_META: Record<
  KnowledgeDocument["category"],
  { label: string; tone: "blue" | "amber" | "indigo" | "emerald" }
> = {
  sop: { label: "SOP", tone: "blue" },
  hardware_manual: { label: "Hardware Manual", tone: "amber" },
  network_doc: { label: "Network Doc", tone: "indigo" },
  rca: { label: "Historical RCA", tone: "emerald" },
};

export function KnowledgeBasePage() {
  const queryClient = useQueryClient();
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<"all" | KnowledgeDocument["category"]>("all");
  const [searchQuery, setSearchQuery] = useState("Rack 6 pe amber blink ho raha hai, SOP check karo");
  const [searchResult, setSearchResult] = useState<KnowledgeSearchResponse | null>(null);

  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadCategory, setUploadCategory] = useState<KnowledgeDocument["category"]>("sop");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const { data: documents = [] } = useQuery({
    queryKey: ["knowledge", "documents"],
    queryFn: fieldpulseApi.listDocuments,
  });

  const categoryCounts = {
    sop: documents.filter((d) => d.category === "sop").length,
    hardware_manual: documents.filter((d) => d.category === "hardware_manual").length,
    network_doc: documents.filter((d) => d.category === "network_doc").length,
    rca: documents.filter((d) => d.category === "rca").length,
  };

  const filteredDocuments =
    categoryFilter === "all"
      ? documents
      : documents.filter((d) => d.category === categoryFilter);

  const { data: docDetail } = useQuery({
    queryKey: ["knowledge", "document", selectedDocId],
    queryFn: () => fieldpulseApi.getDocument(selectedDocId!),
    enabled: Boolean(selectedDocId),
  });

  const searchMutation = useMutation({
    mutationFn: () => fieldpulseApi.searchKnowledge({ query: searchQuery, top_k: 5 }),
    onSuccess: (data) => setSearchResult(data),
  });

  const uploadMutation = useMutation({
    mutationFn: () => {
      if (!uploadFile) throw new Error("Choose a PDF file");
      return fieldpulseApi.uploadDocument(uploadFile, uploadTitle || uploadFile.name, uploadCategory);
    },
    onSuccess: (doc) => {
      setUploadError(null);
      setUploadTitle("");
      setUploadFile(null);
      setSelectedDocId(doc.document_id);
      void queryClient.invalidateQueries({ queryKey: ["knowledge", "documents"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">
          Enterprise Knowledge Base &amp; Cross-Language RAG
        </h2>
        <p className="text-sm text-slate-500">
          Indexed English SOP PDFs, hardware manuals, and historical RCA tickets.
        </p>
      </div>

      {/* Cross-Language Search Tester */}
      <Card className="p-5 space-y-4">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Search className="h-4 w-4 text-blue-600" />
          Cross-Language Search (All Languages Supported)
        </h3>
        <div className="flex flex-wrap gap-2">
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 min-w-[260px] rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            placeholder="Ask in any language (e.g., Hinglish, Nepali, Bengali, Spanish, English)..."
          />
          <Button onClick={() => searchMutation.mutate()} disabled={searchMutation.isPending}>
            {searchMutation.isPending ? "Searching..." : "Run RAG Search"}
          </Button>
        </div>

        {searchResult && (
          <div className="space-y-3 pt-2">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <span>Normalized Query:</span>
              <code className="rounded bg-slate-100 px-2 py-0.5 text-slate-800">
                {searchResult.normalized_english_query}
              </code>
              <Badge tone="blue">{searchResult.rag_latency_ms} ms</Badge>
            </div>
            {!searchResult.found ? (
              <p className="text-xs text-rose-700">
                No reliable documentation or RCA match found.
              </p>
            ) : (
              <div className="grid md:grid-cols-2 gap-3">
                {searchResult.passages.map((p) => (
                  <div key={p.chunk_id} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">
                        {p.document_name} · Page {p.page_number}
                      </span>
                      <Badge tone="emerald">Score {p.relevance_score}</Badge>
                    </div>
                    <p className="text-slate-600 mt-1">{p.content}</p>
                  </div>
                ))}
                {searchResult.related_incidents.map((inc) => (
                  <div
                    key={inc.incident_id}
                    className="rounded-lg border border-blue-200 bg-blue-50/40 p-3 text-xs"
                  >
                    <span className="font-bold text-blue-800">
                      Ticket #{inc.incident_id} · {inc.hardware_model}
                    </span>
                    <p className="text-slate-700 mt-1">{inc.resolution_steps}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Upload & Document List */}
        <div className="space-y-4">
          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Upload className="h-4 w-4 text-blue-600" />
              Upload Enterprise SOP PDF
            </h3>
            {uploadError && (
              <p className="text-xs text-rose-600 bg-rose-50 border border-rose-200 rounded p-2">
                {uploadError}
              </p>
            )}
            <input
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
              placeholder="Document Title"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <select
              value={uploadCategory}
              onChange={(e) => setUploadCategory(e.target.value as KnowledgeDocument["category"])}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="sop">Standard Operating Procedure (SOP)</option>
              <option value="hardware_manual">Hardware Maintenance Manual</option>
              <option value="network_doc">Server &amp; Network Documentation</option>
              <option value="rca">Historical RCA Report</option>
            </select>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              className="w-full text-xs text-slate-600"
            />
            <Button
              size="sm"
              className="w-full"
              disabled={!uploadFile || uploadMutation.isPending}
              onClick={() => uploadMutation.mutate()}
            >
              {uploadMutation.isPending ? "Indexing PDF..." : "Upload & Index PDF"}
            </Button>
          </Card>

          <Card className="p-4 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Indexed Documents ({filteredDocuments.length})
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {[
                { key: "all" as const, label: `All (${documents.length})` },
                { key: "sop" as const, label: `SOP (${categoryCounts.sop})` },
                {
                  key: "hardware_manual" as const,
                  label: `Hardware Manual (${categoryCounts.hardware_manual})`,
                },
                {
                  key: "network_doc" as const,
                  label: `Network Doc (${categoryCounts.network_doc})`,
                },
                {
                  key: "rca" as const,
                  label: `Historical RCA (${categoryCounts.rca})`,
                },
              ].map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setCategoryFilter(tab.key)}
                  className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                    categoryFilter === tab.key
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <div className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
              {filteredDocuments.map((doc) => {
                const catMeta = CATEGORY_META[doc.category];
                return (
                  <button
                    key={doc.document_id}
                    onClick={() => setSelectedDocId(doc.document_id)}
                    className={`w-full text-left rounded-lg border p-3 text-xs transition-colors cursor-pointer ${
                      selectedDocId === doc.document_id
                        ? "border-blue-500 bg-blue-50"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900 flex items-center gap-1.5">
                        <FileText className="h-3.5 w-3.5 text-blue-600" />
                        {doc.document_id}
                      </span>
                      <div className="flex items-center gap-1">
                        <Badge tone={catMeta.tone}>{catMeta.label}</Badge>
                        <Badge tone="slate">{doc.total_pages}p</Badge>
                      </div>
                    </div>
                    <p className="text-slate-600 mt-1 truncate">{doc.title}</p>
                  </button>
                );
              })}
            </div>
          </Card>
        </div>

        {/* Page Chunk Viewer */}
        <Card className="lg:col-span-2 p-5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
            <BookOpen className="h-4 w-4 text-blue-600" />
            {docDetail ? `${docDetail.document.document_name} — Extracted Pages` : "Select a Document"}
          </h3>
          {!docDetail ? (
            <p className="text-xs text-slate-500">
              Select an SOP or maintenance manual on the left to inspect its
              page-by-page indexed passages.
            </p>
          ) : (
            <div className="space-y-3 max-h-[560px] overflow-y-auto pr-1">
              {docDetail.chunks.map((chunk) => (
                <div key={chunk.chunk_id} className="rounded-lg border border-slate-200 p-3 text-xs">
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-bold text-blue-700">
                      Page {chunk.page_number} · {chunk.section_title}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">
                      {chunk.chunk_id}
                    </span>
                  </div>
                  <p className="text-slate-700 leading-relaxed">{chunk.content}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
