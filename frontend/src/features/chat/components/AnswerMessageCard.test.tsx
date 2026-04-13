import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { MessageRecord } from "../../../types/api";
import { AnswerMessageCard } from "./AnswerMessageCard";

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
        sessionSummary="会话摘要"
        onOpenDocumentViewer={vi.fn()}
        onCopy={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "查看原文" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "细节" }));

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
        })}
        copied={false}
        sessionSummary="会话摘要"
        onOpenDocumentViewer={onOpenDocumentViewer}
        onCopy={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "细节" }));
    await user.click(screen.getByRole("button", { name: "查看第 3 页原文" }));

    expect(screen.getByText("追溯页码")).toBeInTheDocument();
    expect(screen.getByText("第 3 页")).toBeInTheDocument();
    expect(onOpenDocumentViewer).toHaveBeenCalledWith("assistant-1", 0);
  });
});
