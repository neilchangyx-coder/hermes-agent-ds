# DS Analysis Agent on Hermes — System Design

Companion to the upstream "DS Analysis Agent — Design Doc". The upstream doc
specifies *what* the agent does (entity extraction → context reconstruction →
decomposition → planning → execution → synthesis) and the four-layer memory
architecture. This doc specifies *how* to build it inside the current Hermes
agent framework — which existing primitives carry which responsibilities,
which components are net-new, and the trade-offs involved.

## Assumptions

These are inherited from the upstream doc unless otherwise noted. Challenge
them before treating the rest as binding.

- **Scale.** ~50 DS users, ~200 ad-hoc questions/day across the team. Median
  question fans out to 3–5 sub-questions, so peak warehouse-query QPS is
  small (single-digit). Not a public-facing system.
- **Latency target.** Time-to-first-answer ≤ 2 min p50; ≤ 4 min p95. Most of
  the budget is the warehouse, not the model.
- **Knowledge corpus.** Tens of thousands of doc chunks at steady state
  (PRDs + metric registry rows + dashboard metadata + Lark Q&A). Updated
  nightly/hourly/streaming as specified upstream.
- **Warehouse.** Read-only role with row/byte caps and a query timeout
  already exists or can be created. SQL dialect is fixed (one warehouse).
- **Catalog & registry are queryable.** `metric_registry` and the data
  catalog expose a stable RPC/HTTP surface — we are not parsing dbt YAML
  at runtime.
- **Delivery surface.** v1 ships in Lark/Slack via Hermes' gateway, plus
  the CLI for power users. No bespoke web UI in v1.
- **Auth model.** Each DS user has their own warehouse principal; the agent
  impersonates the caller end-to-end. **Per-user impersonation is v1-mandatory**,
  not a v2 deferral — see §7 for why we reversed the earlier service-account
  choice. The gateway stamps the caller's identity onto every warehouse call,
  and warehouse audit metadata records the human user, not the service.

If any of these is wrong — particularly scale and latency — most of the
component choices below should be revisited.

## 1. Mapping the Architecture onto Hermes

| Upstream stage | Hermes primitive | New code |
|---|---|---|
| Conversation loop / orchestration | `AIAgent.run_conversation()` in `run_agent.py` | None — reused as-is |
| Entity extraction | First LLM turn inside the same loop, prompted by the skill | Prompt only, in skill |
| Context reconstruction → Business Intent Object | New tool `kb_context_build` calling the KB store | `tools/ds_kb_tool.py` |
| Query decomposition + intent classification | LLM step inside the skill prompt; emits structured plan | Prompt only |
| Per-sub-question planning + execution | `delegate_task` fans out one child agent per sub-question | Reuses `tools/delegate_tool.py` |
| Schema mapping | New tool `catalog_resolve` (business term → table/column) | `tools/ds_catalog_tool.py` |
| SQL planning + validation | New tool `sql_plan_validate` (catalog-aware lint) | `tools/ds_sql_tool.py` |
| SQL execution | New tool `warehouse_query` (read-only, capped, cached) | `tools/ds_sql_tool.py` |
| Side-channel lookups | New tools `dashboard_snapshot`, `experiment_get_config`, `lark_search_thread` | `tools/ds_side_channel.py` |
| Synthesis | Final LLM turn + a `format_answer` helper that stamps sources/caveats | Prompt + small post-processor |
| Curated long-term memory (Layer 2) | Built-in `memory.md` + `user.md`, frozen-snapshot at session start | None — reused as-is |
| Episodic memory (Layer 3) | `SessionDB` (SQLite + FTS5) + `tools/session_search_tool.py` | None — reused as-is |
| Pluggable external memory (Layer 4) | New memory provider plugin `plugins/memory/ds_kb/` | New plugin |
| Working memory (Layer 1) | The active `messages` list + tool results in `run_conversation()` | None — reused as-is |
| Gateway delivery (Lark/Slack/CLI) | `gateway/run.py` + existing `feishu` / `slack` platform adapters | Configuration only |
| Ingestion pipeline | `cron/jobs.py` (scheduler) running standalone Python ingestors | New ingestor scripts (out of agent process) |

**Net-new code is concentrated in five places:** four tool files, one memory
provider plugin, one skill (`skills/data-science/ds-analysis-agent/`), and
the offline ingestion job. Everything else is configuration and prompt.

## 2. Component Diagram

```
                      ┌────────────────────────────────────────────┐
                      │ Lark / Slack / CLI                         │
                      └────────────────┬───────────────────────────┘
                                       │ user message
                      ┌────────────────▼───────────────────────────┐
                      │ Hermes Gateway (gateway/run.py)            │
                      └────────────────┬───────────────────────────┘
                                       │
                      ┌────────────────▼───────────────────────────┐
                      │ AIAgent.run_conversation()                 │
                      │   skill: ds-analysis-agent                 │
                      │   memory: builtin + ds_kb provider         │
                      └────┬──────────────────────────────────┬────┘
                           │ tool calls                       │ delegate_task
              ┌────────────┼────────────────────────────┐     │
              ▼            ▼            ▼               ▼     ▼
          kb_context   catalog_   sql_plan_   warehouse_   ┌─────────────────┐
          _build       resolve    validate    query        │ Sub-agent (per  │
              │            │            │         │        │ sub-question)   │
              │            │            │         │        │   same toolset  │
              ▼            ▼            ▼         ▼        └─────────────────┘
       ┌────────────┐  ┌──────┐   ┌──────────┐  ┌────────────┐
       │ DS KB      │  │ Data │   │ SQL      │  │ Warehouse  │
       │ (vector +  │  │ Cat. │   │ linter   │  │ (read-only)│
       │  metadata  │  └──────┘   └──────────┘  └────────────┘
       │  index)    │
       └────────────┘
              ▲
              │ nightly / hourly / streaming
              │
       ┌──────┴───────┐
       │ Cron jobs    │  ── PRDs, metric registry, dashboards, Lark
       │ (cron/jobs)  │
       └──────────────┘
```

## 3. Deep Dives — New Components

### 3.1 The DS KB store and its memory-provider plugin

The upstream Layer 4 ("pluggable external memory") is where the four ingested
sources land. Hermes already has a `MemoryProvider` plugin surface
(`agent/memory_provider.py`, `plugins/memory/<name>/`); existing providers
include `honcho`, `mem0`, `supermemory`, etc. We add a new one:
`plugins/memory/ds_kb/`.

**Why a memory provider and not a plain tool.** `MemoryProvider.prefetch()`
runs *before each turn* on the raw user message and injects fenced context
into the API call without writing to the transcript — the exact
"anti-pollution" semantics the upstream doc describes for Layer 4. If we
modeled the KB as just another tool, the agent would have to choose to call
it; the failure mode of "agent skipped context retrieval and answered from
priors" is precisely what the upstream doc forbids.

**Storage.** Two indexes co-located:

- **Metadata + BM25** in Postgres (or Elasticsearch if already in-house) —
  the upstream pipeline filters first by metadata, *then* runs hybrid
  retrieval on a small candidate set. Postgres + GIN + `pg_trgm` covers
  this comfortably at our scale.
- **Embeddings** in pgvector or a small dedicated vector store. The
  candidate set is always pre-filtered to ~40 docs, so we are not running
  ANN over the full corpus — the bar for vector-DB sophistication is low.

**Provider responsibilities:**

| `MemoryProvider` hook | What `ds_kb` does |
|---|---|
| `is_available()` | Checks DS KB connection string env var. **Returning `False` puts the DS workflow into hard-refuse mode** — `warehouse_query` and `sql_plan_validate` will not register their schemas for this turn. |
| `initialize()` | Opens connection pool, warms metadata cache |
| `system_prompt_block()` | Static instructions: "Always start with `kb_context_build`. Refuse to query SQL if confidence < 0.7." Prompt-only — not a security control; the runtime gate below is. |
| `prefetch(query)` | Runs entity extraction + metadata-filtered retrieval; returns the Business Intent Object as a fenced block **and mints a per-turn `context_token`** bound to `(session_id, turn_id, BIO_hash)`. The token is the only thing downstream DS tools accept as proof that context was reconstructed this turn. |
| `get_tool_schemas()` | Exposes `kb_context_build`, `kb_search_chunks`, `kb_get_metric_def`, `kb_get_feature_prd` |
| `handle_tool_call()` | Dispatches the above |
| `sync_turn()` | Optional: log the (question, BIO) pair for offline eval — does **not** write back to the curated KB |

**Crucially, the provider does not write back to the KB at runtime.** All
ingestion is offline (see §3.4). This is the same separation the upstream
doc draws between "curated" and "episodic" memory: the live agent reads,
the offline pipeline writes.

**Runtime gate (enforced in code, not prompt).** The DS workflow has three
hard preconditions every turn that would otherwise issue SQL:

1. `ds_kb.is_available()` is true.
2. `prefetch()` has produced a current-turn `context_token` (BIO with
   `confidence ≥ threshold` and no unresolved required entities).
3. The current SQL was emitted via `sql_plan_validate` → `validated_query_id`
   (see §3.2).

If any precondition fails, `sql_plan_validate` and `warehouse_query` return a
typed refusal — they do not fall through to "answer from priors". The
existing `agent/memory_manager.py` plugin-error isolation explicitly does
**not** apply to `ds_kb`: in the DS skill, `ds_kb` failure short-circuits the
workflow rather than degrading silently. This closes the gap where prompt
instructions to "refuse" could be sidestepped by a skipped tool call.

### 3.2 The new tools

Each of these is a standard Hermes tool — a file under `tools/` with one
`registry.register(...)` call (see `AGENTS.md` "Adding New Tools"). All
handlers return a JSON string, schemas are OpenAI-format.

**`kb_context_build(question, hints?) → {BusinessIntentObject, context_token}`** *(via `ds_kb` provider)*
- Runs entity extraction (small LLM call internal to the tool) → metadata
  filter → hybrid retrieval (BM25 + embeddings on the filtered set) →
  LLM synthesis into the BIO JSON shape from §6 of the upstream doc.
- Includes `confidence` and `conflicts` fields. If `confidence < threshold`
  or required entities don't resolve, the tool returns a `clarify` payload
  **and no `context_token`**; the skill prompt instructs the agent to surface
  that question to the user via `clarify_tool`. Without a token, downstream
  SQL tools refuse — abstention is enforced by the absent capability, not
  the prompt.

**`catalog_resolve(business_term, kind="metric"|"entity") → {table, column, owner}`**
- Wraps the data catalog API. No hard-coded mappings — the upstream
  "dynamic schema mapping" requirement maps directly onto this.
- Cached per-session (the catalog doesn't change mid-conversation).

**`sql_plan_validate(plan, context_token) → {ok, validated_query_id, sql, errors?}`**
- Requires a current-turn `context_token` from `kb_context_build` — without
  one, refuses immediately.
- The agent emits a SQL *plan* (tables, joins, filters, aggregates) in JSON.
  The tool checks: do the columns exist, are the joins legal per the
  catalog's foreign-key declarations, do filter types match.
- **The validator, not the agent, compiles the executable SQL.** On success
  it returns `(validated_query_id, sql)` where `validated_query_id` is an
  opaque server-side handle bound to `(session_id, turn_id, plan_hash,
  sql_hash, context_token)`. The agent never crafts raw SQL that
  `warehouse_query` will accept.

**`warehouse_query(validated_query_id) → {rows, byte_count, elapsed_ms}`**
- Takes only a `validated_query_id`, not raw SQL. The handle is single-use,
  single-session, and short-lived (TTL ~5 min). Anything else is rejected.
  This eliminates the prior plan/exec gap where a model could validate one
  query and execute another.
- Runs against a dedicated read-only role with row caps, byte caps, and a
  query timeout. **The cap, timeout, and read-only role live in warehouse
  config — not in the tool — so a tool bug can't elevate privileges.**
- **Per-user identity is required.** The tool resolves the caller's
  warehouse principal from the gateway-stamped identity on the request and
  fails closed if missing. The service does not have a fallback shared
  principal. Warehouse audit logs record the human user.
- **Defense-in-depth AST check.** Even with a `validated_query_id`, the
  executor re-parses the bound SQL and asserts that referenced tables,
  columns, joins, filters, time window, and `LIMIT` clause match the
  validated plan. Any drift aborts the query and pages.
- Result cache keyed on `(caller_user_id, validated_query_id)` for the
  session lifetime. Cache is **per-user** so caching cannot leak rows
  across permission boundaries. Reuses Hermes' `tools/tool_result_storage.py`
  patterns for large result handling.

**`dashboard_snapshot(dashboard_id) / experiment_get_config(exp_id) / lark_search_thread(feature, after?)`**
- Thin wrappers over internal HTTP APIs. Each output carries a
  `provenance` block (source URL, fetched_at) so synthesis can cite.

### 3.3 Skill: `skills/data-science/ds-analysis-agent/`

Standard Hermes skill (`SKILL.md` + frontmatter). Defines:

- **System prompt** for the loop: "Always call `kb_context_build` first.
  Decompose into 3–5 typed sub-questions. For each, call `catalog_resolve`
  → `sql_plan_validate` → `warehouse_query`. Synthesize at the end with
  sources and caveats."
- **Sub-question template** that the model fills in. Diagnostic vs. action
  vs. descriptive each get a different micro-prompt embedded in the skill.
- **Output contract** for the final answer: direct answer, sub-questions
  considered, BIO-as-context, SQL+results table, caveats. Matches the
  upstream "Example output" verbatim.

Skills are injected as a **user message** (per `agent/skill_commands.py`),
not a system-prompt swap, which preserves prompt caching across DS-agent
sessions and ad-hoc CLI sessions.

### 3.4 Ingestion pipeline (offline, out-of-process)

Lives in `cron/jobs.py` (Hermes already has a scheduler). Three jobs:

| Job | Cadence | Source | Sink |
|---|---|---|---|
| `ds_kb_prd_sync` | nightly 02:00 | PRD store API | Postgres rows + pgvector embeddings, tagged `doc_type=prd` |
| `ds_kb_metric_def_sync` | nightly 02:15 | `metric_registry` | Same Postgres table, `doc_type=metric_def`, structured fields |
| `ds_kb_dashboard_pull` | hourly | dashboard service | Same table, `doc_type=dashboard`, `doc_type=dashboard_snapshot` |
| `ds_kb_lark_ingest` | streaming → 15-min batches | Lark webhook | Same table, `doc_type=lark`, LLM-extracted Q&A |

Each chunk gets metadata enriched at write time (feature_name, owner,
date, doc_type, entities). The agent never runs ingestion itself — the
prompt-caching invariant means we don't want corpus mutations changing
the prefetch context mid-conversation.

## 4. Data Flow — A Representative Question

```
"Why did Bundle Discount GMV drop last week?"
  │
  ▼
Gateway (Lark adapter) → AIAgent.run_conversation
  │
  ▼
ds_kb provider .prefetch()  →  fenced BIO block injected into messages
  │                             {feature, metric, time_window, intents,
  │                              known_context, conflicts, confidence: 0.82}
  ▼
LLM turn 1: emits decomposition
  sub-Q1 (descriptive): What was GMV last week vs prior?
  sub-Q2 (diagnostic): Did one segment account for the drop?
  sub-Q3 (diagnostic): Did funnel step X change?
  sub-Q4 (action): What changed in the system on 2026-04-23?
  │
  ▼
delegate_task fan-out (3 children parallel; sub-Q4 sequential after sub-Q3)
  each child: catalog_resolve → sql_plan_validate → warehouse_query
              + (sub-Q4) experiment_get_config + lark_search_thread
  │
  ▼
Children return structured findings → parent merges
  │
  ▼
LLM turn N: synthesis. Stamps:
  - direct answer + magnitude
  - sub-questions reasoned through
  - BIO-as-context
  - SQL + results
  - caveats (the dashboard/registry conflict from BIO.conflicts surfaces here)
  │
  ▼
Gateway → Lark thread reply
```

### 4.1 What lands in episodic memory (and what does **not**)

The default Hermes behavior of dumping every tool result into `state.db` is
unsafe for a warehouse-querying agent: SQL results contain row-level data
under per-user authorization, and `session_search` is a broad FTS recall
surface that crosses sessions. The DS skill therefore writes a **redacted**
trace, not the raw one:

| Field | Persisted | Notes |
|---|---|---|
| User question, BIO (sans PII fields), decomposition | yes | The reasoning skeleton |
| Validated SQL text | yes | Useful for "how did we answer that last time" recall |
| `validated_query_id`, `byte_count`, `elapsed_ms` | yes | Provenance |
| Warehouse rows, raw aggregates | **no** | Replaced with `<redacted: N rows, schema=…>` |
| Approved final answer (numbers the agent already chose to disclose to the caller) | yes (with TTL) | Same disclosure surface as the original reply |
| Tool errors / refusals | yes | Needed for debugging |

A new helper `tools/ds_trace_redactor.py` runs in the `sync_turn` path of the
DS skill and rewrites each `tool_result` block before `SessionDB` ever sees
it. Raw rows live only in the per-user, per-session in-memory cache and the
warehouse audit log; they are never persisted to `state.db`.

**Session search scoping.** `session_search` already takes a `user_id`
filter; the DS skill registers a wrapper that hard-requires
`caller_user_id == record.caller_user_id` and channel/tenant equality before
returning any DS-tagged session. Cross-user recall of DS sessions is
impossible by construction, not by policy.

**TTL.** DS trace rows carry a `retention_days` tag (default 30) and are
swept by an existing `cron/jobs/state_db_gc.py` extension. Approved final
answers and refusal traces survive longer than redacted intermediate
artifacts.

## 5. Scale, Reliability, Failure Modes

**Load math.** 200 questions/day × 4 sub-questions × 1 SQL each = 800
warehouse queries/day, peak ~5/min during business hours. Negligible for
the warehouse. KB retrieval is ~200 prefetches/day × ~40-doc rerank — a
few thousand vector ops/day, also trivial. **The bottleneck is LLM
latency**, not infra.

**Bottleneck progression as we grow:**

1. **First:** LLM tokens + tool-call latency. 5 sub-questions × 2–3 turns
   each × ~2–5 s/turn = 30–60 s before warehouse cost. Mitigation: parallel
   `delegate_task` for descriptive/diagnostic sub-questions (the framework
   already supports this).
2. **Second:** Warehouse query timeouts on cross-90-day windows
   (acknowledged as v2 in the upstream doc).
3. **Third:** KB ingestion lag for Lark threads — debounced 15-min batches
   create a window where "we just discussed this in chat" isn't yet
   retrievable. Acceptable for v1.

**Failure modes and what happens when each component is down:**

| Component down | Behavior |
|---|---|
| DS KB store / `ds_kb` provider | No `context_token` is minted, so `sql_plan_validate` and `warehouse_query` refuse for the entire turn. The DS skill returns a hard refusal — **not** a soft warning — overriding the default `agent/memory_manager.py` plugin-error isolation that other providers get. This is the only behavior consistent with "context reconstruction cannot be skipped"; a degraded "answer from priors" path is the failure mode being prevented. |
| Data catalog | `catalog_resolve` errors → `sql_plan_validate` cannot produce a `validated_query_id` → `warehouse_query` refuses. Same enforced abstention. |
| Warehouse | `warehouse_query` errors → sub-question marked `unresolved`; synthesis still produces a partial answer with explicit gaps. |
| Caller identity missing on the request | `warehouse_query` fails closed (no shared-principal fallback). Skill returns a hard refusal explaining the gateway must stamp identity. |
| Lark / dashboard side-channel | Sub-question tagged `partial`; not fatal. |
| One sub-agent (delegate child) | Sibling sub-agents continue; parent records the failed sub-question in caveats. Children inherit the parent's `caller_user_id` and `context_token` — children cannot mint their own. |
| Other (non-`ds_kb`) memory provider | `agent/memory_manager.py` plugin-error isolation applies as usual. User sees a soft warning. |

**Monitoring (the metrics that should page someone):**

1. **`kb_context_build` p95 latency.** If retrieval slows, the whole agent
   slows.
2. **`warehouse_query` error rate.** Caps hit, timeouts, dialect errors.
3. **BIO `confidence` distribution.** Sudden shift downward = ingestion
   broken or corpus drifted.
4. **Clarifying-question rate** (production signal from upstream §11). Big
   spike → entity extractor regressed.
5. **Conflict-flag rate.** Spike means metric registry and dashboard
   diverged — page the data-platform team, not the agent team.
6. **Gate-refusal rate** (new): how often `sql_plan_validate` or
   `warehouse_query` refused for missing `context_token`, missing
   `validated_query_id`, or missing caller identity. A non-zero baseline is
   expected (low-confidence questions); a sudden spike means the runtime
   gate is being hit by something other than honest abstention — usually
   prompt drift or a broken integration.
7. **AST-mismatch rate** (new, should be zero): `validated_query_id` accepted
   but executor's AST check disagreed with the plan. Anything above zero is
   a P0 — either a validator bug or a model trying to bypass.

## 6. What's Reused vs. New

**Reused (no changes):**

- `AIAgent.run_conversation()` and the tool-calling loop
- `tools/delegate_tool.py` for sub-question fan-out
- `agent/memory_manager.py` + the `MemoryProvider` ABC
- Built-in memory (`memory.md` / `user.md`, frozen-snapshot)
- `SessionDB` (FTS5) + `tools/session_search_tool.py` for episodic recall
- `tools/clarify_tool.py` for the abstention/clarification path
- `gateway/run.py` + existing Slack/Lark adapters
- `cron/jobs.py` scheduler
- `agent/context_compressor.py` (default context engine — sufficient)

**New:**

- `plugins/memory/ds_kb/` — the KB-as-memory-provider plugin (~600 LOC est.)
- `tools/ds_kb_tool.py` — the four `kb_*` tools (~400 LOC)
- `tools/ds_catalog_tool.py` — `catalog_resolve` (~150 LOC)
- `tools/ds_sql_tool.py` — `sql_plan_validate` + `warehouse_query`,
  including the validated-query-id store, AST equivalence check, and
  per-user warehouse-principal resolution (~600 LOC)
- `tools/ds_side_channel.py` — dashboard / experiment / Lark wrappers (~300 LOC)
- `tools/ds_trace_redactor.py` — `sync_turn` redactor for DS-tagged sessions (~200 LOC)
- `skills/data-science/ds-analysis-agent/SKILL.md` — the prompt + workflow,
  including the runtime gate registration that hides SQL tools when
  `ds_kb` is unavailable
- `cron/jobs/ds_kb_*.py` — four ingestion jobs (~1500 LOC total)
- `cron/jobs/state_db_gc.py` extension — DS-trace TTL sweeper (~50 LOC)

Roughly 3.8k LOC of new code. The framework does the heavy lifting.

## 7. Trade-offs

**KB as memory provider vs. KB as plain tool.**
- *Chosen:* memory provider, with `prefetch` running before every turn.
- *Rejected:* tool-only. Forces the model to opt in to context retrieval; the
  upstream doc explicitly forbids skipping context, so we want the
  invariant in the code path, not the prompt.
- *Cost:* a tiny prefetch latency penalty on every turn even when the model
  could've shortcut it. Acceptable — the cost of a silently-wrong answer
  is much higher than 200 ms of recall latency.

**Sub-question fan-out via `delegate_task` vs. inline within one loop.**
- *Chosen:* `delegate_task`. Each child has an isolated message list, so
  retrieved diagnostic context can't bleed into action reasoning — the
  upstream "decompose before retrieval" requirement is enforced by the
  process boundary.
- *Rejected:* inline loop with manual context partitioning in the prompt.
  Cheaper and faster, but the upstream doc is explicit that intent
  contamination is the failure mode being prevented.
- *Cost:* extra LLM calls (each child has its own system prompt). At our
  scale, fine.

**Postgres + pgvector vs. dedicated vector DB (Pinecone / Weaviate).**
- *Chosen:* Postgres + pgvector (or whatever metadata store is already in
  the org).
- *Rejected:* dedicated vector DB. The upstream pipeline pre-filters to
  ~40 candidates before vector reranking — we don't need ANN at scale,
  and the metadata filter is the dominant operation. Premature.
- *Cost:* slightly worse pure-vector latency (none observed at this scale).

**Skill-as-user-message vs. modifying the system prompt at session start.**
- *Chosen:* skill injected as user message (the existing Hermes pattern).
- *Rejected:* baking the DS workflow into the system prompt.
- *Why:* prompt-cache stability. The CLI explicitly forbids
  reload-system-prompt-mid-session; baking the DS agent into the system
  prompt would force a permanent prompt swap per profile. The
  user-message skill flows through cache cleanly.

**Per-user warehouse impersonation vs. shared service account.**
- *Chosen (v1):* per-user impersonation, identity stamped by the gateway and
  carried through to the warehouse principal.
- *Rejected:* shared service-account role with audit logging.
- *Why the reversal:* the earlier design picked a service account "with
  audit" as a v1 shortcut. Audit logs are not a control on a chat-delivered
  bot — by the time a row is in a Lark thread, disclosure has already
  happened, and rolling it back is impossible. A shared principal also means
  every user's effective authorization is the union of everyone's, which
  silently breaks row-level security the warehouse is otherwise enforcing.
  The cost of building per-user impersonation now is a one-time integration;
  the cost of retrofitting it after a leak is much larger.
- *Cost:* one extra integration with the warehouse's OAuth/JWT flow. We pay
  this in v1.

**Validator-issued opaque query handles vs. agent-emitted raw SQL.**
- *Chosen:* `sql_plan_validate` compiles and returns `(validated_query_id,
  sql)`; `warehouse_query` accepts only the handle.
- *Rejected:* validator returns `ok` and the agent crafts the SQL string
  separately for `warehouse_query(sql, ...)`.
- *Why:* the rejected design has a plan/exec gap — a benign plan can pass
  validation while a different SQL string lands at the warehouse. With
  caps + read-only role this can't elevate privileges, but it absolutely
  permits unauthorized disclosure within the role's scope and breaks the
  reproducibility guarantee from the upstream output contract.
- *Cost:* a second AST round-trip in the executor as defense-in-depth. ~5 ms.

**Redacted DS traces vs. raw episodic capture.**
- *Chosen:* DS skill writes redacted trace entries to `state.db` (BIO,
  validated SQL, byte counts, refusals) and never persists raw rows.
- *Rejected:* the default Hermes behavior of dumping every tool result.
- *Why:* `session_search` is a broad cross-session FTS surface. Persisting
  raw warehouse rows would make every prior result re-accessible to any
  future session under the same caller, and re-summarizable by the model
  without re-checking authorization. Redaction at the `sync_turn` boundary
  is the cheapest place to enforce this; doing it later (e.g., at retrieval)
  means the data has already been written and is recoverable from disk.
- *Cost:* "what numbers did we get last time" can no longer be answered from
  memory — the agent must re-run the query under current authorization. We
  consider this correct behavior, not a regression.

**Recency weighting (upstream "Key Design Decisions").**
- *Chosen:* implement as a scoring boost in the `ds_kb` retrieval step,
  not as a custom context engine.
- *Rejected:* a context-engine plugin (`plugins/context_engine/ds/`).
  Recency weighting is a retrieval concern, not a context-management one;
  using the plugin slot here would conflate two responsibilities.

## 8. What I'd Revisit as the System Grows

- **DS-trace retention tier.** v1 keeps redacted traces 30 days. As the team
  grows we'll want a "shareable run" path — a curated subset of traces (with
  approver-gated access) that's useful for onboarding and post-mortems. This
  needs an explicit access-grant model rather than relying on the per-user
  `session_search` filter.
- **Cross-feature retrieval.** The metadata-filter approach is *fast* but
  only works when one feature dominates the question. "Did Bundle Discount
  cannibalize Flash Sale?" needs union-of-features filters and probably a
  reranker that's aware of feature relationships. Acknowledged as v2 in
  the upstream doc.
- **Long-horizon (>90 day) queries.** Need pre-aggregated rollups;
  out-of-scope for the agent itself, an upstream warehouse problem.
- **Memory write-back from BIOs.** Upstream §12 flags this — only do it
  with explicit confirmation, and route the write through the *offline*
  ingestion job, not the live agent, to keep the prompt-cache invariant.
- **Eval harness.** Upstream §11 specifies a 50-question gold set. Build
  it as a `batch_runner.py` job with a fixed warehouse snapshot — this is
  cheap to set up early and gets exponentially more painful to bolt on later.
- **Causal attribution.** Out of scope for v1 by upstream's own admission.

## 9. Recap

The DS Analysis Agent is mostly an **assembly job** on top of Hermes:
the conversation loop, sub-agent delegation, episodic memory, gateway
delivery, and the `MemoryProvider` plugin surface are all already there.
What's actually new is the DS knowledge-base as a memory provider, four
DS-specific tools (KB, catalog, SQL plan/exec, side-channel), one skill
that wires them into the upstream workflow, and an offline ingestion
pipeline.

**Top trade-offs:** (1) KB-as-provider rather than KB-as-tool, paid for in
tiny per-turn prefetch latency, bought back in a hard guarantee — enforced
by the missing `context_token`, not the prompt — that context reconstruction
can't be skipped; (2) `delegate_task` fan-out for sub-questions, paid for in
extra model calls, bought back in process-level isolation between intents;
(3) per-user warehouse impersonation and validator-issued query handles
shipped in v1 rather than v2, paid for in a single integration sprint,
bought back in invariants the rest of the design relies on.

**Safety invariants that must be true for v1 to ship** (each is enforced in
code, not prompt):

- Every warehouse query carries the human caller's identity to the
  warehouse principal; there is no shared-principal fallback.
- `warehouse_query` accepts only `validated_query_id`s minted by
  `sql_plan_validate`, and re-checks the bound SQL's AST against the plan
  before execution.
- `sql_plan_validate` and `warehouse_query` refuse for the entire turn if
  `ds_kb` did not mint a `context_token` (KB down, low confidence, or
  unresolved entities).
- Warehouse rows never reach `state.db`; redaction runs in `sync_turn`
  before episodic memory sees the trace, and `session_search` is scoped to
  the caller's identity for DS-tagged sessions.

If any of these regresses, the DS skill should refuse to register —
better a broken deploy than a silent leak.
