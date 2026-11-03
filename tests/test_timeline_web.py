import twmemokit.web as web_mod


def test_timeline_page_assets_and_data(monkeypatch, tmp_path):
    monkeypatch.setattr(web_mod, "timeline_payload",
                        lambda cfg, shot_url: {"cities": [], "timelines": {}, "lanes": [],
                                               "tree": [], "probe": shot_url("A")})
    app = web_mod.create_app(history_path=tmp_path / "h.db", session_factory=lambda c: None)
    c = app.test_client()
    assert c.get("/timeline").status_code in (301, 308)                  # -> /timeline/
    page = c.get("/timeline/").get_data(as_text=True)
    assert 'src="timeline.js"' in page
    assert c.get("/timeline/timeline.css").status_code == 200
    data = c.get("/timeline/data/events.json").get_json()
    assert data["probe"] == "/vault/attachments/A/screenshot.jpg"


def test_timeline_payload_has_total_posts(monkeypatch):
    import twmemokit.timeline_serve as ts
    from twmemokit.politics_index import PostEntry
    e = lambda pid: PostEntry(post_id=pid, title="t", author="a", posted_at="2026-01-01", url="u")
    monkeypatch.setattr(ts, "load_inputs", lambda cfg: ([e("A"), e("B"), e("A")], {}, {}))
    monkeypatch.setattr(ts, "load_city", lambda d, c: None)
    out = ts.timeline_payload(None, lambda pid: None)
    assert out["total_posts"] == 2                                   # unique 政治 posts
