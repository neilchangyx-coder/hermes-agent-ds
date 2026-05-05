from __future__ import annotations

import json

from ds_agent.runtime_store import DSRuntimeStore
import tools.ds_agent_tool as ds_tools


def test_ds_runtime_store_honors_configured_memory_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / ".hermes"))
    monkeypatch.setattr(
        "hermes_cli.config.load_config",
        lambda: {
            "memory": {
                "memory_char_limit": 10_000,
                "user_char_limit": 1_375,
            }
        },
    )

    store = DSRuntimeStore()
    state = store.create_run(
        "Why did Bundle Discount GMV drop last week?",
        caller_user_id="demo.ds@example.com",
    )
    for idx in range(20):
        state.add_finding(
            {
                "summary": f"Finding {idx}: " + ("returning users weakened after the threshold change. " * 8),
            }
        )

    entry = store.hermes_memory_entry(state.ds_run_id)
    # Compact format should keep entries well under the 2200-char default limit
    assert len(entry) < 2_200
    assert "DS run:" in entry

    result = store.persist_to_hermes_memory(state.ds_run_id)

    assert result["success"] is True


def test_ds_tool_trace_contains_numbered_workflow_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / ".hermes"))
    monkeypatch.setattr(
        ds_tools.STORE,
        "persist_to_hermes_memory",
        lambda _ds_run_id: (_ for _ in ()).throw(AssertionError("memory persistence should be opt-in")),
    )

    context = json.loads(
        ds_tools.ds_context_build(
            "Why did Bundle Discount GMV drop last week?",
            caller_user_id="demo.ds@example.com",
        )
    )
    assert context["ok"] is True
    assert context["workflow_step"]["step_no"] == 1
    assert context["workflow_step"]["step_name"] == "Context Build"
    assert context["data"]["session_id"].startswith("ds_sess_")
    assert context["data"]["turn_id"].startswith("turn_")

    ds_run_id = context["data"]["ds_run_id"]
    trace = json.loads(
        ds_tools.ds_trace_get(
            ds_run_id,
            final_answer="Returning users explain the drop.",
        )
    )

    assert trace["workflow_step"]["step_name"] == "Trace Finalization"
    steps = trace["data"]["trace"]["workflow_steps"]
    assert steps
    assert steps[0]["step_no"] == 1
    assert steps[0]["step_name"] == "Context Build"
    assert any(step["step_name"] == "Trace Finalization" for step in steps)
    assert any(step["step_name"] == "Memory Write [skipped]" for step in steps)
    assert trace["data"]["hermes_memory_result"]["success"] is True
    assert trace["data"]["hermes_memory_result"]["skipped"] is True
    assert "opt-in" in trace["data"]["hermes_memory_result"]["message"]
    assert trace["data"]["memory_layers"]["layer1_current_working_memory"]["status"] == "active"
    assert trace["data"]["memory_layers"]["layer3_session_history"]["status"] == "finalized"
    assert trace["data"]["memory_layers"]["layer2_builtin_long_term_memory"]["status"] == "skipped"
    assert "capacity" not in json.dumps(trace).lower()
    assert not (tmp_path / ".hermes" / "memories" / "MEMORY.md").exists()


def test_ds_tool_trace_can_explicitly_persist_to_hermes_memory(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / ".hermes"))

    context = json.loads(
        ds_tools.ds_context_build(
            "Why did Bundle Discount GMV drop last week?",
            caller_user_id="demo.ds@example.com",
        )
    )
    ds_run_id = context["data"]["ds_run_id"]

    trace = json.loads(
        ds_tools.ds_trace_get(
            ds_run_id,
            final_answer="Returning users explain the drop.",
            persist_to_hermes_memory=True,
        )
    )

    assert trace["ok"] is True
    assert trace["data"]["hermes_memory_result"]["success"] is True
    assert trace["data"]["hermes_memory_result"].get("skipped") is not True
    assert any(
        step["step_name"] == "Memory Write [written]"
        for step in trace["data"]["trace"]["workflow_steps"]
    )
    memory_file = tmp_path / ".hermes" / "memories" / "MEMORY.md"
    assert memory_file.exists()
    assert "DS run:" in memory_file.read_text(encoding="utf-8")
