import pytest

from shop.metrics import Metrics


def test_empty(client):
    body = client.get("/metrics").json()
    assert body["requests"] == 0
    assert body["error_rate"] == 0
    assert body["latency_ms"] == {"p50": 0, "p95": 0}
    assert body["routes"] == {}
    assert body["db_connections"] == {"in_use": 0, "size": 5}


def test_summary():
    metrics = Metrics()
    for ms in range(1, 100):
        metrics.record("GET /products", 200, ms)
    metrics.record("POST /checkout", 502, 1000)

    snap = metrics.snapshot()
    assert snap["requests"] == 100
    assert snap["errors"] == 1
    assert snap["error_rate"] == pytest.approx(0.01)
    assert snap["latency_ms"]["p50"] == pytest.approx(50, abs=2)
    assert snap["latency_ms"]["p95"] == pytest.approx(95, abs=2)
    assert snap["routes"]["POST /checkout"]["error_rate"] == 1
    assert snap["routes"]["GET /products"]["requests"] == 99


def test_404_is_not_a_shop_error():
    metrics = Metrics()
    metrics.record("GET /products/{product_id}", 404, 5)
    assert metrics.snapshot()["errors"] == 0


def test_old_requests_drop_out(monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    metrics = Metrics()
    metrics.record("GET /products", 500, 5)
    now += 61
    metrics.record("GET /products", 200, 5)
    snap = metrics.snapshot()
    assert (snap["requests"], snap["errors"]) == (1, 0)


def test_requests_are_counted_by_route(client):
    client.get("/products/1")
    client.get("/products/2")
    client.get("/wp-login.php")
    client.get("/.env")
    client.get("/health")
    client.get("/metrics")
    routes = client.get("/metrics").json()["routes"]
    assert routes["GET /products/{product_id}"]["requests"] == 2
    assert routes["unmatched"]["requests"] == 2
    assert set(routes) == {"GET /products/{product_id}", "unmatched"}
