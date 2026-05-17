export interface DocumentDigest {
  id: string;
  display_name: string;
  file_name: string;
  file_url: string;
  parse_status: string;
}

export interface TraceSummary {
  intent: string;
  rewritten_question: string;
  hit_count: number;
  top_score?: number | null;
  duration_ms: number;
  grounded: boolean;
}

export interface RetrievalTrace {
  mode?: string;
  strategy?: string;
  score_threshold?: number | null;
  candidate_hit_count?: number;
  filtered_hit_count?: number;
  error_type?: string;
  [key: string]: unknown;
}

export interface ReferenceItem {
  chunk_id: string;
  chunk_type: string;
  doc_id: string;
  doc_name: string;
  file_url: string;
  pages: number[];
  default_page: number;
  score?: number | null;
  preview_text: string;
}

export interface MessageRecord {
  id: string;
  role: "user" | "assistant";
  content: string;
  intent?: string | null;
  rewritten_question?: string | null;
  created_at: string;
  references: ReferenceItem[];
  trace_summary?: TraceSummary | null;
  retrieval_trace?: RetrievalTrace | null;
}

export interface DocumentSummary extends DocumentDigest {
  total_pages?: number | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface SessionSummary {
  id: string;
  title: string;
  is_pinned: boolean;
  message_count: number;
  active_document_id?: string | null;
  active_document?: DocumentDigest | null;
  created_at: string;
  updated_at: string;
}

export interface SessionDetail extends SessionSummary {
  messages: MessageRecord[];
}

export interface DocumentPreviewResponse {
  document_id: string;
  default_page: number;
  page_text: string;
}

export interface ResolvedPreview extends DocumentPreviewResponse {
  document?: DocumentDigest | null;
}

export interface StreamMetaPayload {
  session_id: string;
  user_message_id: string;
  intent: string;
  rewritten_question: string;
}

export interface StreamEndPayload {
  assistant_message_id: string;
  session_id: string;
  trace_summary?: TraceSummary | null;
  retrieval_trace?: RetrievalTrace | null;
}

export interface StreamErrorPayload {
  assistant_message_id: string;
  session_id?: string;
  message: string;
  error_type?: string;
  retrieval_trace?: RetrievalTrace | null;
}

export interface DocumentIngestResult {
  document_id: string;
  status: string;
  page_count: number;
  parsed_page_count: number;
  node_count: number;
  chunk_size: number;
  chunk_overlap: number;
  vector_store: string;
}
