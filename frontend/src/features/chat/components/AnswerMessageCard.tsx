import { useMemo, useState } from "react";

import type { MessageRecord } from "../../../types/api";
import {
  cn,
  formatDateTime,
  formatPageList,
  formatReference,
  getReferencePages,
  limitReferences,
} from "../../../lib/utils";
import { Badge } from "../../../components/ui/badge";
import { Button } from "../../../components/ui/button";

type AnswerMessageCardProps = {
  message: MessageRecord;
  isStreaming?: boolean;
  copied: boolean;
  sessionSummary?: string | null;
  onOpenDocumentViewer: (messageId: string, referenceIndex?: number) => void;
  onCopy: (messageId: string, content: string) => void;
};

function renderDetailValue(value?: string | null) {
  return value && value.trim() ? value : "未返回";
}

export function AnswerMessageCard({
  message,
  isStreaming = false,
  copied,
  sessionSummary,
  onOpenDocumentViewer,
  onCopy,
}: AnswerMessageCardProps) {
  const isAssistant = message.role === "assistant";
  const [detailsOpen, setDetailsOpen] = useState(false);
  const rawReferences = useMemo(() => limitReferences(message.references, 6), [message.references]);
  const hasEvidence =
    isAssistant &&
    rawReferences.length > 0 &&
    (message.trace_summary ? message.trace_summary.grounded && message.trace_summary.hit_count > 0 : true);
  const visibleReferences = hasEvidence ? rawReferences : [];
  const aggregatedPages = useMemo(
    () =>
      Array.from(new Set(visibleReferences.flatMap((reference) => getReferencePages(reference)))).sort((left, right) => left - right),
    [visibleReferences],
  );
  const retrievalMode = typeof message.retrieval_trace?.mode === "string" ? message.retrieval_trace.mode : null;
  const retrievalStrategy =
    typeof message.retrieval_trace?.strategy === "string" ? message.retrieval_trace.strategy : null;
  const topScore = message.trace_summary?.top_score;

  return (
    <article className={cn("flex items-start gap-3", isAssistant ? "justify-start" : "justify-end")}>
      {isAssistant ? (
        <div className="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-slate-700">
          AI
        </div>
      ) : null}

      <div
        className={cn(
          "max-w-[820px] rounded-[30px] border px-5 py-4 shadow-sm",
          isAssistant
            ? "border-slate-200 bg-white text-slate-800"
            : "border-[#1f4a80] bg-[#153a6b] text-white shadow-[0_20px_55px_rgba(21,58,107,0.22)]",
        )}
      >
        <div className={cn("flex items-center justify-between gap-4 text-xs", isAssistant ? "text-slate-400" : "text-blue-100")}>
          <span>{isAssistant ? "可追溯回答" : "用户提问"}</span>
          <span>{formatDateTime(message.created_at)}</span>
        </div>

        <div className="mt-3 whitespace-pre-wrap text-sm leading-7">
          {message.content || (isStreaming ? "正在生成回答..." : "")}
        </div>

        {isAssistant ? (
          <>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() => onOpenDocumentViewer(message.id, 0)}
                disabled={!hasEvidence}
              >
                查看原文
              </Button>
              <Button
                size="sm"
                variant={copied ? "secondary" : "ghost"}
                className={copied ? "font-semibold text-[#153a6b]" : ""}
                onClick={() => onCopy(message.id, message.content)}
              >
                {copied ? "已复制" : "复制回答"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setDetailsOpen((open) => !open)}>
                {detailsOpen ? "收起细节" : "细节"}
              </Button>
              {isStreaming ? <span className="text-xs text-slate-400">流式生成中...</span> : null}
            </div>

            <div
              className={cn(
                "grid overflow-hidden transition-[grid-template-rows,opacity,margin] duration-200",
                detailsOpen ? "mt-4 grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
              )}
            >
              <div className="min-h-0">
                <div className="rounded-[24px] border border-slate-200 bg-slate-50 px-4 py-4">
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">会话摘要</p>
                      <p className="mt-2 text-sm leading-6 text-slate-700">{renderDetailValue(sessionSummary)}</p>
                    </div>
                    <div className="rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">检索改写</p>
                      <p className="mt-2 text-sm leading-6 text-slate-700">
                        {renderDetailValue(message.rewritten_question)}
                      </p>
                    </div>
                  </div>

                  <div className="mt-3 grid gap-3 md:grid-cols-3">
                    <div className="rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">意图</p>
                      <p className="mt-2 text-sm font-medium text-slate-700">
                        {renderDetailValue(message.trace_summary?.intent || message.intent)}
                      </p>
                    </div>
                    <div className="rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">命中与耗时</p>
                      <p className="mt-2 text-sm font-medium text-slate-700">
                        {message.trace_summary?.hit_count ?? 0} 次命中 · {message.trace_summary?.duration_ms ?? 0} ms
                      </p>
                    </div>
                    <div className="rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">状态</p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <Badge className={hasEvidence ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-700"}>
                          {hasEvidence ? "已命中文档" : "未命中文档"}
                        </Badge>
                        {topScore != null ? (
                          <Badge className="bg-slate-100 text-slate-700">最高得分 {(topScore * 100).toFixed(1)}%</Badge>
                        ) : null}
                      </div>
                    </div>
                  </div>

                  {(retrievalMode || retrievalStrategy || hasEvidence) ? (
                    <div className="mt-3 grid gap-3 md:grid-cols-3">
                      {hasEvidence ? (
                        <div className="rounded-2xl bg-white px-4 py-3">
                          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">追溯页码</p>
                          <p className="mt-2 text-sm font-medium text-slate-700">{formatPageList(aggregatedPages)}</p>
                        </div>
                      ) : null}
                      {retrievalMode ? (
                        <div className="rounded-2xl bg-white px-4 py-3">
                          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">模式</p>
                          <p className="mt-2 text-sm font-medium text-slate-700">{retrievalMode}</p>
                        </div>
                      ) : null}
                      {retrievalStrategy ? (
                        <div className="rounded-2xl bg-white px-4 py-3">
                          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">策略</p>
                          <p className="mt-2 text-sm font-medium text-slate-700">{retrievalStrategy}</p>
                        </div>
                      ) : null}
                    </div>
                  ) : null}

                  <div className="mt-4">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-semibold text-slate-900">命中内容</p>
                      {hasEvidence ? (
                        <Badge className="bg-slate-100 text-slate-700">{visibleReferences.length} 条证据</Badge>
                      ) : null}
                    </div>

                    {hasEvidence ? (
                      <div className="mt-3 space-y-3">
                        {visibleReferences.map((reference, index) => (
                          <div key={`${message.id}-${reference.chunk_id}-${index}`} className="rounded-[22px] bg-white px-4 py-4">
                            <div className="flex flex-wrap items-start justify-between gap-3">
                              <div>
                                <p className="text-sm font-semibold text-slate-900">{reference.doc_name}</p>
                                <p className="mt-1 text-xs text-slate-500">
                                  {formatReference(reference)}
                                  {reference.score != null ? ` · ${(reference.score * 100).toFixed(1)}%` : ""}
                                </p>
                              </div>
                              <Button size="sm" variant="ghost" onClick={() => onOpenDocumentViewer(message.id, index)}>
                                查看{formatReference(reference)}原文
                              </Button>
                            </div>
                            <p className="mt-3 text-sm leading-6 text-slate-600">{reference.preview_text}</p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="mt-3 rounded-[22px] bg-white px-4 py-4 text-sm leading-6 text-slate-500">
                        未检索到可引用的文档依据，因此这里不展示页码与原文跳转。
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>

      {!isAssistant ? (
        <div className="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-full bg-white text-sm font-semibold text-[#153a6b] shadow-sm">
          我
        </div>
      ) : null}
    </article>
  );
}
