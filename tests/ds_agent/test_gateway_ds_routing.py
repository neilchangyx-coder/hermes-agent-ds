from __future__ import annotations

from dataclasses import dataclass
import json

from ds_agent.hermes_agent import (
    DEFAULT_HERMES_TOOLSETS,
    DS_GATEWAY_SESSION_SUFFIX,
    append_ds_workflow_log,
    format_ds_workflow_step_line,
    resolve_gateway_ds_routing,
    resolve_gateway_ds_session_policy,
)


@dataclass
class _Platform:
    value: str


@dataclass
class _Source:
    platform: _Platform
    chat_id: str = ""
    thread_id: str = ""
    user_id: str = ""
    user_id_alt: str = ""
    user_name: str = ""

def test_gateway_ds_force_command_routes_question():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
        user_name="Analyst",
    )

    decision = resolve_gateway_ds_routing(
        question="Why did GMV drop last week?",
        source=source,
        user_config={},
        force_command=True,
    )

    assert decision.active
    assert decision.mode == "command"
    assert decision.caller_user_id == "ou_demo"
    assert tuple(DEFAULT_HERMES_TOOLSETS) == decision.enabled_toolsets
    assert "ds_context_build" in decision.user_message
    assert "Why did GMV drop last week?" in decision.user_message
    assert decision.session_suffix == DS_GATEWAY_SESSION_SUFFIX
    assert decision.force_new_session is True
    assert decision.request_overrides is None


def test_gateway_ds_feishu_chat_binding_routes_without_command():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_bound_room",
        thread_id="",
        user_id_alt="on_union_user",
    )
    user_config = {
        "feishu": {
            "ds_bindings": ["chat:oc_bound_room"],
        }
    }

    decision = resolve_gateway_ds_routing(
        question="Show me the checkout conversion change.",
        source=source,
        user_config=user_config,
        force_command=False,
    )

    assert decision.active
    assert decision.mode == "binding"
    assert decision.caller_user_id == "on_union_user"
    assert "Show me the checkout conversion change." in decision.user_message
    assert decision.session_suffix == DS_GATEWAY_SESSION_SUFFIX
    assert decision.force_new_session is False


def test_gateway_ds_binding_ignores_other_platforms():
    source = _Source(
        platform=_Platform("telegram"),
        chat_id="oc_bound_room",
        user_id="tg_user",
    )
    user_config = {
        "feishu": {
            "ds_bindings": ["chat:oc_bound_room"],
        }
    }

    decision = resolve_gateway_ds_routing(
        question="Why did GMV drop last week?",
        source=source,
        user_config=user_config,
        force_command=False,
    )

    assert not decision.active


def test_gateway_ds_session_policy_for_command_starts_fresh_lane():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
    )

    policy = resolve_gateway_ds_session_policy(
        source=source,
        user_config={},
        force_command=True,
    )

    assert policy.active
    assert policy.mode == "command"
    assert policy.session_suffix == DS_GATEWAY_SESSION_SUFFIX
    assert policy.force_new_session is True


def test_gateway_ds_session_policy_for_recap_command_reuses_prior_lane():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
    )

    policy = resolve_gateway_ds_session_policy(
        source=source,
        user_config={},
        force_command=True,
        question="summarize our previous chat",
    )

    assert policy.active
    assert policy.mode == "command"
    assert policy.session_suffix == DS_GATEWAY_SESSION_SUFFIX
    assert policy.force_new_session is False


def test_gateway_ds_session_policy_for_bound_chat_is_persistent():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_bound_room",
    )

    policy = resolve_gateway_ds_session_policy(
        source=source,
        user_config={"feishu": {"ds_bindings": ["chat:oc_bound_room"]}},
        force_command=False,
    )

    assert policy.active
    assert policy.mode == "binding"
    assert policy.session_suffix == DS_GATEWAY_SESSION_SUFFIX
    assert policy.force_new_session is False


def test_gateway_ds_recap_command_routes_without_forcing_new_session():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
    )

    decision = resolve_gateway_ds_routing(
        question="summarize our previous chat",
        source=source,
        user_config={},
        force_command=True,
    )

    assert decision.active
    assert decision.mode == "command"
    assert decision.force_new_session is False
    assert "Do not call `ds_context_build`" in decision.user_message


def test_gateway_ds_followup_routes_without_forcing_new_session():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
    )

    decision = resolve_gateway_ds_routing(
        question="last week",
        source=source,
        user_config={},
        force_followup=True,
    )

    assert decision.active
    assert decision.mode == "followup"
    assert decision.force_new_session is False
    assert "direct follow-up to your previous DS clarification question" in decision.user_message


def test_gateway_ds_followup_wins_over_command_mode():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
    )

    decision = resolve_gateway_ds_routing(
        question="last week",
        source=source,
        user_config={},
        force_command=True,
        force_followup=True,
    )

    assert decision.active
    assert decision.mode == "followup"
    assert decision.force_new_session is False


def test_gateway_ds_routing_loads_ds_only_runtime_override():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
    )

    decision = resolve_gateway_ds_routing(
        question="Why did GMV drop last week?",
        source=source,
        user_config={
            "ds_agent": {
                "gateway_model": {
                    "provider": "custom",
                    "model": "gemini-2.5-pro",
                    "base_url": "https://aidp-i18ntt-sg.tiktok-row.net/api/modelhub/online/v2/crawl",
                    "api_mode": "chat_completions",
                    "max_tokens": 4096,
                    "request_overrides": {
                        "extra_body": {
                            "thinking": {
                                "include_thoughts": True,
                                "budget_tokens": 2000,
                            }
                        }
                    },
                }
            }
        },
        force_command=True,
    )

    assert decision.active
    assert decision.model == "gemini-2.5-pro"
    assert decision.runtime_overrides == {
        "provider": "custom",
        "base_url": "https://aidp-i18ntt-sg.tiktok-row.net/api/modelhub/online/v2/crawl",
        "api_mode": "chat_completions",
    }
    assert decision.max_tokens == 4096
    assert decision.request_overrides == {
        "extra_body": {
            "thinking": {
                "include_thoughts": True,
                "budget_tokens": 2000,
            }
        }
    }


def test_gateway_ds_routing_hydrates_anthropic_defaults_when_base_url_is_omitted():
    source = _Source(
        platform=_Platform("feishu"),
        chat_id="oc_room_1",
        user_id="ou_demo",
    )

    decision = resolve_gateway_ds_routing(
        question="Why did GMV drop last week?",
        source=source,
        user_config={
            "ds_agent": {
                "gateway_model": {
                    "provider": "anthropic",
                    "model": "claude-opus-4-7",
                    "api_key": "sk-ant-test",
                }
            }
        },
        force_command=True,
    )

    assert decision.active
    assert decision.model == "claude-opus-4-7"
    assert decision.runtime_overrides == {
        "provider": "anthropic",
        "base_url": "https://api.anthropic.com",
        "api_mode": "anthropic_messages",
        "api_key": "sk-ant-test",
    }


def test_append_ds_workflow_log_formats_latest_trace_steps():
    messages = [
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call_ds_trace_1",
                    "type": "function",
                    "function": {
                        "name": "ds_trace_get",
                        "arguments": "{}",
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_ds_trace_1",
            "content": json.dumps(
                {
                    "ok": True,
                    "data": {
                        "trace": {
                            "workflow_steps": [
                                {
                                    "step_no": 1,
                                    "step_name": "Context Build",
                                    "status": "completed",
                                    "detail": "Minted a context token.",
                                },
                                {
                                    "step_no": 2,
                                    "step_name": "Warehouse Query",
                                    "status": "refused",
                                    "detail": "Missing context token for warehouse access.",
                                },
                            ]
                        }
                    },
                }
            ),
        },
    ]

    response = append_ds_workflow_log("Direct Answer\nReturning users fell the most.", messages)

    assert "Workflow log:" in response
    assert "Section 1: Scope & Access" in response
    assert "01. Context Build [COMPLETED] - Minted a context token." in response
    assert "Section 2: Evidence Collection" in response
    assert "02. Warehouse Query [REFUSED] - Missing context token for warehouse access." in response


def test_append_ds_workflow_log_is_noop_without_trace():
    response = append_ds_workflow_log(
        "Direct Answer\nReturning users fell the most.",
        [{"role": "tool", "tool_call_id": "call_missing", "content": "{\"ok\": true}"}],
    )

    assert response == "Direct Answer\nReturning users fell the most."


def test_format_ds_workflow_step_line_from_tool_payload():
    payload = json.dumps(
        {
            "ok": True,
            "workflow_step": {
                "step_no": 3,
                "step_name": "Warehouse Query",
                "status": "refused",
                "detail": "Missing context token for warehouse access.",
            },
        }
    )

    assert (
        format_ds_workflow_step_line(payload)
        == "03. Warehouse Query [REFUSED] - Missing context token for warehouse access."
    )


def test_format_ds_workflow_step_line_for_skipped_memory_write():
    payload = json.dumps(
        {
            "ok": True,
            "data": {
                "trace": {
                    "workflow_steps": [
                        {
                            "step_no": 5,
                            "step_name": "Memory Write [skipped]",
                            "status": "completed",
                            "detail": "Long-term memory persistence is opt-in. Redacted trace finalized.",
                        }
                    ]
                }
            },
        }
    )

    assert (
        format_ds_workflow_step_line(payload)
        == "05. Memory Write [skipped] - Long-term memory persistence is opt-in. Redacted trace finalized."
    )


def test_append_ds_workflow_log_includes_run_context_and_memory_layers():
    messages = [
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call_ds_trace_2",
                    "type": "function",
                    "function": {
                        "name": "ds_trace_get",
                        "arguments": "{}",
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_ds_trace_2",
            "content": json.dumps(
                {
                    "ok": True,
                    "data": {
                        "trace": {
                            "ds_run_id": "dsrun_demo123",
                            "session_id": "ds_sess_demo1",
                            "turn_id": "turn_demo1",
                            "caller_user_id": "ou_demo",
                            "question": "Why did GMV drop?",
                            "workflow_steps": [
                                {
                                    "step_no": 1,
                                    "step_name": "Context Build",
                                    "status": "completed",
                                    "detail": "Reconstructed business intent.",
                                },
                                {
                                    "step_no": 2,
                                    "step_name": "Memory Write [skipped]",
                                    "status": "completed",
                                    "detail": "Layer 2 Built-in Long-term Memory skipped (opt-in). Layer 3 Session History keeps the redacted trace.",
                                },
                            ],
                        },
                        "memory_layers": {
                            "layer1_current_working_memory": {
                                "label": "Current Working Memory",
                                "status": "active",
                                "detail": "Active DS scratchpad: ds_run_id=dsrun_demo123, session_id=ds_sess_demo1, turn_id=turn_demo1, caller=ou_demo.",
                            },
                            "layer3_session_history": {
                                "label": "Session History",
                                "status": "finalized",
                                "detail": "Redacted trace finalized for session_id=ds_sess_demo1, turn_id=turn_demo1.",
                            },
                            "layer2_builtin_long_term_memory": {
                                "label": "Built-in Long-term Memory",
                                "status": "skipped",
                                "detail": "Layer 2 Built-in Long-term Memory skipped (opt-in). Layer 3 Session History keeps the redacted trace.",
                            },
                        },
                    },
                }
            ),
        },
    ]

    response = append_ds_workflow_log("Direct Answer\nReturning users fell the most.", messages)

    assert "Run context:" in response
    assert "ds_run_id=dsrun_demo123" in response
    assert "Memory routing:" in response
    assert "- Current Working Memory [ACTIVE]:" in response
    assert "- Session History [FINALIZED]:" in response
    assert "- Built-in Long-term Memory [SKIPPED]:" in response
    assert "Section 5: Memory Layers" in response
