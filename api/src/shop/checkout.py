"""Part 2: checkout. Steps are in docs/day-1.md."""

from fastapi import APIRouter, Request

router = APIRouter()


@router.post("/checkout", status_code=201)
def checkout(request: Request):
    raise NotImplementedError("Part 2: checkout")
