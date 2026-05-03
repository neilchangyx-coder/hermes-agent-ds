from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import tools.ds_agent_tool as ds_tools
from ds_agent.hermes_agent import DEFAULT_HERMES_TOOLSETS, build_hermes_user_message, load_local_skill
from toolsets import resolve_toolset
from tools.registry import registry


def _loads(payload: str) -> dict:
    return json.loads(payload)


def main() -> int:
    temp_home = tempfile.TemporaryDirectory()
    old_hermes_home = os.environ.get("HERMES_HOME")
    os.environ["HERMES_HOME"] = temp_home.name

    ds_toolset = set(resolve_toolset("ds_analysis"))
    assert "ds_context_build" in ds_toolset
    assert "ds_warehouse_query" in ds_toolset
    assert registry.get_entry("ds_context_build") is not None
    assert DEFAULT_HERMES_TOOLSETS == ["ds_analysis", "delegation", "memory", "session_search"]

    skill = load_local_skill()
    assert "delegate_task" in skill
    hermes_prompt = build_hermes_user_message("Why did Bundle Discount GMV drop last week?", "demo.ds@example.com")
    assert "ds_context_build" in hermes_prompt
    assert "caller_user_id: demo.ds@example.com" in hermes_prompt

    context = _loads(
        ds_tools.ds_context_build(
            "Why did Bundle Discount GMV drop last week?",
            caller_user_id="demo.ds@example.com",
        )
    )
    assert context["ok"]
    data = context["data"]
    ds_run_id = data["ds_run_id"]
    context_token = data["context_token"]
    bio = data["bio"]
    assert context_token
    assert bio["feature"] == "bundle_discount"
    assert bio["metric"] == "gmv"

    catalog = _loads(ds_tools.ds_catalog_resolve(ds_run_id, "gmv"))
    assert catalog["ok"]

    plan = {
        "metric": "gmv",
        "table": catalog["data"]["table"],
        "dimensions": ["segment"],
        "filters": {"feature": bio["feature"]},
        "time_window": bio["time_window"],
        "comparison": "prior_period",
        "limit": 100,
    }
    validation = _loads(ds_tools.ds_sql_plan_validate(ds_run_id, plan, context_token))
    assert validation["ok"]
    assert validation["data"]["validated_query_id"].startswith("vq_")

    query = _loads(ds_tools.ds_warehouse_query(ds_run_id, validation["data"]["validated_query_id"]))
    assert query["ok"]
    assert query["data"]["rows"]

    reused = _loads(ds_tools.ds_warehouse_query(ds_run_id, validation["data"]["validated_query_id"]))
    assert not reused["ok"]
    assert reused["refusal_reason"] == "validated_query_id_already_used"

    no_context = _loads(
        ds_tools.ds_context_build(
            "Why did Bundle Discount GMV drop last week?",
            caller_user_id="demo.ds@example.com",
            kb_available=False,
        )
    )
    assert not no_context["ok"]
    assert no_context["refusal_reason"] == "missing_context_token"

    missing_identity = _loads(
        ds_tools.ds_context_build(
            "Why did Bundle Discount GMV drop last week?",
            caller_user_id="",
        )
    )
    missing_plan = dict(plan)
    missing_plan["time_window"] = missing_identity["data"]["bio"]["time_window"]
    missing_validation = _loads(
        ds_tools.ds_sql_plan_validate(
            missing_identity["data"]["ds_run_id"],
            missing_plan,
            missing_identity["data"]["context_token"],
        )
    )
    assert missing_validation["ok"]
    missing_query = _loads(ds_tools.ds_warehouse_query(missing_identity["data"]["ds_run_id"], missing_validation["data"]["validated_query_id"]))
    assert not missing_query["ok"]
    assert missing_query["refusal_reason"] == "missing_caller_identity"

    finding = {
        "sub_question_id": "sq2",
        "role": "segment_analyst",
        "status": "answered",
        "answer": "Returning users explain most of the synthetic GMV drop.",
        "sql": validation["data"]["sql"],
        "caveats": [],
        "confidence": 0.9,
    }
    recorded = _loads(ds_tools.ds_record_finding(ds_run_id, finding))
    assert recorded["ok"]
    trace = _loads(ds_tools.ds_trace_get(ds_run_id, final_answer="Returning users explain the drop."))
    assert trace["ok"]
    trace_text = json.dumps(trace)
    assert "<redacted:" in trace_text
    assert '"rows": [{' not in trace_text
    memory_entry = trace["data"]["hermes_memory_entry"]
    assert "DS Analysis Agent run summary" in memory_entry
    assert "Returning users explain most" in memory_entry
    assert "raw warehouse rows: not persisted" in memory_entry
    assert trace["data"]["memory_instruction"].startswith("This tool writes")
    assert trace["data"]["hermes_memory_result"]["success"]
    memory_file = Path(temp_home.name) / "memories" / "MEMORY.md"
    assert memory_file.exists()
    assert "DS Analysis Agent run summary" in memory_file.read_text(encoding="utf-8")

    same_caller = _loads(ds_tools.ds_session_search("returning users GMV", "demo.ds@example.com"))
    assert not same_caller["data"]["results"]
    assert "Hermes global memory" in same_caller["data"]["message"]

    print("ds_agent hybrid smoke tests passed")
    if old_hermes_home is None:
        os.environ.pop("HERMES_HOME", None)
    else:
        os.environ["HERMES_HOME"] = old_hermes_home
    temp_home.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
