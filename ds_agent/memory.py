from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from ds_agent.domain import DEFAULT_DOMAIN
from ds_agent.models import BusinessIntentObject, ContextToken, CuratedSnapshot, Document
from ds_agent.synthetic_data import DOCUMENTS, METRICS, REFERENCE_DATE


def _tokenize(text: str) -> set[str]:
    return {part.strip(".,?!:;()[]").lower() for part in text.split() if len(part.strip(".,?!:;()[]")) > 2}


@dataclass
class PrefetchResult:
    bio: BusinessIntentObject
    context_token: ContextToken | None
    retrieved_docs: list[Document]
    curated_snapshot: CuratedSnapshot
    clarify_question: str | None = None


@dataclass
class DSKBMemoryProvider:
    """Local stand-in for the planned DS KB memory-provider plugin."""

    available: bool = True
    confidence_threshold: float = 0.70
    tokens: dict[str, ContextToken] = field(default_factory=dict)

    def is_available(self) -> bool:
        return self.available

    def prefetch(self, question: str, session_id: str, turn_id: str) -> PrefetchResult:
        if not self.available:
            bio = BusinessIntentObject(
                feature=None,
                metric=None,
                time_window={},
                intents=[],
                known_context=[],
                conflicts=[],
                unresolved_entities=["ds_kb"],
                confidence=0.0,
                source_doc_ids=[],
            )
            return PrefetchResult(
                bio=bio,
                context_token=None,
                retrieved_docs=[],
                curated_snapshot=self._build_curated_snapshot([], bio),
                clarify_question="DS KB is unavailable.",
            )

        docs = self._retrieve(question)
        bio = self._build_bio(question, docs)
        snapshot = self._build_curated_snapshot(docs, bio)
        if bio.confidence < self.confidence_threshold or bio.unresolved_entities:
            clarify = "Which feature, metric, and time window should I use for this analysis?"
            return PrefetchResult(bio=bio, context_token=None, retrieved_docs=docs, curated_snapshot=snapshot, clarify_question=clarify)

        raw = json.dumps(bio.to_dict(), sort_keys=True)
        bio_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        token = ContextToken(
            token=f"ctx_{uuid4().hex[:20]}",
            session_id=session_id,
            turn_id=turn_id,
            bio_hash=bio_hash,
            created_at=datetime.now(timezone.utc),
        )
        self.tokens[token.token] = token
        return PrefetchResult(bio=bio, context_token=token, retrieved_docs=docs, curated_snapshot=snapshot)

    def validate_context_token(self, token: str | None, session_id: str, turn_id: str) -> bool:
        if not token:
            return False
        stored = self.tokens.get(token)
        return bool(stored and stored.session_id == session_id and stored.turn_id == turn_id)

    def _retrieve(self, question: str, limit: int = 4) -> list[Document]:
        q_tokens = _tokenize(question)
        scored: list[tuple[int, Document]] = []
        for doc in DOCUMENTS:
            haystack = _tokenize(" ".join((doc.title, doc.body, doc.feature, " ".join(doc.entities))))
            overlap = len(q_tokens & haystack)
            recency_bonus = max(0, 45 - (REFERENCE_DATE - doc.updated_at).days) // 15
            score = overlap * 5 + recency_bonus
            if score > 0:
                scored.append((score, doc))
        return [doc for _, doc in sorted(scored, key=lambda item: (-item[0], item[1].doc_id))[:limit]]

    def _build_bio(self, question: str, docs: list[Document]) -> BusinessIntentObject:
        q = question.lower()
        feature = DEFAULT_DOMAIN.default_feature if "bundle" in q or any(d.feature == DEFAULT_DOMAIN.default_feature for d in docs[:2]) else None
        metric = "gmv" if "gmv" in q or "gross sales" in q else None
        if metric is None and "orders" in q:
            metric = "orders"
        if metric is None and "conversion" in q:
            metric = "checkout_conversion"

        time_window = self._extract_time_window(q)
        intents = []
        if any(word in q for word in ("why", "drop", "decline", "change")):
            intents.append("diagnostic")
        if any(word in q for word in ("what", "how much", "show")):
            intents.append("descriptive")
        if any(word in q for word in ("fix", "next", "action", "recommend")):
            intents.append("action")
        if not intents:
            intents = ["descriptive"]

        known_context = [doc.body for doc in docs[:3]]
        conflicts = []
        if any("legacy label gross sales" in doc.body.lower() for doc in docs):
            conflicts.append("Dashboard uses legacy label 'gross sales'; metric registry canonical name is GMV.")

        unresolved = []
        if not feature:
            unresolved.append("feature")
        if not metric:
            unresolved.append("metric")
        if not time_window:
            unresolved.append("time_window")

        confidence = 0.92
        confidence -= 0.15 * len(unresolved)
        if not docs:
            confidence -= 0.30
        if conflicts:
            confidence -= 0.03

        return BusinessIntentObject(
            feature=feature,
            metric=metric,
            time_window=time_window,
            intents=intents,
            known_context=known_context,
            conflicts=conflicts,
            unresolved_entities=unresolved,
            confidence=round(max(0.0, confidence), 2),
            source_doc_ids=[doc.doc_id for doc in docs],
        )

    def _extract_time_window(self, question: str) -> dict[str, str]:
        if "last week" in question or "weekly" in question:
            return {
                "current_start": "2026-04-20",
                "current_end": "2026-04-26",
                "comparison_start": "2026-04-13",
                "comparison_end": "2026-04-19",
                "label": "last week vs prior week",
            }
        if "april" in question or "apr" in question:
            return {
                "current_start": "2026-04-01",
                "current_end": "2026-04-30",
                "label": "April 2026",
            }
        return {}

    def _build_curated_snapshot(self, docs: list[Document], bio: BusinessIntentObject) -> CuratedSnapshot:
        metric_defs = []
        if bio.metric and bio.metric in METRICS:
            metric = METRICS[bio.metric]
            metric_defs.append(f"{metric.name}:{metric.table}.{metric.column}")
        return CuratedSnapshot(
            selected_doc_ids=[doc.doc_id for doc in docs],
            selected_metric_defs=metric_defs,
            snapshot_created_at=datetime.now(timezone.utc).isoformat(),
        )
