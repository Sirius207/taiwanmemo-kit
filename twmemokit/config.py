from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import yaml

from twmemokit import paths


@dataclass
class Config:
    vault_root: Path
    threads_subdir: str
    notes_folders: list[str]
    strip_prefixes: list[str]
    valid_categories: set[str]
    category_aliases: dict[str, str]
    skip_titles: set[str]
    max_per_run: int
    delay_min: float
    delay_max: float
    ai_model: str
    ai_language: str
    state_db: Path                     # state_db, index_db: read by a site's extension (e.g. its own scraper or index), not the kit
    logs_dir: Path
    index_db: Path = Path("index.db")
    category_groups: dict[str, str] = field(default_factory=dict)  # category -> parent folder
    csv_sources: list[str] = field(default_factory=list)  # glob patterns of saved-post CSV exports; read by a site's extension, not the kit

    @property
    def raw_dir(self) -> Path:
        return self.vault_root / self.threads_subdir / "raw"

    @property
    def notes_dir(self) -> Path:
        return self.vault_root / self.threads_subdir / "notes"

    @property
    def attachments_dir(self) -> Path:
        return self.vault_root / self.threads_subdir / "attachments"

    @property
    def ocr_dir(self) -> Path:
        return self.vault_root / self.threads_subdir / "ocr"


def load_config(path: str | Path | None = None) -> Config:
    """Read config.yaml (default: the data root's, twmemokit.paths); relative paths in it are relative to its folder."""
    path = Path(path) if path else paths.CONFIG
    # a data folder without config.yaml runs on the kit defaults; a config file named on purpose must exist
    missing_default = path == paths.CONFIG and not path.exists()
    data = {} if missing_default else yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    here = path.resolve().parent
    # the kit only needs paths; the vault, notes, scraper and csv sections are read by a site's own extension
    vault, notes, cat = data.get("vault") or {}, data.get("notes") or {}, data.get("category") or {}
    scraper, ai, ps = data.get("scraper") or {}, data.get("ai") or {}, data.get("paths") or {}
    groups_raw = cat.get("groups") or {}   # parent -> [categories]
    category_groups = {c: parent for parent, cats in groups_raw.items() for c in cats}
    return Config(
        category_groups=category_groups,
        csv_sources=[str(Path(p).expanduser()) for p in
                     ((data.get("sources") or {}).get("csv") or [])],
        vault_root=paths.resolve(vault["root"], here) if vault.get("root") else here,   # no vault: images under the data root
        threads_subdir=vault.get("threads_subdir", ""),
        notes_folders=list(notes.get("folders") or []),
        strip_prefixes=list(cat.get("strip_prefixes") or []),
        valid_categories=set(cat.get("valid") or []),
        category_aliases=dict(cat.get("aliases") or {}),
        skip_titles=set(cat.get("skip_titles") or []),
        max_per_run=int(scraper.get("max_per_run", 30)),
        delay_min=float(scraper.get("delay_min_seconds", 5)),
        delay_max=float(scraper.get("delay_max_seconds", 15)),
        ai_model=ai.get("model", "claude-haiku-4-5-20251001"),
        ai_language=ai.get("language", "繁體中文"),
        state_db=paths.resolve(ps.get("state_db", "state.db"), here),
        logs_dir=paths.resolve(ps.get("logs_dir", "logs"), here),
        index_db=paths.resolve(ps.get("index_db", "index.db"), here),
    )
