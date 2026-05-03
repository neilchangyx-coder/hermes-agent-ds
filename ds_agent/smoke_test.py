from __future__ import annotations

from ds_agent.ds_agent import DSAgentPrototype


def main() -> int:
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
    for tool_result in run.redacted_trace["tool_results"]:
        if tool_result.get("tool") == "warehouse_query" and tool_result.get("ok"):
            assert isinstance(tool_result["data"]["rows"], str)
            assert tool_result["data"]["rows"].startswith("<redacted:")

    same_caller_results = agent.session_search("returning users GMV", caller_user_id="demo.ds@example.com")
    assert same_caller_results
    assert same_caller_results[0].trace_id == run.redacted_trace["trace_id"]

    other_caller_results = agent.session_search("returning users GMV", caller_user_id="other.ds@example.com")
    assert not other_caller_results

    kb_down = DSAgentPrototype()
    kb_down.kb.available = False
    refusal = kb_down.answer("Why did Bundle Discount GMV drop last week?")
    assert "context_token" in refusal.final_answer
    assert not refusal.findings

    missing_identity = DSAgentPrototype().answer("Why did Bundle Discount GMV drop last week?", caller_user_id="")
    assert any(finding.status == "refused" for finding in missing_identity.findings)
    assert "missing_caller_identity" in missing_identity.final_answer

    print("ds_agent smoke tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
