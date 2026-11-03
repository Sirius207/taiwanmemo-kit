from twmemokit.attachments import SCREENSHOT_NAME, post_image_files


def test_post_image_files_excludes_screenshot(tmp_path):
    d = tmp_path / "DVB7jH4k4pu"
    d.mkdir()
    for name in ("02.jpg", "01.jpg", SCREENSHOT_NAME, "ocr.json"):
        (d / name).write_bytes(b"x")
    assert [p.name for p in post_image_files(d)] == ["01.jpg", "02.jpg"]


def test_post_image_files_missing_dir(tmp_path):
    assert post_image_files(tmp_path / "nope") == []
