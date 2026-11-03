from twmemokit.config import load_config

_YAML = """
vault: {root: /tmp/v, threads_subdir: ""}
notes: {folders: [N]}
category:
  strip_prefixes: []
  valid: [動畫, AI, 政治]
  groups:
    休閒: [動畫, 小說]
    成長: [社交, AI]
    知識: [常識]
scraper: {max_per_run: 30, delay_min_seconds: 1, delay_max_seconds: 2}
ai: {model: m, language: 繁體中文}
paths: {state_db: s.db, logs_dir: logs}
"""


def test_load_config_inverts_groups(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(_YAML, encoding="utf-8")
    cfg = load_config(str(p))
    assert cfg.category_groups["動畫"] == "休閒"
    assert cfg.category_groups["小說"] == "休閒"
    assert cfg.category_groups["AI"] == "成長"
    assert cfg.category_groups["常識"] == "知識"
    # unlisted category -> no group
    assert cfg.category_groups.get("政治") is None


def test_load_config_no_groups_defaults_empty(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(_YAML.replace("  groups:\n    休閒: [動畫, 小說]\n    成長: [社交, AI]\n    知識: [常識]\n", ""),
                 encoding="utf-8")
    cfg = load_config(str(p))
    assert cfg.category_groups == {}


def test_load_config_reads_csv_sources(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(_YAML + "sources: {csv: ['~/x/threadpocket_*.csv']}\n", encoding="utf-8")
    cfg = load_config(str(p))
    assert cfg.csv_sources and cfg.csv_sources[0].endswith("/x/threadpocket_*.csv")
    p.write_text(_YAML, encoding="utf-8")
    assert load_config(str(p)).csv_sources == []
