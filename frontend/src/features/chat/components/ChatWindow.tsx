import { useEffect, useRef, useState } from "react";

import type { DocumentSummary, SessionDetail } from "../../../types/api";
import { AnswerMessageCard } from "./AnswerMessageCard";
import { TopHeader } from "./TopHeader";
import { Textarea } from "../../../components/ui/textarea";

type ChatWindowProps = {
  session: SessionDetail | null;
  documents: DocumentSummary[];
  loading: boolean;
  sending: boolean;
  error: string;
  copiedMessageId: string | null;
  onSend: (question: string) => void;
  onStop: () => void;
  onOpenDocumentViewer: (messageId: string, referenceIndex?: number) => void;
  onCopy: (messageId: string, content: string) => void;
  onSwitchDocument: (documentId: string) => void;
};

function SendIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M22 2L11 13" />
      <path d="M22 2L15 22L11 13L2 9L22 2Z" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor">
      <rect x="7" y="7" width="10" height="10" rx="2" />
    </svg>
  );
}

export function ChatWindow({
  session,
  documents,
  loading,
  sending,
  error,
  copiedMessageId,
  onSend,
  onStop,
  onOpenDocumentViewer,
  onCopy,
  onSwitchDocument,
}: ChatWindowProps) {
  const [draft, setDraft] = useState("");
  const listRef = useRef<HTMLDivElement | null>(null);
  const lastMessage = session?.messages[session.messages.length - 1] ?? null;
  const lastMessageContentLength = lastMessage?.content.length ?? 0;

  useEffect(() => {
    if (!listRef.current) {
      return;
    }
    listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [session?.messages.length, sending, lastMessageContentLength]);

  useEffect(() => {
    setDraft("");
  }, [session?.id]);

  const submit = () => {
    const value = draft.trim();
    if (!value) {
      return;
    }

    onSend(value);
    setDraft("");
  };

  return (
    <section className="flex min-h-0 flex-col overflow-hidden rounded-[32px] border border-slate-200/80 bg-white/95 shadow-shell backdrop-blur">
      <TopHeader
        session={session}
        documents={documents}
        onSwitchDocument={onSwitchDocument}
      />

      <div ref={listRef} className="thin-scrollbar flex-1 overflow-y-auto px-6 py-6">
        {loading ? (
          <div className="rounded-[28px] border border-slate-200 bg-slate-50 px-5 py-8 text-sm text-slate-500">
            正在加载会话内容...
          </div>
        ) : null}

        {!loading && error ? (
          <div className="rounded-[28px] border border-rose-100 bg-rose-50 px-5 py-8 text-sm leading-6 text-rose-600">
            {error}
          </div>
        ) : null}

        <div className="grid gap-4">
          {session?.messages.map((message, index) => (
            <AnswerMessageCard
              key={message.id}
              message={message}
              isStreaming={sending && index === session.messages.length - 1 && message.role === "assistant"}
              copied={copiedMessageId === message.id}
              onOpenDocumentViewer={onOpenDocumentViewer}
              onCopy={onCopy}
            />
          ))}
        </div>
      </div>

      <div className="border-t border-slate-200/80 bg-slate-50/90 px-6 py-5">
        <div className="rounded-[30px] border border-slate-200 bg-white px-4 py-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
            <Textarea
              rows={4}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
                  event.preventDefault();
                  submit();
                }
              }}
              placeholder="输入问题..."
              className="min-h-[108px] flex-1 border-0 px-0 py-0 text-[15px] leading-7 focus:border-transparent focus:shadow-none"
            />

            <div className="flex items-center justify-end gap-2 lg:w-auto">
              <button
                type="button"
                aria-label="停止生成"
                title="停止生成"
                onClick={onStop}
                disabled={!sending}
                className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-slate-600 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <StopIcon />
              </button>
              <button
                type="button"
                aria-label="发送问题"
                title="发送问题"
                onClick={submit}
                disabled={sending || !draft.trim()}
                className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-[#153a6b] text-white shadow-sm transition hover:bg-[#0f2e56] disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                <SendIcon />
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
