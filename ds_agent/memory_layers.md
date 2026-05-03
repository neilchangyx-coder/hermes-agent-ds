# DS Agent Prototype Memory Layers

This prototype mirrors the four-layer memory design from `plans/ds-analysis-agent.md`
without registering anything in Hermes core.

## Layer 1: Working Memory

Purpose: hold the active turn's transient state.

Prototype mapping:

- `DSAgentPrototype.answer()` in `ds_agent.py`
- local variables such as `prefetch`, `runtime`, `sub_questions`, `findings`,
  and `raw_trace`
- `DSToolRuntime.validated_queries` and `DSToolRuntime.result_cache` in
  `tools.py`

This layer is discarded after the run except for the redacted trace that is
explicitly synced into Layer 3.

## Layer 2: Curated Snapshot

Purpose: represent the curated, stable context selected for this turn.

Prototype mapping:

- `CuratedSnapshot` in `models.py`
- `DSKBMemoryProvider._build_curated_snapshot()` in `memory.py`
- `PrefetchResult.curated_snapshot`
- `AgentRun.curated_snapshot`
- `redacted_trace["curated_snapshot"]`

The snapshot records:

- `selected_doc_ids`
- `selected_metric_defs`
- `snapshot_created_at`

It is synthetic and built from `DOCUMENTS` and `METRICS` in `synthetic_data.py`.

## Layer 3: Episodic Recall

Purpose: retain a redacted record of previous DS turns and search it later.

Prototype mapping:

- `PrototypeSessionMemory.traces` in `ds_agent.py`
- `PrototypeSessionMemory.sync_turn()`
- `PrototypeSessionMemory.session_search(query, caller_user_id)`
- `SessionSearchResult` in `models.py`

Recall is caller-scoped. A trace is returned only when:

```text
trace["caller_user_id"] == caller_user_id
```

Search is keyword overlap over the retained question, approved final answer,
BIO fields, and key finding summaries. Warehouse rows are redacted before a
trace is retained.

## Layer 4: External DS KB Provider

Purpose: retrieve DS knowledge before the turn and mint the context capability.

Prototype mapping:

- `DSKBMemoryProvider` in `memory.py`
- `DSKBMemoryProvider.prefetch()`
- `BusinessIntentObject`
- `ContextToken`

The provider is synthetic, but it models the production contract:

- retrieve relevant docs
- synthesize a BIO
- create a curated snapshot
- mint a current-turn `context_token` only when confidence and entity coverage
  are good enough
- fail closed when unavailable

## Example Flow

Question:

```text
Why did Bundle Discount GMV drop last week?
```

1. Layer 4 retrieves Bundle Discount docs from `synthetic_data.py`, builds the
   BIO, and mints a `context_token`.
2. Layer 2 records the selected doc ids and the `gmv:fact_order_daily.gmv_usd`
   metric definition in `CuratedSnapshot`.
3. Layer 1 decomposes the question, validates query plans, executes synthetic
   warehouse queries, and keeps raw rows only in the active tool runtime.
4. Layer 3 stores a redacted trace containing the question, BIO, curated
   snapshot, validated SQL, row counts, key findings, and approved final answer.
5. A later `session_search("returning users GMV", caller_user_id=...)` can
   recall the trace only for the same caller.

