from __future__ import annotations

import argparse
import json
from typing import Sequence

from ds_agent.ds_agent import DSAgentPrototype
from ds_agent.hermes_agent import HermesDSAgent, HermesDSAgentConfig, build_hermes_user_message


DEFAULT_QUESTION = "Why did Bundle Discount GMV drop last week?"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the standalone DS Agent prototype.")
    parser.add_argument("question", nargs="*", help="Question to ask. Defaults to a built-in Bundle Discount example.")
    parser.add_argument("--caller", default="demo.ds@example.com", help="Synthetic caller identity for warehouse impersonation.")
    parser.add_argument("--json", action="store_true", help="Print a compact JSON run record instead of the formatted answer.")
    parser.add_argument("--kb-down", action="store_true", help="Simulate DS KB outage and verify hard refusal behavior.")
    parser.add_argument("--interactive", "-i", action="store_true", help="Start a simple REPL.")
    parser.add_argument("--search", help="Search retained redacted traces for this caller. Seeds a demo trace in one-shot CLI mode.")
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

    question = " ".join(args.question).strip() or DEFAULT_QUESTION

    if args.show_hermes_prompt:
        print(build_hermes_user_message(question, caller_user_id=args.caller))
        return 0

    if args.hermes:
        hermes_agent = HermesDSAgent(
            HermesDSAgentConfig(
                model=args.model,
                provider=args.provider,
                base_url=args.base_url,
                api_key=args.api_key,
                max_iterations=args.max_iterations,
            )
        )
        print(hermes_agent.answer(question, caller_user_id=args.caller))
        return 0

    if args.interactive:
        print("DS Agent prototype CLI. Type 'exit' or 'quit' to stop. Use '/search text' to search retained traces.")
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
            print(agent.answer(question, caller_user_id=args.caller).final_answer)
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
                    "findings": [
                        {
                            "qid": finding.qid,
                            "status": finding.status,
                            "summary": finding.summary,
                            "sql": finding.sql,
                        }
                        for finding in run.findings
                    ],
                    "redacted_trace": run.redacted_trace,
                    "final_answer": run.final_answer,
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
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


if __name__ == "__main__":
    raise SystemExit(main())
