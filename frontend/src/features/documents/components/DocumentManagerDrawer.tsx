import { useMemo, useState } from "react";

import type { DocumentSummary } from "../../../types/api";
import { formatDateTime, formatDocumentExtent, formatDocumentStatus } from "../../../lib/utils";
import { Badge } from "../../../components/ui/badge";
import { Button } from "../../../components/ui/button";
import { Input } from "../../../components/ui/input";

type DocumentManagerDrawerProps = {
  open: boolean;
  documents: DocumentSummary[];
  activeDocumentId: string | null;
  busyDocumentId: string | null;
  statusMessage: string;
  errorMessage: string;
  onClose: () => void;
  onUpload: (file: File, displayName?: string) => Promise<void>;
  onActivate: (documentId: string) => Promise<void>;
  onIngest: (documentId: string) => Promise<void>;
  onDelete: (document: DocumentSummary) => Promise<void>;
};

export function DocumentManagerDrawer({
  open,
  documents,
  activeDocumentId,
  busyDocumentId,
  statusMessage,
  errorMessage,
  onClose,
  onUpload,
  onActivate,
  onIngest,
  onDelete,
}: DocumentManagerDrawerProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [displayName, setDisplayName] = useState("");
  const isUploading = busyDocumentId === "uploading";

  const sortedDocuments = useMemo(
    () =>
      [...documents].sort((left, right) => {
        if (left.id === activeDocumentId) {
          return -1;
        }
        if (right.id === activeDocumentId) {
          return 1;
        }
        return new Date(right.updated_at).getTime() - new Date(left.updated_at).getTime();
      }),
    [activeDocumentId, documents],
  );

  const submitUpload = async () => {
    if (!selectedFile) {
      return;
    }

    try {
      await onUpload(selectedFile, displayName || selectedFile.name.replace(/\.[^.]+$/, ""));
      setSelectedFile(null);
      setDisplayName("");
    } catch {
      // Errors are surfaced by the parent component.
    }
  };

  return (
    <div
      className={`fixed inset-0 z-50 transition ${open ? "pointer-events-auto bg-slate-950/35 backdrop-blur-sm" : "pointer-events-none bg-transparent"}`}
      onClick={onClose}
    >
      <aside
        className={`absolute right-0 top-0 flex h-full w-full max-w-[430px] flex-col border-l border-slate-200 bg-white shadow-2xl transition-transform ${open ? "translate-x-0" : "translate-x-full"}`}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="border-b border-slate-200 px-6 py-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-2xl font-semibold text-slate-900">文档中心</h2>
            </div>
            <Button variant="ghost" onClick={onClose}>
              关闭
            </Button>
          </div>
        </div>

        <div className="space-y-3 border-b border-slate-200 px-6 py-5">
          {errorMessage ? (
            <div className="rounded-2xl border border-rose-100 bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {errorMessage}
            </div>
          ) : null}

          <div className="space-y-3 rounded-[24px] border border-slate-200 bg-slate-50 p-4">
            <p className="text-sm font-semibold text-slate-800">上传 PDF</p>

            <Input
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              placeholder="文档名称"
              disabled={isUploading}
            />

            <label className="flex cursor-pointer flex-col items-center justify-center rounded-[20px] border border-dashed border-slate-300 bg-white px-4 py-5 text-center transition hover:border-blue-300 hover:bg-blue-50/30">
              <span className="text-sm font-medium text-slate-700">
                {selectedFile ? selectedFile.name : "点击选择 PDF 文件"}
              </span>
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="sr-only"
                disabled={isUploading}
                onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
              />
            </label>

            <Button className="w-full" onClick={() => void submitUpload()} disabled={!selectedFile || isUploading}>
              {isUploading ? "上传并解析中..." : "上传并解析"}
            </Button>
          </div>
        </div>

        <div className="thin-scrollbar flex-1 overflow-y-auto px-6 py-5">
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="text-sm font-semibold text-slate-900">文档列表</p>
            <Badge className="bg-slate-100 text-slate-700">{sortedDocuments.length} 份</Badge>
          </div>

          <div className="space-y-3">
            {sortedDocuments.length === 0 ? (
              <div className="rounded-[24px] border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-sm leading-6 text-slate-500">
                暂无文档
              </div>
            ) : null}

            {sortedDocuments.map((document) => {
              const isActive = document.id === activeDocumentId;
              const isBusy = busyDocumentId === document.id;

              return (
                <article
                  key={document.id}
                  className={`rounded-[24px] border p-4 transition ${
                    isActive ? "border-blue-200 bg-blue-50/60 shadow-sm" : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-slate-900">{document.display_name}</h3>
                      <p className="mt-1 truncate text-xs text-slate-500">{document.file_name}</p>
                    </div>
                    <Badge className={isActive ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-700"}>
                      {isActive ? "已选中" : formatDocumentStatus(document.parse_status)}
                    </Badge>
                  </div>

                  <div className="mt-4 grid grid-cols-2 gap-3 text-xs text-slate-500">
                    <div>
                      <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">页数</p>
                      <p className="mt-1 font-medium text-slate-700">{formatDocumentExtent(document.metadata, document.total_pages)}</p>
                    </div>
                    <div>
                      <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">状态</p>
                      <p className="mt-1 font-medium text-slate-700">{formatDocumentStatus(document.parse_status)}</p>
                    </div>
                    <div>
                      <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">更新时间</p>
                      <p className="mt-1 font-medium text-slate-700">{formatDateTime(document.updated_at)}</p>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant={isActive ? "ghost" : "secondary"}
                      onClick={() => {
                        void onActivate(document.id).catch(() => undefined);
                      }}
                      disabled={isBusy || isUploading}
                    >
                      {isActive ? "已在当前会话" : "设为当前"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        void onIngest(document.id).catch(() => undefined);
                      }}
                      disabled={isBusy || isUploading}
                    >
                      {isBusy ? "处理中..." : "重新解析"}
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => {
                        void onDelete(document).catch(() => undefined);
                      }}
                      disabled={isBusy || isUploading}
                    >
                      删除
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </aside>
    </div>
  );
}
