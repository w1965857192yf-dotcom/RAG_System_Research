from __future__ import annotations

from backend.app.domain.documents.types import DocumentSnapshot

SMALLTALK_FALLBACK = "你好，我可以帮助你基于当前 PDF 文档回答问题，也可以处理简单的问候和流程类问题。"
USER_PREFERENCE_FALLBACK = "收到。我会尽量按照你当前的偏好来回答。"
MISSING_DOCUMENT_FALLBACK = "当前会话还没有绑定可检索的 PDF 文档，请先上传并选择一个文档。"
NO_EVIDENCE_FALLBACK = "当前资料不足以支持确定答案，请尝试换一种问法，或确认问题是否与当前 PDF 内容相关。"
SYSTEM_ACTION_FALLBACK = "当前请求更像是系统或界面操作，请通过对应的页面按钮或接口来执行。"
OUT_OF_SCOPE_FALLBACK = "当前问题超出本系统支持范围，我主要负责基于当前 PDF 文档回答问题。"


def build_document_metadata_answer(question: str, document: DocumentSnapshot | None) -> str:
    if document is None:
        return "当前会话还没有绑定 PDF 文档。"

    normalized = question.lower()
    if any(marker in normalized for marker in ("多少页", "页数", "几页", "page", "pages")):
        if document.total_pages is None:
            return f"当前文档“{document.display_name}”的页数尚未解析完成。"
        return f"当前文档“{document.display_name}”共 {document.total_pages} 页。"
    if any(marker in normalized for marker in ("文件名", "文档名", "file name", "document name", "当前文档")):
        return f"当前文档是“{document.display_name}”，原始文件名为“{document.file_name}”。"
    if any(marker in normalized for marker in ("解析状态", "parse status")):
        return f"当前文档“{document.display_name}”的解析状态是 {document.parse_status}。"
    return f"当前文档是“{document.display_name}”。"
