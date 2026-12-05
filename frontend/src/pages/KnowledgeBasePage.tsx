import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, BookOpen, CheckCircle2, FileText, Search, Trash2, Upload, X } from "lucide-react";
import { type ChangeEvent, useRef, useState } from "react";
import { Badge, Button, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";
import type {
  KnowledgeDocument,
  KnowledgeDocumentCategory,
  KnowledgeDocumentDeleteResponse,
  KnowledgeSearchResponse,
} from "@/types/api";

const MAX_PDF_BYTES = 25 * 1024 * 1024;

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const CATEGORY_META: Record<
  KnowledgeDocumentCategory,
  { label: string; tone: "blue" | "amber" | "indigo" | "emerald" | "rose" | "slate" }
> = {
  technical_manual: { label: "Technical Manual", tone: "blue" },
  incident_report: { label: "Incident Report", tone: "rose" },
  maintenance_checklist: { label: "Maintenance Checklist", tone: "emerald" },
  safety_guideline: { label: "Safety Guideline", tone: "amber" },
  inventory_catalogue: { label: "Inventory Catalogue", tone: "indigo" },
  warranty_agreement: { label: "Warranty & SLA", tone: "slate" },
  network_diagram: { label: "Network Diagram", tone: "indigo" },
  troubleshooting_faq: { label: "Troubleshooting & FAQ", tone: "blue" },
  sop: { label: "SOP", tone: "blue" },
  hardware_manual: { label: "Hardware Manual", tone: "amber" },
  network_doc: { label: "Network Doc", tone: "indigo" },
  rca: { label: "Historical RCA", tone: "emerald" },
};

const EIGHT_CATEGORY_OPTIONS: Array<{ value: KnowledgeDocumentCategory; label: string }> = [
  { value: "technical_manual", label: "1. Technical Manuals" },
  { value: "incident_report", label: "2. Incident Reports" },
  { value: "maintenance_checklist", label: "3. Maintenance Checklists" },
  { value: "safety_guideline", label: "4. Safety Guidelines" },
  { value: "inventory_catalogue", label: "5. Inventory Catalogues" },
  { value: "warranty_agreement", label: "6. Warranty & Service Agreements" },
  { value: "network_diagram", label: "7. Network & Infrastructure Diagrams" },
  { value: "troubleshooting_faq", label: "8. Troubleshooting Guides & FAQs" },
  { value: "sop", label: "9. Standard Operating Procedure (SOP)" },
  { value: "hardware_manual", label: "10. Hardware Maintenance Manual" },
  { value: "network_doc", label: "11. Server & Network Documentation" },
  { value: "rca", label: "12. Historical RCA Report" },
];

export function KnowledgeBasePage() {
  const queryClient = useQueryClient();
  const technician = useAuthStore((s) => s.technician);
  const isAdmin = technician?.role === "admin";
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [pendingDeleteDoc, setPendingDeleteDoc] = useState<KnowledgeDocument | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleteSuccess, setDeleteSuccess] = useState<KnowledgeDocumentDeleteResponse | null>(null);
  const deleteInFlightRef = useRef(false);
  const [categoryFilter, setCategoryFilter] = useState<"all" | KnowledgeDocumentCategory>("all");
  const [searchQuery, setSearchQuery] = useState("Rack 6 pe amber blink ho raha hai, SOP check karo");
  const [searchResult, setSearchResult] = useState<KnowledgeSearchResponse | null>(null);

  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadCategory, setUploadCategory] =
    useState<KnowledgeDocumentCategory>("technical_manual");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<{
    documentId: string;
    title: string;
    totalPages: number;
  } | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadInFlightRef = useRef(false);

  const resetFileInput = () => {
    setUploadFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    setUploadError(null);
    setUploadSuccess(null);
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      resetFileInput();
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Only .pdf enterprise documents are supported.");
      resetFileInput();
      return;
    }
    if (file.size === 0) {
      setUploadError("Selected PDF file is empty (0 bytes). Choose a valid PDF.");
      resetFileInput();
      return;
    }
    if (file.size > MAX_PDF_BYTES) {
      setUploadError("Selected PDF exceeds the 25 MB upload limit.");
      resetFileInput();
      return;
    }
    setUploadFile(file);
  };

  const handleClearFile = () => {
    resetFileInput();
    setUploadError(null);
    setUploadSuccess(null);
  };

  const { data: documents = [] } = useQuery({
    queryKey: ["knowledge", "documents"],
    queryFn: fieldpulseApi.listDocuments,
  });

  const countByCategory = (cat: KnowledgeDocumentCategory) =>
    documents.filter((d) => d.category === cat).length;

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
    mutationFn: (file: File) =>
      fieldpulseApi.uploadDocument(
        file,
        uploadTitle || file.name,
        uploadCategory,
      ),
    onSuccess: (doc) => {
      setUploadError(null);
      setUploadTitle("");
      resetFileInput();
      setUploadSuccess({
        documentId: doc.document_id,
        title: doc.title,
        totalPages: doc.total_pages,
      });
      if (categoryFilter !== "all" && categoryFilter !== doc.category) {
        setCategoryFilter("all");
      }
      setSelectedDocId(doc.document_id);
      void queryClient.invalidateQueries({ queryKey: ["knowledge", "documents"] });
    },
    onError: (err) => {
      setUploadSuccess(null);
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    },
    onSettled: () => {
      uploadInFlightRef.current = false;
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (documentId: string) => fieldpulseApi.deleteDocument(documentId),
    onSuccess: (res) => {
      setDeleteError(null);
      setDeleteSuccess(res);
      setPendingDeleteDoc(null);
      if (selectedDocId === res.document_id) {
        setSelectedDocId(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["knowledge", "documents"] });
    },
    onError: (err) => {
      setDeleteSuccess(null);
      setDeleteError(err instanceof Error ? err.message : "Failed to delete document");
    },
    onSettled: () => {
      deleteInFlightRef.current = false;
    },
  });

  const handleConfirmDelete = () => {
    if (!pendingDeleteDoc || deleteMutation.isPending || deleteInFlightRef.current) {
      return;
    }
    deleteInFlightRef.current = true;
    setDeleteError(null);
    setDeleteSuccess(null);
    deleteMutation.mutate(pendingDeleteDoc.document_id);
  };

  const handleUploadSubmit = () => {
    if (!uploadFile || uploadMutation.isPending || uploadInFlightRef.current) {
      return;
    }
    uploadInFlightRef.current = true;
    setUploadError(null);
    setUploadSuccess(null);
    uploadMutation.mutate(uploadFile);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">
          Enterprise Knowledge Base &amp; Cross-Language RAG
        </h2>
        <p className="text-sm text-slate-500">
          8 enterprise document categories: Technical Manuals, Incident Reports, Maintenance
          Checklists, Safety Guidelines, Inventory Catalogues, Warranty Agreements, Network
          Diagrams, Troubleshooting FAQs, plus SOPs.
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
              Upload Enterprise Document PDF
            </h3>
            {uploadError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
                <span>{uploadError}</span>
              </div>
            )}
            {uploadMutation.isPending && (
              <div
                role="status"
                className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-800"
              >
                Uploading and indexing PDF — extracting pages for RAG search...
              </div>
            )}
            {uploadSuccess && !uploadMutation.isPending && (
              <div
                role="status"
                className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs text-emerald-900 space-y-1.5"
              >
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-600" />
                  <div className="min-w-0 space-y-1">
                    <p className="font-semibold text-emerald-950 truncate">
                      {uploadSuccess.title}
                    </p>
                    <p className="text-emerald-800">
                      Successfully uploaded and indexed — Ready for RAG search
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone="emerald">
                        {uploadSuccess.totalPages}{" "}
                        {uploadSuccess.totalPages === 1 ? "page" : "pages"}
                      </Badge>
                      <Badge tone="slate">{uploadSuccess.documentId}</Badge>
                    </div>
                  </div>
                </div>
              </div>
            )}
            <input
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
              placeholder="Document Title"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <select
              aria-label="Document Category"
              value={uploadCategory}
              onChange={(e) => setUploadCategory(e.target.value as KnowledgeDocumentCategory)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {EIGHT_CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <div className="space-y-2">
              <input
                ref={fileInputRef}
                id="kb-pdf-file-input"
                type="file"
                accept=".pdf,application/pdf"
                aria-label="Choose PDF File"
                onChange={handleFileChange}
                className="sr-only"
              />
              <label
                htmlFor="kb-pdf-file-input"
                className="flex items-center justify-between gap-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5 text-xs text-slate-700 hover:border-blue-400 hover:bg-blue-50/40 focus-within:ring-2 focus-within:ring-blue-500 transition-colors cursor-pointer"
              >
                <span className="inline-flex items-center gap-2 font-semibold text-blue-700">
                  <Upload className="h-3.5 w-3.5" />
                  Choose PDF File
                </span>
                <span className="text-[11px] text-slate-500">PDF up to 25 MB</span>
              </label>

              {uploadFile && (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                    <span className="font-medium text-slate-800 truncate">
                      {uploadFile.name}
                    </span>
                    <Badge tone="slate">{formatFileSize(uploadFile.size)}</Badge>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    aria-label="Clear selected PDF"
                    disabled={uploadMutation.isPending}
                    onClick={handleClearFile}
                    className="px-2 py-1 text-[11px]"
                  >
                    <X className="h-3 w-3" />
                    Clear
                  </Button>
                </div>
              )}
            </div>
            <Button
              size="sm"
              className="w-full"
              disabled={!uploadFile || uploadMutation.isPending}
              onClick={handleUploadSubmit}
            >
              {uploadMutation.isPending ? "Uploading and indexing PDF..." : "Upload & Index PDF"}
            </Button>
          </Card>

          <Card className="p-4 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Indexed Documents ({filteredDocuments.length})
            </h3>
            {deleteError && !pendingDeleteDoc && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
                <span>{deleteError}</span>
              </div>
            )}
            {deleteSuccess && (
              <div
                role="status"
                className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-600" />
                <span>{deleteSuccess.message}</span>
              </div>
            )}
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => setCategoryFilter("all")}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  categoryFilter === "all"
                    ? "bg-blue-600 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                All ({documents.length})
              </button>
              {EIGHT_CATEGORY_OPTIONS.map((opt) => {
                const count = countByCategory(opt.value);
                if (count === 0) return null;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setCategoryFilter(opt.value)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                      categoryFilter === opt.value
                        ? "bg-blue-600 text-white"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {CATEGORY_META[opt.value].label} ({count})
                  </button>
                );
              })}
            </div>
            <div className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
              {filteredDocuments.map((doc) => {
                const catMeta = CATEGORY_META[doc.category] ?? { label: doc.category, tone: "slate" };
                return (
                  <div key={doc.document_id} className="flex items-stretch gap-1.5">
                    <button
                      type="button"
                      onClick={() => setSelectedDocId(doc.document_id)}
                      className={`flex-1 min-w-0 text-left rounded-lg border p-3 text-xs transition-colors cursor-pointer ${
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
                    {isAdmin && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        aria-label={`Delete ${doc.document_id}`}
                        title={`Delete ${doc.document_id}`}
                        disabled={deleteMutation.isPending}
                        onClick={() => {
                          setDeleteError(null);
                          setDeleteSuccess(null);
                          setPendingDeleteDoc(doc);
                        }}
                        className="px-2 text-rose-600 hover:bg-rose-50 hover:text-rose-700 shrink-0"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    )}
                  </div>
                );
              })}
            </div>
          </Card>
        </div>

        {/* Page Chunk Viewer */}
        <Card className="lg:col-span-2 p-5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
            <BookOpen className="h-4 w-4 text-blue-600" />
            {docDetail
              ? `${docDetail.document.document_name} — Extracted Pages`
              : "Select a Document"}
          </h3>
          {!docDetail ? (
            <p className="text-xs text-slate-500">
              Select any document across Technical Manuals, Incident Reports, Maintenance
              Checklists, Safety Guidelines, Inventory Catalogues, Warranty Agreements, Network
              Diagrams, Troubleshooting FAQs, or SOPs on the left to inspect its indexed pages.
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

      {isAdmin && pendingDeleteDoc && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-doc-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <Card className="w-full max-w-md p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3
                  id="delete-doc-dialog-title"
                  className="text-base font-bold text-slate-900"
                >
                  Confirm Document Deletion
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  This removes the document, its indexed RAG chunks, and its uploaded PDF file.
                </p>
              </div>
              <button
                type="button"
                aria-label="Close delete confirmation"
                disabled={deleteMutation.isPending}
                onClick={() => {
                  setDeleteError(null);
                  setPendingDeleteDoc(null);
                }}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
              <p className="font-semibold text-slate-900">{pendingDeleteDoc.title}</p>
              <p className="font-mono text-slate-600">ID: {pendingDeleteDoc.document_id}</p>
              {pendingDeleteDoc.is_demo_seeded && (
                <p className="text-amber-700 pt-1">
                  Note: Seeded demo documents are protected by the backend and cannot be deleted.
                </p>
              )}
            </div>

            {deleteError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
                <span>{deleteError}</span>
              </div>
            )}

            <div className="flex items-center justify-end gap-2">
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={deleteMutation.isPending}
                onClick={() => {
                  setDeleteError(null);
                  setPendingDeleteDoc(null);
                }}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                variant="danger"
                disabled={deleteMutation.isPending}
                onClick={handleConfirmDelete}
              >
                {deleteMutation.isPending ? "Deleting..." : "Confirm Delete"}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
