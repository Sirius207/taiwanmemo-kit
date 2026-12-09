import json
from contextlib import contextmanager
from types import SimpleNamespace as NS

import pytest

from twmemokit import factcheck as fc

POST = {"post_id": "P1", "author": "a", "posted_at": "2026-10-16", "url": "https://t/P1",
        "title": "t", "caption": "人事處已經宣布張市長連任了喔", "ocr": ""}


class FakeClient:
    """client.beta.messages.stream(...) returning the queued messages in order."""
    def __init__(self, *msgs):
        self.msgs, self.calls = list(msgs), []
        self.beta = NS(messages=NS(stream=self._stream))

    @contextmanager
    def _stream(self, **kw):
        self.calls.append(kw)
        msg = self.msgs.pop(0)
        yield NS(get_final_message=lambda: msg)


def text_msg(obj, stop="end_turn", searches=()):
    content = [NS(type="server_tool_use", name="web_search", input={"query": q}) for q in searches]
    content.append(NS(type="text", text=json.dumps(obj, ensure_ascii=False)))
    return NS(stop_reason=stop, content=content)


REPLY = {"summary": "查無人事處宣布", "verdict_tag": "無法確認",
         "tags": ["一般民眾", "自創標籤", "一般民眾"], "claims": [{"text": "x", "verdict": "無法確認", "search_summary": "示範市政府網站", "missing": "示範市政府的人事公告"}],
         "key_dates": [{"date": "2026-10-16", "event": "貼文發布"}],
         "policies": [{"id": "p-1", "name": "政策", "aliases": ["a"],
                       "history": [{"stage": "一讀", "date": "2026-03-21"}]}]}


def test_run_check_saves_report_with_clean_tags(tmp_path):
    client = FakeClient(text_msg(REPLY, searches=["桃園 人事處 連任"]))
    r = fc.run_check([POST], client=client, root=tmp_path)
    assert r["verdict_tag"] == "無法確認" and r["color"] == "gray"
    assert r["tags"] == ["一般民眾", fc.UNCONFIRMED]              # unknown + duplicate dropped
    assert r["searches"] == ["桃園 人事處 連任"]
    assert r["checked_by"] == "ai-draft" and r["checked_at"]
    assert fc.load_report("P1", tmp_path)["summary"] == "查無人事處宣布"
    sm = fc.summaries(tmp_path)["P1"]
    assert (sm["report_id"], sm["post_ids"], sm["verdict_tag"], sm["color"]) == \
        ("P1", ["P1"], "無法確認", "gray")
    assert fc.load_policies(tmp_path)["p-1"]["name"] == "政策"
    kw = client.calls[0]
    assert kw["tools"][0]["type"] == "web_search_20260209"
    assert {"threads.com", "facebook.com"} <= set(kw["tools"][1]["blocked_domains"])   # social pages never fetched
    assert "查核原則" in kw["system"][0]["text"]


def test_unknown_verdict_falls_back_to_cannot_confirm(tmp_path):
    r = fc.run_check([POST], client=FakeClient(text_msg({**REPLY, "verdict_tag": "大概對"})),
                     root=tmp_path)
    assert r["verdict_tag"] == "無法確認"


def test_pause_turn_is_resumed(tmp_path):
    paused = NS(stop_reason="pause_turn",
                content=[NS(type="server_tool_use", name="web_search", input={"query": "q1"})])
    client = FakeClient(paused, text_msg(REPLY, searches=["q2"]))
    r = fc.run_check([POST], client=client, root=tmp_path)
    assert r["searches"] == ["q1", "q2"]
    assert client.calls[1]["messages"][-1] == {"role": "assistant", "content": paused.content}


def test_refusal_and_bad_json_raise(tmp_path):
    with pytest.raises(fc.FactCheckError):
        fc.run_check([POST], client=FakeClient(NS(stop_reason="refusal", content=[])), root=tmp_path)
    bad = NS(stop_reason="end_turn", content=[NS(type="text", text="not json")])
    with pytest.raises(fc.FactCheckError):
        fc.run_check([POST], client=FakeClient(bad), root=tmp_path)


def test_recheck_keeps_revision_and_confirm(tmp_path):
    fc.run_check([POST], client=FakeClient(text_msg(REPLY)), root=tmp_path)
    r = fc.run_check([POST], client=FakeClient(text_msg({**REPLY, "verdict_tag": "事件屬實"})),
                     root=tmp_path)
    assert r["revisions"][-1]["from"] == "無法確認" and r["revisions"][-1]["to"] == "事件屬實"
    c = fc.confirm("P1", tmp_path)
    assert fc.UNCONFIRMED not in c["tags"] and c["checked_by"] == "human-confirmed"


def test_policy_history_is_merged_not_replaced(tmp_path):
    fc.upsert_policies([{"id": "p", "history": [{"stage": "一讀", "date": "2026-03-01"}]}], tmp_path)
    fc.upsert_policies([{"id": "p", "status": "委員會審查",
                         "history": [{"stage": "委員會審查", "date": "2026-04-01"}]}], tmp_path)
    p = fc.load_policies(tmp_path)["p"]
    assert [h["stage"] for h in p["history"]] == ["一讀", "委員會審查"]
    assert p["status"] == "委員會審查"


def test_bad_post_id_rejected(tmp_path):
    with pytest.raises(ValueError):
        fc.load_report("../x", tmp_path)


def test_spaced_puts_space_around_dates():
    assert fc.spaced("確實說過：吳俊賢2026-10-18客家後援") == "確實說過：吳俊賢 2026-10-18 客家後援"
    assert fc.spaced("截至 2026-10-22）") == "截至 2026-10-22）"


P2 = {**POST, "post_id": "P2", "author": "b", "url": "https://t/P2", "caption": "另一則"}


def test_event_posts_checked_together(tmp_path):
    client = FakeClient(text_msg(REPLY))
    r = fc.run_check([POST, P2], client=client, root=tmp_path,
                     event={"title": "人事凍結爭議", "summary": "s"})
    assert len(client.calls) == 1                                   # one check for the event
    prompt = client.calls[0]["messages"][0]["content"][0]["text"]
    assert "2 則貼文" in prompt and "@a" in prompt and "@b" in prompt
    assert "人事凍結爭議" not in prompt                  # AI-written event title is not a claim source
    assert r["report_id"].startswith("g-") and r["post_ids"] == ["P1", "P2"]
    assert r["report_id"] == fc.report_id(["P2", "P1"])             # order does not matter
    sm = fc.summaries(tmp_path)
    assert sm["P1"]["report_id"] == sm["P2"]["report_id"] == r["report_id"]
    assert fc.load_report(r["report_id"], tmp_path)["posts"][1]["author"] == "b"


def test_old_single_post_reports_still_load(tmp_path):
    (tmp_path / "OLD.json").write_text(json.dumps({"post_id": "OLD", "verdict_tag": "錯誤",
                                                   "checked_at": "2026-10-01T10:00+08:00"}))
    assert fc.load_report("OLD", tmp_path)["post_ids"] == ["OLD"]
    assert fc.summaries(tmp_path)["OLD"]["report_id"] == "OLD"


def test_summary_colour_follows_the_verdict_not_a_stale_stored_one(tmp_path):
    (tmp_path / "R.json").write_text(json.dumps({"report_id": "R", "post_ids": ["P"], "verdict_tag": "正確",
                                                 "color": "gray", "checked_at": "2026-10-01T10:00+08:00"}))
    assert fc.summaries(tmp_path)["P"]["color"] == "green"     # re-judged from 無法確認; the old colour was kept


def test_latest_report_wins_for_a_post(tmp_path):
    fc.run_check([POST], client=FakeClient(text_msg(REPLY)), root=tmp_path)
    r = fc.run_check([POST, P2], client=FakeClient(text_msg({**REPLY, "verdict_tag": "錯誤"})),
                     root=tmp_path)
    sm = fc.summaries(tmp_path)
    assert sm["P2"]["report_id"] == r["report_id"]
    assert sm["P1"]["report_id"] in ("P1", r["report_id"])         # same minute: either is latest


def test_running_check_is_reported(tmp_path, monkeypatch):
    import threading
    import twmemokit.web as web_mod
    from twmemokit.posts import Post
    rec = Post("P1", "https://t/P1", "a", "2026-10-16", "政治", "cap", "")
    monkeypatch.setattr(web_mod, "open_store", lambda cfg: NS(get=lambda pid: rec))
    monkeypatch.setattr(web_mod, "timeline_payload", lambda cfg, shot_url: {"cities": []})
    started, release = threading.Event(), threading.Event()

    def slow_check(posts, **kw):
        started.set(); release.wait(5)
        return {"report_id": "P1"}
    monkeypatch.setattr(web_mod.factcheck, "run_check", slow_check)
    app = web_mod.create_app(history_path=tmp_path / "h.db", session_factory=lambda c: None,
                             factcheck_dir=tmp_path / "fc", factcheck_client=object())
    c = app.test_client()
    t = threading.Thread(target=lambda: c.post("/timeline/factcheck", json={"post_ids": ["P1"]}))
    t.start(); started.wait(5)
    assert c.get("/timeline/factcheck/state").get_json()["running"] == ["P1"]
    assert c.get("/timeline/data/events.json").get_json()["factcheck_running"] == ["P1"]
    assert c.post("/timeline/factcheck", json={"post_ids": ["P1"]}).status_code == 409
    release.set(); t.join(5)
    assert c.get("/timeline/factcheck/state").get_json()["running"] == []


def test_post_images_are_sent(tmp_path):
    client = FakeClient(text_msg(REPLY))
    posts = [{**POST, "images": ["a.jpg", "bad.jpg"]}, {**P2, "images": []}]
    encode = lambda path: None if path.name == "bad.jpg" else ("image/jpeg", "QUJD")
    r = fc.run_check(posts, client=client, root=tmp_path, encode=encode)
    content = client.calls[0]["messages"][0]["content"]
    assert [b["type"] for b in content] == ["text", "text", "image"]   # unreadable image skipped
    assert "@a" in content[1]["text"] and content[2]["source"]["data"] == "QUJD"
    assert fc.IMAGE_NOTE in content[0]["text"]
    assert r["images_checked"] == 1


def test_image_caps(tmp_path):
    client = FakeClient(text_msg(REPLY))
    posts = [{**POST, "post_id": f"P{i}", "images": [f"{j}.jpg" for j in range(9)]} for i in range(5)]
    r = fc.run_check(posts, client=client, root=tmp_path, encode=lambda p: ("image/jpeg", "QUJD"))
    content = client.calls[0]["messages"][0]["content"]
    assert sum(b["type"] == "image" for b in content) == fc.MAX_IMAGES == r["images_checked"]


def test_encode_image_real_file(tmp_path):
    src = tmp_path / "in.png"
    src.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"))
    assert fc.encode_image(src)[0] == "image/png"                   # small PNG sent as it is
    assert fc.encode_image(tmp_path / "missing.jpg") is None
    from PIL import Image
    big = tmp_path / "big.bmp"                                      # too large and a format the API doesn't take
    Image.new("RGB", (fc.IMAGE_EDGE * 2, 10)).save(big)
    kind, _ = fc.encode_image(big)
    assert kind == "image/jpeg"


def test_mostly_true_and_post_verdicts(tmp_path):
    reply = {**REPLY, "verdict_tag": "大致屬實", "tags": ["後續已改變"],
             "post_verdicts": [{"post_id": "P1", "verdict_tag": "缺乏脈絡", "note": "把副市長轉述當市長原話10-17"},
                               {"post_id": "P2", "verdict_tag": "事件屬實", "note": ""},
                               {"post_id": "OTHER", "verdict_tag": "錯誤"},          # not in this check
                               {"post_id": "P2", "verdict_tag": "亂寫"}]}             # bad tag
    client = FakeClient(text_msg(reply))
    r = fc.run_check([POST, P2], client=client, root=tmp_path)
    assert (r["verdict_tag"], r["color"]) == ("大致屬實", "lightgreen")
    assert r["tags"] == ["後續已改變", fc.UNCONFIRMED]
    assert r["post_verdicts"] == {
        "P1": {"verdict_tag": "缺乏脈絡", "color": "orange", "note": "把副市長轉述當市長原話10-17"},
        "P2": {"verdict_tag": "事件屬實", "color": "green", "note": ""}}
    assert "post_id: P1" in client.calls[0]["messages"][0]["content"][0]["text"]
    assert fc.summaries(tmp_path)["P2"]["post_verdicts"]["P1"]["verdict_tag"] == "缺乏脈絡"


def test_single_post_has_no_post_verdicts(tmp_path):
    reply = {**REPLY, "post_verdicts": [{"post_id": "P1", "verdict_tag": "錯誤"}]}
    assert fc.run_check([POST], client=FakeClient(text_msg(reply)), root=tmp_path)["post_verdicts"] == {}


def usage_msg(obj, model="claude-sonnet-5", fetches=()):
    m = text_msg(obj)
    m.content = [NS(type="server_tool_use", name="web_fetch", id=f"t{i}", input={"url": u})
                 for i, u in enumerate(fetches)] + [
        NS(type="web_fetch_tool_result", tool_use_id=f"t{i}",
           content=NS(type="web_fetch_tool_error", error_code="url_not_accessible") if "bad" in u
           else NS(type="web_fetch_result", url=u)) for i, u in enumerate(fetches)] + m.content
    m.model = model
    m.usage = NS(input_tokens=1_000_000, output_tokens=100_000, cache_creation_input_tokens=0,
                 cache_read_input_tokens=1_000_000,
                 server_tool_use=NS(web_search_requests=3, web_fetch_requests=len(fetches)))
    return m


def test_usage_cost_and_fetches_recorded(tmp_path):
    client = FakeClient(usage_msg(REPLY, fetches=["https://news/1", "https://bad/2"]))
    r = fc.run_check([POST], client=client, root=tmp_path)
    # sonnet 5: 1M in × $2 + 1M cache read × $0.2 + 0.1M out × $10 + 3 searches × $0.01
    assert r["usage"]["cost_usd"] == pytest.approx(2 + 0.2 + 1 + 0.03)
    assert r["usage"]["web_searches"] == 3
    assert r["fetches"] == [{"url": "https://news/1", "ok": True, "error": None},
                            {"url": "https://bad/2", "ok": False, "error": "url_not_accessible"}]
    assert r["model"] == fc.MODEL and r["effort"] == fc.EFFORT
    kw = client.calls[0]
    assert [t["name"] for t in kw["tools"]] == ["web_search", "web_fetch"]
    assert kw["output_config"]["effort"] == fc.EFFORT
    assert "fallbacks" not in kw                                     # sonnet: no fallback chain


def test_opus_keeps_refusal_fallback(tmp_path):
    client = FakeClient(text_msg(REPLY))
    fc.run_check([POST], client=client, root=tmp_path, model="claude-opus-5")
    assert client.calls[0]["fallbacks"] == [{"model": "claude-opus-4-8"}]


def test_long_ocr_skips_images(tmp_path):
    client = FakeClient(text_msg(REPLY))
    posts = [{**POST, "ocr": "字" * fc.OCR_ENOUGH, "images": ["a.jpg"]}]
    r = fc.run_check(posts, client=client, root=tmp_path, encode=lambda p: ("image/jpeg", "QUJD"))
    assert r["images_checked"] == 0


def test_prompt_leaves_out_human_only_sections():
    text = fc.principles_for_model()
    assert "大致屬實 vs 部分錯誤" in text and "Summary 寫法" in text
    assert "頁面呈現" in text and "時間軸事件 modal 中" not in text      # layout text dropped
    assert "<!--" not in text and "last_checked: 2026-10-22" not in text


def test_image_type_sniffs_real_format():
    assert fc.image_type(b"\xff\xd8\xff\xe0") == "image/jpeg"
    assert fc.image_type(b"RIFF\x00\x00\x00\x00WEBP") == "image/webp"   # e.g. a WebP named 01.jpg
    assert fc.image_type(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert fc.image_type(b"<html>") is None


def test_webp_named_jpg_keeps_its_real_type(tmp_path):
    src = tmp_path / "01.jpg"
    src.write_bytes(bytes.fromhex(                                   # 1x1 lossless WebP
        "524946461a000000574542505650384c0d0000002f0000001007101111888808"))
    got = fc.encode_image(src)
    assert got is None or got[0] == "image/webp"                     # never mislabelled as JPEG


def test_citation_markup_is_stripped(tmp_path):
    reply = {**REPLY, "claims": [{"text": "x", "verdict": "正確", "explanation":
             '報導指出(cite index="1-1">某議員說可以買便當</cite>,另<cite index="2-3">某立委稱</cite>。'}]}
    r = fc.run_check([POST], client=FakeClient(text_msg(reply)), root=tmp_path)
    assert r["claims"][0]["explanation"] == "報導指出某議員說可以買便當,另某立委稱。"


def test_every_run_is_logged_with_cost(tmp_path):
    fc.run_check([POST], client=FakeClient(usage_msg(REPLY)), root=tmp_path)
    r = fc.run_check([POST], client=FakeClient(usage_msg(REPLY)), root=tmp_path)   # re-check
    assert r["cost_total_usd"] == pytest.approx(2 * 3.23)
    with pytest.raises(fc.FactCheckError):                                         # fails halfway
        fc.run_check([POST], client=FakeClient(
            NS(stop_reason="refusal", content=[], model="claude-sonnet-5",
               usage=usage_msg(REPLY).usage)), root=tmp_path)
    lines = [json.loads(l) for l in (tmp_path / fc.COSTS_FILE).read_text().splitlines()]
    assert [l["status"] for l in lines] == ["ok", "ok", "failed"]
    assert lines[2]["cost_usd"] == pytest.approx(3.23)                # partial usage still counted
    s = fc.cost_summary(tmp_path)
    assert s["runs"] == 3 and s["failed"] == 1 and s["total_usd"] == pytest.approx(3 * 3.23)


def test_cli_save_uses_shared_finalize(tmp_path, monkeypatch):
    from twmemokit import factcheck_cli as cli
    from twmemokit.posts import Post
    rec = lambda pid: Post(pid, f"https://t/{pid}", "a", "2026-10-16", "政治", "", "")
    monkeypatch.setattr(cli, "open_store", lambda cfg: NS(get=rec))
    f = tmp_path / "r.json"
    f.write_text(json.dumps({**REPLY, "post_ids": ["P1", "P2"], "event_title": "E",
                             "searches": ["q"], "fetches": ["https://x"], "images_checked": 1,
                             "summary": "無法確認：查無2026-10-18資料"}, ensure_ascii=False))
    cfg = NS(index_db="x")
    r = cli.save(cfg, f, root=tmp_path)
    assert r["via"] == "claude-code" and r["usage"] == {"cost_usd": 0}
    assert r["summary"] == "無法確認：查無 2026-10-18 資料" and fc.UNCONFIRMED in r["tags"]
    assert r["fetches"] == [{"url": "https://x", "ok": True, "error": None}]
    line = json.loads((tmp_path / fc.COSTS_FILE).read_text().splitlines()[-1])
    assert line["via"] == "claude-code" and line["cost_usd"] == 0


def _cli_save(tmp_path, monkeypatch, **report):
    from twmemokit import factcheck_cli as cli
    from twmemokit.posts import Post
    rec = lambda pid: Post(pid, f"https://t/{pid}", "a", "2026-10-16", "政治", "", "")
    monkeypatch.setattr(cli, "open_store", lambda cfg: NS(get=rec))
    f = tmp_path / "r.json"
    f.write_text(json.dumps({**REPLY, "post_ids": ["P1", "P2"], **report}, ensure_ascii=False))
    return cli.save(NS(index_db="x"), f, root=tmp_path)


def test_cli_save_keeps_said(tmp_path, monkeypatch):
    r = _cli_save(tmp_path, monkeypatch, post_verdicts=[
        {"post_id": "P1", "verdict_tag": "錯誤", "note": "n", "said": "  虛構市長說預算砍半 "},
        {"post_id": "P2", "verdict_tag": "事件屬實", "note": "", "said": "   "}])         # blank: left out
    assert r["post_verdicts"] == {
        "P1": {"verdict_tag": "錯誤", "color": "red", "note": "n", "said": "虛構市長說預算砍半"},
        "P2": {"verdict_tag": "事件屬實", "color": "green", "note": ""}}
    assert fc.load_report(r["report_id"], tmp_path)["post_verdicts"]["P1"]["said"] == "虛構市長說預算砍半"


def test_cli_save_accepts_saved_dict_form(tmp_path, monkeypatch):
    r = _cli_save(tmp_path, monkeypatch, post_verdicts={
        "P1": {"verdict_tag": "缺乏脈絡", "color": "gray", "note": "n", "said": "某區要蓋焚化爐"},
        "P2": {"verdict_tag": "事件屬實", "note": ""}})
    assert r["post_verdicts"] == {
        "P1": {"verdict_tag": "缺乏脈絡", "color": "orange", "note": "n", "said": "某區要蓋焚化爐"},
        "P2": {"verdict_tag": "事件屬實", "color": "green", "note": ""}}


def test_post_verdicts_bad_entries_warn_and_bad_type_raises(caplog):
    got = fc.clean_post_verdicts({"P1": {"verdict_tag": "亂寫"}, "OTHER": {"verdict_tag": "錯誤"}}, ["P1", "P2"])
    assert got == {}
    assert "'亂寫'" in caplog.text and "'OTHER'" in caplog.text
    with pytest.raises(ValueError, match="post_verdicts"):
        fc.clean_post_verdicts("P1 錯誤", ["P1", "P2"])


def test_cli_save_rejects_bad_main_tag(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="'大概對'.*事件屬實"):
        _cli_save(tmp_path, monkeypatch, verdict_tag="大概對")
    assert fc.load_report(fc.report_id(["P1", "P2"]), tmp_path) is None          # nothing saved


def test_api_bad_main_tag_is_warned(tmp_path, caplog):
    r = fc.run_check([POST], client=FakeClient(text_msg({**REPLY, "verdict_tag": "大概對"})), root=tmp_path)
    assert r["verdict_tag"] == "無法確認" and "'大概對'" in caplog.text


def test_cli_save_refuses_a_report_with_a_lint_problem(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="陸配"):          # the profile's banned word, as lint_text would flag it
        _cli_save(tmp_path, monkeypatch, summary="事件屬實：示範市陸配補助增加。")
    assert fc.load_report(fc.report_id(["P1", "P2"]), tmp_path) is None          # nothing saved
