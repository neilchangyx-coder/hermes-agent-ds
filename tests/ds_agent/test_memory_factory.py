from __future__ import annotations

import json
from pathlib import Path

from ds_agent.ds_agent import DSAgentPrototype
from ds_agent.hermes_agent import build_hermes_user_message
import tools.ds_agent_tool as ds_tools


def test_standalone_ds_agent_persists_history_and_lark(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_AGENT_HOME", str(tmp_path / ".ds-agent"))

    agent = DSAgentPrototype()
    run = agent.answer("Why did Bundle Discount GMV drop last week?")

    assert run.redacted_trace["trace_id"].startswith("trace_")
    assert run.reasoning_details
    assert run.workflow_steps
    assert run.workflow_steps[0]["step_no"] == 1
    assert run.workflow_steps[0]["step_name"] == "Session Setup"
    assert any(step["step_name"] == "Final Synthesis" for step in run.workflow_steps)
    assert run.redacted_trace["workflow_steps"] == run.workflow_steps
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


def test_experiment_question_infers_context_defaults_for_ds_tool():
    payload = json.loads(
        ds_tools.ds_context_build(
            "Did the exp-bundle-floor-17 experiment affect both segments equally?",
            caller_user_id="demo.ds@example.com",
        )
    )

    assert payload["ok"] is True
    assert payload["data"]["context_token"]
    bio = payload["data"]["bio"]
    assert bio["feature"] == "bundle_discount"
    assert bio["metric"] == "gmv"
    assert bio["time_window"]["label"] == "launch week vs prior week"
    assert any(str(item).startswith("Assumption:") for item in bio["conflicts"])


def test_standalone_experiment_answer_keeps_assumption_caveat(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_AGENT_HOME", str(tmp_path / ".ds-agent"))

    agent = DSAgentPrototype()
    run = agent.answer("Did the exp-bundle-floor-17 experiment affect both segments equally?")

    assert run.bio is not None
    assert run.bio.metric == "gmv"
    assert run.bio.time_window["label"] == "launch week vs prior week"
    assert any(str(item).startswith("Assumption:") for item in run.bio.conflicts)
    assert "returning user" in run.final_answer.lower()
    assert "bundle_discount" in run.final_answer.lower()
    assert "gmv" in run.final_answer.lower()
    assert any(step["step_name"] == "Sub-question SQ2 Segment" for step in run.workflow_steps)


def test_ambiguous_flash_sale_question_requires_time_window_for_ds_tool():
    payload = json.loads(
        ds_tools.ds_context_build(
            "How did the Flash Sale perform?",
            caller_user_id="demo.ds@example.com",
        )
    )

    assert payload["ok"] is False
    assert payload["refusal_reason"] == "missing_context_token"
    bio = payload["data"]["bio"]
    assert bio["feature"] == "flash_sale"
    assert bio["metric"] == "gmv"
    assert bio["time_window"] == {}
    clarify = str(payload["data"]["clarify_question"] or "").lower()
    assert "time window" in clarify
    assert "flash sale" in clarify


def test_standalone_flash_sale_answer_asks_to_clarify_time_window(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_AGENT_HOME", str(tmp_path / ".ds-agent"))

    agent = DSAgentPrototype()
    run = agent.answer("How did the Flash Sale perform?")

    assert run.bio is not None
    assert run.bio.feature == "flash_sale"
    assert run.bio.metric == "gmv"
    assert run.bio.time_window == {}
    assert "time window" in run.final_answer.lower()
    assert "flash sale" in run.final_answer.lower()
    assert any(step["step_name"] == "Context Gate" and step["status"] == "refused" for step in run.workflow_steps)


def test_fresh_analysis_prompt_discourages_session_search_substitution():
    prompt = build_hermes_user_message(
        "Did the exp-bundle-floor-17 experiment affect both segments equally?",
        caller_user_id="demo.ds@example.com",
    )

    assert "Do not use `session_search` as a substitute for fresh DS analysis" in prompt
    assert "If `ds_context_build` returns no `context_token` because `time_window` is unresolved" in prompt
