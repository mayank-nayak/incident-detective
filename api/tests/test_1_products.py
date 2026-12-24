def test_list_has_every_product(client):
    response = client.get("/products")
    assert response.status_code == 200
    products = response.json()
    assert len(products) == 20
    assert set(products[0]) == {"id", "name", "price_cents"}


def test_one_product_with_its_newest_reviews(client, db):
    product = client.get("/products/3").json()
    assert set(product) == {"id", "name", "description", "price_cents", "stock", "reviews"}
    assert product["id"] == 3
    newest = db.execute(
        "SELECT created_at FROM reviews WHERE product_id = 3 ORDER BY created_at DESC LIMIT 5"
    ).fetchall()
    assert [r["created_at"] for r in product["reviews"]] == [r["created_at"] for r in newest]
    assert set(product["reviews"][0]) == {"rating", "body", "created_at"}


def test_unknown_product_is_404(client):
    assert client.get("/products/999").status_code == 404


def test_connections_are_returned(client, app):
    for _ in range(app.state.pool.size + 1):
        assert client.get("/products/1").status_code == 200
    client.get("/products/999")
    assert app.state.pool.in_use == 0
