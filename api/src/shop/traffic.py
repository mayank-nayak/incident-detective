"""Fake customers, run as their own process."""

import asyncio
import os
import random

import httpx

MAX_WAITING_CUSTOMERS = 20
REMOVED_PRODUCT_ID = 9_999


async def run_traffic(client: httpx.AsyncClient, rps: float, stop: asyncio.Event) -> None:
    """Send about `rps` requests a second until `stop` is set.

    Each customer is a separate task, so a slow shop still gets new customers, as a
    real one would. The limit stops them piling up forever.
    """
    product_ids: list[int] = []
    customers: set[asyncio.Task] = set()
    try:
        while not stop.is_set():
            if len(customers) < MAX_WAITING_CUSTOMERS:
                task = asyncio.create_task(send_one(client, product_ids))
                customers.add(task)
                task.add_done_callback(customers.discard)
            try:
                await asyncio.wait_for(stop.wait(), timeout=random.uniform(0.5, 1.5) / rps)
            except TimeoutError:
                pass
    finally:
        for task in customers:
            task.cancel()


async def send_one(client: httpx.AsyncClient, product_ids: list[int]) -> None:
    """One request from one customer. A broken shop must not stop the traffic."""
    choice = random.random()
    try:
        if not product_ids or choice < 0.30:
            response = await client.get("/products")
            response.raise_for_status()
            product_ids[:] = [product["id"] for product in response.json()]
        elif choice < 0.80:
            await client.get(f"/products/{random.choice(product_ids)}")
        elif choice < 0.85:
            # An old link to a product that is gone. Real shops get these too.
            await client.get(f"/products/{REMOVED_PRODUCT_ID}")
        else:
            item = {"product_id": random.choice(product_ids), "quantity": random.randint(1, 3)}
            await client.post("/checkout", json={"items": [item]})
    except httpx.HTTPError:
        pass


async def main() -> None:
    base_url = os.environ.get("SHOP_URL", "http://127.0.0.1:8000")
    rps = float(os.environ.get("TRAFFIC_RPS", "3"))
    async with httpx.AsyncClient(base_url=base_url, timeout=10) as client:
        await run_traffic(client, rps, asyncio.Event())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
