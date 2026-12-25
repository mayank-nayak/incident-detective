import json
import shutil
import socket
import sqlite3
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shop.db import prepare_database
from shop.main import create_app
from shop.payment_provider import app as payment_app
from shop.settings import Settings


@pytest.fixture(scope="session")
def payment_url() -> Iterator[str]:
    """The real fake payment provider, on a free port."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(payment_app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def filled_database(tmp_path_factory):
    """Creating the sample data takes seconds, so do it once and copy the file."""
    path = tmp_path_factory.mktemp("filled") / "shop.db"
    prepare_database(path)
    return path


@pytest.fixture
def data_dir(tmp_path, filled_database):
    shutil.copy(filled_database, tmp_path)
    return tmp_path


@pytest.fixture
def settings(data_dir, payment_url) -> Settings:
    return Settings(data_dir=data_dir, payment_url=payment_url)


@pytest.fixture
def app(settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def db(client, settings) -> Iterator[sqlite3.Connection]:
    """A separate look at the shop's database, so tests can check what was saved."""
    conn = sqlite3.connect(settings.db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


@pytest.fixture
def read_log(settings):
    def read() -> list[dict]:
        assert settings.log_path.exists(), "no log file was written"
        return [json.loads(line) for line in settings.log_path.read_text().splitlines()]

    return read
