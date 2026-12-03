"""Resilience patterns, one module per pattern.

circuit_breaker: opens after consecutive failures, probes after a cool-down.
retry:           bounded attempts with full-jitter exponential backoff.
bulkhead:        caps concurrent attempts and sheds the excess.
timeout:         caps how long the caller waits for one attempt.
fallback:        answers with a clearly degraded reply when nothing usable arrives.
"""
