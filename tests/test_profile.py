import shutil

from twmemokit import profile, settings


def test_built_in_profile_is_the_default():
    assert profile.folder() == profile.BUILT_IN / "taiwan_politics"
    assert "cna.com.tw" in profile.data("sources")["b"]
    assert profile.data("terms")["banned"][0]["word"] == "陸配"


def test_a_copied_profile_folder_replaces_it(tmp_path, monkeypatch):
    mine = tmp_path / "my_profile"
    shutil.copytree(profile.BUILT_IN / "taiwan_politics", mine)
    (mine / "lint.yaml").write_text("election_day: 2030-01-05\n", encoding="utf-8")
    monkeypatch.setattr(settings, "_cached", lambda: {"profile": str(mine)})
    assert profile.folder() == mine
    assert str(profile.data("lint")["election_day"]) == "2030-01-05"


def test_site_principles_are_added_after_the_profiles(tmp_path, monkeypatch):
    from twmemokit import paths
    monkeypatch.setattr(paths, "PRINCIPLES", tmp_path / "none.md")             # no complete file of the site's own
    (tmp_path / "over").mkdir()
    (tmp_path / "over" / "principles.md").write_text("## 10. 本站自己的規則\n", encoding="utf-8")
    monkeypatch.setattr(settings, "_cached", lambda: {"profile_overrides": str(tmp_path / "over")})
    text = profile.principles()
    assert text.startswith("# 查核原則") and text.rstrip().endswith("## 10. 本站自己的規則")
    own = tmp_path / "mine.md"; own.write_text("# 我的原則\n", encoding="utf-8")
    monkeypatch.setattr(paths, "PRINCIPLES", own)                              # a complete file replaces both
    assert profile.principles() == "# 我的原則\n"
