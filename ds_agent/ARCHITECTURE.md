# DS Agent Architecture

This document explains the DS Agent end to end: what it is, why it is built
this way, how a user question flows through the system, how memory is layered,
how Hermes and Feishu/Lark are involved, and where each component lives in
code.

The important framing is that DS Agent is not just "an LLM that can query
data". It is a controlled analytics workflow built on Hermes ideas:

- understand business intent before touching data
- keep temporary recall separate from durable memory
- preserve searchable history without polluting long-term facts
- use capability handles instead of arbitrary SQL
- persist only redacted, durable conclusions

The current codebase supports two execution shapes:

- `DSAgentPrototype` in `ds_agent/ds_agent.py`: a deterministic standalone DS
  flow
- `HermesDSAgent` and gateway DS mode in `ds_agent/hermes_agent.py`: the same
  DS architecture routed through Hermes' `AIAgent` loop, toolsets, memory, and
  Feishu/Lark gateway

## 1. What Problem DS Agent Solves

A user asks a question like:

```text
Why did Bundle Discount GMV drop last week?
```

To answer that safely, the agent has to do more than call a model:

1. Reconstruct the business meaning of the question.
2. Resolve feature, metric, and time window into a structured object.
3. Refuse warehouse access if that reconstruction is incomplete.
4. Retrieve only the context that matters for this question.
5. Validate analysis plans before execution.
6. Combine warehouse evidence with dashboard, experiment, and Lark signals.
7. Save only the parts of the run that are safe and reusable later.

This is why the DS Agent is designed as a workflow with explicit stages, not as
one generic chat loop.

## 2. Core Design Goals

These are the main design constraints behind the architecture:

- **BIO before SQL**: natural-language analytics questions are ambiguous. The
  agent must first build a structured Business Intent Object, or BIO, before
  any warehouse action.
- **Fail closed on missing context**: if feature, metric, or time window is not
  resolved confidently enough, the agent should clarify or fall back to
  side-channel evidence, not guess and query.
- **Separate memory by job**: current-turn scratch state, durable facts,
  searchable episode history, and external recall have different lifetimes and
  should not live in the same store.
- **Preserve Hermes prompt/cache stability**: durable memory is loaded as a
  frozen snapshot at session start, then updated for future sessions rather than
  mutating the in-flight prompt.
- **Keep capability state local**: context tokens and validated query handles
  are active-run permissions, not durable memory.
- **Redact before persistence**: raw warehouse rows are transient evidence, not
  memory.

## 3. End-to-End Workflow

This is the logical request-to-answer path.

```text
User question
  -> gateway DS routing
  -> DS coordinator instructions
  -> BIO + curated snapshot + context token
  -> current working memory with frozen memory snapshot and fenced recall
  -> DS tool execution
  -> findings + synthesis
  -> redacted trace
  -> long-term flush + episode history + Hermes memory summary
```

### Step 1: The question enters through standalone DS or Hermes gateway

Standalone DS starts in `DSAgentPrototype.answer()` in
`ds_agent/ds_agent.py`.

Hermes mode starts in:

- `resolve_gateway_ds_routing()` in `ds_agent/hermes_agent.py`
- the gateway call site in `gateway/run.py`
- `HermesDSAgent.answer()` or `HermesDSAgent.run_conversation()` in
  `ds_agent/hermes_agent.py`

Why this exists:

- the standalone path makes the architecture deterministic and easy to test
- the Hermes path lets the same DS workflow run inside real agent sessions,
  memory, delegation, and Feishu/Lark messaging

### Step 2: Hermes decides whether this turn should be DS mode

In gateway mode, DS is activated either by:

- explicit `/ds <question>`
- Feishu chat or thread bindings resolved by
  `resolve_gateway_ds_session_policy()` and
  `_is_feishu_ds_bound_source()` in `ds_agent/hermes_agent.py`

When DS mode is active, `gateway/run.py` passes:

- `forced_enabled_toolsets`
- `forced_replace_toolsets=True`
- `forced_ds_mode=True`
- optional DS-only runtime overrides from `ds_agent.gateway_model` config

Why this exists:

- `/ds` should not behave like a generic Hermes chat turn with every tool
  available
- DS questions need a narrower contract: DS tools, delegation, memory, and
  session recall, not the full general-purpose tool surface
- a dedicated DS session lane keeps the large DS coordinator prompt from
  polluting normal chat sessions

Code:

- `ds_agent/hermes_agent.py`
- `gateway/run.py`
- `toolsets.py`
- `run_agent.py`

### Step 3: `ds_mode` trims the Hermes prompt to a DS-specific identity

When `AIAgent` is created with `ds_mode=True`, `run_agent.py` changes the
session behavior:

- `skip_context_files` becomes true
- `load_soul_identity` becomes false
- `_build_system_prompt()` uses a minimal DS identity instead of Hermes'
  broader persona and skills context

Why this exists:

- the DS coordinator contract already lives in `ds_agent/SKILL.md`
- loading SOUL, AGENTS, broad skills guidance, and unrelated tool instructions
  makes DS turns slower, more expensive, and easier to derail
- the goal is for `/ds` to behave like a focused analytics agent, not a generic
  everything-agent

Code:

- `run_agent.py`
- `ds_agent/SKILL.md`

### Step 4: The agent builds business intent before analysis

The first DS-specific stage is `DSKBMemoryProvider.prefetch()` in
`ds_agent/memory.py`.

It produces a `PrefetchResult` containing:

- a `BusinessIntentObject`
- a `CuratedSnapshot`
- retrieved DS documents
- an optional `ContextToken`
- a clarification question when the request is underspecified

`BusinessIntentObject` is defined in `ds_agent/models.py` and carries:

- `feature`
- `metric`
- `time_window`
- `intents`
- `known_context`
- `conflicts`
- `unresolved_entities`
- `confidence`
- `source_doc_ids`

Why this exists:

- business language is messy: "gross sales" may mean `gmv`, experiment IDs may
  imply a feature, and time windows may be missing or inferred
- downstream code should use one structured interpretation rather than
  repeatedly re-parsing the user's text
- confidence, conflicts, and unresolved entities give the system a principled
  way to refuse unsafe analysis

Code:

- `ds_agent/memory.py`
- `ds_agent/models.py`
- `ds_agent/synthetic_data.py`

### Step 5: The context token gates warehouse access

If the BIO is complete enough, `prefetch()` mints a `ContextToken`. If not, the
token is omitted and the agent must fail closed on warehouse access.

`DSToolRuntime.sql_plan_validate()` in `ds_agent/tools.py` checks:

```python
if not self.kb.validate_context_token(context_token, self.session_id, self.turn_id):
    return ToolResult(ok=False, refusal_reason="missing_or_stale_context_token")
```

Why this exists:

- the system should not go from vague user text directly to data access
- the token turns "the KB understood this question in this session and turn"
  into an explicit capability
- it also cleanly separates "can do side-channel reasoning" from "can touch the
  warehouse"

If there is no context token, the current design still allows
`ds_side_channel_lookup` so the agent can produce a clearly labeled provisional
answer from dashboards, experiments, and Lark threads when the likely scope is
known.

Code:

- `ds_agent/memory.py`
- `ds_agent/tools.py`
- `tools/ds_agent_tool.py`
- `ds_agent/SKILL.md`

### Step 6: The memory factory assembles the current turn

The standalone memory assembly point is `DSMemoryFactory.begin_turn()` in
`ds_agent/memory_factory.py`.

It builds a `WorkingMemoryEnvelope` containing:

- session and turn identity
- caller identity
- the current question
- a frozen long-term memory snapshot
- an external recall block
- reasoning details collected during the run

This is where the four-layer memory model starts to matter. The current turn
gets:

- a frozen Layer 2 snapshot from `memory.md` and `user.md`
- Layer 4 temporary recall from DS KB docs and Lark recall
- a Layer 1 scratchpad for reasoning details

Why this exists:

- the agent needs one place where current-turn context meets current-turn
  reasoning
- the turn should see a stable memory snapshot, not a memory file that changes
  midway through the answer
- external recall is useful, but it should enter as temporary fenced context,
  not as something the system later mistakes for actual past actions

Code:

- `ds_agent/memory_factory.py`

### Step 7: The agent decomposes the question and runs DS tools

In standalone mode, decomposition lives in:

- `DSAgentPrototype._decompose()`
- `DSAgentPrototype._execute_sub_question()`

In Hermes mode, the coordinator contract in `ds_agent/SKILL.md` tells Hermes to
use:

1. `ds_context_build`
2. `delegate_task` for child analysts
3. `ds_record_finding`
4. `ds_trace_get`

The DS tool runtime is `DSToolRuntime` in `ds_agent/tools.py`.

The main DS tools are registered in `tools/ds_agent_tool.py` under the
`ds_analysis` toolset from `toolsets.py`.

The important tool sequence is:

1. `ds_context_build`: creates a DS run and returns BIO, snapshot, and token.
2. `ds_catalog_resolve`: maps a business term to trusted table and column
   metadata.
3. `ds_sql_plan_validate`: validates a structured plan and returns a
   `validated_query_id`.
4. `ds_warehouse_query`: executes using only the validated handle.
5. `ds_side_channel_lookup`: fetches dashboard, experiment, or Lark evidence.
6. `ds_record_finding`: appends a child finding to the DS trace.
7. `ds_trace_get`: returns the redacted trace and persists a compact DS memory
   entry into Hermes memory.

Why this exists:

- the agent should resolve business terms against a trusted catalog, not invent
  tables
- validation should happen on a structured plan, not on arbitrary text SQL
- execution should consume a capability handle, not a free-form SQL string
- side channels are first-class evidence for "why" questions, not an afterthought

Code:

- `ds_agent/tools.py`
- `tools/ds_agent_tool.py`
- `toolsets.py`
- `ds_agent/SKILL.md`

### Step 8: `validated_query_id` separates planning from execution

`ds_sql_plan_validate()` compiles and checks a `QueryPlan`, then mints a
`ValidatedQuery` with a `validated_query_id`.

`ds_warehouse_query()` later executes only by that ID and checks:

- caller identity exists
- the validated query exists
- it has not already been consumed
- caller identity matches
- the compiled SQL is still equivalent to the validated plan

Why this exists:

- it prevents the model from bypassing validation after seeing the compiled SQL
- it makes warehouse access depend on a short-lived capability, not on raw text
- it binds execution to the same caller and run that obtained permission

Code:

- `ds_agent/tools.py`
- `ds_agent/models.py`

### Step 9: Findings are synthesized into a user answer

Standalone synthesis happens in `DSAgentPrototype._synthesize()` in
`ds_agent/ds_agent.py`.

Hermes-mode synthesis is model-driven, but the structure is defined by:

- `ds_agent/SKILL.md`
- `build_hermes_user_message()` in `ds_agent/hermes_agent.py`

Why this exists:

- the system separates evidence collection from the final explanation
- findings provide a clean handoff from baseline, segment, funnel, and
  side-channel analysis into one user-facing answer
- the final answer can include caveats and assumptions without exposing raw row
  payloads

Code:

- `ds_agent/ds_agent.py`
- `ds_agent/SKILL.md`
- `ds_agent/hermes_agent.py`

### Step 10: The trace is redacted, then memory is updated

Before persistence, `redacted_trace()` in `ds_agent/tools.py` replaces raw row
payloads with markers such as:

```text
<redacted: N rows>
```

`sanitize_for_memory()` also scrubs row-shaped data recursively from strings,
lists, and dictionaries.

After redaction:

- standalone mode calls `DSMemoryFactory.sync_turn()`
- Hermes tool mode calls `ds_trace_get`, which finalizes the redacted trace by
  default and only persists a compact summary into Hermes built-in memory
  through `DSRuntimeStore.persist_to_hermes_memory()` when long-term memory
  persistence is explicitly requested

Why this exists:

- raw warehouse rows are evidence, not memory
- future recall should happen by re-running approved DS tools, not by leaking
  row payloads from old traces
- Hermes and DS should share the same practical memory budget, so
  `DSRuntimeStore` reads Hermes memory limits before persisting DS summaries

Code:

- `ds_agent/tools.py`
- `ds_agent/memory_factory.py`
- `ds_agent/runtime_store.py`

## 4. The Four-Layer Memory Factory

The DS memory design is a "memory factory", not one storage module.

```text
Layer 4 external recall
        -> Layer 2 frozen snapshot
        -> Layer 1 current working memory
        -> answer + redacted trace
        -> Layer 2 flush + Layer 3 episode write
```

The reason for this layering is simple: stable facts, active-run state, full
history, and temporary recall solve different problems. If they are collapsed
into one store, the agent becomes noisy, expensive, and hard to trust.

### Layer 1: Current Working Memory

What it stores:

- the current question
- current session and turn IDs
- caller identity
- the frozen memory snapshot currently visible to the turn
- the fenced external recall block
- reasoning details and in-flight tool flow

Main code:

- `WorkingMemoryEnvelope` in `ds_agent/memory_factory.py`
- `DSAgentPrototype.answer()` in `ds_agent/ds_agent.py`
- `DSRunState` in `ds_agent/runtime_store.py` for Hermes tool-mode active-run
  state

Why this layer exists:

- the agent needs a disposable scratchpad for the current turn
- active-run state should not become durable memory by default
- capability handles like context tokens and validated query IDs belong here,
  because they are valid only for the current run

### Layer 2: Built-In Long-Term Memory

What it stores:

- stable domain facts in `memory/memory.md`
- caller-specific facts in `memory/user.md`

Main code:

- `BuiltinLongTermMemoryStore` in `ds_agent/memory_factory.py`
- `FrozenMemorySnapshot` in `ds_agent/memory_factory.py`
- `DSMemoryFactory.flush_memories()`
- `DSMemoryFactory.background_review()`

Why this layer exists:

- long-term memory should store conclusions, mappings, and durable caveats, not
  every event of every run
- this is the place for facts like canonical metric mappings, repeated feature
  scope, and durable analytics caveats
- user-specific recurring scope belongs in `user.md`, not in every future trace

#### Frozen snapshot design

At session start, `DSMemoryFactory.start_session()` loads a frozen snapshot of
Layer 2 memory. That snapshot is reused for the session until a new session is
started.

Why this matters:

- it preserves deterministic context inside a session
- it mirrors Hermes' cache-aware design, where memory updates are durable but
  usually become visible on the next session rather than mutating the in-flight
  prompt
- it avoids prompt churn and lowers token waste

#### Flush memories

At the end of a turn, `flush_memories()` promotes only selected conclusions from
the run, for example:

- canonical DS scope for a feature
- curated metric mappings
- analytics caveats from BIO conflicts
- high-value findings that look stable enough to reuse

Why this matters:

- memory should convert process into conclusion
- without a flush step, durable memory becomes accidental and incomplete
- without selectivity, long-term memory becomes polluted with transient details

#### Background review

`DSMemoryFactory.background_review()` runs every 10 turns by default and looks
for repeated patterns in recent episodes that should have become memory.

Why this matters:

- useful facts are often visible only across multiple turns
- the background pass catches repeated feature focus and recurring user scope
  even when one individual run did not flush them

#### Atomic write and concurrency safety

The long-term memory store uses file locking plus temp-file replacement, and
the episode store uses SQLite transactions. The Hermes tool-mode runtime store
also guards its in-memory run registry with an `RLock`.

Why this matters:

- memory writes should not corrupt `memory.md` or `user.md` when multiple runs
  touch the same store
- episode history should remain readable even if multiple writes happen close
  together
- active-run capability state should not race across tool calls inside the same
  process

Main code:

- `BuiltinLongTermMemoryStore._memory_lock()` and `_atomic_write()` in
  `ds_agent/memory_factory.py`
- `SessionHistoryStore.record_turn()` in `ds_agent/memory_factory.py`
- `DSRuntimeStore` in `ds_agent/runtime_store.py`

### Layer 3: Full Session History

What it stores:

- one redacted episode per completed run
- transcript-like events for user input, reasoning, tool outputs, and final
  answer
- BIO and curated snapshot payloads
- tool-call provenance and key findings
- optional FTS-backed search index

Main code:

- `SessionHistoryStore` in `ds_agent/memory_factory.py`

Why this layer exists:

- previous analysis runs are useful even when they should not become stable
  memory
- this layer answers questions like "what did we conclude last time?" or "how
  did we debug this before?"
- it preserves reasoning continuity by storing reasoning details, not just final
  answers
- it supports efficient recall because `SessionHistoryStore.search()` uses FTS5
  when available and falls back to token-overlap search otherwise

This layer is different from Layer 2:

- Layer 2 stores reusable conclusions
- Layer 3 stores what actually happened in past runs

### Layer 4: External Memory Providers and Pre-Fetch Recall

What it stores or retrieves:

- DS KB documents
- curated metric hints
- context token
- Lark recall for the relevant feature and time window

Main code:

- `DSKBMemoryProvider` in `ds_agent/memory.py`
- `SyntheticLarkTool` in `ds_agent/lark_tool.py`
- `DSMemoryFactory.build_external_recall_block()` in
  `ds_agent/memory_factory.py`

Why this layer exists:

- analytics questions often rely on context that the user's message does not
  fully contain
- the agent needs grounding before it plans analysis
- Lark, dashboards, and experiment configs explain why numbers moved, not just
  what the numbers were

#### Fenced recall and anti-self-pollution

`build_external_recall_block()` injects temporary context as fenced blocks such
as:

- `memory.md` fenced blocks from frozen long-term memory
- `user.md` fenced blocks from frozen caller memory
- `ds-prefetch` fenced blocks from DS KB retrieval
- `lark-recall` fenced blocks from Lark side-channel recall

Why this matters:

- recalled context is useful for the current turn, but it should not be treated
  as if the agent itself previously said or did those things
- the current implementation may retain a sanitized copy of the recall block in
  the redacted trace for debugging, but it does not turn recall into transcript
  events or the searchable episode corpus
- this preserves the boundary between "temporary reference material" and "actual
  session history"

## 5. Safety Model and Capability Handles

The DS agent is built around explicit safety boundaries.

### BIO before SQL

Why:

- the system should not let unresolved natural language go straight to data
- BIO gives one shared, inspectable interpretation for planning, execution,
  memory, and synthesis

Code:

- `ds_agent/memory.py`
- `ds_agent/models.py`

### `context_token`

Why:

- proves that the DS KB understood the question well enough for warehouse work
- binds warehouse permission to a specific session and turn
- keeps no-SQL side-channel reasoning separate from warehouse-backed answers

Code:

- `ContextToken` in `ds_agent/models.py`
- `DSKBMemoryProvider.prefetch()` and `validate_context_token()` in
  `ds_agent/memory.py`

### `validated_query_id`

Why:

- separates "plan has been approved" from "execute now"
- prevents the model from skipping validation and submitting arbitrary SQL
- binds execution to caller identity and one active run

Code:

- `ValidatedQuery` in `ds_agent/models.py`
- `DSToolRuntime.sql_plan_validate()` and `warehouse_query()` in
  `ds_agent/tools.py`

### Caller-bound warehouse execution

Why:

- DS analysis should run on behalf of a known human identity
- one caller should not be able to replay another caller's validated query

Code:

- `DSToolRuntime.warehouse_query()` in `ds_agent/tools.py`
- `resolve_ds_caller_user_id()` in `ds_agent/hermes_agent.py`

### Redaction before persistence

Why:

- the memory system should not become a hidden copy of the warehouse
- future answers should still go through current validation and authorization

Code:

- `redacted_trace()` and `sanitize_for_memory()` in `ds_agent/tools.py`

## 6. Hermes Integration and Feishu/Lark

The DS agent uses Hermes in two different ways:

- as the main tool-using agent loop
- as the messaging gateway for Feishu/Lark

### Hermes-native `/ds` path

The Hermes-native path is:

1. gateway receives a message
2. `resolve_gateway_ds_routing()` decides DS mode
3. `build_hermes_user_message()` injects DS coordinator instructions
4. gateway launches `AIAgent` with:
   - DS toolsets
   - `replace_toolsets=True`
   - `ds_mode=True`
5. Hermes runs the DS workflow using `ds_analysis`, `delegation`, `memory`, and
   `session_search`

Why this exists:

- DS questions should use Hermes' mature orchestration, memory, and messaging
  stack
- but they should do so through a DS-specific contract, not through the full
  generic agent identity

Main code:

- `ds_agent/hermes_agent.py`
- `gateway/run.py`
- `run_agent.py`
- `toolsets.py`

### Why `/ds` uses DS-only toolsets

The default DS toolset bundle is:

```python
DEFAULT_HERMES_TOOLSETS = ["ds_analysis", "delegation", "memory", "session_search"]
```

Why this exists:

- `ds_analysis` gives the actual DS execution surface
- `delegation` lets Hermes create analyst-style child tasks
- `memory` lets durable DS summaries land in Hermes built-in memory
- `session_search` lets recap questions recover past transcripts

And just as important, DS mode excludes everything else:

- shell and file tools are irrelevant for most DS Q&A turns
- unrelated skills and general-purpose tools bloat the prompt and distract the
  model

### Real Lark recall vs synthetic recall

`SyntheticLarkTool` in `ds_agent/lark_tool.py` supports:

- `synthetic` mode for demo fixtures
- `real` mode for actual Lark/Feishu retrieval
- `auto` mode that prefers real backend when credentials and containers exist

It reads DS-specific env vars first, then falls back to Feishu vars:

- `DS_AGENT_LARK_APP_ID` or `FEISHU_APP_ID`
- `DS_AGENT_LARK_APP_SECRET` or `FEISHU_APP_SECRET`
- `DS_AGENT_LARK_DOMAIN` or `FEISHU_DOMAIN`
- `DS_AGENT_LARK_CONTAINERS` or `DS_AGENT_LARK_CHAT_IDS`

Why this exists:

- the architecture can be demoed without live platform dependencies
- the same abstraction can switch to real Lark evidence when the environment is
  configured
- Lark remains a side-channel evidence source, not a substitute for durable
  memory

## 7. Standalone Memory vs Hermes Memory

This distinction matters.

### Standalone DS prototype

The standalone prototype has its own full memory factory in
`ds_agent/memory_factory.py`:

- Layer 2 long-term memory under `DS_AGENT_HOME`
- Layer 3 session history in SQLite
- Layer 4 prefetch recall from DS KB and Lark

### Hermes-integrated DS mode

Hermes tool mode intentionally does **not** make DS-local runtime state the
durable source of truth.

Instead:

- `DSRuntimeStore` in `ds_agent/runtime_store.py` holds only active-run state
- `ds_trace_get` persists compact DS summaries into Hermes built-in memory
- recap and previous-chat retrieval should use Hermes conversation history and
  the built-in `session_search` tool
- `ds_session_search` is now only a deprecated compatibility shim in
  `tools/ds_agent_tool.py`

Why this exists:

- process-local state should disappear with the process
- capability handles should not become durable memory
- Hermes already has the right durable surfaces for cross-task recall

## 8. Code Map

Use this as the quick "where is the code?" reference.

| Component | Why it exists | Main code |
| --- | --- | --- |
| Standalone orchestrator | Deterministic DS control flow for tests and demos | `ds_agent/ds_agent.py:13-333` |
| Hermes DS wrapper | Runs DS through Hermes `AIAgent` | `ds_agent/hermes_agent.py:47-185`, `ds_agent/hermes_agent.py:288-383` |
| DS coordinator contract | Tells Hermes how to behave as a DS coordinator | `ds_agent/SKILL.md:23-170` |
| BIO and context build | Understand question before analysis | `ds_agent/memory.py:64-313`, `ds_agent/models.py:50-97` |
| Memory factory | Freeze memory, build recall, flush facts, write history | `ds_agent/memory_factory.py:52-187`, `ds_agent/memory_factory.py:190-743` |
| Tool runtime | Catalog resolution, plan validation, warehouse query, side channels, redaction | `ds_agent/tools.py:17-287`, `ds_agent/models.py:107-153` |
| Tool registrations | Expose DS tools to Hermes | `tools/ds_agent_tool.py:21-343` |
| Runtime store | Keep active-run capability state across Hermes tool calls | `ds_agent/runtime_store.py:35-280` |
| Shared models | Structured contracts for BIO, plans, findings, tokens, traces | `ds_agent/models.py:11-192` |
| Synthetic domain and data | Deterministic documents, metrics, dashboards, experiments, warehouse rows | `ds_agent/synthetic_data.py:10-1043` |
| Lark abstraction | Synthetic or real Lark/Feishu evidence retrieval | `ds_agent/lark_tool.py:114-688` |
| Toolset declaration | Defines the DS tool surface and supporting Hermes toolsets | `toolsets.py:201-213` |
| Hermes core agent | Applies `ds_mode` and prompt trimming | `run_agent.py:951-1034`, `run_agent.py:4841-4879` |
| Gateway routing | Routes `/ds` and Feishu-bound threads into DS mode | `gateway/run.py:1361-1376`, `gateway/run.py:6113-6172`, `gateway/run.py:11759-11775` |

### Section-to-Code Map

Use this when you want to explain one architecture section and immediately show
the user where the implementation lives.

| Architecture section | Code |
| --- | --- |
| Standalone DS request -> answer flow | `ds_agent/ds_agent.py:40-151` |
| Standalone decomposition and synthesis | `ds_agent/ds_agent.py:165-333` |
| Hermes DS wrapper and injected coordinator prompt | `ds_agent/hermes_agent.py:47-78`, `ds_agent/hermes_agent.py:343-383` |
| Gateway DS lane, `/ds`, and Feishu binding | `ds_agent/hermes_agent.py:107-185`, `gateway/run.py:1361-1376`, `gateway/run.py:6113-6172` |
| DS-only toolset replacement | `ds_agent/hermes_agent.py:170-180`, `gateway/run.py:11763-11775`, `toolsets.py:201-213` |
| `ds_mode` prompt trimming in Hermes | `run_agent.py:951-1034`, `run_agent.py:4841-4879` |
| BIO reconstruction, assumptions, and curated snapshot | `ds_agent/memory.py:74-313`, `ds_agent/models.py:50-97` |
| `context_token` minting and validation | `ds_agent/memory.py:74-118`, `ds_agent/models.py:76-82`, `ds_agent/tools.py:53-86` |
| Working memory, frozen snapshot, and fenced recall | `ds_agent/memory_factory.py:52-82`, `ds_agent/memory_factory.py:534-602` |
| Long-term memory store and atomic writes | `ds_agent/memory_factory.py:84-187` |
| Session history, reasoning preservation, and search | `ds_agent/memory_factory.py:190-514` |
| Flush memories and background review | `ds_agent/memory_factory.py:604-743` |
| Catalog resolve, plan validation, warehouse query, and side channels | `ds_agent/tools.py:17-224` |
| `validated_query_id` capability model | `ds_agent/tools.py:53-119`, `ds_agent/models.py:107-137` |
| Trace redaction and safe persistence | `ds_agent/tools.py:227-287`, `ds_agent/runtime_store.py:35-240` |
| Hermes DS tool contracts and registrations | `tools/ds_agent_tool.py:21-343`, `ds_agent/SKILL.md:23-170` |
| Process-local Hermes run state | `ds_agent/runtime_store.py:35-280` |
| Synthetic vs real Lark recall | `ds_agent/lark_tool.py:114-688` |
| Synthetic metrics, tables, docs, and warehouse fixtures | `ds_agent/synthetic_data.py:10-1043` |

## 9. Current Prototype Boundaries

The architecture is real, but some backends are still prototype implementations.

- retrieval in `DSKBMemoryProvider` is token overlap over synthetic docs, not a
  production hybrid search stack
- warehouse execution is synthetic in-memory data, not a real warehouse
- standalone question decomposition is hardcoded in `DSAgentPrototype`
- dashboard and experiment sources are synthetic fixtures
- real Lark recall depends on credentials and configured containers
- `DSRuntimeStore` is intentionally process-local, so active runs do not survive
  process restart
- memory writes during a session do not change the frozen snapshot already loaded
  into that session

These are not accidents. They keep the control flow stable while allowing each
backend to be replaced later without changing the architecture.

## 10. One-Minute Explanation

If you need to explain DS Agent quickly, use this:

```text
DS Agent is a Hermes-based analytics workflow. It first reconstructs a
Business Intent Object from the user's question, then mints a turn-scoped
context token only if feature, metric, and time window are resolved safely.
That token is required before any warehouse plan can be validated. The agent
combines a frozen long-term memory snapshot, temporary DS/Lark recall, and
current-turn working memory to answer the question. It resolves metrics through
the catalog, validates structured plans, executes only by validated query
handle, gathers dashboard/experiment/Lark evidence, and synthesizes a final
answer. It saves only redacted traces and compact durable conclusions, not raw
warehouse rows. In Hermes mode, `/ds` runs on a dedicated DS lane with DS-only
toolsets and a trimmed system prompt so it behaves like a focused analytics
agent rather than a generic chat agent.
```
