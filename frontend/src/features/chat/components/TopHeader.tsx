import type { ChangeEvent } from "react";

import type { DocumentSummary, SessionDetail } from "../../../types/api";
import { formatDocumentStatus } from "../../../lib/utils";
import { Badge } from "../../../components/ui/badge";

type TopHeaderProps = {
  session: SessionDetail | null;
  documents: DocumentSummary[];
  onSwitchDocument: (documentId: string) => void;
};

export function TopHeader({ session, documents, onSwitchDocument }: TopHeaderProps) {
  const activeDocumentId = session?.active_document_id ?? "";
  const hasDocuments = documents.length > 0;

  const handleDocumentChange = (event: ChangeEvent<HTMLSelectElement>) => {
    if (event.target.value) {
      onSwitchDocument(event.target.value);
    }
  };

  return (
    <header className="border-b border-slate-200/80 px-6 py-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          {session?.title ? (
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate font-display text-[1.6rem] font-semibold leading-none text-slate-900">
                {session.title}
              </h2>
              {session?.is_pinned ? <Badge className="bg-amber-50 text-amber-700">置顶</Badge> : null}
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex min-w-[248px] flex-col gap-1 rounded-[22px] border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
            <select
              value={activeDocumentId}
              onChange={handleDocumentChange}
              disabled={!hasDocuments}
              className="bg-transparent text-sm text-slate-800 outline-none disabled:text-slate-400"
            >
              <option value="" disabled>
                {hasDocuments ? "选择文档" : "暂无文档"}
              </option>
              {documents.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.display_name} · {formatDocumentStatus(document.parse_status)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
    </header>
  );
}
