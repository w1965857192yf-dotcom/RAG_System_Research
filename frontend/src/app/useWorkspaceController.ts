import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  clearSessions,
  createSession,
  deleteDocument,
  deleteSession,
  getDocumentPreview,
  getSession,
  ingestDocument,
  listDocuments,
  listSessions,
  streamChat,
  updateSession,
  uploadDocument,
} from "../lib/api";
import { useUiStore } from "../store/ui-store";
import type {
  DocumentSummary,
  MessageRecord,
  ResolvedPreview,
  SessionDetail,
  SessionSummary,
  StreamEndPayload,
  StreamMetaPayload,
} from "../types/api";

type SessionPayload = Partial<{ title: string; active_document_id: string | null; is_pinned: boolean }>;

function toDocumentDigest(document?: {
  id: string;
  display_name: string;
  file_name: string;
  file_url: string;
  parse_status: string;
} | null) {
  if (!document) {
    return null;
  }

  return {
    id: document.id,
    display_name: document.display_name,
    file_name: document.file_name,
    file_url: document.file_url,
    parse_status: document.parse_status,
  };
}

export function useWorkspaceController() {
  const queryClient = useQueryClient();
  const {
    documentDrawerOpen,
    sessionSearch,
    focusedMessageId,
    selectedReferenceKey,
    previewTarget,
    openDocumentDrawer,
    closeDocumentDrawer,
    setSessionSearch,
    focusReference,
    resetPreview,
  } = useUiStore();

  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);
  const [streamMeta, setStreamMeta] = useState<StreamMetaPayload | null>(null);
  const [workspaceError, setWorkspaceError] = useState("");
  const [workspaceNotice, setWorkspaceNotice] = useState("");
  const [documentError, setDocumentError] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [busyDocumentId, setBusyDocumentId] = useState<string | null>(null);
  const [viewerOpen, setViewerOpen] = useState(false);
  const [viewerMessageId, setViewerMessageId] = useState<string | null>(null);
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const copyResetTimerRef = useRef<number | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["sessions", sessionSearch],
    queryFn: () => listSessions(sessionSearch),
  });

  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: listDocuments,
  });

  const currentSessionQuery = useQuery({
    queryKey: ["session", selectedSessionId],
    queryFn: () => getSession(selectedSessionId as string),
    enabled: Boolean(selectedSessionId),
  });

  const createSessionMutation = useMutation({
    mutationFn: (payload?: SessionPayload) => createSession(payload),
    onSuccess: async (session) => {
      setSelectedSessionId(session.id);
      await queryClient.invalidateQueries({ queryKey: ["sessions"] });
      await queryClient.invalidateQueries({ queryKey: ["session", session.id] });
    },
  });

  const uploadDocumentMutation = useMutation({
    mutationFn: ({ file, displayName }: { file: File; displayName?: string }) =>
      uploadDocument(file, displayName),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const sessions = sessionsQuery.data ?? [];
  const documents = documentsQuery.data ?? [];
  const currentSession = currentSessionQuery.data ?? null;
  const preferredDocument =
    currentSession?.active_document ??
    toDocumentDigest(documents.find((item) => item.parse_status === "ingested")) ??
    toDocumentDigest(documents[0]) ??
    null;

  useEffect(() => {
    if (!sessions.length) {
      setSelectedSessionId(null);
      return;
    }

    if (!selectedSessionId || !sessions.some((item) => item.id === selectedSessionId)) {
      setSelectedSessionId(sessions[0].id);
    }
  }, [selectedSessionId, sessions]);

  useEffect(() => {
    setViewerOpen(false);
    setViewerMessageId(null);
    resetPreview();
  }, [currentSession?.id, resetPreview]);

  useEffect(() => {
    return () => {
      if (copyResetTimerRef.current) {
        window.clearTimeout(copyResetTimerRef.current);
      }
    };
  }, []);

  const previewQuery = useQuery({
    queryKey: ["preview", previewTarget?.documentId, previewTarget?.pageNumber],
    enabled: Boolean(previewTarget),
    queryFn: async (): Promise<ResolvedPreview> => {
      if (!previewTarget) {
        throw new Error("Missing preview target");
      }

      const preview = await getDocumentPreview(previewTarget.documentId, previewTarget.pageNumber);
      const matchedDocument = documents.find((item) => item.id === previewTarget.documentId);
      return {
        document: toDocumentDigest(matchedDocument) ?? currentSession?.active_document ?? null,
        ...preview,
      };
    },
  });

  const sourceMessage =
    currentSession?.messages.find((message) => message.id === viewerMessageId) ??
    currentSession?.messages.find((message) => message.id === focusedMessageId) ??
    null;
  const activeReference =
    sourceMessage?.references.find((reference) => reference.chunk_id === selectedReferenceKey) ??
    sourceMessage?.references[0] ??
    null;
  const sessionSummary = streamMeta?.conversation_summary || currentSession?.session_summary || null;

  async function ensureSession(payload?: SessionPayload): Promise<SessionSummary> {
    if (selectedSessionId) {
      const existing = sessions.find((item) => item.id === selectedSessionId);
      if (existing) {
        return existing;
      }
    }

    return await createSessionMutation.mutateAsync(payload);
  }

  async function ensureSessionDetail(payload?: SessionPayload): Promise<SessionDetail | null> {
    const session = await ensureSession(payload);
    const detail = await getSession(session.id);
    queryClient.setQueryData(["session", session.id], detail);
    return detail;
  }

  async function handleCreateSession() {
    setWorkspaceError("");
    setWorkspaceNotice("");
    const payload = preferredDocument ? { active_document_id: preferredDocument.id } : undefined;
    await createSessionMutation.mutateAsync(payload);
    setWorkspaceNotice("已创建新的对话。");
  }

  async function handleRenameSession(session: SessionSummary | SessionDetail) {
    const nextTitle = window.prompt("输入新的会话标题", session.title);
    if (!nextTitle || nextTitle === session.title) {
      return;
    }

    const updated = await updateSession(session.id, { title: nextTitle });
    queryClient.setQueryData(["session", session.id], updated);
    await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    setWorkspaceNotice("会话标题已更新。");
  }

  async function handleTogglePin(session: SessionSummary) {
    const updated = await updateSession(session.id, { is_pinned: !session.is_pinned });
    queryClient.setQueryData(["session", session.id], updated);
    await queryClient.invalidateQueries({ queryKey: ["sessions"] });
  }

  async function handleDeleteSession(session: SessionSummary) {
    if (!window.confirm(`确定删除会话“${session.title}”吗？`)) {
      return;
    }

    await deleteSession(session.id);
    setViewerOpen(false);
    setViewerMessageId(null);
    if (session.id === selectedSessionId) {
      setSelectedSessionId(null);
    }
    await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    resetPreview();
  }

  async function handleClearSessions() {
    if (!window.confirm("确定清空全部会话历史吗？")) {
      return;
    }

    await clearSessions();
    setSelectedSessionId(null);
    setViewerOpen(false);
    setViewerMessageId(null);
    resetPreview();
    await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    setWorkspaceNotice("会话历史已清空。");
  }

  async function handleSwitchDocument(documentId: string) {
    setDocumentError("");
    setWorkspaceNotice("");

    if (!selectedSessionId) {
      await createSessionMutation.mutateAsync({ active_document_id: documentId });
      setWorkspaceNotice("已创建会话并绑定当前文档。");
      return;
    }

    const updated = await updateSession(selectedSessionId, { active_document_id: documentId });
    queryClient.setQueryData(["session", selectedSessionId], updated);
    await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    setWorkspaceNotice("当前文档已切换。");
  }

  async function handleUploadDocument(file: File, displayName?: string) {
    setDocumentError("");
    setWorkspaceError("");
    setWorkspaceNotice("");
    setBusyDocumentId("uploading");

    try {
      const document = await uploadDocumentMutation.mutateAsync({ file, displayName });
      setBusyDocumentId(document.id);

      await ingestDocument(document.id, true);
      await queryClient.invalidateQueries({ queryKey: ["documents"] });

      if (selectedSessionId) {
        const updated = await updateSession(selectedSessionId, { active_document_id: document.id });
        queryClient.setQueryData(["session", selectedSessionId], updated);
      } else {
        await createSessionMutation.mutateAsync({ active_document_id: document.id });
      }

      await queryClient.invalidateQueries({ queryKey: ["sessions"] });
      closeDocumentDrawer();
      setWorkspaceNotice(`《${document.display_name}》上传并解析完成。`);
    } catch (error) {
      const message = error instanceof Error ? error.message : "文档上传或解析失败";
      setDocumentError(message);
      throw error;
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function handleIngestDocument(documentId: string) {
    setDocumentError("");
    setWorkspaceNotice("");
    setBusyDocumentId(documentId);

    try {
      await ingestDocument(documentId, true);
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
      setWorkspaceNotice("文档解析完成。");
    } catch (error) {
      setDocumentError(error instanceof Error ? error.message : "文档解析失败");
      throw error;
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function handleDeleteDocument(document: Pick<DocumentSummary, "id" | "display_name">) {
    if (!window.confirm(`确定删除文档“${document.display_name}”吗？`)) {
      return;
    }

    setDocumentError("");
    setWorkspaceNotice("");
    setBusyDocumentId(document.id);

    try {
      await deleteDocument(document.id);

      if (currentSession?.active_document_id === document.id && selectedSessionId) {
        const fallbackDocument =
          documents.find((item) => item.id !== document.id && item.parse_status === "ingested") ??
          documents.find((item) => item.id !== document.id) ??
          null;
        const updated = await updateSession(selectedSessionId, {
          active_document_id: fallbackDocument?.id ?? null,
        });
        queryClient.setQueryData(["session", selectedSessionId], updated);
      }

      if (previewQuery.data?.document?.id === document.id) {
        setViewerOpen(false);
        setViewerMessageId(null);
        resetPreview();
      }

      await queryClient.invalidateQueries({ queryKey: ["documents"] });
      await queryClient.invalidateQueries({ queryKey: ["sessions"] });
      setWorkspaceNotice("文档已删除。");
    } catch (error) {
      setDocumentError(error instanceof Error ? error.message : "删除文档失败");
      throw error;
    } finally {
      setBusyDocumentId(null);
    }
  }

  function updateDraftMessage(
    sessionId: string,
    fallbackSession: SessionDetail | null,
    mutator: (draft: MessageRecord) => MessageRecord,
  ) {
    queryClient.setQueryData<SessionDetail | null>(["session", sessionId], (oldSession) => {
      const baseSession = oldSession ?? fallbackSession;
      if (!baseSession || baseSession.messages.length === 0) {
        return baseSession;
      }

      const nextMessages = [...baseSession.messages];
      const draft = nextMessages[nextMessages.length - 1];
      if (!draft || draft.role !== "assistant") {
        return baseSession;
      }

      nextMessages[nextMessages.length - 1] = mutator(draft);
      return { ...baseSession, messages: nextMessages };
    });
  }

  async function handleSend(question: string) {
    setWorkspaceError("");
    setWorkspaceNotice("");

    const sessionDetail =
      currentSession ??
      (await ensureSessionDetail({
        active_document_id: preferredDocument?.id ?? null,
      }));

    if (!sessionDetail) {
      return;
    }

    const sessionId = sessionDetail.id;
    const activeDocumentId = sessionDetail.active_document_id ?? preferredDocument?.id ?? undefined;

    const userMessage: MessageRecord = {
      id: `local-user-${Date.now()}`,
      role: "user",
      content: question,
      created_at: new Date().toISOString(),
      references: [],
    };

    const assistantDraft: MessageRecord = {
      id: `local-assistant-${Date.now()}`,
      role: "assistant",
      content: "",
      intent: null,
      rewritten_question: null,
      created_at: new Date().toISOString(),
      references: [],
      trace_summary: null,
      retrieval_trace: null,
    };

    queryClient.setQueryData<SessionDetail | null>(["session", sessionId], (oldSession) => {
      const baseSession = oldSession ?? sessionDetail;
      if (!baseSession) {
        return baseSession;
      }

      return {
        ...baseSession,
        messages: [...baseSession.messages, userMessage, assistantDraft],
      };
    });

    setIsSending(true);
    setStreamMeta(null);
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      await streamChat(
        {
          session_id: sessionId,
          question,
          document_id: activeDocumentId,
        },
        {
          onMeta: (payload) => {
            setStreamMeta(payload);
            updateDraftMessage(sessionId, sessionDetail, (draft) => ({
              ...draft,
              intent: payload.intent,
              rewritten_question: payload.rewritten_question,
            }));
          },
          onDelta: (payload) => {
            updateDraftMessage(sessionId, sessionDetail, (draft) => ({
              ...draft,
              content: `${draft.content}${payload.content}`,
            }));
          },
          onReferences: (payload) => {
            updateDraftMessage(sessionId, sessionDetail, (draft) => ({
              ...draft,
              references: payload.items,
            }));
          },
          onEnd: (payload: StreamEndPayload) => {
            updateDraftMessage(sessionId, sessionDetail, (draft) => ({
              ...draft,
              trace_summary: payload.trace_summary ?? null,
              retrieval_trace: payload.retrieval_trace ?? null,
            }));
            const conversationSummary = payload.conversation_summary;
            if (conversationSummary) {
              setStreamMeta((previous) =>
                previous
                  ? { ...previous, conversation_summary: conversationSummary }
                  : {
                      session_id: sessionId,
                      user_message_id: userMessage.id,
                      intent: assistantDraft.intent || "",
                      rewritten_question: assistantDraft.rewritten_question || "",
                      conversation_summary: conversationSummary,
                    },
              );
            }
          },
        },
        controller.signal,
      );
    } catch (error) {
      if ((error as Error).name !== "AbortError") {
        setWorkspaceError(error instanceof Error ? error.message : "发送问题失败");
      }
    } finally {
      setIsSending(false);
      abortControllerRef.current = null;
      await queryClient.invalidateQueries({ queryKey: ["session", sessionId] });
      await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    }
  }

  function handleStop() {
    abortControllerRef.current?.abort();
    setIsSending(false);
  }

  async function handleCopy(messageId: string, content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMessageId(messageId);
      if (copyResetTimerRef.current) {
        window.clearTimeout(copyResetTimerRef.current);
      }
      copyResetTimerRef.current = window.setTimeout(() => {
        setCopiedMessageId(null);
      }, 1800);
    } catch {
      setWorkspaceError("当前环境不支持写入剪贴板，请手动复制。");
    }
  }

  function handleOpenDocumentViewer(messageId: string, referenceIndex = 0) {
    if (!currentSession) {
      return;
    }

    const targetMessage = currentSession.messages.find((item) => item.id === messageId);
    if (!targetMessage) {
      return;
    }

    setViewerMessageId(messageId);
    const targetReference = targetMessage.references[referenceIndex];
    if (targetReference) {
      focusReference({
        messageId,
        reference: targetReference,
      });
    } else {
      resetPreview();
    }
    setViewerOpen(true);
  }

  return {
    drawers: {
      documentDrawerOpen,
      viewerOpen,
      openDocumentDrawer,
      closeDocumentDrawer,
      setViewerOpen,
    },
    sessions: {
      sessions,
      currentSession,
      sessionSearch,
      selectedSessionId,
      setSessionSearch,
      setSelectedSessionId,
      loading: currentSessionQuery.isLoading || sessionsQuery.isLoading,
      handleCreateSession,
      handleRenameSession,
      handleTogglePin,
      handleDeleteSession,
      handleClearSessions,
    },
    documents: {
      documents,
      preferredDocument,
      busyDocumentId,
      documentError,
      handleSwitchDocument,
      handleUploadDocument,
      handleIngestDocument,
      handleDeleteDocument,
    },
    chat: {
      workspaceError,
      workspaceNotice,
      isSending,
      copiedMessageId,
      sessionSummary,
      handleSend,
      handleStop,
      handleCopy,
    },
    preview: {
      sourceMessage,
      activeReference,
      selectedReferenceKey,
      previewData: previewQuery.data ?? null,
      previewLoading: previewQuery.isLoading,
      handleOpenDocumentViewer,
    },
  };
}
