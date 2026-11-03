from pathlib import Path

from twmemokit import paths
from twmemokit.config import load_config

CONFIG = """
vault: {root: /tmp/vault, threads_subdir: ""}
notes: {folders: []}
category: {strip_prefixes: [], valid: []}
scraper: {max_per_run: 1, delay_min_seconds: 0, delay_max_seconds: 0}
ai: {model: m, language: zh}
paths: {state_db: state.db, logs_dir: logs, index_db: /abs/index.db}
"""


def test_root_is_the_nearest_folder_with_a_config(tmp_path, monkeypatch):
    monkeypatch.delenv("TWMEMOKIT_ROOT", raising=False)
    (tmp_path / "config.yaml").write_text("{}", encoding="utf-8")
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert paths.find_root(deep) == tmp_path.resolve()


def test_root_without_a_config_is_the_start_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("TWMEMOKIT_ROOT", raising=False)
    assert paths.find_root(tmp_path) == tmp_path.resolve()


def test_env_var_wins(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("{}", encoding="utf-8")
    other = tmp_path / "snapshot"
    other.mkdir()
    monkeypatch.setenv("TWMEMOKIT_ROOT", str(other))
    assert paths.find_root(tmp_path) == other.resolve()


def test_relative_paths_sit_under_the_root_absolute_ones_stay(tmp_path):
    assert paths.resolve("timeline", tmp_path) == tmp_path / "timeline"
    assert paths.resolve("/data/timeline", tmp_path) == Path("/data/timeline")


def test_config_paths_are_relative_to_the_config_folder(tmp_path):
    (tmp_path / "config.yaml").write_text(CONFIG, encoding="utf-8")
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.state_db == tmp_path / "state.db"
    assert cfg.logs_dir == tmp_path / "logs"
    assert cfg.index_db == Path("/abs/index.db")


def test_a_data_folder_without_config_runs_on_defaults(tmp_path, monkeypatch):
    import pytest
    from twmemokit import config
    monkeypatch.setattr(paths, "CONFIG", tmp_path / "config.yaml")
    assert config.load_config().vault_root == tmp_path            # no config.yaml: kit defaults, images under the root
    with pytest.raises(FileNotFoundError):                        # a config file named on purpose must exist
        config.load_config(tmp_path / "other.yaml")
