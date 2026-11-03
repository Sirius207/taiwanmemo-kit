"""The local pages: /timeline/ (events), /facts/ (the facts page, internal and public views), /sort/ (sort posts
the classifier left in 問題分類), and the fact-check API the timeline page calls.

A site adds its own pages and APIs through extensions (twmemokit/ext.py hook `web`, or create_app(extra_blueprints=…)):
台灣備忘錄 adds the evidence board, 人工審閱, 人工確認 and Vault QA (src/taiwanmemo_ext.py).

    uv run python -m twmemokit.web --port 5001
"""
from __future__ import annotations
import argparse
import logging
import html
import json
import mimetypes
import re
import threading
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from flask import (Flask, Response, abort, redirect, request, send_from_directory,
                   stream_with_context)

from twmemokit import keys, paths
from twmemokit.config import load_config
from twmemokit import ext, factcheck, site_pages
from twmemokit.posts import open_store
from twmemokit.factcheck_cli import fc_post_images
from twmemokit.logs import setup_logging as _setup_logging
from twmemokit.politics_review import Review
from twmemokit.facts_data import data_signature, facts_payload
from twmemokit.timeline_build import EVENTS_DIR, TIMELINE_DIR
from twmemokit.timeline_corrections import set_lane, set_roundup
from twmemokit.timeline_serve import STATIC_DIR, timeline_payload

REVIEW_DIR = Path(__file__).resolve().parent / "static" / "review"
FACTS_DIR = site_pages.KIT_DIR

def create_app(config_path: str | Path = paths.CONFIG, factcheck_dir: Path = factcheck.FACTCHECK_DIR,
               factcheck_client=None, extra_blueprints=(), **options) -> Flask:
    """options go to the extensions' `web` hooks (e.g. 台灣備忘錄's Vault QA takes history_path, session_factory)."""
    app = Flask(__name__)
    cfg = load_config(config_path)
    fc_dir = Path(factcheck_dir)

    def fc_client():
        if factcheck_client is None:
            return keys.anthropic("查核（API mode）", exit=False)   # MissingKey → the page shows the message
        return factcheck_client
    @app.get("/vault/attachments/<path:relpath>")
    def attachment(relpath):                    # post images and screenshots (the timeline shows them)
        return send_from_directory(str(cfg.attachments_dir), relpath)

    @app.get("/timeline")
    def timeline_redirect():
        return redirect("/timeline/", code=308)

    @app.get("/timeline/")
    def timeline_page():
        return send_from_directory(str(STATIC_DIR), "index.html")

    @app.get("/timeline/data/events.json")
    def timeline_data():
        # Always point at the vault path (checking existence would force iCloud downloads
        # for every post); the page swaps a missing image for the post's text.
        payload = timeline_payload(cfg, lambda pid: f"/vault/attachments/{pid}/screenshot.jpg")
        payload["editable"] = True               # the static export has no server to write to
        payload["factchecks"] = factcheck.summaries(fc_dir)
        payload["factcheck_running"] = fc_running_posts()
        return payload

    # ---- 查核: fact-check an event's posts together (Claude + web search,
    #      docs/factcheck-principles.md) ----
    fc_running: dict[str, list[str]] = {}       # report id -> its post ids, while checking
    fc_lock = threading.Lock()

    def fc_images(pid: str) -> list[Path]:
        """The post's own images; the page screenshot when none were downloaded (it may be the
        only copy of an image the post had)."""
        return fc_post_images(cfg.attachments_dir / pid)

    def fc_running_posts() -> list[str]:
        with fc_lock:
            return sorted({pid for pids in fc_running.values() for pid in pids})

    @app.get("/timeline/factcheck/state")
    def factcheck_state():
        """Polled by the page while a check started before a reload is still running."""
        return {"factchecks": factcheck.summaries(fc_dir), "running": fc_running_posts()}

    @app.get("/timeline/factcheck/<rid>")
    def factcheck_get(rid):
        try:
            report = factcheck.load_report(rid, fc_dir)
        except ValueError:
            abort(400)
        if report is None:
            abort(404)
        return report

    @app.post("/timeline/factcheck")
    def factcheck_run():
        """Body {post_ids, title?, summary?}: check (or re-check) these posts as one event; takes
        a few minutes."""
        body = request.get_json(silent=True) or {}
        pids = body.get("post_ids")
        if not isinstance(pids, list) or not pids or not all(isinstance(p, str) for p in pids):
            abort(400)
        store = open_store(cfg)
        recs = [r for pid in dict.fromkeys(pids) if (r := store.get(pid)) is not None]
        if not recs:
            return {"error": "索引裡找不到這些貼文"}, 404
        rid = factcheck.report_id([r.post_id for r in recs])
        with fc_lock:
            if rid in fc_running:
                return {"error": "這個事件正在查核中"}, 409
            fc_running[rid] = [r.post_id for r in recs]
        try:
            posts = [{"post_id": r.post_id, "author": r.username, "posted_at": r.posted_at,
                      "url": r.url, "caption": r.caption, "ocr": r.ocr_text,
                      "images": fc_images(r.post_id)} for r in recs]
            event = {"title": str(body.get("title") or ""), "summary": str(body.get("summary") or "")}
            return factcheck.run_check(posts, client=fc_client(), root=fc_dir, event=event)
        except Exception as e:                 # noqa: BLE001 - show the error in the page
            logging.getLogger(__name__).exception("factcheck %s failed", rid)
            return {"error": str(e)}, 502
        finally:
            with fc_lock:
                fc_running.pop(rid, None)

    @app.post("/timeline/roundup")
    def timeline_roundup():
        """Body {post_id, roundup: bool}: record 設為彙整 / 不是彙整 in 手動修正.md."""
        body = request.get_json(silent=True) or {}
        if not isinstance(body.get("post_id"), str) or not isinstance(body.get("roundup"), bool):
            abort(400)
        set_roundup(TIMELINE_DIR, body["post_id"], body["roundup"], date.today().isoformat())
        return {"ok": True}

    @app.post("/timeline/lane")
    def timeline_lane():
        """Body {event_id, lane}: the user dragged a card into a lane (or back into its own lane to
        confirm it); written to 手動修正.md, applied on the next read."""
        body = request.get_json(silent=True) or {}
        eid, lane = body.get("event_id"), body.get("lane")
        if not (isinstance(eid, str) and isinstance(lane, str) and eid.strip() and lane.strip()) \
                or any(c in eid + lane for c in "\n:#"):
            abort(400)
        set_lane(TIMELINE_DIR, eid.strip(), lane.strip(), str(date.today()))
        return {"ok": True}

    @app.get("/timeline/<path:asset>")
    def timeline_asset(asset):
        return send_from_directory(str(STATIC_DIR), asset)

    # ---- /facts/: verified statements per event (prototype) ----
    @app.get("/facts")
    def facts_redirect():
        return redirect("/facts/", code=308)

    def facts_file(name: str, mode: str = "internal") -> Response:
        """A page of the facts site: the kit's, or the site's own (site.static_overrides), settings filled in;
        /facts/ is the internal page (personal text plus a site's *.internal.* parts), /facts/public/ the public one."""
        if name == "data/site.js":
            return Response(site_pages.site_js(), mimetype="text/javascript")
        f = site_pages.files().get(name)
        if f is None:
            abort(404)
        return Response(site_pages.render(f, mode), mimetype=mimetypes.guess_type(name)[0] or "application/octet-stream")

    @app.get("/facts/")
    def facts_page():
        return facts_file("index.html")

    def index_post_text():
        store = open_store(cfg)

        def post_text(pid: str) -> str:
            rec = store.get(pid)
            return " ".join(t for t in (rec.caption, rec.ocr_text) if t) if rec else ""   # caption first, then image text
        return post_text

    # the payload takes ~5–15 s to build from 2,000+ reports: keep the encoded JSON per mode. When the inputs
    # change (data_signature), answer with the cached copy and rebuild in the background (stale-while-
    # revalidate), so sessions writing reports never make the page hang; only an empty cache waits.
    facts_cache: dict[str, tuple] = {}
    facts_lock = threading.Lock()
    building: set[str] = set()

    def build(mode: str, sig) -> tuple:
        body = json.dumps(facts_payload(fc_dir, EVENTS_DIR, post_text=index_post_text(), mode=mode),
                          ensure_ascii=False).encode("utf-8")
        with facts_lock:
            facts_cache[mode] = (sig, body)
            building.discard(mode)
        return sig, body

    def cached_facts(mode: str) -> Response:
        sig = data_signature(fc_dir, EVENTS_DIR)
        with facts_lock:
            hit = facts_cache.get(mode)
            stale = hit is not None and hit[0] != sig
            if stale and mode not in building:
                building.add(mode)
                threading.Thread(target=build, args=(mode, sig), daemon=True).start()
        if hit is None:
            with facts_lock:
                building.add(mode)
            hit = build(mode, sig)
        return Response(hit[1], mimetype="application/json")

    @app.get("/facts/data/facts.json")
    def facts_data():
        return cached_facts("internal")

    # public preview: same page, whitelisted payload (spec §2.1a (0)); `facts_export` writes it as a static site
    @app.get("/facts/public/")
    def facts_public_page():
        return facts_file("index.html", "public")

    @app.get("/facts/public/data/facts.json")
    def facts_public_data():
        return cached_facts("public")

    @app.get("/facts/public/<path:asset>")
    def facts_public_asset(asset):
        return facts_file(asset, "public")

    @app.get("/facts/<path:asset>")
    def facts_asset(asset):
        return facts_file(asset)

    # ---- /sort/: hand-sort 政治 posts left in 問題分類 (was /review/) ----
    reviews: list[Review] = []                # created lazily, shared across requests

    def review() -> Review:
        if not reviews:
            reviews.append(Review(cfg, timeline_dir=TIMELINE_DIR))
        return reviews[0]

    @app.get("/sort")
    def review_redirect():
        return redirect("/sort/", code=308)

    @app.get("/review/")
    @app.get("/review/<path:rest>")
    def review_moved(rest=""):         # the old address
        return redirect("/sort/" + rest, code=308)

    @app.get("/sort/")
    def review_page():
        return send_from_directory(str(REVIEW_DIR), "index.html")

    @app.get("/sort/data/queue.json")
    def review_queue():
        return review().queue()

    @app.post("/sort/submit")
    def review_submit():
        body = request.get_json(silent=True) or {}
        paths = body.get("paths")
        if not isinstance(body.get("post_id"), str) or not isinstance(paths, list):
            abort(400)
        try:
            review().submit(body["post_id"], [str(p) for p in paths], bool(body.get("roundup")))
        except ValueError as e:
            return {"error": str(e)}, 400
        return {"ok": True, "can_undo": len(review().history), "status": review().status}

    @app.post("/sort/skip")
    def review_skip():
        pid = (request.get_json(silent=True) or {}).get("post_id")
        if not isinstance(pid, str):
            abort(400)
        review().skip(pid)
        return {"ok": True, "can_undo": len(review().history)}

    @app.post("/sort/undo")
    def review_undo():
        got = review().undo()
        if got is None:
            return {"error": "沒有可以回復的動作"}, 409
        return {**got, "can_undo": len(review().history), "status": review().status}

    @app.get("/sort/status")
    def review_status():
        return review().status

    @app.get("/sort/<path:asset>")
    def review_asset(asset):
        return send_from_directory(str(REVIEW_DIR), asset)

    # a site's own pages and APIs (extensions), then the kit's home page unless a site has its own
    ctx = SimpleNamespace(cfg=cfg, config_path=config_path, fc_dir=fc_dir, options=options)
    for add in ext.hooks("web"):
        add(app, ctx)
    for bp in extra_blueprints:
        app.register_blueprint(bp)
    if not any(r.rule == "/" for r in app.url_map.iter_rules()):
        app.add_url_rule("/", "home", lambda: redirect("/facts/"))
    return app


def main() -> None:
    ap = argparse.ArgumentParser(description="Serve the local pages (timeline, facts, sort).")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--port", type=int, default=5001)
    args = ap.parse_args()
    # logs/YYYY-MM-DD.log: review submits/undos, timeline updates and their API calls
    _setup_logging(load_config(args.config).logs_dir)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)      # no per-request access lines
    app = create_app(args.config)

    def warm() -> None:                       # build both facts payloads now, so the first visitor doesn't wait
        with app.test_client() as c:
            for url in ("/facts/data/facts.json", "/facts/public/data/facts.json"):
                c.get(url)
    threading.Thread(target=warm, daemon=True).start()
    app.run(port=args.port, threaded=True)


if __name__ == "__main__":
    main()
