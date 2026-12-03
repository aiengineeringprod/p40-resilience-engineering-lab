"""Resilience lab core: fault injection, resilience patterns and a deterministic simulated clock.

Time is virtual (milliseconds carried explicitly through every call), and every random draw comes
from one seeded generator. A run is therefore reproducible: the same request reproduces the same
attempts, breaker transitions and outcomes, with no real sleeping and no network call.
"""
