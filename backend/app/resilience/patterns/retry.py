"""Pattern: bounded retry with full-jitter exponential backoff.

Only retryable categories are retried, and only up to max_retries extra attempts. The backoff for
retry n is drawn uniformly from [0, min(cap, base * 2^(n-1))] ("full jitter"), so concurrent callers
do not retry in lock-step. The draw comes from the run's seeded generator, so it is reproducible.
Unknown outcomes are never retried: a write that may have committed must not run twice.
"""

import random
from dataclasses import dataclass

from ..categories import is_retryable


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int
    base_ms: float
    cap_ms: float

    def should_retry(self, category: str, attempts_made: int) -> bool:
        return attempts_made <= self.max_retries and is_retryable(category)

    def backoff_ms(self, retry_number: int, rng: random.Random) -> float:
        ceiling = min(self.cap_ms, self.base_ms * (2 ** (retry_number - 1)))
        return round(rng.uniform(0, ceiling), 2)
