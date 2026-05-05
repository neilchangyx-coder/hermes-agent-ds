from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from typing import Any, Mapping


LOCAL_SKILL_PATH = Path(__file__).with_name("SKILL.md")
DEFAULT_HERMES_TOOLSETS = ["ds_analysis", "delegation", "memory", "session_search"]
DEFAULT_DS_CALLER_ID = "demo.ds@example.com"
DS_GATEWAY_COMMAND = "ds"
DS_GATEWAY_SESSION_SUFFIX = "ds"
_FEISHU_PLATFORM_NAMES = {"feishu"}
_RECAP_QUERY_PATTERNS = (
    re.compile(r"^(summari[sz]e|recap|review)\s+(our\s+)?(previous|last|recent)\s+(chat|conversation|session)\b"),
    re.compile(r"^what\s+(were|did)\s+we\s+(working on|do)\s+(last time|recently)\b"),
    re.compile(r"^(continue|pick up)\b.*\b(where we left off|last time)\b"),
)


def load_local_skill() -> str:
    """Load the DS coordinator instructions from the local agent folder."""

    return LOCAL_SKILL_PATH.read_text(encoding="utf-8")


def _is_recap_like_question(question: str) -> bool:
    """Return True when the user is asking to recap prior chat state."""

    normalized = re.sub(r"\s+", " ", str(question or "").strip().lower())
    if not normalized:
        return False
    if normalized in {
        "last chat",
        "previous chat",
        "last conversation",
        "previous conversation",
        "previous session",
        "last session",
    }:
        return True
    return any(pattern.search(normalized) for pattern in _RECAP_QUERY_PATTERNS)


def build_hermes_user_message(
    question: str,
    caller_user_id: str = "demo.ds@example.com",
    *,
    followup: bool = False,
) -> str:
    skill = load_local_skill()
    if _is_recap_like_question(question):
        invocation_guidance = (
            "The user is asking for a recap of prior DS work. If the relevant "
            "turns are already present in conversation history, summarize them "
            "directly. If the loaded history only contains a recap attempt or "
            "does not include the substantive earlier DS work, call "
            "`session_search` to recover the prior session before answering. "
            "Do not call `ds_context_build` unless the user is also asking for "
            "fresh analysis."
        )
    elif followup:
        invocation_guidance = (
            "This user message is a direct follow-up to your previous DS "
            "clarification question. Use the existing DS session history to "
            "resolve missing scope from the prior turn instead of treating "
            "short replies like 'last week' as unrelated fresh questions. "
            "Once the scope is complete, continue with the normal DS "
            "coordinator pattern: `ds_context_build`, child analysis if a "
            "context token is minted, then `ds_trace_get` to finalize the "
            "redacted trace. Leave persist_to_hermes_memory=false by default."
        )
    else:
        invocation_guidance = (
            "Run this through the Hermes coordinator pattern described above. "
            "Use `ds_context_build` first, then `delegate_task` for child analysts, "
            "then synthesize and call `ds_trace_get` to finalize the redacted trace. "
            "If `ds_context_build` returns no `context_token` because `time_window` "
            "is unresolved, ask a short clarifying question instead of guessing or "
            "using `ds_side_channel_lookup` to choose a period. "
            "Leave persist_to_hermes_memory=false by default and only set it true "
            "if the user explicitly asks to remember/save the finding or an approved "
            "memory-review flow authorizes it. Do not use "
            "`session_search` as a substitute for fresh DS analysis unless the "
            "user is explicitly asking about prior DS work."
        )
    return "\n\n".join(
        [
            "[DS Analysis Agent local skill instructions]",
            skill,
            "[Invocation]",
            f"caller_user_id: {caller_user_id}",
            f"question: {question}",
            "",
            invocation_guidance,
        ]
    )


def _parse_tool_json_payload(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, str):
        return {}
    candidate = raw.strip()
    if not candidate.startswith("{"):
        return {}
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_workflow_steps(steps: Any) -> list[dict[str, Any]]:
    if not isinstance(steps, list):
        return []

    normalized: list[dict[str, Any]] = []
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, Mapping):
            continue
        try:
            step_no = int(step.get("step_no", index))
        except (TypeError, ValueError):
            step_no = index
        normalized.append(
            {
                "step_no": step_no,
                "step_name": str(step.get("step_name") or "").strip() or "Unnamed Step",
                "status": str(step.get("status") or "completed").strip().lower() or "completed",
                "detail": re.sub(r"\s+", " ", str(step.get("detail") or "")).strip(),
            }
        )
    return normalized


def extract_ds_workflow_step_from_payload(raw: Any) -> dict[str, Any]:
    """Recover the most recent DS workflow step from a single tool payload."""

    payload = _parse_tool_json_payload(raw)
    direct_step = payload.get("workflow_step")
    direct_steps = _normalize_workflow_steps([direct_step]) if isinstance(direct_step, Mapping) else []
    if direct_steps:
        return direct_steps[-1]

    data = payload.get("data") or {}
    if not isinstance(data, Mapping):
        return {}
    trace = data.get("trace") or {}
    if not isinstance(trace, Mapping):
        return {}
    steps = _normalize_workflow_steps(trace.get("workflow_steps"))
    return steps[-1] if steps else {}


def extract_ds_trace_context_from_payload(raw: Any) -> dict[str, str]:
    """Recover compact run context from a DS tool payload when available."""

    payload = _parse_tool_json_payload(raw)
    data = payload.get("data") or {}
    if not isinstance(data, Mapping):
        return {}

    trace = data.get("trace") or {}
    if isinstance(trace, Mapping):
        return {
            "ds_run_id": str(trace.get("ds_run_id") or data.get("ds_run_id") or "").strip(),
            "session_id": str(trace.get("session_id") or data.get("session_id") or "").strip(),
            "turn_id": str(trace.get("turn_id") or data.get("turn_id") or "").strip(),
            "caller_user_id": str(trace.get("caller_user_id") or data.get("caller_user_id") or "").strip(),
            "question": str(trace.get("question") or "").strip(),
        }

    return {
        "ds_run_id": str(data.get("ds_run_id") or "").strip(),
        "session_id": str(data.get("session_id") or "").strip(),
        "turn_id": str(data.get("turn_id") or "").strip(),
        "caller_user_id": str(data.get("caller_user_id") or "").strip(),
        "question": "",
    }


def extract_ds_memory_layers_from_payload(raw: Any) -> dict[str, dict[str, str]]:
    """Recover memory-layer routing details from ds_trace_get payloads."""

    payload = _parse_tool_json_payload(raw)
    data = payload.get("data") or {}
    if not isinstance(data, Mapping):
        return {}
    layers = data.get("memory_layers") or {}
    if not isinstance(layers, Mapping):
        return {}

    normalized: dict[str, dict[str, str]] = {}
    for layer_key, raw_layer in layers.items():
        if not isinstance(raw_layer, Mapping):
            continue
        normalized[str(layer_key)] = {
            "label": str(raw_layer.get("label") or "").strip(),
            "status": str(raw_layer.get("status") or "").strip(),
            "detail": str(raw_layer.get("detail") or "").strip(),
        }
    return normalized


def get_ds_workflow_section(step: Mapping[str, Any] | None) -> tuple[str, str]:
    """Map DS workflow steps into demo-friendly sections."""

    if not isinstance(step, Mapping):
        return ("misc", "Section 0: Misc")

    name = str(step.get("step_name") or "").strip().lower()
    if any(token in name for token in ("context build", "catalog resolve", "sql plan validation")):
        return ("scope", "Section 1: Scope & Access")
    if any(token in name for token in ("warehouse query", "side channel lookup")):
        return ("evidence", "Section 2: Evidence Collection")
    if "finding recorded" in name:
        return ("findings", "Section 3: Findings")
    if "trace finalization" in name:
        return ("finalization", "Section 4: Final Synthesis")
    if "memory write" in name:
        return ("memory", "Section 5: Memory Layers")
    return ("misc", "Section 0: Misc")


def format_ds_workflow_step_line(raw_or_step: Any, *, detail_limit: int = 120) -> str:
    """Format one DS workflow step for terminal/demo output."""

    if isinstance(raw_or_step, Mapping):
        steps = _normalize_workflow_steps([raw_or_step])
        step = steps[-1] if steps else {}
    else:
        step = extract_ds_workflow_step_from_payload(raw_or_step)

    if not step:
        return ""

    status = str(step.get("status") or "completed").upper()
    step_name = str(step.get("step_name") or "").strip() or "Unnamed Step"
    if step_name.startswith("Memory Write [") and step_name.endswith("]"):
        line = f"{int(step.get('step_no', 0)):02d}. {step_name}"
    else:
        line = f"{int(step.get('step_no', 0)):02d}. {step_name} [{status}]"
    detail = str(step.get("detail") or "").strip()
    if detail:
        limit = detail_limit if status in {"PARTIAL", "REFUSED", "FAILED"} else 90
        if limit > 0 and len(detail) > limit:
            detail = detail[: limit - 3].rstrip() + "..."
        line += f" - {detail}"
    return line


def extract_ds_workflow_steps(messages: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Recover the latest DS workflow steps from ds_trace_get tool output."""

    if not isinstance(messages, list):
        return []

    tool_name_by_call_id: dict[str, str] = {}
    latest_steps: list[dict[str, Any]] = []

    for message in messages:
        if not isinstance(message, Mapping):
            continue
        role = str(message.get("role") or "").strip().lower()
        if role == "assistant":
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                continue
            for tool_call in tool_calls:
                if not isinstance(tool_call, Mapping):
                    continue
                tool_call_id = str(tool_call.get("id") or "").strip()
                function = tool_call.get("function") or {}
                if not tool_call_id or not isinstance(function, Mapping):
                    continue
                tool_name = str(function.get("name") or "").strip()
                if tool_name:
                    tool_name_by_call_id[tool_call_id] = tool_name
            continue

        if role not in {"tool", "function"}:
            continue

        tool_call_id = str(message.get("tool_call_id") or "").strip()
        if not tool_call_id or tool_name_by_call_id.get(tool_call_id) != "ds_trace_get":
            continue

        payload = _parse_tool_json_payload(message.get("content"))
        data = payload.get("data") or {}
        if not isinstance(data, Mapping):
            continue
        trace = data.get("trace") or {}
        if not isinstance(trace, Mapping):
            continue
        steps = _normalize_workflow_steps(trace.get("workflow_steps"))
        if steps:
            latest_steps = steps

    return latest_steps


def extract_latest_ds_trace_payload(messages: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Recover the latest ds_trace_get tool payload from a transcript."""

    if not isinstance(messages, list):
        return {}

    tool_name_by_call_id: dict[str, str] = {}
    latest_payload: dict[str, Any] = {}

    for message in messages:
        if not isinstance(message, Mapping):
            continue
        role = str(message.get("role") or "").strip().lower()
        if role == "assistant":
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                continue
            for tool_call in tool_calls:
                if not isinstance(tool_call, Mapping):
                    continue
                tool_call_id = str(tool_call.get("id") or "").strip()
                function = tool_call.get("function") or {}
                if not tool_call_id or not isinstance(function, Mapping):
                    continue
                tool_name = str(function.get("name") or "").strip()
                if tool_name:
                    tool_name_by_call_id[tool_call_id] = tool_name
            continue

        if role not in {"tool", "function"}:
            continue

        tool_call_id = str(message.get("tool_call_id") or "").strip()
        if not tool_call_id or tool_name_by_call_id.get(tool_call_id) != "ds_trace_get":
            continue

        payload = _parse_tool_json_payload(message.get("content"))
        if payload:
            latest_payload = payload

    return latest_payload


def extract_ds_clarification_request(messages: list[dict[str, Any]] | None) -> dict[str, str]:
    """Recover a pending DS clarification request from tool output when present."""

    if not isinstance(messages, list):
        return {}

    tool_name_by_call_id: dict[str, str] = {}

    for message in messages:
        if not isinstance(message, Mapping):
            continue
        role = str(message.get("role") or "").strip().lower()
        if role == "assistant":
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                continue
            for tool_call in tool_calls:
                if not isinstance(tool_call, Mapping):
                    continue
                tool_call_id = str(tool_call.get("id") or "").strip()
                function = tool_call.get("function") or {}
                if not tool_call_id or not isinstance(function, Mapping):
                    continue
                tool_name = str(function.get("name") or "").strip()
                if tool_name:
                    tool_name_by_call_id[tool_call_id] = tool_name
            continue

        if role not in {"tool", "function"}:
            continue

        tool_call_id = str(message.get("tool_call_id") or "").strip()
        if not tool_call_id or tool_name_by_call_id.get(tool_call_id) != "ds_context_build":
            continue

        payload = _parse_tool_json_payload(message.get("content"))
        if payload.get("refusal_reason") != "missing_context_token":
            continue
        data = payload.get("data") or {}
        if not isinstance(data, Mapping):
            continue
        clarify_question = str(data.get("clarify_question") or "").strip()
        if not clarify_question:
            continue
        return {
            "clarify_question": clarify_question,
            "refusal_reason": "missing_context_token",
        }

    return {}


def format_ds_workflow_log(messages: list[dict[str, Any]] | None, *, max_steps: int = 12) -> str:
    """Format a compact, numbered workflow summary for DS gateway replies."""

    steps = extract_ds_workflow_steps(messages)
    if not steps:
        return ""

    lines = ["Workflow log:"]
    latest_payload = extract_latest_ds_trace_payload(messages)
    trace_context = extract_ds_trace_context_from_payload(json.dumps(latest_payload)) if latest_payload else {}
    if trace_context:
        context_bits = []
        if trace_context.get("ds_run_id"):
            context_bits.append(f"ds_run_id={trace_context['ds_run_id']}")
        if trace_context.get("session_id"):
            context_bits.append(f"session_id={trace_context['session_id']}")
        if trace_context.get("turn_id"):
            context_bits.append(f"turn_id={trace_context['turn_id']}")
        if trace_context.get("caller_user_id"):
            context_bits.append(f"caller={trace_context['caller_user_id']}")
        if context_bits:
            lines.append("Run context:")
            lines.append("- " + "  ".join(context_bits))

    layers = extract_ds_memory_layers_from_payload(json.dumps(latest_payload)) if latest_payload else {}
    if layers:
        lines.append("Memory routing:")
        for layer_key in (
            "layer1_current_working_memory",
            "layer3_session_history",
            "layer2_builtin_long_term_memory",
        ):
            layer = layers.get(layer_key)
            if not layer:
                continue
            label = layer.get("label") or layer_key
            status = str(layer.get("status") or "").upper()
            detail = str(layer.get("detail") or "").strip()
            line = f"- {label} [{status}]"
            if detail:
                if len(detail) > 120:
                    detail = detail[:117].rstrip() + "..."
                line += f": {detail}"
            lines.append(line)

    current_section_key = ""
    for step in steps[: max(1, max_steps)]:
        section_key, section_title = get_ds_workflow_section(step)
        if section_key != current_section_key:
            current_section_key = section_key
            lines.append(section_title)
        status = str(step.get("status") or "completed").upper()
        step_name = str(step.get("step_name") or "").strip()
        if step_name.startswith("Memory Write [") and step_name.endswith("]"):
            line = f"{int(step.get('step_no', 0)):02d}. {step_name}"
        else:
            line = f"{int(step.get('step_no', 0)):02d}. {step_name} [{status}]"
        detail = str(step.get("detail") or "").strip()
        if detail:
            if len(detail) > 120:
                detail = detail[:117].rstrip() + "..."
            line += f" - {detail}"
        lines.append(line)

    omitted = len(steps) - max(1, max_steps)
    if omitted > 0:
        lines.append(f"... {omitted} more step(s) omitted")

    return "\n".join(lines)


def append_ds_workflow_log(final_response: str, messages: list[dict[str, Any]] | None, *, max_steps: int = 12) -> str:
    """Append DS workflow steps to the visible reply when available."""

    response = str(final_response or "").strip()
    if not response or re.search(r"(?im)^workflow log:\s*$", response):
        return response

    workflow_log = format_ds_workflow_log(messages, max_steps=max_steps)
    if not workflow_log:
        return response
    return f"{response.rstrip()}\n\n{workflow_log}"


@dataclass(frozen=True)
class GatewayDSRoutingDecision:
    active: bool
    mode: str = ""
    question: str = ""
    caller_user_id: str = DEFAULT_DS_CALLER_ID
    user_message: str = ""
    enabled_toolsets: tuple[str, ...] = ()
    replace_toolsets: bool = True
    ds_mode: bool = True
    session_suffix: str = ""
    force_new_session: bool = False
    model: str = ""
    runtime_overrides: dict[str, Any] | None = None
    request_overrides: dict[str, Any] | None = None
    max_tokens: int | None = None


@dataclass(frozen=True)
class GatewayDSSessionPolicy:
    active: bool
    mode: str = ""
    session_suffix: str = ""
    force_new_session: bool = False


def resolve_gateway_ds_session_policy(
    *,
    source: Any,
    user_config: Mapping[str, Any] | None = None,
    force_command: bool = False,
    force_followup: bool = False,
    question: str = "",
) -> GatewayDSSessionPolicy:
    """Resolve DS session-lane behavior for gateway traffic.

    Explicit ``/ds`` invocations get a dedicated DS session lane and start fresh
    on every command so large coordinator prompts do not accumulate in the
    caller's regular chat transcript. Recap-style ``/ds`` requests reuse the
    prior DS lane so the model can summarize the earlier transcript. Bound
    Feishu chats/threads use the same DS lane but stay persistent across turns.
    """

    mode = ""
    if force_followup:
        mode = "followup"
    elif force_command:
        mode = "command"
    elif _is_feishu_ds_bound_source(source, user_config):
        mode = "binding"

    if not mode:
        return GatewayDSSessionPolicy(active=False)

    return GatewayDSSessionPolicy(
        active=True,
        mode=mode,
        session_suffix=DS_GATEWAY_SESSION_SUFFIX,
        force_new_session=(mode == "command" and not _is_recap_like_question(question)),
    )


def resolve_gateway_ds_routing(
    *,
    question: str,
    source: Any,
    user_config: Mapping[str, Any] | None = None,
    force_command: bool = False,
    force_followup: bool = False,
) -> GatewayDSRoutingDecision:
    """Resolve whether a gateway message should be routed through DS mode.

    Two activation paths are supported:

    - explicit `/ds <question>` command -> ``force_command=True``
    - Feishu/Lark chat or thread bindings via config / env
    """

    clean_question = str(question or "").strip()
    if not clean_question:
        return GatewayDSRoutingDecision(active=False)

    session_policy = resolve_gateway_ds_session_policy(
        source=source,
        user_config=user_config,
        force_command=force_command,
        force_followup=force_followup,
        question=clean_question,
    )
    if not session_policy.active:
        return GatewayDSRoutingDecision(active=False)

    caller_user_id = resolve_ds_caller_user_id(source)
    runtime_config = _load_gateway_ds_runtime_config(user_config)
    return GatewayDSRoutingDecision(
        active=True,
        mode=session_policy.mode,
        question=clean_question,
        caller_user_id=caller_user_id,
        user_message=build_hermes_user_message(
            clean_question,
            caller_user_id=caller_user_id,
            followup=(session_policy.mode == "followup"),
        ),
        enabled_toolsets=tuple(DEFAULT_HERMES_TOOLSETS),
        replace_toolsets=True,
        ds_mode=True,
        session_suffix=session_policy.session_suffix,
        force_new_session=session_policy.force_new_session,
        model=runtime_config.get("model", ""),
        runtime_overrides=runtime_config.get("runtime_overrides") or None,
        request_overrides=runtime_config.get("request_overrides") or None,
        max_tokens=runtime_config.get("max_tokens"),
    )


def resolve_ds_caller_user_id(source: Any) -> str:
    """Pick the most stable human identifier available from the gateway source."""

    for attr in ("user_id_alt", "user_id", "user_name"):
        value = str(getattr(source, attr, "") or "").strip()
        if value:
            return value
    return DEFAULT_DS_CALLER_ID


def _is_feishu_ds_bound_source(source: Any, user_config: Mapping[str, Any] | None) -> bool:
    platform = str(getattr(getattr(source, "platform", None), "value", getattr(source, "platform", "")) or "").lower()
    if platform not in _FEISHU_PLATFORM_NAMES:
        return False

    chat_id = str(getattr(source, "chat_id", "") or "").strip()
    thread_id = str(getattr(source, "thread_id", "") or "").strip()
    for binding_type, binding_id in _load_feishu_ds_bindings(user_config):
        if binding_type == "chat" and chat_id and chat_id == binding_id:
            return True
        if binding_type == "thread" and thread_id and thread_id == binding_id:
            return True
    return False


def _load_feishu_ds_bindings(user_config: Mapping[str, Any] | None) -> list[tuple[str, str]]:
    bindings: list[tuple[str, str]] = []
    feishu_cfg = {}
    if isinstance(user_config, Mapping):
        candidate = user_config.get("feishu") or {}
        if isinstance(candidate, Mapping):
            feishu_cfg = candidate

    for raw in _normalize_bindings_value(feishu_cfg.get("ds_bindings")):
        parsed = _parse_binding(raw)
        if parsed:
            bindings.append(parsed)

    for raw in _split_csv_env("FEISHU_DS_BINDINGS"):
        parsed = _parse_binding(raw)
        if parsed:
            bindings.append(parsed)

    for raw in _normalize_bindings_value(feishu_cfg.get("ds_chat_ids")):
        parsed = _parse_binding(f"chat:{raw}")
        if parsed:
            bindings.append(parsed)
    for raw in _split_csv_env("FEISHU_DS_CHAT_IDS"):
        parsed = _parse_binding(f"chat:{raw}")
        if parsed:
            bindings.append(parsed)

    for raw in _normalize_bindings_value(feishu_cfg.get("ds_thread_ids")):
        parsed = _parse_binding(f"thread:{raw}")
        if parsed:
            bindings.append(parsed)
    for raw in _split_csv_env("FEISHU_DS_THREAD_IDS"):
        parsed = _parse_binding(f"thread:{raw}")
        if parsed:
            bindings.append(parsed)

    deduped: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for binding in bindings:
        if binding in seen:
            continue
        seen.add(binding)
        deduped.append(binding)
    return deduped


def _normalize_bindings_value(value: Any) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _split_csv_env(name: str) -> list[str]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_binding(raw: str) -> tuple[str, str] | None:
    item = str(raw or "").strip()
    if not item:
        return None
    if ":" not in item:
        return ("chat", item)
    binding_type, binding_id = item.split(":", 1)
    binding_type = binding_type.strip().lower()
    binding_id = binding_id.strip()
    if binding_type not in {"chat", "thread"} or not binding_id:
        return None
    return (binding_type, binding_id)


def _hydrate_gateway_runtime_overrides(
    *,
    model: str,
    runtime_overrides: dict[str, Any],
) -> dict[str, Any]:
    """Fill DS runtime defaults so provider switches don't inherit stale URLs.

    The gateway first resolves the session's normal runtime from the global
    model config, then overlays DS-only overrides. If the DS config changes the
    provider but omits ``base_url`` / ``api_mode``, the previously resolved
    endpoint can bleed through. Resolve provider defaults here so the DS route
    carries a complete runtime bundle.

    Bare ``custom`` is intentionally skipped: without an explicit base URL, we
    should not silently fall back to whatever global custom endpoint happens to
    be configured.
    """

    requested_provider = str(runtime_overrides.get("provider") or "").strip()
    if not requested_provider:
        return runtime_overrides
    if requested_provider.lower() == "custom":
        return runtime_overrides

    missing_base_url = not str(runtime_overrides.get("base_url") or "").strip()
    missing_api_mode = not str(runtime_overrides.get("api_mode") or "").strip()
    if not (missing_base_url or missing_api_mode):
        return runtime_overrides

    try:
        from hermes_cli.runtime_provider import resolve_runtime_provider

        resolved = resolve_runtime_provider(
            requested=requested_provider,
            explicit_api_key=str(runtime_overrides.get("api_key") or "").strip() or None,
            explicit_base_url=str(runtime_overrides.get("base_url") or "").strip() or None,
            target_model=model or None,
        )
    except Exception:
        return runtime_overrides

    hydrated = dict(runtime_overrides)
    for key in ("provider", "base_url", "api_mode"):
        current = str(hydrated.get(key) or "").strip()
        if current:
            continue
        value = str(resolved.get(key) or "").strip()
        if value:
            hydrated[key] = value
    return hydrated


def _load_gateway_ds_runtime_config(user_config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Read optional DS-only gateway runtime overrides from config."""

    ds_cfg: Mapping[str, Any] = {}
    if isinstance(user_config, Mapping):
        candidate = user_config.get("ds_agent") or {}
        if isinstance(candidate, Mapping):
            ds_cfg = candidate

    raw_runtime = ds_cfg.get("gateway_model") or ds_cfg.get("gateway_runtime") or {}
    if not isinstance(raw_runtime, Mapping):
        raw_runtime = {}

    # Try loading from Hermes config if user_config didn't provide ds_agent section
    if not raw_runtime:
        try:
            from hermes_cli.config import load_config

            hermes_config = load_config() or {}
            ds_cfg_hermes = hermes_config.get("ds_agent") or {}
            if isinstance(ds_cfg_hermes, Mapping):
                raw_runtime = ds_cfg_hermes.get("gateway_model") or ds_cfg_hermes.get("gateway_runtime") or {}
                if not isinstance(raw_runtime, Mapping):
                    raw_runtime = {}
        except Exception:
            pass

    # Fallback: read ~/.hermes/config.yaml directly if hermes_cli is unavailable
    if not raw_runtime:
        try:
            import yaml

            try:
                from hermes_constants import get_hermes_home

                _cfg_path = get_hermes_home() / "config.yaml"
            except Exception:
                _cfg_path = Path.home() / ".hermes" / "config.yaml"
            if _cfg_path.exists():
                with open(_cfg_path) as _f:
                    _parsed = yaml.safe_load(_f) or {}
                _ds = _parsed.get("ds_agent") or {}
                if isinstance(_ds, Mapping):
                    raw_runtime = _ds.get("gateway_model") or _ds.get("gateway_runtime") or {}
                    if not isinstance(raw_runtime, Mapping):
                        raw_runtime = {}
        except Exception:
            pass

    model = str(raw_runtime.get("model") or raw_runtime.get("default") or "").strip()
    runtime_overrides: dict[str, Any] = {}
    for key in ("provider", "base_url", "api_mode", "api_key"):
        value = raw_runtime.get(key)
        if value is None:
            continue
        value = str(value).strip()
        if value:
            runtime_overrides[key] = value

    runtime_overrides = _hydrate_gateway_runtime_overrides(
        model=model,
        runtime_overrides=runtime_overrides,
    )

    max_tokens = None
    raw_max_tokens = raw_runtime.get("max_tokens")
    if raw_max_tokens is not None:
        try:
            parsed = int(raw_max_tokens)
            if parsed > 0:
                max_tokens = parsed
        except (TypeError, ValueError):
            max_tokens = None

    request_overrides = raw_runtime.get("request_overrides")
    if not isinstance(request_overrides, Mapping):
        request_overrides = {}

    return {
        "model": model,
        "runtime_overrides": runtime_overrides,
        "request_overrides": dict(request_overrides),
        "max_tokens": max_tokens,
    }


@dataclass
class HermesDSAgentConfig:
    model: str = ""
    provider: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    max_iterations: int = 60
    max_tokens: int | None = None
    quiet_mode: bool = False


class HermesDSAgent:
    """Thin adapter that runs the DS agent through Hermes' AIAgent loop."""

    def __init__(self, config: HermesDSAgentConfig | None = None):
        self.config = config or HermesDSAgentConfig()

    def answer(self, question: str, caller_user_id: str = "demo.ds@example.com") -> str:
        from run_agent import AIAgent

        agent = AIAgent(
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            provider=self.config.provider,
            model=self.config.model,
            max_iterations=self.config.max_iterations,
            max_tokens=self.config.max_tokens,
            enabled_toolsets=DEFAULT_HERMES_TOOLSETS,
            quiet_mode=self.config.quiet_mode,
            platform="cli",
            user_id=caller_user_id,
            user_name=caller_user_id,
            ds_mode=True,
        )
        return agent.chat(build_hermes_user_message(question, caller_user_id=caller_user_id))

    def run_conversation(self, question: str, caller_user_id: str = "demo.ds@example.com") -> dict[str, Any]:
        from run_agent import AIAgent

        agent = AIAgent(
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            provider=self.config.provider,
            model=self.config.model,
            max_iterations=self.config.max_iterations,
            max_tokens=self.config.max_tokens,
            enabled_toolsets=DEFAULT_HERMES_TOOLSETS,
            quiet_mode=self.config.quiet_mode,
            platform="cli",
            user_id=caller_user_id,
            user_name=caller_user_id,
            ds_mode=True,
        )
        return agent.run_conversation(build_hermes_user_message(question, caller_user_id=caller_user_id))
