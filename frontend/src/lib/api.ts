import type {
  DocumentIngestResult,
  DocumentPreviewResponse,
  DocumentSummary,
  ReferenceItem,
  SessionDetail,
  SessionSummary,
  StreamEndPayload,
  StreamErrorPayload,
  StreamMetaPayload,
  TraceSummary,
} from "../types/api";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api";

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function buildDocumentUrl(fileUrl?: string | null): string | null {
  if (!fileUrl) {
    return null;
  }
  if (fileUrl.startsWith("http://") || fileUrl.startsWith("https://")) {
    return fileUrl;
  }
  const apiOrigin = new URL(API_BASE_URL).origin;
  return `${apiOrigin}${fileUrl}`;
}

export function listSessions(search?: string): Promise<SessionSummary[]> {
  const params = new URLSearchParams();
  if (search?.trim()) {
    params.set("search", search.trim());
  }
  const query = params.toString();
  return http<SessionSummary[]>(`/sessions${query ? `?${query}` : ""}`);
}

export function createSession(payload?: Partial<{ title: string; active_document_id: string | null; is_pinned: boolean }>) {
  return http<SessionSummary>("/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload ?? {}),
  });
}

export function getSession(sessionId: string): Promise<SessionDetail> {
  return http<SessionDetail>(`/sessions/${sessionId}`);
}

export function updateSession(
  sessionId: string,
  payload: Partial<{ title: string | null; active_document_id: string | null; is_pinned: boolean }>,
): Promise<SessionDetail> {
  return http<SessionDetail>(`/sessions/${sessionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteSession(sessionId: string): Promise<void> {
  return http<void>(`/sessions/${sessionId}`, { method: "DELETE" });
}

export function clearSessions(): Promise<{ deleted_count: number }> {
  return http<{ deleted_count: number }>("/sessions", { method: "DELETE" });
}

export function listDocuments(): Promise<DocumentSummary[]> {
  return http<DocumentSummary[]>("/documents");
}

export function updateDocument(documentId: string, payload: { display_name?: string | null }) {
  return http<DocumentSummary>(`/documents/${documentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function uploadDocument(file: File, displayName?: string) {
  const formData = new FormData();
  formData.append("file", file);
  if (displayName?.trim()) {
    formData.append("display_name", displayName.trim());
  }
  return http<DocumentSummary>("/documents/upload", {
    method: "POST",
    body: formData,
  });
}

export function ingestDocument(documentId: string, forceReingest = true) {
  return http<DocumentIngestResult>(`/documents/${documentId}/ingest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ force_reingest: forceReingest }),
  });
}

export function deleteDocument(documentId: string): Promise<void> {
  return http<void>(`/documents/${documentId}`, { method: "DELETE" });
}

export function getDocumentPreview(documentId: string, pageNumber: number): Promise<DocumentPreviewResponse> {
  return http<DocumentPreviewResponse>(`/documents/${documentId}/preview?page_number=${pageNumber}`);
}

type StreamHandlers = {
  onMeta?: (payload: StreamMetaPayload) => void;
  onDelta?: (payload: { content: string }) => void;
  onReferences?: (payload: { items: ReferenceItem[] }) => void;
  onEnd?: (payload: StreamEndPayload) => void;
  onError?: (payload: StreamErrorPayload) => void;
};

export async function streamChat(
  payload: { session_id: string; question: string; document_id?: string | null },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new Error(`Stream failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      const rest = buffer.trim();
      if (rest) {
        handleSseBlock(rest, handlers);
      }
      break;
    }

    buffer += decoder.decode(value, { stream: true });

    while (buffer.includes("\n\n")) {
      const boundary = buffer.indexOf("\n\n");
      const block = buffer.slice(0, boundary).trim();
      buffer = buffer.slice(boundary + 2);
      if (block) {
        handleSseBlock(block, handlers);
      }
    }
  }
}

function handleSseBlock(block: string, handlers: StreamHandlers): void {
  const lines = block.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event: "));
  const dataLine = lines.find((line) => line.startsWith("data: "));
  if (!eventLine || !dataLine) {
    return;
  }

  const eventName = eventLine.replace("event: ", "").trim();
  const payload = JSON.parse(dataLine.replace("data: ", "").trim()) as
    | StreamMetaPayload
    | { content: string }
    | { items: ReferenceItem[] }
    | StreamEndPayload
    | StreamErrorPayload
    | { trace_summary?: TraceSummary };

  if (eventName === "meta") {
    handlers.onMeta?.(payload as StreamMetaPayload);
    return;
  }
  if (eventName === "delta") {
    handlers.onDelta?.(payload as { content: string });
    return;
  }
  if (eventName === "references") {
    handlers.onReferences?.(payload as { items: ReferenceItem[] });
    return;
  }
  if (eventName === "end") {
    handlers.onEnd?.(payload as StreamEndPayload);
    return;
  }
  if (eventName === "error") {
    handlers.onError?.(payload as StreamErrorPayload);
  }
}
