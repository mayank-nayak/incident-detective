"""The database: a SQLite file, sample data, and a small connection pool.

SQLite does not need a pool. This one exists because real shops have them, and
because running out of connections is one of the ways this shop can break.
"""

import queue
import random
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

PRODUCT_NAMES = [
    "Desk lamp",
    "Notebook",
    "Water bottle",
    "Backpack",
    "Wool socks",
    "Travel mug",
    "Phone stand",
    "Canvas tote",
    "Wall clock",
    "Pencil case",
    "Throw blanket",
    "Plant pot",
    "Cutting board",
    "Rain jacket",
    "Yoga mat",
    "Board game",
    "Tea kettle",
    "Reading light",
    "Bike bell",
    "Picnic basket",
]
REVIEW_BODIES = [
    "Works well.",
    "Good value.",
    "Arrived late.",
    "Would buy again.",
    "Smaller than expected.",
]
REVIEWS_PER_PRODUCT = 15_000


class PoolTimeout(Exception):
    """No database connection became free in time."""


class Pool:
    def __init__(self, path: Path, size: int, timeout: float = 2.0) -> None:
        self.size = size
        self.timeout = timeout
        self._free: queue.Queue[sqlite3.Connection] = queue.Queue()
        for _ in range(size):
            conn = sqlite3.connect(path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA foreign_keys = ON")
            self._free.put(conn)

    @property
    def in_use(self) -> int:
        return self.size - self._free.qsize()

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._free.get(timeout=self.timeout)
        except queue.Empty:
            raise PoolTimeout(
                f"no database connection free after {self.timeout}s ({self.in_use} in use)"
            ) from None

    def release(self, conn: sqlite3.Connection) -> None:
        self._free.put(conn)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Borrow a connection. Commits if the block succeeds, rolls back if it raises."""
        conn = self.acquire()
        try:
            with conn:
                yield conn
        finally:
            self.release(conn)

    def close(self) -> None:
        while not self._free.empty():
            self._free.get_nowait().close()


def prepare_database(path: Path) -> None:
    """Create the database if there is none, then apply any new migrations."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
            create_tables_and_sample_data(conn)
        apply_migrations(conn)
    finally:
        conn.close()


def create_tables_and_sample_data(conn: sqlite3.Connection) -> None:
    rng = random.Random(1)  # the same data every time
    now = datetime.now(UTC)
    conn.executescript(Path(__file__).with_name("schema.sql").read_text())
    with conn:
        conn.executemany(
            "INSERT INTO products VALUES (?, ?, ?, ?, ?)",
            [
                (i, name, f"A dependable {name.lower()}.", rng.randrange(500, 9000, 50), 100_000)
                for i, name in enumerate(PRODUCT_NAMES, start=1)
            ],
        )
        conn.executemany(
            "INSERT INTO reviews (product_id, rating, body, created_at) VALUES (?, ?, ?, ?)",
            (
                (
                    rng.randint(1, len(PRODUCT_NAMES)),
                    rng.randint(3, 5),
                    rng.choice(REVIEW_BODIES),
                    (now - timedelta(minutes=rng.randrange(500_000))).isoformat(),
                )
                for _ in range(REVIEWS_PER_PRODUCT * len(PRODUCT_NAMES))
            ),
        )
        conn.execute("PRAGMA user_version = 1")


def apply_migrations(conn: sqlite3.Connection) -> None:
    """Run migrations/0002_*.sql and so on, once each. schema.sql counts as version 1."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for file in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        version = int(file.name.split("_")[0])
        if version > current:
            conn.executescript(
                f"BEGIN;\n{file.read_text()}\nPRAGMA user_version = {version};\nCOMMIT;"
            )
