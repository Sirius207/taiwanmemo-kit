import yaml

from twmemokit import people as pp
from twmemokit.people import load_people, party_at

PEOPLE = """
- name: "羅正雄"
  aliases: ["羅縣長"]
  kind: 人物
  affiliations:
    - {party: "國民黨", role: "示範縣長", from: "2010-12-25", to: "2018-12-25"}
    - {party: "國民黨", role: "立委", from: "2024-02-01", to: null}
- name: "郭承恩"
  kind: 人物
  affiliations:
    - {party: "無黨籍", role: "示範市長", from: "2014-12-25", to: "2019-06-30"}
    - {party: "民進黨", role: "立委", from: "2019-07-01", to: null}
- name: "國台辦"
  kind: 機構
  party: "中國官方"
"""


def test_party_at_uses_the_affiliation_in_force_on_the_date(tmp_path):
    (tmp_path / "p.yaml").write_text(PEOPLE, encoding="utf-8")
    people, _ = load_people(tmp_path / "p.yaml")
    kuo = people["郭承恩"]
    assert party_at(kuo, "2016-05-01") == ("無黨籍", "示範市長")
    assert party_at(kuo, "2025-01-01") == ("民進黨", "立委")
    assert party_at(kuo, "") == ("民進黨", "立委")                 # no date → latest
    assert party_at(people["羅正雄"], "2020-01-01") == ("國民黨", "立委")  # gap → latest
    assert party_at(people["國台辦"], "2025-01-01") == ("中國官方", None)


def test_merge_roster_keeps_hand_fields_and_appends_new_names(tmp_path):
    people = tmp_path / "people.yaml"
    people.write_text('# 註解\n- name: "高志遠"\n  aliases: ["高市長"]\n  kind: 人物\n'
                      '  affiliations:\n    - {party: "國民黨", role: "示範市長", from: "2022-12-25", to: null}\n'
                      '  claims: 1\n  needs_review: false\n', encoding="utf-8")
    reps = {"r": {"post_ids": ["A"], "claims": [
        {"subjects": [{"name": "高市長", "role": "行為者"}, {"name": "國民黨團", "role": "被提及"},
                      {"name": "王小明", "role": "被提及"}]},
        {"subjects": [{"name": "高志遠", "role": "行為者"}]}]}}
    assert pp.merge_roster(reps, people) == (2, 1)
    text = people.read_text(encoding="utf-8")
    assert text.startswith("# 註解")
    e = {x["name"]: x for x in yaml.safe_load(text)}
    assert e["高志遠"]["claims"] == 2 and e["高志遠"]["needs_review"] is False
    assert e["高志遠"]["affiliations"][0]["party"] == "國民黨"
    assert e["國民黨團"] == {"name": "國民黨團", "kind": "機構", "party": "國民黨", "claims": 1,
                          "needs_review": True}
    assert e["王小明"]["kind"] == "人物" and e["王小明"]["affiliations"] == []


def test_merge_roster_skips_role_words_and_redaction_labels(tmp_path, monkeypatch):
    redact = tmp_path / "public-redact.txt"
    redact.write_text("# comment\n陳小華 | 示範公司前董事長 | 前?董事長\n李阿明 | 主嫌 |\n", encoding="utf-8")
    monkeypatch.setattr(pp.paths, "REDACT", redact)
    people = tmp_path / "people.yaml"
    people.write_text('- name: "被害人"\n  kind: 人物\n  claims: 0\n', encoding="utf-8")   # hand-added stays
    reps = {"r": {"post_ids": ["A"], "claims": [{"subjects": [
        {"name": "示範公司前董事長", "role": "行為者"},     # a public-redact replacement label
        {"name": "主嫌", "role": "行為者"},                 # a role word in the profile list
        {"name": "一名罷工發起人", "role": "行為者"},       # a description by prefix
        {"name": "示範湖命案死者父親", "role": "被提及"},   # a description by suffix
        {"name": "被害人", "role": "被提及"},
        {"name": "張志明", "role": "被提及"}]}]}}
    skip = pp.skip_rule()
    assert "示範公司前董事長" in skip[0] and "主嫌" in skip[0] and "一名" in skip[1] and "父親" in skip[2]
    assert not pp.is_label("張志明", skip) and not pp.is_label("示範工會", skip)
    assert pp.merge_roster(reps, people) == (1, 1)
    e = {x["name"]: x for x in yaml.safe_load(people.read_text(encoding="utf-8"))}
    assert set(e) == {"被害人", "張志明"} and e["被害人"]["claims"] == 1
