# DS Agent Standalone Memory Layers

This document explains the standalone DS agent memory design in `ds_agent/`.
It focuses on how the agent answers one analytical question, what each memory
layer contributes, and which code implements each step.

The standalone DS agent adapts Hermes memory ideas without requiring the full
Hermes runtime. The main design choice is to keep four kinds of memory separate:

1. **Current working memory**: temporary state for the active turn.
2. **Built-in long-term memory**: compact facts that should survive sessions.
3. **Full session history / episodic recall**: searchable prior analysis runs.
4. **External memory providers / pre-fetch recall**: retrieved DS knowledge used
   to ground the current question.

The separation matters because DS analysis uses sensitive data and mixed
context. Raw warehouse rows, current-turn scratch state, durable business facts,
and external KB recall should not all be stored in the same place.

## Running Example

Assume the user asks:

```text
Why did bundle discount GMV drop last week?
```

The agent should answer by:

1. Understanding that `bundle discount` is the feature.
2. Understanding that `GMV` is the metric.
3. Resolving `last week` into a concrete time window.
4. Retrieving relevant DS KB docs and Lark context.
5. Validating SQL plans before touching warehouse data.
6. Running read-only synthetic warehouse queries.
7. Combining warehouse results with experiment, dashboard, and Lark evidence.
8. Returning a final answer.
9. Storing a redacted trace and only promoting durable conclusions to long-term
   memory.

The four memory layers support different parts of that flow.

## Layer Overview

| Layer | What It Stores | When It Lives | Main Code |
|---|---|---|---|
| Layer 1: Current working memory | Current question, frozen snapshot, recall block, reasoning notes, tool flow | One active DS turn | `WorkingMemoryEnvelope`, `DSAgentPrototype.answer()` |
| Layer 2: Built-in long-term memory | Stable DS facts, metric mappings, recurring findings, caller facts | Across sessions | `BuiltinLongTermMemoryStore`, `FrozenMemorySnapshot`, `flush_memories()` |
| Layer 3: Full session history / episodic recall | Redacted trace, final answer, key findings, tool events, reasoning details | Across sessions, searchable by caller | `SessionHistoryStore`, `session_search()` |
| Layer 4: External memory providers / pre-fetch recall | DS KB docs, BIO, curated snapshot, context token, Lark recall | Built before each turn | `DSKBMemoryProvider.prefetch()`, `build_external_recall_block()` |

## End-to-End Answer Flow

The full standalone path starts in `DSAgentPrototype.answer()`:

```python
def answer(self, question: str, caller_user_id: str | None = "demo.ds@example.com") -> AgentRun:
    session_id = self.ensure_session()
    turn_id = f"turn_{uuid4().hex[:8]}"
    caller = caller_user_id or ""
    prefetch = self.kb.prefetch(question, session_id=session_id, turn_id=turn_id)
    working_memory = self.memory_factory.begin_turn(
        session_id=session_id,
        turn_id=turn_id,
        caller_user_id=caller,
        question=question,
        prefetch=prefetch,
    )
```

For the example question, this means:

- Layer 4 runs first through `self.kb.prefetch(...)`.
- Layer 1 is then created through `self.memory_factory.begin_turn(...)`.
- Layer 2 contributes a frozen snapshot during `begin_turn()`.
- Layer 3 is not written yet; it is written at the end of the turn.

After the prefetch succeeds, the agent creates a tool runtime, decomposes the
question into sub-questions, executes each sub-question, synthesizes the final
answer, redacts the trace, and syncs the turn:

```python
runtime = DSToolRuntime(
    self.kb,
    session_id,
    turn_id,
    caller_user_id,
    lark_tool=self.memory_factory.lark_tool,
)
sub_questions = self._decompose(question, prefetch.bio)
findings: list[Finding] = []
for sub_question in sub_questions:
    finding, tool_events = self._execute_sub_question(
        sub_question,
        prefetch.bio,
        prefetch.context_token.token,
        runtime,
        working_memory,
    )
    findings.append(finding)
    raw_trace["tool_results"].extend(tool_events)

final = self._synthesize(question, prefetch.bio, findings)
trace = redacted_trace(raw_trace)
memory_flush_notes = self.memory_factory.sync_turn(...)
```

## Layer 4: External Memory Providers / Pre-Fetch Recall

Layer 4 is the first layer used for a question. It turns a raw user question
into grounded DS context.

For the example question:

```text
Why did bundle discount GMV drop last week?
```

`DSKBMemoryProvider.prefetch()` tries to retrieve docs, infer the business
intent, build a curated snapshot, and mint a context token:

```python
def prefetch(self, question: str, session_id: str, turn_id: str) -> PrefetchResult:
    docs = self._retrieve(question)
    bio = self._build_bio(question, docs)
    snapshot = self._build_curated_snapshot(docs, bio)
    if bio.confidence < self.confidence_threshold or bio.unresolved_entities:
        clarify = "Which feature, metric, and time window should I use for this analysis?"
        return PrefetchResult(bio=bio, context_token=None, retrieved_docs=docs, curated_snapshot=snapshot, clarify_question=clarify)

    raw = json.dumps(bio.to_dict(), sort_keys=True)
    bio_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    token = ContextToken(
        token=f"ctx_{uuid4().hex[:20]}",
        session_id=session_id,
        turn_id=turn_id,
        bio_hash=bio_hash,
        created_at=datetime.now(timezone.utc),
    )
    self.tokens[token.token] = token
    return PrefetchResult(bio=bio, context_token=token, retrieved_docs=docs, curated_snapshot=snapshot)
```

The `BusinessIntentObject` for the example should look conceptually like:

```text
feature: bundle_discount
metric: gmv
time_window: last week vs prior week
intent: diagnostic
source_doc_ids: selected DS docs
confidence: high enough to mint a context token
```

The code that extracts this information is `_build_bio()`:

```python
feature = DEFAULT_DOMAIN.default_feature if "bundle" in q or any(d.feature == DEFAULT_DOMAIN.default_feature for d in docs[:2]) else None
metric = "gmv" if "gmv" in q or "gross sales" in q else None
time_window = self._extract_time_window(q)
```

The context token is important because warehouse access is not allowed unless
the DS KB has created a turn-scoped token. `DSToolRuntime.sql_plan_validate()`
checks that token:

```python
def sql_plan_validate(self, plan: QueryPlan, context_token: str | None) -> ToolResult:
    if not self.kb.validate_context_token(context_token, self.session_id, self.turn_id):
        return ToolResult(ok=False, refusal_reason="missing_or_stale_context_token")
```

### Why Layer 4 Is Designed This Way

The user question is often underspecified or uses ambiguous business language.
Layer 4 gives the agent a grounded interpretation before it runs tools. It also
creates a safety gate: no valid context token, no warehouse query.

This prevents the agent from confidently querying data for the wrong metric,
wrong feature, or wrong time window.

## Layer 2: Built-In Long-Term Memory

Layer 2 contains stable facts that should persist across sessions. It is backed
by simple markdown files:

- `memory/memory.md` for DS facts.
- `memory/user.md` for caller-specific facts.

The store is implemented by `BuiltinLongTermMemoryStore`:

```python
class BuiltinLongTermMemoryStore:
    """Standalone memory.md / user.md store with frozen-snapshot semantics."""

    def __init__(self, root: Path, *, memory_char_limit: int = DEFAULT_MEMORY_CHAR_LIMIT, user_char_limit: int = DEFAULT_USER_CHAR_LIMIT) -> None:
        self.root = root
        self.memory_path = self.root / "memory" / "memory.md"
        self.user_path = self.root / "memory" / "user.md"
```

When a session starts, the memory files are read into a frozen snapshot:

```python
def start_session(self, session_id: str) -> FrozenMemorySnapshot:
    self._current_session_id = session_id
    self._frozen_snapshot = self.long_term_store.load_snapshot()
    return self._frozen_snapshot
```

That snapshot is then attached to Layer 1:

```python
working_memory = WorkingMemoryEnvelope(
    session_id=session_id,
    turn_id=turn_id,
    caller_user_id=caller_user_id,
    question=question,
    frozen_memory_snapshot=self.frozen_snapshot(),
    external_recall_block=self.build_external_recall_block(question=question, prefetch=prefetch),
)
```

For the example question, Layer 2 might contribute facts such as:

```text
- Canonical DS scope for bundle_discount: primary KPI is gmv.
- Canonical metric mapping: gmv:fact_bundle_daily.gmv_usd.
- Analytics caveat: Dashboard uses legacy label 'gross sales'; metric registry canonical name is GMV.
```

At the end of the turn, the agent decides which facts are durable enough to
write back:

```python
def flush_memories(...):
    notes: list[str] = []
    for candidate in self._memory_candidates(bio, curated_snapshot, findings):
        result = self.long_term_store.add("memory", candidate)
        if result.get("success") and result.get("added"):
            notes.append(f"Flushed memory.md: {candidate}")
```

The candidate generation is intentionally selective:

```python
if bio and bio.feature and bio.metric:
    candidates.append(f"Canonical DS scope for {bio.feature}: primary KPI is {bio.metric}.")
if curated_snapshot:
    for metric_def in curated_snapshot.selected_metric_defs[:2]:
        candidates.append(f"Canonical metric mapping: {metric_def}.")
if bio:
    for conflict in bio.conflicts[:2]:
        candidates.append(f"Analytics caveat: {conflict}")
```

### Why Layer 2 Is Designed This Way

Long-term memory should be compact and useful. It should not become a dump of
every trace, every SQL query, or every warehouse result. The DS agent promotes
only stable facts and recurring conclusions.

The frozen snapshot behavior also matters. If memory is written halfway through
a turn, the current turn does not reread it and change its own context. This is
similar to Hermes prompt-stability semantics: read memory at a stable boundary,
then let future turns benefit from updates.

## Layer 1: Current Working Memory

Layer 1 is the agent's temporary workspace for the active turn. It is not a
database. It is where the current question, retrieved context, tool flow, and
visible reasoning notes meet.

The core class is:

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

    def add_reasoning(self, detail: str) -> None:
        detail = (detail or "").strip()
        if detail:
            self.reasoning_details.append(detail)
```

For the example question, Layer 1 accumulates notes like:

```text
Loaded frozen memory snapshot at session start...
Prefetched DS KB context from docs: ...
Minted context token ctx_...
Starting sq1: What was GMV for bundle discount last week vs the prior week?
Validated a plan for metric=gmv, table=..., dimensions=[].
sq1 completed with an evidence-grounded summary.
```

The execution logic adds these notes while tools run:

```python
working_memory.add_reasoning(f"Starting {sub_question.qid}: {sub_question.question}")
...
working_memory.add_reasoning(
    f"Validated a plan for metric={metric}, table={table}, dimensions={list(dimensions)}."
)
...
working_memory.add_reasoning(f"{sub_question.qid} completed with an evidence-grounded summary.")
```

Layer 1 also holds the current tool runtime. The runtime contains per-turn
state such as validated SQL handles and cached results:

```python
@dataclass
class DSToolRuntime:
    kb: DSKBMemoryProvider
    session_id: str
    turn_id: str
    caller_user_id: str | None
    validated_queries: dict[str, ValidatedQuery] = field(default_factory=dict)
    result_cache: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
```

For the example question, `_decompose()` creates several sub-questions:

```python
return [
    SubQuestion("sq1", f"What was {metric} for {feature} last week vs the prior week?", "descriptive"),
    SubQuestion("sq2", "Did one segment account for the change?", "diagnostic"),
    SubQuestion("sq3", "Did checkout conversion change during the same window?", "diagnostic"),
    SubQuestion("sq4", "What product or support signals changed near the inflection date?", "action", depends_on=("sq2", "sq3")),
]
```

Then `_execute_sub_question()` performs catalog resolution, SQL validation,
warehouse execution, side-channel lookup, and finding creation.

### Why Layer 1 Is Designed This Way

The agent needs a complete current-turn workbench, but that workbench should not
become permanent memory. Layer 1 lets the agent reason across tool outputs and
sub-questions while keeping that state scoped to one active answer.

Only selected pieces survive the turn:

- Redacted trace.
- Reasoning notes.
- Tool events.
- Key findings.
- Final answer.
- Curated memory candidates.

Everything else is temporary.

## Layer 3: Full Session History / Episodic Recall

Layer 3 stores the redacted record of what happened in prior turns. It is
implemented by `SessionHistoryStore`, backed by SQLite:

```python
class SessionHistoryStore:
    """Persistent session history with transcript events and FTS search."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.db_path = self.root / "history" / "session_history.sqlite3"
        self._ensure_schema()
```

At the end of a successful example run, `DSMemoryFactory.sync_turn()` writes the
episode:

```python
def sync_turn(...):
    notes = self.flush_memories(...)
    notes.extend(self.background_review())
    trace["memory_flush_notes"] = list(notes)

    self.traces.append(trace)
    self.traces = self.traces[-25:]
    self.history_store.record_turn(
        trace=trace,
        session_id=session_id,
        turn_id=turn_id,
        caller_user_id=caller_user_id,
        question=question,
        final_answer=final_answer,
        reasoning_details=reasoning_details,
        tool_results=tool_results,
        key_findings=key_findings,
        bio=bio,
        curated_snapshot=curated_snapshot,
    )
```

`record_turn()` stores both a turn-level episode and event-level transcript
rows:

```python
transcript_rows = [
    (trace_id, "user", question, "", "", "", created_at),
]
for index, detail in enumerate(reasoning_details, start=1):
    transcript_rows.append((trace_id, "assistant", "", detail, "", f"reasoning_{index:03d}", created_at))
for index, tool_result in enumerate(tool_results, start=1):
    transcript_rows.append((trace_id, "tool", _json_dumps(tool_result), "", str(tool_result.get("tool", "")), f"tool_{index:03d}", created_at))
transcript_rows.append((trace_id, "assistant", final_answer, "", "", "", created_at))
```

Later, if the user asks:

```text
What did we conclude last time about bundle discount?
```

the agent can call:

```python
def session_search(self, query: str, caller_user_id: str) -> list[SessionSearchResult]:
    return self.memory_factory.session_search(query, caller_user_id)
```

Search uses FTS5 when available:

```python
rows = conn.execute(
    """
    SELECT e.trace_id, e.question, e.caller_user_id, e.created_at, e.key_findings_json
    FROM episode_fts f
    JOIN episodes e ON e.trace_id = f.trace_id
    WHERE e.caller_user_id = ?
      AND f.episode_fts MATCH ?
    ORDER BY bm25(episode_fts)
    LIMIT ?
    """,
    (caller_user_id, match, max(1, limit)),
).fetchall()
```

### Why Layer 3 Is Designed This Way

Not every prior answer should become a permanent fact. For example:

```text
Returning users were the largest affected segment last week.
```

That is useful history, but it may not always be true. Layer 3 keeps it
searchable as an episode instead of injecting it into every future prompt as a
stable fact.

Layer 3 is also the audit layer. It preserves the question, final answer,
reasoning notes, tool calls, BIO, and curated snapshot in one searchable record.

## Redaction and Data Safety

Before a trace is stored, `redacted_trace()` removes row-shaped warehouse data:

```python
def redacted_trace(raw_trace: dict[str, Any]) -> dict[str, Any]:
    redacted = dict(raw_trace)
    tool_results = []
    for result in raw_trace.get("tool_results", []):
        item = dict(result)
        if item.get("tool") == "warehouse_query" and item.get("ok"):
            data = dict(item.get("data", {}))
            rows = data.pop("rows", [])
            data["rows"] = f"<redacted: {len(rows)} rows>"
            item["data"] = data
        tool_results.append(sanitize_for_memory(item))
```

This means the answer can cite findings and provenance without storing raw
warehouse rows in memory.

For the example question, the agent can keep:

```text
sq2 summary: Returning users are the largest affected segment.
source: warehouse synthetic-readonly
row_count: 3
```

But it should not keep all raw row values in the durable trace.

## What Happens When Context Is Missing

If the user asks an underspecified question:

```text
Why did it drop?
```

Layer 4 may fail to resolve feature, metric, or time window. In that case no
context token is minted:

```python
if bio.confidence < self.confidence_threshold or bio.unresolved_entities:
    clarify = "Which feature, metric, and time window should I use for this analysis?"
    return PrefetchResult(bio=bio, context_token=None, retrieved_docs=docs, curated_snapshot=snapshot, clarify_question=clarify)
```

Then `DSAgentPrototype.answer()` refuses safely:

```python
if not prefetch.context_token:
    working_memory.add_reasoning("Aborting analysis because the DS context gate did not mint a context token.")
    final = self._format_refusal(prefetch.bio, prefetch.clarify_question)
```

This is intentional. It is better to ask a clarification question than to run a
warehouse query based on a guessed business interpretation.

## How the Layers Answer the Example

For:

```text
Why did bundle discount GMV drop last week?
```

the layers work together like this:

1. **Layer 4** retrieves DS docs, builds `BIO(feature=bundle_discount, metric=gmv, time_window=last week)`, and mints a context token.
2. **Layer 2** contributes frozen long-term facts such as metric mapping and known caveats.
3. **Layer 1** decomposes the question, validates SQL plans, records reasoning notes, runs tool calls, and synthesizes findings.
4. **Layer 3** records the redacted episode so a future question can search for this prior run.
5. **Layer 2** receives only selected durable facts, such as canonical metric mapping or recurring caveats.

This design lets the agent answer the immediate question while avoiding two
failure modes:

- Losing useful context after the turn ends.
- Polluting long-term memory with raw, transient, or sensitive analysis data.

## Quick Code Map

Use this map when reading the implementation:

- `ds_agent/ds_agent.py`
  - `DSAgentPrototype.answer()`: orchestrates the whole turn.
  - `_decompose()`: creates sub-questions.
  - `_execute_sub_question()`: runs DS tools and writes Layer 1 reasoning.
  - `_synthesize()`: builds the final answer.

- `ds_agent/memory.py`
  - `DSKBMemoryProvider.prefetch()`: Layer 4 retrieval and BIO creation.
  - `validate_context_token()`: safety check for warehouse access.

- `ds_agent/memory_factory.py`
  - `WorkingMemoryEnvelope`: Layer 1 object.
  - `BuiltinLongTermMemoryStore`: Layer 2 file-backed memory.
  - `SessionHistoryStore`: Layer 3 SQLite-backed episodic history.
  - `DSMemoryFactory.begin_turn()`: builds current working memory.
  - `DSMemoryFactory.sync_turn()`: flushes memory and records an episode.

- `ds_agent/tools.py`
  - `DSToolRuntime`: per-turn DS tool runtime.
  - `sql_plan_validate()`: context-token-gated validation.
  - `warehouse_query()`: read-only query execution by validated handle.
  - `redacted_trace()`: removes raw warehouse rows before persistence.
