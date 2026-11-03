from twmemokit.timeline_sources import PERSONAL, load_tiers, tier_of

YAML = """
tiers:
  - label: 公共/非營利
    accounts: [cnanews_tw, pts.news]
  - label: 獨立媒體
    accounts: [watchout.tw]
"""


def test_tier_lookup_ranks_in_file_order(tmp_path):
    p = tmp_path / "s.yaml"; p.write_text(YAML, encoding="utf-8")
    tiers = load_tiers(p)
    assert tier_of("cnanews_tw", tiers) == (1, "公共/非營利")
    assert tier_of("watchout.tw", tiers) == (2, "獨立媒體")
    assert tier_of("someone", tiers) == (3, PERSONAL)          # unknown -> lowest rank


def test_missing_file_means_everyone_personal(tmp_path):
    assert tier_of("cnanews_tw", load_tiers(tmp_path / "none.yaml")) == (1, PERSONAL)
