from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from ds_agent.lark_tool import SyntheticLarkTool
from ds_agent.memory import PrefetchResult
from ds_agent.models import BusinessIntentObject, CuratedSnapshot, Finding, SessionSearchResult

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None


ENTRY_DELIMITER = "\n§\n"
DEFAULT_MEMORY_CHAR_LIMIT = 2200
DEFAULT_USER_CHAR_LIMIT = 1375


def get_ds_agent_home() -> Path:
    raw = os.getenv("DS_AGENT_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".ds-agent"


def _tokenize(text: str) -> set[str]:
    return {
        part.strip(".,?!:;()[]'\"").lower()
        for part in text.split()
        if len(part.strip(".,?!:;()[]'\"")) > 2
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_dumps(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)


@dataclass(frozen=True)
class FrozenMemorySnapshot:
    memory_text: str
    user_text: str
    snapshot_created_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "memory": self.memory_text,
            "user": self.user_text,
            "snapshot_created_at": self.snapshot_created_at,
        }


@dataclass
class WorkingMemoryEnvelope:
    """Layer 1 working memory for the current DS turn."""

    session_id: str
    turn_id: str
    caller_user_id: str
    question: str
    frozen_memory_snapshot: FrozenMemorySnapshot
    external_recall_block: str
    reasoning_details: list[str] = field(default_factory=list)

    def add_reasoning(self, detail: str) -> None:
        detail = (detail or "").strip()
        if detail:
            self.reasoning_details.append(detail)


class BuiltinLongTermMemoryStore:
    """Standalone memory.md / user.md store with frozen-snapshot semantics."""

    def __init__(
        self,
        root: Path,
        *,
        memory_char_limit: int = DEFAULT_MEMORY_CHAR_LIMIT,
        user_char_limit: int = DEFAULT_USER_CHAR_LIMIT,
    ) -> None:
        self.root = root
        self.memory_path = self.root / "memory" / "memory.md"
        self.user_path = self.root / "memory" / "user.md"
        self.memory_char_limit = memory_char_limit
        self.user_char_limit = user_char_limit
        self._lock = threading.RLock()

    def load_snapshot(self) -> FrozenMemorySnapshot:
        self._ensure_parent_dirs()
        return FrozenMemorySnapshot(
            memory_text=self._render_block(self._read_entries("memory")),
            user_text=self._render_block(self._read_entries("user")),
            snapshot_created_at=_now_iso(),
        )

    def add(self, target: str, content: str) -> dict[str, Any]:
        cleaned = (content or "").strip()
        if not cleaned:
            return {"success": False, "error": "Content cannot be empty."}

        path = self._path_for(target)
        limit = self.memory_char_limit if target == "memory" else self.user_char_limit

        with self._memory_lock(path):
            entries = self._read_entries(target)
            if cleaned in entries:
                return {"success": True, "added": False, "usage": self._usage(target, entries)}

            new_entries = entries + [cleaned]
            serialized = ENTRY_DELIMITER.join(new_entries)
            if len(serialized) > limit:
                return {
                    "success": False,
                    "error": f"{target}.md would exceed {limit} chars.",
                    "usage": self._usage(target, entries),
                }

            self._write_entries(target, new_entries)
            return {"success": True, "added": True, "usage": self._usage(target, new_entries)}

    def read_entries(self, target: str) -> list[str]:
        return self._read_entries(target)

    @contextmanager
    def _memory_lock(self, path: Path):
        lock_path = path.with_suffix(path.suffix + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "a+", encoding="utf-8") as lock_file:
            if fcntl is not None:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                if fcntl is not None:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _usage(self, target: str, entries: list[str]) -> str:
        limit = self.memory_char_limit if target == "memory" else self.user_char_limit
        return f"{len(ENTRY_DELIMITER.join(entries))}/{limit}"

    def _path_for(self, target: str) -> Path:
        return self.user_path if target == "user" else self.memory_path

    def _ensure_parent_dirs(self) -> None:
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        self.user_path.parent.mkdir(parents=True, exist_ok=True)

    def _read_entries(self, target: str) -> list[str]:
        path = self._path_for(target)
        if not path.exists():
            return []
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        return [entry.strip() for entry in raw.split(ENTRY_DELIMITER) if entry.strip()]

    def _write_entries(self, target: str, entries: list[str]) -> None:
        self._ensure_parent_dirs()
        path = self._path_for(target)
        payload = ENTRY_DELIMITER.join(entries).strip()
        self._atomic_write(path, payload + ("\n" if payload else ""))

    def _atomic_write(self, path: Path, content: str) -> None:
        with NamedTemporaryFile("w", delete=False, dir=path.parent, encoding="utf-8") as tmp:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_path = Path(tmp.name)
        os.replace(tmp_path, path)

    def _render_block(self, entries: list[str]) -> str:
        if not entries:
            return ""
        return "\n".join(f"- {entry}" for entry in entries)


class SessionHistoryStore:
    """Persistent session history with transcript events and FTS search."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.db_path = self.root / "history" / "session_history.sqlite3"
        self._lock = threading.RLock()
        self._fts_enabled = False
        self._ensure_schema()

    def record_turn(
        self,
        *,
        trace: dict[str, Any],
        session_id: str,
        turn_id: str,
        caller_user_id: str,
        question: str,
        final_answer: str,
        reasoning_details: list[str],
        tool_results: list[dict[str, Any]],
        key_findings: list[dict[str, Any]],
        bio: BusinessIntentObject | None,
        curated_snapshot: CuratedSnapshot | None,
    ) -> None:
        trace_id = str(trace.get("trace_id") or f"trace_{turn_id}")
        created_at = str(trace.get("trace_created_at") or _now_iso())
        findings_text = "\n".join(
            str(item.get("summary", ""))
            for item in key_findings
            if isinstance(item, dict) and item.get("summary")
        )
        reasoning_text = "\n".join(reasoning_details)
        sources_text = " ".join((bio.source_doc_ids if bio else []) or [])

        episode_row = (
            trace_id,
            session_id,
            turn_id,
            caller_user_id,
            question,
            final_answer,
            created_at,
            _json_dumps(trace),
            _json_dumps(reasoning_details),
            _json_dumps(tool_results),
            _json_dumps(key_findings),
            _json_dumps(bio.to_dict() if bio else {}),
            _json_dumps(curated_snapshot.to_dict() if curated_snapshot else {}),
        )

        transcript_rows = [
            (trace_id, "user", question, "", "", "", created_at),
        ]
        for index, detail in enumerate(reasoning_details, start=1):
            transcript_rows.append(
                (
                    trace_id,
                    "assistant",
                    "",
                    detail,
                    "",
                    f"reasoning_{index:03d}",
                    created_at,
                )
            )
        for index, tool_result in enumerate(tool_results, start=1):
            transcript_rows.append(
                (
                    trace_id,
                    "tool",
                    _json_dumps(tool_result),
                    "",
                    str(tool_result.get("tool", "")),
                    f"tool_{index:03d}",
                    created_at,
                )
            )
        transcript_rows.append((trace_id, "assistant", final_answer, "", "", "", created_at))

        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO episodes (
                    trace_id, session_id, turn_id, caller_user_id, question,
                    final_answer, created_at, trace_json, reasoning_json,
                    tool_results_json, key_findings_json, bio_json,
                    curated_snapshot_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                episode_row,
            )
            conn.execute("DELETE FROM transcript_events WHERE trace_id = ?", (trace_id,))
            conn.executemany(
                """
                INSERT INTO transcript_events (
                    trace_id, role, content, reasoning, tool_name, tool_call_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                transcript_rows,
            )
            if self._fts_enabled:
                conn.execute("DELETE FROM episode_fts WHERE trace_id = ?", (trace_id,))
                conn.execute(
                    """
                    INSERT INTO episode_fts (
                        trace_id, caller_user_id, session_id, question,
                        final_answer, findings, reasoning, sources
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        trace_id,
                        caller_user_id,
                        session_id,
                        question,
                        final_answer,
                        findings_text,
                        reasoning_text,
                        sources_text,
                    ),
                )
            conn.commit()

    def search(self, query: str, caller_user_id: str, *, limit: int = 5) -> list[SessionSearchResult]:
        query = (query or "").strip()
        if not query:
            return self._recent(caller_user_id, limit=limit)
        if self._fts_enabled:
            try:
                rows = self._search_fts(query, caller_user_id, limit=limit)
                if rows:
                    return rows
            except sqlite3.OperationalError:
                pass
        return self._search_fallback(query, caller_user_id, limit=limit)

    def recent_traces(self, *, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT trace_json FROM episodes ORDER BY created_at DESC LIMIT ?",
                (max(1, limit),),
            ).fetchall()
        traces = []
        for row in rows:
            try:
                traces.append(json.loads(str(row[0])))
            except json.JSONDecodeError:
                continue
        traces.reverse()
        return traces

    def count_episodes(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM episodes").fetchone()
        return int(row[0] if row else 0)

    def recent_episode_payloads(self, *, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT caller_user_id, question, bio_json, curated_snapshot_json, key_findings_json
                FROM episodes
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, limit),),
            ).fetchall()
        payloads: list[dict[str, Any]] = []
        for row in rows:
            payloads.append(
                {
                    "caller_user_id": str(row[0]),
                    "question": str(row[1]),
                    "bio": json.loads(str(row[2]) or "{}"),
                    "curated_snapshot": json.loads(str(row[3]) or "{}"),
                    "key_findings": json.loads(str(row[4]) or "[]"),
                }
            )
        return payloads

    def _ensure_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS episodes (
                    trace_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    turn_id TEXT NOT NULL,
                    caller_user_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    final_answer TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    trace_json TEXT NOT NULL,
                    reasoning_json TEXT NOT NULL,
                    tool_results_json TEXT NOT NULL,
                    key_findings_json TEXT NOT NULL,
                    bio_json TEXT NOT NULL,
                    curated_snapshot_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transcript_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    reasoning TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    tool_call_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_episodes_caller_time ON episodes (caller_user_id, created_at DESC)"
            )
            try:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS episode_fts USING fts5(
                        trace_id UNINDEXED,
                        caller_user_id UNINDEXED,
                        session_id UNINDEXED,
                        question,
                        final_answer,
                        findings,
                        reasoning,
                        sources
                    )
                    """
                )
                self._fts_enabled = True
            except sqlite3.OperationalError:
                self._fts_enabled = False
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _recent(self, caller_user_id: str, *, limit: int) -> list[SessionSearchResult]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT trace_id, question, caller_user_id, created_at, key_findings_json
                FROM episodes
                WHERE caller_user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (caller_user_id, max(1, limit)),
            ).fetchall()
        return [self._row_to_search_result(row, score=1) for row in rows]

    def _search_fts(self, query: str, caller_user_id: str, *, limit: int) -> list[SessionSearchResult]:
        match = " OR ".join(f'"{token}"' for token in sorted(_tokenize(query))) or f'"{query}"'
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.trace_id, e.question, e.caller_user_id, e.created_at, e.key_findings_json
                FROM episode_fts f
                JOIN episodes e ON e.trace_id = f.trace_id
                WHERE e.caller_user_id = ?
                  AND f.episode_fts MATCH ?
                ORDER BY bm25(episode_fts)
                LIMIT ?
                """,
                (caller_user_id, match, max(1, limit)),
            ).fetchall()
        return [self._row_to_search_result(row, score=10 - index) for index, row in enumerate(rows)]

    def _search_fallback(self, query: str, caller_user_id: str, *, limit: int) -> list[SessionSearchResult]:
        query_tokens = _tokenize(query)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT trace_id, question, caller_user_id, created_at, key_findings_json, trace_json
                FROM episodes
                WHERE caller_user_id = ?
                ORDER BY created_at DESC
                """,
                (caller_user_id,),
            ).fetchall()

        scored: list[tuple[int, sqlite3.Row]] = []
        for row in rows:
            haystack = str(row["question"])
            try:
                trace = json.loads(str(row["trace_json"]))
                haystack += " " + _json_dumps(trace.get("key_findings", []))
                haystack += " " + str(trace.get("approved_final_answer", ""))
            except json.JSONDecodeError:
                pass
            score = len(query_tokens & _tokenize(haystack))
            if score > 0:
                scored.append((score, row))

        ordered = [
            row
            for _, row in sorted(
                scored,
                key=lambda item: (-item[0], str(item[1]["created_at"]), str(item[1]["trace_id"])),
            )[: max(1, limit)]
        ]
        return [self._row_to_search_result(row, score=len(query_tokens)) for row in ordered]

    def _row_to_search_result(self, row: sqlite3.Row, *, score: int) -> SessionSearchResult:
        findings = json.loads(str(row["key_findings_json"]) or "[]")
        summaries = [
            str(item.get("summary", ""))
            for item in findings
            if isinstance(item, dict) and item.get("summary")
        ]
        return SessionSearchResult(
            trace_id=str(row["trace_id"]),
            question=str(row["question"]),
            caller_user_id=str(row["caller_user_id"]),
            timestamp=str(row["created_at"]),
            key_findings=summaries,
            score=max(1, score),
        )


@dataclass
class DSMemoryFactory:
    """Hermes-style memory factory adapted for the standalone DS agent."""

    home: Path = field(default_factory=get_ds_agent_home)
    background_review_every: int = 10
    lark_tool: SyntheticLarkTool = field(default_factory=SyntheticLarkTool)
    traces: list[dict[str, Any]] = field(default_factory=list)
    _frozen_snapshot: FrozenMemorySnapshot | None = field(default=None, init=False, repr=False)
    _current_session_id: str = field(default="", init=False, repr=False)

    def __post_init__(self) -> None:
        self.home = self.home.expanduser()
        self.long_term_store = BuiltinLongTermMemoryStore(self.home)
        self.history_store = SessionHistoryStore(self.home)
        self.traces = self.history_store.recent_traces(limit=25)

    def start_session(self, session_id: str) -> FrozenMemorySnapshot:
        self._current_session_id = session_id
        self._frozen_snapshot = self.long_term_store.load_snapshot()
        return self._frozen_snapshot

    def frozen_snapshot(self) -> FrozenMemorySnapshot:
        if self._frozen_snapshot is None:
            return self.start_session(self._current_session_id or f"session_{datetime.now(timezone.utc).timestamp()}")
        return self._frozen_snapshot

    def begin_turn(
        self,
        *,
        session_id: str,
        turn_id: str,
        caller_user_id: str,
        question: str,
        prefetch: PrefetchResult,
    ) -> WorkingMemoryEnvelope:
        if self._frozen_snapshot is None or self._current_session_id != session_id:
            self.start_session(session_id)

        working_memory = WorkingMemoryEnvelope(
            session_id=session_id,
            turn_id=turn_id,
            caller_user_id=caller_user_id,
            question=question,
            frozen_memory_snapshot=self.frozen_snapshot(),
            external_recall_block=self.build_external_recall_block(question=question, prefetch=prefetch),
        )
        working_memory.add_reasoning(
            "Loaded frozen memory snapshot at session start; current-turn memory writes will not change this snapshot until the next session."
        )
        if prefetch.retrieved_docs:
            working_memory.add_reasoning(
                "Prefetched DS KB context from docs: "
                + ", ".join(doc.doc_id for doc in prefetch.retrieved_docs[:4])
            )
        if prefetch.context_token:
            working_memory.add_reasoning(f"Minted context token {prefetch.context_token.token} for this turn.")
        else:
            working_memory.add_reasoning("No context token minted for this turn; warehouse access must fail closed.")
        return working_memory

    def build_external_recall_block(self, *, question: str, prefetch: PrefetchResult) -> str:
        sections: list[str] = []
        snapshot = self.frozen_snapshot()
        if snapshot.memory_text:
            sections.append("```memory.md\n" + snapshot.memory_text + "\n```")
        if snapshot.user_text:
            sections.append("```user.md\n" + snapshot.user_text + "\n```")

        if prefetch.retrieved_docs:
            lines = ["```ds-prefetch"]
            for doc in prefetch.retrieved_docs:
                lines.append(f"- {doc.doc_id}: {doc.title} ({doc.source_url})")
            lines.append("```")
            sections.append("\n".join(lines))

        if prefetch.bio.feature:
            lark_block = self.lark_tool.build_recall_block(
                query=question,
                feature=prefetch.bio.feature,
                after=prefetch.bio.time_window.get("current_start") if prefetch.bio.time_window else None,
            )
            if lark_block:
                sections.append(lark_block)

        return "\n\n".join(section for section in sections if section.strip())

    def sync_turn(
        self,
        *,
        trace: dict[str, Any],
        session_id: str,
        turn_id: str,
        caller_user_id: str,
        question: str,
        final_answer: str,
        reasoning_details: list[str],
        tool_results: list[dict[str, Any]],
        key_findings: list[dict[str, Any]],
        bio: BusinessIntentObject | None,
        curated_snapshot: CuratedSnapshot | None,
    ) -> list[str]:
        notes = self.flush_memories(
            caller_user_id=caller_user_id,
            bio=bio,
            curated_snapshot=curated_snapshot,
            findings=key_findings,
        )
        notes.extend(self.background_review())
        trace["memory_flush_notes"] = list(notes)

        self.traces.append(trace)
        self.traces = self.traces[-25:]
        self.history_store.record_turn(
            trace=trace,
            session_id=session_id,
            turn_id=turn_id,
            caller_user_id=caller_user_id,
            question=question,
            final_answer=final_answer,
            reasoning_details=reasoning_details,
            tool_results=tool_results,
            key_findings=key_findings,
            bio=bio,
            curated_snapshot=curated_snapshot,
        )
        return notes

    def session_search(self, query: str, caller_user_id: str) -> list[SessionSearchResult]:
        return self.history_store.search(query, caller_user_id)

    def search_lark(self, query: str, *, feature: str | None = None, after: str | None = None) -> dict[str, Any]:
        result = self.lark_tool.search_threads(query=query, feature=feature, after=after)
        return result.to_dict()

    def flush_memories(
        self,
        *,
        caller_user_id: str,
        bio: BusinessIntentObject | None,
        curated_snapshot: CuratedSnapshot | None,
        findings: list[dict[str, Any]],
    ) -> list[str]:
        notes: list[str] = []
        for candidate in self._memory_candidates(bio, curated_snapshot, findings):
            result = self.long_term_store.add("memory", candidate)
            if result.get("success") and result.get("added"):
                notes.append(f"Flushed memory.md: {candidate}")

        for candidate in self._user_candidates(caller_user_id, bio):
            result = self.long_term_store.add("user", candidate)
            if result.get("success") and result.get("added"):
                notes.append(f"Flushed user.md: {candidate}")
        return notes

    def background_review(self) -> list[str]:
        if self.background_review_every <= 0:
            return []
        if (self.history_store.count_episodes() + 1) % self.background_review_every != 0:
            return []

        notes: list[str] = []
        recent = self.history_store.recent_episode_payloads(limit=self.background_review_every)
        feature_counts: dict[str, int] = {}
        caller_feature_counts: dict[tuple[str, str], int] = {}
        for episode in recent:
            bio = episode.get("bio") or {}
            caller_user_id = str(episode.get("caller_user_id", "") or "")
            feature = str(bio.get("feature", "") or "")
            if feature:
                feature_counts[feature] = feature_counts.get(feature, 0) + 1
                if caller_user_id:
                    key = (caller_user_id, feature)
                    caller_feature_counts[key] = caller_feature_counts.get(key, 0) + 1

        for feature, count in sorted(feature_counts.items()):
            if count >= 2:
                candidate = f"Repeated DS review focus: {feature} appeared in {count} of the latest {self.background_review_every} turns."
                result = self.long_term_store.add("memory", candidate)
                if result.get("success") and result.get("added"):
                    notes.append(f"Background review added memory.md: {candidate}")

        for (caller_user_id, feature), count in sorted(caller_feature_counts.items()):
            if caller_user_id and caller_user_id != "demo.ds@example.com" and count >= 2:
                candidate = f"{caller_user_id} frequently investigates {feature} in DS analysis sessions."
                result = self.long_term_store.add("user", candidate)
                if result.get("success") and result.get("added"):
                    notes.append(f"Background review added user.md: {candidate}")
        return notes

    def _memory_candidates(
        self,
        bio: BusinessIntentObject | None,
        curated_snapshot: CuratedSnapshot | None,
        findings: list[dict[str, Any]],
    ) -> list[str]:
        candidates: list[str] = []
        if bio and bio.feature and bio.metric:
            candidates.append(f"Canonical DS scope for {bio.feature}: primary KPI is {bio.metric}.")
        if curated_snapshot:
            for metric_def in curated_snapshot.selected_metric_defs[:2]:
                candidates.append(f"Canonical metric mapping: {metric_def}.")
        if bio:
            for conflict in bio.conflicts[:2]:
                candidates.append(f"Analytics caveat: {conflict}")
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            summary = str(finding.get("summary", "") or "").strip()
            if not summary:
                continue
            lower_summary = summary.lower()
            if "experiment" in lower_summary or "returning user" in lower_summary:
                candidates.append(f"Recent DS finding: {summary}")

        deduped: list[str] = []
        seen: set[str] = set()
        for candidate in candidates:
            if candidate not in seen:
                seen.add(candidate)
                deduped.append(candidate)
        return deduped

    def _user_candidates(self, caller_user_id: str, bio: BusinessIntentObject | None) -> list[str]:
        if not caller_user_id or caller_user_id == "demo.ds@example.com" or bio is None or not bio.feature:
            return []
        return [f"{caller_user_id} has active DS work scoped to {bio.feature}."]
