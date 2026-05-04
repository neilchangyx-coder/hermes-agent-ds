from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ds_agent.models import ToolResult
from ds_agent.synthetic_data import LARK_THREADS


REAL_BACKEND_AUTO = "auto"
REAL_BACKEND_REAL = "real"
REAL_BACKEND_SYNTHETIC = "synthetic"
DEFAULT_PAGE_SIZE = 50
DEFAULT_MAX_PAGES = 2
DEFAULT_TIMEOUT_S = 20
LARK_OPEN_BASE_URL = "https://open.larksuite.com"
FEISHU_OPEN_BASE_URL = "https://open.feishu.cn"


def _tokenize(text: str) -> set[str]:
    return {
        part.strip(".,?!:;()[]'\"").lower()
        for part in text.split()
        if len(part.strip(".,?!:;()[]'\"")) > 2
    }


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


def _bounded_int(raw: str, default: int, *, minimum: int, maximum: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def _parse_after(after: str | None) -> datetime | None:
    raw = (after or "").strip()
    if not raw:
        return None
    for candidate in (raw, raw + "T00:00:00+00:00"):
        try:
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _normalize_timestamp(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        if not raw:
            return ""
        if raw.isdigit():
            number = int(raw)
            if number > 10_000_000_000:
                dt = datetime.fromtimestamp(number / 1000, tz=timezone.utc)
            else:
                dt = datetime.fromtimestamp(number, tz=timezone.utc)
        else:
            try:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                return raw
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _flatten_text(value: Any, out: list[str]) -> None:
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned:
            out.append(cleaned)
        return
    if isinstance(value, dict):
        for item in value.values():
            _flatten_text(item, out)
        return
    if isinstance(value, list):
        for item in value:
            _flatten_text(item, out)


@dataclass(frozen=True)
class LarkContainerSpec:
    container_type: str
    container_id: str


@dataclass
class SyntheticLarkTool:
    """DS Lark side-channel with real Lark retrieval when configured.

    ``auto`` mode prefers the real Lark backend if credentials and container IDs
    are configured, and otherwise falls back to the synthetic fixtures used by
    the current DS prototype.
    """

    threads: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {thread_id: dict(payload) for thread_id, payload in LARK_THREADS.items()}
    )
    backend_mode: str = field(
        default_factory=lambda: _env_first("DS_AGENT_LARK_MODE", default=REAL_BACKEND_AUTO).lower()
    )
    app_id: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_APP_ID", "FEISHU_APP_ID"))
    app_secret: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_APP_SECRET", "FEISHU_APP_SECRET"))
    domain: str = field(default_factory=lambda: _env_first("DS_AGENT_LARK_DOMAIN", "FEISHU_DOMAIN", default="lark"))
    containers_raw: str = field(
        default_factory=lambda: _env_first("DS_AGENT_LARK_CONTAINERS", "DS_AGENT_LARK_CHAT_IDS")
    )
    page_size: int = field(
        default_factory=lambda: _bounded_int(
            _env_first("DS_AGENT_LARK_PAGE_SIZE", default=str(DEFAULT_PAGE_SIZE)),
            DEFAULT_PAGE_SIZE,
            minimum=1,
            maximum=100,
        )
    )
    max_pages: int = field(
        default_factory=lambda: _bounded_int(
            _env_first("DS_AGENT_LARK_MAX_PAGES", default=str(DEFAULT_MAX_PAGES)),
            DEFAULT_MAX_PAGES,
            minimum=1,
            maximum=10,
        )
    )
    timeout_s: int = field(
        default_factory=lambda: _bounded_int(
            _env_first("DS_AGENT_LARK_TIMEOUT_S", default=str(DEFAULT_TIMEOUT_S)),
            DEFAULT_TIMEOUT_S,
            minimum=5,
            maximum=120,
        )
    )
    _containers: list[LarkContainerSpec] = field(default_factory=list, init=False, repr=False)
    _tenant_access_token: str = field(default="", init=False, repr=False)
    _tenant_access_token_expiry: float = field(default=0.0, init=False, repr=False)

    def __post_init__(self) -> None:
        mode = (self.backend_mode or REAL_BACKEND_AUTO).strip().lower()
        if mode not in {REAL_BACKEND_AUTO, REAL_BACKEND_REAL, REAL_BACKEND_SYNTHETIC}:
            mode = REAL_BACKEND_AUTO
        self.backend_mode = mode
        self.domain = (self.domain or "lark").strip().lower()
        self._containers = self._augment_with_gateway_session_container(
            self._parse_container_specs(self.containers_raw)
        )

    def using_real_backend(self) -> bool:
        return self.backend_mode != REAL_BACKEND_SYNTHETIC and self._has_real_config()

    def search_threads(
        self,
        *,
        query: str | None = None,
        feature: str | None = None,
        after: str | None = None,
        limit: int = 5,
    ) -> ToolResult:
        """Search either configured real Lark containers or synthetic fixtures."""

        if self.using_real_backend():
            result = self._search_threads_real(query=query, feature=feature, after=after, limit=limit)
            if result.ok or self.backend_mode == REAL_BACKEND_REAL:
                return result

            synthetic = self._search_threads_synthetic(query=query, feature=feature, after=after, limit=limit)
            synthetic.data["fallback_error"] = result.error
            synthetic.data["provider"] = "synthetic"
            synthetic.data["requested_backend"] = REAL_BACKEND_REAL
            return synthetic

        if self.backend_mode == REAL_BACKEND_REAL:
            return ToolResult(ok=False, error=self._missing_real_config_error())

        synthetic = self._search_threads_synthetic(query=query, feature=feature, after=after, limit=limit)
        synthetic.data["provider"] = "synthetic"
        return synthetic

    def get_thread(self, thread_id: str) -> ToolResult:
        if self.using_real_backend():
            result = self._search_threads_real(query=None, feature=None, after=None, limit=250)
            if not result.ok:
                return result
            threads = result.data.get("threads", [])
            for thread in threads:
                if isinstance(thread, dict) and str(thread.get("thread_id")) == thread_id:
                    return ToolResult(ok=True, data=dict(thread))
            return ToolResult(ok=False, error=f"Unknown Lark thread: {thread_id}")

        thread = self.threads.get(thread_id)
        if not thread:
            return ToolResult(ok=False, error=f"Unknown Lark thread: {thread_id}")
        return ToolResult(ok=True, data=dict(thread))

    def build_recall_block(
        self,
        *,
        query: str | None = None,
        feature: str | None = None,
        after: str | None = None,
        limit: int = 3,
    ) -> str:
        result = self.search_threads(query=query, feature=feature, after=after, limit=limit)
        if not result.ok:
            return ""

        threads = result.data.get("threads", [])
        if not threads:
            return ""

        provider = str(result.data.get("provider", "unknown"))
        lines = [f"```lark-recall provider={provider}"]
        for thread in threads:
            if not isinstance(thread, dict):
                continue
            lines.append(
                f"- {thread.get('thread_id')} [{thread.get('updated_at')}]: "
                f"{thread.get('summary')} ({thread.get('source_url')})"
            )
        lines.append("```")
        return "\n".join(lines)

    def _search_threads_synthetic(
        self,
        *,
        query: str | None = None,
        feature: str | None = None,
        after: str | None = None,
        limit: int = 5,
    ) -> ToolResult:
        query_tokens = _tokenize(query or "")
        scored: list[tuple[int, dict[str, Any]]] = []
        for thread in self.threads.values():
            thread_feature = str(thread.get("feature", "") or "")
            if feature and thread_feature != feature:
                continue

            updated_at = str(thread.get("updated_at", "") or "")
            if after and updated_at and updated_at < after:
                continue

            haystack_parts = [
                str(thread.get("title", "")),
                str(thread.get("summary", "")),
                str(thread.get("feature", "")),
            ]
            for message in thread.get("messages", []):
                if isinstance(message, dict):
                    haystack_parts.append(str(message.get("text", "")))
                    haystack_parts.append(str(message.get("author", "")))
            haystack = " ".join(haystack_parts)
            overlap = len(query_tokens & _tokenize(haystack)) if query_tokens else 0

            score = overlap
            if feature and thread_feature == feature:
                score += 3
            if after and updated_at:
                score += 1
            if query_tokens and score == 0:
                continue
            if not query_tokens and not feature:
                score += 1

            scored.append((score, self._thread_preview(thread)))

        threads = [
            preview
            for _, preview in sorted(
                scored,
                key=lambda item: (
                    -item[0],
                    str(item[1].get("updated_at", "")),
                    str(item[1].get("thread_id", "")),
                ),
            )[: max(1, limit)]
        ]
        return ToolResult(
            ok=True,
            data={
                "threads": threads,
                "after": after,
                "feature": feature,
                "query": query or "",
                "provider": "synthetic",
            },
        )

    def _search_threads_real(
        self,
        *,
        query: str | None = None,
        feature: str | None = None,
        after: str | None = None,
        limit: int = 5,
    ) -> ToolResult:
        try:
            messages = self._fetch_messages_from_lark()
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))

        after_dt = _parse_after(after)
        query_tokens = _tokenize(query or "")
        feature_tokens = _tokenize((feature or "").replace("_", " "))
        grouped: dict[str, list[dict[str, Any]]] = {}
        for message in messages:
            sent_at = _parse_after(str(message.get("sent_at", "")))
            if after_dt is not None and sent_at is not None and sent_at < after_dt:
                continue
            grouped.setdefault(str(message["thread_id"]), []).append(message)

        scored: list[tuple[int, dict[str, Any]]] = []
        for thread_id, thread_messages in grouped.items():
            ordered = sorted(thread_messages, key=lambda item: str(item.get("sent_at", "")))
            texts = [str(item.get("text", "")).strip() for item in ordered if str(item.get("text", "")).strip()]
            if not texts:
                continue

            haystack = " ".join(texts)
            tokens = _tokenize(haystack)
            score = len(query_tokens & tokens) if query_tokens else 1
            if feature_tokens and feature_tokens & tokens:
                score += 3
            if query_tokens and score == 0:
                continue

            latest = ordered[-1]
            participants = sorted({str(item.get("author", "")).strip() for item in ordered if str(item.get("author", "")).strip()})
            title = texts[0][:120]
            summary = self._summarize_texts(texts)
            scored.append(
                (
                    score,
                    {
                        "thread_id": thread_id,
                        "title": title,
                        "feature": feature or "",
                        "updated_at": str(latest.get("sent_at", "")),
                        "participants": participants,
                        "summary": summary,
                        "source_url": str(latest.get("source_url", "")),
                        "messages": [
                            {
                                "author": item.get("author", ""),
                                "sent_at": item.get("sent_at", ""),
                                "text": item.get("text", ""),
                            }
                            for item in ordered
                        ],
                        "provider": "real",
                        "container_type": latest.get("container_type", ""),
                        "container_id": latest.get("container_id", ""),
                    },
                )
            )

        threads = [
            preview
            for _, preview in sorted(
                scored,
                key=lambda item: (
                    -item[0],
                    str(item[1].get("updated_at", "")),
                    str(item[1].get("thread_id", "")),
                ),
            )[: max(1, limit)]
        ]
        return ToolResult(
            ok=True,
            data={
                "threads": threads,
                "after": after,
                "feature": feature,
                "query": query or "",
                "provider": "real",
                "containers": [
                    {"container_type": item.container_type, "container_id": item.container_id}
                    for item in self._containers
                ],
            },
        )

    def _fetch_messages_from_lark(self) -> list[dict[str, Any]]:
        token = self._get_tenant_access_token()
        messages: list[dict[str, Any]] = []
        for container in self._containers:
            page_token = ""
            for _ in range(self.max_pages):
                queries = [
                    ("container_id_type", container.container_type),
                    ("container_id", container.container_id),
                    ("page_size", str(self.page_size)),
                ]
                if page_token:
                    queries.append(("page_token", page_token))
                payload = self._request_json(
                    "GET",
                    "/open-apis/im/v1/messages",
                    token=token,
                    query=queries,
                )
                code = payload.get("code", 0)
                if code != 0:
                    msg = payload.get("msg") or payload.get("message") or "unknown error"
                    raise RuntimeError(f"Lark message fetch failed for {container.container_type}:{container.container_id}: code={code} msg={msg}")

                data = payload.get("data") or {}
                items = data.get("items") or data.get("messages") or []
                for item in items:
                    normalized = self._normalize_real_message(item, container)
                    if normalized is not None:
                        messages.append(normalized)

                if not data.get("has_more"):
                    break
                page_token = str(data.get("page_token", "") or "")
                if not page_token:
                    break
        return messages

    def _normalize_real_message(
        self,
        item: Any,
        container: LarkContainerSpec,
    ) -> dict[str, Any] | None:
        if not isinstance(item, dict):
            return None

        text = self._extract_message_text(item)
        if not text:
            return None

        message_id = str(item.get("message_id", "") or "")
        thread_id = str(
            item.get("thread_id")
            or item.get("root_id")
            or item.get("parent_id")
            or message_id
            or container.container_id
        )
        sent_at = _normalize_timestamp(item.get("create_time") or item.get("update_time") or "")
        sender = item.get("sender") or {}
        author = self._extract_sender(sender)
        source_url = self._build_source_url(container, message_id=message_id or thread_id, thread_id=thread_id)

        return {
            "thread_id": thread_id,
            "message_id": message_id or thread_id,
            "author": author,
            "sent_at": sent_at,
            "text": text,
            "container_type": container.container_type,
            "container_id": container.container_id,
            "source_url": source_url,
        }

    def _extract_message_text(self, item: dict[str, Any]) -> str:
        body = item.get("body") or {}
        raw_content = ""
        if isinstance(body, dict):
            raw_content = str(body.get("content", "") or "")
        if not raw_content:
            raw_content = str(item.get("content", "") or "")

        if not raw_content:
            return ""

        parsed: Any = raw_content
        if raw_content[:1] in "{[":
            try:
                parsed = json.loads(raw_content)
            except json.JSONDecodeError:
                parsed = raw_content

        msg_type = str(item.get("msg_type", "") or "")
        if msg_type == "text" and isinstance(parsed, dict):
            return str(parsed.get("text", "") or "").strip()

        fragments: list[str] = []
        _flatten_text(parsed, fragments)
        return " ".join(fragment for fragment in fragments if fragment).strip()

    def _extract_sender(self, sender: dict[str, Any]) -> str:
        if not isinstance(sender, dict):
            return ""
        for key in ("name", "sender_name"):
            value = str(sender.get(key, "") or "").strip()
            if value:
                return value
        sender_id = sender.get("sender_id") or sender.get("id") or {}
        if isinstance(sender_id, dict):
            for key in ("name", "open_id", "user_id", "union_id"):
                value = str(sender_id.get(key, "") or "").strip()
                if value:
                    return value
        return ""

    def _build_source_url(self, container: LarkContainerSpec, *, message_id: str, thread_id: str) -> str:
        base = "lark" if self.domain == "lark" else "feishu"
        return (
            f"{base}://{container.container_type}/{container.container_id}"
            f"?thread_id={thread_id}&message_id={message_id}"
        )

    def _get_tenant_access_token(self) -> str:
        now = time.time()
        if self._tenant_access_token and now < self._tenant_access_token_expiry - 60:
            return self._tenant_access_token

        payload = self._request_json(
            "POST",
            "/open-apis/auth/v3/tenant_access_token/internal",
            body={"app_id": self.app_id, "app_secret": self.app_secret},
        )
        code = payload.get("code", 0)
        if code != 0:
            msg = payload.get("msg") or payload.get("message") or "unknown error"
            raise RuntimeError(f"Lark auth failed: code={code} msg={msg}")

        token = str(payload.get("tenant_access_token", "") or "")
        if not token:
            raise RuntimeError("Lark auth failed: tenant_access_token missing from response.")

        expire = int(payload.get("expire", 7200) or 7200)
        self._tenant_access_token = token
        self._tenant_access_token_expiry = now + max(60, expire)
        return token

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        token: str = "",
        query: list[tuple[str, str]] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = self._base_url() + path
        if query:
            url += "?" + urlencode(query)

        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urlopen(request, timeout=self.timeout_s) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Lark API HTTP {exc.code} for {url}: {details}") from exc
        except URLError as exc:
            raise RuntimeError(f"Lark API request failed for {url}: {exc.reason}") from exc

    def _base_url(self) -> str:
        raw = self.domain.strip()
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw.rstrip("/")
        if raw == "feishu":
            return FEISHU_OPEN_BASE_URL
        return LARK_OPEN_BASE_URL

    def _has_real_config(self) -> bool:
        return bool(self.app_id and self.app_secret and self._containers)

    def _missing_real_config_error(self) -> str:
        missing: list[str] = []
        if not self.app_id:
            missing.append("DS_AGENT_LARK_APP_ID or FEISHU_APP_ID")
        if not self.app_secret:
            missing.append("DS_AGENT_LARK_APP_SECRET or FEISHU_APP_SECRET")
        if not self._containers:
            missing.append("DS_AGENT_LARK_CONTAINERS")
        joined = ", ".join(missing) or "unknown configuration"
        return (
            "Real Lark mode requires configured credentials and target containers. "
            f"Missing: {joined}."
        )

    def _parse_container_specs(self, raw: str) -> list[LarkContainerSpec]:
        specs: list[LarkContainerSpec] = []
        for part in (raw or "").split(","):
            item = part.strip()
            if not item:
                continue
            container_type = "chat"
            container_id = item
            if ":" in item:
                maybe_type, maybe_id = item.split(":", 1)
                maybe_type = maybe_type.strip().lower()
                if maybe_type in {"chat", "thread"} and maybe_id.strip():
                    container_type = maybe_type
                    container_id = maybe_id.strip()
            specs.append(LarkContainerSpec(container_type=container_type, container_id=container_id))
        return specs

    def _augment_with_gateway_session_container(
        self,
        specs: list[LarkContainerSpec],
    ) -> list[LarkContainerSpec]:
        """Prefer the current inbound Feishu/Lark chat/thread when in gateway mode."""

        get_session_env = None
        session_context_module = sys.modules.get("gateway.session_context")
        if session_context_module is not None:
            get_session_env = getattr(session_context_module, "get_session_env", None)

        if callable(get_session_env):
            platform = str(get_session_env("HERMES_SESSION_PLATFORM", "")).strip().lower()
            thread_id = str(get_session_env("HERMES_SESSION_THREAD_ID", "")).strip()
            chat_id = str(get_session_env("HERMES_SESSION_CHAT_ID", "")).strip()
        else:
            platform = os.getenv("HERMES_SESSION_PLATFORM", "").strip().lower()
            thread_id = os.getenv("HERMES_SESSION_THREAD_ID", "").strip()
            chat_id = os.getenv("HERMES_SESSION_CHAT_ID", "").strip()

        if platform != "feishu":
            return specs

        augmented: list[LarkContainerSpec] = []
        if thread_id:
            augmented.append(LarkContainerSpec(container_type="thread", container_id=thread_id))
        if chat_id:
            augmented.append(LarkContainerSpec(container_type="chat", container_id=chat_id))
        augmented.extend(specs)

        deduped: list[LarkContainerSpec] = []
        seen: set[tuple[str, str]] = set()
        for spec in augmented:
            key = (spec.container_type, spec.container_id)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(spec)
        return deduped

    def _summarize_texts(self, texts: list[str]) -> str:
        unique: list[str] = []
        seen: set[str] = set()
        for text in texts:
            snippet = text.strip()
            if not snippet:
                continue
            snippet = snippet[:200]
            if snippet in seen:
                continue
            seen.add(snippet)
            unique.append(snippet)
            if len(unique) == 3:
                break
        return " | ".join(unique)

    def _thread_preview(self, thread: dict[str, Any]) -> dict[str, Any]:
        return {
            "thread_id": thread.get("thread_id"),
            "title": thread.get("title"),
            "feature": thread.get("feature"),
            "updated_at": thread.get("updated_at"),
            "participants": list(thread.get("participants", [])),
            "summary": thread.get("summary"),
            "source_url": thread.get("source_url"),
            "messages": [dict(message) for message in thread.get("messages", []) if isinstance(message, dict)],
        }
