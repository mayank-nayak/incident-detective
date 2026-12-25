"""Structured logs: one JSON object per line."""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path


class EventLog:
    """Writes one JSON object per line to a file, and to the terminal."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def write(self, level: str, event: str, **fields: object) -> None:
        entry = {"ts": datetime.now(UTC).isoformat(), "level": level, "event": event, **fields}
        line = json.dumps(entry)
        # Requests run in several threads. The lock keeps their lines from mixing.
        with self._lock:
            with self.path.open("a") as file:
                file.write(line + "\n")
            print(line, flush=True)
