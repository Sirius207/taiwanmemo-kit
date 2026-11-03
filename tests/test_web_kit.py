"""The local server with the kit alone (no site extensions)."""
import twmemokit.web as web_mod


def test_kit_server_has_no_site_pages_and_moves_review_to_sort(tmp_path):
    c = web_mod.create_app(factcheck_dir=tmp_path / "fc").test_client()
    assert c.get("/").headers["Location"].endswith("/facts/")                # no Vault QA home: the facts page
    assert c.get("/board/").status_code == 404                               # a site's own pages (extensions), not the kit's
    assert c.get("/facts/review.json").status_code == 404                    # likewise
    assert c.post("/timeline/factcheck/confirm", json={"report_id": "x"}).status_code in (404, 405)
    r = c.get("/review/status")
    assert r.status_code == 308 and r.headers["Location"].endswith("/sort/status")
    assert c.get("/facts/data/site.js").get_data(as_text=True).startswith("window.FACTS_SITE = ")


def test_extra_blueprints_are_mounted(tmp_path):
    from flask import Blueprint
    bp = Blueprint("mine", __name__)
    bp.add_url_rule("/mine", "mine", lambda: "hello")
    c = web_mod.create_app(factcheck_dir=tmp_path / "fc", extra_blueprints=[bp]).test_client()
    assert c.get("/mine").get_data(as_text=True) == "hello"
