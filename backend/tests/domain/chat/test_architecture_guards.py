from __future__ import annotations

import ast
from pathlib import Path


def test_stream_chat_use_case_delegates_trace_and_direct_response_helpers() -> None:
    service_source = Path("backend/app/application/chat/stream_chat.py").read_text(encoding="utf-8")

    assert "def _build_base_trace" not in service_source
    assert "def _build_document_metadata_answer" not in service_source
    assert "conversation_summary" not in service_source
    assert "ContextService" not in service_source
    assert "MemoryService" not in service_source


def test_chat_application_layer_has_no_thin_context_or_memory_wrappers() -> None:
    assert not Path("backend/app/application/chat/context_service.py").exists()
    assert not Path("backend/app/application/chat/memory_service.py").exists()
    assert not Path("backend/app/application/chat/context_selector.py").exists()
    assert not Path("backend/app/application/chat/memory_store.py").exists()


def test_chat_application_layer_promotes_query_planner_as_real_component() -> None:
    assert not Path("backend/app/application/chat/planner_service.py").exists()

    planner_source = Path("backend/app/application/chat/query_planner.py").read_text(encoding="utf-8")
    assert "class QueryPlanner" in planner_source
    assert "PlannerService" not in planner_source


def test_documents_chain_has_no_application_reader_middleman() -> None:
    assert not Path("backend/app/application/documents/reader.py").exists()

    assert not Path("backend/app/api/document_content.py").exists()
    assert not Path("backend/app/api/document_preview.py").exists()

    content_query_source = Path("backend/app/application/documents/queries.py").read_text(encoding="utf-8")
    route_source = Path("backend/app/api/routes/documents.py").read_text(encoding="utf-8")

    assert "class DocumentContentQuery" in content_query_source
    assert "class DocumentPreviewQuery" in content_query_source
    assert "DocumentReader" not in route_source
    assert "get_document_reader" not in route_source


def test_document_service_does_not_construct_infrastructure_dependencies() -> None:
    service_source = Path("backend/app/application/documents/service.py").read_text(encoding="utf-8")
    init_source = service_source.split("    def list_documents", maxsplit=1)[0]

    assert "EmbeddingProvider(" not in init_source
    assert "QdrantGateway(" not in init_source
    assert "parse_pdf_document(" not in init_source


def test_domain_layer_has_no_framework_or_infrastructure_imports() -> None:
    banned_prefixes = (
        "backend.app.api",
        "backend.app.application",
        "backend.app.db",
        "backend.app.infrastructure",
        "backend.app.integrations",
        "backend.app.schemas",
        "backend.app.serializers",
        "fastapi",
        "sqlalchemy",
    )
    offenders: list[str] = []

    for path in Path("backend/app/domain").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            module_name: str | None = None
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module_name = alias.name
                    if module_name.startswith(banned_prefixes):
                        offenders.append(f"{path}:{node.lineno}: import {module_name}")
            elif isinstance(node, ast.ImportFrom):
                module_name = node.module or ""
                if module_name.startswith(banned_prefixes):
                    offenders.append(f"{path}:{node.lineno}: from {module_name} import ...")

    assert offenders == []


def test_application_chat_layer_has_no_concrete_infrastructure_imports() -> None:
    banned_prefixes = (
        "backend.app.infrastructure",
        "sqlalchemy",
    )
    offenders: list[str] = []

    for path in Path("backend/app/application/chat").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            module_name: str | None = None
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module_name = alias.name
                    if module_name.startswith(banned_prefixes):
                        offenders.append(f"{path}:{node.lineno}: import {module_name}")
            elif isinstance(node, ast.ImportFrom):
                module_name = node.module or ""
                if module_name.startswith(banned_prefixes):
                    offenders.append(f"{path}:{node.lineno}: from {module_name} import ...")

    assert offenders == []


def test_chat_route_uses_dependency_injected_use_case() -> None:
    route_source = Path("backend/app/api/routes/chat.py").read_text(encoding="utf-8")

    assert "StreamChatUseCase(" not in route_source
    assert "Depends(get_stream_chat_use_case)" in route_source


def test_session_service_does_not_depend_on_document_service() -> None:
    service_source = Path("backend/app/application/sessions/service.py").read_text(encoding="utf-8")

    assert "DocumentService" not in service_source


def test_gitignore_covers_runtime_data_directory() -> None:
    gitignore = Path(".gitignore").read_text(encoding="utf-8")

    assert "backend/data/app.db" in gitignore
    assert "backend/data/source_docs/*" in gitignore
    assert "backend/data/manifests/*" in gitignore
