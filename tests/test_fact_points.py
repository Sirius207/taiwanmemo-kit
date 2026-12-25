"""Structured timeline points on facts (twmemokit/fact_points.py): payload, public mode, lint, tools. Invented data."""
import json

import pytest

from twmemokit.fact_points import payload_point, point_line, point_strings, point_text, split_date
from twmemokit.facts_data import public_payload, sens_attach
from twmemokit.facts_lint import lint_fact, warn_fact
from twmemokit.tools import points as pts_tool
from twmemokit.tools.report_edit import one

PEOPLE_YAML = """\
- name: 林文昊
  kind: 人物
  aliases: [林議員]
  affiliations:
    - {party: 甲黨, role: 市議員, from: 2022-12-25, to: null}
- name: 青松市教育局
  kind: 機構
- name: 陳一般
  kind: 人物
  exclude: true
"""


def people(tmp_path):
    from twmemokit.people import load_people
    f = tmp_path / "people.yaml"
    f.write_text(PEOPLE_YAML, encoding="utf-8")
    return f, *load_people(f)


STRUCT = {"date": "09-09", "role": "議員", "actors": ["林議員"], "text": "質詢停課安排"}


def test_point_helpers_read_both_forms():
    assert point_text("09-08 校方公告停課") == "09-08 校方公告停課" and point_text(STRUCT) == "質詢停課安排"
    assert point_strings(STRUCT) == ["質詢停課安排", "議員", "林議員"]
    assert point_strings({"role": "校方", "tags": [{"label": "某某國小"}], "text": "說明"}) == ["說明", "校方", "某某國小"]
    assert point_line(STRUCT) == "09-09 議員（林議員）：質詢停課安排"
    assert split_date("09-23 校方說明") == ("09-23", "校方說明")
    assert split_date("2026-09-23：議員質詢") == ("2026-09-23", "議員質詢")
    assert split_date("9 月 23 日教育局回應") == ("09-23", "教育局回應")
    assert split_date("3.5 億元預算") == ("", "3.5 億元預算")


def test_payload_normalises_string_and_structured_points(tmp_path):
    _, ppl, alias = people(tmp_path)
    assert payload_point("舊寫法的要點", ppl, alias, "2026-09-01") == "舊寫法的要點"
    p = payload_point(STRUCT, ppl, alias, "2026-09-01")
    assert p == {"date": "09-09", "role": "議員", "text": "質詢停課安排",
                 "tags": [{"label": "林文昊", "title": "市議員（甲黨）", "public": True}], "side": "", "marks": [], "src": []}   # alias resolved
    # side and marks pass through; a mark the text doesn't contain is dropped
    sm = payload_point(STRUCT | {"side": "質疑方", "marks": ["停課", "不在文中"]}, ppl, alias, "2026")
    assert sm["side"] == "質疑方" and sm["marks"] == ["停課"]
    assert payload_point(STRUCT | {"side": "民間"}, ppl, alias, "2026")["side"] == "質疑方"         # the older name
    assert payload_point(STRUCT | {"side": "家長"}, ppl, alias, "2026")["side"] == ""
    org = payload_point({"role": "教育局", "actors": ["青松市教育局"], "text": "回應"}, ppl, alias, "2026")
    assert org["tags"] == [{"label": "青松市教育局", "title": "機構", "public": True}]
    private = payload_point({"role": "家長", "actors": ["陳一般", "王路人"], "text": "陳一般說明"}, ppl, alias, "2026")
    assert [t["public"] for t in private["tags"]] == [False, False]       # excluded entry; not in people.yaml


def test_facts_payload_carries_structured_points_and_mixed_facts(tmp_path):
    from tests.test_facts_data import report, setup
    canon = {"k1": {"text": "青松市停課爭議", "type": "事件", "date": "2026-09-08", "actors": [],
                    "points": ["2026-09-08 校方公告停課", STRUCT], "evidence": []}}
    s = {"id": "s1", "key": "k1", "claims": [0], "evidence": []}
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [s])], canon)
    f = next(x for x in out["facts"] if x["key"] == "k1")
    assert f["points"][0] == "2026-09-08 校方公告停課"
    assert f["points"][1]["role"] == "議員" and f["points"][1]["tags"][0]["label"] == "林議員"   # not in the test roster


def _public(facts, redact=()):
    return public_payload(facts, set(), redact=redact)["facts"][0]


def test_public_mode_keeps_public_tags_and_drops_private_people(tmp_path):
    import re
    _, ppl, alias = people(tmp_path)
    points = [payload_point(STRUCT, ppl, alias, "2026-09-01"),
              payload_point({"date": "09-10", "role": "家長", "actors": ["陳一般"], "text": "陳一般向教育局陳情"}, ppl, alias, "2026"),
              payload_point({"date": "09-11", "role": "教育局", "actors": ["青松市教育局"], "text": "回應王小華的陳情"}, ppl, alias, "2026"),
              "陳一般之後再次陳情"]
    f = {"key": "K", "text": "陳一般與林文昊", "actors": ["林文昊", "陳一般"], "actor_parties": [{"name": "陳一般", "party": ""}],
         "points": points, "mentions": []}
    g = _public([f], redact=[(re.compile("王小華"), "一名家長")])
    p0, p1, p2, p3 = g["points"]
    assert p0["tags"] == [{"label": "林文昊", "title": "市議員（甲黨）"}]          # public figure kept, no `public` flag
    assert p1["tags"] == [] and p1["role"] == "家長" and p1["text"] == "家長向教育局陳情"   # private: tag dropped, name -> role
    assert p2["tags"] == [{"label": "青松市教育局", "title": "機構"}] and p2["text"] == "回應一名家長的陳情"   # redact list
    assert p3 == "〇〇〇之後再次陳情" and g["text"] == "〇〇〇與林文昊"
    assert g["actors"] == ["林文昊"] and g["actor_parties"] == []
    assert "陳一般" not in json.dumps(g, ensure_ascii=False)


def test_public_mode_shows_no_tags_on_points_built_elsewhere():
    g = _public([{"key": "K", "text": "t", "points": [{"role": "校方", "actors": ["某人"], "text": "說明"}], "mentions": []}])
    assert g["points"] == [{"date": "", "role": "校方", "tags": [], "text": "說明", "side": "", "marks": [], "src": []}]


def test_lint_reads_structured_points():
    f = {"text": "某事", "points": ["一般要點", {"role": "陸配團體", "actors": [], "text": "見先前報告"}]}
    fields = {w for w, _, _ in lint_fact(f)}
    assert "points[1].role" in fields                                 # 陸配 -> 中配 (terminology)
    assert all(isinstance(t, str) for _, _, t in warn_fact(f))


def test_sensitivity_and_search_texts_include_role_and_actors():
    f = {"text": "t", "actors": [], "sources": [], "mentions": [],
         "points": [{"date": "", "role": "家長", "tags": [{"label": "林文昊", "title": ""}], "text": "起訴"}]}
    sens_attach([f], {})
    assert f["sens"]                                               # ran over the structured point without error


def test_report_edit_fact_point_keeps_the_structure():
    canon = {"k": {"text": "t", "points": ["其他", dict(STRUCT)]}}
    before, after, note, correction = one({"claims": []}, canon, {"op": "fact_point", "key": "k", "old": "質詢", "new": "書面質詢",
                                                                  "why": "更正形式", "wording": True}, "2026-10-28T00:00:00")
    assert canon["k"]["points"][1] == {**STRUCT, "text": "書面質詢停課安排"} and not correction
    assert before == STRUCT and after["date"] == "09-09"


@pytest.fixture
def ledger(tmp_path):
    f, _, _ = people(tmp_path)
    canon = tmp_path / "facts.json"
    canon.write_text(json.dumps({"k": {"text": "停課爭議", "date": "2026-09-08", "points": [
        "09-08 校方公告停課 3 天", "09-09 議員林文昊質詢；09-10 教育局回應將檢討 2 項規定"]}}, ensure_ascii=False), encoding="utf-8")

    def run(edits):
        e = tmp_path / "edits.json"
        e.write_text(json.dumps(edits, ensure_ascii=False), encoding="utf-8")
        (tmp_path / "factchecks").mkdir(exist_ok=True)          # its own data folder: nothing is written outside tmp_path
        done, refused = pts_tool.apply(e, canon, f, tmp_path / "points.jsonl", tmp_path / ".lock", tmp_path / "factchecks")
        return done, refused, json.loads(canon.read_text(encoding="utf-8"))["k"]
    return run, tmp_path


def test_points_apply_converts_a_point_as_format_only(ledger):
    run, tmp = ledger
    done, refused, f = run([{"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天", "why": "時序"}])
    assert (done, refused) == (1, 0)
    assert f["points"][0] == {"date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天"}
    assert "只改格式" in f["revisions"][-1]["note"] and "更正" not in f["revisions"][-1]["note"]
    log = json.loads((tmp / "points.jsonl").read_text(encoding="utf-8"))
    assert log["before"] == "09-08 校方公告停課 3 天" and log["after"][0]["role"] == "校方"


def test_points_apply_refuses_dropped_numbers_unknown_actors_and_empty_role(ledger):
    run, _ = ledger
    assert run([{"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課", "why": "w"}])[:2] == (0, 1)
    assert run([{"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": ["某某國小"], "text": "公告停課 3 天", "why": "w"}])[:2] == (0, 1)
    assert run([{"key": "k", "i": 0, "date": "09-08", "role": "", "actors": ["某某國小"], "text": "公告停課 3 天", "why": "w"}])[:2] == (0, 1)
    assert run([{"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天", "src": ["自由時報"], "why": "w"}])[:2] == (0, 1)
    assert run([{"key": "k", "i": 5, "date": "", "role": "校方", "actors": [], "text": "x", "why": "w"}])[:2] == (0, 1)
    *_, f = run([])
    assert f["points"][0] == "09-08 校方公告停課 3 天" and "revisions" not in f      # nothing written


def test_points_apply_splits_one_point_into_several(ledger):
    run, _ = ledger
    split = [{"date": "09-09", "role": "議員", "actors": ["林議員"], "text": "議員林文昊質詢"},
             {"date": "09-10", "role": "教育局", "actors": ["青松市教育局"], "text": "教育局回應將檢討 2 項規定"}]
    done, refused, f = run([{"key": "k", "i": 1, "split": split, "why": "拆成時序"}])
    assert (done, refused) == (1, 0) and len(f["points"]) == 3 and f["points"][2]["role"] == "教育局"
    assert "只改格式" in f["revisions"][-1]["note"]


def test_points_apply_refuses_a_split_that_drops_a_number(ledger):
    run, _ = ledger
    bad = [{"date": "09-09", "role": "議員", "actors": ["林議員"], "text": "議員林文昊質詢"},
           {"date": "09-10", "role": "教育局", "actors": [], "text": "教育局回應將檢討規定"}]      # the 2 is gone
    assert run([{"key": "k", "i": 1, "split": bad, "why": "w"}])[:2] == (0, 1)


def test_points_apply_marks_a_rewrite_as_a_correction(ledger):
    run, _ = ledger
    *_, f = run([{"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方宣布全校停課 3 天", "why": "依公告",
                  "src": ["https://news.example/9"], "add_evidence": ["https://news.example/9"],
                  "titles": {"https://news.example/9": "示範標題"}}])
    assert f["revisions"][-1]["note"].startswith("更正事實")
    assert f["evidence"][-1] == "https://news.example/9" and f["points"][0]["src"] == ["https://news.example/9"]


def test_points_show_suggests_a_date_split(ledger, monkeypatch):
    _, tmp = ledger
    out = pts_tool.show("k", tmp / "facts.json")
    assert "[0] 09-08 校方公告停課 3 天" in out and '"date": "09-08"' in out and '"text": "校方公告停課 3 天"' in out


def _page_functions() -> str:
    """The point helpers of facts.js (and what they call), cut out so node can run them without a page."""
    import re
    from twmemokit.web import FACTS_DIR
    js = (FACTS_DIR / "facts.js").read_text(encoding="utf-8")
    parts = [re.search(rf"^const {n} = .*?;$", js, re.M | re.S)[0] for n in ("esc", "pointWords", "PC", "srcName", "archLink")]
    parts.append(re.search(r"^const hl = \(s\) => \{.*?^\};$", js, re.M | re.S)[0])
    parts += [re.search(rf"^function {n}\(.*?^\}}$", js, re.M | re.S)[0] for n in ("pointDate", "pointsHtml")]
    return "let Q = '';\n" + "\n".join(parts)


def _node(script: str) -> str:
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node not installed")
    return subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout


def test_page_search_words_and_timeline_markup():
    pts = [STRUCT | {"tags": [{"label": "林文昊", "title": "市議員（甲黨）"}], "side": "質疑方", "marks": ["停課"],
                     "src": ["https://news.example/1", "https://gone.example/2"]},
           {"date": "2026-09-10", "role": "教育局", "tags": [{"label": "青松市教育局", "title": "機構"}], "text": "回應", "side": "支持方"},
           "舊寫法", {"date": "2026-09-10", "role": "議員", "tags": [], "text": "再次質詢", "side": "質疑方"}]
    out = json.loads(_node(_page_functions() + f"""
const pts = {json.dumps(pts, ensure_ascii=False)};
console.log(JSON.stringify({{words: pts.flatMap(pointWords), plain: pointsHtml({{points: ["a", "b"], date: "2026-09-08"}}),
  html: pointsHtml({{points: pts, date: "2026-09-08", sources: [{{url: "https://news.example/1", publisher: "青松日報",
    archive_url: "https://web.archive.org/x"}}]}})}}));"""))
    assert {"議員", "林文昊", "教育局", "青松市教育局", "回應", "舊寫法"} <= set(out["words"])
    assert out["plain"] == '<ol class="points"><li>a</li><li>b</li></ol>'          # string-only facts render as before
    h = out["html"]
    # a point's sources sit under it with their 存檔 link; a URL that is not one of the fact's sources is left out
    assert '<div class="psrc"><span class="srcw"><a href="https://news.example/1"' in h and '>青松日報</a><a class="arch" href="https://web.archive.org/x"' in h
    assert "gone.example" not in h and h.count('class="psrc"') == 1
    # 支持方 cards left, 質疑方 cards indented; the legend says which is which (greyscale, no role colours)
    assert h.startswith('<div class="plegend"><span><i></i>支持方（靠左）</span><span class="civ"><i></i>質疑方（靠右）</span></div><ol class="ptl">') and h.count('<li class="civ">') == 2
    assert " r1" not in h and "ro1" not in h
    # the card's first line says who (name and title; an organisation shows no 「機構」), the second the text, marks highlighted
    assert '<span class="pwho">林文昊<span class="ptitle">市議員（甲黨）</span></span>' in h and "機構" not in h
    assert '質詢<span class="pkey">停課</span>安排' in h
    # a date shows once per day, with a dot on the line; a plain point is a card with no head, and points with no date go last
    assert ">9/9<" in h and h.count(">9/10</time>") == 1 and h.count('class="pd dot"') == 2
    assert h.endswith('<li><span class="pd"></span><div class="pc plain"><div class="pt">舊寫法</div></div></li></ol>')


def test_a_source_known_only_by_its_url_takes_the_outlet_name_the_reports_use(tmp_path):
    from tests.test_facts_data import URL, report, setup
    from urllib.parse import urlparse
    other = f"https://news.{urlparse(URL).hostname.removeprefix('www.')}/another-story"     # same site, not in any report
    canon = {"k1": {"text": "青松市停課爭議", "type": "事件", "date": "2026-09-08", "actors": [],
                    "points": ["2026-09-08 校方公告停課"], "evidence": [other]}}
    s = {"id": "s1", "key": "k1", "claims": [0], "evidence": []}
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [s])], canon)
    f = next(x for x in out["facts"] if x["key"] == "k1")
    assert next(x for x in f["sources"] if x["url"] == other)["publisher"] == "中央社"


def test_points_apply_converts_a_report_statement(ledger, monkeypatch):
    from twmemokit.tools import edit_cap
    _, tmp = ledger
    monkeypatch.setattr(edit_cap, "APPROVALS", tmp / "approvals.jsonl")
    fc = tmp / "fc"
    fc.mkdir()
    (fc / "R1.json").write_text(json.dumps({"report_id": "R1", "checked_by": "human-confirmed", "statements": [
        {"id": "s1", "text": "停課爭議", "points": ["09-08 校方公告停課 3 天"], "evidence": []}]}, ensure_ascii=False), encoding="utf-8")
    e = tmp / "edits.json"
    e.write_text(json.dumps([{"key": "R1#s1", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天",
                              "src": ["https://news.example/1"], "add_evidence": ["https://news.example/1"], "why": "時序",
                              "titles": {"https://news.example/1": "示範標題"}}],
                            ensure_ascii=False), encoding="utf-8")
    assert pts_tool.apply(e, tmp / "facts.json", tmp / "people.yaml", tmp / "points.jsonl", tmp / ".lock", fc) == (1, 0)
    r = json.loads((fc / "R1.json").read_text(encoding="utf-8"))
    s = r["statements"][0]
    assert s["points"][0]["role"] == "校方" and s["evidence"] == ["https://news.example/1"]
    assert r["revisions"][-1]["change"].startswith("s1：補來源") and r["checked_by"] == "human-confirmed"   # a source added: check kept
    assert "R1#s1" in pts_tool.show("R1#s1", tmp / "facts.json", fc) and "(structured)" in pts_tool.show("R1#s1", tmp / "facts.json", fc)


def test_a_month_only_date_moved_out_is_format_only(ledger):
    import json as _j
    run, tmp = ledger
    canon = tmp / "facts.json"
    c = _j.loads(canon.read_text(encoding="utf-8"))
    c["k"]["points"][0] = "2025-12 校方公告停課 3 天"
    canon.write_text(_j.dumps(c, ensure_ascii=False), encoding="utf-8")
    *_, f = run([{"key": "k", "i": 0, "date": "2025-12", "role": "校方", "actors": [], "text": "校方公告停課 3 天", "why": "時序"}])
    assert f["revisions"][-1]["note"].startswith("寫法")


def test_points_apply_corrects_a_wrong_date_only_with_date_fix(ledger):
    run, _ = ledger
    run([{"key": "k", "i": 0, "date": "2025-09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天", "why": "時序"}])
    entry = {"key": "k", "i": 0, "date": "2026-09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天", "why": "依公告日期"}
    assert run([entry])[:2] == (0, 1)                                   # the old year would vanish
    *_, f = run([entry | {"date_fix": True}])
    assert f["points"][0]["date"] == "2026-09-08" and f["revisions"][-1]["note"].startswith("更正事實")


def test_points_tool_sets_which_side_points_are_on(ledger):
    run, _ = ledger
    run([{"key": "k", "i": 1, "why": "時序", "split": [
        {"date": "09-09", "role": "議員", "actors": ["林文昊"], "text": "議員林文昊質詢", "side": "民間"}]}])   # refused: old name
    run([{"key": "k", "i": 1, "why": "時序", "split": [
        {"date": "09-09", "role": "議員", "actors": ["林文昊"], "text": "議員林文昊質詢", "side": "質疑方"},
        {"date": "09-10", "role": "教育局", "actors": ["青松市教育局"], "text": "教育局回應將檢討 2 項規定"}]},
         {"key": "k", "i": 0, "date": "09-08", "role": "校方", "actors": [], "text": "校方公告停課 3 天"}])
    assert run([{"key": "k", "set_sides": {"0": "家長"}}])[:2] == (0, 1)                   # not one of the two sides
    assert run([{"key": "k", "set_sides": {"1": "質疑方"}}])[:2] == (0, 1)                 # nothing changes
    done, refused, f = run([{"key": "k", "set_sides": {"0": "支持方", "1": "質疑方", "2": ""}, "why": "校方與議員"}])
    assert (done, refused) == (1, 0) and [p.get("side") for p in f["points"]] == ["支持方", "質疑方", None]
    assert f["revisions"][-1]["note"] == "寫法：時間軸標明支持方與質疑方（校方與議員，只改格式）"
    assert [p["text"] for p in f["points"]] == ["校方公告停課 3 天", "議員林文昊質詢", "教育局回應將檢討 2 項規定"]


def test_page_orders_points_by_date_and_gives_another_year_its_own_line():
    pts = [{"date": "09-30", "role": "市府", "tags": [], "text": "丙", "side": "支持方"},
           {"date": "09-26", "role": "議員", "tags": [], "text": "乙", "side": "質疑方"},
           {"date": "", "role": "背景", "tags": [], "text": "丁"},
           {"date": "2025-12", "role": "法院", "tags": [], "text": "甲", "side": ""}]
    page = lambda p: json.loads(_node(_page_functions() + f"""
console.log(JSON.stringify(pointsHtml({{points: {json.dumps(p, ensure_ascii=False)}, date: "2026-09-08"}})));"""))
    h = page(pts)
    assert [h.index(f">{t}</div>") for t in "甲乙丙丁"] == sorted(h.index(f">{t}</div>") for t in "甲乙丙丁")   # date order, undated last
    assert "支持方（靠左）" in h and "質疑方（靠右）" in h and '<span class="nside"><i></i>其他</span>' in h
    assert h.count('<li class="civ">') == 1 and h.count('<li class="nside">') == 2      # the court and the background point
    assert '<span class="py">2025</span><span class="ys"> 年 </span>12 月' in h
    assert h.count("未標日期") == 1 and h.index("未標日期") < h.index(">丁</div>")         # undated points sit under their own line
    one = page([pts[0], pts[2]])                                       # one side alone: no legend, no side classes
    assert "plegend" not in one and "nside" not in one


def test_timeline_hint_for_a_story_over_time_or_several_sides():
    from twmemokit.fact_points import fact_dates, timeline_hint
    over_time = {"date": "2026-09-08", "text": "青松市停課爭議的經過：", "points": [
        "2025-12 教育局公告午餐改由公開招標", "09-08 校方公告停課 3 天", "9 月 20 日議會質詢"]}
    assert [d.isoformat() for d in fact_dates(over_time)] == ["2025-12-01", "2026-09-08", "2026-09-20"]
    assert timeline_hint(over_time).startswith("內文與要點有 3 個日期")
    assert len(fact_dates({"date": "2026-09-08", "text": "09-08 停課，截至 2026-12-09 仍未復課"})) == 1   # the as-of date is not a step
    assert len(fact_dates({"date": "2026-09-08", "text": "09-08 至 09-20 停課，截至查核日（2026-12-09）仍未復課"})) == 1
    sides = {"date": "2026-09-08", "text": "校方 09-08 稱停課是預防，議員林文昊 09-09 質疑檢驗太慢，教育局回應會檢討。", "points": []}
    assert "各方說法" in timeline_hint(sides)
    assert timeline_hint({"date": "2026-09-08", "text": "校方 09-08 公告停課 3 天，預計 09-10 復課。"}) == ""     # 2 dates, one side
    assert timeline_hint(over_time | {"points": [STRUCT]}) == ""                                   # already a timeline
    assert timeline_hint({"date": "2026", "text": "預算 3.5 億元，1.2 萬人受影響。"}) == ""            # numbers are not dates
    # report dates, a second spelling of a date, and dates a cited document shows are not steps
    assert len(fact_dates({"date": "2025-04-10", "text": "據示範日報 2025-04-02、示範時報 2025-04-09 報導，燈節 2025-04-12 至 14 日舉行。"})) == 1
    assert len(fact_dates({"text": "據 Example Post 2019-05-14 報導、Example Daily 2019-05-20 報導，工廠 2018 年 3 月（Example Daily 寫 2018-03-08）出售。"})) == 1
    assert len(fact_dates({"text": "王示範稱沒接到通知；示範局 2025-09-20 回應，公文顯示 2025-09-03 發文、09-05 再次催辦。"})) == 1
    # an MM-DD date takes the year of the full date before it, not the fact's year
    assert [d.isoformat() for d in fact_dates({"date": "2025-11-02", "text": "2023-03-10 把 03-28 的行程傳出"})] == ["2023-03-10", "2023-03-28"]
    assert ("points", "寫法：適合寫成時間軸", timeline_hint(over_time)) in warn_fact(over_time)


def test_points_tool_adds_new_points_as_a_supplement(ledger):
    run, _ = ledger
    piece = {"date": "09-15", "role": "教育局", "actors": ["青松市教育局"], "text": "教育局公布檢驗報告", "side": "支持方",
             "src": ["https://news.example/9"]}
    done, refused, f = run([{"key": "k", "add": [piece], "add_evidence": ["https://news.example/9"], "why": "後續發展",
                                  "titles": {"https://news.example/9": "示範標題"}}])
    assert (done, refused) == (1, 0) and f["points"][-1]["text"] == "教育局公布檢驗報告" and "https://news.example/9" in f["evidence"]
    assert f["revisions"][-1]["note"] == "補充：新增要點（後續發展）"
    assert run([{"key": "k", "add": [piece]}])[:2] == (0, 1)                 # the same point twice
    assert run([{"key": "k", "add": []}])[:2] == (0, 1)


def test_a_hidden_tag_with_a_public_title_is_flagged():
    from twmemokit.fact_points import hidden_public_hints
    from twmemokit.facts_lint import warn_payload
    f = {"key": "k", "points": [
        {"date": "09-09", "role": "市議員", "tags": [{"label": "林文昊", "public": False}], "text": "議員林文昊質詢"},
        {"date": "09-10", "role": "家長", "tags": [{"label": "陳一般", "public": False}], "text": "家長陳一般說明"},
        {"date": "09-11", "role": "教育局", "tags": [{"label": "王小華", "public": False}], "text": "教育局長王小華回應"},
        {"date": "09-12", "role": "議員", "tags": [{"label": "林文昊", "public": True}], "text": "再質詢"}]}
    hints = dict(hidden_public_hints(f))
    assert set(hints) == {"林文昊", "王小華"} and "議員" in hints["林文昊"] and "局長" in hints["王小華"]   # 家長 is not a title
    assert ("k", "隱私：可能是公眾人物，公開版卻不顯示（people.yaml 補職稱）", f"林文昊：{hints['林文昊']}") in warn_payload({"facts": [f]})


def test_points_tool_notes_an_actor_the_public_page_will_hide(ledger, capsys):
    run, _ = ledger
    run([{"key": "k", "i": 0, "date": "09-08", "role": "家長", "actors": ["陳一般"], "text": "校方公告停課 3 天"}])
    assert "NOTE not public: 陳一般" in capsys.readouterr().out


def test_highlighted_phrases_need_a_disputed_line_and_must_be_in_the_text():
    from twmemokit.facts_lint import lint_report
    pt = {"date": "09-09", "role": "校方", "actors": [], "text": "校方稱 5 天後才接獲通報", "marks": ["5 天後", "09-11"]}
    rules = {rule for _, rule, _ in lint_fact({"text": "某事", "points": [pt]})}
    assert {"螢光標示沒有說法不一", "螢光標示不在要點裡"} <= rules
    rules = {rule for _, rule, _ in lint_fact({"text": "某事", "disputed": "通報日：校方寫 5 天後，教育局寫 09-11", "points": [pt | {"marks": ["5 天後"]}]})}
    assert not rules & {"螢光標示沒有說法不一", "螢光標示不在要點裡"}
    r = {"claims": [], "statements": [{"id": "s1", "text": "某事", "points": [pt | {"marks": ["5 天後"]}]}]}
    assert ("s1.points[0].marks", "螢光標示沒有說法不一", "5 天後") in lint_report(r)


def test_points_apply_sets_the_disputed_line(ledger):
    run, _ = ledger
    *_, f = run([{"key": "k", "disputed": "停課天數：校方寫 3 天，家長寫 5 天", "why": "兩方說法"}])
    assert f["disputed"] == "停課天數：校方寫 3 天，家長寫 5 天" and f["revisions"][-1]["note"].startswith("寫法：標示說法不一")
    assert run([{"key": "k", "disputed": "", "why": "x"}])[:2] == (0, 1)


def test_a_sampled_list_counts_items_written_as_roughly_n():
    from twmemokit.facts_data import sample_of
    r = {"summary": "無法確認：抽查 7 項；其餘約 49 項未查", "claims": []}
    assert sample_of(r, False) == {"checked": 7, "total": 56}


def test_duplicate_claims_from_a_repeated_run_are_refused_and_can_be_dropped():
    c = {"text": "甲說了乙", "verdict": "確實說過", "explanation": "據報導", "evidence": []}
    r = {"claims": [dict(c, text="原有"), c, dict(c)], "statements": [{"id": "s1", "claims": [0]}]}
    dropped, _, note, correction = one(r, {}, {"op": "drop_duplicate_claims", "why": "重複執行"}, "2026-12-06T10:00:00")
    assert dropped == [2] and [x["text"] for x in r["claims"]] == ["原有", "甲說了乙"] and not correction
    assert note.startswith("寫法：移除重複的主張")
    with pytest.raises(ValueError):
        one(r, {}, {"op": "add_claim", "text": "甲說了乙", "verdict": "確實說過", "explanation": "x", "why": "w"}, "now")


def test_panel_log_gives_each_fact_its_least_advanced_review_state(tmp_path):
    from twmemokit.tools import panel_log
    led = tmp_path / "panel.jsonl"
    panel_log.add(["R1", "R2"], "t", 1, "reviewing", led)
    panel_log.add(["R1"], "t", 2, "accepted", led)
    latest = panel_log.load(led)
    assert latest["R1"]["status"] == "accepted" and latest["R2"]["round"] == 1
    assert panel_log.fact_status(["R1"], latest)["label"] == "角色審查通過"
    assert panel_log.fact_status(["R1", "R2"], latest)["label"] == "角色審查中"
    assert panel_log.fact_status(["R1", "R9"], latest) == {"status": "", "label": "未經角色審查", "round": 2}
    assert panel_log.fact_status([], latest)["label"] == "未經角色審查"


def test_sync_verdict_sets_the_overall_verdict_to_the_summary_label():
    r = {"verdict_tag": "確實說過", "color": "green", "summary": "大致屬實：據報導…", "claims": []}
    before, after, note, correction = one(r, {}, {"op": "sync_verdict", "why": "總判定跟著摘要"}, "2026-12-06T10:00:00")
    assert (before, after, r["verdict_tag"]) == ("確實說過", "大致屬實", "大致屬實") and note.startswith("改判") and correction
    with pytest.raises(ValueError):
        one(r, {}, {"op": "sync_verdict", "why": "x"}, "now")


def test_a_new_source_needs_a_headline(ledger):
    import json
    run, tmp = ledger
    e = {"key": "k", "why": "補充", "add": [{"date": "2026-01-05", "role": "議會", "actors": [], "text": "示範市議會通過第三座橋的預算",
                                             "src": ["https://news.example/8"]}], "add_evidence": ["https://news.example/8"]}
    assert run([e])[:2] == (0, 1)
    assert run([{**e, "titles": {"https://news.example/8": "示範市第三座橋預算通過"}}])[:2] == (1, 0)
    assert json.loads((tmp / "source_meta.json").read_text(encoding="utf-8")) == {"https://news.example/8": "示範市第三座橋預算通過"}


def test_report_dialog_groups_claims_by_finding():
    src = (paths_static() / "facts.js").read_text(encoding="utf-8")
    cut = src[src.index("const CLAIM_GROUPS"):src.index("// how a 無法確認／證據不足 claim was checked")]
    verdicts = ["缺乏脈絡", "正確", "無法確認", "屬於意見", "大致屬實", "新判定"]
    out = json.loads(_node(cut + f"""
const cs = {json.dumps(verdicts)}.map((verdict) => ({{ verdict }}));
const li = (c) => `<li>${{c.verdict}}</li>`;
console.log(JSON.stringify([byFinding(cs).map(([l, g]) => [l, g.map((c) => c.verdict)]), claimGroups(cs, [0], li)]));"""))
    assert out[0] == [["有依據", ["正確", "大致屬實"]], ["需要更正或補充", ["缺乏脈絡"]], ["查不到或證據不足", ["無法確認"]],
                      ["評論或推測", ["屬於意見"]], ["其他", ["新判定"]]]
    own, rest = out[1].split("這則貼文的其他主張")
    assert "缺乏脈絡" in own and "正確" not in own and all(rest.count(f"<li>{v}</li>") == 1 for v in verdicts[1:])
    assert 'start="1"' in own and 'start="2"' in rest                      # one numbering through the report


def test_every_verdict_has_a_report_group():
    from twmemokit.factcheck import VERDICT_COLORS
    src = (paths_static() / "facts.js").read_text(encoding="utf-8")
    groups = src[src.index("const CLAIM_GROUPS"):src.index("function byFinding")]
    assert [v for v in VERDICT_COLORS if f'"{v}"' not in groups] == []


def paths_static():
    from pathlib import Path

    import twmemokit
    return Path(twmemokit.__file__).parent / "static" / "facts"
