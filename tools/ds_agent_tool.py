from __future__ import annotations

import json
from typing import Any

from ds_agent.runtime_store import STORE, query_plan_from_dict
from tools.registry import registry


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True)


def _tool_error(message: str, refusal_reason: str | None = None) -> str:
    payload: dict[str, Any] = {"ok": False, "error": message}
    if refusal_reason:
        payload["refusal_reason"] = refusal_reason
    return _json(payload)


def _attach_workflow_step(payload: dict[str, Any], workflow_step: dict[str, Any] | None) -> str:
    if workflow_step:
        payload["workflow_step"] = workflow_step
    return _json(payload)


def _bio_scope_summary(bio: dict[str, Any]) -> str:
    feature = str(bio.get("feature") or "unknown")
    metric = str(bio.get("metric") or "unknown")
    time_window = bio.get("time_window") or {}
    if isinstance(time_window, dict):
        time_label = str(time_window.get("label") or time_window or "{}")
    else:
        time_label = str(time_window)
    return f"feature={feature}, metric={metric}, time_window={time_label}"


def ds_context_build(question: str, caller_user_id: str | None = None, kb_available: bool = True) -> str:
    """Create a DS run, reconstruct business intent, and mint a context token."""

    state = STORE.create_run(question, caller_user_id=caller_user_id, kb_available=kb_available)
    prefetch = state.prefetch
    bio_payload = prefetch.bio.to_dict()
    if prefetch.context_token:
        workflow_step = state.add_workflow_step(
            "Context Build",
            f"Reconstructed business intent and minted a context token for {_bio_scope_summary(bio_payload)}.",
        )
    else:
        unresolved = ", ".join(prefetch.bio.unresolved_entities) or "context unavailable"
        workflow_step = state.add_workflow_step(
            "Context Build",
            f"Did not mint a context token for {_bio_scope_summary(bio_payload)}. unresolved={unresolved}.",
            status="refused",
        )
    payload = {
        "ok": prefetch.context_token is not None,
        "data": {
            "ds_run_id": state.ds_run_id,
            "session_id": state.session_id,
            "turn_id": state.turn_id,
            "caller_user_id": state.caller_user_id,
            "bio": bio_payload,
            "curated_snapshot": prefetch.curated_snapshot.to_dict(),
            "context_token": prefetch.context_token.token if prefetch.context_token else None,
            "retrieved_doc_ids": [doc.doc_id for doc in prefetch.retrieved_docs],
            "clarify_question": prefetch.clarify_question,
        },
    }
    if not prefetch.context_token:
        payload["refusal_reason"] = "missing_context_token"
    return _attach_workflow_step(payload, workflow_step)


def _sq_tag(sub_question_id: str | None) -> str:
    if not sub_question_id:
        return ""
    return f"[{sub_question_id}] "


def ds_catalog_resolve(ds_run_id: str, business_term: str, kind: str = "metric", sub_question_id: str | None = None) -> str:
    try:
        state = STORE.require_run(ds_run_id)
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")
    result = state.runtime.catalog_resolve(business_term, kind)
    state.add_tool_event("catalog_resolve", result.to_dict())
    step_name = f"{_sq_tag(sub_question_id)}Catalog Resolve"
    if result.ok:
        workflow_step = state.add_workflow_step(
            step_name,
            f"Resolved {kind} '{business_term}' → {result.data.get('table')}::{result.data.get('column', result.data.get('name'))}.",
        )
    else:
        workflow_step = state.add_workflow_step(
            step_name,
            result.error or f"Failed to resolve {kind} '{business_term}'.",
            status="refused",
        )
    payload = result.to_dict()
    if isinstance(payload, dict):
        return _attach_workflow_step(payload, workflow_step)
    return _json({"ok": False, "error": "Invalid catalog resolve payload"})


def ds_sql_plan_validate(ds_run_id: str, plan: dict[str, Any], context_token: str | None = None, sub_question_id: str | None = None) -> str:
    try:
        state = STORE.require_run(ds_run_id)
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")
    result = state.runtime.sql_plan_validate(query_plan_from_dict(plan), context_token)
    state.add_tool_event("sql_plan_validate", result.to_dict())
    step_name = f"{_sq_tag(sub_question_id)}SQL Plan Validation"
    if result.ok:
        workflow_step = state.add_workflow_step(
            step_name,
            f"Validated {plan.get('metric')} on {plan.get('table')} → {result.data.get('validated_query_id')}.",
        )
    else:
        workflow_step = state.add_workflow_step(
            step_name,
            result.refusal_reason or result.error or "SQL plan validation failed.",
            status="refused",
        )
    payload = result.to_dict()
    if isinstance(payload, dict):
        return _attach_workflow_step(payload, workflow_step)
    return _json({"ok": False, "error": "Invalid SQL plan validation payload"})


def ds_warehouse_query(ds_run_id: str, validated_query_id: str, sub_question_id: str | None = None) -> str:
    try:
        state = STORE.require_run(ds_run_id)
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")
    result = state.runtime.warehouse_query(validated_query_id)
    state.add_tool_event("warehouse_query", result.to_dict())
    step_name = f"{_sq_tag(sub_question_id)}Warehouse Query"
    if result.ok:
        workflow_step = state.add_workflow_step(
            step_name,
            f"Queried {validated_query_id} → {result.data.get('row_count', 0)} row(s).",
        )
    else:
        workflow_step = state.add_workflow_step(
            step_name,
            result.refusal_reason or result.error or "Warehouse query failed.",
            status="refused",
        )
    payload = result.to_dict()
    if isinstance(payload, dict):
        return _attach_workflow_step(payload, workflow_step)
    return _json({"ok": False, "error": "Invalid warehouse query payload"})


def ds_side_channel_lookup(ds_run_id: str, kind: str, id_or_feature: str, after: str | None = None, sub_question_id: str | None = None) -> str:
    try:
        state = STORE.require_run(ds_run_id)
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")
    if kind == "dashboard":
        result = state.runtime.dashboard_snapshot(id_or_feature)
        tool_name = "dashboard_snapshot"
    elif kind == "experiment":
        result = state.runtime.experiment_get_config(id_or_feature)
        tool_name = "experiment_get_config"
    elif kind == "lark":
        result = state.runtime.lark_search_thread(id_or_feature, after=after)
        tool_name = "lark_search_thread"
    else:
        return _tool_error(f"Unknown side-channel kind: {kind}")
    state.add_tool_event(tool_name, result.to_dict())
    step_name = f"{_sq_tag(sub_question_id)}Side Channel Lookup"
    if result.ok:
        summary = f"Fetched {kind} side-channel evidence for '{id_or_feature}'."
        if kind == "lark":
            threads = result.data.get("threads", []) if isinstance(result.data, dict) else []
            summary = f"Fetched {len(threads)} Lark thread(s) for '{id_or_feature}'."
        workflow_step = state.add_workflow_step(step_name, summary)
    else:
        workflow_step = state.add_workflow_step(
            step_name,
            result.error or f"{kind} lookup failed for '{id_or_feature}'.",
            status="refused",
        )
    payload = result.to_dict()
    if isinstance(payload, dict):
        return _attach_workflow_step(payload, workflow_step)
    return _json({"ok": False, "error": "Invalid side-channel payload"})


def ds_record_finding(ds_run_id: str, finding: dict[str, Any]) -> str:
    try:
        state = STORE.require_run(ds_run_id)
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")
    state.add_finding(finding)
    qid = finding.get("sub_question_id") or finding.get("qid") or "unknown"
    finding_status = str(finding.get("status", "")).strip().lower() or "answered"
    workflow_step = state.add_workflow_step(
        f"[{qid}] Finding Recorded",
        f"{finding_status}.",
        status="partial" if finding_status == "partial" else "completed",
    )
    return _attach_workflow_step(
        {"ok": True, "data": {"recorded": True, "ds_run_id": ds_run_id}},
        workflow_step,
    )


def ds_trace_get(ds_run_id: str, final_answer: str | None = None, persist_to_hermes_memory: bool = False) -> str:
    try:
        state = STORE.require_run(ds_run_id)
        workflow_step = state.add_workflow_step(
            "Trace Finalization",
            "Redacting the DS trace and finalizing the active-run scratchpad.",
        )
        if final_answer:
            state.set_final_answer(final_answer)
        hermes_memory_entry = STORE.hermes_memory_entry(ds_run_id)
        memory_result = (
            STORE.persist_to_hermes_memory(ds_run_id)
            if persist_to_hermes_memory
            else {
                "success": True,
                "skipped": True,
                "persisted": False,
                "message": "Long-term memory persistence is opt-in. Redacted trace finalized.",
            }
        )
    except KeyError as exc:
        return _tool_error(str(exc), "unknown_ds_run_id")

    if memory_result.get("skipped"):
        mem_status = "skipped"
        mem_detail = str(
            memory_result.get("message")
            or "Layer 2 Built-in Long-term Memory skipped (opt-in). Layer 3 Session History keeps the redacted trace."
        )
    elif memory_result.get("success"):
        mem_status = "written"
        mem_detail = "Layer 2 Built-in Long-term Memory wrote the compact DS summary."
    else:
        mem_status = "failed"
        mem_detail = "Layer 2 Built-in Long-term Memory write failed: " + str(
            memory_result.get("error", "Long-term memory persistence failed.")
        )
    memory_layers = {
        "layer1_current_working_memory": {
            "label": "Current Working Memory",
            "status": "active",
            "detail": (
                f"Active DS scratchpad: ds_run_id={state.ds_run_id}, "
                f"session_id={state.session_id}, turn_id={state.turn_id}, "
                f"caller={state.caller_user_id or 'unknown'}."
            ),
        },
        "layer2_builtin_long_term_memory": {
            "label": "Built-in Long-term Memory",
            "status": mem_status,
            "detail": mem_detail,
        },
        "layer3_session_history": {
            "label": "Session History",
            "status": "finalized",
            "detail": (
                f"Redacted trace finalized for session_id={state.session_id}, "
                f"turn_id={state.turn_id}."
            ),
        },
    }
    state.add_workflow_step(
        f"Memory Write [{mem_status}]",
        mem_detail,
        status="completed" if mem_status in {"written", "skipped"} else "refused",
    )
    trace = STORE.record_trace(ds_run_id)

    return _attach_workflow_step(
        {
            "ok": True,
            "data": {
                "trace": trace,
                "hermes_memory_entry": hermes_memory_entry,
                "hermes_memory_result": memory_result,
                "memory_layers": memory_layers,
                "memory_instruction": (
                    "This tool always returns hermes_memory_entry, but long-term "
                    "memory persistence is opt-in. Leave persist_to_hermes_memory "
                    "false for normal DS runs. Set it to true only when the user "
                    "explicitly asks to remember/save the finding or an approved "
                    "memory-review flow authorizes it."
                ),
            },
        },
        workflow_step,
    )


def ds_session_search(query: str, caller_user_id: str) -> str:
    return _json(
        {
            "ok": True,
            "data": {
                "results": [],
                "message": (
                    "DS Agent no longer owns durable episodic recall. Use Hermes "
                    "global memory for curated domain context and the built-in "
                    "session_search tool for prior task transcripts."
                ),
                "query": query,
                "caller_user_id": caller_user_id,
            },
        }
    )


registry.register(
    name="ds_context_build",
    toolset="ds_analysis",
    schema={
        "name": "ds_context_build",
        "description": (
            "Prototype DS agent: reconstruct business intent, create a DS run, and "
            "mint a context_token before warehouse analysis. If no context_token is "
            "returned, warehouse access is blocked. If the missing scope is an "
            "unresolved time_window, ask a clarifying question instead of guessing. "
            "Only use the same ds_run_id with ds_side_channel_lookup for a "
            "clearly-labeled provisional answer when the remaining scope is already "
            "specific enough and you are not silently choosing the period."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "The user's DS analysis question."},
                "caller_user_id": {"type": "string", "description": "Human caller identity used for synthetic warehouse authorization."},
                "kb_available": {"type": "boolean", "description": "Testing flag. Set false only to simulate DS KB outage."},
            },
            "required": ["question", "caller_user_id"],
        },
    },
    handler=lambda args, **kw: ds_context_build(
        question=args.get("question", ""),
        caller_user_id=args.get("caller_user_id"),
        kb_available=args.get("kb_available", True),
    ),
)

registry.register(
    name="ds_catalog_resolve",
    toolset="ds_analysis",
    schema={
        "name": "ds_catalog_resolve",
        "description": "Resolve a business metric or entity to the synthetic catalog table and column for a DS run.",
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "business_term": {"type": "string"},
                "kind": {"type": "string", "enum": ["metric", "entity"], "default": "metric"},
                "sub_question_id": {"type": "string", "description": "Tag this call with the sub-question it serves (e.g. sq1, sq2). Shown in the workflow log."},
            },
            "required": ["ds_run_id", "business_term"],
        },
    },
    handler=lambda args, **kw: ds_catalog_resolve(
        ds_run_id=args.get("ds_run_id", ""),
        business_term=args.get("business_term", ""),
        kind=args.get("kind", "metric"),
        sub_question_id=args.get("sub_question_id"),
    ),
)

registry.register(
    name="ds_sql_plan_validate",
    toolset="ds_analysis",
    schema={
        "name": "ds_sql_plan_validate",
        "description": "Validate a structured SQL plan against the synthetic catalog and mint a validated_query_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "context_token": {"type": "string"},
                "plan": {
                    "type": "object",
                    "properties": {
                        "metric": {"type": "string"},
                        "table": {"type": "string"},
                        "dimensions": {"type": "array", "items": {"type": "string"}},
                        "filters": {"type": "object"},
                        "time_window": {"type": "object"},
                        "comparison": {"type": ["string", "null"]},
                        "limit": {"type": "integer"},
                    },
                    "required": ["metric", "table", "filters", "time_window"],
                },
                "sub_question_id": {"type": "string", "description": "Tag this call with the sub-question it serves (e.g. sq1, sq2). Shown in the workflow log."},
            },
            "required": ["ds_run_id", "context_token", "plan"],
        },
    },
    handler=lambda args, **kw: ds_sql_plan_validate(
        ds_run_id=args.get("ds_run_id", ""),
        plan=args.get("plan", {}),
        context_token=args.get("context_token"),
        sub_question_id=args.get("sub_question_id"),
    ),
)

registry.register(
    name="ds_warehouse_query",
    toolset="ds_analysis",
    schema={
        "name": "ds_warehouse_query",
        "description": "Execute a synthetic read-only warehouse query using only a validated_query_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "validated_query_id": {"type": "string"},
                "sub_question_id": {"type": "string", "description": "Tag this call with the sub-question it serves (e.g. sq1, sq2). Shown in the workflow log."},
            },
            "required": ["ds_run_id", "validated_query_id"],
        },
    },
    handler=lambda args, **kw: ds_warehouse_query(
        ds_run_id=args.get("ds_run_id", ""),
        validated_query_id=args.get("validated_query_id", ""),
        sub_question_id=args.get("sub_question_id"),
    ),
)

registry.register(
    name="ds_side_channel_lookup",
    toolset="ds_analysis",
    schema={
        "name": "ds_side_channel_lookup",
        "description": (
            "Fetch synthetic dashboard, experiment, or Lark side-channel evidence "
            "for a DS run. This is valid even when ds_context_build did not mint a "
            "context_token; use it for provisional no-SQL answers when scope is "
            "partially known."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "kind": {"type": "string", "enum": ["dashboard", "experiment", "lark"]},
                "id_or_feature": {"type": "string"},
                "after": {"type": "string", "description": "Optional lower bound date for Lark lookups."},
                "sub_question_id": {"type": "string", "description": "Tag this call with the sub-question it serves (e.g. sq4). Shown in the workflow log."},
            },
            "required": ["ds_run_id", "kind", "id_or_feature"],
        },
    },
    handler=lambda args, **kw: ds_side_channel_lookup(
        ds_run_id=args.get("ds_run_id", ""),
        kind=args.get("kind", ""),
        id_or_feature=args.get("id_or_feature", ""),
        after=args.get("after"),
        sub_question_id=args.get("sub_question_id"),
    ),
)

registry.register(
    name="ds_record_finding",
    toolset="ds_analysis",
    schema={
        "name": "ds_record_finding",
        "description": "Record a child analyst finding into the DS run trace.",
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "finding": {"type": "object"},
            },
            "required": ["ds_run_id", "finding"],
        },
    },
    handler=lambda args, **kw: ds_record_finding(args.get("ds_run_id", ""), args.get("finding", {})),
)

registry.register(
    name="ds_trace_get",
    toolset="ds_analysis",
    schema={
        "name": "ds_trace_get",
        "description": (
            "Return the redacted DS run trace and finalize the active-run DS scratchpad. "
            "By default this does not write Hermes built-in long-term memory. Set "
            "persist_to_hermes_memory=true only when the user explicitly asks to "
            "remember/save the finding or an approved memory-review flow authorizes it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "ds_run_id": {"type": "string"},
                "final_answer": {"type": "string"},
                "persist_to_hermes_memory": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "Default false. Leave false for normal DS runs so only the redacted "
                        "trace/session history is finalized. Set true only when the user "
                        "explicitly asks to remember/save the finding or an approved "
                        "memory-review flow authorizes long-term persistence."
                    ),
                },
            },
            "required": ["ds_run_id"],
        },
    },
    handler=lambda args, **kw: ds_trace_get(
        args.get("ds_run_id", ""),
        args.get("final_answer"),
        args.get("persist_to_hermes_memory", False),
    ),
)

registry.register(
    name="ds_session_search",
    toolset="ds_analysis",
    schema={
        "name": "ds_session_search",
        "description": "Deprecated compatibility shim. DS durable recall is handled by Hermes memory and built-in session_search.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "caller_user_id": {"type": "string"},
            },
            "required": ["query", "caller_user_id"],
        },
    },
    handler=lambda args, **kw: ds_session_search(args.get("query", ""), args.get("caller_user_id", "")),
)
