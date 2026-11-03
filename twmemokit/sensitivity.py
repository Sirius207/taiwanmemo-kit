"""敏感度 (internal page only): how much harm a mistake in a fact or a report could do, 1–5, and why.

Ten categories from the legal-risk review (principles §8.11): each found by keywords, fields or verdicts, each
with a base level. A fact's or report's score is its highest category level, plus one when (a) a judicial fact
rests on no A-tier source (§3.5), (b) a claim about a named person in a high category is judged wrong or
unsupported, or (c) three or more high categories meet. Scores order the human review (§8.9); they are never
shown on the public page. Crime and accusation words about a named person score 5 on their own: they are the
typical defamation case and are reviewed first.
"""
from __future__ import annotations

import re

from twmemokit import profile

# (key, label, base level, what it covers) — the order is the review order of §8.11
ELECTION_YEAR = str(profile.data("lint").get("election_day") or "")[:4]   # the profile's next election
CATS = [
    ("judicial", "司法案件", 3, "起訴、判決、偵辦、羈押、刑案用語；要有 A 級的判決書或檢察署新聞稿"),
    ("election", "選舉候選人", 3, f"{ELECTION_YEAR} 參選人（含尋求連任的首長）、罷免與公投對象；選罷法 §104 處罰意圖使人當選或不當選而散布不實"),
    ("label", "身分標籤", 4, "網軍、側翼、同路人、境外勢力、代理人、假帳號等沒有司法認定的身分指控"),
    ("money", "錢與利益", 3, "補助、標案、採購、政治獻金、薪資、利益輸送、親屬關係；數字寫錯會被讀成暗示貪污"),
    ("quote", "引述言論", 2, "某人說了什麼：引語、時間、脈絡，以及是本人還是幕僚、黨團說的"),
    ("cause", "因果責任", 3, "「A 造成 B」「某官員導致」這類追究責任的句子（§3.3.1）"),
    ("business", "公司店家產品", 3, "公司、廠商、店家、品牌、食安；刑法 §313 妨害信用"),
    ("followup", "後續可能改變", 2, "標示後續已改變或事件發展中、案件未定讞、法案未完成；要定期回頭查"),
    ("source", "來源待確認", 2, "沒有來源、只有 D 級或只有一家媒體、確定的判定沒有附證據；AI 附錯來源最傷「合理查證」"),
    ("privacy", "個資隱私", 3, "被害人、未成年、自殺與死亡、健康、性犯罪；內容正確也可能違反個資法（§9）"),
]
LABEL = {k: lbl for k, lbl, _, _ in CATS}
LEVEL = {k: lv for k, _, lv, _ in CATS}
HIGH = {"judicial", "election", "label", "money", "cause", "business", "privacy"}
NAMED = {"judicial", "election", "label", "money"}       # categories where a wrong claim names someone

JUDICIAL = re.compile(r"起訴|判決|判刑|判處|定讞|有罪|無罪|不起訴|緩起訴|羈押|收押|交保|通緝|偵辦|約談|搜索|地檢署|檢方|檢察官|"
                      r"一審|二審|三審|更審|他字案|提告|自訴|貪污|貪汙|收賄|行賄|詐騙|詐欺|洗錢|背信|侵占|偽造文書|圖利|性侵|猥褻|"
                      r"殺人|毒品|共諜|間諜|洩密|外患|叛國|賄選|涉案|涉嫌|嫌犯|被告")
LABELS = re.compile(r"網軍|側翼|同路人|境外勢力|在地協力|中共代理人|中共打手|五毛|1450|假帳號|水軍|收錢|拿錢|領錢|舔共|賣台(?![式灣菜])|"
                    r"台奸|紅統|白手套")
MONEY = re.compile(r"補助|補貼|標案|招標|得標|採購|政治獻金|獻金|捐款|薪資|月薪|年薪|薪水|津貼|酬勞|利益輸送|回扣|圖利|"
                   r"親屬|姻親|助理費|公費|財產申報")
QUOTE = re.compile(r"[說稱表示批評質疑指出強調回應坦言直言痛批喊話嗆]\S{0,3}「|「[^」]{4,}」[，,]?\S{0,6}[說稱表示]")
CAUSE = re.compile(r"導致|造成|害死|致死|致使|釀成|肇因|究責|害得|使得.{0,10}(?:死亡|受傷|延誤|損失)|因.{0,12}(?:而死|身亡|死亡)")
BUSINESS = re.compile(r"公司|企業|廠商|業者|店家|餐廳|品牌|食安|產品|藥廠|建商|團膳|製造商|通路商")
FOLLOWUP_TAGS = {"後續已改變", "事件發展中"}
UNSETTLED = re.compile(r"起訴|一審|二審|上訴|偵辦|偵查|羈押|交保|他字案|審理中|調查中|尚未判決|未定讞|發回")
PRIVACY = re.compile(r"被害人|受害者|未成年|幼童|幼兒(?!園)|兒少(?!法|福利|政策|預算)|學童|自殺|輕生|墜樓|遇害|性侵|猥褻|性騷|性剝削|罹癌|病逝|精神疾病|HIV|遺體")
# crime and accusation words: one wrong word here (起訴 written as 判決有罪, 一審 as 定讞) is the typical defamation
# case, so a named person with any of these scores 5 and is reviewed first (§8.9)
CRIME = re.compile(r"起訴|判決有罪|判刑|判處|定讞|羈押|收押|通緝|涉嫌|涉案|被告|偵辦|約談|搜索|貪污|貪汙|收賄|行賄|詐欺|洗錢|背信|"
                   r"侵占|偽造|圖利|賄選|共諜|洩密|外患|叛國")      # case stages and accusations, not topic words (毒品, 性侵)
MINOR_OR_SUICIDE = re.compile(r"未成年|幼童|兒少|學童|國小|國中|自殺|輕生|墜樓|性侵|猥褻|性剝削")
WRONG = {"錯誤", "部分錯誤", "證據不足"}
FIRM = {"正確", "數據正確", "事件屬實", "確實說過", "政策屬實", "大致屬實"}
A_TIERS = {"A"}


def _hit(rx: re.Pattern, text: str) -> str:
    m = rx.search(text)
    return m.group(0) if m else ""


# a court or prosecutor step that has happened (principles §3.5): a firm verdict on it needs an A-tier record
# (judgment, ruling, prosecutors' press release); threats to sue or crime topics alone don't count
CASE_STAGE = re.compile(r"起訴|不起訴|緩起訴|求刑|判決|判刑|判處|宣判|定讞|改判|無罪|有罪|羈押|聲押|收押|通緝|偵結|"
                        r"一審|二審|三審|更一審|更審|上訴駁回|裁定|搜索|約談|到案|移送法辦")
# steps that leave no public official document (§3.5): a complaint registered as 他字案, an internal 簽結, a bail
# amount. They need a B-tier source or two independent general-media reports instead, written as 「據〇〇報導」;
# courtroom events (an admission in court, a delayed verdict) are marked by hand with `no_official_record`
NO_RECORD = re.compile(r"他字案|簽結|交保|具保")

# a court case abroad (a US federal case, Hong Kong national security, a PRC court): an error there hurts no one in
# Taiwan's courts or politics, so it scores low and needs no Taiwanese judgment. Foreign only when
# nothing points to Taiwan: a 共諜 case prosecuted here mentions 中國 but also a prosecutors' office, a law or a title.
FOREIGN = re.compile(r"美國|美方|司法部|聯邦|FBI|日本|南韓|韓國|英國|德國|法國|澳洲|加拿大|新加坡|馬來西亞|泰國|越南|菲律賓|"
                     r"印尼|印度|俄羅斯|俄國|烏克蘭|歐盟|香港|澳門|中國|大陸|北京|上海|廣州|深圳|中共|公安|國安廳|國家安全部|"
                     r"人民法院|人民檢察院|國安處|緬甸|柬埔寨")
DOMESTIC = re.compile(r"地檢|地方法院|地院|高等法院|高分院|最高法院|高檢|最高檢|特偵組|調查局|廉政署|憲法法庭|大法官|監察院|"
                      r"北檢|中檢|雄檢|橋檢|桃檢|竹檢|士檢|新北檢|國民法官|反滲透法|國安法|國家安全法|兩岸條例|臺灣|台灣|中配|"
                      r"條例|易科罰金|褫奪公權|返台|來台|赴台|在台|台澎|台獨|二二八|白色恐怖|戒嚴|軍法|國防部|國防醫學院|衛福部|法務部|內政部|"
                      r"移民署|海巡|陸委會|中研院|立委|議員|市長|縣長|鄉長|里長|民進黨|國民黨|民眾黨|時代力量|"
                      r"台北|臺北|新北|桃園|台中|臺中|台南|臺南|高雄|基隆|新竹|苗栗|彰化|南投|雲林|嘉義|屏東|宜蘭|花蓮|台東|臺東|澎湖|金門|馬祖")


# a case from 20 or more years ago (二二八, 白色恐怖, the 1990s): history, not a live accusation, and old cases have no
# online judgment or press release to find. By the years the text names; with no year, by the era.
HISTORY = re.compile(r"戡亂|動員戡亂|戒嚴時期|二二八事件|二二八期間|白色恐怖|日治|清治|美麗島事件|國民政府來台|匪諜")
YEAR = re.compile(r"(?<![\d,.])(19\d\d|20\d\d)(?=\s*年|-\d|/\d|\.\d{1,2}(?!\d))")   # a year, not 2,000 萬元


def historical_case(text: str, now_year: int | None = None) -> bool:
    """Every year the text names is 20 or more years ago, or it names no year but a historical era."""
    import datetime
    now_year = now_year or datetime.date.today().year
    years = [int(y) for y in YEAR.findall(text or "")]
    return max(years) <= now_year - 20 if years else bool(HISTORY.search(text or ""))


def foreign_case(text: str) -> bool:
    """A court or prosecutor step abroad, with nothing that points to Taiwan."""
    return bool(FOREIGN.search(text or "")) and not DOMESTIC.search(text or "")


# where judgments, rulings and prosecutors' releases are published: an A-tier link from one of these is an official
# judicial record whatever the claim's wording (「業者遭求重刑」 has no case-step word but its source is the indictment)
COURT_HOSTS = re.compile(r"(?:^|\.)(?:judicial\.gov\.tw|moj\.gov\.tw|justice\.gov|cy\.gov\.tw|mjib\.gov\.tw)$")


NOT_RECORDS = {"law.moj.gov.tw", "mojlaw.moj.gov.tw", "www.moj.gov.tw", "moj.gov.tw"}   # law texts and the ministry itself


def official_record(url: str) -> bool:
    """A judgment, ruling or release by a court, prosecutor, 調查局 or the Control Yuan."""
    from urllib.parse import urlparse
    host = urlparse(url or "").hostname or ""
    return bool(COURT_HOSTS.search(host)) and host not in NOT_RECORDS


def no_record_text(text: str) -> bool:
    """A judicial step that leaves no public official document (他字案, 簽結, bail), §3.5."""
    return bool(NO_RECORD.search(text or ""))


def judicial_text(text: str) -> bool:
    """Whether a text states a court or prosecutor step (principles §3.5): the lint's A-source rule."""
    return bool(CASE_STAGE.search(text or ""))


def score(texts: list[str], *, named: bool, candidate: bool, campaign: bool, kind: str = "", tags=(),
          tiers=(), verdicts=(), unsourced_firm: bool = False, needs_sources: str = "", followup: bool = False,
          judicial_a: bool | None = None, waived: bool = False) -> dict:
    """{"score": 1–5, "cats": [{"k", "label", "why"}], "plus": [reasons for +1]} from the text and fields of a
    fact or a report. `named`: a named public figure is among the actors; `candidate`/`campaign`: an actor is a
    2026 candidate / the fact falls in the campaign period. `judicial_a`: an A-tier source sits on a claim that states a
    court or prosecutor step (judgment, ruling, prosecutors' release); when not given, any A-tier source counts.
    `waived`: every judicial claim behind it is a step with no public document (`no_official_record`, `judicial_exempt`)."""
    t = "\n".join(x for x in texts if x)
    why: dict[str, str] = {}
    if kind == "司法" or (w := _hit(JUDICIAL, t)):
        why["judicial"] = "類型：司法" if kind == "司法" else f"「{w}」"
    if candidate:
        why["election"] = f"{ELECTION_YEAR} 參選人" + ("（選戰期間）" if campaign else "")
    elif w := _hit(re.compile(r"罷免|公投|參選|候選人|選舉"), t):
        why["election"] = f"「{w}」"
    if w := _hit(LABELS, t):
        why["label"] = f"「{w}」"
    if w := _hit(MONEY, t):
        why["money"] = f"「{w}」"
    if kind == "言論" or "確實說過" in verdicts or (w := _hit(QUOTE, t)):
        why["quote"] = "類型：言論" if kind == "言論" else "判定：確實說過" if "確實說過" in verdicts else "引語"
    if w := _hit(CAUSE, t):
        why["cause"] = f"「{w}」"
    if w := _hit(BUSINESS, t):
        why["business"] = f"「{w}」"
    fu = [x for x in tags if x in FOLLOWUP_TAGS]
    if fu or followup or ("judicial" in why and (w := _hit(UNSETTLED, t))):
        why["followup"] = "、".join(fu) or ("法案未完成" if followup else f"案件未定讞（「{w}」）")
    src = {"none": "沒有來源", "d_only": "只有 D 級參考", "single": "只有一家一般媒體"}.get(needs_sources, "")
    if src or unsourced_firm:
        why["source"] = src or "確定的判定沒有附證據"
    if w := _hit(PRIVACY, t):
        why["privacy"] = f"「{w}」"
    historical = "judicial" in why and historical_case(t)
    foreign = "judicial" in why and not historical and foreign_case(t)
    if foreign:
        why["judicial"] += "（國外案件）"
    if historical:
        why["judicial"] += "（歷史案件）"
    level = {k: LEVEL[k] for k in why}
    if foreign or historical:
        level["judicial"] = 2                   # abroad or 20+ years ago: low risk, no named-person escalation, no A-tier requirement
    if "election" in level and campaign:
        level["election"] = 4
    if "judicial" in level and named and not foreign and not historical and (w := _hit(CRIME, t)):
        level["judicial"] = 5
        why["judicial"] = f"具名人物＋「{w}」"
    if "privacy" in level and MINOR_OR_SUICIDE.search(t):
        level["privacy"] = 4
    plus = []
    has_a = bool(set(tiers) & A_TIERS) if judicial_a is None else judicial_a
    # an official record exists only once a court or prosecutors act (起訴, 判決, 羈押…); a complaint filed (提告),
    # a crime word or a prosecutors' office named alone leaves nothing official to find (§3.5)
    needs_official = "judicial" in why and bool(CASE_STAGE.search(t)) and not waived and not foreign and not historical
    if needs_official and not has_a:
        plus.append("司法案件沒有 A 級來源")
    if named and set(verdicts) & WRONG and set(why) & NAMED:
        plus.append("具名人物的主張被判錯或證據不足")
    if len(set(why) & HIGH) >= 3:
        plus.append("三類以上高風險")
    s = min(5, max(level.values(), default=1) + (1 if plus else 0))
    cats = [{"k": k, "label": LABEL[k], "level": level[k], "why": why[k]} for k, *_ in CATS if k in why]
    out = {"score": s, "cats": cats, "plus": plus}
    if historical:
        out["historical"] = True            # 歷史案件（20 年以上） in the internal filter; no official record to find
    elif foreign:
        out["foreign"] = True               # 國外司法案件 in the internal filter
    elif "judicial" in why and has_a:
        out["official"] = True              # a judgment or prosecutors' release is attached: shown as 有官方來源
    elif needs_official:
        out["needs_official"] = True        # 司法案件沒有官方來源 in the internal filter
    elif "judicial" in why and (waived or NO_RECORD.search(t)):
        out["no_record"] = True             # 不會有官方文件: 他字案, 簽結, bail, courtroom events
    return out
