import re

from twmemokit import settings, site_pages
from twmemokit.facts_export import export
from tests.test_facts_data import URL, report, setup

SITE_ONLY = re.compile(r"tally\.so|mailto:|contact@|\"review_form\": \"[^\"]", re.I)   # nothing a site would configure


def kw(tmp_path):
    return dict(fc_dir=tmp_path / "fc", events_dir=tmp_path / "ev", view_paths={"法案": "台灣/中央/立法院/法案"},
                facts_file=tmp_path / "facts.json", people_path=tmp_path / "people.yaml")


def test_kit_export_carries_nothing_of_another_site(tmp_path):
    setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "總預算三讀", "type": "提案", "claims": [0], "evidence": [URL]}])])
    out = export(tmp_path / "site", **kw(tmp_path))
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".js", ".css", ".txt", "") and f.name != "facts.json":
            text = f.read_text(encoding="utf-8")
            assert not SITE_ONLY.search(text), (f.name, SITE_ONLY.search(text)[0])
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "<title>我的備忘錄</title>" in html and "{{" not in html
    headers = (out / "_headers").read_text()
    assert "frame-src" not in headers and "connect-src 'self';" in headers       # no third party unless configured
    assert '"report_form_url": ""' in (out / "data" / "site.js").read_text(encoding="utf-8")
    assert not (out / "terms.html").exists() and (out / "corrections.js").exists()


def test_site_pages_replace_the_kit_and_settings_are_filled_in(tmp_path, monkeypatch):
    over = tmp_path / "pages"
    over.mkdir()
    (over / "about.html").write_text("<title>{{title}}</title><a href=\"mailto:{{contact}}\">", encoding="utf-8")
    (over / "settings.yaml").write_text("site: {}\n", encoding="utf-8")       # beside the pages, never published
    (over / "llms.txt.tmpl").write_text("# {title}: {facts}\n", encoding="utf-8")
    monkeypatch.setattr(settings, "_cached", lambda: {"site": {"title": "A&B 的備忘錄", "contact": "me@example.org",
                                                                "static_overrides": str(over), "third_party": ["https://forms.example"]}})
    assert site_pages.files()["about.html"] == over / "about.html"
    assert site_pages.files()["index.html"].parent == site_pages.KIT_DIR
    assert "settings.yaml" not in site_pages.files() and "llms.txt.tmpl" not in site_pages.files()
    assert site_pages.render(over / "about.html") == "<title>A&amp;B 的備忘錄</title><a href=\"mailto:me@example.org\">".encode()
    setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "總預算三讀", "type": "提案", "claims": [0], "evidence": [URL]}])])
    out = export(tmp_path / "site", **kw(tmp_path))
    assert (out / "llms.txt").read_text(encoding="utf-8").startswith("# A&B 的備忘錄: ")
    assert not (out / "settings.yaml").exists()
    assert "frame-src https://forms.example" in (out / "_headers").read_text()


def test_include_merges_section_by_section(tmp_path):
    (tmp_path / "site.yaml").write_text("site: {title: 某某備忘錄, url: https://a.example/}\nrisk: {incumbents: [甲]}\n", encoding="utf-8")
    (tmp_path / "config.yaml").write_text("include: [site.yaml]\nsite: {url: https://b.example/}\n", encoding="utf-8")
    data = settings.load(tmp_path / "config.yaml")
    assert data["site"] == {"title": "某某備忘錄", "url": "https://b.example/"}        # config.yaml wins per key
    assert data["risk"] == {"incumbents": ["甲"]}


def test_personal_version_is_for_yourself_only(tmp_path):
    setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "總預算三讀", "type": "提案", "claims": [0], "evidence": [URL]}])])
    out = export(tmp_path / "me", mode="personal", with_timeline=True, **kw(tmp_path))
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "請勿公開" in html and "引用或轉傳前" not in html and "<!--" not in html.split("<body>")[1][:200]
    assert 'href="timeline/"' in html                                         # the personal version carries the timeline
    assert (out / ".private").exists() and "Disallow: /" in (out / "robots.txt").read_text() and not (out / "llms.txt").exists()
    import json
    data = json.loads((out / "data" / "facts.json").read_text(encoding="utf-8"))
    assert data["mode"] == "personal" and not any("sens" in f or "risk" in f for f in data["facts"])


def test_public_version_carries_the_reader_note_and_card_label(tmp_path):
    setup(tmp_path, [report("R1", "P1", "法案-0001", [{"id": "s1", "text": "總預算三讀", "type": "提案", "claims": [0], "evidence": [URL]}])])
    out = export(tmp_path / "pub", mode="public", **kw(tmp_path))
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "引用或轉傳前" in html and "請勿公開" not in html and not (out / ".private").exists()
    assert '"card_label": "個人整理・AI 初稿・未經審核"' in (out / "data" / "site.js").read_text(encoding="utf-8")


def test_leak_check_flags_post_links_not_on_the_allowed_list(tmp_path, monkeypatch):
    from twmemokit.facts_export import leaks
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    (site / "index.html").write_text('<a href="https://www.threads.com/@someone/post/ABC123">x</a>'
                                         '<a href="https://www.threads.com/@cna/post/OK1">y</a>', encoding="utf-8")
    (site / "data" / "facts.json").write_text('{"facts": []}', encoding="utf-8")
    allowed = tmp_path / "allowed.txt"
    allowed.write_text("# official accounts\nhttps://www.threads.com/@cna/post/OK1\n", encoding="utf-8")
    monkeypatch.setattr(settings, "_cached", lambda: {"site": {"allowed_urls": str(allowed)}})
    assert leaks(site) == ["https://www.threads.com/@someone/post/ABC123"]


def test_check_list_puts_score_5_first(tmp_path):
    from twmemokit.facts_export import check_list
    sens = lambda s: {"score": s, "cats": [{"label": "司法", "why": "起訴"}], "plus": []}
    internal = {"facts": [{"key": "a", "text": "甲", "sens": sens(4)}, {"key": "b", "text": "乙", "sens": sens(5)},
                          {"key": "c", "text": "丙", "sens": sens(3)}, {"key": "d", "text": "丁", "sens": sens(5)}]}
    out = tmp_path / "check-list.md"
    from twmemokit.facts_data import public_key
    assert check_list(internal, {public_key("f", k) for k in "abc"}, out) == (1, 1)   # d is hidden from the public version
    text = out.read_text(encoding="utf-8")
    assert text.index("乙") < text.index("甲") and "丙" not in text and "丁" not in text
