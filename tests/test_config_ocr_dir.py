from pathlib import Path
from twmemokit.config import Config


def _cfg(tmp_path):
    return Config(
        vault_root=tmp_path, threads_subdir="", notes_folders=[], strip_prefixes=[],
        valid_categories=set(), category_aliases={}, skip_titles=set(),
        max_per_run=30, delay_min=1.0, delay_max=2.0, ai_model="m", ai_language="繁體中文",
        state_db=Path("state.db"), logs_dir=Path("logs"),
    )


def test_ocr_dir_no_subdir(tmp_path):
    assert _cfg(tmp_path).ocr_dir == tmp_path / "ocr"


def test_ocr_dir_with_subdir(tmp_path):
    c = _cfg(tmp_path)
    object.__setattr__(c, "threads_subdir", "Threads")
    assert c.ocr_dir == tmp_path / "Threads" / "ocr"
