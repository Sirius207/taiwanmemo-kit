import pytest

from twmemokit import facts_export
from twmemokit.facts_lint import lint, lint_payload, lint_report, placeholder, warnings


@pytest.mark.parametrize("text,rule", [
    ("林宅血案見國民黨分類已查報告。", "其他報告"),
    ("所舉案例另見各自報告。", "其他報告"),
    ("見先前", "其他報告"),
    ("與本系列已查的方淑貞案相符", "其他報告"),
    ("（本系列國民黨分類已查）", "其他報告"),
    ("同上，以提案表暗示消防預算已被刪", "其他貼文"),
    ("同前兩則的三項系統清單", "其他貼文"),
    ("同一份名單", "其他貼文"),
    ("詳見親中-0018", "內部編號"),
    ("與 0081 事件相同", "內部編號"),
    ("報告 g-0a1b2c3d4e5f#s2 已改", "內部編號"),
    ("持居留許可的陸配可領普發", "陸配"),
    ("第二則說飛天科技禁航區是和政府合作", "其他貼文"),
    ("與貼文 2 同一提案", "其他貼文"),
    ("影片未下載，無法核對", "影片用語"),
    ("部分 OCR 模糊", "內部用語"),
    ("搜尋次數用盡，未完成", "內部用語"),
    ("故列大致屬實、信心為中。", "內部用語"),
    ("2026-10-27 WebSearch 找來源（屬實類判定沒有附任何來源）：找到中央社", "內部用語"),
    ("（屬實類判定沒有附任何來源）", "內部用語"),
    ("延遲交貨三個月（中時）。", "D級當判定依據"),
    ("預算遭中央刪減逾 3,000 萬元（工商時報）；", "D級當判定依據"),
    ("數發部要求復權（大紀元）。", "D級當判定依據"),
    ("趙子豪妻子趙子豪妻子原任", "重複字句"),
    ("起訴以 主嫌為首的集團", "殘留空格"),
    ('原話為<cite index="20-1">「國共攜手抗戰」</cite>', "標記殘留"),
])
def test_rules_catch_references_readers_cannot_follow(text, rule):
    assert rule in lint(text)


@pytest.mark.parametrize("text", [
    "急診醫師也說都是急件（見本報告前述主張與三立）。",     # same report: shown as one unit
    "未另行搜尋；同一報告中有貼文含影片，本站未檢視",
    "大陸配偶繼承台灣遺產不受 200 萬元上限限制",                  # the statute's term
    "貼文引述「陸配也是台灣人」",                                   # the post's own words, quoted
    "1977 年中壢事件，2026-07 起訴",
    "同年事件對比",
    "如同前述，市府已回應",
    "貼文 2026-04 重提；貼文 10 人與名單不同",                     # 貼文 + a number, not an ordinal
    "貼文 1~2 公里偏高",                                              # a range, not 「貼文 1」
    "原貼文含影片，本站未檢視",
    "2026-10-27 網路搜尋「示範公園 樹木 生長不佳」：沒有找到",            # a reader-facing search trail
    "東森、聯合報、TVBS、中時、中天等媒體都有轉載",                 # a list of outlets, not a citation
    "衛廣法（中天條款）三讀",
    "唯一報導來自中時新聞網（D 級參考報導，不作為判定依據）。",
    "延遲交貨三個月（中時、自由時報）。",                            # corroborated by a non-D outlet
])
def test_rules_leave_self_contained_text_alone(text):
    assert lint(text) == []


def test_placeholder_notes():
    assert placeholder("見先前報告") and placeholder("同上") and placeholder("原貼文")
    assert placeholder("同上，入帳質疑屬提問")
    assert not placeholder("評論") and not placeholder("諷刺")
    assert not placeholder("2 人送醫、罰鍰 50 萬元均有報導")
    assert not placeholder("")


def test_lint_report_names_the_field():
    r = {"summary": "屬於意見：相關法規另見其他報告。",
         "claims": [{"text": "x", "verdict": "正確", "explanation": "林宅血案見國民黨分類已查報告"}],
         "statements": [{"id": "s1", "text": "陸配人數", "points": []}, {"id": "s2", "key": "canon", "text": "陸配"}],
         "post_verdicts": {"P1": {"note": "見先前報告"}, "P2": {"note": "評論"}}}
    got = {(f, rule) for f, rule, _ in lint_report(r)}
    assert got == {("summary", "其他報告"), ("claims[0].explanation", "其他報告"),
                   ("s1.text", "陸配"), ("post P1.note", "空的查核總結")}


def test_lint_payload_skips_headlines_and_urls():
    payload = {"facts": [{"key": "f1", "text": "ok", "sources": [{"title": "陸配新制上路", "url": "https://x/陸配"}],
                          "mentions": [{"posts": [{"note": "同上"}], "report": {"summary": "見其他報告"}}]}]}
    assert {(w, r) for w, r, _ in lint_payload(payload)} == {("f1.mentions.posts.note", "其他貼文"),
                                                            ("f1.mentions.report.summary", "其他報告")}


def test_export_stops_before_touching_the_old_copy(tmp_path, monkeypatch):
    out = tmp_path / "site"; out.mkdir(); (out / "keep.txt").write_text("old")
    monkeypatch.setattr(facts_export, "facts_payload",
                        lambda *a, **k: {"facts": [{"key": "f1", "text": "見先前報告", "mentions": []}]})
    with pytest.raises(facts_export.TextLintError, match="1 reader-facing"):
        facts_export.export(out)
    assert (out / "keep.txt").read_text() == "old"


def test_warnings_flag_privacy_patterns_for_a_person_to_judge():
    assert "隱私：姓氏加職級" in warnings("某分局林姓小隊長涉賭")
    assert "隱私：幼兒園名稱" in warnings("示範市小星星國際幼兒園爆出不當對待")
    assert "隱私：死亡細節" in warnings("遭人砍 30 刀致死")
    assert "該名無前文" in warnings("該名工程師二審認罪")
    assert "隱私：被害人關係" in warnings("某主管涉性騷擾女科長案")
    assert "隱私：被害人關係" in warnings("主管的外甥遭猥褻")
    assert warnings("某區一家私立幼兒園一名教師涉不當對待；家長對幼兒園提告") == []
    assert warnings("一名男子被捕，該名男子否認") == []


def test_report_checks_verdict_labels_explanations_and_ct_evidence():
    r = {"summary": "大致屬實但缺脈絡：某議員確曾說", "verdict_tag": "缺乏脈絡",
         "claims": [{"text": "x", "verdict": "誇大", "explanation": "y"},
                    {"text": "y", "verdict": "部分錯誤", "explanation": ""},
                    {"text": "z", "verdict": "正確", "explanation": "ok", "evidence": [{"url": "https://www.chinatimes.com/a", "title": "t"}]},
                    {"text": "w", "verdict": "正確", "explanation": "ok",
                     "evidence": [{"url": "https://www.chinatimes.com/a", "title": "t"}, {"url": "https://www.cna.com.tw/x", "title": "t"}]},
                    {"text": "v", "verdict": "無法確認", "explanation": "只有中時報導", "evidence": [{"url": "https://www.ctee.com.tw/a", "title": "t"}]},
                    {"text": "u", "verdict": "大致屬實", "explanation": "ok", "evidence": [{"url": "https://zh.wikipedia.org/x", "title": "t", "tier": "D"}]},
                    {"text": "t", "verdict": "正確", "explanation": "ok",
                     "evidence": [{"url": "https://deathmapbook.com/", "title": "t", "tier": "A", "role": "被查核對象"}]},
                    {"text": "中時把吳俊賢東區夜市寫成西區", "verdict": "正確", "explanation": "ok",
                     "evidence": [{"url": "https://www.chinatimes.com/b", "title": "t"}]},
                    {"text": "s", "verdict": "錯誤", "explanation": "多家媒體報導"},
                    {"text": "r", "verdict": "正確", "explanation": "抽查 4 項相符",
                     "evidence": [{"url": "https://www.cna.com.tw/y", "title": "t"}]}]}
    got = {(f, rule) for f, rule, _ in lint_report(r)}
    assert got == {("summary", "判定不一致"), ("claims[0].verdict", "判定不一致"),
                   ("claims[1].explanation", "說明空白"), ("claims[2].evidence", "D級當判定依據"),
                   ("claims[5].evidence", "D級當判定依據"), ("claims[8].evidence", "錯誤沒有來源"),
                   ("claims[9].verdict", "抽查判正確")}


def test_privacy_rules_are_shared_with_the_deploy_gate():
    from twmemokit.facts_lint import PRIVACY_RULES
    from twmemokit.tools import privacy_lint as pl
    assert pl.RULES is PRIVACY_RULES
    hits = {r for _, r, _ in pl.scan({"facts": [{"key": "f1", "text": "王姓學生在台 30 天"},
                                               {"key": "f2", "points": ["列舉墜樓案、公車火燒車"]},
                                               {"key": "f3", "text": "遭人砍 30 刀致死"},
                                               {"key": "f4", "text": "盤問店長姓名與職稱"}]})}
    assert hits == {"姓氏加未成年", "自殺方式", "死亡細節"}


def test_privacy_lint_blocks_a_sexual_offence_victims_age():
    from twmemokit.tools import privacy_lint as pl
    rule = "性犯罪被害人寫了年齡"

    def hit(fact):
        return rule in {r for _, r, _ in pl.scan({"facts": [{"key": "f1", **fact}]})}

    assert hit({"text": "示範市一名 7 歲男童疑遭性騷擾，警方調查中。"})
    assert hit({"text": "某補習班教師涉嫌性侵 9歲的男童"})
    assert hit({"points": [{"text": "一名十二歲少女遭性剝削"}]})
    assert hit({"claims": [{"explanation": "被害的 15 歲學生指控遭性騷擾"}]})
    assert hit({"text": "16 歲男子遭強制性交"})                            # a minor's age on 男子
    assert hit({"sources": [{"title": "8歲孫女遭猥褻 阿公被訴", "publisher": "某日報"}]})   # headlines count here
    assert not hit({"text": "一名 60 歲男子涉嫌猥褻，檢方偵辦。"})           # the accused adult, not the victim
    assert not hit({"text": "45 歲女子涉妨害性自主遭起訴"})
    assert not hit({"text": "一名四十五歲男子涉嫌性騷擾"})
    assert not hit({"text": "一名 7 歲男童走失。另有一起猥褻案在偵辦。"})  # different sentences
    assert not hit({"text": "一名女童疑遭猥褻"})


def test_reviewed_victim_age_hit_can_be_allowed(monkeypatch, capsys):
    from twmemokit.tools import privacy_lint as pl
    payload = {"facts": [{"key": "f1", "text": "一名 7 歲男童疑遭性騷擾"}]}
    monkeypatch.setattr(pl, "load_allow", lambda: set())
    assert pl.report(payload) == 1
    assert "性犯罪被害人寫了年齡 §9.1" in capsys.readouterr().out
    monkeypatch.setattr(pl, "load_allow", lambda: {("f1", "性犯罪被害人寫了年齡")})
    assert pl.report(payload) == 0


def test_poll_window_and_pattern_follow_election_law_53():
    import datetime as dt
    from twmemokit.facts_lint import POLL, poll_window
    assert poll_window(dt.date(2026, 10, 26)) == "off"
    assert poll_window(dt.date(2026, 11, 10)) == "warn"
    assert poll_window(dt.date(2026, 11, 18)) == poll_window(dt.date(2026, 11, 28)) == "block"
    assert poll_window(dt.date(2026, 11, 29)) == "off"
    assert POLL.search("TVBS 民調高志遠支持度 45%") and POLL.search("民調吳俊賢領先")
    assert not POLL.search("疫苗到貨率僅 4.43%、進度落後")


def test_disputed_figures_need_the_label_but_small_date_gaps_do_not():
    from twmemokit.facts_lint import lint_fact
    rules = lambda f: {r for _, r, _ in lint_fact(f)}
    assert "說法不一未標示" in rules({"text": "造成 7 或 8 人受傷（報導不一）"})
    assert "說法不一未標示" in rules({"text": "排名第 74 名（另有報導寫第 71 名）"})
    assert "說法不一未標示" not in rules({"text": "造成 7 或 8 人受傷", "disputed": "受傷人數報導寫 7 人或 8 人。"})
    assert "說法不一未標示" not in rules({"text": "檢警 2026-10-14 或 15 日（報導不一）搜索"})
    assert "說法不一未標示" not in rules({"text": "得年 28 或 29 歲（記載不一）"})


def test_style_notes_flag_long_sentences_stacked_semicolons_and_vague_words():
    from twmemokit.facts_lint import style_notes
    assert "文字：長句" in style_notes("甲" * 95 + "。")
    assert "文字：多重分號" in style_notes("一；二；三。")
    assert "文字：模糊用詞" in style_notes("每則事實都盡量附上來源。")
    assert style_notes("短句。另一句。") == []
    assert style_notes("「" + "引" * 120 + "」。") == []          # quoted wording is not ours to split


def test_one_side_figure_is_flagged_for_review():
    from twmemokit.facts_lint import one_side_claim
    c = {"verdict": "正確", "text": "高志遠某委員會出席率 20%", "explanation": "議員賴建國質詢指出只出席 4 次",
         "evidence": [{"url": "https://news.ltn.com.tw/a", "tier": "C"}]}
    assert one_side_claim(c)
    assert not one_side_claim({**c, "verdict": "無法確認"})
    assert not one_side_claim({**c, "text": "賴建國指高志遠出席率 20%"})                      # the post says who said it
    assert not one_side_claim({**c, "evidence": c["evidence"] + [{"url": "https://www.ey.gov.tw/x", "tier": "A"}]})


def test_own_text_loaded_words_and_verdict_contradictions():
    from twmemokit.facts_lint import lint_report, loaded_sentence
    assert loaded_sentence("卸責人力不足屬實")
    assert not loaded_sentence("民進黨團批卸責。")                     # attributed
    assert not loaded_sentence("她提告的對象是她認為抹黑的言論")
    r = {"summary": "大致屬實：x", "verdict_tag": "大致屬實", "claims": [{"text": "x", "verdict": "證據不足", "explanation": "y"}]}
    assert ("verdict_tag", "判定不一致") in {(f, rule) for f, rule, _ in lint_report(r)}


def test_sources_need_a_headline():
    from twmemokit.facts_lint import lint_report, lint_payload
    r = {"summary": "事件屬實：x", "verdict_tag": "事件屬實",
         "claims": [{"text": "x", "verdict": "事件屬實", "explanation": "y", "evidence": [{"url": "https://www.cna.com.tw/a", "title": ""}]}]}
    assert ("claims[0].evidence", "來源沒有標題") in {(f, rule) for f, rule, _ in lint_report(r)}
    payload = {"facts": [{"key": "f1", "text": "ok", "sources": [{"url": "https://x/a", "title": "https://x/a"}], "mentions": []}]}
    assert ("f1", "來源沒有標題") in {(w, rule) for w, rule, _ in lint_payload(payload)}


def test_accusation_in_the_line_beside_a_true_verdict():
    from twmemokit.facts_lint import attack_beside_true
    m = {"posts": [{"post_id": "a", "verdict": "大致屬實", "claims": ["市府知情半年未處理，責任推給中央"]},
                   {"post_id": "b", "verdict": "事件屬實", "claims": ["某立委嘆「這樣下去有什麼意義」", "民視報導吳俊賢遭抹黑"]},
                   {"post_id": "c", "verdict": "部分錯誤", "claims": ["甲黨刻意缺席"]}]}
    assert [(p["post_id"], t) for p, t in attack_beside_true(m)] == [("a", "市府知情半年未處理，責任推給中央")]
    payload = {"facts": [{"key": "f1", "text": "ok", "mentions": [m]}]}
    assert ("f1", "網傳列攻擊用語") in {(w, rule) for w, rule, _ in lint_payload(payload)}


def test_accusation_exemptions_and_wider_checks():
    from twmemokit.facts_lint import attack_beside_true, title_issue, warn_report
    m = {"report": {"claims": [{"text": "甲黨刻意缺席，讓臨時會流會", "attack_checked": "甲黨團自己說不支持開臨時會", "evidence": [{"url": "https://news.ltn.com.tw/x", "tier": "C"}]}]},
         "posts": [{"post_id": "a", "verdict": "大致屬實", "claims": ["甲黨刻意缺席，讓臨時會流會"]},
                   {"post_id": "b", "verdict": "事件屬實", "claims": ["一名黨代表偽造罷免連署，法院判刑"]},
                   {"post_id": "c", "verdict": "事件屬實", "claims": ["用總統聲紋偽造影片"]}]}
    assert [p["post_id"] for p, _ in attack_beside_true(m)] == ["c"]          # checked claim and staged crime word pass
    assert title_issue("某車站啟用日廁所遭惡意堵塞") and not title_issue("吳俊賢聲明指《示範週刊》引述斷章取義")
    r = {"summary": "大致屬實：某基金會遭詐 3 億屬實", "claims": [{"text": "x", "explanation": "某地檢署起訴 5 人，尚未判決"}]}
    got = {(f, w) for f, w, _ in warn_report(r)}
    assert ("summary", "用語：罪名沒寫案件階段") in got and ("claims[0].explanation", "用語：罪名沒寫案件階段") not in got


def test_title_crime_words_and_page_warnings():
    from twmemokit.facts_lint import title_issue, warn_payload
    assert title_issue("某局職員當共諜3年") and not title_issue("網傳某局職員當共諜 3 年")
    assert not title_issue("某里長參選人涉餐券賄選，檢方約談") and not title_issue("貪污治罪條例 5 萬元以下可免刑修正案初審通過")
    assert title_issue("某公司澄清煽動長輩的AI假影片") and not title_issue("澄清湖步道整修爭議與市府說明")
    m1 = {"report_id": "r1", "report": {"claims": [{"text": "x", "verdict": "正確", "evidence": [{"tier": "C"}]}]},
          "posts": [{"post_id": "p", "verdict": "大致屬實", "claims": ["x"]}, {"post_id": "q", "verdict": "事件屬實", "claims": []}]}
    m2 = {"report_id": "r2", "report": {"claims": []}, "posts": [{"post_id": "p", "verdict": "無法確認", "claims": ["y"]}]}
    got = {w for _, w, _ in warn_payload({"facts": [{"key": "k", "mentions": [m1, m2]}]})}
    assert got == {"判定：正確沒有 A／B 級來源", "貼文稱列空白", "同一則貼文判定不一致"}


def test_several_posts_keep_the_core_verdict():
    from twmemokit.facts_lint import lint_report
    claims = [{"text": "a", "verdict": "事件屬實", "explanation": "e"}, {"text": "b", "verdict": "部分錯誤", "explanation": "e"}]
    one = {"summary": "事件屬實：x", "verdict_tag": "事件屬實", "claims": claims, "post_verdicts": {"p": {}}}
    two = {**one, "post_verdicts": {"p": {}, "q": {}}}
    assert ("verdict_tag", "判定不一致") in {(f, w) for f, w, _ in lint_report(one)}
    assert ("verdict_tag", "判定不一致") not in {(f, w) for f, w, _ in lint_report(two)}


def test_same_substance_judged_alike_and_suicide_titles():
    from twmemokit.facts_lint import warn_payload
    m1 = {"report_id": "r1", "report": {"claims": [{"text": "修法刪掉中低收入長者醫療補助", "verdict": "事件屬實",
                                                    "evidence": [{"tier": "B", "title": "某學生輕生案"}]}]}, "posts": []}
    m2 = {"report_id": "r2", "report": {"claims": [{"text": "修法刪掉中低收入長者的醫療補助", "verdict": "缺乏脈絡", "evidence": []}]}, "posts": []}
    got = {w for _, w, _ in warn_payload({"facts": [{"key": "k", "mentions": [m1, m2]}]})}
    assert {"同一件事判定不一致", "隱私：來源標題有自殺字眼"} <= got


def test_tone_verbs_beside_a_true_verdict():
    from twmemokit.facts_lint import attack_beside_true
    m = {"posts": [{"post_id": "a", "verdict": "確實說過", "claims": ["羅正雄逼問部長，酸法務部，正告選前辦案要適可而止"]},
                   {"post_id": "b", "verdict": "事件屬實", "claims": ["午餐水梨變酸發黑"]},
                   {"post_id": "c", "verdict": "大致屬實", "claims": ["一堆國民黨人護航宋志明選議員"]}]}
    assert [p["post_id"] for p, _ in attack_beside_true(m)] == ["a", "c"]


def test_judicial_firm_verdict_needs_an_a_tier_record():
    from twmemokit.facts_lint import judicial_without_a, warn_report
    news = {"url": "https://news.ltn.com.tw/news/politics/breakingnews/1", "tier": "C"}
    court = {"url": "https://judgment.judicial.gov.tw/FJUD/data.aspx?id=1", "tier": "A"}
    c = {"text": "某縣長貪污案一審判刑 8 年", "verdict": "正確", "evidence": [news]}
    assert judicial_without_a(c)
    assert not judicial_without_a({**c, "evidence": [news, court]})
    assert not judicial_without_a({**c, "verdict": "證據不足"})                 # not a firm verdict
    assert not judicial_without_a({**c, "text": "衛福部不排除提告"})               # a threat to sue is not a case step
    assert ("claims[0].verdict", "判定：司法沒有 A 級來源", c["text"]) in warn_report({"claims": [c]})


def test_media_only_fact_says_whose_report():
    from twmemokit.facts_lint import media_only_unattributed
    f = {"text": "某市長 2026-10 出席活動", "needs_sources": "c_only"}
    assert media_only_unattributed(f)
    assert not media_only_unattributed({**f, "text": "據聯合報報導，某市長 2026-10 出席活動"})
    assert not media_only_unattributed({**f, "needs_sources": ""})


def test_steps_without_public_documents_need_b_or_two_outlets():
    from twmemokit.facts_lint import judicial_detail_thin, judicial_without_a, tazi_without_stage
    udn = {"url": "https://udn.com/news/story/1", "publisher": "聯合報", "tier": "C"}
    ltn = {"url": "https://news.ltn.com.tw/news/1", "publisher": "自由時報", "tier": "C"}
    bail = {"text": "立委 200 萬元交保", "verdict": "正確", "evidence": [udn]}
    assert not judicial_without_a(bail)                         # no official document to find
    assert judicial_detail_thin(bail)                           # but one outlet is not enough
    assert not judicial_detail_thin({**bail, "evidence": [udn, ltn]})
    court = {"text": "被告當庭認罪", "verdict": "事件屬實", "evidence": [udn], "no_official_record": "開庭紀錄不公開"}
    assert judicial_detail_thin(court) and not judicial_without_a(court)
    assert tazi_without_stage({"text": "北檢以他字案調查某部長"})
    assert not tazi_without_stage({"text": "北檢以他字案調查某部長，屬調查階段"})


def test_explanation_names_its_source():
    from twmemokit.facts_lint import unsourced_explanation
    cna = {"url": "https://www.cna.com.tw/news/1", "publisher": "中央社", "tier": "B"}
    c = {"verdict": "事件屬實", "explanation": "報導指 R9 為中線以東的限航區。", "evidence": [cna]}
    assert unsourced_explanation(c)
    assert not unsourced_explanation({**c, "explanation": "據中央社報導，R9 為中線以東的限航區。"})
    assert not unsourced_explanation({**c, "verdict": "屬於意見"})


def test_many_outlets_needs_two():
    from twmemokit.facts_lint import many_outlets_thin
    ltn = {"url": "https://news.ltn.com.tw/1", "publisher": "自由時報", "tier": "C"}
    wiki = {"url": "https://zh.wikipedia.org/wiki/x", "publisher": "維基百科", "tier": "D"}
    udn = {"url": "https://udn.com/news/1", "publisher": "聯合報", "tier": "C"}
    c = {"verdict": "事件屬實", "explanation": "據自由時報等多方報導，他是山東人。", "evidence": [ltn, wiki]}
    assert many_outlets_thin(c)
    assert not many_outlets_thin({**c, "evidence": [ltn, udn]})
    assert not many_outlets_thin({**c, "explanation": "40多家店未完成防火區劃。"})


def test_style_punctuation_and_restated_verdict():
    from twmemokit.facts_lint import lint, style_notes
    assert "文字：半形標點" in style_notes("立法院三讀,行政院不副署。")
    assert "文字：半形標點" not in style_notes("累計逾 1,800 億元，17:58 撲滅。")
    assert "文字：『』當外層引號" in style_notes("貼文稱『無上限』。")
    assert "文字：『』當外層引號" not in style_notes("他說「我說過『不會』」。")
    assert "文字：重述判定" in style_notes("無法證實人數，故判定為證據不足。")
    assert "其他報告" in lint("與本次台北查核已證實的報導一致。")
    assert "其他報告" not in lint("本次未查核其提案內容。")


def test_post_judging_words_quoted():
    from twmemokit.facts_lint import unquoted_judging
    assert unquoted_judging("工業用油冒充食用油，黑心業者遭求重刑") == "黑心"
    assert unquoted_judging("工業用油冒充食用油，「黑心」業者遭求重刑") == ""
    assert unquoted_judging("何建國反駁是造謠") == ""            # a named speaker says it
    assert unquoted_judging("後山垃圾山") == ""


def test_claim_from_someone_elses_comment():
    from twmemokit.facts_lint import from_others_comment
    ocr = ("示範環保聯盟的貼文中對 Alex Lin 留言的回覆\nAlex Lin\n這週末的活動還有名額嗎\n4小時\n讚\n回覆\n11\n作者\n"
           "示範環保聯盟\nAlex Lim：\n真可惜，某議員改建公園沒有先辦公聽會欸，\n你知道嗎？\n4小時\n讚\n回覆")
    assert from_others_comment("某議員改建公園沒有先辦公聽會", "居民還在等通知", ocr, "example_poster")
    assert not from_others_comment("截圖中示範環保聯盟的留言稱「某議員改建公園沒有先辦公聽會」", "居民還在等通知", ocr, "example_poster")
    assert not from_others_comment("某議員改建公園沒有先辦公聽會", "某議員改建公園沒有先辦公聽會", ocr, "example_poster")   # the poster says it


def test_media_only_fact_names_its_source():
    from twmemokit.facts_lint import media_only_unattributed
    f = {"needs_sources": "single", "text": "示範市 2025 年廢床墊 2 萬張。"}
    assert media_only_unattributed(f)
    assert not media_only_unattributed({**f, "text": "據自由時報報導，示範市 2025 年廢床墊 2 萬張。"})
    assert not media_only_unattributed({**f, "text": "依示範基金會資料，示範市 2025 年廢床墊 2 萬張。"})


def test_fact_opening_with_the_outlet_counts():
    from twmemokit.facts_lint import media_only_unattributed
    assert not media_only_unattributed({"needs_sources": "single", "text": "聯合報 2026-09-17 報導，北京舉行座談會。"})
    assert media_only_unattributed({"needs_sources": "single", "text": "北京 2026-09-17 舉行座談會。"})


def test_explanation_names_only_attached_outlets():
    from twmemokit.facts_lint import unattached_outlets
    ltn = {"url": "https://news.ltn.com.tw/1", "publisher": "自由時報", "tier": "C"}
    udn = {"url": "https://udn.com/news/1", "publisher": "聯合新聞網", "tier": "C"}
    c = {"explanation": "起訴 17 人（ETtoday、自由時報、民視）。", "evidence": [ltn]}
    assert unattached_outlets(c) == ["ETtoday", "民視"]
    assert unattached_outlets({"explanation": "據聯合報報導屬實。", "evidence": [udn]}) == []      # same paper's site
    assert unattached_outlets({"explanation": "路透報導，新頭殼轉載。", "evidence": [ltn]}) == ["新頭殼"]
    assert unattached_outlets({"explanation": "搜尋中央社、公視均找不到。", "evidence": [ltn]}) == []
    for not_cited in ("本次未查到中央社、公視報導這件事。", "貼文附的公視新聞截圖寫著標語。", "只有中時報導（D 級，不作為判定依據）。",
                      "辯論由 TVBS、三立合辦。", "據自由時報報導，路透引述官員說法。", "當天下午他出面說明報導內容。"):
        assert unattached_outlets({"explanation": not_cited, "evidence": [ltn]}) == [], not_cited


def test_restated_verdict_and_outlet_as_topic():
    from twmemokit.facts_lint import style_notes, unattached_outlets
    assert "文字：重述判定" in style_notes("方向屬實，故列大致屬實。")
    assert unattached_outlets({"explanation": "刪公視預算屬實。", "evidence": []}) == []


def test_multi_post_report_needs_a_verdict_per_post():
    from twmemokit.facts_lint import warn_report
    r = {"summary": "大致屬實：x", "claims": [], "post_ids": ["A", "B"], "post_verdicts": {"A": {"verdict_tag": "大致屬實"}}}
    assert [w for _, w, _ in warn_report(r) if w.startswith("貼文沒有判定")] == ["貼文沒有判定（多則貼文要各自判）"]
    assert not [w for _, w, _ in warn_report({**r, "summary": "大致屬實（彙整，抽查 3 項）：x"}) if w.startswith("貼文沒有判定")]


def test_opinion_label_before_report_is_not_a_cross_reference():
    from twmemokit.facts_lint import RULES as INTERNAL_REFS
    note = "改判：貼文 （無） → 屬於意見（多則貼文的報告，每則貼文各自判）"
    assert not any(rx.search(note) for _, rx in INTERNAL_REFS)
    assert any(rx.search("見上一則報告") for _, rx in INTERNAL_REFS)


def test_high_school_is_not_china_times():
    from twmemokit.facts_lint import unattached_outlets
    c = {"explanation": "據自由時報報導，他說高中時就開始參與社團。", "evidence": [{"publisher": "自由時報", "url": "https://news.ltn.com.tw/x"}]}
    assert unattached_outlets(c) == []
    assert unattached_outlets({"explanation": "據中時報導，屬實。", "evidence": []}) == ["中時"]


def test_true_verdict_needs_a_source_and_not_found_needs_a_search():
    from twmemokit.facts_lint import true_without_source, not_found_unsearched
    assert true_without_source({"verdict": "事件屬實", "explanation": "依截圖公告。", "evidence": []})
    assert not true_without_source({"verdict": "大致屬實", "explanation": "彙整型貼文，本站抽查 3 項。", "evidence": []})
    assert not true_without_source({"verdict": "無法確認", "explanation": "依截圖。", "evidence": []})
    assert not_found_unsearched({"explanation": "未找到報導。", "search_summary": "未另行搜尋"})
    assert not not_found_unsearched({"explanation": "未找到報導。", "search_summary": "2026-10-27 WebSearch：x"})


def test_round5_reminders():
    from twmemokit.facts_lint import template_explanation, empty_explanation, WIKI_AS_SOURCE, warnings
    assert template_explanation({"explanation": "貼文所說的事件與中央社、ETtoday的報導或資料一致。"})
    assert template_explanation({"explanation": "依截圖。"})
    assert not template_explanation({"explanation": "據中央社報導，市府 2026-07-03 罰 40 萬元。"})
    assert empty_explanation({"verdict": "無法確認", "explanation": ""})
    assert not empty_explanation({"verdict": "屬於意見", "explanation": ""})
    assert WIKI_AS_SOURCE.search("1970 年病逝（維基百科、國家人權記憶庫）。")
    assert not WIKI_AS_SOURCE.search("維基百科是 D 級，不當證據")
    assert "隱私：性犯罪被害人身分" in warnings("杜明遠 2010 年性侵外籍員工")
    assert "隱私：性犯罪被害人身分" not in warnings("杜明遠 2010 年犯強制性交罪")


def test_cofacts_is_never_a_source():
    from twmemokit.facts_lint import lint_report
    r = {"claims": [{"text": "x", "verdict": "正確", "explanation": "y",
                     "evidence": [{"url": "https://cofacts.tw/article/abc", "title": "t"}]}]}
    assert any(w == "Cofacts 不當來源" for _f, w, _t in lint_report(r))


def test_an_unchecked_list_written_as_a_claim_is_a_reminder():
    from twmemokit.facts_lint import warn_report
    r = {"summary": "大致屬實：…", "claims": [{"text": "未查證項目：遊行人數、攤位數", "verdict": "無法確認", "explanation": "未查"},
                                         {"text": "青松市 2026 年辦了遊行", "verdict": "正確", "explanation": "x"}]}
    hits = [(f, w) for f, w, _ in warn_report(r) if w == "寫法：未查證項目寫成主張"]
    assert hits == [("claims[0].text", "寫法：未查證項目寫成主張")]
    assert all(w != "寫法：未查證項目寫成主張" for _, w, _ in lint_report(r))   # a reminder (many old reports), not a block


def test_accusation_needs_the_accused_sides_response():
    from twmemokit.facts_lint import accused_no_response, warn_fact, warn_report
    f = {"type": "事件", "actors": ["王示範"], "text": "示範市議員王示範被控以人頭詐領助理費，示範地檢署 2026-05 起訴。"}
    assert accused_no_response(f) == "被控"
    assert ("text", "寫法：指控沒寫被指控方的回應（被控）", f["text"]) in warn_fact(f)
    # the response, in the same line or as a point; or the search written down
    assert accused_no_response({**f, "text": f["text"] + "王示範否認犯行。"}) == ""
    assert accused_no_response({**f, "text": f["text"] + "王示範稱是政治追殺。"}) == ""
    assert accused_no_response({**f, "text": f["text"] + "截至查核日（2026-06-01）查無王示範回應。"}) == ""
    assert accused_no_response({**f, "points": [{"text": "王示範稱會配合調查", "side": "支持方"}]}) == ""
    assert accused_no_response({**f, "points": ["當事人回應：王示範稱帳目清楚。"]}) == ""
    # 「稱」 before the accusation is the accuser speaking, not the answer
    g = {"type": "言論", "actors": ["李範例"], "text": "立委李範例稱示範市政府隱匿疫情數字。"}
    assert accused_no_response(g) == "隱匿"
    assert accused_no_response({**g, "text": g["text"] + "示範市政府表示數字每日公布。"}) == ""
    # left alone: a final judgment, an acquittal, a statute, an unnamed suspect, an opinion word, a regime's charge
    assert accused_no_response({**f, "type": "司法", "text": "王示範詐領助理費案 2026-03 定讞，判刑 7 年。"}) == ""
    assert accused_no_response({**f, "type": "司法", "text": "王示範被控詐領助理費，二審改判無罪。"}) == ""
    assert accused_no_response({"type": "法規", "actors": [], "text": "偽造連署者處五年以下有期徒刑。"}) == ""
    assert accused_no_response({"type": "司法", "actors": ["示範地檢署"], "text": "示範地檢署起訴一名 30 歲陳姓男子。"}) == ""
    assert accused_no_response({**g, "text": "立委李範例質疑示範市政府的防疫做法。"}) == ""
    assert accused_no_response({**f, "text": "王示範 1979 年依懲治叛亂條例被起訴。"}) == ""
    assert accused_no_response({**f, "text": "王示範被控詐領助理費（見《貪污治罪條例》）。", "region_topics": [["國際", "美國"]]}) == ""
    assert accused_no_response({**g, "text": "示範協會呼籲保障職場性騷擾被害人。"}) == ""            # a topic, not a charge
    assert accused_no_response({**g, "text": "王示範稱是誤會；立委李範例批違法。", "actors": ["王示範", "李範例"]}) == ""   # answered first
    assert accused_no_response({"type": "司法", "actors": ["示範地檢署"], "text": "示範地檢署起訴市議員王示範。"}) == "起訴"
    assert accused_no_response({"type": "司法", "actors": ["示範地檢署"], "text": "一名男子涉嫌偷拍市議員王示範。"}) == ""  # the named one is the victim
    # a report's own statement (one without a canonical key) is checked the same way
    r = {"claims": [], "statements": [{"id": "s1", **f}]}
    assert ("s1.text", "寫法：指控沒寫被指控方的回應（被控）", f["text"]) in warn_report(r)
    assert not [w for _, w, _ in warn_report({"claims": [], "statements": [{"id": "s1", "key": "k", **f}]}) if "被指控方" in w]


# ---- 2026-12 coverage review: new reminders ----

def _warns(r):
    from twmemokit.facts_lint import warn_report
    return [w for _, w, _ in warn_report(r)]


def _claim(**kw):
    c = {"text": "示範市長說要蓋三座橋", "verdict": "正確", "explanation": "據示範日報報導，示範市長說要蓋三座橋。",
         "evidence": [{"url": "https://news.example/1", "title": "示範市橋梁", "publisher": "示範日報", "tier": "B",
                       "date": "2026-01-02", "role": "支持"}]}
    c.update(kw)
    return c


def test_a_firm_verdict_on_an_unchecked_detail_is_flagged():
    assert any(w.startswith("判定：判定比查證寬") for w in _warns({"claims": [_claim(explanation="據示範日報報導屬實；橋的數量未核對。")]}))
    assert not any(w.startswith("判定：判定比查證寬") for w in _warns({"claims": [_claim(verdict="大致屬實", explanation="據示範日報報導屬實；橋的數量未核對。")]}))
    assert not any(w.startswith("判定：判定比查證寬") for w in _warns({"claims": [_claim(explanation="據示範日報報導。原貼文含影片，本站未檢視。")]}))


def test_unknown_needs_a_search_record_and_what_is_missing():
    c = _claim(verdict="無法確認", explanation="沒有找到示範市的紀錄。")
    ws = _warns({"claims": [c]})
    assert "判定：無法確認沒有查詢紀錄" in ws and "寫法：無法確認沒寫還缺什麼" in ws
    ws = _warns({"claims": [{**c, "search_summary": "示範日報、示範市政府網站", "missing": "市府公文"}]})
    assert "判定：無法確認沒有查詢紀錄" not in ws and "寫法：無法確認沒寫還缺什麼" not in ws


def test_wrong_needs_a_rebutting_source():
    assert "判定：錯誤沒有反駁的來源" in _warns({"claims": [_claim(verdict="錯誤")]})
    ev = [{**_claim()["evidence"][0], "role": "反駁"}]
    assert "判定：錯誤沒有反駁的來源" not in _warns({"claims": [_claim(verdict="錯誤", evidence=ev)]})


def test_a_closed_case_is_not_proof_of_innocence():
    c = _claim(text="示範議員遭抹黑，已證實清白", verdict="事件屬實", explanation="據示範日報報導，地檢署已簽結。")
    assert "判定：不起訴／簽結當成證實清白" in _warns({"claims": [c]})
    c["verdict"] = "大致屬實"           # the most §4 allows, with the legal result in the explanation
    assert "判定：不起訴／簽結當成證實清白" not in _warns({"claims": [c]})
    c = _claim(text="示範大橋被「抹黑」後證實重要", explanation="據示範日報報導，地檢署已簽結。")
    assert "判定：不起訴／簽結當成證實清白" not in _warns({"claims": [c]})


def test_said_only_means_said():
    r = {"summary": "確實說過：示範市長說法屬實。", "claims": [_claim(verdict="確實說過")]}
    assert any(w.startswith("用語：確實說過只代表說過") for w in _warns(r))


def test_a_quote_judged_true_is_flagged():
    assert "判定：轉述某人的話判正確（應判確實說過）" in _warns({"claims": [_claim(text="（截圖）示範市長：橋三年內完工")]})
    assert "判定：轉述某人的話判正確（應判確實說過）" in _warns({"claims": [_claim(text="示範市長稱橋三年內完工", verdict="大致屬實")]})
    assert "判定：轉述某人的話判正確（應判確實說過）" not in _warns({"claims": [_claim(text="示範市長：橋三年內完工", verdict="確實說過")]})
    assert "判定：轉述某人的話判正確（應判確實說過）" not in _warns({"claims": [_claim(text="示範市三座橋已完工")]})
    assert "判定：轉述某人的話判正確（應判確實說過）" not in _warns({"claims": [_claim(text="示範區：三座橋已完工")]})
    assert "判定：轉述某人的話判正確（應判確實說過）" not in _warns({"claims": [_claim(text="貼文稱三座橋已完工")]})


def test_a_said_summary_needs_a_said_claim():
    r = {"summary": "確實說過：示範市長說要蓋三座橋。", "claims": [_claim()]}
    assert "判定：摘要標確實說過，主張沒有判確實說過" in _warns(r)
    r["claims"] = [_claim(verdict="確實說過")]
    assert "判定：摘要標確實說過，主張沒有判確實說過" not in _warns(r)


def test_a_plea_needs_a_source_that_says_so():
    r = {"summary": "事件屬實：示範議員認罪。", "claims": [_claim(text="示範議員坦承收錢")]}
    assert "用語：寫了認罪，主張與來源都沒有" in _warns(r)
    r["claims"][0]["evidence"][0]["title"] = "示範議員認罪"
    assert "用語：寫了認罪，主張與來源都沒有" not in _warns(r)


def test_a_title_written_from_an_unproven_claim():
    r = {"event_title": "示範市長秘密收購土地", "claims": [_claim(text="示範市長秘密收購土地", verdict="無法確認",
                                                         search_summary="示範日報", missing="地政紀錄")]}
    assert any(w.startswith("用語：標題把未證實") for w in _warns(r))
    r["event_title"] = "網傳示範市長秘密收購土地"
    assert not any(w.startswith("用語：標題把未證實") for w in _warns(r))


def test_a_roundup_with_an_unchecked_crime_is_flagged():
    r = {"summary": "大致屬實（彙整，抽查 3／5）：示範清單大致屬實。本次未查：示範議員貪污", "verdict_tag": "大致屬實",
         "claims": [_claim(verdict="大致屬實")]}
    assert any(w.startswith("判定：彙整未查的罪名指控") for w in _warns(r))
    r["summary"] = "大致屬實（彙整，抽查 3／5）：示範清單大致屬實。本次未查：詐騙園區、檢舉賄選獎金"
    assert not any(w.startswith("判定：彙整未查的罪名指控") for w in _warns(r))


def test_sources_dates_portals_and_as_of():
    c = _claim()
    c["evidence"] = [{**c["evidence"][0], "date": "", "publisher": "Yahoo奇摩新聞"}]
    c["explanation"] = "據示範日報報導，示範橋尚未完工。"
    ws = _warns({"claims": [c]})
    assert any(w.startswith("寫法：來源沒有日期") for w in ws) and any(w.startswith("寫法：轉載平台沒標原始媒體") for w in ws)
    assert "寫法：狀態沒寫截至何時" in ws
    c2 = _claim(); c2["evidence"] = [{**c2["evidence"][0], "publisher": "Yahoo 新聞編輯室"}]
    assert not any(w.startswith("寫法：轉載平台沒標原始媒體") for w in _warns({"claims": [c2]}))
    c["explanation"] = "據示範日報報導，截至 2026-01-02 示範橋尚未完工。"
    assert "寫法：狀態沒寫截至何時" not in _warns({"claims": [c]})
    for dated in ("據示範日報報導，2026-01 時示範橋尚未完工。", "據示範日報報導，當時示範橋仍在施工。",
                  "據示範日報報導，示範局長稱示範橋尚未完工。", "草案把偵查中羈押期限縮短。"):
        c["explanation"] = dated
        assert "寫法：狀態沒寫截至何時" not in _warns({"claims": [c]})


def test_scam_method_beside_a_company_and_internal_data_names():
    r = {"summary": "錯誤：示範科技公司的詐騙手法是假冒客服。", "claims": [_claim()],
         "revisions": [{"date": "2026-01-01", "change": "依政策庫更正修法階段"}]}
    ws = _warns(r)
    assert "用語：詐騙手法寫在公司旁" in ws and ws.count("用語：寫了內部資料名稱（政策庫）") == 1


def test_lu_as_a_surname_and_new_loaded_words():
    from twmemokit.facts_lint import lint, loaded_sentence
    assert "陸姓" in lint("一名陸姓旅客在示範市入境")
    assert loaded_sentence("示範市長改口，改蓋兩座橋") and not loaded_sentence("示範日報報導示範市長改口")


def test_attribution_words_must_be_verbs_in_the_same_sentence():
    from twmemokit.facts_lint import attack_beside_true, title_issue
    assert title_issue("示範市長在指揮中心遭抹黑")            # 指揮 is not someone saying it
    assert not title_issue("示範議員指示範市長抹黑對手")          # 指 as a verb names who says it
    assert title_issue("示範宮一批信眾作秀")                     # 一批 is not 批評
    m = {"report": {"claims": []}, "posts": [
        {"post_id": "a", "verdict": "事件屬實", "claims": ["主講人向各位說「是造謠比較可怕」「還是惡意抹黑更可怕」"]},
        {"post_id": "b", "verdict": "事件屬實", "claims": ["甲議員回應質詢。乙黨造謠"]},
        {"post_id": "c", "verdict": "事件屬實", "claims": ["甲議員怒轟乙黨抹黑"]}]}
    assert [p["post_id"] for p, _ in attack_beside_true(m)] == ["b"]   # quotes in a row are one speaker's; 「回應」 is in another sentence


def test_wider_than_checked_skips_the_transcript_disclosure():
    from twmemokit.facts_lint import wider_than_checked
    assert not wider_than_checked({"verdict": "確實說過", "explanation": "據示範日報報導；本站未核對逐字稿。"})
    assert wider_than_checked({"verdict": "正確", "explanation": "據示範日報報導；人數未核對。"})


def test_suicide_title_is_checked_after_the_public_redaction():
    import re
    from twmemokit.facts_lint import warn_payload
    payload = {"facts": [{"key": "k", "sources": [{"title": "示範市少女輕生案"}], "mentions": []}]}
    assert any(w == "隱私：來源標題有自殺字眼" for _, w, _ in warn_payload(payload))
    assert not any(w == "隱私：來源標題有自殺字眼" for _, w, _ in warn_payload(payload, [(re.compile("輕生案"), "身亡案")]))


def test_generic_words_before_kindergarten_are_not_a_name():
    from twmemokit.facts_lint import warnings
    assert not any("幼兒園" in w for w in warnings("示範市各幼兒園與這件幼兒園案件都在調查"))


def test_more_false_alarms_are_quiet():
    from twmemokit.facts_lint import loaded_sentence, warnings
    assert not loaded_sentence("示範市議員說倉庫存放邦克列酸")
    assert not any("幼兒園" in w for w in warnings("北市法務局召開幼兒園消費爭議協調會"))


def test_false_alarms_left_out_2026_12():
    """Wording the reminders used to flag wrongly (fictional examples)."""
    from twmemokit.facts_lint import (accused_no_response, one_side_claim, quote_judged_true, reposted_publisher,
                                      same_claim_conflicts, warn_report, warnings)
    # a bill's name is not a person's health
    assert "隱私：健康狀況" not in warnings("示範黨提出精神疾病病人權益條例修正")
    assert "隱私：健康狀況" in warnings("一名示範村民確診失智")
    # a crime word that is someone's speech, a platform's rule, or a class of offender a law names
    def crime(t):
        return any(w == "用語：罪名沒寫案件階段" for _, w, _ in warn_report({"summary": t}))
    assert not crime("事件屬實：示範電台的直播帳號遭平台以違反詐騙相關社群規則下架")
    assert not crime("政策屬實：示範公會章程寫明背信犯不得擔任理事")
    assert not crime("確實說過：主委談話所提收賄案例有據")
    assert crime("事件屬實：王示範收賄 3 萬")
    # one side: only the sentence the verdict rests on, quotes left out, a press conference is an event,
    # and the politician the claim is about is not a side's account
    ev = [{"url": "https://www.example-news.tw/1", "tier": "C", "publisher": "示範日報"}]
    base = {"verdict": "事件屬實", "evidence": ev}
    assert not one_side_claim({**base, "text": "王示範是示範市議員",
                               "explanation": "依議會網站，王示範是示範市議員。貼文的「示範市議員」只指王示範一人。"})
    assert not one_side_claim({**base, "text": "李範例到議會開記者會",
                               "explanation": "據示範日報報導，李範例與示範黨立委在議會開記者會。"})
    assert not one_side_claim({**base, "text": "立委陳示範質詢部長",
                               "explanation": "據示範日報報導，立委陳示範質詢部長的漁船補助標準。"})
    assert not one_side_claim({**base, "text": "李範例的海報把活動日期印錯",
                               "explanation": "據示範日報報導，李範例的海報把活動日期印錯；議員王示範指出後，海報重印。"})
    assert one_side_claim({**base, "text": "示範市少了 40 座公廁",
                           "explanation": "據示範日報報導，議員王示範指示範市少了 40 座公廁。"})
    # 「某某：「名稱」公司…」 names something; a claim that judges what was said is judged on substance
    assert not quote_judged_true({"verdict": "正確", "text": "王示範：「晨星」基金會承辦市集活動，審計單位查核中"})
    assert not quote_judged_true({"verdict": "大致屬實", "text": "王示範稱市府「從未收到通知」，與公文日期不符"})
    assert quote_judged_true({"verdict": "正確", "text": "王示範：「明年調降水費」"})
    # 「原媒體（平台刊登）」 already names the outlet
    assert reposted_publisher({"evidence": [{"publisher": "示範新聞網（Yahoo新聞刊登）"}]}) == []
    assert reposted_publisher({"evidence": [{"publisher": "Yahoo新聞"}]}) == ["Yahoo新聞"]
    # accusations: a settled point, the speaker, a passive charge on an unnamed subject, the prosecutors themselves
    assert accused_no_response({"type": "司法", "actors": ["王示範"], "text": "前鄉長王示範遭起訴的案件：",
                                "points": ["採購案：2019 判刑 3 年定讞。"]}) == ""
    assert accused_no_response({"type": "言論", "actors": ["李範例"],
                                "text": "議員李範例 2026-03 稱示範協會是遭人謊稱能代辦補助的受害者。"}) == ""
    assert accused_no_response({"type": "事件", "actors": ["示範局"],
                                "text": "步道由示範局發包，承包商以次級木料施工，監工與包商共 3 人被起訴。"}) == ""
    assert accused_no_response({"type": "事件", "actors": [],
                                "text": "一名男子私設賭場，獲利逾 300 萬元，遭示範地檢署起訴。"}) == ""
    # same claim, different verdicts: numbers left out, two roundups not compared, organizer's decisions skipped
    def fact(c1, c2):
        return {"facts": [{"key": "k", "mentions": [{"report_id": "r1", "report": {"claims": [c1]}},
                                                    {"report_id": "r2", "report": {"claims": [c2]}}]}]}
    nums = fact({"text": "對方有三十年藍圖：2031 年接管港區、2035 年統一票價、2040 年完成合併", "verdict": "部分錯誤"},
                {"text": "王示範的長期構想：2031 年重整港區、2035 年共用票證、2040 年討論合併", "verdict": "正確"})
    assert same_claim_conflicts(nums, ok=set()) == []
    roundups = fact({"text": "貼文列出 40 項爭議，包括甲、乙", "verdict": "無法確認", "explanation": "這是彙整清單，本站抽查四項"},
                    {"text": "貼文列出數十項爭議，包括甲、乙", "verdict": "大致屬實", "explanation": "這是彙整清單，本站抽查五項"})
    assert same_claim_conflicts(roundups, ok=set()) == []
    same = fact({"text": "王示範曾說停建水庫是好事", "verdict": "大致屬實"}, {"text": "王示範說停建水庫是好處", "verdict": "缺乏脈絡"})
    assert len(same_claim_conflicts(same, ok=set())) == 1
    assert same_claim_conflicts(same, ok={("k", frozenset(("r1", "r2")))}) == []


def test_true_type_verdict_on_one_general_outlet_is_flagged():
    from twmemokit.facts_lint import thin_c_only
    from twmemokit.lint_baseline import promoted
    one = {"verdict": "事件屬實", "evidence": [{"url": "https://www.example-news.tw/1", "tier": "C", "publisher": "示範日報"}]}
    assert thin_c_only(one)
    two = {**one, "evidence": one["evidence"] + [{"url": "https://www.example-daily.tw/2", "tier": "C", "publisher": "示範時報"}]}
    assert not thin_c_only(two)
    assert not thin_c_only({**one, "evidence": one["evidence"] + [{"url": "https://www.example.gov.tw/x", "tier": "A"}]})
    assert promoted("寫法：來源沒有日期（2 筆）") and promoted("判定：錯誤沒有反駁的來源")
    assert not promoted("判定：屬實類只有一家一般媒體")      # a reminder until the organizer decides to promote it


def test_false_alarm_fixes_keep_real_problems():
    """What the 2026-12 false-alarm fixes must still catch (fictional examples)."""
    from twmemokit.facts_lint import accused_no_response, one_side_claim, quote_judged_true, thin_c_only, title_issue, warn_report, warnings
    assert "隱私：健康狀況" in warnings("一名示範村民確診失智無法出庭")
    assert "隱私：健康狀況" in warnings("王示範感染愛滋的說法")
    assert any(w == "用語：罪名沒寫案件階段" for _, w, _ in warn_report({"summary": "事件屬實：王示範收賄違反規則"}))
    assert title_issue("王示範收賄違反黨內規則")
    assert quote_judged_true({"verdict": "正確", "text": "王示範稱對手的指控不實"})
    assert quote_judged_true({"verdict": "正確", "text": "王示範：「調降水費」、「增加班次」"})
    assert accused_no_response({"type": "司法", "actors": ["王示範"], "text": "被告王示範涉嫌收賄 30 萬元。"}) == "涉嫌"
    assert accused_no_response({"type": "司法", "actors": ["王示範"], "text": "被起訴的王示範涉嫌收賄。"}) != ""
    ev = [{"url": "https://www.example-news.tw/1", "tier": "C", "publisher": "示範日報"}]
    assert one_side_claim({"verdict": "事件屬實", "evidence": ev, "text": "示範市少了 40 座公廁",
                           "explanation": "示範市少了 40 座公廁。議員王示範指出此事。"})
    assert not one_side_claim({"verdict": "事件屬實", "evidence": ev, "text": "李範例當天到示範市站台",
                               "explanation": "據示範日報報導，議員王示範稱李範例當天到示範市站台；這是王示範的說法。"})
    assert one_side_claim({"verdict": "事件屬實", "evidence": ev, "text": "王示範揭露示範市少了 40 座公廁",
                           "explanation": "據示範日報報導，議員王示範指示範市少了 40 座公廁。"})
    assert thin_c_only({"verdict": "事件屬實", "evidence": [{"url": "example.com/x", "tier": "C"}, "not a dict"]})
    assert thin_c_only({"verdict": "事件屬實", "evidence": ev + [{"url": "https://www.example-daily.tw/2", "tier": "C",
                                                              "publisher": "示範時報", "role": "被查核對象"}]})


def test_single_outlet_searched_is_listed_apart():
    from twmemokit.facts_lint import warn_payload
    c = {"text": "示範市少了 40 座公廁", "verdict": "事件屬實",
         "evidence": [{"url": "https://www.example-news.tw/1", "tier": "C", "publisher": "示範日報"}]}
    def rules(claim):
        return [w for _, w, _ in warn_payload({"facts": [{"key": "k", "mentions": [{"report_id": "r", "report": {"claims": [claim]}}]}]})]
    assert "判定：屬實類只有一家一般媒體" in rules(c)
    searched = {**c, "search_summary": "來源查證：示範通訊社、示範電視站內搜尋，只找到示範日報"}
    assert rules(searched).count("判定：屬實類查無第二家來源（已查）") == 1


def test_sensitivity_5_without_a_human_check_is_listed():
    from twmemokit.tools.sens_unconfirmed import unconfirmed
    ai = [{"by": "Claude", "kind": "初查"}]
    human = ai + [{"by": "人工", "kind": "確認"}]
    payload = {"facts": [{"key": "a", "sens": {"score": 5}, "reviews": ai},
                         {"key": "b", "sens": {"score": 5}, "reviews": human},
                         {"key": "c", "sens": {"score": 4}, "reviews": ai},
                         {"key": "d", "sens": {"score": 5}, "reviews": ai}]}
    assert [f["key"] for f in unconfirmed(payload, hidden={"d"})] == ["a"]


def test_a_governments_own_record_backs_what_it_said():
    from twmemokit.facts_lint import thin_c_only
    gov = {"url": "https://www.example.gov.cn/1", "tier": "中國官方", "publisher": "示範市政府"}
    news = {"url": "https://www.example-news.tw/1", "tier": "C", "publisher": "示範日報"}
    assert not thin_c_only({"verdict": "確實說過", "text": "發言人稱示範方案可行", "evidence": [gov]})
    assert not thin_c_only({"verdict": "事件屬實", "text": "示範市政府宣布新措施", "evidence": [gov, news]})
    assert thin_c_only({"verdict": "事件屬實", "text": "示範醫院宣布新技術", "evidence": [gov, news]})   # not the government speaking
    assert thin_c_only({"verdict": "事件屬實", "text": "示範公司更改名稱", "evidence": [gov, news]})
    assert thin_c_only({"verdict": "事件屬實", "text": "示範飯店房間藏有樓梯", "evidence": [gov, news]})


def test_reports_are_written_once_and_put_back():
    from twmemokit.facts_export import pack_reports, unpack_reports
    rep = {"summary": "事件屬實：示範", "claims": [{"text": "示範市少了 40 座公廁", "verdict": "事件屬實"}]}
    payload = {"facts": [{"key": "a", "mentions": [{"report": rep}]}, {"key": "b", "mentions": [{"report": dict(rep)}]},
                         {"key": "c", "mentions": []}, {"key": "d", "mentions": [{"posts": []}]}]}
    packed = pack_reports(payload)
    assert len(packed["reports"]) == 1 and isinstance(packed["facts"][0]["mentions"][0]["report"], str)
    assert unpack_reports(packed) == payload


def test_roundup_claim_pointing_at_its_item_claims_is_not_single_outlet():
    from twmemokit.facts_lint import thin_c_only
    roundup = {"verdict": "大致屬實", "evidence": [], "explanation": "彙整型貼文，本站抽查 3 項，各項見本報告其他主張。"}
    assert not thin_c_only(roundup)
    assert thin_c_only({**roundup, "explanation": "示範市長說過這句話。"})


# ---- quote_not_in_source, key_date_mismatch (reminders, 2026-12-17) ----

def test_a_quote_that_no_source_headline_or_excerpt_carries_is_a_reminder():
    from twmemokit.facts_lint import quote_not_in_source, warn_report
    ev = [{"url": "https://news.example/a", "title": "示範市長：新橋「三年內一定完工」", "quote": "我們會把預算……全部用在橋上"}]
    ok = {"text": "示範市長稱新橋三年完工", "verdict": "確實說過", "evidence": ev,
          "explanation": "示範日報報導，市長說「三年內一定完工！」，又表示「我們會把預算…用在橋上」。"}
    assert quote_not_in_source(ok) == []                         # punctuation ignored; 「…」 pieces each found
    bad = {**ok, "explanation": "市長表示「明年就能通車並且免收過路費」。"}
    assert quote_not_in_source(bad) == ["明年就能通車並且免收過路費"]
    assert quote_not_in_source({**bad, "explanation": "貼文稱「明年就能通車並且免收過路費」。"}) == []   # the post's own words
    assert quote_not_in_source({**bad, "explanation": "議員稱「中配」。"}) == []                       # a term, not a sentence
    assert quote_not_in_source({**bad, "evidence": []}) == []                                         # nothing to compare with
    rows = warn_report({"claims": [bad]})
    assert ("claims[0]", "寫法：引號裡的話在來源標題與摘錄都找不到（打開來源核對）", "明年就能通車並且免收過路費") in rows


def test_a_key_date_far_from_its_source_date_is_a_reminder():
    from twmemokit.facts_lint import key_date_mismatch, warn_report
    ev = [{"url": "https://news.example/b/", "title": "示範市議會三讀", "date": "2026-03-10"},
          {"url": "https://news.example/c", "title": "示範日報", "date": "2026-03"}]
    r = {"key_dates": [{"date": "2026-03-08", "event": "三讀", "source_url": "https://news.example/b"},       # 2 days: fine
                       {"date": "2026-02-01", "event": "提案", "source_url": "https://news.example/b"},       # 37 days
                       {"date": "2026-01-01", "event": "公告", "source_url": "https://news.example/c"},       # month only: skipped
                       {"date": "2026-02", "event": "協商", "source_url": "https://news.example/b"}],         # month only: skipped
         "claims": [{"text": "示範市議會三讀", "verdict": "事件屬實", "evidence": ev,
                     "key_dates": [{"date": "2026-03-20", "event": "公布", "source_url": "https://news.example/b/"}]}]}
    assert key_date_mismatch(r) == [("key_dates[1]", "2026-02-01 提案／來源日期 2026-03-10"),
                                    ("claims[0].key_dates[0]", "2026-03-20 公布／來源日期 2026-03-10")]
    assert sum(w.startswith("寫法：關鍵日期和所引來源的日期相差超過 3 天") for _, w, _ in warn_report(r)) == 2


# ---- privacy checks reach actors and related-candidate notes (2026-12-17) ----

def test_privacy_reminders_read_actors_and_related_candidate_notes():
    from twmemokit.facts_lint import lint_fact, warn_fact, warn_report
    fact = {"text": "示範市一名教保員遭起訴", "actors": ["示範市政府", "王姓教保員"]}
    assert ("actors[1]", "隱私：姓氏加職級", "王姓教保員") in warn_fact(fact)
    assert ("actors[0]", "陸姓", "陸姓男子") in lint_fact({"text": "示範市一名男子遭起訴", "actors": ["陸姓男子"]})
    r = {"claims": [], "statements": [{"id": "s1", "text": "示範市一名教保員遭起訴", "actors": ["李姓教保員"]},
                                      {"id": "s2", "key": "canon-1", "actors": ["張姓教保員"]}],     # canon: checked in facts.json
         "related_candidates": [{"event_id": "e1", "type": "前例", "note": "示範小星星幼兒園的另一案", "status": "candidate"},
                                {"event_id": "e2", "type": "後續", "note": "同一幼兒園案的調解會", "status": "candidate"}]}
    rows = warn_report(r)
    assert ("s1.actors[0]", "隱私：姓氏加職級", "李姓教保員") in rows
    assert ("related_candidates[0].note", "隱私：幼兒園名稱", "示範小星星幼兒園的另一案") in rows
    assert not [x for x in rows if x[0].startswith(("s2.", "related_candidates[1]"))]
