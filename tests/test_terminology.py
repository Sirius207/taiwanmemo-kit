from twmemokit.enrich import build_enrich_prompt
from twmemokit.terminology import TERMS, variants
from twmemokit.timeline_llm import group_batch
from twmemokit.timeline_select import PostInput


def test_variants_cover_both_forms_inside_longer_terms():
    assert variants("中配") == ["中配", "陸配"]
    assert variants("陸配參政") == ["陸配參政", "中配參政"]
    assert variants("某某城") == ["某某城"]


def test_every_text_generating_prompt_carries_the_terms_rule():
    from types import SimpleNamespace as NS
    from twmemokit import classify, timeline_llm
    assert TERMS in build_enrich_prompt("主文", "", "繁體中文")
    assert TERMS in classify.build_prompt([NS(post_id="P", username="a", posted_at="2026-01-01", caption="主文", ocr_text="")])
    seen = {}
    timeline_llm_call = timeline_llm._call
    try:
        timeline_llm._call = lambda c, m, prompt: seen.setdefault("p", prompt) and {"events": []}
        group_batch("台北", [PostInput("A", "2026-01-01", "t", "s", "c", "", "")], None, "m")
    finally:
        timeline_llm._call = timeline_llm_call
    assert TERMS in seen["p"]
