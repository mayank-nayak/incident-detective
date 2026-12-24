"""Part 5: fake customers. Steps are in docs/day-1.md."""

import asyncio
import os

import httpx


async def run_traffic(client: httpx.AsyncClient, rps: float, stop: asyncio.Event) -> None:
    """Send about `rps` requests a second until `stop` is set."""
    raise NotImplementedError("Part 5: fake traffic")


async def main() -> None:
    base_url = os.environ.get("SHOP_URL", "http://127.0.0.1:8000")
    rps = float(os.environ.get("TRAFFIC_RPS", "3"))
    async with httpx.AsyncClient(base_url=base_url, timeout=10) as client:
        await run_traffic(client, rps, asyncio.Event())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except NotImplementedError as exc:
        print(f"[traffic] {exc} (not written yet)")
    except KeyboardInterrupt:
        pass
