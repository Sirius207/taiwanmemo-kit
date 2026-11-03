

def test_foreign_court_case_scores_low():
    from twmemokit.sensitivity import foreign_case, score
    us = "某大學畢業生林子豪受中國國家安全部官員吸收，2015 年加入美國海軍；美國司法部指他蒐集資料，2022-03-10 判刑 6 年"
    tw = "石雅琪原是大陸地區人民，地檢署依反滲透法起訴，地院一審判刑 5 年"
    assert foreign_case(us) and not foreign_case(tw)
    s = score([us], named=True, candidate=False, campaign=False)
    assert s["score"] <= 3 and s.get("foreign") and "司法案件沒有 A 級來源" not in s["plus"]
    t = score([tw], named=True, candidate=False, campaign=False)
    assert t["score"] == 5 and not t.get("foreign")


def test_old_court_cases_are_history():
    from twmemokit.sensitivity import historical_case, score
    assert historical_case("二二八期間祖父被列為通緝、叔叔被捕，1947-05 移轉土地", 2026)
    assert historical_case("《戡亂時期檢肅匪諜條例》沒收匪諜財產的三成可作告密獎金", 2026)
    assert not historical_case("2026-09 起訴，二二八紀念活動", 2026)
    assert not historical_case("台北地檢署起訴兩人", 2026)
    assert not historical_case("種植大麻 40 株，市值逾 2,000 萬元，遭地檢署起訴", 2026)
    assert not historical_case("市值 2000 萬元，遭起訴", 2026)
    assert not historical_case("2005 年犯詐欺罪，2015-06 判刑 2 年定讞", 2026)
    s = score(["二二八期間紀欽明被列為通緝、紀海明被捕，1947 年移轉土地"], named=True, candidate=False, campaign=False)
    assert s.get("historical") and s["score"] <= 3 and not s.get("needs_official")
