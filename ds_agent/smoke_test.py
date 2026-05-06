from __future__ import annotations

import os
import tempfile
from pathlib import Path

from ds_agent.ds_agent import DSAgentPrototype


def main() -> int:
    temp_home = tempfile.TemporaryDirectory()
    old_home = os.environ.get("DS_AGENT_HOME")
    os.environ["DS_AGENT_HOME"] = temp_home.name

    agent = DSAgentPrototype()
    run = agent.answer("Why did Bundle Discount GMV drop last week?")
    assert run.bio is not None
    assert run.bio.feature == "bundle_discount"
    assert run.bio.metric == "gmv"
    assert run.curated_snapshot is not None
    assert run.curated_snapshot.selected_doc_ids
    assert "gmv:fact_order_daily.gmv_usd" in run.curated_snapshot.selected_metric_defs
    assert run.redacted_trace["curated_snapshot"]["selected_doc_ids"] == run.curated_snapshot.selected_doc_ids
    assert any(finding.status == "answered" for finding in run.findings)
    assert "validated_query_id" in str(run.redacted_trace)
    assert "<redacted:" in str(run.redacted_trace)
    assert "gmv_usd" in run.final_answer
    assert run.frozen_memory_snapshot is not None
    assert "snapshot_created_at" in run.frozen_memory_snapshot
    assert isinstance(run.reasoning_details, list) and run.reasoning_details
    assert isinstance(run.memory_flush_notes, list)
    assert "external_recall_block" in run.redacted_trace
    for tool_result in run.redacted_trace["tool_results"]:
        if tool_result.get("tool") == "warehouse_query" and tool_result.get("ok"):
            assert isinstance(tool_result["data"]["rows"], str)
            assert tool_result["data"]["rows"].startswith("<redacted:")

    same_caller_results = agent.session_search("returning users GMV", caller_user_id="demo.ds@example.com")
    assert same_caller_results
    assert same_caller_results[0].trace_id == run.redacted_trace["trace_id"]

    second_run = agent.answer("Why did Bundle Discount GMV drop last week?")
    assert second_run.session_id == run.session_id
    assert second_run.frozen_memory_snapshot == run.frozen_memory_snapshot

    refreshed_session = agent.new_session()
    third_run = agent.answer("Why did Bundle Discount GMV drop last week?")
    assert third_run.session_id == refreshed_session
    assert third_run.session_id != run.session_id

    other_caller_results = agent.session_search("returning users GMV", caller_user_id="other.ds@example.com")
    assert not other_caller_results

    lark = agent.lark_search("returning users confusion", feature="bundle_discount", after="2026-04-20")
    assert lark["ok"]
    assert lark["data"]["threads"]
    assert lark["data"]["threads"][0]["thread_id"].startswith("bundle-")

    ds_home = Path(temp_home.name)
    assert (ds_home / "memory" / "memory.md").exists()
    assert (ds_home / "history" / "session_history.sqlite3").exists()

    kb_down = DSAgentPrototype()
    kb_down.kb.available = False
    refusal = kb_down.answer("Why did Bundle Discount GMV drop last week?")
    assert "context_token" in refusal.final_answer
    assert not refusal.findings

    missing_identity = DSAgentPrototype().answer("Why did Bundle Discount GMV drop last week?", caller_user_id="")
    assert any(finding.status == "refused" for finding in missing_identity.findings)
    assert "missing_caller_identity" in missing_identity.final_answer

    print("ds_agent smoke tests passed")
    if old_home is None:
        os.environ.pop("DS_AGENT_HOME", None)
    else:
        os.environ["DS_AGENT_HOME"] = old_home
    temp_home.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
