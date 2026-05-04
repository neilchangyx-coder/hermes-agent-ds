from __future__ import annotations

import json
from datetime import datetime, timezone

from ds_agent.lark_tool import SyntheticLarkTool


def _clear_lark_env(monkeypatch) -> None:
    for name in (
        "DS_AGENT_LARK_MODE",
        "DS_AGENT_LARK_APP_ID",
        "DS_AGENT_LARK_APP_SECRET",
        "DS_AGENT_LARK_DOMAIN",
        "DS_AGENT_LARK_CONTAINERS",
        "DS_AGENT_LARK_CHAT_IDS",
        "FEISHU_APP_ID",
        "FEISHU_APP_SECRET",
        "FEISHU_DOMAIN",
    ):
        monkeypatch.delenv(name, raising=False)


def test_lark_tool_falls_back_to_synthetic_when_real_backend_is_unconfigured(monkeypatch):
    _clear_lark_env(monkeypatch)

    tool = SyntheticLarkTool()
    result = tool.search_threads(
        query="returning users confusion",
        feature="bundle_discount",
        after="2026-04-20",
    )

    assert result.ok
    assert result.data["provider"] == "synthetic"
    assert result.data["threads"]


def test_lark_tool_uses_real_backend_with_configured_containers(monkeypatch):
    _clear_lark_env(monkeypatch)
    monkeypatch.setenv("DS_AGENT_LARK_MODE", "real")
    monkeypatch.setenv("DS_AGENT_LARK_APP_ID", "cli_app_id")
    monkeypatch.setenv("DS_AGENT_LARK_APP_SECRET", "cli_app_secret")
    monkeypatch.setenv("DS_AGENT_LARK_DOMAIN", "lark")
    monkeypatch.setenv("DS_AGENT_LARK_CONTAINERS", "chat:oc_test_room")

    tool = SyntheticLarkTool()

    def fake_request_json(method: str, path: str, *, token: str = "", query=None, body=None):
        assert method == "GET"
        assert path == "/open-apis/im/v1/messages"
        assert token == "tenant_token"
        return {
            "code": 0,
            "data": {
                "items": [
                    {
                        "message_id": "om_root_001",
                        "msg_type": "text",
                        "create_time": str(int(datetime(2026, 4, 24, 9, 12, tzinfo=timezone.utc).timestamp() * 1000)),
                        "sender": {"name": "support-ops"},
                        "body": {
                            "content": json.dumps(
                                {
                                    "text": "Bundle discount eligibility messaging confused returning users after the experiment.",
                                }
                            )
                        },
                    },
                    {
                        "message_id": "om_reply_002",
                        "root_id": "om_root_001",
                        "msg_type": "text",
                        "create_time": str(int(datetime(2026, 4, 24, 9, 18, tzinfo=timezone.utc).timestamp() * 1000)),
                        "sender": {"name": "pricing-growth"},
                        "body": {
                            "content": json.dumps(
                                {
                                    "text": "We raised the threshold yesterday, so this looks tied to the bundle discount experiment.",
                                }
                            )
                        },
                    },
                ],
                "has_more": False,
            },
        }

    monkeypatch.setattr(tool, "_get_tenant_access_token", lambda: "tenant_token")
    monkeypatch.setattr(tool, "_request_json", fake_request_json)

    result = tool.search_threads(
        query="eligibility confusion experiment",
        feature="bundle_discount",
        after="2026-04-20",
        limit=5,
    )

    assert result.ok
    assert result.data["provider"] == "real"
    assert result.data["threads"]
    thread = result.data["threads"][0]
    assert thread["thread_id"] == "om_root_001"
    assert thread["participants"] == ["pricing-growth", "support-ops"]
    assert "eligibility messaging confused returning users" in thread["summary"]


def test_lark_tool_prefers_gateway_session_chat_and_thread(monkeypatch):
    _clear_lark_env(monkeypatch)
    monkeypatch.setenv("DS_AGENT_LARK_MODE", "real")
    monkeypatch.setenv("DS_AGENT_LARK_APP_ID", "cli_app_id")
    monkeypatch.setenv("DS_AGENT_LARK_APP_SECRET", "cli_app_secret")
    monkeypatch.setenv("HERMES_SESSION_PLATFORM", "feishu")
    monkeypatch.setenv("HERMES_SESSION_CHAT_ID", "oc_gateway_chat")
    monkeypatch.setenv("HERMES_SESSION_THREAD_ID", "omt_gateway_thread")

    tool = SyntheticLarkTool()

    assert tool.using_real_backend()
    containers = [(spec.container_type, spec.container_id) for spec in tool._containers]
    assert containers[0] == ("thread", "omt_gateway_thread")
    assert containers[1] == ("chat", "oc_gateway_chat")
