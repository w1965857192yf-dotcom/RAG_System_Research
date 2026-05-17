import { useMemo, useState } from "react";

import type { MessageRecord, RetrievalTrace } from "../../../types/api";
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
  onOpenDocumentViewer: (messageId: string, referenceIndex?: number) => void;
  onCopy: (messageId: string, content: string) => void;
};

function renderDetailValue(value?: string | null) {
  return value && value.trim() ? value : "未返回";
}

function getTraceNumber(trace: RetrievalTrace | null | undefined, key: keyof RetrievalTrace): number | null {
  const value = trace?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function formatPercent(value?: number | null): string {
  return value == null ? "未返回" : `${(value * 100).toFixed(1)}%`;
}

function formatThreshold(value?: number | null): string {
  return value == null ? "未设置" : value.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
}

function formatCount(value?: number | null): string {
  return `${value ?? 0} 条`;
}

function describeRetrievalStrategy(trace: RetrievalTrace | null | undefined): string {
  const strategy = typeof trace?.strategy === "string" ? trace.strategy : null;
  const hasThreshold = getTraceNumber(trace, "score_threshold") != null;

  if (strategy === "stream_error") {
    return "生成失败";
  }
  if (strategy === "missing_document") {
    return "未选择文档";
  }
  if (strategy === "vector_store_unavailable") {
    return "向量库不可用";
  }
  if (strategy === "dense_qdrant") {
    return hasThreshold ? "向量检索 + 相似度阈值过滤" : "向量检索";
  }
  if (strategy === "direct_answer") {
    return "直接回答";
  }
  if (strategy === "document_metadata") {
    return "文档信息回答";
  }
  if (strategy === "clarify_ambiguous_memory") {
    return "追问澄清";
  }
  if (strategy === "user_preference_ack") {
    return "偏好记录";
  }
  if (strategy === "out_of_scope") {
    return "范围外问题";
  }
  if (strategy === "system_action") {
    return "系统操作说明";
  }

  return "未返回";
}

function buildRetrievalConclusion({
  hasEvidence,
  isError,
  topScore,
  threshold,
}: {
  hasEvidence: boolean;
  isError: boolean;
  topScore?: number | null;
  threshold?: number | null;
}): string {
  if (isError) {
    return "生成失败 · 不展示证据";
  }
  if (hasEvidence) {
    return "已找到可追溯证据";
  }
  if (threshold != null && topScore != null && topScore < threshold) {
    return "候选片段未达到阈值，因此未作为回答依据";
  }
  return "未检索到可引用的文档依据";
}

function DetailMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-white px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{label}</p>
      <p className="mt-2 text-sm font-medium text-slate-700">{value}</p>
    </div>
  );
}

export function AnswerMessageCard({
  message,
  isStreaming = false,
  copied,
  onOpenDocumentViewer,
  onCopy,
}: AnswerMessageCardProps) {
  const isAssistant = message.role === "assistant";
  const [detailsOpen, setDetailsOpen] = useState(false);
  const rawReferences = useMemo(() => limitReferences(message.references, 6), [message.references]);
  const retrievalMode = typeof message.retrieval_trace?.mode === "string" ? message.retrieval_trace.mode : null;
  const retrievalStrategy =
    typeof message.retrieval_trace?.strategy === "string" ? message.retrieval_trace.strategy : null;
  const isError = retrievalMode === "error" || retrievalStrategy === "stream_error";
  const hasEvidence =
    isAssistant &&
    !isError &&
    rawReferences.length > 0 &&
    (message.trace_summary ? message.trace_summary.grounded && message.trace_summary.hit_count > 0 : true);
  const visibleReferences = hasEvidence ? rawReferences : [];
  const aggregatedPages = useMemo(
    () =>
      Array.from(new Set(visibleReferences.flatMap((reference) => getReferencePages(reference)))).sort((left, right) => left - right),
    [visibleReferences],
  );
  const topScore = message.trace_summary?.top_score;
  const threshold = getTraceNumber(message.retrieval_trace, "score_threshold");
  const candidateHitCount =
    getTraceNumber(message.retrieval_trace, "candidate_hit_count") ?? message.trace_summary?.hit_count ?? rawReferences.length;
  const filteredHitCount =
    getTraceNumber(message.retrieval_trace, "filtered_hit_count") ?? message.trace_summary?.hit_count ?? visibleReferences.length;
  const strategyLabel = describeRetrievalStrategy(message.retrieval_trace);
  const conclusion = buildRetrievalConclusion({
    hasEvidence,
    isError,
    topScore,
    threshold,
  });
  const compactSummary = [
    isError ? "生成失败 · 不展示证据" : hasEvidence ? `证据 ${filteredHitCount} 条` : "未命中文档",
    topScore != null ? `最高相似度 ${formatPercent(topScore)}` : null,
    threshold != null ? `阈值 ${formatThreshold(threshold)}` : null,
    message.trace_summary ? `${message.trace_summary.duration_ms} ms` : null,
  ].filter(Boolean);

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
                {detailsOpen ? "收起检索详情" : "检索详情"}
              </Button>
              {isStreaming ? <span className="text-xs text-slate-400">流式生成中...</span> : null}
            </div>

            {compactSummary.length > 0 ? (
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                {compactSummary.map((item) => (
                  <span key={item} className="rounded-full bg-slate-100 px-3 py-1">
                    {item}
                  </span>
                ))}
              </div>
            ) : null}

            <div
              className={cn(
                "grid overflow-hidden transition-[grid-template-rows,opacity,margin] duration-200",
                detailsOpen ? "mt-4 grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
              )}
            >
              <div className="min-h-0">
                <div className="rounded-[24px] border border-slate-200 bg-slate-50 px-4 py-4">
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <p className="text-sm font-semibold text-slate-900">检索概览</p>
                      <Badge className={hasEvidence ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-700"}>
                        {conclusion}
                      </Badge>
                    </div>
                    <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <DetailMetric label="策略" value={strategyLabel} />
                      <DetailMetric label="阈值" value={formatThreshold(threshold)} />
                      <DetailMetric label="候选命中" value={formatCount(candidateHitCount)} />
                      <DetailMetric label="有效证据" value={formatCount(filteredHitCount)} />
                      <DetailMetric label="最高相似度" value={formatPercent(topScore)} />
                      <DetailMetric label="耗时" value={`${message.trace_summary?.duration_ms ?? 0} ms`} />
                    </div>
                  </div>

                  <div className="mt-4">
                    <p className="text-sm font-semibold text-slate-900">问题处理</p>
                    <div className="mt-3 rounded-2xl bg-white px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">检索问题</p>
                      <p className="mt-2 text-sm leading-6 text-slate-700">
                        {renderDetailValue(message.rewritten_question)}
                      </p>
                    </div>
                  </div>

                  <div className="mt-4">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-semibold text-slate-900">证据列表</p>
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
                                  {reference.score != null ? ` · 相似度 ${(reference.score * 100).toFixed(1)}%` : ""}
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
                        {isError
                          ? "生成失败后不展示证据引用，请稍后重试。"
                          : "未检索到可引用的文档依据，因此这里不展示页码与原文跳转。"}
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
