"""Central application configuration."""

from dataclasses import dataclass
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str = "InvTracker — Inventory Movement & Approval System"
    environment: str = os.getenv("INVENTORY_ENV", "development")
    database_path: Path = Path(
        os.getenv("INVENTORY_DB_PATH", PROJECT_ROOT / "data" / "inventory.db")
    )
    seed_password: str | None = os.getenv("INVENTORY_SEED_PASSWORD")


settings = Settings()
