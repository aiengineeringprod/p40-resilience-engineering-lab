"""Pattern: attempt timeout.

The caller stops waiting at the attempt deadline. The call's real duration is capped at that
deadline, and the attempt is reported as dependency_timeout. A timeout alone says nothing about
whether the dependency acted, which is why the stack applies the idempotency rule to timed-out writes.
"""


def cap(total_ms: float, attempt_timeout_ms: float, enabled: bool) -> tuple[float, bool]:
    """Return (duration the caller waits, whether the caller gave up)."""
    if enabled and total_ms > attempt_timeout_ms:
        return attempt_timeout_ms, True
    return total_ms, False
