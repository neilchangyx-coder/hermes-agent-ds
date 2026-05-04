from __future__ import annotations

from pathlib import Path

from ds_agent.ds_agent import DSAgentPrototype


def test_standalone_ds_agent_persists_history_and_lark(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_AGENT_HOME", str(tmp_path / ".ds-agent"))

    agent = DSAgentPrototype()
    run = agent.answer("Why did Bundle Discount GMV drop last week?")

    assert run.redacted_trace["trace_id"].startswith("trace_")
    assert run.reasoning_details
    assert "snapshot_created_at" in (run.frozen_memory_snapshot or {})

    results = agent.session_search("returning users GMV", caller_user_id="demo.ds@example.com")
    assert results
    assert results[0].trace_id == run.redacted_trace["trace_id"]

    lark = agent.lark_search("returning users confusion", feature="bundle_discount", after="2026-04-20")
    assert lark["ok"]
    assert lark["data"]["threads"]

    ds_home = Path(tmp_path / ".ds-agent")
    assert (ds_home / "memory" / "memory.md").exists()
    assert (ds_home / "history" / "session_history.sqlite3").exists()


def test_standalone_memory_snapshot_is_frozen_per_session(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_AGENT_HOME", str(tmp_path / ".ds-agent"))

    agent = DSAgentPrototype()
    first_run = agent.answer("Why did Bundle Discount GMV drop last week?")
    second_run = agent.answer("Why did Bundle Discount GMV drop last week?")

    assert isinstance(first_run.memory_flush_notes, list)
    assert second_run.session_id == first_run.session_id
    assert second_run.frozen_memory_snapshot == first_run.frozen_memory_snapshot

    new_session_id = agent.new_session()
    third_run = agent.answer("Why did Bundle Discount GMV drop last week?")
    snapshot = third_run.frozen_memory_snapshot or {}
    memory_text = snapshot.get("memory", "")

    assert third_run.session_id == new_session_id
    assert third_run.session_id != first_run.session_id
    assert "Canonical DS scope for bundle_discount" in memory_text or "Recent DS finding:" in memory_text
