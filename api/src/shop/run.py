"""Starts everything together: the payment provider, the shop and the fake traffic.

uv run python -m shop.run --reload
"""

import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request

PAYMENT_PORT = "9100"


def wait_until_healthy(url: str, shop: subprocess.Popen, seconds: float = 30) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and shop.poll() is None:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=1):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=os.environ.get("PORT", "8000"))
    parser.add_argument("--reload", action="store_true", help="restart the shop when code changes")
    args = parser.parse_args()

    # Railway stops a container with SIGTERM. Turn it into a normal exit so `finally` runs.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    uvicorn = [sys.executable, "-m", "uvicorn", "--no-access-log"]
    shop_url = f"http://127.0.0.1:{args.port}"
    children: list[subprocess.Popen] = []

    def start(command: list[str], **env: str) -> subprocess.Popen:
        child = subprocess.Popen(command, env=os.environ | env)
        children.append(child)
        return child

    try:
        payments = start([*uvicorn, "shop.payment_provider:app", "--port", PAYMENT_PORT])
        shop = start(
            [
                *uvicorn,
                "shop.main:create_app",
                "--factory",
                "--host",
                args.host,
                "--port",
                args.port,
            ]
            + (["--reload", "--reload-dir", "src"] if args.reload else [])
        )
        if not wait_until_healthy(shop_url, shop):
            print("[run] the shop did not start", file=sys.stderr)
            return 1
        print(f"[run] shop is up at {shop_url}", flush=True)

        traffic = start([sys.executable, "-m", "shop.traffic"], SHOP_URL=shop_url)
        traffic_running = True
        while shop.poll() is None and payments.poll() is None:
            # Losing the fake customers should not take the shop down.
            if traffic_running and traffic.poll() is not None:
                print("[run] fake traffic stopped, the shop is still running", flush=True)
                traffic_running = False
            time.sleep(0.5)
        print("[run] a server stopped, shutting down", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


if __name__ == "__main__":
    sys.exit(main())
