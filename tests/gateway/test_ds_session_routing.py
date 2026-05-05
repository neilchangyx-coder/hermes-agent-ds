from __future__ import annotations

from datetime import datetime
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import gateway.run as gateway_run
from gateway.config import Platform
from gateway.platforms.base import MessageEvent
from gateway.session import SessionEntry, SessionSource, build_session_key


def _make_source(chat_id: str = "oc_room_1") -> SessionSource:
    return SessionSource(
        platform=Platform.FEISHU,
        chat_id=chat_id,
        chat_type="dm",
        user_id="ou_demo",
        user_name="Analyst",
    )


def _make_event(text: str, *, chat_id: str = "oc_room_1") -> MessageEvent:
    return MessageEvent(
        text=text,
        source=_make_source(chat_id=chat_id),
    )


def _make_runner():
    runner = object.__new__(gateway_run.GatewayRunner)
    runner.config = SimpleNamespace(
        group_sessions_per_user=True,
        thread_sessions_per_user=False,
    )
    runner._running_agents = {}
    runner._pending_ds_clarifications = {}
    runner._agent_cache = {}
    runner._agent_cache_lock = None
    runner._evict_cached_agent = MagicMock()
    runner.session_store = MagicMock()
    runner.session_store._generate_session_key.side_effect = lambda source: build_session_key(
        source,
        group_sessions_per_user=True,
        thread_sessions_per_user=False,
    )
    runner._session_key_for_source = gateway_run.GatewayRunner._session_key_for_source.__get__(
        runner, gateway_run.GatewayRunner
    )
    runner._apply_ds_session_routing = gateway_run.GatewayRunner._apply_ds_session_routing.__get__(
        runner, gateway_run.GatewayRunner
    )
    runner._get_session_entry_for_event = gateway_run.GatewayRunner._get_session_entry_for_event.__get__(
        runner, gateway_run.GatewayRunner
    )
    return runner


def test_apply_ds_session_routing_marks_explicit_ds_command(monkeypatch):
    monkeypatch.setattr(gateway_run, "_load_gateway_config", lambda: {})
    runner = _make_runner()
    event = _make_event("/ds Why did GMV drop last week?")

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"
    assert getattr(event, "_force_new_gateway_session", False) is True


def test_apply_ds_session_routing_keeps_recap_command_on_prior_ds_lane(monkeypatch):
    monkeypatch.setattr(gateway_run, "_load_gateway_config", lambda: {})
    runner = _make_runner()
    event = _make_event("/ds summarize our previous chat")

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"
    assert getattr(event, "_force_new_gateway_session", False) is False


def test_apply_ds_session_routing_marks_bound_feishu_chat(monkeypatch):
    monkeypatch.setattr(
        gateway_run,
        "_load_gateway_config",
        lambda: {"feishu": {"ds_bindings": ["chat:oc_bound_room"]}},
    )
    runner = _make_runner()
    event = _make_event("Show me the checkout conversion change.", chat_id="oc_bound_room")

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"
    assert getattr(event, "_force_new_gateway_session", False) is False


def test_apply_ds_session_routing_reuses_ds_lane_while_run_is_active(monkeypatch):
    monkeypatch.setattr(gateway_run, "_load_gateway_config", lambda: {})
    runner = _make_runner()
    event = _make_event("/stop")
    runner._running_agents["agent:main:feishu:dm:oc_room_1:ds"] = object()

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"


def test_apply_ds_session_routing_reuses_ds_lane_for_pending_clarification(monkeypatch):
    monkeypatch.setattr(gateway_run, "_load_gateway_config", lambda: {})
    runner = _make_runner()
    event = _make_event("last week")
    runner._pending_ds_clarifications["agent:main:feishu:dm:oc_room_1"] = time.monotonic() + 60

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"
    assert getattr(event, "_force_ds_followup", False) is True
    assert "agent:main:feishu:dm:oc_room_1" not in runner._pending_ds_clarifications


def test_apply_ds_session_routing_reuses_ds_lane_for_pending_clarification_with_ds_command(monkeypatch):
    monkeypatch.setattr(gateway_run, "_load_gateway_config", lambda: {})
    runner = _make_runner()
    event = _make_event("/ds last week")
    runner._pending_ds_clarifications["agent:main:feishu:dm:oc_room_1"] = time.monotonic() + 60

    runner._apply_ds_session_routing(event, event.source)

    assert getattr(event.source, "_session_key_suffix", "") == "ds"
    assert getattr(event, "_force_ds_followup", False) is True
    assert getattr(event, "_force_new_gateway_session", False) is False
    assert "agent:main:feishu:dm:oc_room_1" not in runner._pending_ds_clarifications


def test_get_session_entry_for_event_forces_new_ds_session():
    runner = _make_runner()
    source = _make_source()
    source._session_key_suffix = "ds"
    event = MessageEvent(text="question", source=source)
    event._force_new_gateway_session = True
    expected_entry = SessionEntry(
        session_key="agent:main:feishu:dm:oc_room_1:ds",
        session_id="sid_123",
        created_at=datetime.now(),
        updated_at=datetime.now(),
        origin=source,
        display_name="Analyst",
        platform=Platform.FEISHU,
        chat_type="dm",
    )
    runner.session_store.get_or_create_session.return_value = expected_entry

    entry = runner._get_session_entry_for_event(event, source)

    assert entry is expected_entry
    runner._evict_cached_agent.assert_called_once_with("agent:main:feishu:dm:oc_room_1:ds")
    runner.session_store.get_or_create_session.assert_called_once_with(source, force_new=True)
