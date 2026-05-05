# DS Agent Architecture Summary

This file is a graph-friendly summary of the DS agent workflow. Use it to draw
the system on a whiteboard or slide.

## 1. One-Sentence Summary

The DS agent is a Hermes-powered analytics mode: Lark/Feishu messages enter
Hermes gateway, `/ds` routes them into a DS-specific `AIAgent`, the model plans
with DS tools, code enforces safety gates, and only redacted trace/session data
is retained by default.

## 2. Main Workflow Graph

```mermaid
flowchart TD
    U[Lark / Feishu user] --> G[Hermes Gateway]
    G --> R{DS routing?}
    R -- "/ds or DS-bound chat" --> D[Hermes AIAgent ds_mode=True]
    R -- "normal chat" --> H[Normal Hermes Agent]

    D --> P[DS Coordinator Prompt<br/>ds_agent/SKILL.md]
    P --> C[ds_context_build]
    C --> BIO[Business Intent Object<br/>feature, metric, time window, intent]
    BIO --> T{context_token minted?}

    T -- "no" --> CL[Clarify or provisional side-channel answer]
    CL --> G

    T -- "yes" --> PLAN[Decompose into sub-questions]
    PLAN --> DEL[Hermes delegation workers<br/>temporary child analysts]
    DEL --> TOOLS[DS Tool Runtime]

    TOOLS --> CAT[Catalog Resolve]
    CAT --> VAL[SQL Plan Validate]
    VAL --> VQ[validated_query_id]
    VQ --> WH[Warehouse Query]
    TOOLS --> SIDE[Dashboard / Experiment / Lark side channels]

    WH --> F[Findings]
    SIDE --> F
    F --> SYN[Parent synthesis]
    SYN --> TRACE[ds_trace_get<br/>redacted trace]
    TRACE --> MEM{Remember?}
    MEM -- "default: no" --> HIST[Hermes session history / trace]
    MEM -- "explicit remember/save" --> LTM[Hermes long-term memory]
    HIST --> G
    LTM --> G
    G --> U
```

## 3. Component Boxes

### Lark / Feishu Frontend

The user talks to the bot in Lark/Feishu. `/ds` is the explicit command that
forces DS mode. A configured DS-bound chat/thread can also route messages into
DS mode automatically.

### Hermes Gateway

The gateway owns platform integration. It receives Lark/Feishu events, resolves
the chat/session/user identity, applies routing, runs the agent, and sends the
reply back.

Key code:

- `gateway/run.py`
- `ds_agent/hermes_agent.py`

### DS Routing Layer

`resolve_gateway_ds_routing()` decides whether this message should become a DS
turn. When active, it sets:

- `forced_ds_mode=True`
- `forced_replace_toolsets=True`
- `forced_enabled_toolsets=["ds_analysis", "delegation", "memory", "session_search"]`

This keeps `/ds` focused and avoids loading the full general Hermes tool surface.

### Hermes AIAgent in DS Mode

`AIAgent(ds_mode=True)` is the real runtime for `/ds`. Hermes provides the model
loop, tool calling, session history, logging, delegation, and gateway delivery.
The DS layer provides the domain instructions and tools.

Mental model:

```text
Hermes = runtime and orchestration
DS Agent = domain skill, tools, safety rules, and analytics workflow
```

### DS Coordinator Prompt

`ds_agent/SKILL.md` tells the model how to behave:

- build context first,
- do not query warehouse without a `context_token`,
- use structured DS tools,
- record findings,
- finalize with `ds_trace_get`,
- keep long-term memory persistence opt-in.

### Business Intent Object

The Business Intent Object, or BIO, turns natural language into structured
analytics scope:

- `feature`
- `metric`
- `time_window`
- `intents`
- `known_context`
- `conflicts`
- `unresolved_entities`
- `confidence`
- `source_doc_ids`

Purpose: avoid letting vague text go directly to data access.

Example:

```text
Question: Why did Bundle Discount GMV drop last week?
BIO:
- feature = bundle_discount
- metric = gmv
- time_window = last week vs prior week
- intent = diagnostic
```

### Context Token

The `context_token` is minted only when the BIO is clear enough. It proves:

```text
This question was understood for this session and turn.
```

No token means no SQL validation and no warehouse query.

### Validated Query ID

The model never sends raw SQL directly to the warehouse. It proposes a structured
query plan. `ds_sql_plan_validate` checks the metric, table, columns, time
window, limits, caller, and context token. If valid, it returns a
`validated_query_id`.

Warehouse execution accepts only:

```text
validated_query_id
```

not arbitrary SQL.

This prevents wrong-table queries, sensitive data access, prompt-injection
bypass, expensive scans, and cross-session handle reuse.

### Hermes Delegation Workers

For complex questions, the parent DS coordinator can call `delegate_task`.
Hermes creates temporary child analysts for sub-questions, for example:

- baseline metric change,
- segment diagnostics,
- funnel diagnostics,
- side-channel evidence.

The parent merges their findings into the final answer. These workers are not
permanent DS agents; they are temporary Hermes child runs.

### DS Tool Runtime

`DSToolRuntime` owns controlled execution:

- catalog lookup,
- SQL plan validation,
- synthetic warehouse query,
- dashboard/experiment/Lark side-channel lookup,
- redaction.

Key code:

- `ds_agent/tools.py`
- `tools/ds_agent_tool.py`
- `ds_agent/runtime_store.py`

## 4. Memory Flow Graph

```mermaid
flowchart TD
    Q[Current /ds question] --> WM[L1 Current Working Memory<br/>active run scratchpad]
    LTM[L2 Long-Term Memory<br/>stable facts, opt-in writes] --> WM
    SS[L3 Session History<br/>Hermes session_search, prior episodes] --> WM
    EXT[L4 External Recall<br/>DS KB, dashboard, experiment, Lark] --> WM

    WM --> ANSWER[Final answer]
    WM --> TRACE[Redacted trace]
    TRACE --> HIST[Session history by default]
    TRACE --> OPT{User says remember/save?}
    OPT -- "yes" --> LTM
    OPT -- "no" --> SKIP[Skip long-term memory write]
```

## 5. Memory Layer Summary

### L1 Current Working Memory

Temporary state for the current run:

- question,
- session/turn IDs,
- caller,
- BIO,
- context token,
- validated query handles,
- tool flow,
- findings.

This is active-run state, not durable truth.

### L2 Long-Term Memory

Curated stable memory. In Hermes `/ds`, long-term memory writes are opt-in:

```text
default persist_to_hermes_memory=false
```

The agent should write here only when the user explicitly asks to remember/save
a finding, or a future approved memory-review flow authorizes it.

### L3 Session History

Episodic memory: what happened in previous sessions. It is retrieved on demand
through `session_search`, not loaded into every prompt.

Use it for:

```text
What did we conclude last time?
Summarize previous DS work.
Continue from the prior analysis.
```

### L4 External Recall

Temporary context from DS KB, dashboards, experiments, and Lark/Feishu. It is
used to ground the current run, but should not become fake transcript history.

External recall should be fenced or clearly marked as temporary context.

## 6. Memory Pollution Protections

| Risk | Protection |
| --- | --- |
| Process noise becomes stable fact | Separate L2 curated memory from L3 session history |
| Memory changes prompt mid-session | Frozen memory snapshot semantics |
| External recall becomes fake history | Fenced temporary recall, not transcript truth |
| Raw warehouse rows leak into memory | `redacted_trace()` and `sanitize_for_memory()` |
| Subagent narrow finding becomes global truth | Child workers should not write durable memory |
| Every DS run fills stable memory | `persist_to_hermes_memory=false` by default |

## 7. Clarification Flow

If the question is underspecified, the DS agent should clarify instead of
guessing.

Example:

```text
User: /ds Why did it drop?
Agent: Which feature, metric, and time window should I use?
User: Bundle Discount GMV last week.
```

The gateway can route this as a DS follow-up when there is a pending
clarification. The follow-up should reuse the DS session lane and complete the
missing scope.

## 8. Standalone Prototype vs Hermes `/ds`

### Standalone Prototype

Runs from the terminal:

```bash
python -m ds_agent.cli "Why did Bundle Discount GMV drop last week?"
```

Uses:

- `DSAgentPrototype`,
- deterministic decomposition,
- `DSMemoryFactory`,
- local `~/.ds-agent` memory/history.

### Hermes `/ds` Mode

Runs through Lark/Feishu:

```text
/ds Why did Bundle Discount GMV drop last week?
```

Uses:

- Hermes gateway,
- `AIAgent(ds_mode=True)`,
- DS tools,
- Hermes delegation,
- Hermes session history,
- opt-in Hermes long-term memory.

This is the main user-facing agent path.

## 9. Most Important Demo Story

Use this explanation when presenting:

```text
The DS agent does not let a vague business question directly query data. It
first builds a Business Intent Object, checks that feature, metric, and time
window are clear, and only then mints a context token. That token is required
before SQL validation. SQL validation then returns a validated_query_id, and the
warehouse only accepts that handle, never raw model-written SQL.

The model is responsible for planning, decomposition, and synthesis. Code is
responsible for safety: context gates, catalog checks, validated query handles,
caller binding, and redaction.

Memory is layered so the agent can improve without polluting itself. Current
run state is temporary, session history is searchable on demand, external recall
is temporary context, and long-term memory is curated and opt-in.
```
