from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from typing import Any
from uuid import uuid4

from ds_agent.domain import DEFAULT_DOMAIN
from ds_agent.memory import DSKBMemoryProvider, PrefetchResult
from ds_agent.models import QueryPlan, SessionSearchResult, append_workflow_step
from ds_agent.tools import DSToolRuntime, redacted_trace, sanitize_for_memory

HERMES_MEMORY_ENTRY_DELIMITER = "\n§\n"
DEFAULT_HERMES_MEMORY_CHAR_LIMIT = 2200
DEFAULT_HERMES_USER_CHAR_LIMIT = 1375


def _load_hermes_memory_limits() -> tuple[int, int]:
    try:
        from hermes_cli.config import load_config

        config = load_config() or {}
        memory_config = config.get("memory") or {}
        memory_limit = int(memory_config.get("memory_char_limit", DEFAULT_HERMES_MEMORY_CHAR_LIMIT))
        user_limit = int(memory_config.get("user_char_limit", DEFAULT_HERMES_USER_CHAR_LIMIT))
    except Exception:
        return DEFAULT_HERMES_MEMORY_CHAR_LIMIT, DEFAULT_HERMES_USER_CHAR_LIMIT

    return max(1, memory_limit), max(1, user_limit)


@dataclass
class DSRunState:
    """Process-local state shared by Hermes parent and child tool calls."""

    ds_run_id: str
    session_id: str
    turn_id: str
    question: str
    caller_user_id: str | None
    kb: DSKBMemoryProvider
    prefetch: PrefetchResult
    runtime: DSToolRuntime
    raw_trace: dict[str, Any]
    finalized_trace: dict[str, Any] | None = None

    def add_tool_event(self, tool: str, payload: dict[str, Any]) -> None:
        self.raw_trace.setdefault("tool_results", []).append({"tool": tool, **payload})
        self.finalized_trace = None

    def add_finding(self, finding: dict[str, Any]) -> None:
        self.raw_trace.setdefault("key_findings", []).append(sanitize_for_memory(finding))
        self.finalized_trace = None

    def add_workflow_step(self, step_name: str, detail: str, status: str = "completed") -> dict[str, Any]:
        workflow_steps = self.raw_trace.setdefault("workflow_steps", [])
        if not isinstance(workflow_steps, list):
            workflow_steps = []
            self.raw_trace["workflow_steps"] = workflow_steps
        step = append_workflow_step(
            workflow_steps,
            step_name=step_name,
            detail=sanitize_for_memory(detail),
            status=status,  # type: ignore[arg-type]
        )
        self.finalized_trace = None
        return step.to_dict()

    def set_final_answer(self, final_answer: str) -> None:
        self.raw_trace["approved_final_answer"] = sanitize_for_memory(final_answer)
        self.finalized_trace = None

    def trace(self) -> dict[str, Any]:
        if self.finalized_trace is None:
            self.finalized_trace = redacted_trace(self.raw_trace)
        return self.finalized_trace

    def hermes_memory_entry(self) -> str:
        trace = self.trace()
        bio = trace.get("bio", {})
        if not isinstance(bio, dict):
            bio = {}
        findings = trace.get("key_findings", [])
        finding_summaries = []
        for finding in findings:
            if isinstance(finding, dict):
                summary = finding.get("summary") or finding.get("answer")
                if summary:
                    finding_summaries.append(str(summary)[:60])

        window = bio.get("time_window")
        if isinstance(window, dict):
            window = window.get("label", "")
        window = str(window or "").strip()

        answer = str(trace.get("approved_final_answer") or "").strip()
        # Strip the "Question: ...\n\nDirect answer: " preamble
        if answer.startswith("Question:"):
            for prefix in ("Direct answer: ", "Direct Answer: "):
                idx = answer.find(prefix)
                if idx >= 0:
                    answer = answer[idx + len(prefix):]
                    break
        answer = answer[:150]

        parts = [
            f"DS run: {self.question}",
            f"feature={bio.get('feature') or '?'} metric={bio.get('metric') or '?'} window={window} conf={bio.get('confidence', '?')}",
        ]
        if finding_summaries:
            parts.append(f"findings: {'; '.join(finding_summaries[:3])}")
        if answer:
            parts.append(f"answer: {answer}")
        return "\n".join(parts)


@dataclass
class DSRuntimeStore:
    """Small in-memory run registry for active synthetic DS/Hermes runs.

    Durable retention belongs to Hermes global memory/session history. This
    store is intentionally process-local and should only hold per-run capability
    state such as context tokens and validated query handles.
    """

    runs: dict[str, DSRunState] = field(default_factory=dict)
    _lock: RLock = field(default_factory=RLock)

    def create_run(self, question: str, caller_user_id: str | None, kb_available: bool = True) -> DSRunState:
        with self._lock:
            ds_run_id = "dsrun_" + uuid4().hex[:12]
            session_id = f"ds_sess_{uuid4().hex[:8]}"
            turn_id = f"turn_{uuid4().hex[:8]}"
            kb = DSKBMemoryProvider(available=kb_available)
            prefetch = kb.prefetch(question, session_id=session_id, turn_id=turn_id)
            runtime = DSToolRuntime(kb, session_id, turn_id, caller_user_id)
            state = DSRunState(
                ds_run_id=ds_run_id,
                session_id=session_id,
                turn_id=turn_id,
                question=question,
                caller_user_id=caller_user_id,
                kb=kb,
                prefetch=prefetch,
                runtime=runtime,
                raw_trace={
                    "ds_run_id": ds_run_id,
                    "domain": DEFAULT_DOMAIN.to_dict(),
                    "session_id": session_id,
                    "turn_id": turn_id,
                    "caller_user_id": caller_user_id,
                    "question": question,
                    "bio": prefetch.bio.to_dict(),
                    "curated_snapshot": prefetch.curated_snapshot.to_dict(),
                    "tool_results": [],
                    "key_findings": [],
                    "workflow_steps": [],
                },
            )
            self.runs[ds_run_id] = state
            return state

    def get_run(self, ds_run_id: str) -> DSRunState | None:
        with self._lock:
            return self.runs.get(ds_run_id)

    def require_run(self, ds_run_id: str) -> DSRunState:
        state = self.get_run(ds_run_id)
        if state is None:
            raise KeyError(f"Unknown ds_run_id: {ds_run_id}")
        return state

    def record_trace(self, ds_run_id: str, final_answer: str | None = None) -> dict[str, Any]:
        with self._lock:
            state = self.require_run(ds_run_id)
            if final_answer:
                state.set_final_answer(final_answer)
            return state.trace()

    def hermes_memory_entry(self, ds_run_id: str) -> str:
        with self._lock:
            return self.require_run(ds_run_id).hermes_memory_entry()

    def persist_to_hermes_memory(self, ds_run_id: str) -> dict[str, Any]:
        content = self.hermes_memory_entry(ds_run_id)
        memory_limit, user_limit = _load_hermes_memory_limits()
        try:
            from tools.memory_tool import MemoryStore

            store = MemoryStore(
                memory_char_limit=memory_limit,
                user_char_limit=user_limit,
            )
            store.load_from_disk()
            result = store.add("memory", content)
        except ModuleNotFoundError as exc:
            if exc.name != "yaml":
                return {"success": False, "error": str(exc)}
            return self._fallback_persist_to_hermes_memory(content, reason="memory_tool import failed: missing yaml")
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return result

    def _fallback_persist_to_hermes_memory(self, content: str, *, reason: str) -> dict[str, Any]:
        """Persist DS summaries even when Hermes MemoryStore deps are unavailable.

        This keeps the DS Hermes smoke path runnable in sparse environments while
        still using the same MEMORY.md file location and delimiter semantics.
        If the new entry exceeds capacity, evict the oldest entries until it fits.
        """
        memory_limit, _ = _load_hermes_memory_limits()

        from hermes_constants import get_hermes_home

        memory_dir = get_hermes_home() / "memories"
        memory_dir.mkdir(parents=True, exist_ok=True)
        memory_path = memory_dir / "MEMORY.md"

        entries = self._read_memory_entries(memory_path)
        if content in entries:
            usage = len(HERMES_MEMORY_ENTRY_DELIMITER.join(entries))
            return {
                "success": True,
                "added": False,
                "usage": f"{usage}/{memory_limit}",
                "fallback": reason,
            }

        new_entries = entries + [content]
        serialized = HERMES_MEMORY_ENTRY_DELIMITER.join(new_entries)
        evicted = 0
        while len(serialized) > memory_limit and len(new_entries) > 1:
            new_entries = new_entries[1:]
            evicted += 1
            serialized = HERMES_MEMORY_ENTRY_DELIMITER.join(new_entries)

        if len(serialized) > memory_limit:
            return {
                "success": False,
                "error": f"Single entry ({len(content)} chars) exceeds memory limit ({memory_limit}).",
                "fallback": reason,
            }

        payload = serialized.strip()
        self._atomic_write(memory_path, payload + ("\n" if payload else ""))
        result: dict[str, Any] = {
            "success": True,
            "added": True,
            "usage": f"{len(serialized)}/{memory_limit}",
            "fallback": reason,
        }
        if evicted:
            result["evicted"] = evicted
        return result

    @staticmethod
    def _read_memory_entries(path: Path) -> list[str]:
        if not path.exists():
            return []
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        return [entry.strip() for entry in raw.split(HERMES_MEMORY_ENTRY_DELIMITER) if entry.strip()]

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        with NamedTemporaryFile("w", delete=False, dir=path.parent, encoding="utf-8") as tmp:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_path = Path(tmp.name)
        os.replace(tmp_path, path)

    def session_search(self, query: str, caller_user_id: str) -> list[SessionSearchResult]:
        return []


def query_plan_from_dict(plan: dict[str, Any]) -> QueryPlan:
    if not isinstance(plan, dict):
        plan = {}
    limit = plan.get("limit", 100)
    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 100
    return QueryPlan(
        metric=str(plan.get("metric", "")),
        table=str(plan.get("table", "")),
        dimensions=tuple(plan.get("dimensions") or ()),
        filters=dict(plan.get("filters") or {}),
        time_window=dict(plan.get("time_window") or {}),
        comparison=plan.get("comparison"),
        limit=limit_int,
    )


def _tokenize(text: str) -> set[str]:
    return {part.strip(".,?!:;()[]'\"").lower() for part in text.split() if len(part.strip(".,?!:;()[]'\"")) > 2}


def _trace_search_text(trace: dict[str, Any]) -> str:
    parts = [str(trace.get("question", "")), str(trace.get("approved_final_answer", ""))]
    for finding in trace.get("key_findings", []):
        if isinstance(finding, dict):
            parts.extend(str(value) for value in finding.values())
    bio = trace.get("bio", {})
    if isinstance(bio, dict):
        parts.extend(str(value) for value in bio.values())
    return " ".join(parts)


STORE = DSRuntimeStore()
