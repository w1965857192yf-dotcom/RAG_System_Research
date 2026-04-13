import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { SessionSummary } from "../../../types/api";
import { SidebarSessionManager } from "./SidebarSessionManager";

const sessions: SessionSummary[] = [
  {
    id: "session-1",
    title: "测试会话",
    session_summary: null,
    is_pinned: false,
    message_count: 2,
    active_document_id: "doc-1",
    active_document: {
      id: "doc-1",
      display_name: "课程 PDF",
      file_name: "course.pdf",
      file_url: "/api/documents/doc-1/content",
      parse_status: "ingested",
    },
    created_at: "2026-04-03T10:00:00Z",
    updated_at: "2026-04-03T11:00:00Z",
  },
];

describe("SidebarSessionManager", () => {
  it("triggers create and select actions", async () => {
    const user = userEvent.setup();
    const onCreate = vi.fn();
    const onSelect = vi.fn();

    render(
      <SidebarSessionManager
        sessions={sessions}
        currentSessionId={null}
        search=""
        onSearchChange={vi.fn()}
        onCreate={onCreate}
        onSelect={onSelect}
        onRename={vi.fn()}
        onDelete={vi.fn()}
        onTogglePin={vi.fn()}
        onClearHistory={vi.fn()}
        onOpenDocuments={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "新建会话" }));
    await user.click(screen.getByRole("button", { name: /测试会话/ }));

    expect(onCreate).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith("session-1");
  });
});
