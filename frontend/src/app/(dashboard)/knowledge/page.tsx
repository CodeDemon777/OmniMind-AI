"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  FileText,
  Loader2,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, knowledgeApi, modelsApi } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type { ProviderStatus } from "@/types/chat";
import type {
  DocumentDetail,
  DocumentItem,
  KnowledgeQueryResponse,
  RetrievedChunk,
} from "@/types/knowledge";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function KnowledgePage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [loadingDocs, setLoadingDocs] = useState(false);

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploading, setUploading] = useState(false);

  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [selectedProvider, setSelectedProvider] = useState("simulator");
  const [selectedModel, setSelectedModel] = useState("omnimind-sim-v1");

  const [mode, setMode] = useState<"query" | "search">("query");
  const [question, setQuestion] = useState("");
  const [running, setRunning] = useState(false);
  const [ragAnswer, setRagAnswer] = useState<KnowledgeQueryResponse | null>(null);
  const [searchResults, setSearchResults] = useState<RetrievedChunk[]>([]);
  const [embeddingLabel, setEmbeddingLabel] = useState<string | null>(null);

  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canModify =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadDocs = useCallback(async () => {
    if (!activeWorkspace) {
      setDocuments([]);
      return;
    }
    setLoadingDocs(true);
    try {
      const docs = await knowledgeApi.listDocuments(activeWorkspace.id);
      setDocuments(docs);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load documents.",
      });
    } finally {
      setLoadingDocs(false);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadDocs();
  }, [loadDocs]);

  useEffect(() => {
    (async () => {
      try {
        const list = await modelsApi.listProviders();
        setProviders(list);
        const first = list.find((p) => p.available && p.models.length > 0);
        if (first) {
          setSelectedProvider(first.id);
          setSelectedModel(first.models[0].id);
        }
      } catch {
        // leave simulator defaults
      }
    })();
  }, []);

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !uploadFile) return;
    setNotice(null);
    setUploading(true);
    try {
      const created = await knowledgeApi.uploadDocument(
        activeWorkspace.id,
        uploadFile,
        uploadTitle
      );
      setUploadFile(null);
      setUploadTitle("");
      await loadDocs();
      setNotice({
        type: "ok",
        text: `Indexed "${created.title}" (${created.chunk_count} chunks via ${created.embedding_provider}).`,
      });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Upload failed.",
      });
    } finally {
      setUploading(false);
    }
  };

  const handleInspect = async (docId: string) => {
    try {
      const detail = await knowledgeApi.getDocument(docId);
      setSelectedDoc(detail);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not load document details.",
      });
    }
  };

  const handleDelete = async (docId: string) => {
    try {
      await knowledgeApi.deleteDocument(docId);
      if (selectedDoc?.id === docId) setSelectedDoc(null);
      await loadDocs();
      setNotice({ type: "ok", text: "Document deleted." });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not delete document.",
      });
    }
  };

  const handleRunQuery = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !question.trim()) return;
    setNotice(null);
    setRunning(true);
    setRagAnswer(null);
    setSearchResults([]);
    try {
      if (mode === "query") {
        const resp = await knowledgeApi.query({
          workspace_id: activeWorkspace.id,
          question: question.trim(),
          top_k: 5,
          provider: selectedProvider,
          model: selectedModel,
        });
        setRagAnswer(resp);
        setSearchResults(resp.sources);
        setEmbeddingLabel(`${resp.embedding_provider} · ${resp.embedding_model}`);
      } else {
        const resp = await knowledgeApi.search({
          workspace_id: activeWorkspace.id,
          query: question.trim(),
          top_k: 5,
        });
        setSearchResults(resp.results);
        setEmbeddingLabel(`${resp.embedding_provider} · ${resp.embedding_model}`);
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "RAG request failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <BookOpen className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          Uploaded documents and pgvector embeddings are strictly isolated per workspace.
        </p>
        <Link
          href="/settings"
          className="mt-6 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
        >
          Go to Settings
        </Link>
      </div>
    );
  }

  const totalChunks = documents.reduce((acc, d) => acc + d.chunk_count, 0);
  const currentProvider = providers.find((p) => p.id === selectedProvider);

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                Knowledge Intelligence &amp; RAG
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 4
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Upload PDF, DOCX, TXT, or MD files · pgvector HNSW search · Cited Q&amp;A
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="font-mono text-xs text-slate-400">
              {documents.length} docs · {totalChunks} chunks
            </span>
            <select
              value={activeWorkspace.id}
              onChange={(e) => setActiveWorkspaceId(e.target.value)}
              className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200 outline-none focus:border-accent"
            >
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-6 py-8 lg:px-10">
        {notice ? (
          <div
            className={cn(
              "flex items-center justify-between gap-2 rounded-xl border px-4 py-3 text-xs",
              notice.type === "ok"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-rose-500/30 bg-rose-500/10 text-rose-300"
            )}
          >
            <span className="flex items-center gap-2">
              {notice.type === "ok" ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <AlertCircle className="h-4 w-4" />
              )}
              {notice.text}
            </span>
            <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white">
              Dismiss
            </button>
          </div>
        ) : null}

        <div className="grid gap-6 lg:grid-cols-5">
          {/* Upload + Documents List */}
          <div className="space-y-6 lg:col-span-2">
            <form
              onSubmit={handleUpload}
              className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Upload className="h-4 w-4 text-accent" />
                Upload &amp; Index Document
              </div>
              <input
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="Optional display title"
                disabled={!canModify}
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent disabled:opacity-50"
              />
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-canvas/60 px-4 py-5 text-center transition-colors hover:border-accent/50">
                <FileText className="h-5 w-5 text-slate-400" />
                <span className="mt-2 text-xs text-slate-300">
                  {uploadFile ? uploadFile.name : "Choose PDF, DOCX, TXT, or MD (max 15 MB)"}
                </span>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md"
                  disabled={!canModify}
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                  className="hidden"
                />
              </label>
              <button
                type="submit"
                disabled={!canModify || !uploadFile || uploading}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
              >
                {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                {uploading ? "Extracting & Embedding..." : "Upload & Ingest"}
              </button>
              {!canModify ? (
                <p className="text-[11px] text-amber-300/80">
                  Viewer role is read-only. Analyst or Org Admin required to upload.
                </p>
              ) : null}
            </form>

            <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100">
                  Workspace Documents
                </h2>
                {loadingDocs ? <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" /> : null}
              </div>

              {documents.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-500">
                  No documents indexed in this workspace yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {documents.map((doc) => (
                    <div
                      key={doc.id}
                      onClick={() => void handleInspect(doc.id)}
                      className={cn(
                        "cursor-pointer rounded-xl border p-3 text-xs transition-colors",
                        selectedDoc?.id === doc.id
                          ? "border-accent/40 bg-accent/10"
                          : "border-borderSubtle bg-canvas/50 hover:border-slate-700"
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-100">
                            {doc.title}
                          </p>
                          <p className="truncate font-mono text-[10px] text-slate-400">
                            {doc.filename} · {formatBytes(doc.file_size_bytes)} · {doc.chunk_count} chunks
                          </p>
                        </div>
                        {canModify ? (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleDelete(doc.id);
                            }}
                            className="rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300"
                            title="Delete document"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        ) : null}
                      </div>
                      <div className="mt-2 flex items-center justify-between text-[10px]">
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 font-medium",
                            doc.status === "indexed"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-rose-500/15 text-rose-300"
                          )}
                        >
                          {doc.status}
                        </span>
                        <span className="font-mono text-slate-500">
                          {doc.embedding_provider || "—"} · {formatTime(doc.created_at)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* RAG Query & Search Panel */}
          <div className="space-y-6 lg:col-span-3">
            <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex rounded-xl border border-borderSubtle bg-canvas p-1 text-xs">
                  <button
                    onClick={() => setMode("query")}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition-colors",
                      mode === "query"
                        ? "bg-accent text-white"
                        : "text-slate-400 hover:text-slate-200"
                    )}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Cited RAG Q&amp;A
                  </button>
                  <button
                    onClick={() => setMode("search")}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition-colors",
                      mode === "search"
                        ? "bg-accent text-white"
                        : "text-slate-400 hover:text-slate-200"
                    )}
                  >
                    <Search className="h-3.5 w-3.5" />
                    Semantic Search
                  </button>
                </div>

                {mode === "query" ? (
                  <div className="flex items-center gap-2">
                    <select
                      value={selectedProvider}
                      onChange={(e) => {
                        setSelectedProvider(e.target.value);
                        const p = providers.find((item) => item.id === e.target.value);
                        if (p?.models[0]) setSelectedModel(p.models[0].id);
                      }}
                      className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-[11px] text-slate-200 outline-none"
                    >
                      {providers.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                    <select
                      value={selectedModel}
                      onChange={(e) => setSelectedModel(e.target.value)}
                      className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-[11px] text-blue-300 outline-none"
                    >
                      {(currentProvider?.models || []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.id}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
              </div>

              <form onSubmit={handleRunQuery} className="flex gap-2.5">
                <input
                  type="text"
                  required
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder={
                    mode === "query"
                      ? "Ask a question about your uploaded documents..."
                      : "Search chunks semantically via pgvector..."
                  }
                  className="flex-1 rounded-xl border border-borderSubtle bg-canvas px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-accent"
                />
                <button
                  type="submit"
                  disabled={running || !question.trim()}
                  className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                  {mode === "query" ? "Ask" : "Search"}
                </button>
              </form>

              {embeddingLabel ? (
                <p className="font-mono text-[10px] text-slate-500">
                  Embeddings: {embeddingLabel}
                </p>
              ) : null}

              {ragAnswer ? (
                <div className="rounded-xl border border-accent/30 bg-canvas/70 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-blue-300">Grounded Answer</span>
                      {ragAnswer.verification ? (
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ring-1",
                            ragAnswer.verification.risk_level === "low" &&
                              "bg-emerald-500/15 text-emerald-300 ring-emerald-500/25",
                            ragAnswer.verification.risk_level === "medium" &&
                              "bg-amber-500/15 text-amber-300 ring-amber-500/25",
                            ragAnswer.verification.risk_level === "high" &&
                              "bg-rose-500/15 text-rose-300 ring-rose-500/25",
                            ragAnswer.verification.risk_level === "unverified" &&
                              "bg-slate-700/40 text-slate-300 ring-slate-600/30"
                          )}
                        >
                          {ragAnswer.verification.risk_level} risk ·{" "}
                          {ragAnswer.verification.supported_claims}/
                          {ragAnswer.verification.total_claims} claims supported
                        </span>
                      ) : null}
                    </div>
                    <span className="font-mono text-slate-400">
                      {ragAnswer.model} · {ragAnswer.latency_ms} ms
                    </span>
                  </div>
                  <p className="text-sm leading-relaxed text-slate-100 whitespace-pre-wrap">
                    {ragAnswer.answer}
                  </p>
                  {ragAnswer.verification && ragAnswer.verification.notes.length > 0 ? (
                    <div className="space-y-0.5 border-t border-borderSubtle/60 pt-2 text-[11px] text-amber-300/90">
                      {ragAnswer.verification.notes.map((n, i) => (
                        <p key={i}>• {n}</p>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}

              {searchResults.length > 0 ? (
                <div className="space-y-3">
                  <p className="text-xs font-semibold text-slate-300">
                    Retrieved Sources ({searchResults.length})
                  </p>
                  {searchResults.map((src) => (
                    <div
                      key={src.chunk_id}
                      className="rounded-xl border border-borderSubtle bg-canvas/50 p-3.5 text-xs space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-blue-300">
                          [{src.citation_index}] {src.filename}
                          {src.page_number ? ` · p.${src.page_number}` : ""}
                        </span>
                        <span className="font-mono text-[10px] text-emerald-300">
                          hybrid {src.score.toFixed(2)} · cos {src.cosine_similarity.toFixed(2)}
                        </span>
                      </div>
                      <p className="leading-relaxed text-slate-300 whitespace-pre-wrap">
                        {src.content}
                      </p>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>

            {selectedDoc ? (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-100">
                    Chunk Preview: {selectedDoc.title}
                  </h3>
                  <button
                    onClick={() => setSelectedDoc(null)}
                    className="text-xs text-slate-400 hover:text-white"
                  >
                    Close
                  </button>
                </div>
                <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                  {selectedDoc.chunks_preview.map((c) => (
                    <div
                      key={c.id}
                      className="rounded-lg border border-borderSubtle bg-canvas/60 p-3 text-xs"
                    >
                      <p className="mb-1 font-mono text-[10px] text-slate-400">
                        chunk #{c.chunk_index} · page {c.page_number ?? "—"} · {c.token_count} tok
                      </p>
                      <p className="text-slate-300 whitespace-pre-wrap">{c.content}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </>
  );
}
