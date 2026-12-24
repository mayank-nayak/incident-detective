"""These pass from the start."""

import pytest

from shop.db import Pool, PoolTimeout


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_status_page(client):
    assert "Shop status" in client.get("/").text


def test_sample_data(db):
    assert db.execute("SELECT count(*) FROM products").fetchone()[0] == 20
    assert db.execute("SELECT count(*) FROM reviews").fetchone()[0] == 40_000


def test_pool_runs_out_and_recovers(client, settings):
    pool = Pool(settings.db_path, size=1, timeout=0.05)
    with pool.connection():
        assert pool.in_use == 1
        with pytest.raises(PoolTimeout), pool.connection():
            pass
    assert pool.in_use == 0
    pool.close()
