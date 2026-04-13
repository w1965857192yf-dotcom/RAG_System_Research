import type { SessionSummary } from "../../../types/api";
import { formatDateTime } from "../../../lib/utils";
import { Badge } from "../../../components/ui/badge";
import { Button } from "../../../components/ui/button";
import { Input } from "../../../components/ui/input";

type SidebarSessionManagerProps = {
  sessions: SessionSummary[];
  currentSessionId?: string | null;
  search: string;
  onSearchChange: (value: string) => void;
  onCreate: () => void;
  onSelect: (sessionId: string) => void;
  onRename: (session: SessionSummary) => void;
  onDelete: (session: SessionSummary) => void;
  onTogglePin: (session: SessionSummary) => void;
  onClearHistory: () => void;
  onOpenDocuments: () => void;
};

export function SidebarSessionManager({
  sessions,
  currentSessionId,
  search,
  onSearchChange,
  onCreate,
  onSelect,
  onRename,
  onDelete,
  onTogglePin,
  onClearHistory,
  onOpenDocuments,
}: SidebarSessionManagerProps) {
  return (
    <aside className="flex min-h-0 flex-col overflow-hidden rounded-[30px] border border-slate-200/80 bg-white/95 shadow-shell backdrop-blur">
      <div className="border-b border-slate-200/80 px-5 py-5">
        <div className="grid gap-2">
          <Button className="w-full" onClick={onCreate}>
            新建会话
          </Button>
          <Button variant="secondary" className="w-full" onClick={onOpenDocuments}>
            文档中心
          </Button>
        </div>

        <Input
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="搜索会话标题"
          className="mt-4"
        />
      </div>

      <div className="thin-scrollbar flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {sessions.map((session) => {
          const isActive = session.id === currentSessionId;

          return (
            <article
              key={session.id}
              className={`rounded-[24px] border transition ${
                isActive
                  ? "border-[#c8d8f0] bg-[#eef4fc] shadow-sm"
                  : "border-slate-200 bg-white hover:border-slate-300"
              }`}
            >
              <button type="button" className="w-full px-4 py-4 text-left" onClick={() => onSelect(session.id)}>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="truncate text-sm font-semibold text-slate-900">{session.title}</p>
                      {session.is_pinned ? <Badge className="bg-amber-50 text-amber-700">置顶</Badge> : null}
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{formatDateTime(session.updated_at)}</p>
                  </div>
                  <Badge className={isActive ? "bg-[#153a6b] text-white" : "bg-slate-100 text-slate-700"}>
                    {session.message_count} 条
                  </Badge>
                </div>
              </button>

              <div className="flex gap-2 border-t border-slate-100 px-4 py-3">
                <Button
                  size="sm"
                  variant="ghost"
                  className="flex-1"
                  onClick={(event) => {
                    event.stopPropagation();
                    onRename(session);
                  }}
                >
                  重命名
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  className="flex-1"
                  onClick={(event) => {
                    event.stopPropagation();
                    onTogglePin(session);
                  }}
                >
                  {session.is_pinned ? "取消置顶" : "置顶"}
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  className="flex-1"
                  onClick={(event) => {
                    event.stopPropagation();
                    onDelete(session);
                  }}
                >
                  删除
                </Button>
              </div>
            </article>
          );
        })}
      </div>

      <div className="border-t border-slate-200/80 px-4 py-4">
        <Button variant="secondary" className="w-full" onClick={onClearHistory}>
          清空全部历史
        </Button>
      </div>
    </aside>
  );
}
