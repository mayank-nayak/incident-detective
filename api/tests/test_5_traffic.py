import asyncio
import json
from collections import Counter

import httpx

from shop.traffic import run_traffic

PRODUCTS = [{"id": i, "name": "x", "price_cents": 100} for i in (4, 5, 6)]


def drive(handler, seconds=2.0, rps=60):
    async def go():
        stop = asyncio.Event()
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://shop") as client:
            task = asyncio.create_task(run_traffic(client, rps, stop))
            await asyncio.sleep(seconds)
            assert not task.done(), f"traffic stopped early: {task}"
            stop.set()
            await asyncio.wait_for(task, timeout=2)

    asyncio.run(go())


def test_customers_browse_and_sometimes_buy():
    seen = Counter()

    def shop(request):
        path = request.url.path
        if request.method == "POST" and path == "/checkout":
            items = json.loads(request.content)["items"]
            assert all(i["product_id"] in (4, 5, 6) and i["quantity"] >= 1 for i in items)
            seen["checkout"] += 1
            return httpx.Response(201, json={"order_id": 1, "total_cents": 1, "status": "paid"})
        if path == "/products":
            seen["list"] += 1
            return httpx.Response(200, json=PRODUCTS)
        seen["detail"] += 1
        return httpx.Response(200, json=PRODUCTS[0] | {"reviews": []})

    drive(shop)
    assert 60 <= seen.total() <= 140, f"expected about 120 requests, saw {seen.total()}"
    assert seen["list"] and seen["detail"] and seen["checkout"]
    assert seen["checkout"] < seen["list"] + seen["detail"], "most customers should only browse"


def test_keeps_going_when_the_shop_is_broken():
    calls = 0

    def broken(request):
        nonlocal calls
        calls += 1
        if calls % 2:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(500, text="oops")

    drive(broken, seconds=1)
    assert calls > 10
