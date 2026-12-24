import socket
import time

import pytest
from fastapi.testclient import TestClient

from shop.main import create_app
from shop.settings import Settings


def buy(client, *items):
    return client.post(
        "/checkout", json={"items": [{"product_id": p, "quantity": q} for p, q in items]}
    )


def stock(db, product_id):
    return db.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()[0]


def test_checkout_saves_a_paid_order(client, db):
    prices = dict(db.execute("SELECT id, price_cents FROM products").fetchall())
    before = stock(db, 1)

    response = buy(client, (1, 2), (2, 1))

    assert response.status_code == 201
    body = response.json()
    total = prices[1] * 2 + prices[2]
    assert body == {"order_id": body["order_id"], "total_cents": total, "status": "paid"}
    order = db.execute("SELECT * FROM orders WHERE id = ?", (body["order_id"],)).fetchone()
    assert (order["status"], order["total_cents"]) == ("paid", total)
    assert db.execute("SELECT count(*) FROM order_items").fetchone()[0] == 2
    assert stock(db, 1) == before - 2


@pytest.mark.parametrize(
    "payload", [{}, {"items": []}, {"items": [{"product_id": 1, "quantity": 0}]}]
)
def test_bad_input_is_422(client, payload):
    assert client.post("/checkout", json=payload).status_code == 422


def test_same_product_listed_twice(client, db):
    before = stock(db, 1)
    assert buy(client, (1, 1), (1, 2)).status_code == 201
    assert stock(db, 1) == before - 3


def test_unknown_product_is_404(client, db):
    before = stock(db, 1)
    assert buy(client, (1, 1), (999, 1)).status_code == 404
    assert stock(db, 1) == before, "the first item's stock should have been left alone"


def test_not_enough_stock_is_409(client, db):
    db.execute("UPDATE products SET stock = 1 WHERE id = 2")
    before = stock(db, 1)
    assert buy(client, (1, 1), (2, 2)).status_code == 409
    assert stock(db, 1) == before, "the first item's stock should have been left alone"
    assert stock(db, 2) == 1


def check_failed_payment(settings, seconds):
    import sqlite3

    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        db = sqlite3.connect(settings.db_path)
        before = stock(db, 1)
        started = time.monotonic()
        response = buy(client, (1, 2))
        assert response.status_code == 502
        assert time.monotonic() - started < seconds
        assert [r[0] for r in db.execute("SELECT status FROM orders")] == ["failed"]
        assert stock(db, 1) == before, "stock should go back when the payment fails"
        db.close()


def test_provider_down_is_502(data_dir):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))  # bound but not listening, so connections are refused
        url = f"http://127.0.0.1:{unused.getsockname()[1]}"
        check_failed_payment(Settings(data_dir=data_dir, payment_url=url), seconds=5)


def test_provider_that_never_answers_is_502(data_dir):
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        url = f"http://127.0.0.1:{silent.getsockname()[1]}"
        check_failed_payment(Settings(data_dir=data_dir, payment_url=url), seconds=5)


def test_provider_error_is_502(data_dir, payment_url):
    settings = Settings(data_dir=data_dir, payment_url=f"{payment_url}/wrong")  # answers 404
    check_failed_payment(settings, seconds=5)
