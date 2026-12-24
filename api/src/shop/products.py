"""Part 1: the product pages. Steps are in docs/day-1.md."""

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/products")
def list_products(request: Request):
    raise NotImplementedError("Part 1: list products")


@router.get("/products/{product_id}")
def get_product(product_id: int, request: Request):
    raise NotImplementedError("Part 1: show one product")
