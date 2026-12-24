"""The product pages."""

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


@router.get("/products")
def list_products(request: Request) -> list[dict]:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute("SELECT id, name, price_cents FROM products ORDER BY id").fetchall()
    return [dict(row) for row in rows]


@router.get("/products/{product_id}")
def get_product(product_id: int, request: Request) -> dict:
    with request.app.state.pool.connection() as conn:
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
    return dict(product) | {"reviews": [dict(row) for row in reviews]}
