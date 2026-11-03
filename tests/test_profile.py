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
