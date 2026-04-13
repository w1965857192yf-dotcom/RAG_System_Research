import { useEffect, useRef, useState } from "react";
import { GlobalWorkerOptions, getDocument } from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";

import type { DocumentDigest } from "../../../types/api";
import { buildDocumentUrl } from "../../../lib/api";

GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

type PdfPreviewPanelProps = {
  document?: DocumentDigest | null;
  pageNumber?: number | null;
  scale?: number;
};

export function PdfPreviewPanel({
  document,
  pageNumber = 1,
  scale = 1.15,
}: PdfPreviewPanelProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pageFrameRef = useRef<HTMLDivElement | null>(null);
  const [statusText, setStatusText] = useState("请选择要预览的 PDF 页面");
  const [pdfDocument, setPdfDocument] = useState<PDFDocumentProxy | null>(null);
  const currentPage = pageNumber ?? 1;

  useEffect(() => {
    const src = buildDocumentUrl(document?.file_url);
    if (!src) {
      setPdfDocument(null);
      setStatusText("请选择要预览的 PDF 页面");
      return;
    }

    let cancelled = false;
    const loadingTask = getDocument(src);

    async function loadPdf() {
      try {
        setStatusText("正在加载 PDF...");
        const pdf = await loadingTask.promise;
        if (cancelled) {
          return;
        }

        setPdfDocument(pdf);
        setStatusText(`第 ${Math.min(Math.max(currentPage, 1), pdf.numPages)} / ${pdf.numPages} 页`);
      } catch (error) {
        if (!cancelled) {
          setPdfDocument(null);
          setStatusText(error instanceof Error ? error.message : "PDF 页面加载失败");
        }
      }
    }

    void loadPdf();

    return () => {
      cancelled = true;
      setPdfDocument(null);
      void loadingTask.destroy();
    };
  }, [currentPage, document?.file_url]);

  useEffect(() => {
    if (!pdfDocument || !canvasRef.current || !pageFrameRef.current) {
      return;
    }

    let cancelled = false;
    const activePdf = pdfDocument;
    let activeRenderTask: { cancel: () => void; promise: Promise<unknown> } | null = null;

    async function renderPage() {
      try {
        const safePage = Math.min(Math.max(currentPage, 1), activePdf.numPages);
        setStatusText(`正在渲染第 ${safePage} 页...`);

        const page = await activePdf.getPage(safePage);
        if (cancelled || !canvasRef.current || !pageFrameRef.current) {
          return;
        }

        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        const pageFrame = pageFrameRef.current;
        const context = canvas.getContext("2d");
        if (!context) {
          return;
        }

        const outputScale = window.devicePixelRatio || 1;
        canvas.width = Math.floor(viewport.width * outputScale);
        canvas.height = Math.floor(viewport.height * outputScale);
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;
        pageFrame.style.width = `${viewport.width}px`;
        pageFrame.style.height = `${viewport.height}px`;

        context.setTransform(outputScale, 0, 0, outputScale, 0, 0);
        activeRenderTask = page.render({ canvasContext: context, viewport });
        await activeRenderTask.promise;

        if (!cancelled) {
          setStatusText(`第 ${safePage} / ${activePdf.numPages} 页`);
        }
      } catch (error) {
        if (!cancelled) {
          setStatusText(error instanceof Error ? error.message : "PDF 页面渲染失败");
        }
      }
    }

    void renderPage();

    return () => {
      cancelled = true;
      activeRenderTask?.cancel();
    };
  }, [currentPage, pdfDocument, scale]);

  return (
    <div className="rounded-[24px] border border-slate-200 bg-slate-50 p-3">
      <div className="mb-3 text-xs text-slate-500">{statusText}</div>
      <div className="thin-scrollbar max-h-[68vh] overflow-auto rounded-[20px] border border-slate-200 bg-white p-4">
        <div ref={pageFrameRef} className="relative mx-auto">
          <canvas ref={canvasRef} className="mx-auto block max-w-full" />
        </div>
      </div>
    </div>
  );
}
