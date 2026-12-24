"""Puts the shop together."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse

from shop import checkout, products
from shop.db import Pool, prepare_database
from shop.logs import EventLog
from shop.metrics import Metrics
from shop.middleware import observe_request
from shop.settings import Settings

STATUS_PAGE = Path(__file__).parent / "static" / "index.html"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_database(settings.db_path)
        app.state.pool = Pool(settings.db_path, settings.pool_size)
        app.state.log.write("info", "shop_started")
        yield
        app.state.pool.close()

    app = FastAPI(title="Shop", lifespan=lifespan)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    app.state.settings = settings
    app.state.log = EventLog(settings.log_path)
    app.state.metrics = Metrics(settings.metrics_window_seconds)

    app.middleware("http")(observe_request)
    app.include_router(products.router)
    app.include_router(checkout.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics(request: Request) -> dict:
        pool: Pool = request.app.state.pool
        snapshot = request.app.state.metrics.snapshot()
        return snapshot | {"db_connections": {"in_use": pool.in_use, "size": pool.size}}

    @app.get("/", include_in_schema=False)
    def status_page() -> FileResponse:
        return FileResponse(STATUS_PAGE)

    return app
