import json
import time

import twmemokit.web as web_mod
from twmemokit.facts_data import facts_payload

URL = "https://www.cna.com.tw/x"


def report(rid, pid, eid, statements, verdict="部分錯誤"):
    return {"report_id": rid, "post_ids": [pid], "event_id": eid, "verdict_tag": verdict, "checked_by": "ai-draft",
            "posts": [{"post_id": pid, "url": f"https://www.threads.com/@a/post/{pid}", "author": "a", "posted_at": "2026-08-15"}],
            "claims": [{"text": "甲黨把 12 個機關的預算全部刪光", "verdict": "部分錯誤", "explanation": "刪的是特別費",
                        "evidence": [{"url": URL, "title": "特別費統刪", "publisher": "中央社", "tier": "B"}]}],
            "statements": statements,
            "perspectives": [{"who": "行政院", "stance": "官方", "says": "影響施政", "source": URL}]}


def setup(tmp_path, reports, canon=None, archived=None):
    fc, ev = tmp_path / "fc", tmp_path / "ev"
    fc.mkdir()
    ev.mkdir()
    for r in reports:
        (fc / f"{r['report_id']}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    (fc / "R9.json").write_text(json.dumps({"report_id": "R9", "post_ids": ["P9"], "verdict_tag": "屬於意見",
                                            "claims": []}, ensure_ascii=False), encoding="utf-8")   # opinion: no card
    (fc / "policies.json").write_text(json.dumps({"p1": {"name": "兩岸條例第 17 條", "status": "委員會", "history": [
        {"stage": "三讀", "date": "2026-08-14", "source": "https://www.cna.com.tw/y"},
        {"stage": "一讀", "date": "2024-03-08", "source": "媒體轉述"}]}}, ensure_ascii=False), encoding="utf-8")
    (ev / "法案.json").write_text(json.dumps({"events": [
        {"id": "法案-0001", "date": "2026-08-14", "title": "總預算", "post_ids": ["P1"]},
        {"id": "法案-0002", "date": "2026-09-01", "title": "六改四", "post_ids": ["P2"]}]}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "facts.json").write_text(json.dumps(canon or {}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "people.yaml").write_text(
        '- name: "何雅婷"\n  kind: 人物\n  affiliations:\n    - {party: "國民黨", role: "立委", from: "2024-02-01", to: null}\n- {name: 林志明, kind: 人物}\n',
        encoding="utf-8")
    return facts_payload(fc, ev, view_paths={"法案": "台灣/中央/立法院/法案"}, post_text=lambda pid: f"{pid} 的內文",
                         facts_file=tmp_path / "facts.json", people_path=tmp_path / "people.yaml",
                         archive_file=_archive(tmp_path, archived))


def _archive(tmp_path, archived):
    """the archive results file the payload reads (never the real timeline/archive one in tests)"""
    f = tmp_path / "wayback_results.json"
    f.write_text(json.dumps([{"url": u, "archive_url": a} for u, a in (archived or {}).items()]), encoding="utf-8")
    return f


def test_one_card_per_fact_with_every_mention(tmp_path):
    s1 = {"id": "s1", "key": "policy:p1", "text": "舊寫法 A", "type": "提案", "claims": [0],
          "differs": [{"post": "已通過", "fact": "只是提案"}], "evidence": []}
    s2 = {"id": "s1", "key": "policy:p1", "text": "舊寫法 B", "type": "提案", "claims": [0], "evidence": [URL]}
    s3 = {"id": "s2", "text": "12 個機關首長特別費全數刪除", "type": "預算刪凍", "actors": ["立法院"], "claims": [0],
          "evidence": [URL], "differs": [{"post": "預算", "fact": "特別費"}]}
    canon = {"policy:p1": {"text": "何雅婷等 17 人提案六改四", "points": ["2024 一讀", "2025 撤回"], "type": "提案", "actors": ["何雅婷"], "policy": "p1",
                           "status": "部分證實", "unverified": "一讀日期未取得原始紀錄", "evidence": []}}
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [s1, s3]), report("R2", "P2", "法案-0002", [s2])], canon)
    assert out["counts"]["facts"] == 2 and out["counts"]["mentions"] == 3
    f = next(x for x in out["facts"] if x["key"] == "policy:p1")
    assert f["text"] == "何雅婷等 17 人提案六改四" and f["status"] == "部分證實"     # canonical wording wins
    assert f["points"] == ["2024 一讀", "2025 撤回"]                              # umbrella fact: headline + sub-points
    assert f["parties"] == ["國民黨"] and f["regions"] == ["中央"]                 # party via people.yaml; region via path
    assert f["actor_parties"] == [{"name": "何雅婷", "party": "國民黨"}]
    assert [m["event_id"] for m in f["mentions"]] == ["法案-0002", "法案-0001"]    # newest mention first
    assert f["mentions"][1]["differs"] == [{"post": "已通過", "fact": "只是提案"}]
    assert [s["publisher"] for s in f["sources"]] == ["中央社"]                    # evidence merged across mentions
    assert [h["url"] for h in f["policy"]["history"]] == ["https://www.cna.com.tw/y", ""]
    m = f["mentions"][0]
    assert "text" not in m["posts"][0] and m["posts"][0]["verdict"] == "部分錯誤"   # no post text on the page
    assert m["posts"][0]["who"] == "@a" and "author" not in m["posts"][0]           # internal build names accounts
    assert m["perspectives"][0]["source"]["publisher"] == "中央社"
    assert m["report"]["claims"][0]["evidence"][0]["tier"] == "B"
    g = next(x for x in out["facts"] if x["key"] == "R1#s2")                         # unkeyed statement: own card
    assert g["text"] == "12 個機關首長特別費全數刪除" and g["mentions"][0]["paths"] == ["台灣/中央"]          # the region timeline (D27)


def test_a_statement_linked_by_key_only_does_not_blank_the_fact(tmp_path):
    link = {"id": "s9", "key": "R2#s1", "type": "行政作為", "claims": [0]}         # read first, no wording of its own
    own = {"id": "s1", "text": "市府 2026-11-21 通知延期調解", "type": "行政作為", "date": "2026-11-21",
           "claims": [0], "evidence": [URL]}
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [link]), report("R2", "P2", "法案-0002", [own])])
    f = next(x for x in out["facts"] if x["key"] == "R2#s1")
    assert f["text"] == "市府 2026-11-21 通知延期調解" and f["date"] == "2026-11-21"
    assert len(f["mentions"]) == 2


def test_facts_page_routes(monkeypatch, tmp_path):
    monkeypatch.setattr(web_mod, "facts_payload", lambda fc_dir, events_dir, **kw: {"facts": [], "probe": True})
    app = web_mod.create_app(history_path=tmp_path / "h.db", session_factory=lambda c: None)
    c = app.test_client()
    assert c.get("/facts").status_code in (301, 308)
    assert 'src="facts.js"' in c.get("/facts/").get_data(as_text=True)
    assert c.get("/facts/facts.css").status_code == 200
    assert c.get("/facts/data/facts.json").get_json()["probe"] is True


def test_claim_is_linked_to_the_post_it_came_from():
    from twmemokit.facts_data import claim_post
    a = {"url": "A", "text": "NCC 停擺，無人機沒有 NCC 證號就是黑機，審驗全停、外銷訂單歸零，判死刑"}
    b = {"url": "B", "text": "何建國當時兩黨的委員名單都有提，議會只通過一份名單"}
    assert claim_post("NCC 停擺，無人機沒有 NCC 證號就是黑機，審驗全停、外銷訂單歸零", [a, b])["url"] == "A"
    assert claim_post("何建國當時兩黨的委員名單都有提", [a, b])["url"] == "B"
    assert claim_post("完全無關的一句話", [a, b]) is None          # no clear match: not linked
    assert claim_post("任何主張", [a])["url"] == "A"                # single post: always that post


def test_a_claim_said_by_several_posts_reaches_each_of_them():
    from twmemokit.facts_data import claim_posts
    a = {"url": "A", "text": "NCC 停擺，無人機沒有證號就是黑機，外銷訂單歸零"}
    b = {"url": "B", "text": "轉傳：NCC 停擺害無人機沒有證號，外銷訂單歸零"}
    c = {"url": "C", "text": "何建國當時兩黨的委員名單都有提"}
    assert [p["url"] for p in claim_posts("NCC 停擺，無人機沒有 NCC 證號就是黑機，外銷訂單歸零", [a, b, c])] == ["A", "B"]
    assert claim_posts("完全無關的一句話", [a, b, c]) == []


def test_region_of_timeline_paths():
    from twmemokit.facts_data import region_of
    assert region_of("台灣/地方/台中") == "台中"
    assert region_of("台灣/地方/台北/行道樹") == "台北"
    assert region_of("台灣/地方/其他縣市/新竹市") == "新竹市"
    assert region_of("台灣/地方/其他縣市/多縣市或其他") == "其他縣市"
    assert region_of("台灣/中央/立法院/法案") == "中央"
    assert region_of("台灣/政黨與人物/國民黨") == "全國"
    assert region_of("兩岸/中配與移民") == "兩岸"
    assert region_of("資訊戰與網軍/境外網軍") == "兩岸"          # not a region (twmemokit/topics.py)
    assert region_of("資訊戰與網軍/國內網軍") == "全國"


def test_topic_of_paths_and_lanes():
    from twmemokit.facts_data import topic_of
    assert topic_of("台灣/地方/台北", "交通") == "交通"
    assert topic_of("台灣/地方/台北/行道樹", "砍樹爭議與數據") == "行道樹"     # sub-timeline name wins
    assert topic_of("台灣/地方/台北", "言論/其他") is None                    # generic lane dropped
    assert topic_of("台灣/地方/其他縣市/新北", "新北") is None                 # lane only repeats the place
    assert topic_of("台灣/中央/立法院/法案", "國防安全") == "國防安全"


def test_explicit_region_topics_win_over_event_lanes(tmp_path):
    s = {"id": "s1", "text": "某托育中心家長提告", "type": "事件", "claims": [0], "evidence": [URL],
         "region_topics": [["台北", "兒虐"]]}
    out = setup(tmp_path, [report("R7", "P1", "法案-0001", [s])])
    f = out["facts"][0]
    # the old name 兒虐 maps onto the fixed list (twmemokit/topics.py)
    assert f["regions"] == ["台北"] and f["region_topics"] == [["台北", "兒少與托育"]] and f["topics"] == ["兒少與托育"]


def test_media_accounts_keep_their_name_and_roundups_get_no_verdict(tmp_path):
    src = tmp_path / "sources.yaml"
    src.write_text("tiers:\n  - label: 公共\n    accounts: [example_news]\n", encoding="utf-8")
    from twmemokit.facts_data import public_accounts, sample_of
    assert public_accounts({"甲": {"threads": "@example_figure"}}, src) == {"example_news", "example_figure"}
    r = {"summary": "大致屬實（彙整，抽查 5 項）：……其餘 13 項未逐項查核。", "claims": [{}] * 5}
    assert sample_of(r, False) == {"checked": 5, "total": 18}
    assert sample_of({"summary": "部分錯誤：……", "claims": [{}]}, False) is None
    s = {"id": "s1", "text": "彙整裡的一件事", "type": "事件", "claims": [0], "evidence": [URL], "region_topics": [["中央", "x"]]}
    r1 = report("R5", "P1", "法案-0001", [s], verdict="大致屬實")
    r1["summary"] = "大致屬實（彙整，抽查）：一項屬實，其餘未查。"
    r1["posts"][0]["author"] = "example_news"
    fc = tmp_path / "fc"
    out = setup(tmp_path, [r1])
    from twmemokit.facts_data import facts_payload
    out = facts_payload(fc, tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"}, facts_file=tmp_path / "facts.json",
                        people_path=tmp_path / "people.yaml", sources_file=src, mode="public")
    post = out["facts"][0]["mentions"][0]["posts"][0]
    assert post["who"] == "@example_news" and post["verdict"] == "" and post["sample"] == {"checked": 1, "total": None}


def test_scrub_hides_personal_handles():
    from twmemokit.facts_data import scrub
    assert scrub("@example_person 為個人觀察；@example_news 報導", {"example_news"}) == "作者為個人觀察；@example_news 報導"


def test_unverifiable_claim_carries_its_search_trail(tmp_path):
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])
    r["claims"].append({"text": "刪了 48%", "verdict": "無法確認", "explanation": "", "evidence": [],
                        "search_summary": "查過：主計總處、中央社", "closest_finding": "通案刪 1.7%", "missing": "未找到 48% 的出處"})
    claims = setup(tmp_path, [r])["facts"][0]["mentions"][0]["report"]["claims"]
    assert claims[1]["search_summary"] == "查過：主計總處、中央社" and claims[1]["missing"] == "未找到 48% 的出處"
    assert claims[1]["closest_finding"] == "通案刪 1.7%"
    assert claims[0]["search_summary"] == "" and claims[0]["missing"] == ""      # verified claims: no trail


def test_unverified_claims_are_listed_apart_without_private_subjects(tmp_path):
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])
    r["claims"] += [{"text": "刪了 48%", "verdict": "無法確認", "search_summary": "查過：中央社", "missing": "未找到出處"},
                    {"text": "某人之子作弊", "verdict": "無法確認", "private_subject": True, "search_summary": "x", "missing": "y"}]
    no_facts = {"report_id": "R2", "post_ids": ["P2"], "event_id": "法案-0002", "verdict_tag": "證據不足",
                "posts": [{"post_id": "P2", "url": "https://www.threads.com/@b/post/P2", "author": "b", "posted_at": "2026-09-01"}],
                "claims": [{"text": "背後有人操作", "verdict": "證據不足", "search_summary": "未另行搜尋", "missing": "沒有證據"}]}
    out = setup(tmp_path, [r, no_facts])
    u = {x["claim"]: x for x in out["unverified"]}
    assert set(u) == {"刪了 48%", "背後有人操作"}                         # private subjects stay out; reports without facts count
    assert out["counts"]["unverified"] == 2 and out["counts"]["facts"] == 1
    assert u["背後有人操作"]["date"] == "2026-09-01" and u["背後有人操作"]["missing"] == "沒有證據"
    assert u["刪了 48%"]["key"] == "u:R1#1" and u["刪了 48%"]["post"]["who"] == "@a"



def test_public_hide_and_redact_lists(tmp_path):
    from twmemokit.facts_data import load_hide, load_redact, public_payload
    (tmp_path / "hide.txt").write_text("# comment\nK1   # 民調\nR9#s2  # 一般人\nR8#s1\n\n", encoding="utf-8")
    assert load_hide(tmp_path / "hide.txt") == {"K1", "R9#s2", "R8#s1"}      # keys contain #
    (tmp_path / "redact.txt").write_text("吳柏宏 | 咖啡店負責人 | 咖啡店負責人\n莊柏均 | 主嫌 |\n", encoding="utf-8")
    redact = load_redact(tmp_path / "redact.txt")
    mention = {"posts": [], "perspectives": [], "differs": [],
               "report": {"summary": "咖啡店負責人吳柏宏說…", "claims": [{"text": "莊柏均賣個資", "evidence": []}]}}
    facts = [{"key": "K1", "text": "民調", "mentions": []},
             {"key": "K2", "text": "對吳柏宏說", "actors": ["吳柏宏"], "mentions": [mention]}]
    out = public_payload(facts, set(), load_hide(tmp_path / "hide.txt"), redact)
    assert [f["text"] for f in out["facts"]] == ["對咖啡店負責人說"] and out["counts"]["facts"] == 1
    rep = out["facts"][0]["mentions"][0]["report"]
    assert rep["summary"] == "咖啡店負責人說…" and rep["claims"][0]["text"] == "主嫌賣個資"   # title not doubled
    assert out["facts"][0]["actors"] == ["咖啡店負責人"]


def test_redact_title_regex_may_contain_alternatives(tmp_path):
    from twmemokit.facts_data import load_redact
    (tmp_path / "r.txt").write_text("沈廷宇 | 趙子豪長子 | (?:趙子豪)?(?:之子|長子)\n", encoding="utf-8")
    (pat, repl), = load_redact(tmp_path / "r.txt")
    assert pat.sub(repl, "跟監趙子豪之子沈廷宇的住處") == "跟監趙子豪長子的住處"


def test_internal_payload_marks_facts_hidden_from_public(tmp_path):
    from twmemokit.facts_data import load_hide_reasons
    (tmp_path / "hide.txt").write_text("K1   # 民調：選罷法\nK2\n", encoding="utf-8")
    assert load_hide_reasons(tmp_path / "hide.txt") == {"K1": "民調：選罷法", "K2": ""}
    setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "key": "K1", "text": "民調", "type": "事件", "claims": [0], "evidence": [URL]}])])
    out = facts_payload(tmp_path / "fc", tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"}, facts_file=tmp_path / "facts.json",
                        people_path=tmp_path / "people.yaml", hide_file=tmp_path / "hide.txt")
    assert out["facts"][0]["public_hidden"] == "民調：選罷法"


def test_mentions_say_which_report_claims_a_fact_came_from(tmp_path):
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [1], "evidence": [URL]}])
    r["claims"].append({"text": "另一個主張", "verdict": "事件屬實", "evidence": [{"url": URL}]})
    m = setup(tmp_path, [r])["facts"][0]["mentions"][0]
    assert m["fact_claims"] == [1] and len(m["report"]["claims"]) == 2


def test_a_post_no_claim_matches_shows_its_own_said_line(tmp_path):
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])
    r["posts"].append({"post_id": "P2", "url": "https://www.threads.com/@b/post/P2", "author": "b", "posted_at": "2026-08-16"})
    r["post_ids"].append("P2")
    r["post_verdicts"] = {"P2": {"verdict_tag": "政策屬實", "note": "方向正確", "said": "比較表：修法前後補助條件"}}
    posts = {p["date"]: p["claims"] for p in setup(tmp_path, [r])["facts"][0]["mentions"][0]["posts"]}
    assert posts["2026-08-16"] == ["比較表：修法前後補助條件"]


def test_payload_carries_source_totals_for_the_stats_dialog(tmp_path):
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])])
    assert out["stats"] == {"posts": 2, "events": 2, "reports": 2, "from": "2026-08", "to": "2026-08"}   # R9 (opinion) counts



def test_archive_url_reaches_fact_sources_and_report_evidence(tmp_path):
    from twmemokit.facts_data import public_payload
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])
    r["claims"][0]["evidence"][0]["archive_url"] = "https://web.archive.org/web/2026/" + URL
    f = setup(tmp_path, [r])["facts"][0]
    assert f["sources"][0]["archive_url"].startswith("https://web.archive.org/")
    assert f["mentions"][0]["report"]["claims"][0]["evidence"][0]["archive_url"]
    pub = public_payload([f], set())["facts"][0]                      # whitelisted into the public build
    assert pub["sources"][0]["archive_url"] and pub["mentions"][0]["report"]["claims"][0]["evidence"][0]["archive_url"]


def test_internal_page_lists_who_checked_each_fact(tmp_path):
    s = {"id": "s1", "key": "k1", "text": "x", "type": "事件", "claims": [0], "evidence": [URL]}
    r1 = {**report("R1", "P1", "法案-0001", [s]), "model": "claude-code (claude-opus-5-5)", "checked_at": "2026-10-20T10:00:00",
          "revisions": [{"date": "2026-10-24T09:00:00", "change": "補主體欄位"},                    # field edit: not a re-check
                        {"date": "2026-10-25T09:00:00", "change": "補充交叉比對來源：公視"}],
          "reviews": [{"by": "Gemini 2.5 Flash", "date": "2026-10-26", "summary": "來源支持"},
                      {"by": "Gemini 3.8 Flash", "date": "2026-10-26", "key": "other-fact", "summary": "別則事實"}]}   # keyed: not this fact
    r2 = {**report("R2", "P2", "法案-0002", [s]), "model": "claude-sonnet-5", "checked_at": "2026-10-21T10:00:00"}
    canon = {"k1": {"text": "x", "type": "事件", "evidence": [],
                    "revisions": [{"date": "2026-10-25", "note": "改寫成時間軸並補充脈絡"}, {"date": "2026-10-25", "note": "地區調整"}]}}
    out = setup(tmp_path, [r1, r2], canon)
    rows = {(x["by"], x["kind"]): x for x in out["facts"][0]["reviews"]}
    assert set(rows) == {("Claude Opus 5.5", "初查"), ("Claude Sonnet 5", "初查"), ("Claude", "複查"), ("Gemini 2.5 Flash", "複查")}
    assert rows[("Claude", "複查")]["n"] == 2 and rows[("Claude", "複查")]["last"] == "2026-10-25"
    assert rows[("Gemini 2.5 Flash", "複查")]["notes"] == ["來源支持"]
    from twmemokit.facts_data import public_payload
    assert "reviews" not in public_payload(out["facts"], set())["facts"][0]     # never on the public page


def test_public_checks_hide_model_names_and_notes():
    from twmemokit.facts_data import public_checks
    c = public_checks([{"by": "Claude Opus 5.5", "kind": "初查", "last": "2026-10-24", "n": 1, "notes": ["x"]},
                       {"by": "Claude", "kind": "複查", "last": "2026-10-24", "n": 1, "notes": ["y"]},
                       {"by": "Gemini 2.5 Flash", "kind": "複查", "last": "2026-10-26", "n": 2, "notes": []}])
    assert c == {"rows": [{"kind": "初查", "by": "AI", "n": 1, "last": "2026-10-24"},
                          {"kind": "複查", "by": "AI", "n": 3, "last": "2026-10-26"}], "confirmed": False}


def test_payload_carries_generated_date(tmp_path):
    import re
    from twmemokit.facts_data import facts_payload
    out = setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", out["generated"])
    pub = facts_payload(tmp_path / "fc", tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"}, facts_file=tmp_path / "facts.json",
                        people_path=tmp_path / "people.yaml", mode="public")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", pub["generated"])


def test_facts_route_caches_until_the_data_changes(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(web_mod, "facts_payload", lambda fc_dir, events_dir, **kw: calls.append(kw.get("mode")) or {"facts": [], "n": len(calls)})
    sig = ["a"]
    monkeypatch.setattr(web_mod, "data_signature", lambda fc_dir, events_dir: sig[0])
    c = web_mod.create_app().test_client()
    assert c.get("/facts/data/facts.json").get_json()["n"] == 1
    assert c.get("/facts/data/facts.json").get_json()["n"] == 1          # cached
    sig[0] = "b"                                                          # a report changed:
    assert c.get("/facts/data/facts.json").get_json()["n"] == 1          # the old copy answers at once,
    for _ in range(100):                                                  # the new one is built behind it
        if c.get("/facts/data/facts.json").get_json()["n"] == 2:          # (wait until it is stored, not just started)
            break
        time.sleep(0.05)
    assert c.get("/facts/data/facts.json").get_json()["n"] == 2 and len(calls) == 2
    assert c.get("/facts/public/data/facts.json").get_json()["n"] == 3   # public is cached separately


def test_report_carries_last_revision_date(tmp_path):
    s = {"id": "s1", "text": "x", "type": "事件", "claims": [0], "evidence": [URL]}
    r = {**report("R1", "P1", "法案-0001", [s]), "checked_at": "2026-10-01T10:00:00",
         "revisions": [{"date": "2026-10-03T09:00:00", "change": "a"}, {"date": "2026-10-25T18:00:00", "change": "b"}]}
    out = setup(tmp_path, [r])
    assert out["facts"][0]["mentions"][0]["report"]["updated_at"] == "2026-10-25T18:00:00"
    from twmemokit.facts_data import public_payload
    assert public_payload(out["facts"], set())["facts"][0]["mentions"][0]["report"]["updated_at"] == "2026-10-25T18:00:00"


def test_public_mentions_carry_an_opaque_report_key(tmp_path):
    from twmemokit.facts_data import public_key, public_payload
    f = setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])])["facts"][0]
    m = public_payload([f], set())["facts"][0]["mentions"][0]
    assert m["rkey"] == public_key("r", "R1") and len(m["rkey"]) == 11 and "R1" not in json.dumps(m)



def test_d_tier_sources_do_not_count_toward_source_strength(tmp_path):
    D1, D2, C1 = "https://www.chinatimes.com/a", "https://www.epochtimes.com/b", "https://udn.com/news/c"

    def rep(rid, urls):
        r = report(rid, "P" + rid, "法案-0001", [{"id": "s1", "text": f"事實{rid}", "type": "事件", "claims": [0], "evidence": urls}])
        r["claims"][0]["evidence"] = [{"url": u, "title": "t", "publisher": "p"} for u in urls]
        return r
    facts = {f["text"]: f for f in setup(tmp_path, [rep("R1", [D1, D2]), rep("R2", [D1, C1])])["facts"]}
    assert facts["事實R1"]["needs_sources"] == "d_only"          # 只有 D 級參考來源
    assert facts["事實R2"]["needs_sources"] == "single"          # the D source doesn't count: one C source


def test_hide_list_accepts_internal_and_public_keys(tmp_path):
    from twmemokit.facts_data import public_key, public_payload
    f = setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}])])["facts"][0]
    assert public_payload([f], set(), hide={f["key"]})["facts"] == []
    assert public_payload([f], set(), hide={public_key("f", f["key"])})["facts"] == []     # what takedown.py writes


def test_changes_keep_corrections_and_leave_out_privacy_edits():
    from twmemokit.facts_data import _changes
    got = _changes([{"date": "2026-10-26T10:00:00", "change": "判定一致性複查：改判部分錯誤"},
                    {"date": "2026-10-26T11:00:00", "change": "判定一致性複查：改判部分錯誤"},
                    {"date": "2026-10-20", "change": "補上主張判定的依據來源"},
                    {"date": "2026-10-21", "change": "移除可回推私人身分的家屬職稱"},
                    {"date": "2026-10-22", "change": "隱私：拿掉被告姓名，更正為「一名男子」"},
                    {"date": "2026-10-23", "change": "文字潤飾"}])
    assert got == [{"date": "2026-10-20", "note": "補上主張判定的依據來源"},
                   {"date": "2026-10-26", "note": "判定一致性複查：改判部分錯誤"}]


def test_risk_reasons_mark_wrong_verdicts_crime_and_candidates():
    from twmemokit.facts_data import risk_reasons
    people = {"甲": {"kind": "人物", "affiliations": [{"role": "台北市長參選人（2026）"}]}, "乙": {"kind": "人物"}}
    rep = lambda v, t="x": {"report": {"claims": [{"verdict": v, "text": t, "explanation": ""}]}, "fact_claims": [0]}
    assert risk_reasons({"text": "a", "actors": [], "mentions": [rep("部分錯誤")]}, people) == ["判錯"]
    assert risk_reasons({"text": "乙涉貪污遭起訴", "actors": ["乙"], "mentions": [rep("事件屬實")]}, people) == ["人物＋刑案"]
    assert risk_reasons({"text": "a", "actors": ["甲"], "date": "2026-09", "mentions": [rep("正確")]}, people) == ["2026 候選人"]
    assert risk_reasons({"text": "a", "actors": ["乙"], "date": "2026-09", "mentions": [rep("正確")]}, people) == []


def test_unverified_claim_left_off_a_post_judged_otherwise(tmp_path):
    """「經理有歧視言行」(無法確認) beside a 大致屬實 post would read as covered by that verdict."""
    r = report("R1", "P1", "法案-0001", [{"id": "s1", "text": "防火區劃未完成", "type": "事件", "claims": [0], "evidence": [URL]}],
               verdict="大致屬實")
    r["claims"] = [{"text": "店家被要求改善消防設備", "verdict": "大致屬實", "explanation": "有報導", "evidence": [{"url": URL, "title": "t"}]},
                   {"text": "委外廠商經理有不當言行", "verdict": "無法確認", "search_summary": "查過：中央社", "missing": "沒有報導"}]
    out = setup(tmp_path, [r])
    fc = tmp_path / "fc"; (fc / "R1.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    from twmemokit.facts_data import facts_payload
    out = facts_payload(fc, tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"},
                        post_text=lambda pid: "店家被要求改善消防設備；委外廠商經理有不當言行",
                        facts_file=tmp_path / "facts.json", people_path=tmp_path / "people.yaml")
    m = next(f for f in out["facts"] if f["key"] == "R1#s1")["mentions"][0]
    assert m["posts"][0]["claims"] == ["店家被要求改善消防設備"]
    assert any(u["claim"] == "委外廠商經理有不當言行" for u in out["unverified"])


def test_corrections_leave_out_notes_that_could_identify_a_minor():
    from twmemokit.facts_data import _changes
    rev = [{"date": "2026-10-01", "change": "更正年齡為 15 歲"}, {"date": "2026-10-02", "change": "更正：某國中改為另一所國中"},
           {"date": "2026-10-03", "change": "判定由正確改為部分錯誤：金額更正"}, {"date": "2026-10-04", "change": "更正：補上 65 歲以上長者的條件"}]
    assert [c["date"] for c in _changes(rev)] == ["2026-10-03", "2026-10-04"]


def test_sensitivity_scores_crime_on_named_people_highest():
    from twmemokit.sensitivity import score
    named_crime = score(["某立委 2026-10 遭檢方起訴貪污"], named=True, candidate=False, campaign=False, tiers=["A"])
    assert named_crime["score"] == 5 and named_crime["cats"][0]["k"] == "judicial"
    topic = score(["立委撰文建議提供吸毒者乾淨針頭"], named=True, candidate=False, campaign=False)
    assert topic["score"] < 5                                           # a crime topic is not an accusation
    plain = score(["市府 2026-10 公布公車路線調整"], named=False, candidate=False, campaign=False)
    assert plain == {"score": 1, "cats": [], "plus": []}
    no_a = score(["一名男子遭起訴"], named=False, candidate=False, campaign=False, tiers=["C"])
    assert no_a["plus"] == ["司法案件沒有 A 級來源"] and no_a["score"] == 4


def test_sensitivity_stays_off_the_public_payload(tmp_path):
    from twmemokit.facts_data import public_payload
    fact = {"key": "k", "text": "t", "points": [], "type": "其他", "actors": [], "date": "", "place": "", "status": "已證實",
            "sources": [], "mentions": [], "regions": [], "region_topics": [], "topics": [], "parties": [], "actor_parties": [],
            "sens": {"score": 5, "cats": [], "plus": []}, "needs_sources": "none", "changes": [], "unverified": "", "disputed": "",
            "policy": None, "last": ""}
    out = public_payload([fact], set())
    assert "sens" not in json.dumps(out, ensure_ascii=False)


def test_a_complaint_filed_needs_no_official_source():
    from twmemokit.sensitivity import score
    filed = score(["自救會到地檢署提告"], named=False, candidate=False, campaign=False)
    assert "司法案件沒有 A 級來源" not in filed["plus"] and "needs_official" not in filed
    charged = score(["檢方起訴一名男子"], named=False, candidate=False, campaign=False)
    assert charged["needs_official"] and "司法案件沒有 A 級來源" in charged["plus"]


def test_official_record_is_known_by_its_source():
    from twmemokit.sensitivity import official_record
    assert official_record("https://www.tcc.moj.gov.tw/295804/295830/657577/1453260/post")   # prosecutors' release
    assert official_record("https://www.judicial.gov.tw/tw/cp-1888-1.html")                 # court release
    assert official_record("https://www.mjib.gov.tw/news/Details/1/1200")                    # 調查局 release
    assert not official_record("https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=A0030028")  # a law text
    assert not official_record("https://www.ey.gov.tw/Page/1")


def test_single_post_entry_without_verdict_keeps_report_verdict():
    from twmemokit.facts_data import _posts
    r = {"post_ids": ["P1"], "verdict_tag": "大致屬實", "summary": "大致屬實：x",
         "post_verdicts": {"P1": {"verdict_tag": None, "note": None, "said": "貼文說的話"}}}
    out = _posts(r, None, set(), None)
    assert out[0]["verdict"] == "大致屬實"


def test_statement_only_source_gets_its_archive_copy(tmp_path):
    extra = "https://www.pts.org.tw/extra"                 # cited by the statement, not by any claim's evidence
    s = {"id": "s1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL, extra]}
    f = setup(tmp_path, [report("R1", "P1", "法案-0001", [s])],
              archived={extra: "https://web.archive.org/web/2026/" + extra})["facts"][0]
    src = {x["url"]: x["archive_url"] for x in f["sources"]}
    assert src[extra] == "https://web.archive.org/web/2026/" + extra and src[URL] == ""


def test_judicial_no_ab_looks_at_the_whole_fact():
    from twmemokit.facts_data import _judicial_no_ab
    c = lambda *t: {"evidence": [{"url": "https://example.com", "tier": x} for x in t]}
    jud, other = c("C"), c("D")
    assert _judicial_no_ab([jud], [jud, other], ["C"])
    assert not _judicial_no_ab([jud], [jud, c("B")], ["C"])        # 中央社 on another claim of the same fact
    assert not _judicial_no_ab([jud], [jud], ["B"])                 # 中央社 among the fact's own sources
    assert not _judicial_no_ab([], [other], ["C"])


def test_hand_corrected_event_titles_reach_the_facts_page(tmp_path):
    """A `- title <event id>: …` line in 手動修正.md (the timeline's hand corrections) also renames the event
    on the facts page, which reads the events files directly."""
    from twmemokit.facts_data import corrected_titles
    events = {"v-0001": {"id": "v-0001", "title": "某議員回嗆市長"}, "v-0002": {"id": "v-0002", "title": "不動"}}
    (tmp_path / "手動修正.md").write_text("# x\n\n- title v-0001: 某議員回應市長質詢\n- title v-9999: 沒有這個事件\n",
                                          encoding="utf-8")
    out = corrected_titles(events, tmp_path)
    assert out["v-0001"]["title"] == "某議員回應市長質詢" and out["v-0002"]["title"] == "不動"
    assert events["v-0001"]["title"] == "某議員回嗆市長"          # the loaded events are not changed in place
    assert corrected_titles(events, tmp_path / "missing") == events


def test_human_checks_file_counts_people_per_fact_and_resets_on_rewrite(tmp_path):
    from twmemokit.facts_data import facts_payload, public_payload, text_sha
    s1 = {"id": "s1", "key": "k1", "text": "特別費全刪", "type": "預算刪凍", "claims": [0], "evidence": [URL]}
    s2 = {"id": "s2", "key": "k2", "text": "另一則事實", "type": "事件", "claims": [0], "evidence": [URL]}
    setup(tmp_path, [report("R1", "P1", "法案-0001", [s1, s2])])
    (tmp_path / "human_checks.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"key": "k1", "reviewer": "r-aaa", "date": "2026-12-01", "text_sha": text_sha("特別費全刪")},
        {"key": "k1", "reviewer": "r-bbb", "date": "2026-12-02", "text_sha": text_sha("特別費全刪")},
        {"key": "k1", "reviewer": "r-aaa", "date": "2026-12-03", "text_sha": text_sha("特別費全刪")},   # same person: once
        {"key": "k2", "reviewer": "r-ccc", "date": "2026-12-01", "text_sha": text_sha("改寫前的文字")},  # an older text
    ]), encoding="utf-8")
    out = facts_payload(tmp_path / "fc", tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"},
                        facts_file=tmp_path / "facts.json", people_path=tmp_path / "people.yaml",
                        archive_file=_archive(tmp_path, None))
    by = {f["key"]: f for f in out["facts"]}
    human = lambda f: [r for r in f["reviews"] if r["by"] == "人工"]
    assert human(by["k1"])[0]["people"] == 2 and human(by["k1"])[0]["who"] == ["r-aaa", "r-bbb"]
    assert human(by["k2"]) == []                                       # the fact was rewritten after the check
    pub = {f["text"]: f for f in public_payload(out["facts"], set())["facts"]}
    assert next(r for r in pub["特別費全刪"]["checks"]["rows"] if r["kind"] == "確認")["people"] == 2
    assert "reviewers" not in pub["特別費全刪"]                           # ids only in a review copy
    rev = {f["text"]: f for f in public_payload(out["facts"], set(), reviewers=True)["facts"]}
    assert rev["特別費全刪"]["reviewers"] == ["r-aaa", "r-bbb"] and rev["另一則事實"]["reviewers"] == []


def test_a_post_judged_correct_is_coloured_as_true(tmp_path):
    s = {"id": "s1", "text": "x", "type": "事件", "claims": [0], "evidence": [URL]}
    r = report("R1", "P1", "法案-0001", [s], verdict="正確")
    r["claims"][0]["verdict"] = "正確"
    m = setup(tmp_path, [r])["facts"][0]["mentions"][0]
    assert m["posts"][0]["color"] == "green"                     # not the grey 無法判定／意見 bucket
    assert m["report"]["color"] == "green" and m["report"]["claims"][0]["color"] == "green"


def test_a_withdrawn_human_confirmation_no_longer_counts():
    from twmemokit.facts_data import _reviews
    human = lambda r: [x for x in _reviews(r) if x["by"] == "人工"]   # noqa: E731
    conf = {"date": "2026-01-05T09:00:00", "change": "人工確認：整理者看過示範市新橋的事實與來源"}
    back = {"date": "2026-02-01T09:00:00", "change": "撤回人工確認：確認後又修改內容"}
    assert [x["date"] for x in human({"revisions": [conf]})] == ["2026-01-05"]
    assert human({"checked_by": "ai-draft", "revisions": [conf, back]}) == []          # withdrawn, and not a check itself
    again = {"date": "2026-03-01T09:00:00", "change": "人工確認"}
    assert [x["date"] for x in human({"checked_by": "human-confirmed", "revisions": [conf, back, again]})] == ["2026-03-01"]
    checks = [{"reviewer": "r-甲", "date": "2026-01-10"}, {"reviewer": "r-乙", "date": "2026-02-10"}]
    assert [x["who"] for x in human({"revisions": [conf, back], "human_checks": checks})] == ["r-乙"]   # r-甲 checked before the change


def test_sens_unconfirmed_lists_a_fact_whose_confirmation_was_withdrawn(tmp_path):
    from twmemokit.facts_data import _reviews, review_summary
    from twmemokit.tools.sens_unconfirmed import unconfirmed
    conf = {"date": "2026-01-05T09:00:00", "change": "人工確認"}
    back = {"date": "2026-02-01T09:00:00", "change": "撤回人工確認：確認後又修改內容"}
    fact = lambda revs: {"key": "k", "sens": {"score": 5}, "reviews": review_summary(_reviews({"revisions": revs}))}   # noqa: E731
    assert unconfirmed({"facts": [fact([conf])]}) == []
    assert [f["key"] for f in unconfirmed({"facts": [fact([conf, back])]})] == ["k"]


def test_perspectives_marked_own_only_when_they_are_about_the_fact(tmp_path):
    """各方說法 are written per report: a report with several facts puts one on a card only when that fact alone cites
    its source, or when the speaker is one of the fact's people."""
    def st(sid, url):
        return {"id": sid, "text": f"事實 {sid}", "claims": [0], "evidence": [url]}
    other = "https://www.cna.com.tw/other"

    def own(sub, reports):
        (tmp_path / sub).mkdir()
        out = setup(tmp_path / sub, reports)
        return {f["key"]: [p["own"] for m in f["mentions"] for p in m["perspectives"]] for f in out["facts"]}
    assert own("a", [report("R1", "P1", "法案-0001", [st("s1", URL), st("s2", other)])]) == {"R1#s1": [True], "R1#s2": [False]}
    # one roundup article behind both facts: nobody can tell whose words these are
    assert own("b", [report("R1", "P1", "法案-0001", [st("s1", URL), st("s2", URL)])]) == {"R1#s1": [False], "R1#s2": [False]}
    assert own("c", [report("R2", "P2", "法案-0002", [st("s1", other)])]) == {"R2#s1": [True]}      # the report's only fact
    # behind a shared article, the fact's own actor still speaks on its card
    mine, theirs = {**st("s1", URL), "actors": ["何雅婷"]}, st("s2", URL)
    r = report("R1", "P1", "法案-0001", [mine, theirs])
    r["perspectives"] = [{"who": "國民黨立委何雅婷（當事人）", "stance": "當事人", "says": "否認", "source": URL}, *r["perspectives"]]
    assert own("d", [r]) == {"R1#s1": [True, False], "R1#s2": [False, False]}
    # and goes with the fact that names the speaker first, not with one that names the speaker second
    second = {**st("s2", URL), "actors": ["林志明", "何雅婷"]}
    r["statements"] = [mine, second]
    assert own("e", [r]) == {"R1#s1": [True, False], "R1#s2": [False, False]}
    r["statements"] = [st("s1", URL), second]                    # no fact names the speaker first: the second one keeps it
    assert own("f", [r]) == {"R1#s1": [False, False], "R1#s2": [True, False]}
