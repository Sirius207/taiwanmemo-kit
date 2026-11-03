import json

import twmemokit.timeline_export as te


def _payload(cfg, shot_url):
    return {"cities": ["台北"], "lanes": [], "tree": [],
            "timelines": {"台北": {"events": [{"posts": [{"post_id": "A", "shot": shot_url("A")},
                                                         {"post_id": "B", "shot": shot_url("B")}]}]}}}


def test_export_writes_page_data_and_resized_shots(tmp_path, monkeypatch):
    att = tmp_path / "att"; (att / "A").mkdir(parents=True)
    (att / "A" / "screenshot.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(te, "timeline_payload", _payload)
    calls = []
    out = tmp_path / "site"
    te.export(cfg=None, attachments_dir=att, out_dir=out, screenshots=True,
              resize=lambda src, dst: calls.append((src.name, dst.name)) or dst.write_bytes(b"x"))
    assert (out / "index.html").exists() and (out / "timeline.js").exists()
    data = json.loads((out / "data" / "events.json").read_text(encoding="utf-8"))
    shots = [p["shot"] for p in data["timelines"]["台北"]["events"][0]["posts"]]
    assert shots == ["shots/A.jpg", None]                         # B has no screenshot
    assert calls == [("screenshot.jpg", "A.jpg")] and (out / "shots" / "A.jpg").exists()


def test_export_without_screenshots_has_no_images(tmp_path, monkeypatch):
    monkeypatch.setattr(te, "timeline_payload", _payload)
    out = tmp_path / "site"
    te.export(cfg=None, attachments_dir=tmp_path, out_dir=out, screenshots=False,
              resize=lambda s, d: None)
    data = json.loads((out / "data" / "events.json").read_text(encoding="utf-8"))
    assert all(p["shot"] is None for p in data["timelines"]["台北"]["events"][0]["posts"])
    assert not (out / "shots").exists()
