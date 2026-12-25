"""Everything that can differ between two copies of the shop.

Several copies run at once when incidents are made, so nothing here is a global.
Each app is created with its own Settings.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    payment_url: str = "http://127.0.0.1:9100"
    pool_size: int = 5
    metrics_window_seconds: float = 60

    @property
    def db_path(self) -> Path:
        return self.data_dir / "shop.db"

    @property
    def log_path(self) -> Path:
        return self.data_dir / "shop.log"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.environ.get("SHOP_DATA_DIR", "data")),
            payment_url=os.environ.get("PAYMENT_URL", "http://127.0.0.1:9100"),
            metrics_window_seconds=float(os.environ.get("METRICS_WINDOW_SECONDS", "60")),
        )
