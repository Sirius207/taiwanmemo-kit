import json
import twmemokit.ocr as ocr_mod
import pytest
from twmemokit.ocr import ocr_post_images


@pytest.fixture(autouse=True)
def vision_installed(monkeypatch):
    """The OCR call itself is faked below, so these run without macOS Vision (the ocr-mac extra)."""
    monkeypatch.setattr(ocr_mod, "available", lambda: True)


def test_ocr_post_images_caches_and_is_idempotent(tmp_path, monkeypatch):
    post_dir = tmp_path / "DABC123"
    post_dir.mkdir()
    (post_dir / "01.jpg").write_bytes(b"fake")
    (post_dir / "02.jpg").write_bytes(b"fake")

    calls = []

    def fake_ocr_image(path, languages=("zh-Hant", "en")):
        calls.append(path.name)
        return f"text-of-{path.name}"

    monkeypatch.setattr(ocr_mod, "ocr_image", fake_ocr_image)

    first = ocr_post_images(post_dir)
    assert first == {"01.jpg": "text-of-01.jpg", "02.jpg": "text-of-02.jpg"}
    assert sorted(calls) == ["01.jpg", "02.jpg"]

    cache = json.loads((post_dir / "ocr.json").read_text(encoding="utf-8"))
    assert cache == first

    calls.clear()
    second = ocr_post_images(post_dir)
    assert second == first
    assert calls == []


def test_ocr_post_images_only_ocrs_new_images(tmp_path, monkeypatch):
    post_dir = tmp_path / "DXYZ"
    post_dir.mkdir()
    (post_dir / "01.jpg").write_bytes(b"fake")
    (post_dir / "ocr.json").write_text('{"01.jpg": "cached"}', encoding="utf-8")
    (post_dir / "02.jpg").write_bytes(b"fake")

    monkeypatch.setattr(ocr_mod, "ocr_image", lambda path, languages=("zh-Hant", "en"): "fresh")
    result = ocr_post_images(post_dir)
    assert result == {"01.jpg": "cached", "02.jpg": "fresh"}


def test_ocr_post_images_recovers_from_corrupt_cache(tmp_path, monkeypatch):
    post_dir = tmp_path / "DCORRUPT"
    post_dir.mkdir()
    (post_dir / "01.jpg").write_bytes(b"fake")
    (post_dir / "ocr.json").write_text("{not json", encoding="utf-8")

    monkeypatch.setattr(ocr_mod, "ocr_image", lambda path, languages=("zh-Hant", "en"): "recovered")
    result = ocr_post_images(post_dir)
    assert result == {"01.jpg": "recovered"}

    cache = json.loads((post_dir / "ocr.json").read_text(encoding="utf-8"))
    assert cache == result


def test_ocr_screenshot_caches_under_screenshot_key(tmp_path, monkeypatch):
    import json
    import twmemokit.ocr as ocr_mod
    (tmp_path / "screenshot.jpg").write_bytes(b"x")
    (tmp_path / "ocr.json").write_text(json.dumps({"01.jpg": "舊"}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(ocr_mod, "ocr_image", lambda p: calls.append(p.name) or "截圖文字")
    assert ocr_mod.ocr_screenshot(tmp_path) == "截圖文字"
    assert ocr_mod.ocr_screenshot(tmp_path) == "截圖文字" and calls == ["screenshot.jpg"]
    assert json.loads((tmp_path / "ocr.json").read_text(encoding="utf-8")) == {
        "01.jpg": "舊", "screenshot.jpg": "截圖文字"}
    assert ocr_mod.ocr_screenshot(tmp_path / "nope") == ""


def test_without_vision_images_are_skipped_not_cached(tmp_path, monkeypatch):
    import json
    from twmemokit import ocr as ocr_mod
    (tmp_path / "01.jpg").write_bytes(b"x")
    (tmp_path / "ocr.json").write_text(json.dumps({"02.jpg": "cached"}), encoding="utf-8")
    (tmp_path / "02.jpg").write_bytes(b"x")
    monkeypatch.setattr(ocr_mod, "available", lambda: False)
    monkeypatch.setattr(ocr_mod, "ocr_image", lambda p: (_ for _ in ()).throw(AssertionError("must not run")))
    assert ocr_mod.ocr_post_images(tmp_path) == {"02.jpg": "cached"}
    assert json.loads((tmp_path / "ocr.json").read_text(encoding="utf-8")) == {"02.jpg": "cached"}   # 01 left for later
