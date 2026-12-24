"""Part 3: structured logs. Steps are in docs/day-1.md."""

from pathlib import Path


class EventLog:
    """Writes one JSON object per line to a file, and to the terminal."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, level: str, event: str, **fields: object) -> None:
        # Does nothing until you write part 3.
        pass
