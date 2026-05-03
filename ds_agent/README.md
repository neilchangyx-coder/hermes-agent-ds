# DS Agent Prototype

This folder contains a standalone prototype of the DS Analysis Agent described in
`plans/ds-analysis-agent.md`.

The deterministic path mirrors the relevant Hermes concepts locally for offline
testing. Hermes mode integrates the DS tools with the framework while leaving
durable context retention to Hermes global memory and session history:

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
python -m ds_agent.cli --show-hermes-prompt
python -m ds_agent.cli --hermes "Why did Bundle Discount GMV drop last week?"
python -m ds_agent.cli --interactive
python -B -m ds_agent.smoke_test
python -B -m ds_agent.hybrid_smoke_test
```

The default question is:

```text
Why did Bundle Discount GMV drop last week?
```

## Prototype Assumptions

- No real data source is contacted.
- All documents, metrics, table schemas, warehouse rows, dashboard snapshots,
  experiment configs, and Lark threads are synthetic fixtures in
  `synthetic_data.py`.
- The LLM stages from the design doc are represented by deterministic Python
  code so the workflow can be smoke-tested locally.
- The "delegate_task fan-out" behavior is represented by isolated
  per-sub-question execution methods. It is sequential in this prototype.
- Caller identity defaults to `demo.ds@example.com`; removing it causes the
  warehouse tool to fail closed.
- `last week` is pinned to 2026-04-20 through 2026-04-26 so runs are stable.
- CLI `--search` seeds one demo trace when launched in a fresh process because
  this prototype does not use a persistent trace database.

## Memory Layers

See `memory_layers.md` for the full mapping. Short version:

- Layer 1 working memory: active `DSAgentPrototype.answer()` locals and
  `DSToolRuntime` state.
- Layer 2 curated snapshot: `CuratedSnapshot`, attached to each prefetch result,
  run output, and redacted trace.
- Layer 3 episodic recall: `PrototypeSessionMemory.traces` plus
  `session_search(query, caller_user_id)` in deterministic CLI mode only.
  Hermes mode uses built-in `memory` and `session_search` for durable recall.
- Layer 4 external DS KB: synthetic `DSKBMemoryProvider`, BIO construction, and
  `context_token` minting.

## CLI Search

Search retained redacted traces for the active caller:

```bash
python -m ds_agent.cli --search "returning users GMV"
python -m ds_agent.cli --caller demo.ds@example.com --search "pricing experiment"
```

Interactive mode also supports:

```text
/search returning users GMV
```

Recall is caller-scoped. A trace retained for `demo.ds@example.com` is not
returned for `other.ds@example.com`.

This search command is a local deterministic smoke-test utility. In Hermes mode,
prior DS run recall should use Hermes global memory and the built-in
`session_search` tool.

## Files

- `ds_agent.py` - deterministic DS agent orchestration and synthesis.
- `hermes_agent.py` - Hermes `AIAgent` adapter that reads local `SKILL.md`
  and enables the `ds_analysis` + `delegation` toolsets.
- `memory.py` - local stand-in for the planned `ds_kb` memory provider.
- `tools.py` - catalog, SQL validation, warehouse, side-channel, and redaction tools.
- `synthetic_data.py` - fake KB documents, schemas, metrics, and warehouse tables.
- `models.py` - dataclasses for BIOs, query plans, tool results, and runs.
- `cli.py` - runnable CLI frontend.
- `memory_layers.md` - explicit four-layer memory mapping.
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
- calls `ds_trace_get(..., persist_to_hermes_memory=true)`, which writes the
  compact `hermes_memory_entry` to Hermes built-in memory for future turns

Use this to inspect the exact prompt without making an LLM call:

```bash
python -m ds_agent.cli --show-hermes-prompt
```

## Safety Invariants Modeled

- SQL tools refuse unless the KB prefetch minted a current-turn `context_token`.
- The warehouse tool accepts only `validated_query_id`, never raw SQL.
- A validated query handle is single-use and bound to the caller identity.
- Warehouse rows are redacted before the trace is retained in memory.
- Hermes mode persists compact DS context through Hermes global memory, not
  DS-local trace storage.
- Any DS-local state is per-run capability state and should not be used for
  cross-task recall.
- The DS KB outage path is a hard refusal, not a degraded answer.

## Prototype Limitations

- Deterministic CLI traces do not persist across Python processes. One-shot
  `--search` seeds a demo trace so the local recall path is runnable.
- Hermes mode relies on Hermes memory/session history for durable recall.
- Search is token-overlap only; there is no embedding model or ranker.
- The SQL AST check is a deterministic placeholder, not a dialect parser.
- Sub-question execution is sequential, not real Hermes `delegate_task` fan-out.
- Curated snapshots are selected from small synthetic fixtures, not a real KB.
- Timestamps and ids are generated at runtime, so exact JSON output differs
  between runs.

## TODOs Before Production Hardening

- Replace synthetic fixtures with a real DS KB provider, data catalog API,
  read-only warehouse client, and side-channel service clients.
- Implement real AST equivalence checks for the warehouse dialect.
- Implement true parallel sub-agent fan-out with inherited `caller_user_id` and
  parent-minted `context_token`.
- Add an eval harness with the planned 50-question gold set.
