from twmemokit.evidence_tiers import normalize_report, tier_for


def test_outlet_decides_the_tier():
    assert tier_for("https://news.ltn.com.tw/news/politics/breakingnews/1", "B") == "C"     # 自由時報 is always C
    assert tier_for("https://udn.com/news/story/1", "B") == "C"
    assert tier_for("https://www.cna.com.tw/news/aipl/1.aspx", "C") == "B"
    assert tier_for("https://theinitium.com/20260715-whatsnew-hongkong/", "C") == "B"     # 端傳媒
    assert tier_for("https://news.pts.org.tw/article/1", None) == "B"
    assert tier_for("https://ccw.org.tw/news/20260422", "C") == "B"                       # 公督盟
    assert tier_for("https://www.mh.sinica.edu.tw/MHDocument/x.pdf", "C") == "B"         # academic research
    assert tier_for("https://www.airitilibrary.com/Article/Detail/x", "C") == "B"
    assert tier_for("https://memory.nhrm.gov.tw/TopicExploration/Event/Detail/9", "C") == "A"   # state archives
    assert tier_for("https://228.drnh.gov.tw/index.php", "C") == "A"
    assert tier_for("https://www.228.org.tw/en/incident-research3", "C") == "A"     # statutory 228 foundation
    assert tier_for("https://www.ey.gov.tw/Page/1", "B") == "A"
    assert tier_for("https://laws.gov.taipei/Law/1", "C") == "A"
    assert tier_for("https://www.news.cn/world/1.html", "C") == "中國官方"
    assert tier_for("https://zh.wikipedia.org/wiki/x", "D") == "D"                          # unknown sites keep the checker's call


def test_normalize_report_rewrites_every_claim():
    r = {"claims": [{"evidence": [{"url": "https://news.ltn.com.tw/a", "tier": "B"}, {"url": "https://www.cna.com.tw/b", "tier": "B"}]}]}
    assert normalize_report(r) == 1 and r["claims"][0]["evidence"][0]["tier"] == "C"


def test_d_tier_outlets_are_reference_only():
    from twmemokit.evidence_tiers import normalize_report, tier_for
    assert tier_for("https://www.ctee.com.tw/news/1") == "D" and tier_for("https://www.epochtimes.com/b5/x") == "D"
    r = {"claims": [{"evidence": [{"url": "https://www.chinatimes.com/a", "tier": "B", "role": "支持"},
                                  {"url": "https://www.cna.com.tw/x", "tier": "C", "role": "支持"}]}]}
    normalize_report(r)
    a, b = r["claims"][0]["evidence"]
    assert (a["tier"], a["role"]) == ("D", "參考") and (b["tier"], b["role"]) == ("B", "支持")
