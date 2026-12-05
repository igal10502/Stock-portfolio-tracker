"""Settings read from the environment (and a local .env file, if present)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/portfolio.db")


def ensure_sqlite_dir(url: str) -> None:
    """Create the folder holding a file-based SQLite database, so first run just works."""
    prefix = "sqlite:///"
    if url.startswith(prefix) and url != "sqlite://" and ":memory:" not in url:
        Path(url[len(prefix) :]).parent.mkdir(parents=True, exist_ok=True)
