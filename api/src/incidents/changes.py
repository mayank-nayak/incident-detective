"""The code changes that break the shop, and the harmless ones that hide them.

Each change really edits a copy of the shop's source, and its diff is computed from
those edits. So the diff an investigator reads is always exactly what ran.

An investigator sees titles and diffs. They must read like a normal colleague's work
and never hint at which change is the cause.
"""

import difflib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Change:
    title: str
    apply: Callable[[Path], None]  # receives the copied `shop` folder


@dataclass(frozen=True)
class Symptom:
    """What a customer would notice, checked so that no incident is made that did not happen."""

    route: str
    min_error_rate: float = 0
    min_p50_ratio: float = 0  # how many times slower than before the change


@dataclass(frozen=True)
class Fault:
    change: Change
    symptom: Symptom
    cause: str  # the right answer, kept away from the investigator


def replace(file: Path, old: str, new: str) -> None:
    text = file.read_text()
    if text.count(old) != 1:
        raise ValueError(f"expected this text exactly once in {file.name}: {old!r}")
    file.write_text(text.replace(old, new))


def add_migration(shop: Path, name: str, sql: str) -> None:
    folder = shop / "migrations"
    folder.mkdir(exist_ok=True)
    version = 2 + len(list(folder.glob("*.sql")))  # schema.sql is version 1
    (folder / f"{version:04}_{name}.sql").write_text(sql)


# The three faults


def rename_price_column(shop: Path) -> None:
    add_migration(
        shop,
        "rename_price_column",
        "ALTER TABLE products RENAME COLUMN price_cents TO unit_price_cents;\n",
    )
    products = shop / "products.py"
    replace(
        products, "id, name, price_cents FROM", "id, name, unit_price_cents AS price_cents FROM"
    )
    replace(
        products,
        '"SELECT id, name, description, price_cents, stock FROM products WHERE id = ?",',
        '"SELECT id, name, description, unit_price_cents AS price_cents, stock"\n'
        '            " FROM products WHERE id = ?",',
    )


def drop_reviews_index(shop: Path) -> None:
    add_migration(shop, "drop_reviews_index", "DROP INDEX idx_reviews_product;\n")


def leak_connections(shop: Path) -> None:
    products = shop / "products.py"
    text = products.read_text()
    start = text.index("def get_product(")
    products.write_text(
        text[:start]
        + """def get_product(product_id: int, request: Request) -> dict:
    pool = request.app.state.pool
    conn = pool.acquire()
    product = conn.execute(
        "SELECT id, name, description, price_cents, stock FROM products WHERE id = ?",
        (product_id,),
    ).fetchone()
    if product is None:
        raise HTTPException(404, "No such product")
    reviews = conn.execute(
        "SELECT rating, body, created_at FROM reviews"
        " WHERE product_id = ? ORDER BY created_at DESC LIMIT 5",
        (product_id,),
    ).fetchall()
    pool.release(conn)
    return dict(product) | {"reviews": [dict(row) for row in reviews]}
"""
    )


FAULTS = {
    "bad_release": Fault(
        Change("Rename price_cents to unit_price_cents on products", rename_price_column),
        Symptom("POST /checkout", min_error_rate=0.9),
        "The products.price_cents column was renamed, but checkout still reads the old name.",
    ),
    "missing_index": Fault(
        Change("Drop index on reviews", drop_reviews_index),
        Symptom("GET /products/{product_id}", min_p50_ratio=3),
        "The index on reviews was dropped, so each product page reads the whole table.",
    ),
    "connection_leak": Fault(
        Change("Use the connection pool directly on the product page", leak_connections),
        Symptom("GET /products", min_error_rate=0.5),
        "The product page does not return its database connection when a product does not"
        " exist, so the pool runs out.",
    ),
}


# Harmless changes, each close enough to one of the faults to be worth suspecting


def longer_payment_timeout(shop: Path) -> None:
    replace(shop / "checkout.py", "TIMEOUT_SECONDS = 3.0", "TIMEOUT_SECONDS = 4.0")


def larger_pool(shop: Path) -> None:
    replace(shop / "settings.py", "pool_size: int = 5", "pool_size: int = 6")


def index_orders(shop: Path) -> None:
    add_migration(
        shop, "index_orders_by_date", "CREATE INDEX idx_orders_created ON orders (created_at);\n"
    )


def reword_errors(shop: Path) -> None:
    replace(shop / "checkout.py", '"Payment failed"', '"Your payment did not go through"')
    replace(shop / "checkout.py", 'f"No product {', 'f"We do not sell product {')


HARMLESS = [
    Change("Give the payment provider one more second to answer", longer_payment_timeout),
    Change("Raise the database pool from 5 to 6 connections", larger_pool),
    Change("Add an index on orders by date", index_orders),
    Change("Reword checkout error messages", reword_errors),
]


def apply_with_diff(change: Change, shop: Path) -> str:
    """Make the change and return it as a unified diff."""
    before = read_source(shop)
    change.apply(shop)
    after = read_source(shop)
    parts = []
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name), after.get(name)
        if old != new:
            parts += difflib.unified_diff(
                (old or "").splitlines(keepends=True),
                (new or "").splitlines(keepends=True),
                fromfile=f"a/shop/{name}" if old is not None else "/dev/null",
                tofile=f"b/shop/{name}",
            )
    return "".join(parts)


def read_source(shop: Path) -> dict[str, str]:
    return {
        file.relative_to(shop).as_posix(): file.read_text()
        for file in shop.rglob("*")
        if file.suffix in {".py", ".sql", ".html"}
    }
