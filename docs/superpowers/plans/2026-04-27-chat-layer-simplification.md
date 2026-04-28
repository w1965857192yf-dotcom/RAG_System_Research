# Chat Layer Simplification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove thin chat application service wrappers so the stream chat use case depends directly on repository ports, embedding, and domain rules.

**Architecture:** Keep `StreamChatUseCase` as the single orchestration entry for chat flow. Preserve strategy-bearing helpers such as `PlannerService` and `QuestionRewriter`, but inline the former `ContextService` and `MemoryService` workflows into the use case with direct calls to `ConversationMemoryRepositoryPort`, `EmbeddingPort`, `select_memories()`, and `prepare_memory_record()`.

**Tech Stack:** FastAPI, SQLAlchemy-backed repository adapters, Python 3.11+, pytest.

---

## File Structure

- Modify: `backend/app/application/chat/stream_chat.py`
  - Replace `ContextService` and `MemoryService` dependencies with direct port dependencies and small private helper methods.
- Modify: `backend/app/api/deps.py`
  - Stop constructing thin services and inject memory repository plus embedding provider directly.
- Modify: `backend/tests/application/test_chat_stream_use_case.py`
  - Instantiate `StreamChatUseCase` with direct dependencies and preserve current chat behavior expectations.
- Modify: `backend/tests/domain/chat/test_architecture_guards.py`
  - Guard the new dependency boundary so thin chat services do not come back.
- Delete: `backend/app/application/chat/context_service.py`
- Delete: `backend/app/application/chat/memory_service.py`
- Delete: `backend/app/application/chat/context_selector.py`
- Delete: `backend/app/application/chat/memory_store.py`

## Task 1: Lock The Desired Dependency Boundary In Tests

**Files:**
- Modify: `backend/tests/application/test_chat_stream_use_case.py`
- Modify: `backend/tests/domain/chat/test_architecture_guards.py`

- [ ] Add an architecture assertion that `stream_chat.py` no longer imports or references `ContextService` / `MemoryService`.
- [ ] Update the use-case construction helper in `test_chat_stream_use_case.py` so the desired constructor requires `memory_repository` and `embedding_port` directly.
- [ ] Run targeted pytest commands and confirm the tests fail for the expected constructor/import reasons before touching production code.

## Task 2: Refactor The Use Case And Wiring

**Files:**
- Modify: `backend/app/application/chat/stream_chat.py`
- Modify: `backend/app/api/deps.py`

- [ ] Replace service-typed constructor parameters with `ConversationMemoryRepositoryPort` and `EmbeddingPort`.
- [ ] Add private helpers inside `StreamChatUseCase` for memory selection, memory draft persistence, and memory usage marking.
- [ ] Keep `PlannerService` and `QuestionRewriter` unchanged except for their call sites.
- [ ] Run the targeted pytest commands and confirm the updated tests pass.

## Task 3: Remove Obsolete Files And Re-Verify

**Files:**
- Delete: `backend/app/application/chat/context_service.py`
- Delete: `backend/app/application/chat/memory_service.py`
- Delete: `backend/app/application/chat/context_selector.py`
- Delete: `backend/app/application/chat/memory_store.py`
- Modify: any remaining imports if tests expose stragglers

- [ ] Delete the obsolete wrappers once no live imports remain.
- [ ] Search for stale references to removed files and fix any leftovers.
- [ ] Run the focused backend test set that covers chat orchestration and architecture boundaries.

## Verification

- Targeted red step:
  - `pytest backend/tests/domain/chat/test_architecture_guards.py backend/tests/application/test_chat_stream_use_case.py -q`
- Targeted green step:
  - `pytest backend/tests/domain/chat/test_architecture_guards.py backend/tests/application/test_chat_stream_use_case.py -q`
- Optional broader confidence pass after green:
  - `pytest backend/tests -q`

## Self-Review

- Scope is intentionally narrow: chat orchestration only, no unrelated document/session cleanup.
- Every planned code change has a corresponding verification surface.
- No placeholder implementation tasks remain.
