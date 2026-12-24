"""Parts 3 and 4: this runs around every request. Steps are in docs/day-1.md."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response


async def observe_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # For now it only passes the request through.
    return await call_next(request)
