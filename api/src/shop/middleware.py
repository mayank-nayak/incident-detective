"""Runs around every request to log it and count it."""

import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

# Checks and the status page call these all the time and would bury real customers.
IGNORED_ROUTES = {"/", "/health", "/metrics"}


async def observe_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.state.request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        observe(request, 500, started, error=f"{type(exc).__name__}: {exc}")
        raise
    response.headers["x-request-id"] = request_id
    observe(request, response.status_code, started)
    return response


def observe(request: Request, status: int, started: float, **extra: str) -> None:
    duration_ms = (time.perf_counter() - started) * 1000
    # The route template, such as /products/{product_id}. Bots try many made-up
    # addresses, so everything that matches no route is counted together.
    matched = request.scope.get("route")
    route = matched.path if matched else "unmatched"
    if route in IGNORED_ROUTES:
        return
    state = request.app.state
    state.log.write(
        "error" if status >= 500 else "info",
        "request",
        request_id=request.state.request_id,
        method=request.method,
        path=request.url.path,
        route=route,
        status=status,
        duration_ms=round(duration_ms, 2),
        **extra,
    )
    state.metrics.record(f"{request.method} {route}" if matched else route, status, duration_ms)
