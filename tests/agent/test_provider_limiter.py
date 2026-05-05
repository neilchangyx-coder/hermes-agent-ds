from __future__ import annotations

import threading

from agent.provider_limiter import ProviderLimiter, ProviderLimits, _Bucket


def test_gate_unknown_provider_is_passthrough():
    limiter = ProviderLimiter()

    with limiter.gate("unknown-provider", "key", estimated_tokens=500):
        pass

    assert limiter._buckets == {}


def test_gate_clips_oversized_request_to_provider_budget():
    limiter = ProviderLimiter()
    limiter.configure(
        "custom",
        ProviderLimits(max_concurrent=1, tpm_budget=100, rpm_budget=10),
    )

    with limiter.gate("custom", "key", estimated_tokens=250):
        pass

    bucket = limiter._buckets[("custom", "key")]
    assert len(bucket._request_log) == 1
    assert len(bucket._token_log) == 1
    assert bucket._token_log[0][1] == 100


def test_bucket_reservation_is_atomic_under_parallel_calls():
    bucket = _Bucket(
        ProviderLimits(max_concurrent=2, tpm_budget=100, rpm_budget=10),
    )
    barrier = threading.Barrier(3)
    results: list[tuple[bool, float]] = []
    results_lock = threading.Lock()

    def _reserve() -> None:
        barrier.wait()
        outcome = bucket.reserve_or_wait(100.0, 80)
        with results_lock:
            results.append(outcome)

    threads = [threading.Thread(target=_reserve, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join(timeout=2)

    assert len(results) == 2
    assert sum(1 for reserved, _ in results if reserved) == 1
    assert sum(1 for reserved, _ in results if not reserved) == 1
    assert len(bucket._request_log) == 1
    assert len(bucket._token_log) == 1
