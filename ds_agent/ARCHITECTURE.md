# DS Agent Architecture

This document explains the architecture of the DS Agent prototype in `ds_agent/`.
It is written so you can explain the system end to end: what each component is,
why it exists, how data moves through the agent, and how the standalone DS
prototype connects back into Hermes and Feishu.

## 1. What This Agent Is

The DS Agent is a prototype data-science analysis agent. Its job is to answer a
business analytics question such as:

```text
Why did Bundle Discount GMV drop last week?
```

To answer that, it needs to:

1. Understand the business entities in the question.
2. Retrieve product, metric, dashboard, and Lark context.
3. Convert the natural-language question into a structured analysis plan.
4. Resolve business terms like `GMV` to tables and columns.
5. Validate SQL plans before any warehouse query is allowed.
6. Execute read-only synthetic warehouse queries.
7. Gather side-channel evidence from dashboards, experiments, and Lark threads.
8. Synthesize a final answer with sources and caveats.
9. Save only safe, redacted, useful memory for future work.

The current implementation has two execution modes:

- **Standalone deterministic prototype**: `DSAgentPrototype` in
  `ds_agent/ds_agent.py` runs the whole analysis flow in Python.
- **Hermes-integrated tool mode**: `HermesDSAgent` in
  `ds_agent/hermes_agent.py` sends DS instructions into Hermes' normal
  `AIAgent` loop with the `ds_analysis` toolset enabled.

## 2. Directory Map

The important DS files are:

| File | Responsibility |
|---|---|
| `ds_agent/ds_agent.py` | Standalone orchestrator. Runs prefetch, decomposition, tool execution, synthesis, trace, and memory sync. |
| `ds_agent/hermes_agent.py` | Wrapper that runs DS analysis through Hermes `AIAgent`; also contains gateway routing helpers. |
| `ds_agent/memory.py` | DS KB prefetch layer. Retrieves docs, builds BIO, mints context tokens. |
| `ds_agent/memory_factory.py` | Standalone memory system: working memory, long-term memory, episodic history, background review. |
| `ds_agent/tools.py` | Local DS tool runtime: catalog resolution, SQL validation, warehouse query, side channels, redaction. |
| `tools/ds_agent_tool.py` | Hermes tool registrations for `ds_analysis` toolset. |
| `ds_agent/runtime_store.py` | Process-local run registry for Hermes tool mode. Stores active DS run state and capability handles. |
| `ds_agent/models.py` | Shared dataclasses: BIO, QueryPlan, Finding, AgentRun, ToolResult, etc. |
| `ds_agent/synthetic_data.py` | Synthetic documents, metric registry, warehouse tables, dashboards, experiments, Lark threads. |
| `ds_agent/lark_tool.py` | Lark side-channel abstraction. Uses real Lark if configured, otherwise synthetic fixtures. |
| `ds_agent/cli.py` | CLI entry point for standalone and Hermes-backed DS runs. |
| `toolsets.py` | Declares the `ds_analysis` toolset and lists DS tool names. |

## 3. Main Concepts

### Business Intent Object

The **Business Intent Object**, or BIO, is the structured interpretation of the
user question.

Defined in `ds_agent/models.py`:

```python
@dataclass
class BusinessIntentObject:
    feature: str | None
    metric: str | None
    time_window: dict[str, str]
    intents: list[str]
    known_context: list[str]
    conflicts: list[str]
    unresolved_entities: list[str]
    confidence: float
    source_doc_ids: list[str]
```

For:

```text
Why did Bundle Discount GMV drop last week?
```

the BIO should conceptually become:

```text
feature: bundle_discount
metric: gmv
time_window: 2026-04-20 to 2026-04-26 vs prior week
intents: diagnostic
source_doc_ids: docs that support this interpretation
confidence: high enough to proceed
```

Why it exists:

- It prevents the agent from running SQL against a vague question.
- It creates a single structured object that downstream planning, validation,
  memory, and final synthesis can all use.
- It records uncertainty through `unresolved_entities`, `conflicts`, and
  `confidence`.

### Context Token

The **context token** is a turn-scoped capability. It proves that the DS KB
successfully interpreted the question before warehouse access is allowed.

Defined in `ds_agent/models.py`:

```python
@dataclass(frozen=True)
class ContextToken:
    token: str
    session_id: str
    turn_id: str
    bio_hash: str
    created_at: datetime
```

`DSKBMemoryProvider.prefetch()` mints it only if the BIO is confident and has no
unresolved required entities:

```python
if bio.confidence < self.confidence_threshold or bio.unresolved_entities:
    clarify = "Which feature, metric, and time window should I use for this analysis?"
    return PrefetchResult(bio=bio, context_token=None, retrieved_docs=docs, curated_snapshot=snapshot, clarify_question=clarify)
```

Why it exists:

- It is a safety gate.
- It blocks warehouse access when the agent does not understand the request.
- It binds analysis to a specific `session_id` and `turn_id`, so stale tokens do
  not work.

### Validated Query ID

The **validated query ID** is another capability handle. The agent does not pass
raw SQL directly into `warehouse_query`. It first validates a structured
`QueryPlan`, then receives a `validated_query_id`.

Defined in `ds_agent/models.py`:

```python
@dataclass
class ValidatedQuery:
    validated_query_id: str
    caller_user_id: str
    context_token: str
    plan: QueryPlan
    sql: str
    created_at: datetime
    consumed: bool = False
```

Why it exists:

- Warehouse execution only accepts plans that already passed validation.
- The handle is tied to the caller identity.
- The handle is single-use through `consumed`.
- This makes it harder for an agent to bypass validation.

### Finding

A **Finding** is one sub-question result.

```python
@dataclass
class Finding:
    qid: str
    question: str
    kind: SubQuestionType
    status: Literal["answered", "partial", "refused"]
    summary: str
    evidence: list[dict[str, Any]]
    sql: str | None = None
    caveats: list[str] = field(default_factory=list)
```

The final answer is built from multiple findings.

## 4. Standalone Execution Flow

The standalone path starts in `DSAgentPrototype.answer()`:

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

The important order is:

1. Ensure a DS session exists.
2. Create a new turn ID.
3. Ask DS KB to prefetch context and build the BIO.
4. Create current working memory for this turn.
5. Build an initial raw trace.
6. Refuse if no context token exists.
7. Otherwise create a tool runtime and execute sub-questions.
8. Synthesize final answer.
9. Redact trace.
10. Sync memory and history.

### Step 1: Session and Turn

`DSAgentPrototype` maintains a `current_session_id`:

```python
def ensure_session(self) -> str:
    if not self.current_session_id:
        return self.new_session()
    return self.current_session_id

def new_session(self) -> str:
    self.current_session_id = f"ds_sess_{uuid4().hex[:8]}"
    self.memory_factory.start_session(self.current_session_id)
    return self.current_session_id
```

Why this matters:

- A session can contain multiple turns.
- Long-term memory is frozen at session boundaries.
- Each call still gets a unique `turn_id`.

### Step 2: DS KB Prefetch

`DSKBMemoryProvider.prefetch()` in `ds_agent/memory.py` does:

1. Retrieve relevant docs.
2. Build BIO.
3. Build curated snapshot.
4. Mint context token if safe.

```python
docs = self._retrieve(question)
bio = self._build_bio(question, docs)
snapshot = self._build_curated_snapshot(docs, bio)
```

Document retrieval is intentionally simple in the prototype:

```python
q_tokens = _tokenize(question)
for doc in DOCUMENTS:
    haystack = _tokenize(" ".join((doc.title, doc.body, doc.feature, " ".join(doc.entities))))
    overlap = len(q_tokens & haystack)
    recency_bonus = max(0, 45 - (REFERENCE_DATE - doc.updated_at).days) // 15
    score = overlap * 5 + recency_bonus
```

Why this design:

- It demonstrates RAG-like context reconstruction without requiring a vector DB.
- It keeps the prototype deterministic and easy to test.
- It leaves a clear replacement point for a real DS KB plugin later.

### Step 3: Working Memory

`DSMemoryFactory.begin_turn()` creates a `WorkingMemoryEnvelope`:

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

Working memory contains:

- Current question.
- Caller.
- Session and turn.
- Frozen long-term memory snapshot.
- External recall block.
- Visible reasoning notes.

Why it exists:

- It is the temporary workbench for this answer.
- It keeps current-turn state separate from durable memory.
- It records a readable trail of what the deterministic prototype did.

### Step 4: Safe Refusal

If prefetch does not mint a context token, the agent refuses:

```python
if not prefetch.context_token:
    working_memory.add_reasoning("Aborting analysis because the DS context gate did not mint a context token.")
    final = self._format_refusal(prefetch.bio, prefetch.clarify_question)
```

This produces a clarification-style response:

```text
I cannot run warehouse analysis for this turn because the DS context gate did not mint a context_token.
Unresolved: feature, metric, time_window. Which feature, metric, and time window should I use for this analysis?
```

Why this exists:

- The system should fail closed.
- It should not guess a metric or time window and run warehouse queries anyway.

### Step 5: Tool Runtime

If context is valid, the agent creates `DSToolRuntime`:

```python
runtime = DSToolRuntime(
    self.kb,
    session_id,
    turn_id,
    caller_user_id,
    lark_tool=self.memory_factory.lark_tool,
)
```

The runtime owns per-turn tool state:

```python
validated_queries: dict[str, ValidatedQuery] = field(default_factory=dict)
result_cache: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
```

Why it exists:

- Validated query handles should be local to this run.
- Warehouse result cache should not leak across callers.
- Runtime state is capability state, not long-term memory.

### Step 6: Decomposition

The prototype uses fixed decomposition:

```python
return [
    SubQuestion("sq1", f"What was {metric} for {feature} last week vs the prior week?", "descriptive"),
    SubQuestion("sq2", "Did one segment account for the change?", "diagnostic"),
    SubQuestion("sq3", "Did checkout conversion change during the same window?", "diagnostic"),
    SubQuestion("sq4", "What product or support signals changed near the inflection date?", "action", depends_on=("sq2", "sq3")),
]
```

For the example question:

- `sq1` quantifies GMV change.
- `sq2` checks segment contribution.
- `sq3` checks checkout conversion.
- `sq4` checks product/support signals.

Why this design:

- It mirrors a real DS investigation pattern.
- It demonstrates multi-step analysis without needing an LLM planner in the
  standalone path.
- In Hermes mode, this decomposition is intended to be performed by the LLM and
  `delegate_task`.

### Step 7: Catalog Resolution

For warehouse-backed sub-questions, `_execute_sub_question()` resolves metric to
catalog:

```python
table_result = runtime.catalog_resolve(metric, "metric")
```

`DSToolRuntime.catalog_resolve()` maps business terms to metric definitions:

```python
metric = METRICS.get(term)
if not metric and business_term.lower() == "gross sales":
    metric = METRICS["gmv"]
```

Why this exists:

- Business terms and warehouse schema names are not the same.
- It centralizes metric ownership, table, column, and grain.
- It handles aliases such as `gross sales` -> `gmv`.

### Step 8: SQL Plan Validation

The agent builds a structured plan:

```python
plan = build_plan(metric, table, bio.feature or "bundle_discount", bio.time_window, dimensions)
```

Then validates it:

```python
validation = runtime.sql_plan_validate(plan, context_token)
```

Validation checks:

- Context token is valid for the same session and turn.
- Time window has required fields.
- Metric exists.
- Table exists.
- Required columns exist.
- Metric belongs to the requested table.
- Limit is capped.

```python
if not self.kb.validate_context_token(context_token, self.session_id, self.turn_id):
    return ToolResult(ok=False, refusal_reason="missing_or_stale_context_token")
```

Why this exists:

- The LLM should not execute arbitrary SQL.
- Plan validation converts a proposed analysis into a controlled capability
  handle.
- This is the key safety boundary before warehouse access.

### Step 9: Warehouse Query

Warehouse execution accepts only a `validated_query_id`:

```python
result = runtime.warehouse_query(validation.data["validated_query_id"])
```

`warehouse_query()` checks:

- Caller identity exists.
- Query handle exists.
- Query handle has not been consumed.
- Caller matches.
- SQL still matches the plan/table/metric.

```python
if query.caller_user_id != self.caller_user_id:
    return ToolResult(ok=False, refusal_reason="caller_identity_mismatch")
if not self._ast_equivalent(query):
    return ToolResult(ok=False, refusal_reason="ast_mismatch")
```

Why this exists:

- It separates validation from execution.
- It prevents handle reuse and caller mismatch.
- It models production-grade data access control, even though the prototype uses
  synthetic rows.

### Step 10: Side-Channel Evidence

`sq4` collects non-warehouse evidence:

```python
experiment = runtime.experiment_get_config("exp-bundle-floor-17")
lark = runtime.lark_search_thread(bio.feature or "unknown", after="2026-04-20")
dashboard = runtime.dashboard_snapshot("dash-bundle-growth")
```

Why this exists:

- DS answers should not rely only on metric deltas.
- Product changes, support reports, dashboard notes, and experiments explain
  the mechanism behind the data movement.

### Step 11: Synthesis

`_synthesize()` creates the final answer:

```python
lines = [
    f"Question: {question}",
    "",
    "Direct answer: Bundle Discount GMV dropped in the synthetic data mainly because returning users weakened after the 2026-04-23 pricing experiment.",
    "",
    "Business Intent Object:",
    f"- feature: {bio.feature}",
    f"- metric: {bio.metric}",
    f"- time window: {bio.time_window.get('label', bio.time_window)}",
    f"- confidence: {bio.confidence}",
]
```

It includes:

- Direct answer.
- BIO.
- Sub-question summaries.
- Side-channel evidence.
- SQL used.
- Sources.
- Caveats.

Why this design:

- It makes the answer auditable.
- It shows how the conclusion was reached.
- It distinguishes direct data findings from side-channel evidence.

## 5. Memory Architecture

The standalone DS Agent has four memory layers.

| Layer | Code | Purpose |
|---|---|---|
| Layer 1: Current working memory | `WorkingMemoryEnvelope` | Temporary current-turn state. |
| Layer 2: Long-term memory | `BuiltinLongTermMemoryStore` | Compact durable facts in markdown files. |
| Layer 3: Episodic history | `SessionHistoryStore` | Searchable prior run history in SQLite. |
| Layer 4: External recall | `DSKBMemoryProvider`, `SyntheticLarkTool` | Retrieved context before or during the turn. |

### Layer 1: Current Working Memory

Defined in `memory_factory.py`:

```python
@dataclass
class WorkingMemoryEnvelope:
    session_id: str
    turn_id: str
    caller_user_id: str
    question: str
    frozen_memory_snapshot: FrozenMemorySnapshot
    external_recall_block: str
    reasoning_details: list[str] = field(default_factory=list)
```

This is discarded after the turn except for redacted pieces copied into history.

### Layer 2: Long-Term Memory

`BuiltinLongTermMemoryStore` writes to:

```text
~/.ds-agent/memory/memory.md
~/.ds-agent/memory/user.md
```

or under `DS_AGENT_HOME` if that env var is set.

The snapshot is frozen:

```python
def start_session(self, session_id: str) -> FrozenMemorySnapshot:
    self._current_session_id = session_id
    self._frozen_snapshot = self.long_term_store.load_snapshot()
    return self._frozen_snapshot
```

Why frozen snapshots matter:

- The current turn does not mutate its own memory context mid-answer.
- Future sessions can benefit from new memory.
- This mirrors Hermes prompt-cache-safe memory semantics.

### Layer 3: Episodic History

`SessionHistoryStore` writes to:

```text
~/.ds-agent/history/session_history.sqlite3
```

It stores:

- `episodes`: one row per DS turn.
- `transcript_events`: user, assistant reasoning, tool, final answer events.
- `episode_fts`: optional FTS5 search table.

Why this layer exists:

- Previous analysis runs are useful, but not all should become long-term facts.
- It supports questions like "what did we conclude last time?"
- It preserves a redacted audit trail.

### Layer 4: External Recall

External recall includes:

- DS KB docs from `DOCUMENTS`.
- Curated metric definitions.
- Synthetic or real Lark thread recall.
- Dashboard and experiment side channels.

`DSMemoryFactory.build_external_recall_block()` assembles recall text:

```python
if snapshot.memory_text:
    sections.append("```memory.md\n" + snapshot.memory_text + "\n```")
if snapshot.user_text:
    sections.append("```user.md\n" + snapshot.user_text + "\n```")
if prefetch.retrieved_docs:
    lines = ["```ds-prefetch"]
    for doc in prefetch.retrieved_docs:
        lines.append(f"- {doc.doc_id}: {doc.title} ({doc.source_url})")
```

Why this layer exists:

- The agent needs more than user text.
- It grounds the interpretation before analysis.
- It can evolve into a real DS KB or vector retrieval service later.

## 6. Redaction and Retention

Before trace persistence, raw row-shaped data is redacted:

```python
if item.get("tool") == "warehouse_query" and item.get("ok"):
    data = dict(item.get("data", {}))
    rows = data.pop("rows", [])
    data["rows"] = f"<redacted: {len(rows)} rows>"
    item["data"] = data
```

`sanitize_for_memory()` also recursively redacts:

- `rows`
- `raw_rows`
- `warehouse_rows`
- lists that look like warehouse rows
- row-like text snippets

Why this exists:

- Memory should not become a raw data warehouse.
- Trace should preserve provenance and summaries, not sensitive row payloads.
- Re-running analysis should go back through token validation and caller checks.

## 7. Hermes-Integrated Mode

The standalone deterministic agent is not the only path. `HermesDSAgent` wraps
DS behavior through the real Hermes agent loop.

The wrapper lives in `ds_agent/hermes_agent.py`:

```python
DEFAULT_HERMES_TOOLSETS = ["ds_analysis", "delegation", "memory", "session_search"]
```

It builds a user message that injects local DS skill instructions:

```python
return "\n\n".join(
    [
        "[DS Analysis Agent local skill instructions]",
        skill,
        "[Invocation]",
        f"caller_user_id: {caller_user_id}",
        f"question: {question}",
        "",
        "Run this through the Hermes coordinator pattern described above. "
        "Use `ds_context_build` first, then `delegate_task` for child analysts, "
        "then synthesize and call `ds_trace_get` with persist_to_hermes_memory=true "
        "so durable DS context lands in Hermes global memory.",
    ]
)
```

Then it creates `AIAgent`:

```python
agent = AIAgent(
    base_url=self.config.base_url,
    api_key=self.config.api_key,
    provider=self.config.provider,
    model=self.config.model,
    max_iterations=self.config.max_iterations,
    enabled_toolsets=DEFAULT_HERMES_TOOLSETS,
    quiet_mode=self.config.quiet_mode,
    platform="cli",
    user_id=caller_user_id,
    user_name=caller_user_id,
)
```

Why this path exists:

- The standalone prototype proves the architecture deterministically.
- Hermes mode lets the LLM coordinate tools, delegation, memory, and session
  search in the real agent loop.

## 8. Hermes Tool Contracts

The `ds_analysis` toolset is declared in `toolsets.py`:

```python
"ds_analysis": {
    "description": "Prototype DS analysis tools for business intent, SQL validation, synthetic warehouse execution, and redacted recall",
    "tools": [
        "ds_context_build",
        "ds_catalog_resolve",
        "ds_sql_plan_validate",
        "ds_warehouse_query",
        "ds_side_channel_lookup",
        "ds_record_finding",
        "ds_trace_get",
    ],
    "includes": []
}
```

The tools are registered in `tools/ds_agent_tool.py`.

### `ds_context_build`

Starts a DS run:

```python
state = STORE.create_run(question, caller_user_id=caller_user_id, kb_available=kb_available)
```

Returns:

- `ds_run_id`
- BIO
- curated snapshot
- context token
- retrieved doc IDs
- clarification question if unsafe

### `ds_catalog_resolve`

Maps a metric or entity to table/column metadata.

### `ds_sql_plan_validate`

Validates a structured plan and returns a `validated_query_id`.

### `ds_warehouse_query`

Executes only via `validated_query_id`.

### `ds_side_channel_lookup`

Fetches dashboard, experiment, or Lark evidence.

### `ds_record_finding`

Records a child analyst finding into the run trace.

### `ds_trace_get`

Returns the redacted DS trace and optionally persists a compact summary into
Hermes built-in memory.

```python
memory_result = STORE.persist_to_hermes_memory(ds_run_id) if persist_to_hermes_memory else {"success": False, "skipped": True}
```

## 9. Runtime Store in Hermes Mode

`DSRuntimeStore` in `runtime_store.py` is process-local state for Hermes tool
calls.

It stores `DSRunState` objects:

```python
@dataclass
class DSRunState:
    ds_run_id: str
    session_id: str
    turn_id: str
    question: str
    caller_user_id: str | None
    kb: DSKBMemoryProvider
    prefetch: PrefetchResult
    runtime: DSToolRuntime
    raw_trace: dict[str, Any]
    finalized_trace: dict[str, Any] | None = None
```

Why it exists:

- Hermes tool calls are separate function calls.
- The first tool call creates a run.
- Later tool calls need the same context token, runtime, validated query
  handles, and raw trace.
- This state is intentionally not durable; durable state belongs to Hermes
  memory/session history.

## 10. Feishu and Gateway Routing

There are two ways for gateway traffic to enter DS mode.

### Explicit Command

`resolve_gateway_ds_routing()` supports explicit `/ds <question>` command mode:

```python
if force_command:
    mode = "command"
```

### Feishu Binding

It can also activate DS mode automatically for configured Feishu chats or
threads:

```python
elif _is_feishu_ds_bound_source(source, user_config):
    mode = "binding"
```

Bindings can come from config or env:

- `FEISHU_DS_BINDINGS`
- `FEISHU_DS_CHAT_IDS`
- `FEISHU_DS_THREAD_IDS`
- `feishu.ds_bindings`
- `feishu.ds_chat_ids`
- `feishu.ds_thread_ids`

Why this exists:

- You may want every message in a specific Feishu DS analysis chat to route
  through DS mode.
- You may also want manual `/ds` command control in other chats.

Caller identity is resolved from the gateway source:

```python
for attr in ("user_id_alt", "user_id", "user_name"):
    value = str(getattr(source, attr, "") or "").strip()
    if value:
        return value
```

That caller ID is used for warehouse authorization and memory scoping.

## 11. Lark / Feishu Side Channel

`SyntheticLarkTool` has two modes:

- Synthetic fixture mode.
- Real Lark/Feishu mode when credentials and container IDs are configured.

It chooses real mode if it has:

- app ID
- app secret
- containers

```python
def using_real_backend(self) -> bool:
    return self.backend_mode != REAL_BACKEND_SYNTHETIC and self._has_real_config()
```

It reads credentials from DS-specific env vars first, then Feishu vars:

```python
app_id: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_APP_ID", "FEISHU_APP_ID"))
app_secret: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_APP_SECRET", "FEISHU_APP_SECRET"))
domain: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_DOMAIN", "FEISHU_DOMAIN", default="lark"))
```

Why this design:

- The DS agent can be demonstrated without real Lark access.
- In gateway mode, it can use the same Feishu credentials you already configured.
- It can preferentially inspect the current inbound chat/thread.

## 12. Synthetic Data Model

`synthetic_data.py` defines the fake world.

### Metric Registry

Metrics:

- `gmv` -> `fact_order_daily.gmv_usd`
- `orders` -> `fact_order_daily.orders`
- `checkout_conversion` -> `fact_funnel_daily.checkout_conversion`

### Tables

Tables:

- `fact_order_daily`
- `fact_funnel_daily`

### Documents

Documents include:

- PRD for Bundle Discount Q2 pricing experiment.
- GMV metric definition.
- Bundle growth dashboard.
- Lark support thread.
- Flash sale unrelated distractor.

### Warehouse Rows

Synthetic rows model a returning-user drop after 2026-04-23:

```python
experiment_drop = 0.72 if segment == "returning_users" and day >= date(2026, 4, 23) else 1.0
```

This makes the expected answer deterministic:

```text
Bundle Discount GMV dropped mainly because returning users weakened after the 2026-04-23 pricing experiment.
```

## 13. CLI Usage

The CLI is in `ds_agent/cli.py`.

Run default standalone example:

```bash
python -m ds_agent
```

Ask a custom question:

```bash
python -m ds_agent "Why did Bundle Discount GMV drop last week?"
```

Return JSON:

```bash
python -m ds_agent --json
```

Simulate KB outage:

```bash
python -m ds_agent --kb-down
```

Interactive mode:

```bash
python -m ds_agent -i
```

Hermes-backed mode:

```bash
python -m ds_agent --hermes "Why did Bundle Discount GMV drop last week?"
```

Print the Hermes prompt:

```bash
python -m ds_agent --show-hermes-prompt
```

## 14. How to Explain the Architecture in One Minute

Use this summary:

```text
The DS Agent is a prototype business analytics agent. It first reconstructs a
Business Intent Object from the user question using a DS KB prefetch layer. If
the feature, metric, and time window are resolved with enough confidence, it
mints a turn-scoped context token. That token is required before any SQL plan can
be validated. The agent decomposes the question into sub-questions, resolves
metrics through a catalog, validates structured SQL plans, executes read-only
warehouse queries only by validated handle, gathers dashboard/experiment/Lark
side evidence, then synthesizes an answer. It stores only redacted traces and
compact memory summaries, not raw warehouse rows. The same architecture can run
standalone deterministically or through Hermes as a tool-using agent with the
ds_analysis, delegation, memory, and session_search toolsets.
```

## 15. What to Emphasize in a Deep Explanation

When explaining every detail, emphasize these design choices:

1. **BIO before SQL**: natural language is converted to structured intent before
   analysis.
2. **Context token gate**: warehouse access is impossible without a successful
   context build.
3. **Structured plan validation**: SQL is not trusted until it passes catalog
   checks.
4. **Validated query handles**: execution uses capability handles, not arbitrary
   SQL strings.
5. **Caller-bound execution**: warehouse queries are tied to caller identity.
6. **Side-channel evidence**: dashboards, experiments, and Lark explain the why.
7. **Redaction before persistence**: raw rows are never stored as memory.
8. **Four memory layers**: working memory, long-term curated memory, episodic
   history, and external recall are intentionally separate.
9. **Standalone plus Hermes modes**: deterministic prototype for validation,
   Hermes tool mode for real agent orchestration.
10. **Feishu binding**: gateway messages can explicitly invoke `/ds` or route
    automatically from configured Feishu chats/threads.

## 16. Current Prototype Limitations

This is a prototype, so these are intentionally simplified:

- Retrieval is token-overlap, not vector search.
- SQL execution is synthetic in-memory data, not a real warehouse.
- Standalone decomposition is hardcoded, not LLM-planned.
- Side-channel dashboard and experiment data are fixtures.
- Hermes mode relies on an LLM following the DS skill instructions and tool
  contracts.
- `DSRuntimeStore` is process-local and not durable.
- Real Lark recall requires credentials and configured containers.

These limitations are useful because they make the architecture deterministic
and easy to validate before replacing individual parts with production services.

## 17. Production Evolution Path

The clean upgrade path is:

1. Replace `DSKBMemoryProvider._retrieve()` with a real KB/vector/hybrid search
   provider.
2. Replace synthetic catalog data with the real metric registry and data catalog.
3. Replace synthetic warehouse execution with a real read-only warehouse backend.
4. Keep the context-token and validated-query-handle safety model.
5. Replace fixture side channels with real dashboard, experiment, and Lark APIs.
6. Preserve redaction boundaries before trace or memory persistence.
7. Keep Hermes tool contracts stable so the agent loop does not need to know
   which backend is synthetic or production.

The important architectural idea is that each backend can become real without
changing the control flow: build context, validate plan, execute safely, collect
evidence, synthesize, redact, persist.
