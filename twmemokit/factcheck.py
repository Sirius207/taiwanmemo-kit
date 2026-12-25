"""Fact-check a timeline event (all of its posts together) with Claude + web search, following
docs/factcheck-principles.md.

One report covers a set of posts and is saved as timeline/factchecks/<report_id>.json (the post id
for a single post, g-<hash> for several); policies found along the way go into
timeline/factchecks/policies.json so later checks on the same issue can reuse (and re-verify) them.
"""
from __future__ import annotations
import base64
import hashlib
import json
import logging
import io
import re
from datetime import datetime
from pathlib import Path


from twmemokit import keys, profile
from twmemokit.terminology import TERMS
from twmemokit.timeline_build import TIMELINE_DIR
from twmemokit.timeline_llm import _parse
from twmemokit.evidence_tiers import normalize_report

log = logging.getLogger(__name__)

FACTCHECK_DIR = TIMELINE_DIR / "factchecks"
POLICIES_FILE = "policies.json"
COSTS_FILE = "costs.jsonl"                   # one line per check run, failed ones included
# social platforms are what gets checked, never fetched: the posts come from the user's own exports
SOCIAL_DOMAINS = ["threads.com", "threads.net", "instagram.com", "facebook.com", "x.com", "twitter.com"]
MODEL = "claude-sonnet-5"                    # was claude-opus-5 (≈2.5x the token price)
EFFORT = "medium"                            # low | medium | high | xhigh | max
FALLBACKS = {"claude-opus-5": "claude-opus-4-8"}   # model -> re-run on this if it declines
MAX_TOKENS = 32000
MAX_SEARCHES = 10
MAX_FETCHES = 5                              # full pages opened (news articles, official records)
FETCH_TOKENS = 8000                          # cap per fetched page
MAX_CONTINUATIONS = 5                        # pause_turn resumes (server tool loop hit its limit)
MAX_IMAGES_PER_POST = 3
MAX_IMAGES = 8                               # per check (all posts of the event)
OCR_ENOUGH = 200                             # OCR this long already carries the image: skip it
# US$ per million tokens (input, output); cache writes cost 1.25x input, cache reads 0.1x.
PRICES = {"claude-opus-5": (5, 25), "claude-opus-4-8": (5, 25), "claude-opus-5-5": (4, 20),
          "claude-sonnet-5": (2, 10)}
SEARCH_PRICE = 0.01                          # US$ per web search (web fetch: tokens only)
FETCH_NOTE = (f"需要確認引述原文、確切日期或條文時,用 web_fetch 打開搜尋到的新聞原文或官方頁面"
              f"(最多 {MAX_FETCHES} 次,只開最關鍵的;同一個網址只開一次,開過的內容已在對話中,"
              f"直接回頭引用,不要重複打開);只看搜尋摘要就判定引述時,在 explanation 註明。")
IMAGE_EDGE = 1568                            # long edge in px; larger images are only scaled down by the API
IMAGE_NOTE = ("貼文圖片已附在後面(依貼文編號)。請一併查核圖片:圖片中的文字與主張、是否為新聞截圖"
              "(哪家媒體)、圖文是否相符、是否有改圖或 AI 生成的明顯跡象、是否可能是舊圖。"
              "只從圖片看不出來的就說看不出來,不要臆測;圖片中的人物不要只憑長相認定身分,"
              "要有文字、標示或報導佐證。")

# §6.3 of the principles: main verdict tag -> colour; other tags by group.
VERDICT_TAGS = {
    "事件屬實": "green", "確實說過": "green", "政策屬實": "green", "數據正確": "green",
    "大致屬實": "lightgreen",
    "部分錯誤": "orange", "缺乏脈絡": "orange", "錯誤": "red",
    "證據不足": "gray", "無法確認": "gray", "事實釐清": "blue", "屬於意見": "light",
}
# colour of any verdict on the page: claims (and reports re-judged with rejudge.py) also use 正確, which the model
# isn't offered as a report's main tag
VERDICT_COLORS = {**VERDICT_TAGS, "正確": "green"}
TAG_GROUPS = {
    "問題樣態": ["舊聞新傳", "斷章取義", "張冠李戴", "誇大", "數字有誤", "圖文不符", "改圖合成",
             "疑似 AI 生成", "已被闢謠"],
    "政策進度": ["僅政策宣示", "委員個人提案", "草案預告", "一讀", "委員會審查", "黨團協商",
             "已三讀", "已公布施行", "已失效"],
    "證據狀況": ["一手資料佐證", "多家媒體報導", "僅單一來源", "僅社群流傳", "官方已回應",
             "已有查核報告"],
    "發言者": ["一般民眾", "公眾人物", "政府機關", "媒體", "匿名來源", "帳號未驗證"],
    "限制提醒": ["中國資訊受限", "有影片待驗證", "事件發展中", "後續已改變"],
}
OTHER_TAGS = [t for tags in TAG_GROUPS.values() for t in tags]
MAX_TAGS = 5
UNCONFIRMED = "待人工確認"                    # added until a person confirms the AI draft

OUTPUT_SPEC = """只回傳一個 JSON 物件(不要圍欄、不要其他文字),欄位:
{
 "summary": "一句話結論,≤60字,先結論再依據;日期與中文之間加半形空格",
 "verdict_tag": "主結論 tag(只能從主結論清單選一個)",
 "tags": ["其他 tag,最多 5 個,只能從清單選"],
 "post_verdicts": [{"post_id": "貼文 id", "verdict_tag": "主結論清單中的 tag", "note": "一句話說明這則的差異"}],
 "worth_checking": true,
 "skip_reason": "worth_checking=false 時的理由,否則空字串",
 "speaker": {"type": "一般民眾|公眾人物|機構|媒體|匿名", "name": "", "account_verified": "true|false|unknown",
             "original_source": "貼文轉述的原始出處,沒有就空字串", "source_tier": "A|B|C|D|中國官方"},
 "key_dates": [{"date": "YYYY-MM-DD 或 日期不明", "event": "", "source_url": ""}],
 "claims": [{
   "text": "主張原文", "kind": "言論|政策|事件|數據|圖片影片",
   "verdict": "正確|大致屬實|部分錯誤|缺乏脈絡|錯誤|證據不足|無法確認|事實釐清",
   "confidence": "高|中|低", "explanation": "說明;判部分錯誤、缺乏脈絡、錯誤時,第一句就寫出哪裡不符或少了什麼,再寫背景",
   "key_dates": [{"date": "", "event": "", "source_url": ""}],
   "evidence": [{"title": "", "publisher": "", "source_type": "政府網站|媒體|查核組織|本人發言|學術/NGO|其他",
                 "url": "", "tier": "A|B|C|D|中國官方", "role": "支持|反駁|背景", "date": "", "quote": ""}],
   "search_log": ["無法確認時必填:查過的關鍵字與來源"],
   "search_summary": "無法確認、證據不足時必填:給讀者看的一行,只列查過的來源,不列關鍵字,例如「查過：內政部移民署統計、台中市民政局、中央社」",
   "closest_finding": "選填:找到最接近的數據或說法",
   "missing": "無法確認、證據不足時必填:缺什麼。無法確認寫找不到的資料(「未找到 48% 的出處」);證據不足寫貼文推論的缺口",
   "policy_ref": "引用的政策庫 id,沒有就空字串"
 }],
 "policies": [{"id": "英文小寫-連字號 slug(已在政策庫的沿用原 id)", "name": "", "aliases": [],
               "type": "法律案|行政命令|政策宣示|委員提案", "proposer": "", "status": "目前階段",
               "status_as_of": "YYYY-MM-DD", "history": [{"stage": "", "date": "", "source": ""}],
               "summary": "", "sources": [], "related_topics": []}]
}
search_summary、missing:判定是無法確認或證據不足時必填,其他判定給空字串。
post_verdicts:多則貼文時每則都要給(只有一則時給 [] 即可);verdict_tag 是事件核心主張的判定,不是取最差的那則。
policies 只放這次查到或更新過的政策;沒有就 []。evidence 的 url 必須是你實際搜尋到的網址,不可編造。"""


class FactCheckError(RuntimeError):
    pass


# ---- storage ----

def report_id(post_ids: list[str]) -> str:
    """The post id for one post; g-<hash of the sorted ids> for several."""
    ids = sorted(set(post_ids))
    if len(ids) == 1:
        return ids[0]
    return "g-" + hashlib.sha1("|".join(ids).encode()).hexdigest()[:12]


def report_path(rid: str, root: Path = FACTCHECK_DIR) -> Path:
    if not rid or "/" in rid or rid.startswith(".") or rid + ".json" == POLICIES_FILE:
        raise ValueError(f"bad report id: {rid!r}")
    return root / f"{rid}.json"


def _normalize(r: dict, rid: str) -> dict:
    """Reports saved before group checks had a single post_id."""
    r.setdefault("report_id", rid)
    r.setdefault("post_ids", [r["post_id"]] if r.get("post_id") else [rid])
    return r


def load_report(rid: str, root: Path = FACTCHECK_DIR) -> dict | None:
    p = report_path(rid, root)
    return _normalize(json.loads(p.read_text(encoding="utf-8")), rid) if p.exists() else None


def save_report(report: dict, root: Path = FACTCHECK_DIR) -> None:
    normalize_report(report)                      # evidence tier follows the outlet (principles §2.2)
    root.mkdir(parents=True, exist_ok=True)
    report_path(report["report_id"], root).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def summaries(root: Path = FACTCHECK_DIR) -> dict[str, dict]:
    """{post_id: {report_id, post_ids, verdict_tag, color, summary, checked_at}} for the timeline
    page; a post covered by several reports gets the latest one."""
    out: dict[str, dict] = {}
    if not root.exists():
        return out
    for p in root.glob("*.json"):
        if p.name == POLICIES_FILE:
            continue
        try:
            r = _normalize(json.loads(p.read_text(encoding="utf-8")), p.stem)
        except (OSError, json.JSONDecodeError):
            continue
        s = {k: r.get(k) for k in ("report_id", "post_ids", "verdict_tag", "color", "summary",
                                   "checked_at", "post_verdicts")}
        s["color"] = VERDICT_COLORS.get(s["verdict_tag"], s["color"])   # a re-judged report may keep its old colour
        for pid in r["post_ids"]:
            if pid not in out or str(s["checked_at"]) > str(out[pid]["checked_at"]):
                out[pid] = s
    return out


def load_policies(root: Path = FACTCHECK_DIR) -> dict[str, dict]:
    p = root / POLICIES_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def upsert_policies(found: list, root: Path = FACTCHECK_DIR) -> None:
    """Update the policy library; history entries are added, never dropped (principles §5)."""
    lib = load_policies(root)
    for pol in found:
        if not isinstance(pol, dict) or not isinstance(pol.get("id"), str) or not pol["id"]:
            continue
        old = lib.get(pol["id"], {})
        history = list(old.get("history") or [])
        seen = {(h.get("stage"), h.get("date")) for h in history if isinstance(h, dict)}
        for h in pol.get("history") or []:
            if isinstance(h, dict) and (h.get("stage"), h.get("date")) not in seen:
                history.append(h)
        history.sort(key=lambda h: str(h.get("date") or ""))
        merged = {**old, **pol, "history": history,
                  "aliases": sorted(set(old.get("aliases") or []) | set(pol.get("aliases") or [])),
                  "sources": list(dict.fromkeys((old.get("sources") or []) + (pol.get("sources") or []))),
                  "last_checked": datetime.now().date().isoformat()}
        lib[pol["id"]] = merged
    root.mkdir(parents=True, exist_ok=True)
    (root / POLICIES_FILE).write_text(json.dumps(lib, ensure_ascii=False, indent=2), encoding="utf-8")


def log_cost(root: Path, rid: str, post_ids: list[str], title: str, model: str, usage: dict,
             **extra) -> None:
    """Append one check run to costs.jsonl (time, event, model, tokens, US$, outcome)."""
    root.mkdir(parents=True, exist_ok=True)
    line = {"time": _now(), "report_id": rid, "event_title": title, "post_ids": post_ids,
            "model": model, "effort": EFFORT, "cost_usd": usage.get("cost_usd", 0), **usage, **extra}
    with (root / COSTS_FILE).open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def cost_summary(root: Path = FACTCHECK_DIR) -> dict:
    """Totals from costs.jsonl: overall, per day, failed runs."""
    p = root / COSTS_FILE
    runs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] \
        if p.exists() else []
    days: dict[str, float] = {}
    for r in runs:
        days[r["time"][:10]] = round(days.get(r["time"][:10], 0) + r.get("cost_usd", 0), 4)
    return {"runs": len(runs), "failed": sum(r.get("status") == "failed" for r in runs),
            "total_usd": round(sum(r.get("cost_usd", 0) for r in runs), 4), "by_day": days}


def confirm(rid: str, root: Path = FACTCHECK_DIR) -> dict:
    """A person checked the AI draft: drop 待人工確認 and record who/when."""
    r = load_report(rid, root)
    if r is None:
        raise FileNotFoundError(rid)
    r["tags"] = [t for t in r.get("tags", []) if t != UNCONFIRMED]
    r["checked_by"] = "human-confirmed"
    r.setdefault("revisions", []).append({"date": _now(), "change": "人工確認"})
    save_report(r, root)
    return r


# ---- the check ----

def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="minutes")


_SKIP = re.compile(r"<!-- ai:skip -->.*?<!-- /ai:skip -->\n?|<!--.*?-->\n?", re.S)


def principles_for_model() -> str:
    """The principles minus the parts only people need (page layout, storage formats)."""
    from twmemokit.core_rules import page
    text = re.sub(r"\n{3,}", "\n\n", _SKIP.sub("", profile.principles()))
    core = page()
    return core + "\n\n---\n\n" + text if core else text


def system_prompt() -> str:
    tags = "\n".join(f"- {g}:" + "、".join(ts) for g, ts in TAG_GROUPS.items())
    return ("你是事實查核員,替一個整理公共事務貼文的時間軸查核貼文。嚴格依照以下查核原則:\n\n"
            + principles_for_model()
            + "\n\n---\n可用的 tag(不可自創):\n- 主結論:" + "、".join(VERDICT_TAGS)
            + "\n" + tags + f"\n\n{TERMS}\n\n" + OUTPUT_SPEC)


def _post_block(i: int, post: dict) -> str:
    return (f"### 貼文 {i}(post_id: {post['post_id']})\n發文者:@{post['author']}\n發文日:{post['posted_at']}\n"
            f"原始貼文:{post['url']}\n"
            f"貼文內文:\n{post.get('caption') or '(無)'}\n\n"
            f"截圖 / 圖片文字(OCR):\n{post.get('ocr') or '(無)'}")


def image_type(head: bytes) -> str | None:
    """The media type from the file's first bytes (names lie: some .jpg files are WebP)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def encode_image(path: Path) -> tuple[str, str] | None:
    """(media type, base64) for the image, scaled down to IMAGE_EDGE; anything too large or in a
    format the API doesn't take is converted to JPEG (Pillow). None if unreadable."""
    from PIL import Image, UnidentifiedImageError
    try:
        raw = path.read_bytes()
        kind = image_type(raw[:12])
        with Image.open(path) as im:
            if kind and max(im.size) <= IMAGE_EDGE:
                return kind, base64.standard_b64encode(raw).decode()        # send as it is
            im = im.convert("RGB")
            im.thumbnail((IMAGE_EDGE, IMAGE_EDGE), Image.LANCZOS)          # only shrinks
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=85)
            return "image/jpeg", base64.standard_b64encode(buf.getvalue()).decode()
    except (OSError, UnidentifiedImageError) as e:
        log.warning("factcheck: skipped image %s (%s)", path, e)
        return None


def image_blocks(posts: list[dict], encode=encode_image) -> tuple[list[dict], int]:
    """Content blocks with each post's images (post['images']: local files), and how many."""
    blocks, n = [], 0
    for i, post in enumerate(posts, 1):
        imgs = []
        if len(post.get("ocr") or "") >= OCR_ENOUGH:     # text-heavy image: the OCR covers it
            continue
        for path in (post.get("images") or [])[:MAX_IMAGES_PER_POST]:
            if n + len(imgs) >= MAX_IMAGES:
                break
            if (got := encode(Path(path))) is not None:
                media_type, data = got
                imgs.append({"type": "image",
                             "source": {"type": "base64", "media_type": media_type, "data": data}})
        if imgs:
            blocks.append({"type": "text", "text": f"貼文 {i}(@{post['author']})的圖片:"})
            blocks += imgs
            n += len(imgs)
    return blocks, n


def user_prompt(posts: list[dict], policies: dict[str, dict], today: str) -> str:
    """The posts' own text, OCR and dates only: the timeline's AI-written event title/summary is
    left out so claims can't come from it (principles §1)."""
    lib = "\n".join(f"- {pid}|{p.get('name', '')}|別名:{'、'.join(p.get('aliases') or [])}"
                    f"|{p.get('status', '')}(截至 {p.get('status_as_of', '?')})"
                    for pid, p in sorted(policies.items())) or "(目前是空的)"
    if len(posts) == 1:
        intro = "請查核這則貼文。"
    else:
        intro = (f"以下 {len(posts)} 則貼文在時間軸上歸為同一事件,請一起查核、只產出一份報告:"
                 "claims 合併去重(不同貼文講同一件事只列一次),summary 與 verdict_tag 針對整個事件;"
                 "speaker 寫主要發言者,多位發言者時 name 全部列出;"
                 "某則貼文的說法與其他貼文不同時,在 explanation 指出是哪則(用發文者帳號)。")
    return (f"今天是 {today}。{intro}\n\n"
            + "\n\n".join(_post_block(i, p) for i, p in enumerate(posts, 1))
            + f"\n\n政策庫(已查過的政策;id|名稱|別名|狀態)。貼文提到的政策若在庫中,沿用 id;"
            f"狀態未到終點且超過 7 天沒查就重新查進度:\n{lib}")


def _tool_inputs(content, name: str, key: str) -> list[str]:
    """What the model asked a server tool for (web_search queries, web_fetch urls)."""
    out = []
    for b in content:
        if getattr(b, "type", "") == "server_tool_use" and getattr(b, "name", "") == name:
            v = (getattr(b, "input", None) or {}).get(key)
            if v:
                out.append(v)
    return out


def _fetch_results(content) -> list[dict]:
    """Each web_fetch call: {url, ok, error}. A failed fetch comes back as a result block whose
    content is an error object (HTTP 200, nothing raised), e.g. error_code "url_not_accessible"."""
    urls = {getattr(b, "id", None): (getattr(b, "input", None) or {}).get("url")
            for b in content
            if getattr(b, "type", "") == "server_tool_use" and getattr(b, "name", "") == "web_fetch"}
    out = []
    for b in content:
        if getattr(b, "type", "") != "web_fetch_tool_result":
            continue
        res = getattr(b, "content", None)
        err = getattr(res, "error_code", None)
        url = urls.pop(getattr(b, "tool_use_id", None), None) or getattr(res, "url", None)
        out.append({"url": url, "ok": err is None, "error": err})
    out += [{"url": u, "ok": False, "error": "no_result"} for u in urls.values() if u]
    return out


def add_usage(total: dict, msg) -> None:
    """Accumulate one response's tokens, tool calls and estimated US$ cost into total."""
    u = getattr(msg, "usage", None)
    if u is None:
        return
    get = lambda obj, k: getattr(obj, k, None) or 0
    tools = getattr(u, "server_tool_use", None)
    part = {"input_tokens": get(u, "input_tokens"), "output_tokens": get(u, "output_tokens"),
            "cache_write_tokens": get(u, "cache_creation_input_tokens"),
            "cache_read_tokens": get(u, "cache_read_input_tokens"),
            "web_searches": get(tools, "web_search_requests"),
            "web_fetches": get(tools, "web_fetch_requests")}
    pin, pout = PRICES.get(getattr(msg, "model", None) or "", PRICES[MODEL])
    cost = ((part["input_tokens"] + 1.25 * part["cache_write_tokens"]
             + 0.1 * part["cache_read_tokens"]) * pin + part["output_tokens"] * pout) / 1e6 \
        + part["web_searches"] * SEARCH_PRICE
    for k, v in part.items():
        total[k] = total.get(k, 0) + v
    total["cost_usd"] = round(total.get("cost_usd", 0) + cost, 4)


def _ask(client, posts: list[dict], policies: dict[str, dict], model: str,
         encode=encode_image, usage: dict | None = None) -> dict:
    """{data, searches, fetches, n_images, usage} for one check. usage (if given) is filled in as
    responses arrive, so a check that fails halfway still shows what it cost."""
    system = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
    images, n_images = image_blocks(posts, encode)
    text = user_prompt(posts, policies, datetime.now().date().isoformat()) + "\n\n" + FETCH_NOTE
    if n_images:
        text += "\n\n" + IMAGE_NOTE
    messages = [{"role": "user", "content": [{"type": "text", "text": text}, *images]}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": MAX_SEARCHES,
              "user_location": {"type": "approximate", "country": "TW", "timezone": "Asia/Taipei"}},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": MAX_FETCHES,
              "max_content_tokens": FETCH_TOKENS, "blocked_domains": SOCIAL_DOMAINS}]
    extra = ({"betas": ["server-side-fallback-2026-06-01"], "fallbacks": [{"model": FALLBACKS[model]}]}
             if model in FALLBACKS else {})
    searches: list[str] = []
    fetches: list[dict] = []
    usage = {} if usage is None else usage
    for _ in range(MAX_CONTINUATIONS + 1):
        with client.beta.messages.stream(
                model=model, max_tokens=MAX_TOKENS, system=system, messages=messages, tools=tools,
                thinking={"type": "adaptive"}, output_config={"effort": EFFORT}, **extra) as stream:
            msg = stream.get_final_message()
        searches += _tool_inputs(msg.content, "web_search", "query")
        fetches += _fetch_results(msg.content)
        add_usage(usage, msg)
        if msg.stop_reason == "pause_turn":           # resume; the server picks up where it left off
            messages.append({"role": "assistant", "content": msg.content})
            continue
        if msg.stop_reason == "refusal":
            raise FactCheckError("模型拒絕查核")
        if msg.stop_reason == "max_tokens":
            raise FactCheckError(f"輸出超過 max_tokens ({MAX_TOKENS})")
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        data = _parse(text)
        if data is None:
            raise FactCheckError(f"模型回傳的不是 JSON:{text[:200]}")
        return {"data": data, "searches": searches, "fetches": fetches, "n_images": n_images,
                "usage": usage}
    raise FactCheckError("搜尋次數過多,查核未完成")


_DATE_GAP = re.compile(r"(?<=[\u4e00-\u9fff])(?=\d{4}-\d{1,2}-\d{1,2})|(?<=\d{4}-\d{2}-\d{2})(?=[\u4e00-\u9fff])")


def spaced(text: str) -> str:
    """「吳俊賢2026-10-18後援會成立」->「吳俊賢 2026-10-18 後援會成立」."""
    return _DATE_GAP.sub(" ", text) if isinstance(text, str) else text


def clean_post_verdicts(raw, post_ids: list[str]) -> dict[str, dict]:
    """{post_id: {verdict_tag, color, note, said?}} for this check's posts, the form saved reports
    and report_edit use. Takes the OUTPUT_SPEC list [{post_id, verdict_tag, note, said?}] or that
    saved dict form; entries for other posts or with a tag outside VERDICT_TAGS are dropped with a
    warning. `said` (what the post itself claims) is kept when it is a non-empty string."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        raw = [{**v, "post_id": pid} if isinstance(v, dict) else v for pid, v in raw.items()]
    if not isinstance(raw, list):
        raise ValueError(f"post_verdicts must be a list or a {{post_id: {{...}}}} dict, got {type(raw).__name__}")
    out = {}
    for v in raw:
        if not isinstance(v, dict):
            log.warning("factcheck: post_verdicts entry is not an object, dropped: %r", v)
            continue
        pid, tag = v.get("post_id"), v.get("verdict_tag")
        if pid not in post_ids:
            log.warning("factcheck: post_verdicts entry for %r, not a post of this check, dropped", pid)
            continue
        if tag not in VERDICT_TAGS:
            log.warning("factcheck: post_verdicts[%s] verdict_tag %r is not a main tag (%s), dropped",
                        pid, tag, "、".join(VERDICT_TAGS))
            continue
        out[pid] = {"verdict_tag": tag, "color": VERDICT_TAGS[tag], "note": spaced(str(v.get("note") or ""))}
        said = v.get("said")
        if isinstance(said, str) and said.strip():
            out[pid]["said"] = said.strip()
    return out


_CITE = re.compile(r"[<(]cite\b[^>]*>|</cite>")


def strip_cites(value):
    """Drop web-search citation markup (<cite index="1-1">…</cite>) the model copies into text."""
    if isinstance(value, str):
        return _CITE.sub("", value)
    if isinstance(value, list):
        return [strip_cites(v) for v in value]
    if isinstance(value, dict):
        return {k: strip_cites(v) for k, v in value.items()}
    return value


def clean(data: dict) -> dict:
    """Keep the tags inside the fixed vocabulary (principles §6.3)."""
    data = strip_cites(data)
    verdict = data.get("verdict_tag")
    if verdict not in VERDICT_TAGS:
        log.warning("factcheck: verdict_tag %r is not a main tag (%s); saved as 無法確認",
                    verdict, "、".join(VERDICT_TAGS))
        verdict = "無法確認"
    tags = [t for t in dict.fromkeys(data.get("tags") or []) if t in OTHER_TAGS][:MAX_TAGS]
    claims = [c for c in data.get("claims") or [] if isinstance(c, dict)]
    return {**data, "summary": spaced(data.get("summary", "")),
            "verdict_tag": verdict, "color": VERDICT_TAGS[verdict],
            "tags": tags + [UNCONFIRMED], "claims": claims,
            "key_dates": [d for d in data.get("key_dates") or [] if isinstance(d, dict)]}


def finalize(data: dict, posts: list[dict], title: str, model: str, root: Path, *,
             searches: list, fetches: list, n_images: int, usage: dict, effort: str | None,
             via: str = "api", before_save=None) -> dict:
    """Turn a checker's JSON (OUTPUT_SPEC) into a saved report: clean tags/verdicts, keep the
    revision history and running cost, update the policy library, log the run's cost. Shared by
    the API check (run_check) and checks done in a Claude Code session (factcheck_cli save). `before_save(report)` runs
    on the finished report before anything is written and may raise to stop the save."""
    pids = [p["post_id"] for p in posts]
    rid = report_id(pids)
    report = {**clean(data), "report_id": rid, "post_ids": pids,
              "post_verdicts": clean_post_verdicts(data.get("post_verdicts"), pids) if len(pids) > 1 else {},
              "posts": [{k: p[k] for k in ("post_id", "url", "author", "posted_at")} for p in posts],
              "event_title": title, "searches": searches, "fetches": fetches,
              "images_checked": n_images, "usage": usage, "effort": effort, "via": via,
              "checked_at": _now(), "checked_by": "ai-draft", "model": model}
    old = load_report(rid, root)
    # cost of every run of this report (re-checks add up; failed runs are only in costs.jsonl)
    report["cost_total_usd"] = round((old or {}).get("cost_total_usd", (old or {}).get("usage", {})
                                     .get("cost_usd", 0)) + usage.get("cost_usd", 0), 4)
    if old:                                            # keep earlier verdicts (principles §0.6)
        report["revisions"] = old.get("revisions", []) + [
            {"date": report["checked_at"], "change": "重新查核",
             "from": old.get("verdict_tag"), "to": report["verdict_tag"]}]
    if before_save:
        before_save(report)
    save_report(report, root)
    upsert_policies(data.get("policies") or [], root)
    log_cost(root, rid, pids, title, model, usage, status="ok", verdict=report["verdict_tag"], via=via)
    return report


def run_check(posts: list[dict], client=None, model: str = MODEL, root: Path = FACTCHECK_DIR,
              event: dict | None = None, encode=encode_image) -> dict:
    """posts: [{post_id, author, posted_at, url, caption, ocr, images}], all checked together as
    one event (images: local image files to show the model); event: {title, summary} of the
    timeline event, recorded in the report but not shown to the model. Saves and returns it."""
    if not posts:
        raise ValueError("no posts to check")
    client = client or keys.anthropic("查核（API mode）", exit=False)
    rid = report_id([p["post_id"] for p in posts])
    log.info("factcheck %s: start, %d posts (%s)", rid, len(posts), model)
    pids = [p["post_id"] for p in posts]
    title = (event or {}).get("title", "")
    usage: dict = {}
    try:
        got = _ask(client, posts, load_policies(root), model, encode, usage)
    except Exception as e:
        log_cost(root, rid, pids, title, model, usage, status="failed", error=str(e)[:300])
        raise
    report = finalize(got["data"], posts, title, model, root, searches=got["searches"],
                      fetches=got["fetches"], n_images=got["n_images"], usage=got["usage"],
                      effort=EFFORT)
    u = got["usage"]
    failed = [f"{f['url']} ({f['error']})" for f in got["fetches"] if not f["ok"]]
    if failed:
        log.info("factcheck %s: failed fetches: %s", rid, "; ".join(failed))
    log.info("factcheck %s: %s (%d searches, %d fetches, %d images, in %d+%d cached / out %d tokens,"
             " ≈US$%.2f)", rid, report["verdict_tag"], len(got["searches"]), len(got["fetches"]),
             got["n_images"], u.get("input_tokens", 0) + u.get("cache_write_tokens", 0),
             u.get("cache_read_tokens", 0), u.get("output_tokens", 0), u.get("cost_usd", 0))
    return report
