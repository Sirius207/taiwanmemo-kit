"""Log to logs/YYYY-MM-DD.log and the console."""
from __future__ import annotations
import logging
from datetime import date
from pathlib import Path


def setup_logging(logs_dir: Path) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(logs_dir / f"{date.today()}.log", encoding="utf-8"),
                  logging.StreamHandler()],
    )
