# DS Agent Prototype

This folder contains a standalone prototype of the DS Analysis Agent described in
`plans/ds-analysis-agent.md`.

The deterministic path mirrors the relevant Hermes concepts locally for offline
testing. The standalone mode now includes its own **memory factory** inside
`ds_agent/`, while Hermes mode still integrates the DS tools with the framework.

Standalone DS mode now supports:

- frozen long-term memory snapshots via `memory/memory.md` and `memory/user.md`
- persistent full session history in `history/session_history.sqlite3`
- pre-fetch recall blocks from the DS KB and standalone Lark search
- reasoning preservation in episodic history
- background review and post-turn memory flushing
- a dedicated standalone Lark tool with real and synthetic backends

One `DSAgentPrototype` instance now keeps a stable standalone session across
multiple turns. The frozen snapshot is refreshed only when a new session starts.

Hermes mode still keeps durable context retention in Hermes global memory and
session history:

- memory-provider prefetch with a `context_token`
- DS KB context reconstruction into a Business Intent Object
- decomposition into descriptive, diagnostic, and action sub-questions
- catalog resolution
- SQL plan validation that mints opaque `validated_query_id` handles
- warehouse execution that accepts only validated handles
- side-channel tools for dashboards, experiments, and chat threads
- curated per-turn snapshots
- redacted episodic trace storage
- caller-scoped local recall for deterministic CLI smoke tests
- Hermes global memory handoff for durable DS run summaries
- a CLI-only frontend

## Run

From the repo root:

```bash
python -m ds_agent.cli
python -m ds_agent.cli "Why did Bundle Discount GMV drop last week?"
python -m ds_agent.cli --json
python -m ds_agent.cli --kb-down
python -m ds_agent.cli --search "returning users GMV"
python -m ds_agent.cli --lark-search "returning users confusion"
python -m ds_agent.cli --show-hermes-prompt
python -m ds_agent.cli --hermes "Why did Bundle Discount GMV drop last week?"
python -m ds_agent.cli --interactive
python -B -m ds_agent.smoke_test
python -B -m ds_agent.hybrid_smoke_test
```

The standalone CLI now prints a numbered workflow log before the final answer
so you can demo the DS process step by step. `--json` includes the same data in
`workflow_steps`.

The default question is:

```text
Why did Bundle Discount GMV drop last week?
```

## Prototype Assumptions

- No real data source is contacted.
- All documents, metrics, table schemas, warehouse rows, dashboard snapshots,
  experiment configs, and Lark threads are synthetic fixtures in
  `synthetic_data.py` unless real Lark mode is configured.
- The LLM stages from the design doc are represented by deterministic Python
  code so the workflow can be smoke-tested locally.
- The "delegate_task fan-out" behavior is represented by isolated
  per-sub-question execution methods. It is sequential in this prototype.
- Caller identity defaults to `demo.ds@example.com`; removing it causes the
  warehouse tool to fail closed.
- `last week` is pinned to 2026-04-20 through 2026-04-26 so runs are stable.
- Standalone state lives under `DS_AGENT_HOME` or `~/.ds-agent/` by default.

## Memory Layers

See `memory_layers.md` for the full mapping and `memory_factory_design.md` for
the Hermes-style design notes. Short version:

- Layer 1 working memory: active `DSAgentPrototype.answer()` locals and
  `WorkingMemoryEnvelope` plus `DSToolRuntime` state.
- Layer 2 built-in long-term memory: frozen snapshots of `memory/memory.md` and
  `memory/user.md`.
- Layer 3 session history: SQLite-backed episodic recall plus `session_search`.
- Layer 4 external recall: synthetic `DSKBMemoryProvider`, curated snapshot,
  `context_token`, and standalone Lark recall blocks.

## CLI Search

Search retained redacted traces for the active caller:

```bash
python -m ds_agent.cli --search "returning users GMV"
python -m ds_agent.cli --caller demo.ds@example.com --search "pricing experiment"
```

Interactive mode also supports:

```text
/search returning users GMV
/new
```

Recall is caller-scoped. A trace retained for `demo.ds@example.com` is not
returned for `other.ds@example.com`.

Search standalone Lark threads:

```bash
python -m ds_agent.cli --lark-search "returning users confusion"
python -m ds_agent.cli --lark-feature bundle_discount --lark-after 2026-04-20 --lark-search "eligibility messaging"
```

Interactive mode also supports:

```text
/lark returning users confusion
```

## Real Lark Setup

The DS agent can use a real Lark backend for `--lark-search`, the external
recall block, and DS side-channel lookups.

Set these env vars before running the standalone DS agent:

```bash
export DS_AGENT_LARK_MODE=real
export DS_AGENT_LARK_APP_ID="<your app id>"
export DS_AGENT_LARK_APP_SECRET="<your app secret>"
export DS_AGENT_LARK_DOMAIN=lark
export DS_AGENT_LARK_CONTAINERS="chat:oc_xxx,thread:omt_xxx"
```

Notes:

- `DS_AGENT_LARK_MODE=auto` is the default. It uses the real backend only when
  credentials and target containers are configured; otherwise it falls back to
  synthetic fixtures.
- `DS_AGENT_LARK_APP_ID` / `DS_AGENT_LARK_APP_SECRET` fall back to
  `FEISHU_APP_ID` / `FEISHU_APP_SECRET`, so Hermes and standalone DS can share
  the same app credentials.
- `DS_AGENT_LARK_CONTAINERS` is required for real mode. Supported spec formats
  are `chat:<chat_id>` and `thread:<thread_id>`, comma-separated.
- When the DS agent is invoked through the Hermes Feishu/Lark gateway, the
  current inbound chat and thread are automatically added as preferred Lark
  containers for that turn.
- Non-JSON CLI output prints `provider=real` or `provider=synthetic` so you can
  confirm which backend answered the query.

## Files

- `ds_agent.py` - deterministic DS agent orchestration and synthesis.
- `hermes_agent.py` - Hermes `AIAgent` adapter that reads local `SKILL.md`
  and enables the `ds_analysis` + `delegation` toolsets.
- `memory.py` - local stand-in for the planned `ds_kb` memory provider.
- `memory_factory.py` - standalone four-layer memory factory, long-term memory,
  session history, flush logic, and background review.
- `lark_tool.py` - standalone Lark search and recall tool with real + synthetic backends.
- `tools.py` - catalog, SQL validation, warehouse, side-channel, and redaction tools.
- `synthetic_data.py` - fake KB documents, schemas, metrics, and warehouse tables.
- `models.py` - dataclasses for BIOs, query plans, tool results, and runs.
- `cli.py` - runnable CLI frontend.
- `memory_layers.md` - explicit four-layer memory mapping.
- `memory_factory_design.md` - Hermes-style memory-factory design adapted to standalone DS.
- `SKILL.md` - local copy of the Hermes coordinator skill instructions.

## Hermes Mode

The deterministic CLI path is useful for offline tests. Hermes mode exercises
the real framework loop:

```bash
python -m ds_agent.cli --hermes "Why did Bundle Discount GMV drop last week?"
```

In Hermes mode, `ds_agent/hermes_agent.py`:

- loads coordinator instructions from local `ds_agent/SKILL.md`
- creates `AIAgent` with `enabled_toolsets=["ds_analysis", "delegation", "memory", "session_search"]`
- also enables `memory` and `session_search` so durable context remains in
  Hermes rather than DS-local state
- asks the main agent to call `ds_context_build` first
- asks it to use `delegate_task` for child analysts
- lets children call the DS tool wrappers in `tools/ds_agent_tool.py`
- calls `ds_trace_get(...)` to finalize the redacted trace; by default this
  does not write Hermes built-in long-term memory
- only uses `persist_to_hermes_memory=true` when the user explicitly asks to
  remember/save the finding or an approved memory-review flow authorizes it

Use this to inspect the exact prompt without making an LLM call:

```bash
python -m ds_agent.cli --show-hermes-prompt
```

## Ask DS Questions In Lark

If Hermes is connected to Feishu/Lark through the gateway, you can now route
questions to the DS agent from chat.

On-demand command:

```text
/ds Why did Bundle Discount GMV drop last week?
```

Bound-room mode for Feishu/Lark:

```bash
export FEISHU_DS_BINDINGS="chat:oc_xxx,thread:omt_xxx"
```

Or in `config.yaml`:

```yaml
feishu:
  ds_bindings:
    - "chat:oc_xxx"
    - "thread:omt_xxx"
```

When a message arrives from one of those bound chats or threads, Hermes routes
it through the DS coordinator path automatically without requiring the `/ds`
prefix.

## Safety Invariants Modeled

- SQL tools refuse unless the KB prefetch minted a current-turn `context_token`.
- The warehouse tool accepts only `validated_query_id`, never raw SQL.
- A validated query handle is single-use and bound to the caller identity.
- Warehouse rows are redacted before the trace is retained in memory.
- External recall blocks are not treated as transcript history unless the run
  explicitly cites them in tool outputs or the final trace.
- Hermes mode persists compact DS context through Hermes global memory, not
  DS-local trace storage.
- Any DS-local state is per-run capability state and should not be used for
  cross-task recall.
- The DS KB outage path is a hard refusal, not a degraded answer.

## Prototype Limitations

- Standalone search is keyword / FTS based; there is no embedding model or
  learned reranker.
- Hermes mode still relies on Hermes memory/session history for durable recall.
- The SQL AST check is a deterministic placeholder, not a dialect parser.
- Sub-question execution is sequential, not real Hermes `delegate_task` fan-out.
- Curated snapshots are selected from small synthetic fixtures, not a real KB.
- Timestamps and ids are generated at runtime, so exact JSON output differs
  between runs.

## TODOs Before Production Hardening

- Replace synthetic fixtures with a real DS KB provider, data catalog API,
  read-only warehouse client, and the remaining side-channel service clients.
- Implement real AST equivalence checks for the warehouse dialect.
- Implement true parallel sub-agent fan-out with inherited `caller_user_id` and
  parent-minted `context_token`.
- Add an eval harness with the planned 50-question gold set.
