from __future__ import annotations

import argparse
import json
from typing import Sequence

from ds_agent.ds_agent import DSAgentPrototype
from ds_agent.hermes_agent import HermesDSAgent, HermesDSAgentConfig, _load_gateway_ds_runtime_config, build_hermes_user_message


DEFAULT_QUESTION = "Why did Bundle Discount GMV drop last week?"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the standalone DS Agent prototype.")
    parser.add_argument("question", nargs="*", help="Question to ask. Defaults to a built-in Bundle Discount example.")
    parser.add_argument("--caller", default="demo.ds@example.com", help="Synthetic caller identity for warehouse impersonation.")
    parser.add_argument("--json", action="store_true", help="Print a compact JSON run record instead of the formatted answer.")
    parser.add_argument("--kb-down", action="store_true", help="Simulate DS KB outage and verify hard refusal behavior.")
    parser.add_argument("--interactive", "-i", action="store_true", help="Start a simple REPL.")
    parser.add_argument("--search", help="Search retained redacted traces for this caller. Seeds a demo trace in one-shot CLI mode.")
    parser.add_argument("--lark-search", help="Search standalone synthetic Lark threads for the active domain.")
    parser.add_argument("--lark-feature", help="Optional feature filter for --lark-search.")
    parser.add_argument("--lark-after", help="Optional lower-bound date for --lark-search, e.g. 2026-04-20.")
    parser.add_argument("--hermes", action="store_true", help="Run through Hermes AIAgent with ds_analysis + delegation toolsets.")
    parser.add_argument("--show-hermes-prompt", action="store_true", help="Print the local-skill prompt that --hermes sends to AIAgent.")
    parser.add_argument("--model", default="", help="Optional model override for --hermes mode.")
    parser.add_argument("--provider", help="Optional provider override for --hermes mode.")
    parser.add_argument("--base-url", help="Optional base URL override for --hermes mode.")
    parser.add_argument("--api-key", help="Optional API key override for --hermes mode.")
    parser.add_argument("--max-iterations", type=int, default=60, help="Maximum Hermes tool/LLM iterations in --hermes mode.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    agent = DSAgentPrototype()
    if args.kb_down:
        agent.kb.available = False

    if args.search:
        if not agent.memory.traces and not args.kb_down:
            agent.answer(DEFAULT_QUESTION, caller_user_id=args.caller)
        _print_search_results(agent, args.search, args.caller)
        return 0

    if args.lark_search:
        _print_lark_results(
            agent,
            args.lark_search,
            feature=args.lark_feature,
            after=args.lark_after,
            as_json=args.json,
        )
        return 0

    question = " ".join(args.question).strip() or DEFAULT_QUESTION

    if args.show_hermes_prompt:
        print(build_hermes_user_message(question, caller_user_id=args.caller))
        return 0

    if args.hermes:
        # Load DS runtime config from Hermes config if not explicitly provided
        ds_runtime = _load_gateway_ds_runtime_config(None)
        hermes_agent = HermesDSAgent(
            HermesDSAgentConfig(
                model=args.model or ds_runtime.get("model", ""),
                provider=args.provider or ds_runtime.get("runtime_overrides", {}).get("provider"),
                base_url=args.base_url or ds_runtime.get("runtime_overrides", {}).get("base_url"),
                api_key=args.api_key or ds_runtime.get("runtime_overrides", {}).get("api_key"),
                max_iterations=args.max_iterations,
                max_tokens=ds_runtime.get("max_tokens"),
            )
        )
        print(hermes_agent.answer(question, caller_user_id=args.caller))
        return 0

    if args.interactive:
        active_session = agent.ensure_session()
        print(
            "DS Agent prototype CLI. Type 'exit' or 'quit' to stop. "
            "Use '/search text' for retained traces, '/lark text' for standalone Lark recall, "
            "and '/new' to rotate the standalone session."
        )
        print(f"Active standalone session: {active_session}")
        while True:
            try:
                question = input("ds-agent> ").strip()
            except EOFError:
                break
            if question.lower() in {"exit", "quit"}:
                break
            if not question:
                continue
            if question.startswith("/search "):
                _print_search_results(agent, question.removeprefix("/search ").strip(), args.caller)
                continue
            if question.startswith("/lark "):
                _print_lark_results(agent, question.removeprefix("/lark ").strip(), feature=args.lark_feature, after=args.lark_after)
                continue
            if question == "/new":
                print(f"Started new standalone session: {agent.new_session()}")
                continue
            run = agent.answer(question, caller_user_id=args.caller)
            _print_workflow_steps(run.workflow_steps)
            print()
            print(run.final_answer)
        return 0

    run = agent.answer(question, caller_user_id=args.caller)
    if args.json:
        print(
            json.dumps(
                {
                    "session_id": run.session_id,
                    "turn_id": run.turn_id,
                    "caller_user_id": run.caller_user_id,
                    "bio": run.bio.to_dict() if run.bio else None,
                    "curated_snapshot": run.curated_snapshot.to_dict() if run.curated_snapshot else None,
                    "external_recall_block": run.external_recall_block,
                    "findings": [
                        {
                            "qid": finding.qid,
                            "status": finding.status,
                            "summary": finding.summary,
                            "sql": finding.sql,
                        }
                        for finding in run.findings
                    ],
                    "frozen_memory_snapshot": run.frozen_memory_snapshot,
                    "memory_flush_notes": run.memory_flush_notes,
                    "reasoning_details": run.reasoning_details,
                    "workflow_steps": run.workflow_steps,
                    "redacted_trace": run.redacted_trace,
                    "final_answer": run.final_answer,
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        _print_workflow_steps(run.workflow_steps)
        print()
        print(run.final_answer)
        print("\nRedacted trace retained in memory:")
        print(json.dumps(run.redacted_trace, indent=2, sort_keys=True))
    return 0


def _print_search_results(agent: DSAgentPrototype, query: str, caller_user_id: str) -> None:
    results = agent.session_search(query, caller_user_id)
    if not results:
        print(f"No retained DS traces matched {query!r} for caller {caller_user_id!r}.")
        return
    print(f"Found {len(results)} retained DS trace(s) for caller {caller_user_id!r}:")
    for result in results:
        print(f"- {result.trace_id} [{result.timestamp}] score={result.score}")
        print(f"  question: {result.question}")
        for finding in result.key_findings[:3]:
            print(f"  finding: {finding}")


def _print_lark_results(
    agent: DSAgentPrototype,
    query: str,
    *,
    feature: str | None = None,
    after: str | None = None,
    as_json: bool = False,
) -> None:
    results = agent.lark_search(query, feature=feature, after=after)
    if as_json:
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    threads = results.get("data", {}).get("threads", []) if isinstance(results, dict) else []
    provider = results.get("data", {}).get("provider", "unknown") if isinstance(results, dict) else "unknown"
    if not threads:
        print(f"No standalone Lark threads matched {query!r}. provider={provider}")
        return
    print(f"Found {len(threads)} standalone Lark thread(s). provider={provider}")
    for thread in threads:
        print(f"- {thread['thread_id']} [{thread['updated_at']}] {thread['title']}")
        print(f"  summary: {thread['summary']}")
        print(f"  source: {thread['source_url']}")


def _print_workflow_steps(steps: list[dict[str, object]]) -> None:
    if not steps:
        print("Workflow log: no steps recorded.")
        return
    print("Workflow log:")
    for step in steps:
        step_no = int(step.get("step_no", 0) or 0)
        step_name = str(step.get("step_name", "Unnamed Step") or "Unnamed Step")
        status = str(step.get("status", "completed") or "completed").upper()
        detail = str(step.get("detail", "") or "").strip()
        print(f"{step_no:02d}. {step_name} [{status}]")
        if detail:
            print(f"    {detail}")


if __name__ == "__main__":
    raise SystemExit(main())
