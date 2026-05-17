import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MessageRecord } from "../../../types/api";
import { AnswerMessageCard } from "./AnswerMessageCard";

afterEach(() => cleanup());

function buildAssistantMessage(overrides?: Partial<MessageRecord>): MessageRecord {
  return {
    id: "assistant-1",
    role: "assistant",
    content: "这是一个测试回答。",
    intent: "qa",
    rewritten_question: "测试问题改写",
    created_at: "2026-04-06T10:00:00Z",
    references: [],
    trace_summary: {
      intent: "qa",
      rewritten_question: "测试问题改写",
      hit_count: 0,
      top_score: null,
      duration_ms: 120,
      grounded: false,
    },
    retrieval_trace: {
      mode: "direct",
      strategy: "direct_answer",
      candidate_hit_count: 0,
      filtered_hit_count: 0,
    },
    ...overrides,
  };
}

describe("AnswerMessageCard", () => {
  it("does not show page details when there is no retrieved evidence", async () => {
    const user = userEvent.setup();

    render(
      <AnswerMessageCard
        message={buildAssistantMessage()}
        copied={false}
        onOpenDocumentViewer={vi.fn()}
        onCopy={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "查看原文" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "检索详情" }));

    expect(screen.getByText("未检索到可引用的文档依据，因此这里不展示页码与原文跳转。")).toBeInTheDocument();
    expect(screen.queryByText("追溯页码")).not.toBeInTheDocument();
  });

  it("shows evidence details and jump action when references exist", async () => {
    const user = userEvent.setup();
    const onOpenDocumentViewer = vi.fn();

    render(
      <AnswerMessageCard
        message={buildAssistantMessage({
          references: [
            {
              chunk_id: "chunk-1",
              chunk_type: "page",
              doc_id: "doc-1",
              doc_name: "论文.pdf",
              file_url: "/api/documents/doc-1/content",
              pages: [3],
              default_page: 3,
              score: 0.91,
              preview_text: "这是命中的证据文本。",
            },
          ],
          trace_summary: {
            intent: "qa",
            rewritten_question: "测试问题改写",
            hit_count: 1,
            top_score: 0.91,
            duration_ms: 120,
            grounded: true,
          },
          retrieval_trace: {
            mode: "rag",
            strategy: "dense_qdrant",
            score_threshold: 0.35,
            candidate_hit_count: 3,
            filtered_hit_count: 1,
          },
        })}
        copied={false}
        onOpenDocumentViewer={onOpenDocumentViewer}
        onCopy={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "检索详情" }));
    await user.click(screen.getByRole("button", { name: "查看第 3 页原文" }));

    expect(screen.getByText("证据列表")).toBeInTheDocument();
    expect(screen.getByText(/第 3 页 · 相似度 91.0%/)).toBeInTheDocument();
    expect(screen.getByText("向量检索 + 相似度阈值过滤")).toBeInTheDocument();
    expect(screen.getByText("0.35")).toBeInTheDocument();
    expect(screen.getByText("3 条")).toBeInTheDocument();
    expect(screen.getAllByText("1 条").length).toBeGreaterThan(0);
    expect(screen.queryByText("dense_qdrant")).not.toBeInTheDocument();
    expect(onOpenDocumentViewer).toHaveBeenCalledWith("assistant-1", 0);
  });

  it("treats stream errors as non-evidence even when stale references exist", async () => {
    const user = userEvent.setup();

    render(
      <AnswerMessageCard
        message={buildAssistantMessage({
          content: "回答生成失败，请稍后重试。",
          references: [
            {
              chunk_id: "chunk-1",
              chunk_type: "page",
              doc_id: "doc-1",
              doc_name: "论文.pdf",
              file_url: "/api/documents/doc-1/content",
              pages: [3],
              default_page: 3,
              score: 0.91,
              preview_text: "旧引用不应该展示。",
            },
          ],
          trace_summary: null,
          retrieval_trace: {
            mode: "error",
            strategy: "stream_error",
            error_type: "RuntimeError",
          },
        })}
        copied={false}
        onOpenDocumentViewer={vi.fn()}
        onCopy={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "查看原文" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "检索详情" }));

    expect(screen.getAllByText("生成失败 · 不展示证据").length).toBeGreaterThan(0);
    expect(screen.queryByText("旧引用不应该展示。")).not.toBeInTheDocument();
  });
});
