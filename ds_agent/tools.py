from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ds_agent.lark_tool import SyntheticLarkTool
from ds_agent.memory import DSKBMemoryProvider
from ds_agent.models import QueryPlan, ToolResult, ValidatedQuery
from ds_agent.synthetic_data import DASHBOARDS, EXPERIMENTS, METRICS, TABLE_SCHEMAS, WAREHOUSE_TABLES


@dataclass
class DSToolRuntime:
    """Local tool runtime that mirrors the planned Hermes DS tool contracts."""

    kb: DSKBMemoryProvider
    session_id: str
    turn_id: str
    caller_user_id: str | None
    lark_tool: SyntheticLarkTool = field(default_factory=SyntheticLarkTool)
    validated_queries: dict[str, ValidatedQuery] = field(default_factory=dict)
    result_cache: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def catalog_resolve(self, business_term: str, kind: str = "metric") -> ToolResult:
        term = business_term.lower().replace(" ", "_")
        if kind == "metric":
            metric = METRICS.get(term)
            if not metric and business_term.lower() == "gross sales":
                metric = METRICS["gmv"]
            if not metric:
                return ToolResult(ok=False, error=f"Unknown metric: {business_term}")
            return ToolResult(
                ok=True,
                data={
                    "name": metric.name,
                    "business_name": metric.business_name,
                    "table": metric.table,
                    "column": metric.column,
                    "owner": metric.owner,
                    "grain": metric.grain,
                },
            )
        for schema in TABLE_SCHEMAS.values():
            for column in schema.columns:
                if column.name == term:
                    return ToolResult(ok=True, data={"table": schema.name, "column": column.name, "owner": schema.owner})
        return ToolResult(ok=False, error=f"Unknown catalog term: {business_term}")

    def sql_plan_validate(self, plan: QueryPlan, context_token: str | None) -> ToolResult:
        if not self.kb.validate_context_token(context_token, self.session_id, self.turn_id):
            return ToolResult(ok=False, refusal_reason="missing_or_stale_context_token")
        time_error = self._validate_time_window(plan.time_window)
        if time_error:
            return ToolResult(ok=False, error=time_error)
        metric = METRICS.get(plan.metric)
        if not metric:
            return ToolResult(ok=False, error=f"Unknown metric: {plan.metric}")
        schema = TABLE_SCHEMAS.get(plan.table)
        if not schema:
            return ToolResult(ok=False, error=f"Unknown table: {plan.table}")
        columns = {column.name: column for column in schema.columns}
        required = {"ds", metric.column, *plan.dimensions, *plan.filters.keys()}
        missing = sorted(column for column in required if column not in columns and column != "feature")
        if missing:
            return ToolResult(ok=False, error=f"Missing columns in {plan.table}: {', '.join(missing)}")
        if metric.table != plan.table:
            return ToolResult(ok=False, error=f"Metric {plan.metric} belongs to {metric.table}, not {plan.table}")
        if plan.limit > 1000:
            return ToolResult(ok=False, error="Plan limit exceeds prototype cap of 1000 rows")

        sql = self._compile_sql(plan, metric.column)
        handle_seed = f"{self.session_id}:{self.turn_id}:{context_token}:{plan.to_dict()}:{sql}"
        query_id = "vq_" + hashlib.sha256(handle_seed.encode("utf-8")).hexdigest()[:18]
        self.validated_queries[query_id] = ValidatedQuery(
            validated_query_id=query_id,
            caller_user_id=self.caller_user_id or "",
            context_token=context_token or "",
            plan=plan,
            sql=sql,
            created_at=datetime.now(timezone.utc),
        )
        return ToolResult(ok=True, data={"validated_query_id": query_id, "sql": sql})

    def warehouse_query(self, validated_query_id: str) -> ToolResult:
        if not self.caller_user_id:
            return ToolResult(ok=False, refusal_reason="missing_caller_identity")
        query = self.validated_queries.get(validated_query_id)
        if not query:
            return ToolResult(ok=False, refusal_reason="unknown_validated_query_id")
        if query.consumed:
            return ToolResult(ok=False, refusal_reason="validated_query_id_already_used")
        if query.caller_user_id != self.caller_user_id:
            return ToolResult(ok=False, refusal_reason="caller_identity_mismatch")
        if not self._ast_equivalent(query):
            return ToolResult(ok=False, refusal_reason="ast_mismatch")

        cache_key = (self.caller_user_id, validated_query_id)
        if cache_key in self.result_cache:
            return ToolResult(ok=True, data=self.result_cache[cache_key])

        rows = self._execute_plan(query.plan)
        query.consumed = True
        result = {
            "rows": rows,
            "row_count": len(rows),
            "byte_count": len(str(rows).encode("utf-8")),
            "elapsed_ms": 7 + len(rows),
            "provenance": {
                "warehouse": "synthetic-readonly",
                "caller_user_id": self.caller_user_id,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            },
        }
        self.result_cache[cache_key] = result
        return ToolResult(ok=True, data=result)

    def dashboard_snapshot(self, dashboard_id: str) -> ToolResult:
        dashboard = DASHBOARDS.get(dashboard_id)
        if not dashboard:
            return ToolResult(ok=False, error=f"Unknown dashboard: {dashboard_id}")
        return ToolResult(ok=True, data=dict(dashboard))

    def experiment_get_config(self, experiment_id: str) -> ToolResult:
        experiment = EXPERIMENTS.get(experiment_id)
        if not experiment:
            return ToolResult(ok=False, error=f"Unknown experiment: {experiment_id}")
        return ToolResult(ok=True, data=dict(experiment))

    def lark_search_thread(self, feature: str, after: str | None = None) -> ToolResult:
        return self.lark_tool.search_threads(
            query=f"{feature} returning users experiment support",
            feature=feature,
            after=after,
            limit=5,
        )

    def _compile_sql(self, plan: QueryPlan, metric_column: str) -> str:
        aggregation = "AVG" if plan.metric.endswith("conversion") else "SUM"
        dims = ", ".join(plan.dimensions)
        select_dims = f"{dims}, " if dims else ""
        group_by = f" GROUP BY {dims}" if dims else ""
        filters = [f"ds BETWEEN '{plan.time_window['current_start']}' AND '{plan.time_window['current_end']}'"]
        for key, value in sorted(plan.filters.items()):
            filters.append(f"{key} = '{value}'")
        where = " AND ".join(filters)
        return f"SELECT {select_dims}{aggregation}({metric_column}) AS {plan.metric} FROM {plan.table} WHERE {where}{group_by} LIMIT {plan.limit}"

    def _validate_time_window(self, time_window: dict[str, str]) -> str | None:
        required = ("current_start", "current_end")
        missing = [key for key in required if not time_window.get(key)]
        if missing:
            return f"Plan time_window missing required keys: {', '.join(missing)}"
        if "comparison_start" in time_window and not time_window.get("comparison_end"):
            return "Plan time_window includes comparison_start but is missing comparison_end"
        if "comparison_end" in time_window and not time_window.get("comparison_start"):
            return "Plan time_window includes comparison_end but is missing comparison_start"
        return None

    def _ast_equivalent(self, query: ValidatedQuery) -> bool:
        metric = METRICS[query.plan.metric]
        return metric.table == query.plan.table and metric.column in query.sql and query.plan.table in query.sql

    def _execute_plan(self, plan: QueryPlan) -> list[dict[str, Any]]:
        table_rows = WAREHOUSE_TABLES[plan.table]
        metric = METRICS[plan.metric]
        current = self._aggregate_period(table_rows, plan, metric.column, "current_start", "current_end")
        prior: dict[tuple[Any, ...], float] = {}
        if plan.comparison and "comparison_start" in plan.time_window:
            prior = self._aggregate_period(table_rows, plan, metric.column, "comparison_start", "comparison_end")

        rows = []
        keys = sorted(set(current) | set(prior))
        for key in keys:
            value = current.get(key, 0.0)
            out = {dim: key[idx] for idx, dim in enumerate(plan.dimensions)}
            out[plan.metric] = self._round_metric(plan.metric, value)
            if prior:
                prior_value = prior.get(key, 0.0)
                out[f"prior_{plan.metric}"] = self._round_metric(plan.metric, prior_value)
                out["delta"] = self._round_metric(plan.metric, value - prior_value)
                out["pct_change"] = round(((value - prior_value) / prior_value) * 100, 2) if prior_value else None
            rows.append(out)
        return rows[: plan.limit]

    def _aggregate_period(
        self,
        table_rows: list[dict[str, object]],
        plan: QueryPlan,
        metric_column: str,
        start_key: str,
        end_key: str,
    ) -> dict[tuple[Any, ...], float]:
        start = plan.time_window[start_key]
        end = plan.time_window[end_key]
        grouped: dict[tuple[Any, ...], list[float]] = {}
        for row in table_rows:
            if not (start <= str(row["ds"]) <= end):
                continue
            if not all(row.get(key) == value for key, value in plan.filters.items()):
                continue
            key = tuple(row[dim] for dim in plan.dimensions)
            grouped.setdefault(key, []).append(float(row[metric_column]))
        if plan.metric.endswith("conversion"):
            return {key: sum(values) / len(values) for key, values in grouped.items() if values}
        return {key: sum(values) for key, values in grouped.items()}

    def _round_metric(self, metric: str, value: float) -> float:
        return round(value, 4 if metric.endswith("conversion") else 2)


def build_plan(metric: str, table: str, feature: str, time_window: dict[str, str], dimensions: tuple[str, ...] = ()) -> QueryPlan:
    return QueryPlan(
        metric=metric,
        table=table,
        dimensions=dimensions,
        filters={"feature": feature},
        time_window=time_window,
        comparison="prior_period" if "comparison_start" in time_window else None,
        limit=100,
    )


def redacted_trace(raw_trace: dict[str, Any]) -> dict[str, Any]:
    redacted = dict(raw_trace)
    tool_results = []
    for result in raw_trace.get("tool_results", []):
        item = dict(result)
        if item.get("tool") == "warehouse_query" and item.get("ok"):
            data = dict(item.get("data", {}))
            rows = data.pop("rows", [])
            data["rows"] = f"<redacted: {len(rows)} rows>"
            item["data"] = data
        tool_results.append(sanitize_for_memory(item))
    redacted["tool_results"] = tool_results
    redacted["key_findings"] = sanitize_for_memory(redacted.get("key_findings", []))
    redacted["approved_final_answer"] = sanitize_for_memory(redacted.get("approved_final_answer", ""))
    redacted["reasoning_details"] = sanitize_for_memory(redacted.get("reasoning_details", []))
    redacted["workflow_steps"] = sanitize_for_memory(redacted.get("workflow_steps", []))
    redacted["memory_flush_notes"] = sanitize_for_memory(redacted.get("memory_flush_notes", []))
    redacted["external_recall_block"] = sanitize_for_memory(redacted.get("external_recall_block", ""))
    redacted["frozen_memory_snapshot"] = sanitize_for_memory(redacted.get("frozen_memory_snapshot", {}))
    redacted["trace_id"] = "trace_" + uuid4().hex[:12]
    redacted["trace_created_at"] = datetime.now(timezone.utc).isoformat()
    redacted["retention_days"] = 30
    return redacted


def sanitize_for_memory(value: Any) -> Any:
    """Recursively scrub row-shaped data before trace or Hermes memory storage."""

    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            if key == "rows" and isinstance(item, list):
                sanitized[key] = f"<redacted: {len(item)} rows>"
            elif key in {"raw_rows", "warehouse_rows"}:
                sanitized[key] = "<redacted: warehouse rows>"
            else:
                sanitized[key] = sanitize_for_memory(item)
        return sanitized
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value) and _looks_like_rows(value):
            return f"<redacted: {len(value)} rows>"
        return [sanitize_for_memory(item) for item in value]
    if isinstance(value, str):
        return _sanitize_text(value)
    return value


def _looks_like_rows(items: list[Any]) -> bool:
    row_keys = {"ds", "feature", "segment", "gmv", "gmv_usd", "orders", "checkout_conversion"}
    return any(row_keys & set(item.keys()) for item in items if isinstance(item, dict))


def _sanitize_text(text: str) -> str:
    patterns = [
        (r'"rows"\s*:\s*\[[\s\S]*?\]', '"rows": "<redacted: warehouse rows>"'),
        (r"'rows'\s*:\s*\[[\s\S]*?\]", "'rows': '<redacted: warehouse rows>'"),
        (r"\[\s*\{[^]]*(gmv_usd|checkout_conversion|orders|segment)[^]]*\}\s*\]", "<redacted: warehouse rows>"),
    ]
    sanitized = text
    for pattern, replacement in patterns:
        sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
    return sanitized
