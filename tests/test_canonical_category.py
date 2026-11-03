from twmemokit.notes_reader import normalize_category, canonical_category

PREFIXES = ["⭐", "重要:", "重要："]
VALID = {
    "政治", "社交", "幼教", "常識", "AI", "租房-裝潢", "語言", "閱讀",
    "攝影", "旅遊", "動畫", "職涯", "電影", "漫畫", "影集", "小說", "其他",
}
ALIASES = {
    "裝潢": "租房-裝潢", "租房": "租房-裝潢", "房屋": "租房-裝潢",
    "Ai": "AI", "技術AI": "AI", "政治文": "政治",
    "職涯經驗": "職涯", "旅遊伴手禮": "旅遊",
    "日常用品": "常識", "防災": "常識", "手機用法": "常識", "理財": "常識",
    "療癒": "其他", "運動": "其他", "娃娃": "其他", "繪圖": "其他", "話題": "其他",
}


def _canon(title):
    return canonical_category(normalize_category(title, PREFIXES), VALID, ALIASES)


def test_identity_category():
    assert _canon("政治7") == "政治"


def test_alias_maps_to_compound():
    assert _canon("⭐ 重要:裝潢") == "租房-裝潢"


def test_subcategory_wins_when_valid():
    # 休閒:旅遊 -> sub 旅遊 is itself a valid category
    assert _canon("休閒:旅遊") == "旅遊"


def test_ai_uppercase_identity():
    assert _canon("AI") == "AI"


def test_real_note_titles_from_dry_run():
    # Actual titles observed in the user's Notes (emoji + life-area:subcategory).
    assert _canon("🧹生活：常識") == "常識"
    assert _canon("🎓學習：社交") == "社交"
    assert _canon("🧸休閒：動畫") == "動畫"
    assert _canon("🎓學習：職涯經驗") == "職涯"
    assert _canon("🏠生活：房屋") == "租房-裝潢"
    assert _canon("🧹生活：日常用品") == "常識"
    assert _canon("🧹生活：防災") == "常識"
    assert _canon("🧸休閒：療癒") == "其他"
    assert _canon("🧸休閒：旅遊伴手禮") == "旅遊"
    assert _canon("Ai") == "AI"
    assert _canon("政治4") == "政治"
    assert _canon("技術AI") == "AI"
    assert _canon("政治文") == "政治"
    assert _canon("政治文3") == "政治"
    assert _canon("政治文-2") == "政治"
    assert _canon("小說") == "小說"


def test_unknown_returns_none():
    assert _canon("科技8") is None
    assert _canon("Éxâmplé (@example.creator) on Threads") is None


def test_canonicalize_links_partitions_and_rewrites_category():
    from twmemokit.models import DiscoveredLink
    from twmemokit.notes_reader import canonicalize_links

    def link(url, title):
        return DiscoveredLink(url, url, normalize_category(title, PREFIXES), title)

    links = [
        link("https://www.threads.com/@a/post/DEXAMPLE001", "🧹生活：常識"),
        link("https://www.threads.com/@b/post/DEXAMPLE002", "政治文"),
        link("https://www.threads.com/@c/post/DXXXXXXXXXX", "科技8"),   # unmapped
    ]
    mapped, unmapped = canonicalize_links(links, VALID, ALIASES)
    assert [m.category.filename_stem for m in mapped] == ["常識", "政治"]
    assert mapped[0].category.display == "常識"       # canonical, not 生活-常識
    assert [u.note_title for u in unmapped] == ["科技8"]
