"""Checkout: take the stock, charge the customer, then settle the order."""

import sqlite3
from collections import Counter

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from shop.db import Pool

PAYMENT_TIMEOUT_SECONDS = 3.0

router = APIRouter()


class Item(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=100)


class Cart(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=50)

    def quantities(self) -> Counter[int]:
        """Quantity per product, so listing a product twice counts as one line."""
        totals: Counter[int] = Counter()
        for item in self.items:
            totals[item.product_id] += item.quantity
        return totals


@router.post("/checkout", status_code=201)
def checkout(cart: Cart, request: Request) -> dict:
    state = request.app.state
    quantities = cart.quantities()

    with state.pool.connection() as conn:
        order_id, total_cents = create_order(conn, quantities)

    # The payment call can take seconds, so no database connection is held during it.
    try:
        charge(state.settings.payment_url, order_id, total_cents)
    except httpx.HTTPError as exc:
        cancel_order(state.pool, order_id, quantities)
        state.log.write(
            "error",
            "payment_failed",
            request_id=request.state.request_id,
            order_id=order_id,
            payment_url=state.settings.payment_url,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise HTTPException(502, "Payment failed") from exc

    with state.pool.connection() as conn:
        conn.execute("UPDATE orders SET status = 'paid' WHERE id = ?", (order_id,))
    return {"order_id": order_id, "total_cents": total_cents, "status": "paid"}


def create_order(conn: sqlite3.Connection, quantities: Counter[int]) -> tuple[int, int]:
    """Take the stock and save a pending order. Raising undoes all of it."""
    order_id = conn.execute(
        "INSERT INTO orders (status, total_cents) VALUES ('pending', 0)"
    ).lastrowid
    total_cents = 0
    for product_id, quantity in quantities.items():
        product = conn.execute(
            "SELECT price_cents FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if product is None:
            raise HTTPException(404, f"No product {product_id}")
        # Checking and taking the stock in one statement means two customers
        # cannot both buy the last one.
        taken = conn.execute(
            "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
            (quantity, product_id, quantity),
        ).rowcount
        if not taken:
            raise HTTPException(409, f"Not enough stock of product {product_id}")
        conn.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, price_cents)"
            " VALUES (?, ?, ?, ?)",
            (order_id, product_id, quantity, product["price_cents"]),
        )
        total_cents += product["price_cents"] * quantity
    conn.execute("UPDATE orders SET total_cents = ? WHERE id = ?", (total_cents, order_id))
    return order_id, total_cents


def charge(payment_url: str, order_id: int, amount_cents: int) -> None:
    response = httpx.post(
        f"{payment_url}/charges",
        json={"order_id": order_id, "amount_cents": amount_cents},
        timeout=PAYMENT_TIMEOUT_SECONDS,
    )
    response.raise_for_status()


def cancel_order(pool: Pool, order_id: int, quantities: Counter[int]) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE orders SET status = 'failed' WHERE id = ?", (order_id,))
        conn.executemany(
            "UPDATE products SET stock = stock + ? WHERE id = ?",
            [(quantity, product_id) for product_id, quantity in quantities.items()],
        )
