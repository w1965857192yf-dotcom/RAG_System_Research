# Architecture Health Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tighten the project architecture after the health check by clarifying Document/Session boundaries, removing avoidable API/database mixing, and adding guard tests so the cleaner shape does not regress.

**Architecture:** Keep the existing layered direction: `api` handles HTTP only, `application` orchestrates use cases and read queries, `domain` contains framework-free rules/ports/types, and `infrastructure` owns concrete adapters. This phase avoids a broad rewrite of document ingestion internals; instead it introduces safer dependency injection, moves read query classes out of `api`, clarifies duplicate names, and extends architecture tests around the most important boundaries.

**Tech Stack:** FastAPI, SQLAlchemy, Pydantic, pytest, React/Vite/TypeScript.

---

## File Structure

- Modify: `backend/app/application/documents/service.py`
  - Rename the local rollback snapshot to avoid colliding with the domain `DocumentSnapshot`.
  - Accept embedding/vector/PDF-parser dependencies through constructor parameters so composition can live at the API dependency boundary.
- Create: `backend/app/application/documents/queries.py`
  - Move document preview/content read query classes here from `backend/app/api`.
- Modify: `backend/app/api/deps.py`
  - Compose concrete document service dependencies in one place.
  - Import document query classes from the application layer.
- Modify: `backend/app/api/routes/documents.py`
  - Import query classes from the application layer.
- Modify: `backend/tests/domain/chat/test_architecture_guards.py`
  - Update the document query location assertion.
  - Add guards against direct infrastructure construction inside `DocumentService`.
  - Add a guard that `api` does not own document read query classes.
- Modify: `backend/tests/application/test_document_ingest_regressions.py`
  - Inject fake dependencies instead of monkeypatching concrete providers in the application service.
- Modify: `backend/tests/api/test_api_workflow.py`
  - Patch concrete dependencies at the composition boundary when testing Qdrant behavior.

---

### Task 1: Lock The Boundary In Tests

**Files:**
- Modify: `backend/tests/domain/chat/test_architecture_guards.py`

- [x] Add assertions that document content/preview query classes live in `backend/app/application/documents/queries.py`.
- [x] Add assertions that `backend/app/api/document_content.py` and `backend/app/api/document_preview.py` no longer exist.
- [x] Add assertions that `DocumentService.__init__` does not construct `EmbeddingProvider` or `QdrantGateway` directly.
- [x] Run: `.venv\Scripts\python.exe -m pytest backend/tests/domain/chat/test_architecture_guards.py -q`
- [x] Expected red result before implementation: failures for query location and direct construction.

### Task 2: Move Document Read Queries Out Of API

**Files:**
- Create: `backend/app/application/documents/queries.py`
- Delete: `backend/app/api/document_content.py`
- Delete: `backend/app/api/document_preview.py`
- Modify: `backend/app/api/deps.py`
- Modify: `backend/app/api/routes/documents.py`

- [x] Move `DocumentContentQuery`, `DocumentFile`, and `DocumentPreviewQuery` into `application/documents/queries.py`.
- [x] Update imports in API dependency wiring and document routes.
- [x] Run: `.venv\Scripts\python.exe -m pytest backend/tests/domain/chat/test_architecture_guards.py backend/tests/api/test_api_workflow.py -q`
- [x] Expected green result after implementation: architecture guards and API workflow tests pass.

### Task 3: Inject Document Service Infrastructure Dependencies

**Files:**
- Modify: `backend/app/application/documents/service.py`
- Modify: `backend/app/api/deps.py`
- Modify: `backend/tests/application/test_document_ingest_regressions.py`
- Modify: `backend/tests/api/test_api_workflow.py`

- [x] Define small protocols in `service.py` for embedding, vector store, and PDF parser behavior used by document ingestion.
- [x] Change `DocumentService.__init__` to receive `embedding_provider`, `vector_store`, and `parse_pdf` dependencies instead of constructing concrete infrastructure classes.
- [x] Add a `build_document_service(db)` helper in `api/deps.py` that creates `EmbeddingProvider`, `QdrantGateway`, and passes `parse_pdf_document`.
- [x] Update tests to inject fakes or patch the composition boundary in `api/deps.py`.
- [x] Run: `.venv\Scripts\python.exe -m pytest backend/tests/application/test_document_ingest_regressions.py backend/tests/api/test_api_workflow.py backend/tests/domain/chat/test_architecture_guards.py -q`
- [x] Expected green result: document ingest regression tests, API workflow tests, and architecture guards pass.

### Task 4: Clarify Duplicate Snapshot Naming

**Files:**
- Modify: `backend/app/application/documents/service.py`

- [x] Rename the local rollback-only dataclass from `DocumentSnapshot` to `DocumentIngestRollbackSnapshot`.
- [x] Update `_snapshot_document()` and `_recover_document_after_ingest_failure()` type hints.
- [x] Run: `.venv\Scripts\python.exe -m pytest backend/tests/application/test_document_ingest_regressions.py -q`
- [x] Expected green result: ingest rollback behavior still passes.

### Task 5: Final Verification

**Files:**
- No additional files expected.

- [x] Run backend tests: `.venv\Scripts\python.exe -m pytest backend/tests -q`
- [x] Run frontend tests: `npm.cmd test` from `frontend/`
- [x] Run frontend build: `npm.cmd run build` from `frontend/`
- [x] Expected result: backend tests pass, frontend tests pass, frontend build succeeds. Existing Vite chunk-size warnings may remain because code splitting is out of scope for this architecture pass.

## Self-Review

- This plan addresses the highest-priority health-check items without attempting a risky full document-ingestion repository rewrite.
- It keeps Chat architecture untouched except for guard-test updates.
- It avoids deleting or reverting existing user work in the dirty working tree.
- It leaves front-end controller splitting and generated API types as follow-up work because they are useful but less urgent than backend boundary cleanup.
