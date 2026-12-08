from collections import Counter

import pytest

from twmemokit import lint_baseline as lb
from twmemokit.report_io import LintRefused, gate

ROW = ("R1", "claims[0].explanation", "寫法：點名了沒附上的來源（示範日報）", "據示範日報報導")


def test_only_promoted_rules_count_and_details_are_dropped():
    assert lb.promoted(ROW[2]) and lb.base(ROW[2]) == "寫法：點名了沒附上的來源"
    assert not lb.promoted("寫法：適合寫成時間軸")
    assert lb.counts([ROW, ("R1", "", "寫法：適合寫成時間軸", "")]) == Counter({"R1|claims[0].explanation|寫法：點名了沒附上的來源": 1})


def test_rows_in_the_baseline_pass_and_new_ones_do_not():
    base = lb.counts([ROW])
    reworded = (*ROW[:3], "據示範日報報導，改了用字")
    assert lb.over([reworded], base) == []                       # same place, same rule: still the old one
    second = ("R1", "claims[1].explanation", ROW[2], "x")
    assert lb.over([ROW, second], base) == [second]
    assert lb.over([ROW, ROW], base) == [ROW]                     # one more of the same than the baseline holds


def test_prune_drops_fixed_and_adds_nothing():
    old = Counter({"a": 2, "b": 1})
    assert lb.prune(Counter({"a": 1, "c": 5}), old) == Counter({"a": 1})


def test_save_and_load(tmp_path):
    p = tmp_path / "b.json"
    lb.save(Counter({"x|y|z": 2}), p)
    assert lb.load(p) == Counter({"x|y|z": 2}) and lb.load(tmp_path / "none.json") == Counter()


def test_a_tool_edit_that_adds_a_promoted_reminder_is_refused():
    c = {"text": "示範市長說要蓋三座橋", "verdict": "無法確認", "explanation": "沒有找到。", "search_summary": "示範日報",
         "missing": "市府公文"}
    before = {"claims": [c]}
    after = {"claims": [{**c, "search_summary": ""}]}
    with pytest.raises(LintRefused, match="無法確認沒有查詢紀錄"):
        gate("R1", before, after)
    gate("R1", after, after)                                       # already there: an unrelated edit passes
