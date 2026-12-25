"""One private copy of the shop: its own source, database, ports and processes."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Self

import shop

# Only these reach the copy. In particular, an Anthropic API key never does.
PASSED_ON = ("PATH", "HOME", "LANG", "TMPDIR", "SYSTEMROOT")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class ShopCopy:
    """Use as a context manager. Leaving the block stops every process it started."""

    def __init__(self, folder: Path, rps: float, metrics_window_seconds: float) -> None:
        self.source = folder / "app" / "shop"
        self.data_dir = folder / "data"
        self.output = folder / "output.txt"
        self.rps = rps
        self.shop_port = free_port()
        self.payment_port = free_port()
        self.url = f"http://127.0.0.1:{self.shop_port}"
        self.env = {name: os.environ[name] for name in PASSED_ON if name in os.environ} | {
            "PYTHONPATH": str(self.source.parent),  # found before the installed shop
            "SHOP_DATA_DIR": str(self.data_dir),
            "SHOP_URL": self.url,
            "PAYMENT_URL": f"http://127.0.0.1:{self.payment_port}",
            "METRICS_WINDOW_SECONDS": str(metrics_window_seconds),
            "TRAFFIC_RPS": str(rps),
        }
        self._shop: subprocess.Popen | None = None
        self._payments: subprocess.Popen | None = None
        self._traffic: subprocess.Popen | None = None
        shutil.copytree(
            Path(shop.__file__).parent, self.source, ignore=shutil.ignore_patterns("__pycache__")
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        # Customers leave first. Stopping the payment provider while someone is still
        # paying would log a failure that is not part of the incident.
        for process in (self._traffic, self._shop, self._payments):
            stop(process)

    def start(self) -> None:
        self._payments = self._server("shop.payment_provider:app", self.payment_port)
        self._wait_for(self._payments, self.payment_port)
        self._start_shop()
        self._traffic = self._python("-m", "shop.traffic")

    def restart(self) -> None:
        """What a deploy does: stop the old code and start the new."""
        stop(self._shop)
        self._start_shop()

    def metrics(self) -> dict:
        with urllib.request.urlopen(f"{self.url}/metrics", timeout=5) as response:
            return json.load(response)

    def _start_shop(self) -> None:
        self._shop = self._server("shop.main:create_app", self.shop_port, "--factory")
        self._wait_for(self._shop, self.shop_port)

    def _wait_for(self, server: subprocess.Popen, port: int) -> None:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and server.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"a server did not start:\n{self.output.read_text()[-2000:]}")

    def _server(self, app: str, port: int, *options: str) -> subprocess.Popen:
        return self._python(
            "-m", "uvicorn", app, "--port", str(port), "--no-access-log",
            "--timeout-graceful-shutdown", "2", *options,
        )  # fmt: skip

    def _python(self, *args: str) -> subprocess.Popen:
        with self.output.open("a") as output:
            return subprocess.Popen(
                [sys.executable, *args],
                cwd=self.source.parent,
                env=self.env,
                stdout=output,
                stderr=subprocess.STDOUT,
            )


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
