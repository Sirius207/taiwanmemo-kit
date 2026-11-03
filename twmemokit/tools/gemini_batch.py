"""Gemini Batch cross-check of every public fact against its own sources (half price, async; D24).

  uv run python -m twmemokit.tools.gemini_batch prefetch      # source text into the shared cache (crosscheck.py)
  uv run python -m twmemokit.tools.gemini_batch build         # requests.jsonl (no key needed)
  uv run python -m twmemokit.tools.gemini_batch submit [--yes] # shows the estimated cost, asks, uploads, creates the job
  uv run python -m twmemokit.tools.gemini_batch status
  uv run python -m twmemokit.tools.gemini_batch collect       # download → report `reviews`
  uv run python -m twmemokit.tools.gemini_batch rerun         # facts the batch could not cover, normal calls

Needs GEMINI_API_KEY (.env); without it the steps that call Gemini print 「未設定，跳過」 and stop. Model and
prices: crosscheck.gemini in config.yaml. Facts go out in public wording, keyed by the public page's hash.
Verdicts are never changed; results show on the internal page's 查核 line. Needs the local server.
Job state lives in timeline/gemini/ (git-ignored)."""
import datetime, json, re, sys

from twmemokit import keys, paths, settings
from twmemokit.tools.crosscheck import (MAX_SRC, PROMPT, SKIP, estimate, fact_body, need_key, payloads,
                                         prefetch, readable_sources, save_reviews)

DIR = paths.TIMELINE / "gemini"
STATE = DIR / "batch_state.json"
API = "https://generativelanguage.googleapis.com"


def cfg() -> dict:
    return settings.crosscheck("gemini")


def headers() -> dict:
    return {"x-goog-api-key": need_key("gemini")}


def build():
    pub, _ = payloads()
    DIR.mkdir(parents=True, exist_ok=True)
    n, skipped, lines = 0, [], []
    for f in pub:
        got = readable_sources(f)
        if not got:
            skipped.append(f["key"]); continue
        req = {"contents": [{"role": "user", "parts": [{"text": PROMPT + "\n\n" + fact_body(f, got)}]}],
               "generation_config": {"response_mime_type": "application/json", "temperature": 0}}
        lines.append(json.dumps({"key": f["key"], "request": req}, ensure_ascii=False)); n += 1
    (DIR / "requests.jsonl").write_text("\n".join(lines) + "\n")
    (DIR / "skipped.json").write_text(json.dumps(skipped))
    chars = sum(len(l) for l in lines)
    print(f"{n} requests ({len(skipped)} facts skipped: no readable source); ~{chars/1.6/1e6:.1f}M input tokens est.")


def submit(yes: bool = False):
    import httpx
    H = headers()
    n, usd = estimate(DIR / "requests.jsonl", cfg()["batch_price"])
    if not keys.confirm(f"送出 {n} 則到 {cfg()['label']}（Batch），預估約 US${usd:.2f}，繼續？", yes):
        return
    data = (DIR / "requests.jsonl").read_bytes()
    r = httpx.post(f"{API}/upload/v1beta/files", headers={**H, "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                   "X-Goog-Upload-Header-Content-Length": str(len(data)), "X-Goog-Upload-Header-Content-Type": "application/jsonl",
                   "Content-Type": "application/json"}, json={"file": {"display_name": f"facts-review-{datetime.date.today()}"}}, timeout=60)
    r.raise_for_status()
    up = r.headers["x-goog-upload-url"]
    r = httpx.post(up, headers={"Content-Length": str(len(data)), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
                   content=data, timeout=600)
    r.raise_for_status()
    fname = r.json()["file"]["name"]
    r = httpx.post(f"{API}/v1beta/models/{cfg()['model']}:batchGenerateContent", headers=H, timeout=120,
                   json={"batch": {"display_name": f"facts-review-{datetime.date.today()}", "input_config": {"file_name": fname}}})
    r.raise_for_status()
    job = r.json()
    STATE.write_text(json.dumps({"file": fname, "job": job["name"], "submitted": datetime.datetime.now().isoformat(timespec="seconds")}))
    print("submitted", job["name"])


def status() -> dict:
    import httpx
    st = json.loads(STATE.read_text())
    j = httpx.get(f"{API}/v1beta/{st['job']}", headers=headers(), timeout=60).json()
    meta = j.get("metadata", j)
    print(meta.get("state"), json.dumps(meta.get("batchStats", {})))
    return meta


def collect():
    import httpx
    meta = status()
    if meta.get("state") not in ("JOB_STATE_SUCCEEDED", "BATCH_STATE_SUCCEEDED"):
        return
    out = (meta.get("output") or {}).get("responsesFile") or meta.get("responsesFile")
    raw = httpx.get(f"{API}/download/v1beta/{out}:download?alt=media", headers=headers(), timeout=600).text
    (DIR / "responses.jsonl").write_text(raw)
    _, full = payloads()
    label = cfg()["label"]
    today, per_report, tin, tout, bad, flagged = datetime.date.today().isoformat(), {}, 0, 0, 0, []
    for line in raw.splitlines():
        if not line.strip():
            continue
        x = json.loads(line)
        f = full.get(x.get("key"))
        resp = x.get("response") or {}
        use = resp.get("usageMetadata", {})
        tin += use.get("promptTokenCount", 0); tout += use.get("candidatesTokenCount", 0) + use.get("thoughtsTokenCount", 0)
        try:
            txt = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"] if not p.get("thought"))
            res = json.loads(txt)
        except Exception:
            bad += 1; continue
        if not f:
            continue
        entry = {"by": label, "date": today, "key": f["key"], "verdict": res.get("verdict", ""),
                 "summary": f"{res.get('verdict','')}：{res.get('summary','')}", "items": res.get("items", [])}
        if res.get("verdict") in ("部分不符", "來源不足"):
            flagged.append({"key": f["key"], "public_key": x["key"], "text": f["text"], **res})
        for rid in {m["report_id"] for m in f["mentions"]}:
            per_report.setdefault(rid, []).append(entry)
    save_reviews(per_report, label)
    (DIR / "flagged.json").write_text(json.dumps(flagged, ensure_ascii=False, indent=1))
    p_in, p_out = cfg()["batch_price"]
    print(f"written to {len(per_report)} reports; {bad} unparsable; {len(flagged)} flagged → {DIR/'flagged.json'}")
    print(f"tokens in {tin:,} / out {tout:,} → US${(tin * p_in + tout * p_out) / 1e6:.2f} (batch price)")


def rerun():
    """Facts the batch could not cover: no readable source (Gemini opens the links itself with the
    url_context tool) and responses that did not parse; normal (non-batch) calls."""
    import httpx
    H = headers()
    pub, full = payloads()
    by_pub = {f["key"]: f for f in pub}
    skipped = json.loads((DIR / "skipped.json").read_text())
    bad = []
    for line in (DIR / "responses.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        x = json.loads(line)
        try:
            t = "".join(p.get("text", "") for p in x["response"]["candidates"][0]["content"]["parts"] if not p.get("thought"))
            if json.loads(t).get("verdict") not in ("支持", "大致支持", "部分不符", "來源不足"):
                bad.append(x["key"])
        except Exception:
            bad.append(x["key"])
    label = cfg()["label"]
    today, tin, tout, per_report = datetime.date.today().isoformat(), 0, 0, {}
    for k in skipped + bad:
        f = by_pub.get(k)
        if not f:
            continue
        if k in skipped:                                # let Gemini read the pages itself
            body = fact_body(f) + "\n【來源連結】請打開以下連結閱讀全文後判斷：\n" + "\n".join(
                s["url"] for s in f["sources"][:MAX_SRC] if not SKIP.search(s["url"]))
            tools = [{"url_context": {}}]
        else:
            body, tools = fact_body(f, readable_sources(f)), None
        req = {"contents": [{"role": "user", "parts": [{"text": PROMPT + "\n\n" + body + "\n\n只回傳 JSON。"}]}],
               "generationConfig": {"temperature": 0}}
        if tools:
            req["tools"] = tools
        r = httpx.post(f"{API}/v1beta/models/{cfg()['model']}:generateContent", headers=H, json=req, timeout=180)
        if r.status_code != 200:
            print(k, "HTTP", r.status_code, r.text[:150]); continue
        d = r.json(); use = d.get("usageMetadata", {})
        if not d.get("candidates"):                     # blocked or empty response
            print(k, "no candidates", json.dumps(d.get("promptFeedback", {}))[:120]); continue
        tin += use.get("promptTokenCount", 0) + use.get("toolUsePromptTokenCount", 0); tout += use.get("candidatesTokenCount", 0) + use.get("thoughtsTokenCount", 0)
        txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"] if not p.get("thought"))
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            res = json.loads(m.group(0))
        except Exception:
            print(k, "unparsable again"); continue
        ff = full.get(k)
        print(k, ff["key"] if ff else "?", "→", res.get("verdict"), "|", res.get("summary", ""))
        if not ff:
            continue
        entry = {"by": label, "date": today, "key": ff["key"], "verdict": res.get("verdict", ""),
                 "summary": f"{res.get('verdict','')}：{res.get('summary','')}", "items": res.get("items", [])}
        for rid in {m_["report_id"] for m_ in ff["mentions"]}:
            per_report.setdefault(rid, []).append(entry)
    save_reviews(per_report, label)
    p_in, p_out = cfg()["price"]
    print(f"tokens in {tin:,} / out {tout:,} → US${(tin * p_in + tout * p_out) / 1e6:.3f} (standard price)")


COMMANDS = {"prefetch": prefetch, "build": build, "submit": submit, "status": status, "collect": collect, "rerun": rerun}


if __name__ == "__main__":
    cmd, yes = sys.argv[1], "--yes" in sys.argv[2:]
    COMMANDS[cmd](yes) if cmd == "submit" else COMMANDS[cmd]()
