"""Part 4: metrics. Steps are in docs/day-1.md."""


class Metrics:
    """Remembers recent requests and summarises them."""

    def record(self, route: str, status: int, duration_ms: float) -> None:
        # Does nothing until you write part 4.
        pass

    def snapshot(self) -> dict:
        raise NotImplementedError("Part 4: metrics")
