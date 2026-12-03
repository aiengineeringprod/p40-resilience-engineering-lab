"""Pattern: bulkhead (concurrency compartment).

At most `limit` attempts may be in flight against the dependency at once. An attempt that arrives
when the compartment is full is shed immediately as bulkhead_full, so a slow dependency cannot
absorb every worker and starve unrelated work.

In-flight attempts are tracked by their virtual end time. The admission check counts attempts whose
end is still ahead of `now`. This is an approximation: it does not reorder attempts that overlap
across requests, and the docs say so.
"""


class Bulkhead:
    def __init__(self, limit: int):
        self.limit = limit
        self._ends: list[float] = []

    def in_flight(self, now: float) -> int:
        self._ends = [end for end in self._ends if end > now]
        return len(self._ends)

    def admit(self, now: float) -> bool:
        return self.in_flight(now) < self.limit

    def occupy(self, end: float) -> None:
        self._ends.append(end)
