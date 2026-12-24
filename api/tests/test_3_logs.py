from datetime import datetime


def requests_in(entries):
    return [e for e in entries if e["event"] == "request"]


def test_each_request_is_one_json_line(client, read_log):
    client.get("/products/3")
    entry = requests_in(read_log())[-1]
    assert entry["level"] == "info"
    assert entry["method"] == "GET"
    assert entry["path"] == "/products/3"
    assert entry["route"] == "/products/{product_id}"
    assert entry["status"] == 200
    assert entry["duration_ms"] > 0
    assert datetime.fromisoformat(entry["ts"]).tzinfo is not None


def test_request_id_is_logged_and_returned(client, read_log):
    first = client.get("/products").headers["x-request-id"]
    second = client.get("/products").headers["x-request-id"]
    assert first != second
    assert [e["request_id"] for e in requests_in(read_log())[-2:]] == [first, second]


def test_a_crash_is_logged_with_its_reason(app, client, read_log):
    def crash():
        raise KeyError("price")

    app.add_api_route("/crash", crash)
    assert client.get("/crash").status_code == 500
    entry = requests_in(read_log())[-1]
    assert (entry["level"], entry["status"]) == ("error", 500)
    assert "KeyError" in entry["error"]
    assert "price" in entry["error"]


def test_failed_payment_says_why(client, app, read_log):
    from dataclasses import replace

    app.state.settings = replace(app.state.settings, payment_url="http://127.0.0.1:1")
    response = client.post("/checkout", json={"items": [{"product_id": 1, "quantity": 1}]})
    assert response.status_code == 502
    entry = next(e for e in read_log() if e["event"] == "payment_failed")
    assert entry["level"] == "error"
    assert entry["request_id"] == response.headers["x-request-id"]
    assert entry["order_id"]
    assert entry["payment_url"] == "http://127.0.0.1:1"
    assert entry["error"]
