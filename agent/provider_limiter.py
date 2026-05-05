"""Process-global, provider-keyed concurrency + TPM/RPM limiter.

The limiter is intentionally conservative:
- It is disabled unless a provider has known defaults or explicit config.
- TPM/RPM reservations are recorded before the request starts so concurrent
  workers cannot oversubscribe the same minute window.
- Oversized requests are clipped to the full TPM budget instead of crashing or
  waiting forever. This serializes big requests to one-per-window.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Deque, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderLimits:
    max_concurrent: int = 4
    tpm_budget: int = 30_000
    rpm_budget: int = 50


KNOWN_LIMITS: dict[str, ProviderLimits] = {
    "anthropic": ProviderLimits(max_concurrent=4, tpm_budget=30_000, rpm_budget=50),
}

_WINDOW_SECONDS = 60.0
_WAIT_FLOOR_SECONDS = 0.05


@dataclass
class _Bucket:
    """Sliding-window request counter for one ``(provider, key)`` pair."""

    limits: ProviderLimits
    semaphore: threading.Semaphore = field(default=None)  # type: ignore[assignment]
    _token_log: Deque[tuple[float, int]] = field(default_factory=deque)
    _request_log: Deque[float] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        if self.semaphore is None:
            self.semaphore = threading.Semaphore(max(1, int(self.limits.max_concurrent)))

    def _prune(self, now: float) -> None:
        cutoff = now - _WINDOW_SECONDS
        while self._token_log and self._token_log[0][0] < cutoff:
            self._token_log.popleft()
        while self._request_log and self._request_log[0] < cutoff:
            self._request_log.popleft()

    def _effective_token_reservation(self, estimated_tokens: int) -> int:
        if estimated_tokens <= 0 or self.limits.tpm_budget <= 0:
            return 0
        return min(int(estimated_tokens), int(self.limits.tpm_budget))

    def reserve_or_wait(self, now: float, estimated_tokens: int) -> tuple[bool, float]:
        """Try to reserve this request in the current minute window.

        Returns ``(reserved, wait_seconds)``. When ``reserved`` is true, the
        caller owns a minute-window reservation and can proceed to the
        concurrency semaphore. When false, ``wait_seconds`` is the minimum
        delay before retrying.
        """

        reserved_tokens = self._effective_token_reservation(estimated_tokens)

        with self._lock:
            self._prune(now)

            if self.limits.rpm_budget > 0 and len(self._request_log) >= self.limits.rpm_budget:
                wait = (self._request_log[0] + _WINDOW_SECONDS) - now + _WAIT_FLOOR_SECONDS
                return False, max(wait, _WAIT_FLOOR_SECONDS)

            if reserved_tokens > 0 and self.limits.tpm_budget > 0:
                current_tokens = sum(tokens for _, tokens in self._token_log)
                if current_tokens + reserved_tokens > self.limits.tpm_budget:
                    wait = (self._token_log[0][0] + _WINDOW_SECONDS) - now + _WAIT_FLOOR_SECONDS
                    return False, max(wait, _WAIT_FLOOR_SECONDS)

            self._request_log.append(now)
            if reserved_tokens > 0:
                self._token_log.append((now, reserved_tokens))
            return True, 0.0


class ProviderLimiter:
    """Global limiter keyed by ``(provider, api_key_fingerprint)``."""

    def __init__(self) -> None:
        self._buckets: dict[tuple[str, str], _Bucket] = {}
        self._config_overrides: dict[str, ProviderLimits] = {}
        self._buckets_lock = threading.Lock()

    def configure(self, provider: str, limits: ProviderLimits) -> None:
        normalized = str(provider or "").strip().lower()
        if not normalized:
            return
        self._config_overrides[normalized] = ProviderLimits(
            max_concurrent=max(1, int(limits.max_concurrent)),
            tpm_budget=max(0, int(limits.tpm_budget)),
            rpm_budget=max(0, int(limits.rpm_budget)),
        )

    def _limits_for(self, provider: str) -> Optional[ProviderLimits]:
        normalized = str(provider or "").strip().lower()
        if not normalized:
            return None
        return self._config_overrides.get(normalized) or KNOWN_LIMITS.get(normalized)

    def _bucket(self, provider: str, key_prefix: str) -> Optional[_Bucket]:
        limits = self._limits_for(provider)
        if limits is None:
            return None

        normalized_provider = str(provider or "").strip().lower()
        normalized_key = str(key_prefix or "").strip() or "anonymous"
        key = (normalized_provider, normalized_key)

        with self._buckets_lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(limits=limits)
                self._buckets[key] = bucket
            return bucket

    @contextmanager
    def gate(self, provider: str, api_key_prefix: str, estimated_tokens: int = 0):
        """Acquire minute-window budget and concurrency for one provider call."""

        bucket = self._bucket(provider, api_key_prefix)
        if bucket is None:
            yield
            return

        normalized_provider = str(provider or "").strip().lower()
        while True:
            now = time.monotonic()
            reserved, wait_seconds = bucket.reserve_or_wait(now, estimated_tokens)
            if reserved:
                break
            logger.debug(
                "Provider limiter: waiting %.2fs for %s budget (estimated=%d)",
                wait_seconds,
                normalized_provider,
                max(0, int(estimated_tokens or 0)),
            )
            time.sleep(min(max(wait_seconds, _WAIT_FLOOR_SECONDS), 5.0))

        bucket.semaphore.acquire()
        try:
            yield
        finally:
            bucket.semaphore.release()

    def load_config(self) -> None:
        """Load provider limits from Hermes config.yaml."""

        try:
            from hermes_cli.config import load_config

            config = load_config() or {}
        except Exception:
            return

        providers_cfg = config.get("providers") or {}
        if not isinstance(providers_cfg, dict):
            return

        self._config_overrides = {}
        for provider_name, pcfg in providers_cfg.items():
            if not isinstance(pcfg, dict):
                continue
            try:
                limits = ProviderLimits(
                    max_concurrent=max(1, int(pcfg.get("max_concurrent_requests", 4))),
                    tpm_budget=max(0, int(pcfg.get("tpm_budget", 30_000))),
                    rpm_budget=max(0, int(pcfg.get("rpm_budget", 50))),
                )
            except (TypeError, ValueError):
                continue
            self.configure(str(provider_name), limits)


provider_limiter = ProviderLimiter()
provider_limiter.load_config()
