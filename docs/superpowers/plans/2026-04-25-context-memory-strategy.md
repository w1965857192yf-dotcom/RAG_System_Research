# Context Memory Strategy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current "recent messages as context" approach with a traceable semantic memory strategy for document-grounded conversational RAG.

**Architecture:** Add a query planning layer, a context selection layer, and a memory persistence layer around the existing `ChatService`. Historical dialogue may help rewrite the current question, but final answer evidence must still come only from retrieved PDF chunks.

**Tech Stack:** FastAPI, SQLAlchemy, SQLite, Qdrant optional, existing `EmbeddingProvider`, existing `ChatModelProvider`, pytest.

---

## 1. Current Problem

The current backend uses recent chat messages directly as context for question rewriting. This is simple but weak:

- Small talk and low-value turns may pollute context.
- Old but relevant turns cannot be reliably recalled.
- A session containing multiple knowledge topics may confuse follow-up questions.
- The system cannot explain why a historical turn was used as context.

The new strategy must treat history as a selectable memory source, not as raw prompt material.

## 2. Scope Boundary

### In Scope

- Backend-only context strategy changes.
- Query planning for question type, memory need, rewrite need, and document retrieval need.
- Session-level semantic memory storage.
- Context selection from valid memories.
- Question rewriting based on selected memories.
- Trace fields that explain selected memories and strategy.
- Tests for planner, memory writing, context selection, and chat workflow.

### Out of Scope

- Frontend changes.
- Multi-document global memory.
- Long-term user profile across sessions.
- Knowledge graph construction.
- Hybrid retrieval or reranking for document chunks.
- OCR, table parsing, or layout-aware document parsing.
- Experiment comparison section.
- Treating chat history as final answer evidence.

Hard boundary: **conversation memory can only help understand or rewrite the question; the generated answer must be grounded in current PDF retrieval references.**

## 3. Final Strategy Summary

The backend chat flow becomes:

```text
User question
-> QueryPlanner
-> ContextSelector
-> QuestionRewriter
-> RetrievalPipeline
-> AnswerGenerator
-> MemoryWriter
-> Trace persistence
```

The policy is:

- Do not pass raw recent message history into rewriting by default.
- Store only valuable turns as `ConversationMemory`.
- Select context using a combination of recency, semantic similarity, document match, topic continuity, and importance.
- Do not always select memories; independent document questions may use zero memory.
- If a follow-up question is ambiguous and memory scores are close, ask for clarification instead of guessing.

## 4. Query Planning Strategy

Replace the current two-label intent result with a richer query plan.

### Query Types

```text
smalltalk          Greeting, thanks, simple acknowledgement.
doc_qa             Independent document-grounded question.
followup_doc_qa    Follow-up question that needs previous context.
doc_metadata       Questions about page count, document name, parsing status.
user_preference    User preference or learning preference.
system_action      Session/document operations.
out_of_scope       Not answerable with current document or system scope.
```

### Query Plan Shape

```json
{
  "query_type": "followup_doc_qa",
  "needs_memory": true,
  "needs_rewrite": true,
  "needs_doc_retrieval": true,
  "confidence": 0.82,
  "reason": "Question contains a pronoun and likely refers to previous document-grounded context."
}
```

### Decision Order

1. Rule-based fast path:
   - Small talk: `你好`, `谢谢`, `ok`, `hello`.
   - Metadata: `多少页`, `文件名`, `解析状态`, `当前文档`.
   - Preference: `以后`, `回答简洁`, `用中文`, `详细一点`.
2. Follow-up detection:
   - Contains pronouns or continuation markers: `它`, `这个`, `上述`, `刚才`, `继续`, `前者`, `后者`, `再详细说`.
   - Short question with missing subject.
3. Document availability:
   - If no active document and the question needs document retrieval, return missing-document fallback.
4. LLM fallback:
   - Use model planning only when rule confidence is low.

## 5. Memory Persistence Strategy

Create a session-level memory table. It stores compact memory cards, not full raw dialogue.

### New Model: `ConversationMemory`

Suggested fields:

```text
id
session_id
document_id
user_message_id
assistant_message_id
query_type
original_question
rewritten_question
answer_summary
topic_label
knowledge_tags_json
cited_chunk_ids_json
cited_pages_json
importance_score
embedding_text
embedding_json
embedding_model
last_used_at
use_count
created_at
```

### What Should Be Saved

Save as memory:

- RAG answer with PDF references.
- User correction or explicit confirmation.
- User learning goal.
- User answer preference.
- Useful document metadata query with clear user intent.

Do not save as memory:

- Small talk.
- Empty or trivial acknowledgement.
- Failed answer with no useful grounding.
- Repeated question that adds no new information.

### Initial Importance Scores

```text
RAG answer with references:          0.70
User correction or confirmation:     0.80
Learning goal or preference:         0.60
Document metadata query:             0.40
Failed no-evidence response:         0.20
Small talk:                          0.00
```

Save threshold:

```text
importance_score >= 0.45
```

## 6. Context Selection Strategy

The selector only considers memories from the current session. If the session has an active document, same-document memories are preferred.

### Candidate Pools

```text
recent_related_memory: max 1
semantic_memory:       max 2
topic_memory:          max 1
```

Total selected memories:

```text
max_selected_memories = 4
```

### Memory Budget

```text
single_memory_summary_limit = 160 Chinese characters
total_memory_context_limit = 800 Chinese characters
```

This budget applies only to question rewriting, not final answer generation.

### Scoring Formula

```text
final_score =
  0.50 * semantic_similarity
+ 0.20 * same_document
+ 0.15 * topic_continuity
+ 0.10 * recency_score
+ 0.05 * importance_score
```

### Thresholds

```text
normal_question_threshold = 0.35
strong_followup_threshold = 0.25
clarification_margin = 0.08
```

Rules:

- For normal questions, memory must have `final_score >= 0.35`.
- For strong follow-up questions, memory may pass with `final_score >= 0.25`, but only if it is from the same session and same active document.
- If top memory score is below threshold, rewrite without memory.
- If top1 and top2 are from different topics and their score gap is less than `0.08`, do not guess. Ask the user to clarify the target topic.
- Never select smalltalk or failed no-evidence memory.

## 7. Question Rewriting Strategy

Question rewriting should use selected memory cards instead of raw recent messages.

### Rewriter Input

```text
Current question
Current document id and display name
Query plan
Selected memory cards
At most one latest raw user/assistant pair for immediate continuity
```

### Rewriter Output

The output must be a standalone, searchable Chinese question.

Example:

```text
Current question:
它有什么优点？

Selected memory:
用户之前询问“文档中前端框架是什么”，系统根据第 8 页回答“前端框架为 Vue3 + Vite”。

Rewritten question:
文档中提到的前端框架 Vue3 + Vite 有什么优点？
```

If the selector detects ambiguity:

```text
你这里的“它”是指前端框架 Vue3 + Vite，还是指后端检索流程？
```

## 8. Trace Strategy

Extend `retrieval_trace` to include context selection information.

Suggested fields:

```json
{
  "query_type": "followup_doc_qa",
  "needs_memory": true,
  "needs_rewrite": true,
  "needs_doc_retrieval": true,
  "context_strategy": "semantic_session_memory",
  "selected_memory_ids": ["memory_1", "memory_2"],
  "memory_hit_count": 2,
  "rewrite_used_memory": true,
  "memory_ambiguous": false
}
```

This supports traceability: the system can explain not only which PDF chunks supported the answer, but also which previous memories were used to understand the question.

## 9. Implementation File Plan

### Create

- `backend/app/domain/chat/query_planner.py`
  - Defines `QueryPlan` and `QueryPlanner`.
  - Handles rule-based planning and optional LLM fallback.

- `backend/app/domain/chat/context_selector.py`
  - Defines memory scoring and context selection.
  - Returns selected memory cards and selection trace.

- `backend/app/domain/chat/memory_store.py`
  - Writes and reads `ConversationMemory`.
  - Builds memory cards and embedding text.

- `backend/tests/domain/chat/test_query_planner.py`
  - Unit tests for query type and flags.

- `backend/tests/domain/chat/test_context_selector.py`
  - Unit tests for scoring, thresholds, ambiguity, and max memory budget.

- `backend/tests/domain/chat/test_memory_store.py`
  - Unit tests for save rules and memory card generation.

### Modify

- `backend/app/db/models.py`
  - Add `ConversationMemory`.
  - Add relationship from `ChatSession` to memories.

- `backend/app/domain/chat/service.py`
  - Replace direct recent-message rewriting with query planning and context selection.
  - Save valuable memories after answer generation.
  - Extend trace output.

- `backend/app/domain/chat/summarizer.py`
  - Add or adjust rewriting method to accept memory cards.

- `backend/app/schemas/common.py`
  - Add optional trace fields if typed schemas are needed.

- `backend/tests/api/test_api_workflow.py`
  - Add workflow tests for follow-up memory selection and trace output.

## 10. Implementation Tasks

### Task 1: Add ConversationMemory Model

**Files:**
- Modify: `backend/app/db/models.py`
- Test: `backend/tests/domain/chat/test_memory_store.py`

- [ ] Add SQLAlchemy model `ConversationMemory`.
- [ ] Add `ChatSession.memories` relationship.
- [ ] Verify table creation through existing `Base.metadata.create_all`.
- [ ] Write test that creates a session and persists one memory row.

Expected behavior:

```text
ConversationMemory rows can be inserted, queried by session_id, and linked to ChatSession.
```

### Task 2: Implement QueryPlanner

**Files:**
- Create: `backend/app/domain/chat/query_planner.py`
- Test: `backend/tests/domain/chat/test_query_planner.py`

- [ ] Define `QueryPlan` dataclass.
- [ ] Implement rule-based detection for smalltalk, metadata, preference, and follow-up.
- [ ] Keep optional model fallback behind existing `ChatModelProvider`.
- [ ] Test all query types and flags.

Expected behavior:

```text
"你好" -> smalltalk, no memory, no retrieval
"这篇 PDF 有多少页" -> doc_metadata, no retrieval
"它有什么优点" -> followup_doc_qa, needs_memory, needs_rewrite, needs_doc_retrieval
"文档中的前端框架是什么" -> doc_qa, no memory required, needs_doc_retrieval
```

### Task 3: Implement MemoryStore

**Files:**
- Create: `backend/app/domain/chat/memory_store.py`
- Test: `backend/tests/domain/chat/test_memory_store.py`

- [ ] Add method to decide whether a turn should become memory.
- [ ] Add method to build `embedding_text`.
- [ ] Add method to create compact `answer_summary`.
- [ ] Store embedding using existing `EmbeddingProvider`.
- [ ] Test that smalltalk is skipped and RAG answers with references are saved.

Expected behavior:

```text
RAG answers with references become memory cards.
Smalltalk does not create memory cards.
Stored memory includes cited chunk ids, pages, topic label, score, and embedding text.
```

### Task 4: Implement ContextSelector

**Files:**
- Create: `backend/app/domain/chat/context_selector.py`
- Test: `backend/tests/domain/chat/test_context_selector.py`

- [ ] Implement semantic similarity using existing `EmbeddingProvider.cosine_similarity`.
- [ ] Implement scoring formula.
- [ ] Enforce candidate pool limits.
- [ ] Enforce total max selected memories.
- [ ] Enforce normal and follow-up thresholds.
- [ ] Detect ambiguity when top memories from different topics are too close.

Expected behavior:

```text
The selector returns zero memories for unrelated independent questions.
The selector returns relevant same-topic memories for follow-up questions.
The selector asks for clarification when two topics are similarly likely.
```

### Task 5: Update Question Rewriting

**Files:**
- Modify: `backend/app/domain/chat/summarizer.py`
- Modify: `backend/app/domain/chat/service.py`
- Test: `backend/tests/api/test_api_workflow.py`

- [ ] Add rewrite input based on selected memory cards.
- [ ] Keep fallback rewrite behavior when model is unavailable.
- [ ] Ensure selected memories are concise and bounded.
- [ ] Test that follow-up questions are rewritten using selected memory, not all recent messages.

Expected behavior:

```text
"它有什么优点？" can be rewritten to include the selected topic.
Unrelated old memories are not included.
```

### Task 6: Integrate Planner, Selector, and Memory Writer in ChatService

**Files:**
- Modify: `backend/app/domain/chat/service.py`
- Test: `backend/tests/api/test_api_workflow.py`

- [ ] Call `QueryPlanner` before rewriting.
- [ ] Call `ContextSelector` only when `needs_memory=True`.
- [ ] Use selected context for rewriting.
- [ ] Keep document retrieval as the only answer evidence path.
- [ ] Persist memory after assistant answer is saved.
- [ ] Add context trace fields to end event and stored assistant message.

Expected behavior:

```text
Chat flow returns references from PDF chunks.
Chat flow returns memory trace fields.
History memory is never sent as final answer evidence.
```

### Task 7: Add API Workflow Tests

**Files:**
- Modify: `backend/tests/api/test_api_workflow.py`

- [ ] Test `smalltalk` creates no memory and no references.
- [ ] Test first document-grounded answer creates memory.
- [ ] Test follow-up uses memory for rewrite and still retrieves PDF references.
- [ ] Test two-topic session selects the semantically related memory.
- [ ] Test ambiguous pronoun produces clarification instead of wrong rewrite.

Expected behavior:

```text
The backend demonstrates a complete traceable context strategy without frontend changes.
```

## 11. Acceptance Criteria

The implementation is acceptable when:

- Current direct document QA still works.
- Smalltalk does not pollute memory.
- Follow-up questions can use selected memory to rewrite.
- A session with multiple topics can select the relevant topic memory.
- Ambiguous follow-up questions do not force an incorrect rewrite.
- Final answer references still come only from PDF chunks.
- `retrieval_trace` includes query plan and selected memory information.
- Existing API workflow tests pass.

## 12. Self-Review

### Strategy Clarity

The strategy is explicit: query planning decides whether memory is needed; memory storage filters valuable turns; context selection chooses bounded memory cards; question rewriting uses those cards; PDF retrieval remains the only answer evidence path.

### Feasibility

The strategy is feasible in the current codebase because it reuses:

- `ChatService` as the orchestration point.
- `EmbeddingProvider` for memory embeddings and similarity.
- SQLite and SQLAlchemy for memory storage.
- Existing SSE trace structure for exposing selection details.
- Existing tests as API workflow examples.

No new infrastructure is required for the first version.

### Boundary Check

The plan is bounded to backend context management. It does not introduce frontend work, global user profiles, knowledge graphs, hybrid retrieval, reranking, or experimental evaluation. Historical memory is explicitly prohibited from becoming final answer evidence.

### Risk Check

Primary risk: selected memory may bias question rewriting incorrectly.

Mitigation:

- Use thresholds and ambiguity margin.
- Ask clarification when top memories from different topics are too close.
- Keep selected memory count and total text budget small.
- Continue requiring PDF chunk retrieval for final answer generation.

### Completeness Check

The plan covers data model, query planning, memory writing, context selection, rewriting, chat integration, traceability, tests, acceptance criteria, and implementation boundaries. No unresolved placeholder remains.
