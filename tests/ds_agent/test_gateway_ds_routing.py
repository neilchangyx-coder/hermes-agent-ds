from __future__ import annotations

from dataclasses import dataclass

from ds_agent.hermes_agent import (
    DEFAULT_HERMES_TOOLSETS,
    DS_GATEWAY_SESSION_SUFFIX,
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
    assert decision.model == ""
    assert decision.runtime_overrides is None
    assert decision.request_overrides is None
    assert decision.max_tokens is None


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
