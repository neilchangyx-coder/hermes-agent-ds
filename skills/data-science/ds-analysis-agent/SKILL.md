---
name: ds-analysis-agent
description: "Hermes-native coordinator for the synthetic DS Analysis Agent prototype."
version: 0.1.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [data-science, analytics, sql, delegation, prototype]
    category: data-science
---

# DS Analysis Agent

Canonical local copy: `ds_agent/SKILL.md`. Keep this registered Hermes skill in
sync with that file when changing coordinator behavior.

Use this skill when the user asks an analytics question that needs business
intent reconstruction, metric/catalog lookup, SQL-style analysis, and evidence
synthesis.

This is a prototype backed by synthetic fixtures in `ds_agent/`. It should still
exercise the real Hermes orchestration pattern: one coordinator agent plus
specialized child agents via `delegate_task`.

## Coordinator Contract

You are the coordinator. Do not answer from priors. Hermes owns durable
memory and cross-task recall; DS tools own only active-run analysis state.

1. Use any recalled Hermes memory context already present in the turn. If the
   user references a prior DS run that is not in memory context, call the
   built-in `session_search` tool before starting new analysis.
2. Call `ds_context_build` before any other DS analysis tool.
3. Use the user's real question as `question`.
4. Set `caller_user_id` to a stable human identity. If the platform did not
   provide one, use `demo.ds@example.com` for prototype runs.
5. If `ds_context_build` returns no `context_token`, stop and surface the
   returned `clarify_question` or refusal reason. Do not call SQL tools.
6. If a token exists, decompose the question into 3-5 sub-questions.
7. Use `delegate_task` batch mode for child analysts. Each child prompt must
   include:
   - `ds_run_id`
   - `context_token`
   - `caller_user_id`
   - the full BIO
   - the curated snapshot
   - the specific sub-question and expected JSON output
8. Ask each child to use only DS tools for data access. Children must not invent
   rows, SQL, or sources.
9. Merge child outputs into a final answer with direct answer, BIO, child
   findings, SQL summaries, sources, and caveats.
10. Call `ds_trace_get` once at the end with the final answer and
    `persist_to_hermes_memory=true`. It returns a redacted trace,
    `hermes_memory_entry`, and `hermes_memory_result`.
11. If `hermes_memory_result.success` is false and the run produced durable
    domain context, call the built-in `memory` tool yourself:
    `memory(action="add", target="memory", content=<hermes_memory_entry>)`.
    Hermes memory is the only durable memory path for DS runs. Do not use
    DS-local state for cross-task recall.

## Child Delegation Pattern

Use flat children. Do not ask children to create more children.

When calling `delegate_task`, use `tasks` and include `toolsets: ["ds_analysis"]`
for every child task.

Default child set:

- Baseline Analyst: current period vs prior period for the primary metric.
- Segment Diagnostic Analyst: segment split for the primary metric.
- Funnel Diagnostic Analyst: checkout conversion or upstream funnel movement.
- Change Context Analyst: experiment, dashboard, and Lark/chat evidence.

If you need four children and delegation concurrency is capped at three, run the
first three children in one `delegate_task` batch and the Change Context Analyst
in a second `delegate_task` call.

## Child Output Contract

Each child must return JSON only:

```json
{
  "sub_question_id": "sq1",
  "role": "baseline_analyst",
  "status": "answered",
  "answer": "Short evidence-grounded finding.",
  "evidence": [
    {
      "source": "warehouse",
      "details": "Rows or side-channel summary used."
    }
  ],
  "sql": "SQL returned by ds_sql_plan_validate, if any.",
  "caveats": [],
  "confidence": 0.0
}
```

After each child result is available, call `ds_record_finding` with the parsed
finding object so the run trace captures the delegated analysis.

## Tool Recipes

Baseline or segment child:

1. Call `ds_catalog_resolve(ds_run_id, business_term=<metric>, kind="metric")`.
2. Build a plan object:
   - `metric`: metric from BIO, usually `gmv`
   - `table`: table returned by catalog, usually `fact_order_daily`
   - `dimensions`: `[]` for baseline, `["segment"]` for segment analysis
   - `filters`: `{"feature": <BIO feature>}`
   - `time_window`: BIO time window
   - `comparison`: `"prior_period"` if the BIO includes comparison dates
   - `limit`: `100`
3. Call `ds_sql_plan_validate(ds_run_id, plan, context_token)`.
4. Call `ds_warehouse_query(ds_run_id, validated_query_id)`.
5. Return the finding JSON.

Funnel child:

Use metric `checkout_conversion`, table `fact_funnel_daily`, dimensions
`["segment"]`, and the same feature/time window from the BIO.

Change context child:

Call:

- `ds_side_channel_lookup(ds_run_id, kind="experiment", id_or_feature="exp-bundle-floor-17")`
- `ds_side_channel_lookup(ds_run_id, kind="dashboard", id_or_feature="dash-bundle-growth")`
- `ds_side_channel_lookup(ds_run_id, kind="lark", id_or_feature=<BIO feature>, after="2026-04-20")`

Then return a JSON finding grounded only in those tool results.

## Final Answer Format

Use this structure:

- Direct answer
- Business Intent Object: feature, metric, time window, confidence
- Child findings: one bullet per child
- SQL used: query summaries or SQL strings from child results
- Sources: BIO source doc ids and side-channel source URLs
- Caveats: conflicts, missing sub-questions, or prototype limitations

## Safety Rules

- No `context_token`, no SQL.
- No `validated_query_id`, no warehouse query.
- No caller identity, warehouse tools must fail closed.
- Treat warehouse rows as transient evidence. Do not write raw rows into Hermes
  memory or any DS-local store.
- Use Hermes global memory and built-in `session_search` for prior DS context.
  DS run state is active-run only.
- If a child returns non-JSON, summarize it cautiously and mark the finding
  `partial`.
