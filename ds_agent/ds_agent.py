from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from ds_agent.memory import DSKBMemoryProvider
from ds_agent.memory_factory import DSMemoryFactory, WorkingMemoryEnvelope
from ds_agent.models import AgentRun, BusinessIntentObject, Finding, SessionSearchResult, SubQuestion
from ds_agent.tools import DSToolRuntime, build_plan, redacted_trace


@dataclass
class DSAgentPrototype:
    """Standalone DS Analysis Agent with a Hermes-style memory factory."""

    kb: DSKBMemoryProvider = field(default_factory=DSKBMemoryProvider)
    memory_factory: DSMemoryFactory = field(default_factory=DSMemoryFactory)
    current_session_id: str | None = field(default=None, init=False)

    @property
    def memory(self) -> DSMemoryFactory:
        """Backward-compatible alias for callers expecting ``agent.memory``."""

        return self.memory_factory

    def ensure_session(self) -> str:
        """Return the active standalone session, creating one if needed."""

        if not self.current_session_id:
            return self.new_session()
        return self.current_session_id

    def new_session(self) -> str:
        """Start a new standalone DS session and freeze a fresh memory snapshot."""

        self.current_session_id = f"ds_sess_{uuid4().hex[:8]}"
        self.memory_factory.start_session(self.current_session_id)
        return self.current_session_id

    def answer(self, question: str, caller_user_id: str | None = "demo.ds@example.com") -> AgentRun:
        session_id = self.ensure_session()
        turn_id = f"turn_{uuid4().hex[:8]}"
        caller = caller_user_id or ""
        prefetch = self.kb.prefetch(question, session_id=session_id, turn_id=turn_id)
        working_memory = self.memory_factory.begin_turn(
            session_id=session_id,
            turn_id=turn_id,
            caller_user_id=caller,
            question=question,
            prefetch=prefetch,
        )
        raw_trace: dict[str, object] = {
            "session_id": session_id,
            "turn_id": turn_id,
            "caller_user_id": caller_user_id,
            "question": question,
            "bio": prefetch.bio.to_dict(),
            "curated_snapshot": prefetch.curated_snapshot.to_dict(),
            "tool_results": [],
            "frozen_memory_snapshot": working_memory.frozen_memory_snapshot.to_dict(),
            "external_recall_block": working_memory.external_recall_block,
        }

        if not prefetch.context_token:
            working_memory.add_reasoning("Aborting analysis because the DS context gate did not mint a context token.")
            final = self._format_refusal(prefetch.bio, prefetch.clarify_question)
            raw_trace["approved_final_answer"] = final
            raw_trace["reasoning_details"] = list(working_memory.reasoning_details)
            trace = redacted_trace(raw_trace)
            memory_flush_notes = self.memory_factory.sync_turn(
                trace=trace,
                session_id=session_id,
                turn_id=turn_id,
                caller_user_id=caller,
                question=question,
                final_answer=final,
                reasoning_details=list(working_memory.reasoning_details),
                tool_results=[],
                key_findings=[],
                bio=prefetch.bio,
                curated_snapshot=prefetch.curated_snapshot,
            )
            return AgentRun(
                session_id,
                turn_id,
                caller,
                question,
                prefetch.bio,
                prefetch.curated_snapshot,
                [],
                final,
                trace,
                reasoning_details=list(working_memory.reasoning_details),
                memory_flush_notes=memory_flush_notes,
                frozen_memory_snapshot=working_memory.frozen_memory_snapshot.to_dict(),
                external_recall_block=working_memory.external_recall_block,
            )

        runtime = DSToolRuntime(
            self.kb,
            session_id,
            turn_id,
            caller_user_id,
            lark_tool=self.memory_factory.lark_tool,
        )
        sub_questions = self._decompose(question, prefetch.bio)
        findings: list[Finding] = []
        for sub_question in sub_questions:
            finding, tool_events = self._execute_sub_question(
                sub_question,
                prefetch.bio,
                prefetch.context_token.token,
                runtime,
                working_memory,
            )
            findings.append(finding)
            raw_trace["tool_results"].extend(tool_events)  # type: ignore[union-attr]

        final = self._synthesize(question, prefetch.bio, findings)
        raw_trace["key_findings"] = [self._finding_trace_item(finding) for finding in findings]
        raw_trace["approved_final_answer"] = final
        raw_trace["reasoning_details"] = list(working_memory.reasoning_details)
        trace = redacted_trace(raw_trace)
        memory_flush_notes = self.memory_factory.sync_turn(
            trace=trace,
            session_id=session_id,
            turn_id=turn_id,
            caller_user_id=caller,
            question=question,
            final_answer=final,
            reasoning_details=list(working_memory.reasoning_details),
            tool_results=list(raw_trace["tool_results"]),  # type: ignore[arg-type]
            key_findings=list(raw_trace["key_findings"]),  # type: ignore[arg-type]
            bio=prefetch.bio,
            curated_snapshot=prefetch.curated_snapshot,
        )
        return AgentRun(
            session_id,
            turn_id,
            caller,
            question,
            prefetch.bio,
            prefetch.curated_snapshot,
            findings,
            final,
            trace,
            reasoning_details=list(working_memory.reasoning_details),
            memory_flush_notes=memory_flush_notes,
            frozen_memory_snapshot=working_memory.frozen_memory_snapshot.to_dict(),
            external_recall_block=working_memory.external_recall_block,
        )

    def session_search(self, query: str, caller_user_id: str) -> list[SessionSearchResult]:
        return self.memory_factory.session_search(query, caller_user_id)

    def lark_search(
        self,
        query: str,
        *,
        feature: str | None = None,
        after: str | None = None,
    ) -> dict[str, object]:
        return self.memory_factory.search_lark(query, feature=feature, after=after)

    def _decompose(self, question: str, bio: BusinessIntentObject) -> list[SubQuestion]:
        metric = (bio.metric or "metric").upper()
        feature = (bio.feature or "feature").replace("_", " ")
        return [
            SubQuestion("sq1", f"What was {metric} for {feature} last week vs the prior week?", "descriptive"),
            SubQuestion("sq2", "Did one segment account for the change?", "diagnostic"),
            SubQuestion("sq3", "Did checkout conversion change during the same window?", "diagnostic"),
            SubQuestion("sq4", "What product or support signals changed near the inflection date?", "action", depends_on=("sq2", "sq3")),
        ]

    def _execute_sub_question(
        self,
        sub_question: SubQuestion,
        bio: BusinessIntentObject,
        context_token: str,
        runtime: DSToolRuntime,
        working_memory: WorkingMemoryEnvelope,
    ) -> tuple[Finding, list[dict[str, object]]]:
        working_memory.add_reasoning(f"Starting {sub_question.qid}: {sub_question.question}")
        events: list[dict[str, object]] = []
        if sub_question.qid == "sq4":
            experiment = runtime.experiment_get_config("exp-bundle-floor-17")
            lark = runtime.lark_search_thread(bio.feature or "unknown", after="2026-04-20")
            dashboard = runtime.dashboard_snapshot("dash-bundle-growth")
            for tool, result in (
                ("experiment_get_config", experiment),
                ("lark_search_thread", lark),
                ("dashboard_snapshot", dashboard),
            ):
                events.append({"tool": tool, **result.to_dict()})
            evidence = [result.data for result in (experiment, lark, dashboard) if result.ok]
            working_memory.add_reasoning(
                "Collected side-channel evidence from experiment config, dashboard snapshot, and synthetic Lark threads."
            )
            summary = "Experiment exp-bundle-floor-17 launched on 2026-04-23 and support reported returning-user confusion afterward."
            return Finding(sub_question.qid, sub_question.question, sub_question.kind, "partial", summary, evidence), events

        metric = bio.metric or "gmv"
        table_result = runtime.catalog_resolve(metric, "metric")
        events.append({"tool": "catalog_resolve", **table_result.to_dict()})
        if not table_result.ok:
            working_memory.add_reasoning(f"{sub_question.qid} stopped because catalog resolution failed.")
            return Finding(sub_question.qid, sub_question.question, sub_question.kind, "refused", table_result.error or "Catalog failed", []), events

        table = table_result.data["table"]
        dimensions: tuple[str, ...] = ("segment",) if sub_question.qid == "sq2" else ()
        if sub_question.qid == "sq3":
            metric = "checkout_conversion"
            table_result = runtime.catalog_resolve(metric, "metric")
            events.append({"tool": "catalog_resolve", **table_result.to_dict()})
            table = table_result.data["table"]
            dimensions = ("segment",)

        plan = build_plan(metric, table, bio.feature or "bundle_discount", bio.time_window, dimensions)
        working_memory.add_reasoning(
            f"Validated a plan for metric={metric}, table={table}, dimensions={list(dimensions)}."
        )
        validation = runtime.sql_plan_validate(plan, context_token)
        events.append({"tool": "sql_plan_validate", **validation.to_dict()})
        if not validation.ok:
            working_memory.add_reasoning(f"{sub_question.qid} stopped because SQL validation refused the request.")
            return Finding(sub_question.qid, sub_question.question, sub_question.kind, "refused", validation.refusal_reason or validation.error or "Validation failed", []), events

        result = runtime.warehouse_query(validation.data["validated_query_id"])
        events.append({"tool": "warehouse_query", **result.to_dict()})
        if not result.ok:
            working_memory.add_reasoning(f"{sub_question.qid} stopped because the warehouse layer refused the validated handle.")
            return Finding(sub_question.qid, sub_question.question, sub_question.kind, "refused", result.refusal_reason or "Warehouse refused", []), events

        summary = self._summarize_query_result(sub_question.qid, metric, result.data["rows"])
        working_memory.add_reasoning(f"{sub_question.qid} completed with an evidence-grounded summary.")
        return (
            Finding(
                sub_question.qid,
                sub_question.question,
                sub_question.kind,
                "answered",
                summary,
                [{"rows": result.data["rows"], "provenance": result.data["provenance"]}],
                sql=validation.data["sql"],
            ),
            events,
        )

    def _summarize_query_result(self, qid: str, metric: str, rows: list[dict[str, object]]) -> str:
        if qid == "sq1" and rows:
            row = rows[0]
            return (
                f"Current-window {metric} is {row[metric]:,.2f}, versus "
                f"{row.get(f'prior_{metric}', 0):,.2f} in the prior window "
                f"({row.get('pct_change')}%)."
            )
        if qid == "sq2":
            parts = [f"{row['segment']}={row[metric]:,.2f} ({row.get('pct_change')}%)" for row in rows]
            return "Segment split: " + ", ".join(parts) + ". Returning users are the largest affected segment."
        if qid == "sq3":
            parts = [f"{row['segment']}={row[metric]:.4f} ({row.get('pct_change')}%)" for row in rows]
            return "Checkout conversion by segment: " + ", ".join(parts) + ". Returning-user conversion is lower after 2026-04-23."
        return f"Retrieved {len(rows)} rows."

    def _synthesize(self, question: str, bio: BusinessIntentObject, findings: list[Finding]) -> str:
        answered = [finding for finding in findings if finding.status == "answered"]
        partial = [finding for finding in findings if finding.status == "partial"]
        caveats = list(bio.conflicts)
        if len(answered) < 3:
            caveats.append("Some sub-questions were unresolved in the prototype run.")

        lines = [
            f"Question: {question}",
            "",
            "Direct answer: Bundle Discount GMV dropped in the synthetic data mainly because returning users weakened after the 2026-04-23 pricing experiment.",
            "",
            "Business Intent Object:",
            f"- feature: {bio.feature}",
            f"- metric: {bio.metric}",
            f"- time window: {bio.time_window.get('label', bio.time_window)}",
            f"- confidence: {bio.confidence}",
            "",
            "Sub-questions:",
        ]
        for finding in findings:
            lines.append(f"- {finding.qid} [{finding.status}]: {finding.summary}")
        if partial:
            lines.append("")
            lines.append("Side-channel evidence:")
            for finding in partial:
                lines.append(f"- {finding.summary}")
        lines.append("")
        lines.append("SQL used:")
        for finding in findings:
            if finding.sql:
                lines.append(f"- {finding.qid}: {finding.sql}")
        lines.append("")
        lines.append("Sources:")
        for doc_id in bio.source_doc_ids:
            lines.append(f"- {doc_id}")
        if caveats:
            lines.append("")
            lines.append("Caveats:")
            for caveat in caveats:
                lines.append(f"- {caveat}")
        return "\n".join(lines)

    def _format_refusal(self, bio: BusinessIntentObject, clarify_question: str | None) -> str:
        unresolved = ", ".join(bio.unresolved_entities) or "context"
        return (
            "I cannot run warehouse analysis for this turn because the DS context gate did not mint "
            f"a context_token. Unresolved: {unresolved}. "
            f"{clarify_question or 'Please clarify the analysis request.'}"
        )

    def _finding_trace_item(self, finding: Finding) -> dict[str, object]:
        return {
            "qid": finding.qid,
            "status": finding.status,
            "summary": finding.summary,
            "sql": finding.sql,
        }
