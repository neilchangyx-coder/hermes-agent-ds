from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ds_agent.models import BusinessIntentObject, ContextToken, CuratedSnapshot, Document
from ds_agent.synthetic_data import DOCUMENTS, EXPERIMENTS, METRICS, REFERENCE_DATE


_STOPWORDS = {
    "about",
    "also",
    "and",
    "both",
    "did",
    "does",
    "from",
    "had",
    "has",
    "have",
    "into",
    "our",
    "that",
    "the",
    "their",
    "them",
    "then",
    "this",
    "was",
    "were",
    "what",
    "when",
    "with",
    "would",
    "your",
}


def _tokenize(text: str) -> set[str]:
    return {
        part
        for part in (
            raw.strip(".,?!:;()[]").lower()
            for raw in text.split()
        )
        if len(part) > 2 and part not in _STOPWORDS
    }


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
            clarify = self._build_clarify_question(bio)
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
            if overlap > 0:
                scored.append((score, doc))
        return [doc for _, doc in sorted(scored, key=lambda item: (-item[0], item[1].doc_id))[:limit]]

    def _build_clarify_question(self, bio: BusinessIntentObject) -> str:
        unresolved = list(bio.unresolved_entities)
        feature_label = self._feature_label(bio.feature)
        metric_label = self._metric_label(bio.metric)
        time_label = str(bio.time_window.get("label") or "").strip() if bio.time_window else ""

        if unresolved == ["time_window"]:
            if feature_label and metric_label:
                return (
                    f"Which time window should I use for {feature_label} {metric_label} performance? "
                    "For example, a specific day, last week, or April 2026."
                )
            if feature_label:
                return (
                    f"Which time window should I use for {feature_label} performance? "
                    "For example, a specific day, last week, or April 2026."
                )
            return "Which time window should I use for this analysis? For example, a specific day, last week, or April 2026."

        if unresolved == ["metric"]:
            if feature_label and time_label:
                return f"Which metric should I use for {feature_label} during {time_label}?"
            if feature_label:
                return f"Which metric should I use for {feature_label}?"
            return "Which metric should I use for this analysis?"

        if unresolved == ["feature"]:
            if metric_label and time_label:
                return f"Which feature should I analyze for {metric_label} during {time_label}?"
            if metric_label:
                return f"Which feature should I analyze for {metric_label}?"
            return "Which feature should I analyze?"

        if set(unresolved) == {"metric", "time_window"}:
            if feature_label:
                return (
                    f"Which metric and time window should I use for {feature_label}? "
                    "For example, GMV last week or checkout conversion in April 2026."
                )
            return "Which metric and time window should I use for this analysis?"

        if set(unresolved) == {"feature", "time_window"}:
            if metric_label:
                return (
                    f"Which feature and time window should I use for {metric_label}? "
                    "For example, Flash Sale last week or Bundle Discount in April 2026."
                )
            return "Which feature and time window should I use for this analysis?"

        if set(unresolved) == {"feature", "metric"}:
            if time_label:
                return f"Which feature and metric should I use for {time_label}?"
            return "Which feature and metric should I use for this analysis?"

        return "Which feature, metric, and time window should I use for this analysis?"

    def _feature_label(self, feature: str | None) -> str:
        if not feature:
            return ""
        return str(feature).replace("_", " ").strip().title()

    def _metric_label(self, metric: str | None) -> str:
        if not metric:
            return ""
        acronyms = {
            "aov": "AOV",
            "ctr": "CTR",
            "cvr": "CVR",
            "dau": "DAU",
            "gmv": "GMV",
            "mau": "MAU",
        }
        metric_key = str(metric).strip().lower()
        return acronyms.get(metric_key, metric_key.replace("_", " "))

    def _build_bio(self, question: str, docs: list[Document]) -> BusinessIntentObject:
        q = question.lower()
        assumption_notes: list[str] = []

        # Feature extraction - check question text and retrieved docs
        feature = None
        if "bundle discount" in q or "bundle" in q:
            feature = "bundle_discount"
        elif "loyalty" in q or "tier" in q:
            feature = "loyalty_program"
        elif "referral" in q:
            feature = "referral_campaign"
        elif "flash sale" in q or "flash" in q:
            feature = "flash_sale"

        # Fall back to feature from top retrieved docs
        if feature is None and docs:
            top_features = [d.feature for d in docs[:2] if d.feature]
            if top_features:
                feature = top_features[0]

        experiment_id, experiment = self._resolve_experiment(q, docs, feature)
        if feature is None and experiment:
            inferred_feature = str(experiment.get("feature", "") or "").strip()
            if inferred_feature:
                feature = inferred_feature
                assumption_notes.append(
                    f"Assumption: treating {experiment_id} as feature `{inferred_feature}`."
                )

        # Metric extraction
        metric = None
        if "gmv" in q or "gross sales" in q or "gross merchand" in q:
            metric = "gmv"
        elif "retention" in q or "d7" in q or "d30" in q:
            metric = "retention_rate"
        elif "orders" in q:
            metric = "orders"
        elif "checkout conversion" in q or "conversion rate" in q:
            metric = "checkout_conversion"
        elif "cvr" in q:
            metric = "cvr"
        elif "ctr" in q or "click-through" in q:
            metric = "ctr"
        elif "aov" in q or "average order" in q:
            metric = "aov"
        elif "dau" in q or "daily active" in q:
            metric = "dau"
        elif "mau" in q or "monthly active" in q:
            metric = "mau"
        elif "revenue" in q or "net revenue" in q:
            metric = "revenue"
        elif "session duration" in q or "session time" in q:
            metric = "session_duration"

        # Fall back to metric hints from docs
        if metric is None and docs:
            for doc in docs[:3]:
                if "gmv" in doc.entities or "gmv" in doc.body.lower():
                    metric = "gmv"
                    break
                if "retention" in doc.entities or "retention" in doc.body.lower():
                    metric = "retention_rate"
                    break
                if "conversion" in doc.body.lower():
                    metric = "checkout_conversion"
                    break

        if metric is None and experiment:
            primary_metric = str(experiment.get("primary_metric", "") or "").strip()
            if primary_metric:
                metric = primary_metric
                assumption_notes.append(
                    f"Assumption: using `{primary_metric}` because {experiment_id} lists it as the primary KPI."
                )

        time_window = self._extract_time_window(q)
        if not time_window and experiment:
            recommended = experiment.get("recommended_time_window")
            if isinstance(recommended, dict) and recommended.get("current_start") and recommended.get("current_end"):
                time_window = dict(recommended)
                label = str(time_window.get("label", "recommended experiment window") or "recommended experiment window")
                assumption_notes.append(
                    f"Assumption: using `{label}` for {experiment_id} because the question did not specify a time window."
                )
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
        conflicts.extend(assumption_notes)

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
        if any("legacy label" in conflict.lower() for conflict in conflicts):
            confidence -= 0.03
        confidence -= 0.04 * len(assumption_notes)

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

    def _resolve_experiment(
        self,
        question: str,
        docs: list[Document],
        feature: str | None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        for experiment_id, experiment in EXPERIMENTS.items():
            if experiment_id.lower() in question:
                return experiment_id, experiment

        if not any(marker in question for marker in ("experiment", "launch", "post-launch", "post launch", "april 23")):
            return None, None

        candidate_features: list[str] = []
        if feature:
            candidate_features.append(feature)
        for doc in docs[:3]:
            if doc.feature and doc.feature not in candidate_features:
                candidate_features.append(doc.feature)

        for candidate_feature in candidate_features:
            for experiment_id, experiment in EXPERIMENTS.items():
                if str(experiment.get("feature", "") or "") == candidate_feature:
                    return experiment_id, experiment
        return None, None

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
