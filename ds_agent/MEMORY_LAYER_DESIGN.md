# DS Agent Memory Layer Design

This document summarizes the DS agent memory architecture in this prototype. The design follows a four-layer model:

1. Current working memory
2. Curated long-term memory
3. Episodic session memory
4. External DS knowledge and recall

The goal is to let the agent answer the current analytical question with enough context, while preserving only the information that is useful, safe, and reusable for future turns.

## Design Goals

The DS agent handles business analysis questions that may require domain context, metric definitions, SQL planning, warehouse results, side-channel evidence, and prior findings. The memory layer is designed around four constraints:

- Current-turn reasoning needs a complete temporary workspace.
- Long-term memory should stay compact and curated.
- Prior analysis runs should be searchable without replaying raw warehouse data.
- External knowledge retrieval should gate sensitive actions, especially warehouse access.

The implementation is intentionally close to Hermes' memory model, but adapted for a standalone DS prototype.

## Layer Overview

| Layer | Purpose | Lifetime | Main Code |
|---|---|---|---|
| Layer 1: Current working memory | Temporary workspace for one DS turn | One call to `DSAgentPrototype.answer()` | `WorkingMemoryEnvelope`, `DSAgentPrototype.answer()` |
| Layer 2: Curated long-term memory | Stable business facts and user preferences | Across sessions | `BuiltinLongTermMemoryStore`, `DSMemoryFactory.flush_memories()` |
| Layer 3: Episodic session memory | Searchable history of prior DS runs | Across sessions, per persisted trace | `SessionHistoryStore`, `DSMemoryFactory.session_search()` |
| Layer 4: External DS knowledge and recall | Retrieved DS KB docs, context token, Lark recall | Per turn, backed by external sources | `DSKBMemoryProvider`, `build_external_recall_block()` |

## Layer 1: Current Working Memory

Layer 1 is the innermost memory layer. It represents what the DS agent is actively using during the current analysis turn.

The core object is `WorkingMemoryEnvelope` in `ds_agent/memory_factory.py`:

```python
@dataclass
class WorkingMemoryEnvelope:
    """Layer 1 working memory for the current DS turn."""

    session_id: str
    turn_id: str
    caller_user_id: str
    question: str
    frozen_memory_snapshot: FrozenMemorySnapshot
    external_recall_block: str
    reasoning_details: list[str] = field(default_factory=list)
```

It contains:

- The current `session_id`, `turn_id`, caller identity, and user question.
- A frozen snapshot of long-term memory loaded for this turn.
- An external recall block assembled from DS KB docs, memory files, and synthetic Lark recall.
- Visible reasoning notes added by the DS prototype as it progresses.

The turn starts in `DSAgentPrototype.answer()`:

```python
prefetch = self.kb.prefetch(question, session_id=session_id, turn_id=turn_id)
working_memory = self.memory_factory.begin_turn(
    session_id=session_id,
    turn_id=turn_id,
    caller_user_id=caller,
    question=question,
    prefetch=prefetch,
)
```

`DSMemoryFactory.begin_turn()` then builds the envelope, loads the frozen memory snapshot, attaches external recall, and records initial reasoning notes:

- Whether a frozen memory snapshot was loaded.
- Which DS KB documents were prefetched.
- Whether a context token was minted.
- Whether the turn must fail closed because no context token exists.

During analysis, `_execute_sub_question()` appends visible reasoning events with `working_memory.add_reasoning(...)`. For example, it records when a sub-question starts, when side-channel evidence is collected, when SQL validation refuses a request, and when an evidence-grounded summary is completed.

### Why This Layer Exists

The agent needs a complete scratchpad for the current answer. Tool outputs, retrieved context, sub-question progress, and final synthesis all need to meet in one place. Keeping this as a turn-scoped object avoids mixing current reasoning with persistent memory.

This layer is not meant to be the long-term source of truth. It is a temporary workspace. At the end of the turn, selected parts are copied into trace history and long-term memory through `DSMemoryFactory.sync_turn()`.

## Layer 2: Curated Long-Term Memory

Layer 2 stores compact facts that should be useful in future DS analysis sessions. It is implemented by `BuiltinLongTermMemoryStore` in `ds_agent/memory_factory.py`.

The store writes two files under `DS_AGENT_HOME` or `~/.ds-agent`:

- `memory/memory.md`: durable DS facts, metric mappings, recurring findings, and analytical caveats.
- `memory/user.md`: caller-specific preferences or recurring work scope.

The memory files are loaded through `load_snapshot()` and represented as `FrozenMemorySnapshot`:

```python
@dataclass(frozen=True)
class FrozenMemorySnapshot:
    memory_text: str
    user_text: str
    snapshot_created_at: str
```

`DSMemoryFactory.start_session()` freezes this snapshot at session start:

```python
def start_session(self, session_id: str) -> FrozenMemorySnapshot:
    self._current_session_id = session_id
    self._frozen_snapshot = self.long_term_store.load_snapshot()
    return self._frozen_snapshot
```

At the end of the turn, `DSMemoryFactory.flush_memories()` derives memory candidates from the current analysis:

- Canonical DS scope, such as the primary KPI for a feature.
- Canonical metric mappings from the curated snapshot.
- Analytics caveats from the business intent object.
- Recent DS findings involving experiments or returning users.
- User-specific DS work scope for non-demo callers.

### Why This Layer Exists

The agent should remember stable facts, not every raw detail. Persisting everything would pollute future prompts, increase token cost, and risk retaining sensitive warehouse output. This layer only stores compact summaries selected by `_memory_candidates()` and `_user_candidates()`.

The frozen snapshot behavior is also important. Current-turn writes do not immediately change the memory visible to the same turn. This mirrors Hermes' cache-aware design: memory is read at a stable boundary, then future turns can use the updated memory.

## Layer 3: Episodic Session Memory

Layer 3 stores prior DS runs as searchable episodes. It is implemented by `SessionHistoryStore` in `ds_agent/memory_factory.py`.

Each completed turn is recorded by `SessionHistoryStore.record_turn()` with:

- The user question.
- The final answer.
- Reasoning details.
- Tool results.
- Key findings.
- Business intent object.
- Curated snapshot.
- Redacted trace JSON.

The store writes to SQLite:

- `episodes`: one row per DS run.
- `transcript_events`: role-based events for user, assistant reasoning, tool outputs, and final answer.
- `episode_fts`: optional FTS5 index for search over question, final answer, findings, reasoning, and sources.

The DS agent exposes this through:

```python
def session_search(self, query: str, caller_user_id: str) -> list[SessionSearchResult]:
    return self.memory_factory.session_search(query, caller_user_id)
```

Search first tries FTS5. If FTS5 is unavailable or returns no rows, it falls back to token overlap across questions, findings, and final answers.

### Why This Layer Exists

Episodic memory answers questions like "what did we conclude last time?" without promoting every conclusion into long-term memory. It keeps a detailed but redacted audit trail of analytical turns.

This is different from Layer 2:

- Layer 2 stores curated reusable facts.
- Layer 3 stores searchable history of actual analysis episodes.

The separation matters because a previous analysis result may be useful for reference without being universally true enough to inject into every future turn.

## Layer 4: External DS Knowledge and Recall

Layer 4 brings in external or external-like sources for the current turn. In this prototype it is local and synthetic, but it represents the planned DS KB memory-provider plugin.

The main class is `DSKBMemoryProvider` in `ds_agent/memory.py`.

`DSKBMemoryProvider.prefetch()` does four things:

1. Retrieves relevant documents from the synthetic DS document set.
2. Builds a `BusinessIntentObject`.
3. Builds a `CuratedSnapshot` of selected docs and metric definitions.
4. Mints a `ContextToken` if confidence is high enough and required entities are resolved.

The context token is then used as a guard for warehouse access. `DSToolRuntime.sql_plan_validate()` refuses validation if the token is missing or stale:

```python
if not self.kb.validate_context_token(context_token, self.session_id, self.turn_id):
    return ToolResult(ok=False, refusal_reason="missing_or_stale_context_token")
```

`DSMemoryFactory.build_external_recall_block()` combines several recall sources for the current turn:

- Frozen `memory.md` content.
- Frozen `user.md` content.
- Prefetched DS KB document references.
- Synthetic Lark recall for the detected feature and time window.

### Why This Layer Exists

The DS agent should not rely only on the user's words. Business questions often use ambiguous labels, legacy dashboard names, or incomplete time windows. External recall turns a raw question into a grounded business intent object with sources and caveats.

The context token also creates a safety boundary. Warehouse queries are only allowed after the DS KB has produced enough context to understand the request. This prevents the agent from running analysis against an underspecified or stale interpretation.

## End-to-End Flow

The standalone DS path is:

1. `DSAgentPrototype.answer()` receives a question.
2. `DSKBMemoryProvider.prefetch()` retrieves DS context and builds the BIO.
3. `DSMemoryFactory.begin_turn()` creates Layer 1 working memory.
4. `_decompose()` creates sub-questions.
5. `_execute_sub_question()` calls DS tools and appends reasoning details.
6. `_synthesize()` writes the final answer.
7. `redacted_trace()` removes raw warehouse rows and sensitive row-shaped data.
8. `DSMemoryFactory.sync_turn()` flushes selected long-term memories and records the episode.

The Hermes-integrated path is in `ds_agent/hermes_agent.py`. `HermesDSAgent` wraps the same DS behavior in Hermes' `AIAgent` loop by enabling:

```python
DEFAULT_HERMES_TOOLSETS = ["ds_analysis", "delegation", "memory", "session_search"]
```

The wrapper injects local DS skill instructions and tells Hermes to call `ds_context_build` first, delegate sub-analysis, then call `ds_trace_get` to finalize the redacted trace. Long-term memory persistence is opt-in and only enabled when the user explicitly asks to remember/save the finding or an approved memory-review flow authorizes it.

## Data Retention and Redaction

Raw warehouse rows are not stored directly in trace memory. `redacted_trace()` in `ds_agent/tools.py` replaces row-shaped data with redaction markers such as:

```text
<redacted: N rows>
```

It also sanitizes:

- Tool results.
- Key findings.
- Final answer.
- Reasoning details.
- Memory flush notes.
- External recall block.
- Frozen memory snapshot.

This allows the agent to preserve provenance and auditability without turning memory into a raw data warehouse.

## Summary

The four-layer design keeps each kind of memory in the right place:

- Layer 1 is for current-turn reasoning.
- Layer 2 is for durable curated facts.
- Layer 3 is for searchable prior episodes.
- Layer 4 is for external grounding and safety-gated retrieval.

Together, these layers let the DS agent reason with enough context, reuse previous work, and avoid storing unnecessary or sensitive data.
