

def test_security_headers_hash_every_inline_script(tmp_path):
    import base64, hashlib
    from twmemokit.facts_export import _security_headers
    (tmp_path / "a.html").write_text('<script>let t = 1;</script><script src="x.js"></script><img onerror="this.remove()">'
                                     '<script type="application/ld+json">{}</script>', encoding="utf-8")
    _security_headers(tmp_path)
    h = (tmp_path / "_headers").read_text(encoding="utf-8")
    sha = lambda t: "'sha256-" + base64.b64encode(hashlib.sha256(t.encode()).digest()).decode() + "'"
    assert sha("let t = 1;") in h and sha("this.remove()") in h and "'unsafe-hashes'" in h
    assert "'unsafe-inline'" not in h.split("script-src")[1].split(";")[0]          # scripts: hashes only
    for k in ("frame-ancestors 'none'", "X-Frame-Options: DENY", "X-Content-Type-Options: nosniff", "Referrer-Policy"):
        assert k in h


def test_kit_script_has_no_internal_code():
    """The 敏感度, 待人工審 and 公開版隱藏 tools live in a site's own *.internal.* files, not in
    the kit's facts.js / facts.css; strip_internal still guards anything marked internal."""
    import pytest
    from twmemokit.facts_export import INTERNAL_WORDS, TextLintError, strip_internal
    from twmemokit.web import FACTS_DIR
    for name in ("facts.js", "facts.css"):
        text = (FACTS_DIR / name).read_text(encoding="utf-8")
        assert not INTERNAL_WORDS.search(text) and strip_internal(text) == text
    assert strip_internal('a/*<internal="">*/b/*</internal>*/c') == 'a""c'
    with pytest.raises(TextLintError):
        strip_internal("const x = '待人工審';")
