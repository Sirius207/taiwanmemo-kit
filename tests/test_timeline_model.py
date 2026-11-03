from twmemokit.timeline_model import (CITIES, FALLBACK_LANE, LANES, CityTimeline, Event,
                                load_city, save_city)


def test_constants():
    assert CITIES == ["台北", "桃園", "台中", "台南", "花蓮"]
    assert LANES[0] == "交通" and LANES[-1] == FALLBACK_LANE == "言論/其他"
    assert "行道樹" in LANES and "選舉" in LANES


def test_save_and_load_roundtrip(tmp_path):
    ev = Event(id="台北-0001", lane="交通", date="2026-10-18", date_source="event",
               title="高志遠提出松機遷移", summary="摘要", location="松山機場",
               post_ids=["DA", "DB"], uncertain=True, uncertain_reason="不確定")
    tl = CityTimeline(city="台北", built_at="2026-10-21T12:00:00", post_ids=["DA", "DB"],
                      events=[ev])
    save_city(tmp_path, tl)
    assert (tmp_path / "台北.json").exists()
    got = load_city(tmp_path, "台北")
    assert got == tl
    assert load_city(tmp_path, "花蓮") is None


def test_last_id_roundtrips_and_defaults_to_zero_for_old_files(tmp_path):
    save_city(tmp_path, CityTimeline("台北", "t", [], [], last_id=12))
    assert load_city(tmp_path, "台北").last_id == 12
    (tmp_path / "桃園.json").write_text(
        '{"city": "桃園", "built_at": "t", "post_ids": [], "events": []}', encoding="utf-8")
    assert load_city(tmp_path, "桃園").last_id == 0
