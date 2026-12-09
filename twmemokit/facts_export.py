"""Export the facts page as a static site, in one of two versions:

    uv run python -m twmemokit.facts_export                   # personal: for yourself (exports/my-memo-private/)
    uv run python -m twmemokit.facts_export --mode public     # public: to share (exports/my-memo-public/)

The personal version has every fact, the posts' links and accounts, the timeline, and never goes on the web
(noindex, a .private marker). The public version is what the rest of this docstring describes; it asks before
it is written (--yes to skip), writes exports/check-list.md (敏感度 4–5 facts to read first, D26) and stops on
privacy-check or leak-check hits.

The payload is the whitelisted public one (twmemokit/facts_data.public_payload): no post links, post ids or
未證實說法; the board and timeline are not exported.

    uv run python -m twmemokit.facts_export --review --out exports/facts_review

is a review copy of the same site for collaborators (e.g. behind an access gate): data/site.js marks it so a
site's own scripts can add review buttons, and it is never indexed.
"""
from __future__ import annotations
import argparse
import html as html_lib
import json
import re
import shutil
from pathlib import Path

from twmemokit import paths
from twmemokit import factcheck, keys, settings, site_pages
from twmemokit.config import load_config
from twmemokit.facts_data import facts_payload
from twmemokit.facts_lint import lint_payload
from twmemokit.posts import open_store
from twmemokit.timeline_build import EVENTS_DIR


PAGES = ("", "about.html", "corrections.html", "terms.html", "privacy.html")       # what sitemap.xml lists (those that exist)
# llms.txt when the site has no llms.txt.tmpl of its own (static_overrides); str.format fields as in _seo_files
LLMS_DEFAULT = """# {title}

> 個人整理的公共事務備忘錄：依時間排列的事實，每則附上來源；由 AI 對照來源撰寫，未經第三方審核。

- 規模：{facts} 則事實，整理自 {posts} 則收藏的貼文、{events} 個事件（{from} 至 {to}）。

## 頁面

- [首頁]({site})
- [關於這份備忘錄]({site}about.html)
- [更正紀錄]({site}corrections.html)

## 資料

- [facts.json]({site}data/facts.json): 全部事實的結構化資料。查核報告只寫一次：`reports` 以 id 對應報告內容，各事實 `mentions[].report` 是那個 id。
"""


class TextLintError(RuntimeError):
    """The public payload has reader-facing text that breaks principles §6.0 (twmemokit/facts_lint.py)."""


# internal-only code in facts.js / facts.css (敏感度, 待人工審, 公開版隱藏 switches) sits between these markers and is
# cut from the public copy; `/*<internal=X>*/…/*</internal>*/` leaves X (a stub such as `const SENS = () => "";`)
INTERNAL = re.compile(r"/\*<internal(?:=(.*?))?>\*/.*?/\*</internal>\*/", re.S)
# words that must not be left in the public JS or CSS after the cut: they describe internal review work
INTERNAL_WORDS = re.compile(r"敏感度|有官方來源|待人工審|公開版隱藏|public-hide|sens_cats|risk_reasons|<internal|</internal>")


def pack_reports(payload: dict) -> dict:
    """The payload with each report written once: a report cited by several facts was copied into every mention, which
    made data/facts.json pass the 25 MiB file limit of Cloudflare Pages. `reports` maps an id (a hash of the report's
    content, so the same report gets the same id in the public and review copies) to the report, and each mention's
    `report` holds that id. The page and unpack_reports() put the reports back."""
    import hashlib
    reports: dict[str, dict] = {}

    def ref(r):
        if not isinstance(r, dict):
            return r
        j = json.dumps(r, ensure_ascii=False, sort_keys=True)
        rid = "r" + hashlib.sha1(j.encode()).hexdigest()[:12]
        reports.setdefault(rid, r)
        return rid
    facts = [{**f, "mentions": [{**m, "report": ref(m["report"])} if "report" in m else m for m in f.get("mentions") or []]}
             if f.get("mentions") else f for f in payload.get("facts") or []]
    return {**payload, "facts": facts, "reports": reports}


def unpack_reports(data: dict) -> dict:
    """data/facts.json as written by pack_reports(), with each mention's report object back in place (changes `data`
    in place; an id missing from `reports` raises KeyError). Data without `reports` is returned as it is."""
    reports = data.pop("reports", None) or {}
    for f in data.get("facts") or []:
        for m in f.get("mentions") or []:
            if isinstance(m.get("report"), str):
                m["report"] = reports[m["report"]]
    return data


def strip_internal(text: str) -> str:
    """The public copy of facts.js or facts.css: marked internal blocks removed (or replaced by their stub)."""
    out = INTERNAL.sub(lambda m: m[1] or "", text)
    if left := sorted(set(INTERNAL_WORDS.findall(out))):
        raise TextLintError(f"internal-only words left in the public script or stylesheet: {left} "
                            "(wrap the code in /*<internal>*/ … /*</internal>*/)")
    return out


PRIVATE_FIELDS = ("sens", "risk")       # scores for the person who checks, not for readers (D18, D26)


def personal(payload: dict, show_sensitivity: bool = False) -> dict:
    """The internal payload as the personal version: every fact and post link; 敏感度 only when asked for."""
    payload = {**payload, "mode": "personal"}
    if not show_sensitivity:
        drop = lambda d: {k: v for k, v in d.items() if k not in PRIVATE_FIELDS}
        payload["facts"] = [{**drop(f), "mentions": [{**m, "report": drop(m["report"]) if m.get("report") else m.get("report")}
                                                     for m in f.get("mentions") or []]} for f in payload["facts"]]
    return payload


def export(out_dir: Path, fc_dir: Path = factcheck.FACTCHECK_DIR, events_dir: Path = EVENTS_DIR,
           post_text=None, site_url: str | None = None, index: bool = False, allow_lint: bool = False,
           review: bool = False, mode: str = "public", with_timeline: bool = False, **kw) -> Path:
    """index=False (the default until the site is fully public, spec §2.5) adds noindex to every page;
    robots.txt still allows fetching so link previews (Open Graph) keep working. Text that points at
    other reports or posts, internal ids, 陸配 or markup leftovers stops the export (before the old copy
    is removed) unless allow_lint. review=True builds a review copy: data/site.js marks it, never indexed."""
    index = index and not review and mode == "public"
    site_url = settings.site()["url"] if site_url is None else site_url
    if mode == "personal":
        payload = personal(facts_payload(fc_dir, events_dir, post_text=post_text, mode="internal", **kw),
                           bool(settings.site()["show_sensitivity"]))
        allow_lint = True                          # the personal version only warns
        if issues := lint_payload(payload):
            print(f"text check: {len(issues)} reminder(s) (twmemokit/tools/lint_text.py lists them)")
    else:
        payload = facts_payload(fc_dir, events_dir, post_text=post_text, mode="public", reviewers=review, **kw)
    if (issues := lint_payload(payload)) and not allow_lint:
        rows = "\n".join(f"  {where}  [{rule}]  {text[:80]}" for where, rule, text in issues[:30])
        raise TextLintError(f"{len(issues)} reader-facing text issues (find them with twmemokit/tools/lint_text.py):\n{rows}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    site_pages.write_all(out_dir, mode)       # the kit's pages, the site's own on top (site.static_overrides)
    for name in ("facts.js", "facts.css"):          # internal-only code stays out of the public files
        f = out_dir / name
        f.write_text(strip_internal(f.read_text(encoding="utf-8")), encoding="utf-8")
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    data = json.dumps(pack_reports(payload), ensure_ascii=False, separators=(",", ":"))
    (out_dir / "data" / "facts.json").write_text(data, encoding="utf-8")
    # the same data and the 查核原則 text as scripts, so the page also works opened from disk (file://),
    # where browsers block fetch()
    (out_dir / "data" / "facts.js").write_text(f"window.FACTS_DATA = {data};\n", encoding="utf-8")
    principles = (out_dir / "principles.html").read_text(encoding="utf-8")
    (out_dir / "data" / "principles.js").write_text(
        f"window.FACTS_PRINCIPLES = {json.dumps(principles, ensure_ascii=False)};\n", encoding="utf-8")
    index_file = out_dir / "index.html"
    html = index_file.read_text(encoding="utf-8")
    tag = '<script src="facts.js"></script>'
    assert tag in html, "index.html no longer loads facts.js"
    (out_dir / "data" / "site.js").write_text(site_pages.site_js(review), encoding="utf-8")
    assert '<script src="data/site.js"></script>' in html, "index.html no longer loads data/site.js"
    html = html.replace(tag, '<script src="data/facts.js"></script>\n<script src="data/principles.js"></script>\n' + tag)
    skeleton = '<div id="list" aria-busy="true"><div class="sk"></div><div class="sk"></div><div class="sk"></div></div>'
    assert skeleton in html, "index.html list skeleton changed"
    if mode == "personal" and with_timeline:
        html = html.replace('href="../timeline/"', 'href="timeline/"')       # the personal version carries the timeline
    else:
        html = re.sub(r'\s*<nav class="links">.*?</nav>', "", html, count=1)   # board／timeline are internal; drop them here
    index_file.write_text(html.replace(skeleton, f'<div id="list" aria-busy="true">{prerender(payload)}</div>'), encoding="utf-8")
    # 404.html is served at whatever path was mistyped (/a/b/c), so its links must start from the site root;
    # the source keeps relative links so it also works under the local server's /facts/
    nf = out_dir / "404.html"
    nf.write_text(re.sub(r'(href|src)="(?!https?:|mailto:|/|#)(?:\./)?([^"]*)"', r'\1="/\2"', nf.read_text(encoding="utf-8")), encoding="utf-8")
    _seo_files(out_dir, payload, site_url, index)
    _security_headers(out_dir)
    if mode == "personal":                         # never for the web
        (out_dir / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        (out_dir / "llms.txt").unlink(missing_ok=True)
        (out_dir / ".private").write_text("personal version: contains post links and accounts; do not upload\n", encoding="utf-8")
    if review:                                     # nothing on the review host is for crawlers
        (out_dir / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        (out_dir / "llms.txt").unlink(missing_ok=True)
    return out_dir


INLINE_SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)       # executable inline scripts (not type=application/ld+json)
INLINE_HANDLER = re.compile(r'\son[a-z]+="([^"]*)"')


def _security_headers(out: Path) -> None:
    """Cloudflare Pages `_headers`: a CSP that allows only our own files, the hashes of the inline scripts and
    handlers the exported pages actually contain, and site.third_party (e.g. a form provider); no framing; no MIME sniffing; referrer kept to
    the origin. Hashes are recomputed on every export, so editing an inline script can't silently break it."""
    import base64, hashlib
    digest = lambda t: "'sha256-" + base64.b64encode(hashlib.sha256(t.encode("utf-8")).digest()).decode() + "'"
    scripts, handlers = set(), set()
    for f in out.glob("*.html"):
        h = f.read_text(encoding="utf-8")
        scripts |= {digest(m) for m in INLINE_SCRIPT.findall(h)}
        handlers |= {digest(m) for m in INLINE_HANDLER.findall(h)}
    third = list(settings.site()["third_party"] or [])          # e.g. a form provider's embed script and iframe
    script_src = " ".join(["'self'", *sorted(scripts)] + (["'unsafe-hashes'", *sorted(handlers)] if handlers else []) + third)
    csp = "; ".join([
        "default-src 'self'", f"script-src {script_src}", "style-src 'self' 'unsafe-inline'",   # style="--pc:…" attributes
        "img-src 'self' data:", " ".join(["connect-src 'self'", *third]), *([f"frame-src {' '.join(third)}"] if third else []),
        " ".join(["form-action 'self'", *third]), "frame-ancestors 'none'", "base-uri 'self'", "object-src 'none'"])
    (out / "_headers").write_text("/*\n" + "".join(f"  {k}: {v}\n" for k, v in [
        ("Content-Security-Policy", csp),
        ("X-Frame-Options", "DENY"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
        ("Strict-Transport-Security", "max-age=31536000"),
    ]), encoding="utf-8")


def prerender(payload: dict) -> str:
    """The fact list as plain HTML for crawlers and link previews that do not run JavaScript; the page's
    script replaces it with the interactive list."""
    esc = html_lib.escape
    items = []
    for f in payload["facts"]:
        src = "、".join(f'<a href="{esc(x["url"])}" rel="noopener">{esc(x.get("publisher") or x["url"])}</a>' for x in f.get("sources") or [])
        meta = " · ".join(x for x in (f.get("date") or f.get("last") or "", f.get("type") or "", "、".join(f.get("regions") or [])) if x)
        items.append(f'<li><p class="pm">{esc(meta)}</p><p>{esc(f["text"])}</p>' + (f'<p class="ps">來源：{src}</p>' if src else "") + "</li>")
    return f'<ol class="prerender" aria-label="事實清單">{"".join(items)}</ol>'


def _seo_files(out: Path, payload: dict, site: str, index: bool) -> None:
    if not index:                                  # pre-launch: keep pages out of search results
        for f in out.glob("*.html"):
            h = f.read_text(encoding="utf-8")
            if ("<head>" in h or "<title>" in h) and 'name="robots"' not in h:       # 404.html is always noindex
                f.write_text(h.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1), encoding="utf-8")
    last = max((f.get("last") or "" for f in payload["facts"]), default="")[:10]
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n" + (f"\nSitemap: {site}sitemap.xml\n" if index else ""), encoding="utf-8")
    if index:
        urls = "".join(f"<url><loc>{site}{p}</loc>{f'<lastmod>{last}</lastmod>' if last and not p else ''}</url>"
                       for p in PAGES if not p or (out / p).exists())
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                         f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    st = payload.get("stats") or {}
    fields = {"site": site, "facts": len(payload["facts"]), "posts": st.get("posts", ""), "events": st.get("events", ""),
              "from": st.get("from", ""), "to": st.get("to", ""), "title": settings.site()["title"]}
    tmpl = site_pages.template("llms.txt.tmpl")
    text = tmpl.read_text(encoding="utf-8") if tmpl else LLMS_DEFAULT
    (out / "llms.txt").write_text(text.format(**fields), encoding="utf-8")


POST_URL = re.compile(r"https?://(?:www\.)?(?:threads\.(?:com|net)|instagram\.com)/[^\"'\s)<>\\]+")


def leaks(out_dir: Path) -> list[str]:
    """Threads/Instagram links in the public files that site.allowed_urls doesn't list, and post id fields."""
    allowed_file = settings.site()["allowed_urls"]
    allowed = set()
    if allowed_file and (f := paths.resolve(allowed_file)).exists():
        allowed = {ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}
    found = {u for f in out_dir.rglob("*") if f.is_file() and f.suffix in (".html", ".js", ".json", ".txt", ".xml")
             for u in POST_URL.findall(f.read_text(encoding="utf-8", errors="ignore"))}
    bad = sorted(u for u in found if u not in allowed)
    facts = out_dir / "data" / "facts.json"
    if facts.exists() and re.search(r'"post_ids?"', facts.read_text(encoding="utf-8")):
        bad.append("data/facts.json contains post_id fields")
    return bad


def check_list(internal: dict, public_keys: set[str], out: Path) -> tuple[int, int]:
    """exports/check-list.md: the public facts (public_keys: the public payload's keys) with 敏感度 5 and 4,
    highest first, with the reasons (D26)."""
    from twmemokit.facts_data import public_key
    rows = sorted((f for f in internal["facts"] if public_key("f", f["key"]) in public_keys and (f.get("sens") or {}).get("score", 0) >= 4),
                  key=lambda f: (-f["sens"]["score"], f.get("date") or ""))
    lines = ["# 公開前先看這些事實", "", "敏感度 5、4 分的事實（寫錯最容易出事），高的在前。依原因核對來源後再公開。", ""]
    for f in rows:
        why = "、".join(f"{c['label']}（{c['why']}）" for c in f["sens"]["cats"])
        lines += [f"- **{f['sens']['score']} 分** {f.get('date') or ''} {f['text']}", f"  - 原因：{why}", f"  - key：`{f['key']}`"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    n5 = sum(1 for f in rows if f["sens"]["score"] == 5)
    return n5, len(rows) - n5


CONFIRM = """公開版的內容會被別人看到。
- 共 {n} 則事實會輸出，其中敏感度 5 分 {n5} 則、4 分 {n4} 則。
  建議先看 {check} 列出的這 {nn} 則（寫錯最容易出事）。
- 要不要先跑一次 AI 模擬審查？（memo-review-panel；不是法律意見）
- AI 寫的內容可能有錯；發布後，內容的責任在發布者。
- 一般人的帳號、姓名已依隱私規則處理，但程式只抓得到字面，請再看一次。
繼續輸出？"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Export the facts page as a static site (personal or public version).")
    ap.add_argument("--config", default=str(paths.CONFIG))
    ap.add_argument("--mode", choices=site_pages.MODES, default="personal")
    ap.add_argument("--out", default=None, help="default: exports/my-memo-private/ or exports/my-memo-public/")
    ap.add_argument("--yes", action="store_true", help="public version: skip the question (after reading it)")
    ap.add_argument("--no-timeline", action="store_true", help="personal version: leave the timeline out")
    ap.add_argument("--no-screenshots", action="store_true", help="personal version: timeline without post screenshots")
    ap.add_argument("--index", action="store_true", help="let search engines index the site (full launch); default adds noindex")
    ap.add_argument("--site-url", default=None, help="default: site.url in config.yaml")
    ap.add_argument("--review", action="store_true", help="a review copy for collaborators (use with --out exports/facts_review)")
    ap.add_argument("--allow-lint", action="store_true", help="export even when reader-facing text fails twmemokit/facts_lint.py")
    args = ap.parse_args()
    cfg = load_config(args.config)
    store = open_store(cfg)
    out_dir = Path(args.out or paths.EXPORTS / ("my-memo-private" if args.mode == "personal" else "my-memo-public"))

    def post_text(pid: str) -> str:            # only used to match claims to posts; never written out
        rec = store.get(pid)
        return " ".join(t for t in (rec.caption, rec.ocr_text) if t) if rec else ""
    if args.mode == "public":
        public = facts_payload(factcheck.FACTCHECK_DIR, EVENTS_DIR, post_text=post_text, mode="public")
        internal = facts_payload(factcheck.FACTCHECK_DIR, EVENTS_DIR, post_text=post_text, mode="internal")
        check = paths.EXPORTS / "check-list.md"
        n5, n4 = check_list(internal, {f["key"] for f in public["facts"]}, check)
        if not args.allow_lint:                    # promoted reminders beyond the baseline (twmemokit/lint_baseline.py)
            from twmemokit.tools.lint_text import promoted_new
            new, todo = promoted_new()
            for where, field, w, text in new[:30]:
                print(f"  {where}  {field}  [{w}]  {text[:80]}")
            if new:
                raise SystemExit(f"export stopped: {len(new)} promoted reminders not in the baseline (lint_text lists them; "
                                 f"{todo} older ones are in the baseline)")
        if not args.review and not keys.confirm(CONFIRM.format(n=len(public["facts"]), n5=n5, n4=n4, nn=n5 + n4, check=check), args.yes):
            raise SystemExit("not exported")
    try:
        out = export(out_dir, post_text=post_text, site_url=args.site_url, index=args.index, allow_lint=args.allow_lint,
                     review=args.review, mode=args.mode, with_timeline=args.mode == "personal" and not args.no_timeline)
    except TextLintError as e:
        raise SystemExit(f"export stopped: {e}") from e
    if args.mode == "personal":
        if not args.no_timeline:
            from twmemokit.timeline_export import export as export_timeline
            export_timeline(cfg, cfg.attachments_dir, out / "timeline", screenshots=not args.no_screenshots)
        print(f"exported {out}\n個人版含貼文連結與作者帳號，請勿上傳。")
        return
    from twmemokit.tools import privacy_lint
    bad = leaks(out)
    for u in bad:
        print("  NOT ALLOWED:", u)
    if privacy_lint.report(unpack_reports(json.loads((out / "data" / "facts.json").read_text(encoding="utf-8")))) or bad:
        shutil.rmtree(out)
        raise SystemExit("export stopped: fix the privacy or leak findings above (the public copy was removed)")
    print(f"exported {out}")


if __name__ == "__main__":
    main()
