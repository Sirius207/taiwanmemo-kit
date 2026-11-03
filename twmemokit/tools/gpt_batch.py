"""OpenAI Batch cross-check of every public fact against its own sources (third model, half price; D24).
Same prompt, source cache and fact wording as gemini_batch (twmemokit/tools/crosscheck.py), so results compare.

  uv run python -m twmemokit.tools.crosscheck prefetch       # source text (shared with Gemini; no key needed)
  uv run python -m twmemokit.tools.gpt_batch build           # timeline/gpt/requests.jsonl (current wording)
  uv run python -m twmemokit.tools.gpt_batch submit [--yes]  # shows the estimated cost, asks, submits
  uv run python -m twmemokit.tools.gpt_batch status
  uv run python -m twmemokit.tools.gpt_batch collect         # → report `reviews` + timeline/gpt/compare.json

Key: OPENAI_API_KEY in .env (GPT_API_KEY also works); without it the steps that call OpenAI print 「未設定，跳過」
and stop. Model and prices: crosscheck.gpt in config.yaml. Verdicts are never changed; results show on the
internal page's 查核 line."""
import datetime, json, sys

from twmemokit import keys, paths, settings
from twmemokit.tools.crosscheck import PROMPT, VERDICTS, estimate, fact_body, need_key, payloads, readable_sources, save_reviews

DIR = paths.TIMELINE / "gpt"
STATE = DIR / "batch_state.json"
API = "https://api.openai.com/v1"


def cfg() -> dict:
    return settings.crosscheck("gpt")


def headers() -> dict:
    return {"Authorization": f"Bearer {need_key('gpt')}"}


def build():
    pub, _ = payloads()
    DIR.mkdir(parents=True, exist_ok=True)
    lines, skipped = [], []
    for f in pub:
        got = readable_sources(f)
        if not got:
            skipped.append(f["key"]); continue
        lines.append(json.dumps({"custom_id": f["key"], "method": "POST", "url": "/v1/chat/completions",
                                 "body": {"model": cfg()["model"], "response_format": {"type": "json_object"},
                                          "messages": [{"role": "user", "content": PROMPT + "\n\n" + fact_body(f, got)}]}}, ensure_ascii=False))
    (DIR / "requests.jsonl").write_text("\n".join(lines) + "\n")
    (DIR / "skipped.json").write_text(json.dumps(skipped))
    print(f"{len(lines)} requests ({len(skipped)} skipped: no readable source)")


def submit(yes: bool = False):
    import httpx
    H = headers()
    n, usd = estimate(DIR / "requests.jsonl", cfg()["batch_price"])
    if not keys.confirm(f"送出 {n} 則到 {cfg()['label']}（Batch），預估約 US${usd:.2f}，繼續？", yes):
        return
    data = (DIR / "requests.jsonl").read_bytes()
    r = httpx.post(f"{API}/files", headers=H, data={"purpose": "batch"},
                   files={"file": ("requests.jsonl", data, "application/jsonl")}, timeout=600)
    r.raise_for_status()
    fid = r.json()["id"]
    r = httpx.post(f"{API}/batches", headers=H, timeout=120,
                   json={"input_file_id": fid, "endpoint": "/v1/chat/completions", "completion_window": "24h",
                         "metadata": {"job": f"facts-review-{datetime.date.today()}"}})
    r.raise_for_status()
    b = r.json()
    STATE.write_text(json.dumps({"file": fid, "batch": b["id"], "submitted": datetime.datetime.now().isoformat(timespec="seconds")}))
    print("submitted", b["id"], b["status"])


def status() -> dict:
    import httpx
    st = json.loads(STATE.read_text())
    b = httpx.get(f"{API}/batches/{st['batch']}", headers=headers(), timeout=60).json()
    print(b["status"], json.dumps(b.get("request_counts", {})))
    return b


def collect():
    import httpx
    b = status()
    if b["status"] != "completed":
        return
    H = headers()
    raw = httpx.get(f"{API}/files/{b['output_file_id']}/content", headers=H, timeout=600).text
    (DIR / "responses.jsonl").write_text(raw)
    if b.get("error_file_id"):
        (DIR / "errors.jsonl").write_text(httpx.get(f"{API}/files/{b['error_file_id']}/content", headers=H, timeout=600).text)
    _, full = payloads()
    label = cfg()["label"]
    today, per_report, tin, tout, bad, results = datetime.date.today().isoformat(), {}, 0, 0, 0, {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        x = json.loads(line)
        body = (x.get("response") or {}).get("body") or {}
        use = body.get("usage", {})
        tin += use.get("prompt_tokens", 0); tout += use.get("completion_tokens", 0)
        try:
            res = json.loads(body["choices"][0]["message"]["content"])
            assert res.get("verdict") in VERDICTS
        except Exception:
            bad += 1; continue
        results[x["custom_id"]] = res
        f = full.get(x["custom_id"])
        if not f:
            continue
        entry = {"by": label, "date": today, "key": f["key"], "verdict": res["verdict"],
                 "summary": f"{res['verdict']}：{res.get('summary','')}", "items": res.get("items", [])}
        for rid in {m["report_id"] for m in f["mentions"]}:
            per_report.setdefault(rid, []).append(entry)
    save_reviews(per_report, label)
    # compare with Gemini's latest verdict per fact, when a Gemini run exists
    gem = {}
    gem_file = paths.TIMELINE / "gemini" / "responses.jsonl"
    for line in (gem_file.read_text().splitlines() if gem_file.exists() else []):
        try:
            g = json.loads(line); t = "".join(p.get("text", "") for p in g["response"]["candidates"][0]["content"]["parts"] if not p.get("thought"))
            gem[g["key"]] = json.loads(t).get("verdict")
        except Exception:
            pass
    bad_set = ("部分不符", "來源不足")
    cmp = {"both_flag": [], "gpt_only": [], "gemini_only": []}
    for k, res in results.items():
        f = full.get(k); g = gem.get(k)
        row = {"public_key": k, "key": f["key"] if f else "", "text": f["text"] if f else "", "gpt": res["verdict"], "gemini": g,
               "gpt_items": [it for it in res.get("items", []) if it.get("status") != "支持"], "summary": res.get("summary", "")}
        if res["verdict"] in bad_set and g in bad_set:
            cmp["both_flag"].append(row)
        elif res["verdict"] in bad_set:
            cmp["gpt_only"].append(row)
        elif g in bad_set:
            cmp["gemini_only"].append(row)
    (DIR / "compare.json").write_text(json.dumps(cmp, ensure_ascii=False, indent=1))
    from collections import Counter
    p_in, p_out = cfg()["batch_price"]
    print("GPT verdicts:", dict(Counter(r["verdict"] for r in results.values())), f"; {bad} unparsable")
    print(f"flagged by both (on Gemini's pre-fix wording): {len(cmp['both_flag'])}, GPT only: {len(cmp['gpt_only'])}, Gemini only: {len(cmp['gemini_only'])}")
    print(f"written to {len(per_report)} reports; tokens in {tin:,} / out {tout:,} → US${(tin * p_in + tout * p_out) / 1e6:.2f} (batch price)")


if __name__ == "__main__":
    cmd, yes = sys.argv[1], "--yes" in sys.argv[2:]
    {"build": build, "submit": lambda: submit(yes), "status": status, "collect": collect}[cmd]()
