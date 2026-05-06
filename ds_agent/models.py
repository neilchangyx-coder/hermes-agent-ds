from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal


SubQuestionType = Literal["descriptive", "diagnostic", "action"]
WorkflowStepStatus = Literal["completed", "partial", "refused"]


@dataclass(frozen=True)
class Document:
    doc_id: str
    doc_type: str
    title: str
    body: str
    feature: str
    owner: str
    updated_at: date
    source_url: str
    entities: tuple[str, ...] = ()


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    business_name: str
    description: str
    table: str
    column: str
    owner: str
    grain: str


@dataclass(frozen=True)
class TableColumn:
    name: str
    dtype: str
    description: str


@dataclass(frozen=True)
class TableSchema:
    name: str
    owner: str
    columns: tuple[TableColumn, ...]
    allowed_joins: tuple[str, ...] = ()


@dataclass
class BusinessIntentObject:
    feature: str | None
    metric: str | None
    time_window: dict[str, str]
    intents: list[str]
    known_context: list[str]
    conflicts: list[str]
    unresolved_entities: list[str]
    confidence: float
    source_doc_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": self.feature,
            "metric": self.metric,
            "time_window": self.time_window,
            "intents": self.intents,
            "known_context": self.known_context,
            "conflicts": self.conflicts,
            "unresolved_entities": self.unresolved_entities,
            "confidence": self.confidence,
            "source_doc_ids": self.source_doc_ids,
        }


@dataclass(frozen=True)
class ContextToken:
    token: str
    session_id: str
    turn_id: str
    bio_hash: str
    created_at: datetime


@dataclass(frozen=True)
class CuratedSnapshot:
    selected_doc_ids: list[str]
    selected_metric_defs: list[str]
    snapshot_created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_doc_ids": self.selected_doc_ids,
            "selected_metric_defs": self.selected_metric_defs,
            "snapshot_created_at": self.snapshot_created_at,
        }


@dataclass(frozen=True)
class SubQuestion:
    qid: str
    question: str
    kind: SubQuestionType
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class QueryPlan:
    metric: str
    table: str
    dimensions: tuple[str, ...]
    filters: dict[str, Any]
    time_window: dict[str, str]
    comparison: str | None = None
    limit: int = 100

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "table": self.table,
            "dimensions": list(self.dimensions),
            "filters": self.filters,
            "time_window": self.time_window,
            "comparison": self.comparison,
            "limit": self.limit,
        }


@dataclass
class ValidatedQuery:
    validated_query_id: str
    caller_user_id: str
    context_token: str
    plan: QueryPlan
    sql: str
    created_at: datetime
    consumed: bool = False


@dataclass
class ToolResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    refusal_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {"ok": self.ok, "data": self.data}
        if self.error:
            payload["error"] = self.error
        if self.refusal_reason:
            payload["refusal_reason"] = self.refusal_reason
        return payload


@dataclass
class Finding:
    qid: str
    question: str
    kind: SubQuestionType
    status: Literal["answered", "partial", "refused"]
    summary: str
    evidence: list[dict[str, Any]]
    sql: str | None = None
    caveats: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class WorkflowStep:
    step_no: int
    step_name: str
    status: WorkflowStepStatus
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_no": self.step_no,
            "step_name": self.step_name,
            "status": self.status,
            "detail": self.detail,
        }


def append_workflow_step(
    steps: list[dict[str, Any]],
    *,
    step_name: str,
    detail: str,
    status: WorkflowStepStatus = "completed",
) -> WorkflowStep:
    step = WorkflowStep(
        step_no=len(steps) + 1,
        step_name=str(step_name or "").strip() or "Unnamed Step",
        status=status,
        detail=str(detail or "").strip(),
    )
    steps.append(step.to_dict())
    return step


@dataclass
class AgentRun:
    session_id: str
    turn_id: str
    caller_user_id: str
    question: str
    bio: BusinessIntentObject | None
    curated_snapshot: CuratedSnapshot | None
    findings: list[Finding]
    final_answer: str
    redacted_trace: dict[str, Any]
    reasoning_details: list[str] = field(default_factory=list)
    workflow_steps: list[dict[str, Any]] = field(default_factory=list)
    memory_flush_notes: list[str] = field(default_factory=list)
    frozen_memory_snapshot: dict[str, str] | None = None
    external_recall_block: str = ""


@dataclass(frozen=True)
class SessionSearchResult:
    trace_id: str
    question: str
    caller_user_id: str
    timestamp: str
    key_findings: list[str]
    score: int
