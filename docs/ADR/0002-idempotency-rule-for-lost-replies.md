# ADR 0002: The idempotency rule for lost replies

Status: accepted

## Context
A timed-out or truncated reply to a write does not tell the caller whether the write committed.
Retrying blindly can duplicate a side effect. Never retrying loses work that could have been safely
replayed.

## Decision
- A failed attempt that may have committed is retryable only when the dependency honours the
  idempotency key (`honour_idempotency_key`, default true).
- When the dependency does not honour the key, that attempt becomes `unknown_remote_outcome`. This
  is terminal: no retry, no fallback, reported as unknown.
- Explicit rejections (HTTP 503 and 429) happen before any commit, so they are always retryable.
- The breaker counts unknown outcomes as failures.

## Consequences
- `test_post_commit_timeout_without_a_key_is_an_unknown_outcome_and_never_retried` and
  `test_post_commit_timeout_with_a_key_is_retried_without_a_duplicate_commit` pin both sides.
- The simulator knows ground truth about commits. A real client cannot observe a post-commit loss,
  so the lab models the rule, not the detection. This is a stated limitation.
- Duplicate commits are counted and reported. The default runs show zero.

## Alternatives considered
- Retry every timeout: simple, but duplicates writes when the key is not honoured.
- Never retry timeouts: safe, but gives up on recoverable reads and writes.
