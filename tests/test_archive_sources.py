import json

from twmemokit import settings
from twmemokit.tools import archive_sources as arc


def run(tmp_path, monkeypatch, urls, snapshots, saves, submit=True):
    looked, saved = [], []
    monkeypatch.setattr(settings, "_cached", lambda: {"archive": {"submit": submit}})
    monkeypatch.setattr(arc, "existing", lambda u: looked.append(u) or snapshots.get(u, ""))
    monkeypatch.setattr(arc, "wayback", lambda u, check=True: saved.append(u) or saves.get(u, ("", "save failed: HTTP 520")))
    monkeypatch.setattr(arc.time, "sleep", lambda s: None)
    monkeypatch.setattr(arc, "_ia_auth", lambda: "")                         # anonymous Save Page Now
    out = tmp_path / "results.json"
    results = json.loads(out.read_text()) if out.exists() else []
    seen = {r["url"] for r in results}
    arc.lookup_and_save([u for u in urls if u not in seen], results, seen, out, 0, 0)
    return looked, saved, json.loads(out.read_text()), json.loads(out.with_suffix(".pending.json").read_text())


def test_resume_skips_lookups_and_gives_up_on_unreachable_sites(tmp_path, monkeypatch):
    urls = ["a", "b", "c"]
    looked, saved, res, pend = run(tmp_path, monkeypatch, urls, {"a": "https://web.archive.org/web/1/a"},
                                   {"b": ("https://web.archive.org/web/2/b", "saved")})
    assert looked == urls and saved == ["b", "c"]
    assert {r["url"] for r in res} == {"a", "b"} and pend == {"c": {"failed": 1}}
    looked, saved, res, pend = run(tmp_path, monkeypatch, urls, {}, {})       # resume: c is not looked up again
    assert looked == [] and saved == ["c"] and pend == {"c": {"failed": 2}}
    looked, saved, res, pend = run(tmp_path, monkeypatch, urls, {}, {})       # failed twice: left alone
    assert looked == [] and saved == []


def test_stops_when_save_page_now_refuses_everything(tmp_path, monkeypatch):
    urls = [f"https://site{i}.example/a" for i in range(12)]
    pend = {u: {"failed": 0} for u in urls}
    (tmp_path / "results.pending.json").write_text(json.dumps(pend))
    looked, saved, res, pend = run(tmp_path, monkeypatch, urls, {}, {})       # every save: HTTP 520
    assert len(saved) == 8                                                    # stopped after 8 in a row
    assert all(v["failed"] == 0 for v in pend.values())                       # and none counted against the sites


def test_account_saves_in_parallel_and_counts_failures(tmp_path, monkeypatch):
    urls = [f"https://site{i}.example/a" for i in range(5)]
    (tmp_path / "results.pending.json").write_text(json.dumps({u: {"failed": 0} for u in urls}))
    monkeypatch.setattr(arc, "existing", lambda u: "")
    monkeypatch.setattr(arc, "_ia_auth", lambda: "LOW k:s")
    monkeypatch.setattr(arc.time, "sleep", lambda s: None)
    ok = {urls[0], urls[2]}
    monkeypatch.setattr(arc, "spn2", lambda u, auth: (f"https://web.archive.org/web/1/{u}", "saved") if u in ok
                        else ("", "save failed: error:invalid-host-resolution"))
    out = tmp_path / "results.json"
    arc.lookup_and_save(urls, [], set(), out, 0, 0)
    res = json.loads(out.read_text()); pend = json.loads(out.with_suffix(".pending.json").read_text())
    assert {r["url"] for r in res} == ok
    assert set(pend) == set(urls) - ok and all(v["failed"] == 1 for v in pend.values())


def test_archive_side_errors_do_not_count_against_the_site(tmp_path, monkeypatch):
    urls = ["https://a.example/1", "https://b.example/2"]
    (tmp_path / "results.pending.json").write_text(json.dumps({u: {"failed": 0} for u in urls}))
    monkeypatch.setattr(arc, "existing", lambda u: "")
    monkeypatch.setattr(arc, "_ia_auth", lambda: "LOW k:s")
    monkeypatch.setattr(arc.time, "sleep", lambda s: None)
    monkeypatch.setattr(arc, "spn2", lambda u, auth: ("", "save failed: error:gateway-timeout") if "a." in u
                        else ("", "save failed: error:not-found"))
    out = tmp_path / "results.json"
    arc.lookup_and_save(urls, [], set(), out, 0, 0)
    pend = json.loads(out.with_suffix(".pending.json").read_text())
    assert pend == {urls[0]: {"failed": 0}, urls[1]: {"failed": 1}}


def test_without_submit_missing_sources_are_only_reported(tmp_path, monkeypatch, capsys):
    looked, saved, res, pend = run(tmp_path, monkeypatch, ["a", "b"], {"a": "https://web.archive.org/web/1/a"}, {}, submit=False)
    assert looked == ["a", "b"] and saved == [] and [r["url"] for r in res] == ["a"]
    assert "archive.submit is off: 1 source(s)" in capsys.readouterr().out


def test_social_posts_are_never_sent_to_archive_org():
    from twmemokit.tools.archive_sources import SOCIAL
    for u in ("https://www.threads.com/@example_user/post/EX01", "https://www.instagram.com/p/EX", "https://www.facebook.com/x/posts/1",
              "https://x.com/example/status/1", "https://twitter.com/example/status/1"):
        assert SOCIAL.search(u), u
    for u in ("https://www.cna.com.tw/news/1", "https://www.example.gov.tw/x", "https://www.netflix.com/title/1"):
        assert not SOCIAL.search(u), u


def test_status_file_counts_server_errors_while_a_run_goes(tmp_path, monkeypatch, capsys):
    import os
    urls = ["a.example/1", "b.example/2", "c.example/3"]
    out = tmp_path / "results.json"
    monkeypatch.setattr(arc, "_status_file", None)                          # restored after the test: no status file
    arc.status_start(out, len(urls))
    run(tmp_path, monkeypatch, urls, {urls[0]: "https://web.archive.org/web/1/a"},
        {urls[1]: ("", "save failed: HTTP 503"), urls[2]: ("", "save failed: service-unavailable")})
    st = json.loads(out.with_suffix(".status.json").read_text())
    assert st["checked"] == 3 and st["existing"] == 1 and st["save_failed"] == 2 and st["pid"] == os.getpid()
    assert st["errors"] == {"HTTP 503": 2}                                     # 「service-unavailable」 is a 503 too
    assert [e["url"] for e in st["last_errors"]] == urls[1:]
    assert "archive.org HTTP 503 (save)" in capsys.readouterr().out            # each 5xx is printed as it happens
    shown = arc.show_status(out)
    assert shown.startswith("running") and "server errors (5xx): 2" in shown and "HTTP 503 ×2" in shown


def test_status_says_when_a_run_ended_without_finishing(tmp_path):
    out = tmp_path / "results.json"
    out.with_suffix(".status.json").write_text(json.dumps({"state": "running", "pid": 999999999, "errors": {}}))
    assert arc.show_status(out).startswith("ended without finishing")
    assert arc.show_status(tmp_path / "none.json").startswith("no status file")


def test_error_kinds():
    assert arc._kind("save failed: HTTP 520") == "HTTP 520"
    assert arc._kind("save failed: gateway-timeout") == "HTTP 504"
    assert arc._kind("save failed: TimeoutError: timed out") == "timeout"
    assert arc._kind("save failed: error:unknown") == "other"
