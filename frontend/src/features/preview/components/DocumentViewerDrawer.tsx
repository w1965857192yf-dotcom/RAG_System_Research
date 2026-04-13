import { useEffect, useRef, useState } from "react";

import type { DocumentDigest, MessageRecord, ResolvedPreview } from "../../../types/api";
import { cn, formatReference, getReferencePages } from "../../../lib/utils";
import { PdfPreviewPanel } from "./PdfPreviewPanel";
import { Badge } from "../../../components/ui/badge";
import { Button } from "../../../components/ui/button";

type DocumentViewerDrawerProps = {
  open: boolean;
  sourceMessage: MessageRecord | null;
  activeReference: MessageRecord["references"][number] | null;
  activeReferenceKey: string | null;
  preview: ResolvedPreview | null;
  loading: boolean;
  onClose: () => void;
  onSelectReference: (messageId: string, referenceIndex: number) => void;
};

function toDocumentDigest(reference?: MessageRecord["references"][number] | null): DocumentDigest | null {
  if (!reference) {
    return null;
  }

  return {
    id: reference.doc_id,
    display_name: reference.doc_name,
    file_name: reference.doc_name,
    file_url: reference.file_url,
    parse_status: "ingested",
  };
}

export function DocumentViewerDrawer({
  open,
  sourceMessage,
  activeReference,
  activeReferenceKey,
  preview,
  loading,
  onClose,
  onSelectReference,
}: DocumentViewerDrawerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const referenceCardRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [zoom, setZoom] = useState(1.15);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const references = sourceMessage?.references ?? [];
  const currentReferenceKey = activeReference?.chunk_id ?? activeReferenceKey;
  const previewDocument = toDocumentDigest(activeReference) ?? preview?.document ?? null;
  const hasEvidence = references.length > 0 && !!activeReference;
  const currentDocumentId = activeReference?.doc_id ?? previewDocument?.id ?? null;
  const currentPage =
    getReferencePages(activeReference)[0] ??
    activeReference?.default_page ??
    preview?.default_page ??
    1;
  const documentReferenceSequence = references.flatMap((reference, index) =>
    currentDocumentId && reference.doc_id === currentDocumentId ? [{ reference, index }] : [],
  );
  const currentSequenceIndex = documentReferenceSequence.findIndex(
    ({ reference }) => reference.chunk_id === currentReferenceKey,
  );
  const safeSequenceIndex = currentSequenceIndex >= 0 ? currentSequenceIndex : 0;
  const prevSequenceItem =
    safeSequenceIndex > 0 && documentReferenceSequence.length > 0
      ? documentReferenceSequence[safeSequenceIndex - 1]
      : null;
  const nextSequenceItem =
    safeSequenceIndex >= 0 && safeSequenceIndex < documentReferenceSequence.length - 1
      ? documentReferenceSequence[safeSequenceIndex + 1]
      : null;

  useEffect(() => {
    if (!open) {
      return;
    }

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [onClose, open]);

  useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(document.fullscreenElement === containerRef.current);
    };

    document.addEventListener("fullscreenchange", handleFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", handleFullscreenChange);
  }, []);

  useEffect(() => {
    if (!open) {
      setZoom(1.15);
    }
  }, [open]);

  useEffect(() => {
    if (!open || !currentReferenceKey) {
      return;
    }

    referenceCardRefs.current[currentReferenceKey]?.scrollIntoView({
      block: "nearest",
      behavior: "smooth",
    });
  }, [currentReferenceKey, open]);

  async function toggleFullscreen() {
    if (!containerRef.current) {
      return;
    }

    if (document.fullscreenElement === containerRef.current) {
      await document.exitFullscreen();
      return;
    }

    await containerRef.current.requestFullscreen();
  }

  return (
    <div
      className={cn(
        "fixed inset-0 z-40 transition duration-200",
        open ? "pointer-events-auto bg-slate-950/45 backdrop-blur-sm" : "pointer-events-none bg-transparent",
      )}
      onClick={onClose}
    >
      <aside
        ref={containerRef}
        className={cn(
          "absolute right-0 top-0 flex h-full w-full flex-col border-l border-slate-200 bg-white shadow-2xl transition-transform duration-300",
          isFullscreen ? "max-w-none" : "max-w-[min(1180px,92vw)]",
          open ? "translate-x-0" : "translate-x-full",
        )}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="border-b border-slate-200 px-6 py-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-[1.85rem] font-semibold text-slate-900">
                {previewDocument?.display_name || "原文依据"}
              </h2>
              {hasEvidence ? <Badge>{formatReference(activeReference)}</Badge> : null}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setZoom((value) => Math.max(0.8, Number((value - 0.15).toFixed(2))))}
                disabled={!hasEvidence}
              >
                缩小
              </Button>
              <Badge className="bg-slate-100 text-slate-700">{Math.round(zoom * 100)}%</Badge>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setZoom((value) => Math.min(2.4, Number((value + 0.15).toFixed(2))))}
                disabled={!hasEvidence}
              >
                放大
              </Button>
              <Button size="sm" variant="secondary" onClick={() => void toggleFullscreen()}>
                {isFullscreen ? "退出全屏" : "全屏查看"}
              </Button>
              <Button size="sm" variant="ghost" onClick={onClose}>
                关闭
              </Button>
            </div>
          </div>
        </div>

        {!hasEvidence ? (
          <div className="flex flex-1 items-center justify-center px-6">
            <div className="max-w-xl rounded-[28px] border border-dashed border-slate-200 bg-slate-50 px-6 py-8 text-center text-sm leading-7 text-slate-500">
              当前回答没有可追溯的 PDF 片段。
            </div>
          </div>
        ) : (
          <>
            <div className="border-b border-slate-200 px-6 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap gap-2">
                  {references.map((reference, index) => {
                    const isActive = reference.chunk_id === currentReferenceKey;

                    return (
                      <button
                        key={`${sourceMessage?.id}-${reference.chunk_id}-${index}`}
                        type="button"
                        onClick={() => sourceMessage && onSelectReference(sourceMessage.id, index)}
                        className={cn(
                          "rounded-full border px-3 py-2 text-xs font-medium transition",
                          isActive
                            ? "border-[#153a6b] bg-[#153a6b] text-white"
                            : "border-slate-200 bg-white text-slate-700 hover:border-[#9db7dd] hover:text-[#153a6b]",
                        )}
                      >
                        {reference.doc_name} · {formatReference(reference)}
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label="Previous reference"
                    onClick={() =>
                      prevSequenceItem != null &&
                      sourceMessage &&
                      onSelectReference(sourceMessage.id, prevSequenceItem.index)
                    }
                    disabled={prevSequenceItem == null}
                  >
                    上一页
                  </Button>
                  <Badge className="bg-slate-100 text-slate-700" data-testid="document-viewer-current-page">
                    第 {currentPage} 页
                  </Badge>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label="Next reference"
                    onClick={() =>
                      nextSequenceItem != null &&
                      sourceMessage &&
                      onSelectReference(sourceMessage.id, nextSequenceItem.index)
                    }
                    disabled={nextSequenceItem == null}
                  >
                    下一页
                  </Button>
                </div>
              </div>
            </div>

            <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_360px]">
              <div className="thin-scrollbar overflow-auto px-6 py-5">
                {loading ? (
                  <div className="rounded-[24px] border border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500">
                    正在加载 PDF 预览...
                  </div>
                ) : null}

                <PdfPreviewPanel
                  document={previewDocument}
                  pageNumber={currentPage}
                  scale={zoom}
                />
              </div>

              <div className="flex min-h-0 flex-col border-l border-slate-200 bg-slate-50/80">
                <div className="thin-scrollbar flex-1 overflow-y-auto px-5 py-5">
                  <div className="space-y-3">
                    {references.map((reference, index) => {
                      const isActive = reference.chunk_id === currentReferenceKey;

                      return (
                        <button
                          key={`${reference.chunk_id}-${index}`}
                          type="button"
                          ref={(node) => {
                            referenceCardRefs.current[reference.chunk_id] = node;
                          }}
                          data-testid={`reference-card-${reference.chunk_id}`}
                          aria-current={isActive ? "true" : undefined}
                          onClick={() => sourceMessage && onSelectReference(sourceMessage.id, index)}
                          className={cn(
                            "w-full rounded-[22px] border px-4 py-4 text-left transition",
                            isActive
                              ? "border-[#c8d8f0] bg-white shadow-sm"
                              : "border-slate-200 bg-white hover:border-slate-300",
                          )}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div>
                              <p className="text-sm font-semibold text-slate-900">{reference.doc_name}</p>
                              <p className="mt-1 text-xs text-slate-500">
                                {formatReference(reference)}
                                {reference.score != null ? ` · ${(reference.score * 100).toFixed(1)}%` : ""}
                              </p>
                            </div>
                            {isActive ? <Badge>当前</Badge> : null}
                          </div>

                          <div className="thin-scrollbar mt-3 max-h-[240px] overflow-y-auto overscroll-contain rounded-[18px] bg-slate-50 px-3 py-3">
                            <p className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-600">
                              {reference.preview_text}
                            </p>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}
