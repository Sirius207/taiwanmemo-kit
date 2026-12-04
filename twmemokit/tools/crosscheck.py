"""What the Gemini and GPT cross-checks share (D24): the prompt, the source-text cache, the fact as the models
see it, and writing their verdicts into the reports. Either check runs with only its own key.

  uv run python -m twmemokit.tools.crosscheck prefetch     # fetch every public fact's source text into the cache

Facts go out in public (privacy-cleaned) wording, read from the running local server (crosscheck.server in
config.yaml, default http://127.0.0.1:5001). Results go to each report's `reviews`; verdicts are never changed:
a flagged fact goes back to Claude Code, which checks it against the source text (skill memo-crosscheck).
"""
from __future__ import annotations
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from twmemokit import keys, paths, polite, settings
from twmemokit.evidence_tiers import D_DOMAINS
from twmemokit.fact_points import point_line
from twmemokit.locks import save_lock

CACHE = paths.TIMELINE / "gemini" / "src_cache"      # shared by both models (first written by the Gemini run)
MAX_SRC, MAX_CHARS = 4, 6000
# sources not worth fetching: social posts (the claim, not a source) and D-tier outlets (never evidence; profile)
SOCIAL = r"threads\.(com|net)|instagram\.com|facebook\.com|youtube\.com|x\.com/"
SKIP = re.compile("|".join([SOCIAL, *(re.escape(d) for d in sorted(D_DOMAINS))]))
VERDICTS = ("支持", "大致支持", "部分不符", "來源不足")
OUT_TOKENS = 400                                     # rough reply size per fact, for the estimate

PROMPT = """你是事實查核的第二位審稿人。下面是一則「事實」（含標題句與時間軸要點）以及它引用的來源全文摘錄。
只根據提供的來源內容判斷，不要用你自己的知識補充；來源沒寫到的，就算是常識也算「來源未涵蓋」。

請逐句檢查：標題句與每一個要點，各自是否被來源支持。注意日期、數字、人名、職稱、因果與先後順序。
回傳 JSON：
{"verdict": "支持" | "大致支持" | "部分不符" | "來源不足",
 "items": [{"part": "標題" 或 "要點1"…, "status": "支持" | "來源未涵蓋" | "與來源不符", "note": "簡短說明，不符時寫出來源的寫法"}],
 "summary": "一句話總結（繁體中文，30 字內）"}
判斷標準：全部支持＝支持；只有細節未涵蓋＝大致支持；任何一處與來源不符＝部分不符；來源抓不到或幾乎沒有相關內容＝來源不足。"""


def h(key: str) -> str:
    """A fact key as the public page shows it."""
    return "f" + hashlib.sha1(key.encode()).hexdigest()[:10]


def payloads():
    """(public facts, {public key: internal fact}) from the running local server."""
    import httpx
    server = settings.crosscheck()["server"].rstrip("/")
    pub = httpx.get(f"{server}/facts/public/data/facts.json", timeout=300).json()["facts"]
    full = {h(f["key"]): f for f in httpx.get(f"{server}/facts/data/facts.json", timeout=300).json()["facts"]}
    return pub, full


def cpath(url: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".txt")


def fetch_plain(url: str) -> str:
    """A source's text, fetched politely (twmemokit/polite.py: robots.txt, honest user agent, one page every 3 s)."""
    import trafilatura
    body = polite._fetch(url)
    if not body:
        return ""
    try:
        if url.lower().endswith(".pdf") or body[:5] == b"%PDF-":
            import io
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(body)).pages[:15])
        return trafilatura.extract(body.decode("utf-8", "replace"), include_tables=True) or ""
    except Exception:
        return ""


def prefetch():
    """Every public fact's source text into the cache. Hosts run side by side, but each host gets one request at a
    time (polite.py's delay); pages that come back empty are tried once in a headless browser, under the same rules."""
    from urllib.parse import urlparse
    pub, _ = payloads()
    urls = sorted({s["url"] for f in pub for s in f["sources"][:MAX_SRC] if not SKIP.search(s["url"])})
    todo = [u for u in urls if not cpath(u).exists()]
    print(f"{len(urls)} source urls, {len(todo)} to fetch", flush=True)
    by_host: dict[str, list[str]] = {}
    for u in todo:
        by_host.setdefault(urlparse(u).netloc, []).append(u)
    def one_host(us):
        for u in us:
            cpath(u).write_text(fetch_plain(u))
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(one_host, by_host.values()))
    short = [u for u in urls if len(cpath(u).read_text()) < 200 and not u.lower().endswith(".pdf")]
    print(f"{len(short)} empty or short → rendering with a headless browser", flush=True)
    if short:                                       # JS-rendered pages (人權記憶庫 etc.)
        import time
        import trafilatura
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(user_agent=polite.ua())
            for i, u in enumerate(short, 1):
                ok, delay = polite._allowed(u)
                if not ok:                          # robots.txt says no, or the host refused us earlier
                    continue
                time.sleep(max(polite.DELAY, delay))
                try:
                    pg.goto(u, timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
                    t = trafilatura.extract(pg.content(), include_tables=True) or pg.inner_text("body")
                    if len(t) > len(cpath(u).read_text()):
                        cpath(u).write_text(t)
                except Exception:
                    pass
                if i % 50 == 0:
                    print(f"  rendered {i}/{len(short)}", flush=True)
            b.close()
    still = sum(1 for u in urls if len(cpath(u).read_text()) < 200)
    print(f"done; {still} sources still unreadable", flush=True)


def readable_sources(f: dict) -> list[tuple[dict, str]]:
    """The fact's first sources whose cached text is long enough to judge from."""
    got = [(s, cpath(s["url"]).read_text()) for s in f["sources"][:MAX_SRC]
           if not SKIP.search(s["url"]) and cpath(s["url"]).exists()]
    return [(s, t) for s, t in got if len(t) > 200]


def fact_body(f: dict, sources: list[tuple[dict, str]] = ()) -> str:
    """The fact (statement and points) and its source excerpts, as the models read them."""
    body = f"【事實】\n標題：{f['text']}\n" + "".join(f"要點{i}：{point_line(p)}\n" for i, p in enumerate(f["points"], 1))
    for i, (s, t) in enumerate(sources, 1):
        body += f"\n【來源{i}】{s.get('publisher','')}《{s.get('title','')}》{s.get('date','')}\n{t[:MAX_CHARS]}\n"
    return body


def estimate(requests_file: Path, price: list[float]) -> tuple[int, float]:
    """(requests, rough US$) for a requests.jsonl: input ≈ characters / 1.6 tokens, OUT_TOKENS per reply."""
    lines = [ln for ln in requests_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    tin = sum(len(ln) for ln in lines) / 1.6
    return len(lines), (tin * price[0] + len(lines) * OUT_TOKENS * price[1]) / 1e6


def save_reviews(per_report: dict[str, list[dict]], label: str) -> None:
    """Replace this model's earlier entries for the same facts in each report's `reviews`."""
    with save_lock():
        for rid, new in per_report.items():
            p = paths.FACTCHECKS / f"{rid}.json"
            r = json.loads(p.read_text())
            done = {e["key"] for e in new}
            r["reviews"] = [e for e in r.get("reviews") or [] if not (e.get("by") == label and e.get("key") in done)] + new
            p.write_text(json.dumps(r, ensure_ascii=False, indent=2))


def need_key(model: str) -> str:
    """The model's key, or exit with 「未設定，跳過」 (OPENAI_API_KEY also answers to the old GPT_API_KEY)."""
    if model == "gemini":
        return keys.need("GEMINI_API_KEY", what="Gemini 交叉檢查")
    return keys.need("OPENAI_API_KEY", "GPT_API_KEY", what="GPT 交叉檢查")


if __name__ == "__main__":
    {"prefetch": prefetch}[sys.argv[1]]()
