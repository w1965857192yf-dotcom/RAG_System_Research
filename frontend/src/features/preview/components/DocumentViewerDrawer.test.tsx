import { useState } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MessageRecord, ResolvedPreview } from "../../../types/api";
import { DocumentViewerDrawer } from "./DocumentViewerDrawer";

vi.mock("./PdfPreviewPanel", () => ({
  PdfPreviewPanel: ({ pageNumber }: { pageNumber?: number | null }) => <div>PDF page {pageNumber}</div>,
}));

const scrollIntoViewMock = vi.fn();

Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
  configurable: true,
  value: scrollIntoViewMock,
});

function buildMessage(): MessageRecord {
  return {
    id: "assistant-1",
    role: "assistant",
    content: "answer",
    created_at: "2026-04-08T08:00:00Z",
    references: [
      {
        chunk_id: "chunk-1",
        chunk_type: "page",
        doc_id: "doc-1",
        doc_name: "Alpha.pdf",
        file_url: "/api/documents/doc-1/content",
        pages: [11],
        default_page: 11,
        score: 0.93,
        preview_text: "First hit on page 11.",
      },
      {
        chunk_id: "chunk-foreign",
        chunk_type: "page",
        doc_id: "doc-2",
        doc_name: "Beta.pdf",
        file_url: "/api/documents/doc-2/content",
        pages: [7],
        default_page: 7,
        score: 0.92,
        preview_text: "Only hit in another document.",
      },
      {
        chunk_id: "chunk-2",
        chunk_type: "page",
        doc_id: "doc-1",
        doc_name: "Alpha.pdf",
        file_url: "/api/documents/doc-1/content",
        pages: [11],
        default_page: 11,
        score: 0.91,
        preview_text: "Second hit on page 11.",
      },
      {
        chunk_id: "chunk-3",
        chunk_type: "page",
        doc_id: "doc-1",
        doc_name: "Alpha.pdf",
        file_url: "/api/documents/doc-1/content",
        pages: [12],
        default_page: 12,
        score: 0.9,
        preview_text: "Hit on page 12.",
      },
    ],
  };
}

function buildPreview(reference: MessageRecord["references"][number]): ResolvedPreview {
  return {
    document_id: reference.doc_id,
    default_page: reference.default_page,
    page_text: `Page ${reference.default_page}`,
    document: {
      id: reference.doc_id,
      display_name: reference.doc_name,
      file_name: reference.doc_name,
      file_url: reference.file_url,
      parse_status: "ingested",
    },
  };
}

function ViewerHarness({ initialReferenceIndex }: { initialReferenceIndex: number }) {
  const sourceMessage = buildMessage();
  const [activeIndex, setActiveIndex] = useState(initialReferenceIndex);
  const activeReference = sourceMessage.references[activeIndex];

  return (
    <DocumentViewerDrawer
      open
      sourceMessage={sourceMessage}
      activeReference={activeReference}
      activeReferenceKey={activeReference.chunk_id}
      preview={buildPreview(activeReference)}
      loading={false}
      onClose={vi.fn()}
      onSelectReference={(_messageId, referenceIndex) => setActiveIndex(referenceIndex)}
    />
  );
}

describe("DocumentViewerDrawer", () => {
  beforeEach(() => {
    scrollIntoViewMock.mockClear();
  });

  afterEach(() => {
    cleanup();
  });

  it("navigates through the active document sequence and keeps same-page chunk switches in sync", async () => {
    const user = userEvent.setup();

    render(<ViewerHarness initialReferenceIndex={0} />);

    expect(screen.getByText("PDF page 11")).toBeInTheDocument();
    expect(screen.getByTestId("document-viewer-current-page")).toHaveTextContent("11");
    expect(screen.getByTestId("reference-card-chunk-1")).toHaveAttribute("aria-current", "true");

    scrollIntoViewMock.mockClear();

    await user.click(screen.getByRole("button", { name: "Next reference" }));

    expect(screen.getByText("PDF page 11")).toBeInTheDocument();
    expect(screen.getByTestId("document-viewer-current-page")).toHaveTextContent("11");
    expect(screen.getByTestId("reference-card-chunk-2")).toHaveAttribute("aria-current", "true");
    expect(scrollIntoViewMock.mock.contexts[scrollIntoViewMock.mock.contexts.length - 1]).toBe(
      screen.getByTestId("reference-card-chunk-2"),
    );

    await user.click(screen.getByRole("button", { name: "Next reference" }));

    expect(screen.getByText("PDF page 12")).toBeInTheDocument();
    expect(screen.getByTestId("document-viewer-current-page")).toHaveTextContent("12");
    expect(screen.getByTestId("reference-card-chunk-3")).toHaveAttribute("aria-current", "true");
  });

  it("disables previous and next when the active document only has one hit chunk", () => {
    render(<ViewerHarness initialReferenceIndex={1} />);

    expect(screen.getByRole("button", { name: "Previous reference" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next reference" })).toBeDisabled();
    expect(screen.getByTestId("document-viewer-current-page")).toHaveTextContent("7");
  });

  it("continues navigation from the chunk selected in the right sidebar list", async () => {
    const user = userEvent.setup();

    render(<ViewerHarness initialReferenceIndex={0} />);

    await user.click(screen.getByTestId("reference-card-chunk-2"));
    await user.click(screen.getByRole("button", { name: "Next reference" }));

    expect(screen.getByText("PDF page 12")).toBeInTheDocument();
    expect(screen.getByTestId("reference-card-chunk-3")).toHaveAttribute("aria-current", "true");
  });
});
