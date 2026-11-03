import pytest
from twmemokit.notes_reader import normalize_category

PREFIXES = ["⭐", "重要:", "重要："]


@pytest.mark.parametrize("title,main,sub,stem", [
    ("政治7", "政治", None, "政治"),
    ("政治6", "政治", None, "政治"),
    ("政治", "政治", None, "政治"),
    ("⭐ 重要:裝潢", "裝潢", None, "裝潢"),
    ("⭐重要：裝潢", "裝潢", None, "裝潢"),
    ("休閒:旅遊", "休閒", "旅遊", "休閒-旅遊"),
    ("休閒：旅遊", "休閒", "旅遊", "休閒-旅遊"),
    ("  政治10  ", "政治", None, "政治"),
    ("休閒:旅遊3", "休閒", "旅遊", "休閒-旅遊"),
    ("政治文3", "政治文", None, "政治文"),
    ("政治文-2", "政治文", None, "政治文"),      # dash-number serial
    ("政治文-10", "政治文", None, "政治文"),
])
def test_normalize_category(title, main, sub, stem):
    cat = normalize_category(title, PREFIXES)
    assert cat.main == main
    assert cat.sub == sub
    assert cat.filename_stem == stem


def test_display_keeps_colon():
    assert normalize_category("休閒:旅遊", PREFIXES).display == "休閒:旅遊"


def test_filename_stem_has_no_colon():
    assert ":" not in normalize_category("休閒:旅遊", PREFIXES).filename_stem
    assert "：" not in normalize_category("休閒：旅遊", PREFIXES).filename_stem
