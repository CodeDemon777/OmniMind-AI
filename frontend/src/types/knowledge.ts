export interface DocumentItem {
  id: string;
  organization_id: string;
  workspace_id: string;
  uploaded_by: string | null;
  title: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  status: string;
  chunk_count: number;
  page_count: number;
  embedding_provider: string | null;
  embedding_model: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentChunkPreview {
  id: string;
  chunk_index: number;
  page_number: number | null;
  content: string;
  token_count: number;
}

export interface IngestionJobItem {
  id: string;
  status: string;
  chunks_created: number;
  embedding_provider: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface DocumentDetail extends DocumentItem {
  ingestion_jobs: IngestionJobItem[];
  chunks_preview: DocumentChunkPreview[];
}

export interface RetrievedChunk {
  citation_index: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  filename: string;
  chunk_index: number;
  page_number: number | null;
  content: string;
  cosine_similarity: number;
  score: number;
}

export interface KnowledgeSearchResponse {
  workspace_id: string;
  query: string;
  embedding_provider: string;
  embedding_model: string;
  results: RetrievedChunk[];
}

export interface KnowledgeVerificationReport {
  risk_level: "low" | "medium" | "high" | "unverified" | string;
  total_claims: number;
  supported_claims: number;
  unsupported_claims: number;
  unsupported_ratio: number;
  notes: string[];
  citations: {
    found_ids: number[];
    valid_ids: number[];
    invalid_ids: number[];
    uncited_sources: number[];
    is_valid: boolean;
    coverage: number;
  };
}

export interface KnowledgeQueryResponse {
  workspace_id: string;
  question: string;
  answer: string;
  provider: string;
  model: string;
  embedding_provider: string;
  embedding_model: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  sources: RetrievedChunk[];
  verification?: KnowledgeVerificationReport | null;
}
