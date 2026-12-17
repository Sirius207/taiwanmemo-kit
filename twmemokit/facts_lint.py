"""Checks on reader-facing text (principles §6.0, §9): wording a reader cannot follow because it points
at our own workings — another report or post, an internal id, tooling — instead of saying the thing,
the profile's banned words (陸配: we write 中配), a D-tier outlet (twmemokit/evidence_tiers.D_DOMAINS) as the only basis of a verdict, leftovers, and verdict labels that disagree. Used three
ways: twmemokit/tools/lint_text.py scans the data and names the report and field to fix; the public export
refuses a payload that fails; and a placeholder post note is dropped from the page as a last guard.

RULES block the export. PRIVACY_RULES (patterns a person has to judge: a surname with a role, how someone
died, a school grade) gate the deploy through twmemokit/tools/privacy_lint.py with reviewed exceptions; named
kindergartens and 「該名」 without a referent are extra reminders from twmemokit/tools/lint_text.py --warn.

References inside the same report are fine (「見本報告前述主張」「同一報告中有貼文含影片」):
the report is shown as one unit. Quoted text (「」『』《》) is not checked: it is the post's or a
source's own wording."""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urlparse

from twmemokit import profile
from twmemokit.evidence_tiers import tier_for
from twmemokit.fact_points import hidden_public_hints, point_parts, points_text, timeline_hint
from twmemokit.terminology import BANNED
from twmemokit.sensitivity import judicial_text, no_record_text

QUOTED = re.compile(r"「[^「」]*」|『[^『』]*』|《[^》]*》|“[^”]*”")
RULES: list[tuple[str, re.Pattern]] = [
    ("其他報告", re.compile(r"(?<!意)見(?!本報告)[^，。；、「」\s]{0,8}(?:報告|分類)|見先前|本系列|分類已查|先前查證的|本次[一-鿿]{1,4}查核已")),
    ("其他貼文", re.compile(r"(?:^|[；，。（(])同(?:上|前)(?![年述日月期屆次])|前[兩三四幾]則|[上下]一則貼文"
                        r"|^同一?(?:份|張)?(?:名單|清單|圖卡|截圖)(?:截圖)?(?:$|[，；。])"
                        r"|第\s?[一二三四五六1-6]\s?則|貼文\s?[1-6](?![0-9０-９.\-~～–/年月日萬億%個件次人架艘名組處起分秒天度倍成元])")),
    ("內部編號", re.compile(r"\b(?:g|ev)-[0-9a-f]{6,}\b|#s\d+\b|[一-鿿]{1,4}-\d{3,4}(?!\d)"
                        r"|(?<![\d年./-])\d{4} ?事件|事件編號|報告編號")),
    *((b["word"], re.compile(b["pattern"])) for b in BANNED),   # the profile's banned words (taiwan_politics: 陸配 → 中配)
    ("標記殘留", re.compile(r"</?cite\b|cite index=|</?(?:b|i|br|span)>")),
    ("影片用語", re.compile(r"未下載|未看影片|(?<!本站)影片未檢視")),        # 「原貼文含影片，本站未檢視」
    ("內部用語", re.compile(r"OCR|搜尋次數|次數上限|次數限制|信心(?:為|程度)|查核端|我方|未開原文|頁面截圖判讀"
                        # backfill notes left in a public search trail (「WebSearch 找來源（屬實類判定沒有附任何來源）：…」)
                        r"|WebSearch ?找來源|屬實類判定沒有附任何來源")),
    # a source parenthesis that closes a sentence (「…（自由時報、中時）。」); lists of outlets and 「衛廣法（中天）」 are not citations
    # a source parenthesis made only of D-tier outlets (「…（工商時報）。」) — with other outlets it is corroborated
    ("D級當判定依據", re.compile(r"[（(]\s*(?:(?:中時|中天|中國時報|旺得富|旺報|工商時報|工商|CTWANT|周刊王|大紀元|新唐人|看中國|人民報|芋傳媒|台灣放送)(?:新聞網|評論)?\s*(?:\d{4}(?:-\d{2}){0,2})?\s*[、，,]?\s*)+[）)](?=[。；，]|$)")),
    ("重複字句", re.compile(r"([一-鿿]{4,})\1")),
    ("殘留空格", re.compile(r"[一-鿿] (?:一名|主嫌|該名)")),
    ("陸姓", re.compile(r"陸姓")),             # §9.1: 陸籍、陸生 written as 陸姓 reads as a surname
]
# Privacy rules (principles §9), shared by twmemokit/tools/privacy_lint.py (the deploy gate on the public export,
# with reviewed exceptions in tools/facts/privacy-ok.txt) and lint_text.py --warn (the source data).
# rule name → (principle section, pattern). Add a rule whenever a takedown shows text got past these.
PRIVACY_RULES: dict[str, tuple[str, str]] = {
    "自殺用語":     ("§9.3", r"輕生|尋短|自殺未遂|燒炭|割腕|上吊(?![臂車])|自縊"),
    "自殺方式":     ("§9.3", r"墜樓|跳樓|跳河|跳海"),
    "死亡細節":     ("§9.3", r"砍\s?\d+\s?刀|身中.{0,3}刀|勒頸|輾壓|顱骨骨折|顱內出血|陳屍|頭套塑膠袋|遺體冰存"),
    "姓氏加職級":   ("§9.1", r"[一-鿿]姓(?![名氏])(?:男|女)?[一-鿿]{0,3}?(?:小隊長|分局長|局長|所長|校長|教師|老師|警員|員警|警官|護理師|醫師"
                            r"|主任|組長|班長|教練|店長|司機|董事長|負責人|教保員|律師|調查官|社工|督導|保母|主管|經理|老闆|員工|被告|嫌犯)"),
    "姓氏加未成年": ("§9.2", r"[一-鿿]姓(?![名氏])(?:男|女)?(?:童|學童|學生|少年|少女|國中生|高中生|國小生|嬰|女嬰|男嬰)"),
    "學校年級":     ("§9.2", r"[國高]中[一二三]年級|國小[一二三四五六]年級|[一二三四五六]年[一-鿿]?\d+班"),
    "健康狀況":     ("§9.3", r"HIV|愛滋|思覺失調|躁鬱|憂鬱症|精神疾病|失智"),
    "性犯罪細節":   ("§9.1", r"(?:性侵|猥褻|強制性交).{0,20}(?:酒醉|喝醉|\d{1,2}\s?歲)"),
    # the victim's nationality, job or relation to the offender (e.g. 「性侵外籍看護」)
    "性犯罪被害人身分": ("§9.1", r"(?:性侵|猥褻|強制性交)(?:了|害)?(?:[一-鿿]籍|外籍|菲傭|印傭|看護|移工|幫傭|女傭|部屬|下屬|女助理|員工)"),
}
# a child's or victim's age (「7 歲男童」「十二歲的少女」; 女子／男子 only under 18, so an accused adult's
# 「60 歲男子」 is not flagged) in the same sentence as a sexual offence, either order
_AGE = r"(?<![\d.])(?:\d{1,2}|[一二三四五六七八九十]{1,3})\s?歲的?\s?"
_VICTIM_AGE = (rf"(?:{_AGE}(?:外?孫女|外?孫子|女兒|兒子|小?女孩|小?男孩|少女|少年|[女男]?學生|[國高]中生|國?小學?生|[女男]?嬰|嬰兒|兒童|[女男幼學孩]?童)"
               r"|(?<![\d.一二三四五六七八九十])(?:1[0-7]|[1-9]|十[一二三四五六七]?|[一二三四五六七八九])\s?歲的?\s?(?:女子|男子|女性|男性|女生|男生))")
_SEX_OFFENCE = r"(?:猥褻|性侵|性騷|性剝削|性影像|性交易|強制性交|乘機性交|妨害性自主)"
PRIVACY_RULES["性犯罪被害人寫了年齡"] = ("§9.1", rf"{_VICTIM_AGE}[^。！？!?\n]*?{_SEX_OFFENCE}|{_SEX_OFFENCE}[^。！？!?\n]*?{_VICTIM_AGE}")
PRIVACY_IN_TITLES = {"性犯罪被害人寫了年齡"}     # privacy_lint.py also reads source titles for these (the page shows them)
PRIVACY = {name: re.compile(pat) for name, (_, pat) in PRIVACY_RULES.items()}
HEALTH_LAW = re.compile(r"(?:失智|精神疾病|愛滋|HIV)[^，。；]{0,8}?(?:條例|草案|法案|(?<![無說辦違方作看想手])法(?=[第修草，。；]|$))")   # 「某某疾病照護條例草案」 names a bill, not a person's health
# 選罷法 §53: no polls about candidates or the election from 10 days before the vote until polls close; the
# live site counts as publishing, so poll facts must be hidden (public-hide.txt) and the site redeployed before
# the window opens. privacy_lint.py warns from POLL_WARN_DAYS before it and blocks the deploy inside it.
_L = profile.data("lint")
ELECTION_DAY = dt.date.fromisoformat(str(_L.get("election_day") or "1900-01-01"))   # the profile's next election
POLL_BLACKOUT_DAYS, POLL_WARN_DAYS = 10, 14
POLL = re.compile(r"(?:民調|民意調查|支持度|滿意度|好感度|信任度|投票意向|勝選機率).{0,30}?\d+(?:\.\d+)?\s?(?:%|％|個?百分點|成)"
                  r"|\d+(?:\.\d+)?\s?(?:%|％|個?百分點).{0,20}?(?:民調|支持度|滿意度)|民調.{0,10}(?:領先|落後|勝出)")


def poll_window(today: dt.date | None = None) -> str:
    """'block' inside the §53 window (10 days before the vote through election day), 'warn' in the weeks
    before it, else 'off'."""
    today = today or dt.date.today()
    start = ELECTION_DAY - dt.timedelta(days=POLL_BLACKOUT_DAYS)
    if start <= today <= ELECTION_DAY:
        return "block"
    return "warn" if start - dt.timedelta(days=POLL_WARN_DAYS) <= today < start else "off"
KINDERGARTEN = re.compile(r"([一-鿿]{2,6})(?:國際)?幼兒園(?!園長)")
PLACES = "|".join(_L.get("places") or ["-"])    # counties, cities, districts (profile lint.yaml)
# not a name: a place, an article or a function word right before 幼兒園 (「示範幼兒園」「一家私立幼兒園」「對幼兒園提告」)
# a victim of a sexual or abuse case named by relation or job title can be found by people who know them (§9.1)
VICTIM_TIE = re.compile(r"(?:性侵|猥褻|性騷|偷拍|虐童|虐待|不當對待).{0,15}(?:女?課長|女?科長|外甥|姪子|姪女|繼女|養女|下屬|部屬|同事)"
                        r"|(?:課長|科長|外甥|姪子|姪女|繼女|養女|下屬|部屬)(?:遭|被).{0,8}(?:性侵|猥褻|性騷|偷拍|虐)")
GENERIC_KG = re.compile(rf"(?:同一|一家|私立|公立|該|這家|某|一所|家|間|市立|非營利|立案|區|市|縣|對|的|在|起|與|和|及|於|席|另|各|件|是|全|多|名|些|為|到|向|被|由|從|取得|召開|遭|後|說|稱|要求|沒有|{PLACES})$")
VERDICTS = {"正確", "大致屬實", "缺乏脈絡", "部分錯誤", "錯誤", "證據不足", "無法確認", "屬於意見", "事實釐清",
            "確實說過", "事件屬實", "政策屬實", "數據正確"}
MUST_EXPLAIN = {"正確", "大致屬實", "缺乏脈絡", "部分錯誤", "錯誤", "確實說過", "事件屬實", "政策屬實", "數據正確"}  # say what it rests on or what is off (無法確認／證據不足 show their search trail)
REF_MARK = re.compile(r"參考報導|不作為判定依據|D 級")
ABOUT_D = re.compile("|".join(_L.get("d_names") or ["(?!)"]))      # D-tier outlets by name (profile)
TRUE_V = {"正確", "數據正確", "事件屬實", "確實說過", "政策屬實", "大致屬實"}
WRONG_V = {"部分錯誤", "錯誤", "缺乏脈絡"}
ROUNDUP = re.compile(r"彙整|抽查")          # a spot-checked roundup gives no verdict per post
FIRM = {"正確", "大致屬實", "缺乏脈絡", "部分錯誤", "錯誤", "確實說過", "事件屬實", "政策屬實", "數據正確"}
# event titles are in the site's own voice (principles §6.0): no loaded words unless attributed to someone
TITLE_LOADED = re.compile(r"抹黑|甩鍋|卸責|護航|作秀|癱瘓|打臉|拆穿|爛事|懶人包|髮夾彎|大砍|封殺|跳針|真相|暴行|神蹟|狂|嗆|轟|酸|賣國|洗腦|滅口"
                          r"|扭曲|謠言|造謠|惡意|掐頭去尾|側翼|強推|強行|斷章取義|推給|說謊|澄清|共諜")
# 「指」「稱」「批」 count as attribution only as verbs (「某某指…」「某某批…」), not inside 指揮、指標、稱號、名稱、批發、一批…
_ZHI = r"(?<![手食拇中戒])指(?!揮|標|南|數|定|紋|甲|環|導|派|針|令|出口|日可待)"
_CHENG = r"(?<![名簡號尊俗統對匀])稱(?!號|職|讚|霸|謂|呼|得上)"
_PI = r"(?<![一大分這那整小])批(?!發|准|次|量|號|示|閱|件|貨)"
TITLE_ATTRIB = re.compile(rf"網傳|被指|遭指|被控|指控|質疑|說法|回應|聲明|評論|諷刺|貼文|{_ZHI}|{_CHENG}|{_PI}")


# in 本站's summaries, explanations and post notes: the clearly evaluative words, checked sentence by sentence
OWN_LOADED = re.compile(r"逼問|正告|痛批|狂批|怒批|怒嗆|狂嗆|開嗆|嗆聲|(?<![變列])酸(?!性|雨|辣|菜|奶|鹼|痛|梅|甜|楚)|轟(?!炸|動|隆)|卸責|甩鍋|護航|抹黑|作秀|打臉|賣國|洗腦|封殺|癱瘓|扭曲|謠言|造謠|惡意(?!程式|檔案|軟體|連結)|掐頭去尾|側翼|強推|強行|羞辱|阻擾|推給|說謊"
                        # §10.4 point 4: words that judge someone's motive or side (2026-12 review)
                        r"|改口|親藍|親綠|脫產|喬事|等同官方確認|問[一-鿿]答[一-鿿]")
# principles §9.4: a crime word in our own text says the case stage in the same sentence
CRIME = re.compile(r"謊報|圖利|詐騙|詐欺|遭詐|造假|偽造|吃案|貪污|收賄|共諜|賄選|洗錢|背信|侵占")
CRIME_SAID = re.compile(r"評論|評價|說法|貼文|網傳|報導|稱|指|批|質疑|談話|所提")      # someone's claim, not 本站's finding
STAGE = re.compile(r"簽結|起訴|判決|判刑|判處|判\d|判[一二三四五六七八九十]|[一二三]審|更[一二三]審|改判|宣判|定讞|不起訴|緩起訴|他字案|偵查|偵辦|移送|未確定|尚未判決|上訴|無罪|檢方指|涉嫌|罪嫌|羈押|收押|聲押|交保|搜索|約談|法第|條文|續押|裁定|判有罪|有罪|查扣")
OWN_ATTRIB = re.compile(r"主張|認為|表示|報告|報導|所稱|說|評論|評價")


def loaded_sentence(text: str) -> bool:
    """A sentence of our own text uses an evaluative word without saying whose word it is."""
    t = QUOTED.sub("", text or "")
    return any(OWN_LOADED.search(x) and not TITLE_ATTRIB.search(x) and not OWN_ATTRIB.search(x) for x in re.split(r"[。；]", t))


# statute and place names that contain a loaded or crime word (貪污治罪條例, 澄清湖), and debates about a legal standard
# a platform's rule (「遭平台以違反某某規則停權」), and a class of offender a rule names (「背信犯不得擔任理事」)
LEGAL_NAME = re.compile(r"[\u4e00-\u9fff]{0,10}條例|詐騙園區|[\u4e00-\u9fff]{0,6}修正案|澄清湖|[\u4e00-\u9fff]{0,2}認定標準"
                        r"|違反[\u4e00-\u9fff、]{0,8}?(?:規則|政策)|[\u4e00-\u9fff]{2}犯(?=不得|可以?|者)")


def title_issue(title: str) -> bool:
    """A loaded word in an event title that isn't attributed to someone (「網傳…」「某某批…」); a crime word
    needs the case stage instead (「…起訴」「…一審判決」)."""
    t = LEGAL_NAME.sub("", QUOTED.sub("", title or ""))
    if TITLE_ATTRIB.search(t):
        return False
    return bool(TITLE_LOADED.search(t)) or bool(CRIME.search(t) and not STAGE.search(t))


PLACEHOLDER = re.compile(r"(?:同|見|參見).{0,8}(?:報告|上)。?")
EMPTY_NOTES = {"原貼文", "貼文", "如上", "同前"}      # notes that say nothing on their own
SKIP_KEYS = {"url", "archive_url", "title", "publisher", "source_url", "key", "color", "verdict",
             "date", "checked_at", "checked_by", "updated_at", "who", "type", "status", "tags", "tier", "role"}


def lint(text: str) -> list[str]:
    """Names of the rules `text` breaks (quoted wording left out)."""
    t = QUOTED.sub("", text or "")
    out = [name for name, pat in RULES if pat.search(t)]
    if "D級當判定依據" in out and REF_MARK.search(t):           # 「（D 級參考報導，不作為判定依據）」 says so
        out.remove("D級當判定依據")
    return out


def warnings(text: str) -> list[str]:
    """Privacy patterns for a person to judge (not blocking)."""
    t = QUOTED.sub("", text or "")
    out = [f"隱私：{name}" for name, pat in PRIVACY.items() if pat.search(HEALTH_LAW.sub("", t) if name == "健康狀況" else t)]
    if any(not GENERIC_KG.search(m.group(1)) for m in KINDERGARTEN.finditer(t)):
        out.append("隱私：幼兒園名稱")
    if VICTIM_TIE.search(t):
        out.append("隱私：被害人關係")
    i = t.find("該名")
    if i >= 0 and not re.search(r"[一兩二三四五六七八九十幾數多這]名|[一-鿿]姓", t[:i]):
        out.append("該名無前文")
    return out


def d_only(sources, about: str = "") -> bool:
    """Every source is D tier — a listed outlet, or tagged D by the checker (Wikipedia, PTT, personal posts) — so
    nothing but reference material is behind it. Not when the claim is about that outlet's own reporting
    (「中時把東區夜市寫成西區」) or a source is marked 被查核對象 (the screenshot or site being checked)."""
    items = [s if isinstance(s, dict) else {"url": s} for s in sources if s]
    items = [s for s in items if s.get("url")]
    if not items or ABOUT_D.search(about or "") or any(s.get("role") == "被查核對象" for s in items):
        return False
    return all(tier_for(s["url"], s.get("tier")) == "D" for s in items)


def placeholder(note: str) -> bool:
    """A post note that only points elsewhere (「見先前報告」「同上」) or says nothing (「原貼文」).
    Short notes that do say something (「評論」「諷刺」) are fine."""
    n = (note or "").strip()
    return bool(n) and (bool(PLACEHOLDER.fullmatch(n)) or n.rstrip("。") in EMPTY_NOTES or "其他貼文" in lint(n))


def lint_report(r: dict) -> list[tuple[str, str, str]]:
    """(field, rule, text) for the reader-facing fields of one report."""
    out = []

    def add(field: str, text):
        if isinstance(text, str):
            out.extend((field, rule, text) for rule in lint(text))
    add("summary", r.get("summary"))
    add("event_title", r.get("event_title"))
    if title_issue(r.get("event_title") or ""):
        out.append(("event_title", "標題用語", r.get("event_title") or ""))
    m = re.match(r"([^：:（(]{1,12})[（(]?[^：:]{0,20}[：:]", r.get("summary") or "")
    tag = r.get("verdict_tag") or ""
    label = m.group(1).strip() if m else ""
    if tag and label not in (tag, "屬實") and any(label.startswith(v) for v in VERDICTS | {"不需查核"}):
        out.append(("summary", "判定不一致", f"摘要寫「{label}」，判定是「{tag}」"))
    vs = [c.get("verdict") for c in r.get("claims") or []]
    if vs and tag in FIRM and all(v in ("證據不足", "無法確認", "屬於意見") for v in vs) and any(v != "屬於意見" for v in vs):
        out.append(("verdict_tag", "判定不一致", f"主張都是證據不足／無法確認，總判定卻是「{tag}」"))
    worse = [v for v in vs if v in WRONG_V]
    single = len(r.get("post_verdicts") or {}) < 2      # several posts: the overall verdict is the event's core, each post has its own
    if tag in TRUE_V and worse and single and not ROUNDUP.search(r.get("summary") or ""):   # principles §6.3: no wrong claim under a 屬實 verdict
        out.append(("verdict_tag", "判定不一致", f"有主張判「{worse[0]}」，總判定卻是「{tag}」"))
    for i, c in enumerate(r.get("claims") or []):
        for k in ("text", "explanation", "search_summary", "closest_finding", "missing"):
            add(f"claims[{i}].{k}", c.get(k))
        if c.get("verdict") not in VERDICTS:
            out.append((f"claims[{i}].verdict", "判定不一致", str(c.get("verdict"))))
        elif c.get("verdict") in MUST_EXPLAIN and not (c.get("explanation") or "").strip():
            out.append((f"claims[{i}].explanation", "說明空白", c.get("text") or ""))
        ev = [e for e in c.get("evidence") or [] if e.get("role") != "被查核對象"]
        if c.get("verdict") == "錯誤" and not ev:       # 錯誤 needs a record that contradicts the post (§3)
            out.append((f"claims[{i}].evidence", "錯誤沒有來源", c.get("text") or ""))
        if c.get("verdict") in ("正確", "數據正確", "事件屬實", "政策屬實") and "抽查" in (c.get("explanation") or ""):
            out.append((f"claims[{i}].verdict", "抽查判正確", c.get("text") or ""))   # a spot-checked roundup is at most 大致屬實
        out += [(f"claims[{i}].evidence", "Cofacts 不當來源", e["url"]) for e in c.get("evidence") or []
                if isinstance(e, dict) and "cofacts.tw" in (e.get("url") or "")]   # a lead only: cite the official page (§2.2)
        out += [(f"claims[{i}].evidence", "來源沒有標題", e["url"]) for e in c.get("evidence") or []
                if isinstance(e, dict) and e.get("url") and not (e.get("title") or "").strip()]   # the page would show the bare URL
        if c.get("verdict") in FIRM and d_only(c.get("evidence") or [], c.get("text")):
            out.append((f"claims[{i}].evidence", "D級當判定依據", c.get("text") or ""))
    for s in r.get("statements") or []:
        if s.get("key"):                       # a canon fact: checked in facts.json
            continue
        add(f"{s.get('id')}.text", s.get("text"))
        for field, a in _actors(s, f"{s.get('id')}."):
            add(field, a)
        add(f"{s.get('id')}.disputed", s.get("disputed"))
        if disputed_issue(s):
            out.append((f"{s.get('id')}.disputed", "說法不一未標示", s.get("text") or ""))
        if d_only(s.get("evidence") or [], s.get("text")) and not s.get("unverified"):   # 部分證實 says what is unsupported
            out.append((f"{s.get('id')}.evidence", "D級當判定依據", s.get("text") or ""))
        out.extend((f"{s.get('id')}.{field}", rule, t) for field, rule, t in marks_issues(s))
        for j, p in enumerate(s.get("points") or []):
            for part, t in _point_fields(p):
                add(f"{s.get('id')}.points[{j}]{part}", t)
        for d in s.get("differs") or []:
            for k, v in (d.items() if isinstance(d, dict) else [("post", d)]):
                add(f"{s.get('id')}.differs.{k}", v)
    for pid, v in (r.get("post_verdicts") or {}).items():
        note = v.get("note") or ""
        if placeholder(note):
            out.append((f"post {pid}.note", "空的查核總結", note))
        else:
            add(f"post {pid}.note", note)
    for p in r.get("perspectives") or []:
        add("perspectives.says", p.get("says"))
    return out


# a fact whose text says the sources or parties differ on what it is about — a count, an amount, a rank, a
# period — carries `disputed` (shown as 說法不一, principles §8.7). A date or an age one apart
# (「08-09 或 08-10」「28 或 29 歲」) is written inline as 「（報導不一）」 without the label, so it is not matched.
DISPUTE_TEXT = re.compile(r"說法不一|各方說法不同|數字不一|另有報導(?:寫|稱)"
                          r"|\d\s?或\s?\d+(?:\.\d+)?\s?(?:人|名|傷|死|億|萬|元|%|％|個|所|處|件|次|噸|公尺|公里|架|艘|輛)"
                          r"|[一二三四五六七八九十兩]或[一二三四五六七八九十]")


def _point_fields(p) -> list[tuple[str, str]]:
    """(field suffix, text) of a point's reader-facing strings: a plain point is its text; a structured one
    (twmemokit/fact_points.py) has .text, .role and .actors[k]."""
    if not isinstance(p, dict):
        return [("", p if isinstance(p, str) else str(p or ""))]
    x = point_parts(p)
    return [(".text", x["text"]), (".role", x["role"])] + [(f".actors[{k}]", a) for k, a in enumerate(x["actors"])]


def disputed_issue(f: dict) -> bool:
    """Text says the figures differ, but the fact is not marked 說法不一 (or marked without saying how)."""
    body = " ".join([f.get("text") or "", points_text(f.get("points"))])
    return bool(DISPUTE_TEXT.search(QUOTED.sub("", body))) and not (f.get("disputed") or "").strip()


def _actors(f: dict, prefix: str = "") -> list[tuple[str, str]]:
    """(field, name) of a fact's or statement's actors: shown on the page as chips, so §9 applies to them too."""
    return [(f"{prefix}actors[{k}]", a) for k, a in enumerate(f.get("actors") or []) if isinstance(a, str)]


def lint_fact(f: dict) -> list[tuple[str, str, str]]:
    out = [("text", rule, f.get("text") or "") for rule in lint(f.get("text") or "")]
    out.extend((field, rule, a) for field, a in _actors(f) for rule in lint(a))
    for j, p in enumerate(f.get("points") or []):
        out.extend((f"points[{j}]{part}", rule, t) for part, t in _point_fields(p) for rule in lint(t))
    if disputed_issue(f):
        out.append(("disputed", "說法不一未標示", f.get("text") or ""))
    out.extend(("disputed", rule, f["disputed"]) for rule in lint(f.get("disputed") or ""))
    if d_only(f.get("evidence") or [], f.get("text")) and not f.get("unverified"):
        out.append(("evidence", "D級當判定依據", f.get("text") or ""))
    out.extend(marks_issues(f))
    return out


def marks_issues(f: dict) -> list[tuple[str, str, str]]:
    """Highlighted phrases in timeline points (`marks`, principles §8.7): only where sources or sides say different
    things, so the fact must carry its 說法不一 line, and each phrase must be in its point's text."""
    out = []
    for j, p in enumerate(f.get("points") or []):
        if not isinstance(p, dict) or not p.get("marks"):
            continue
        if not (f.get("disputed") or "").strip():
            out.append((f"points[{j}].marks", "螢光標示沒有說法不一", "、".join(p["marks"])))
        out.extend((f"points[{j}].marks", "螢光標示不在要點裡", m) for m in p["marks"] if m not in (p.get("text") or ""))
    return out


# writing style (principles §6.0): reminders only (not blocking) — long sentences, stacked semicolons and vague words read badly
LONG_SENTENCE = 90
VAGUE = re.compile(r"盡量|定期|基本上|大致上")
PAREN = re.compile(r"（[^（）]*）|\([^()]*\)")
# half-width , ; : next to Chinese (1,800 and 17:58 stay), and (…) around Chinese
HALF_PUNCT = re.compile(r"[一-鿿」』）][,;:]|[,;:](?=[一-鿿「『（])|\([^()]*[一-鿿][^()]*\)")
OUTER_QUOTE = re.compile(r"「[^「」]*」")
RESTATED = re.compile(r"故(?:歸類|判定|列|判)為?\s?「?(?:正確|大致屬實|事件屬實|政策屬實|數據正確|確實說過|部分錯誤|缺乏脈絡|錯誤|證據不足|無法確認|事實釐清|屬於意見)|故(?:歸類|判定)為|[，,；;]\s*(?:故|因此)?判定(?:為)?「")      # the verdict label already says it


def style_notes(text: str) -> list[str]:
    """Style reminders for one passage (quoted wording left out)."""
    t = QUOTED.sub("「」", text or "")
    out = []
    sents = [x for x in re.split(r"[。！？]", t) if x.strip()]
    if any(len(PAREN.sub("", x)) > LONG_SENTENCE for x in sents):     # a source list in parentheses is not read as part of the sentence
        out.append("文字：長句")
    if any(x.count("；") >= 2 for x in sents):
        out.append("文字：多重分號")
    if VAGUE.search(t):
        out.append("文字：模糊用詞")
    if HALF_PUNCT.search(t):
        out.append("文字：半形標點")
    if "『" in OUTER_QUOTE.sub("", text or ""):           # 『』 nested inside 「」 is right; on its own it is not
        out.append("文字：『』當外層引號")
    if RESTATED.search(t):
        out.append("文字：重述判定")
    return out


def style_report(r: dict) -> list[tuple[str, str, str]]:
    """(field, note, text) — style reminders for a report's summary, claim explanations and post notes."""
    texts = [("summary", r.get("summary"))]
    texts += [(f"claims[{i}].explanation", c.get("explanation")) for i, c in enumerate(r.get("claims") or [])]
    texts += [(f"post {pid}.note", v.get("note")) for pid, v in (r.get("post_verdicts") or {}).items()]
    return [(f, n, t) for f, t in texts if isinstance(t, str) for n in style_notes(t)]


def warn_fact(f: dict) -> list[tuple[str, str, str]]:
    out = [(field, w, t) for field, t in [("text", f.get("text"))] + [(f"points[{j}]{part}", t) for j, p in enumerate(f.get("points") or [])
                                                                     for part, t in _point_fields(p)] + _actors(f)
           if isinstance(t, str) for w in warnings(t)]
    if hint := timeline_hint(f):            # a story over time or several sides: write the points as a timeline (tools/points.py)
        out.append(("points", "寫法：適合寫成時間軸", hint))
    if w := accused_no_response(f):         # §8.1: the accused side's answer, or 「查無某某回應」
        out.append(("text", f"寫法：指控沒寫被指控方的回應（{w}）", f.get("text") or ""))
    return out


def lint_payload(payload: dict) -> list[tuple[str, str, str]]:
    """(where, rule, text) for every string in a built page payload outside SKIP_KEYS — the last check
    before the public export writes it."""
    out: list[tuple[str, str, str]] = []

    def walk(x, where: str):
        if isinstance(x, str):
            out.extend((where, rule, x) for rule in lint(x))
        elif isinstance(x, list):
            for v in x:
                walk(v, where)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in SKIP_KEYS:
                    walk(v, f"{where}.{k}" if where else k)
    for f in payload.get("facts") or []:
        walk({k: v for k, v in f.items() if k != "key"}, f.get("key", ""))
        if d_only(f.get("sources") or [], f.get("text")) and not f.get("unverified"):   # 部分證實 says what is unsupported
            out.append((f.get("key", ""), "D級當判定依據", f.get("text") or ""))
        srcs = list(f.get("sources") or []) + [e for m in f.get("mentions") or [] for c in (m.get("report") or {}).get("claims") or []
                                               for e in c.get("evidence") or []]
        out += [(f.get("key", ""), "來源沒有標題", e["url"]) for e in srcs
                if e.get("url") and (not (e.get("title") or "").strip() or e.get("title") == e.get("url"))]
        for m in f.get("mentions") or []:
            if title_issue(m.get("event_title") or ""):
                out.append((f.get("key", ""), "標題用語", m.get("event_title") or ""))
            for c in (m.get("report") or {}).get("claims") or []:
                if c.get("verdict") in FIRM and d_only(c.get("evidence") or [], c.get("text")):
                    out.append((f.get("key", ""), "D級當判定依據", c.get("text") or ""))
            out += [(f.get("key", ""), "判定不一致", f"判定是「{p['verdict']}」，網傳列卻有判「{v}」的「{t}」")
                    for p, t, v in wrong_beside_true(m)]
            out += [(f.get("key", ""), "網傳列攻擊用語", f"判定是「{p['verdict']}」，網傳列寫「{t}」")
                    for p, t in attack_beside_true(m)]
    return out




# principles §6.3: accusation words in a 網傳 line under a 屬實-type verdict read as if 本站 endorsed them
ATTACK = re.compile(r"說謊|撒謊|謊稱|騙票|造謠|謠言|抹黑|潑髒水|甩鍋|卸責|推給|推卸|護航|洗白|斷章取義|掐頭去尾|扭曲|捏造|惡意|刻意|癱瘓|擺爛|作秀"
                    r"|賣台|舔共|打臉|吃案|黑箱|自肥|強行|強推|硬推|封殺|阻擾|阻撓|羞辱|偽造|送財團|圖利財團|親中媒體|網軍|水軍|側翼"
                    r"|謊報|詐騙|圖利|貪污|收賄|共諜|賄選|造假|假帳號|假圖"
                    r"|逼問|正告|痛批|狂批|怒批|怒嗆|狂嗆|開嗆|嗆聲|(?<![變列])酸(?!性|雨|辣|菜|奶|鹼|痛|梅|甜|楚)|轟(?!炸|動|隆)")      # tone verbs (逼問, 酸, 正告…): rewrite as 追問, 批評, 稱
_SHUO = r"(?<![小傳學遊游據解演])說(?!明書|服|法不一)"
SAID_BY = re.compile(rf"網傳|被指|遭指|被控|指控|嘆|質疑|說法|回應|表示|認為|主張|報告|報導|聲明|起訴書|判決|掌握|疑似|新聞卡|標題"
                     rf"|批評|轟|嗆|罵|怒|{_ZHI}|{_CHENG}|{_PI}|{_SHUO}")


# crime words that name a kind of crime, not an accusation against someone (詐騙園區, 打詐條例, 防詐騙)
GENERIC_CRIME = re.compile(r"詐騙(?:園區|集團|件數|案件數|產業)|打詐|防詐騙|反詐騙|賄選(?:界定|認定)|[\u4e00-\u9fff]{0,10}條例|造假的說法")


def attack_beside_true(mention: dict) -> list[tuple[dict, str]]:
    """(post, line) for a 屬實-type post whose 網傳 line uses an accusation word nobody is named as saying."""
    expl = {c.get("text"): c.get("explanation") or "" for c in (mention.get("report") or {}).get("claims") or []}

    def bare(t: str) -> bool:      # a crime word passes when the line or its claim's explanation gives the case stage
        u = GENERIC_CRIME.sub("", t)          # a quoted accusation word still needs a speaker (quotation marks alone don't say who)
        def said(m):                      # an attribution earlier in the same sentence; quotes in a row are one speaker's
            before = re.split(r"[。；;]", u[:m.start()])[-1]
            return bool(SAID_BY.search(re.sub(r"「[^「」]*」", "「」", before)))
        return any(not said(m) and not (CRIME.search(m.group()) and (STAGE.search(u) or STAGE.search(expl.get(t, ""))))
                   for m in ATTACK.finditer(u))
    # a claim split out and checked against a record (`attack_checked` says which record) may keep the word
    checked = {c.get("text") for c in (mention.get("report") or {}).get("claims") or [] if c.get("attack_checked") and c.get("evidence")}
    return [(p, t) for p in mention.get("posts") or [] if p.get("verdict") in TRUE_V | {"事實釐清"}
            for t in p.get("claims") or [] if t not in checked and bare(t)]


def wrong_beside_true(mention: dict) -> list[tuple[dict, str, str]]:
    """(post, claim, verdict) for a post judged 屬實 whose 網傳 line lists a claim judged wrong (principles §6.3):
    the reader would take the wrong claim as covered by the post's verdict."""
    v_of = {}
    for c in (mention.get("report") or {}).get("claims") or []:
        for t in (c.get("text"), c.get("public_claim")):
            if t:
                v_of.setdefault(t, c.get("verdict"))
    return [(p, t, v_of[t]) for p in mention.get("posts") or [] if p.get("verdict") in TRUE_V
            for t in p.get("claims") or [] if v_of.get(t) in WRONG_V]


# principles §4: a figure or accusation from one side (councillor, party, candidate) alone doesn't make a claim 正確
# 「開記者會」 is an event, not a statement; 「只指」 is about what a word refers to
ONE_SIDE = re.compile(rf"(議員|立委|黨團|發言人|參選人|候選人|黨部|競總|陣營)([^。；，]{{0,14}}?)"
                      rf"(質詢|指出|指稱|爆料|(?<![開行])記者會|批評|{_PI}|{_CHENG}|(?<!只){_ZHI})")
SAYS = re.compile(r"說|稱|指|批|表示|質疑|宣稱|強調")
# the explanation already says what else supports it: the other side confirmed or did not deny, or a record
BACKED = re.compile(r"未否認|沒有否認|證實|承認|坦承|附圖為|議事錄|會議紀錄|公報|說是")
# the side being criticised (agency, prosecutors, the official named) responded — counts unless the explanation says it denied
RESPONDED = re.compile(r"(市府|市長|縣府|局|處|署|地檢|檢方|警方|部|公司|業者)[^。；，]{0,6}?(稱|表示|說明|回應|致歉|道歉)")
DENIED = re.compile(r"(?<!未)(?<!沒有)否認")


# §8.1 被指控的一方要有回應: a fact accusing a named person or agency gives their answer, or 「截至查核日…查無某某回應」
ACCUSE = re.compile("(?:" + "|".join(_L.get("accusation_words") or ["(?!)"]) + ")"
                    "(?!擾?(?:被害|防治|規定)|案的?被害|防制|規範|條款|與欺瞞)")   # 「性騷擾被害人支持」「詐欺與欺瞞規定」 name a topic
ACCUSE_REGIME = re.compile("|".join(_L.get("accusation_regime") or ["(?!)"]))
NOT_ACCUSE = re.compile(r"不起訴|緩起訴|違法對待|(?:若|如)違法|發電放水|洗錢防制|防制洗錢|(?:未|沒有|尚未)[^。；，]{0,12}?起訴|[一-鿿]{0,10}條例|《[^》]*》")   # a statute's name, a legal term
ANSWER = re.compile(r"指控不實|不實指控|回應|否認|澄清|反駁|駁斥|反指|反批|反嗆|致歉|道歉|喊冤|辯稱|坦承|承認|認罪|不予置評")
ANSWER_SAID = r"(?:(?<![指宣聲])稱|表示|說明|聲明|強調|說|回覆|上訴)"      # counts when the accused side says it
ANSWER_WHO = r"律師|辯方|辯護人|被告|本人|當事人|他|她|嫌犯|業者|廠商|府|院|部|署|局|處|公司|黨部|黨團"
NO_ANSWER = re.compile(r"(?:查無|未查到|沒有查到|沒有|未)[^。；]{0,20}回應")
SETTLED = re.compile(r"(?<!未)(?<!尚未)定讞|(?<![未不])確定|入獄|服刑|無罪|不起訴處分|簽結|查無不法")   # the trial or the closed case is the answer
ACCUSER = re.compile(r"地檢|分檢|檢署|移民署|專勤隊|海巡|調查站|法院|地院|高院|高檢|最高|檢察|檢方|警|調查局|法務部|司法|監察院|FBI|司法部")
TITLED = re.compile(r"(?:立委|議員|市長|縣長|鄉長|鎮長|局長|部長|主委|署長|處長|總統|院長|秘書長|董事長|參選人|候選人|主席)"
                    r"(?![一-鿿]{0,2}(?:勾|涉|等|與|在|的|於|被|遭|因|指|稱|表|說|和|及|是|為|也|已|對|將|曾|向|以|任|時|一名|候選|參選))"
                    r"[一-鿿]{2,3}")                              # 「立委王示範」, not 「董事長勾結」
CHARGES = re.compile(r"起訴|彈劾|糾正|罪嫌")                                  # an official act that names whom it charges after it
CENSURED = re.compile(r"(?:糾正|彈劾)[^。；]{0,20}?(?:府|院|部|署|局|處|所|公司)")
PASSIVE = re.compile(r"[被遭](?!告)[^，。；的]{0,10}$")
AGENCY_NAMED = re.compile(r"[一-鿿]{2,8}(?:政府|市府|縣府|公所|(?<![內全外細幹])部|署|局|(?<![好益壞難用到])處|公司)(?=[^。；，]{0,4}$)")   # 「…稱示範市政府隱匿」
SPEAKS = re.compile(r"\s*(?:\d{4}[-年]\d{1,2}(?:[-月]\d{1,2}日?)?\s*)?(?:稱|表示|說|指出|批評|質疑)")


def accused_no_response(f: dict) -> str:
    """The accusation word when a fact (or a report's statement) accuses a named person or agency and gives no answer
    from them (§8.1), else "". Points count: a 支持方 point, or a point where the accused speaks. Left alone: a final or
    favourable outcome, a statute or proposal, a vote, an international-only fact, a regime's charge, and an unnamed
    suspect (「一名陳姓男子」), whose answer the reader cannot place anyway."""
    pts = " ".join(point_parts(p)["text"] for p in f.get("points") or [])
    if f.get("type") in ("法規", "提案", "表決") or SETTLED.search((f.get("text") or "") + " " + pts) \
            or ACCUSE_REGIME.search(f.get("text") or ""):
        return ""
    rt = f.get("region_topics") or []
    if rt and all(isinstance(x, list) and x and x[0] == "國際" for x in rt):
        return ""
    parts = [point_parts(p) for p in f.get("points") or []]
    if any(x.get("side") == "支持方" for x in parts):
        return ""
    body = NOT_ACCUSE.sub("", " ".join([f.get("text") or ""] + [x["text"] for x in parts]))
    m = ACCUSE.search(body)
    if not m or NO_ANSWER.search(body) or ANSWER.search(body) or RESPONDED.search(body, m.end()):
        return ""
    accused = [a for a in f.get("actors") or [] if a and not ACCUSER.search(a)]
    who = "|".join([*map(re.escape, accused), ANSWER_WHO])
    if re.compile(rf"(?:{who})[^。；，]{{0,16}}?{ANSWER_SAID}").search(body, m.end()):
        return ""
    def sentence_end(i: int) -> int:
        return min([j for c in "。；" if (j := body.find(c, i)) >= 0] or [len(body)])
    for a in re.finditer(rf"(?:{'|'.join(map(re.escape, accused)) or '(?!)'})[^。；，]{{0,16}}?{ANSWER_SAID}", body):
        if not a.end() <= m.start() < sentence_end(a.end()):
            return ""                       # a named side spoke before the charge, outside the sentence where it makes it
    start = max(body.rfind(c, 0, m.start()) for c in "。；：") + 1        # the accused is named in the accusation's sentence
    sent = body[start:sentence_end(m.end())]
    if body[m.end():m.end() + 1] != "的" and (pv := PASSIVE.search(sent[:m.start() - start])):   # 「被起訴的王示範」 names them after  # 「…共 3 人被起訴」「…，遭某地檢署起訴」: the accused is the subject
        cut = sent.rfind("，", 0, pv.start())                  # of the clause before 被／遭, or of the clause before that
        sent = sent[cut + 1:pv.start()] if sent[cut + 1:pv.start()].strip() else sent[sent.rfind("，", 0, max(cut, 0)) + 1:max(cut, 0)]
    elif not CHARGES.match(m.group(0)):     # 「王示範涉嫌…」: the accused comes first; 「起訴王示範」「糾正某局」 name them after
        sent = sent[:m.start() - start]
    def accused_in(rx: re.Pattern) -> bool:  # a name followed by 「稱」「表示」 is the one speaking, not the one accused
        return any(not SPEAKS.match(sent, x.end()) for x in rx.finditer(sent))
    named = any(accused_in(re.compile(re.escape(a))) for a in accused) or accused_in(TITLED) or CENSURED.search(sent) \
        or any(not ACCUSER.search(x.group(0)) for x in AGENCY_NAMED.finditer(sent))
    return m.group(0) if named else ""


def judicial_without_a(c: dict) -> bool:
    """A firm 屬實-type verdict on a court or prosecutor step (起訴, 判決, 羈押…) with no A-tier record — judgment,
    ruling or prosecutors' press release (principles §3.5). Media reports alone cap it at 證據不足. A claim that only
    mentions a court word without being about a case step (a bill on 憲法法庭判決, 1947 history) carries
    `judicial_exempt: "<reason>"`."""
    if c.get("verdict") not in TRUE_V or c.get("judicial_exempt") or c.get("no_official_record") or not judicial_text(c.get("text") or ""):
        return False
    return "A" not in {tier_for(e.get("url") or "", e.get("tier")) for e in c.get("evidence") or [] if e.get("url")}


def judicial_detail_thin(c: dict) -> bool:
    """A firm verdict on a judicial step that leaves no public document (他字案, 簽結, bail, courtroom events marked
    `no_official_record`) resting on less than one B-tier source or two independent general-media outlets (§3.5)."""
    if c.get("verdict") not in TRUE_V or c.get("judicial_exempt"):
        return False
    if not (c.get("no_official_record") or no_record_text(c.get("text") or "")):
        return False
    ev = [(tier_for(e.get("url") or "", e.get("tier")), e.get("publisher") or urlparse(e["url"]).netloc if e.get("url") else "")
          for e in c.get("evidence") or [] if e.get("url")]
    if any(t in ("A", "B") for t, _ in ev):
        return False
    return len({p for t, p in ev if t == "C" and p}) < 2


AGENCY_SHORT = {"中央選舉委員會": ("中選會",), "臺灣高等檢察署": ("高檢署",), "台灣高等檢察署": ("高檢署",),
                "公民監督國會聯盟": ("公督盟",), "內政部移民署": ("移民署",), "國防部空軍司令部": ("空軍",), "中華民國空軍": ("空軍",),
                "全國法規資料庫": ("法第", "條例", "憲法", "》第", "法》")}   # a publisher the explanation calls by its short name


def unsourced_explanation(c: dict) -> bool:
    """A judged claim whose explanation names none of the sources attached to it (principles §6.2): 「報導指」「有報導」
    say nothing about who reported it."""
    if c.get("verdict") in ("屬於意見", "無法確認", "證據不足") or not (c.get("explanation") or "").strip():
        return False
    pubs = [(e.get("publisher") or "").strip() for e in c.get("evidence") or [] if e.get("url")]
    pubs = [p for p in pubs if p]
    ex = c["explanation"].replace("臺", "台")
    return bool(pubs) and not any(re.sub(r"^(?:臺灣|台灣)", "", p.replace("臺", "台"))[:2] in ex
                                  or any(a in ex for a in AGENCY_SHORT.get(p, ())) for p in pubs)


MANY_OUTLETS = re.compile(r"多家(?:媒體|外媒|新聞)?(?:報導|轉載)|多方(?:報導|證實)|(?:等|及)多家媒體")


def many_outlets_thin(c: dict) -> bool:
    """「多家媒體報導」 with fewer than two attached outlets that are not D-tier (principles §6.2)."""
    t = QUOTED.sub("", c.get("explanation") or "")
    if not MANY_OUTLETS.search(t):
        return False
    outlets = {re.sub(r"^(?:臺灣|台灣)", "", e.get("publisher") or "")[:2] for e in c.get("evidence") or []
               if e.get("url") and e.get("publisher") and tier_for(e["url"], e.get("tier")) != "D"}
    return len(outlets) < 2


# the post's own judging words in a 貼文稱 line go in 「」 (principles §6.3) unless the line names who said them
SPEAKER_VERB = re.compile(r"罵|反駁|轟|嗆|痛批|怒")       # 「某名嘴罵敗類」 already says who used the word
POST_JUDGE = re.compile(r"抹黑|造謠|說謊|謊言|賣國|賣台|黑心|傲慢|自肥|嫁禍|斷章取義|紅統|醜聞|無恥|可恥|敗類|狗官")


def unquoted_judging(line: str) -> str:
    """The first judging word in a 貼文稱 line that is neither in 「」 nor after a named speaker (「某某批…」)."""
    u = QUOTED.sub(lambda m: "\0" * len(m.group()), line or "")
    for m in POST_JUDGE.finditer(u):
        if not (SAID_BY.search(u[:m.start()]) or SPEAKER_VERB.search(u[:m.start()])):
            return m.group()
    return ""


# principles §1: a screenshot can hold other people's comments. Each part starts under a header with an account and
# a time (「Alex Lin」「4小時」); 讚 / 回覆 / 作者 mark a comment thread rather than a shared post or news card.
SHOT_TIME = re.compile(r"(?:^|\s)\d{1,2}\s?(?:小時|分鐘|天|週)(?:前)?\s*$|^(?:昨天|剛剛)$")
SHOT_REPLY = re.compile(r"讚|回覆|作者|留言|Reply|Like")
SHOT_SAID = re.compile(r"截圖|留言|回覆|網友")


def screenshot_parts(ocr: str) -> list[tuple[str, str]]:
    """(header, text) parts of a screenshot's image text, split at account-and-time header lines."""
    lines, parts, cur, head = (ocr or "").split("\n"), [], [], ""
    for k, line in enumerate(lines):
        if SHOT_TIME.search(line.strip()):
            if cur:
                parts.append((head, " ".join(cur)))
            head, cur = " ".join(lines[max(0, k - 2):k + 1]), []
        else:
            cur.append(line)
    parts.append((head, " ".join(cur)))
    return parts


def _pairs(t: str) -> set[str]:
    t = re.sub(r"\s+", "", t or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def from_others_comment(line: str, caption: str, ocr: str, poster: str) -> bool:
    """A 貼文稱 line taken from someone else's comment in a screenshot, without saying whose it is: it matches a
    later part of the image text (under another account, in a thread with 讚／回覆／作者), not the caption."""
    want = _pairs(QUOTED.sub("", line))
    if len(want) < 6 or SHOT_SAID.search(line) or SAID_BY.search(line) or SPEAKER_VERB.search(line):
        return False
    if len(want & _pairs(caption)) / len(want) >= 0.2:
        return False
    parts = screenshot_parts(ocr)
    best = max(((len(want & _pairs(t)) / len(want), i) for i, (_, t) in enumerate(parts)), default=(0, 0))
    if best[0] < 0.4 or best[1] == 0:
        return False
    head, text = parts[best[1]]
    return (not poster or poster not in head) and bool(SHOT_REPLY.search(head + text))


# outlets an explanation may name (§6.2 只點名有附上的來源); several names point at one publisher
OUTLETS = list(_L.get("outlets") or [])
OUTLET_ALIAS = dict(_L.get("outlet_alias") or {})   # other ways an attached source shows the same outlet: names, domain
OUTLET_RX = re.compile("|".join(sorted(map(re.escape, OUTLETS), key=len, reverse=True)))
REPOST = re.compile(r"轉載|轉述|引述|引用|刊登")
SEARCHED = re.compile(r"搜尋|查過|查詢|檢索|查閱|另查|查了")
SUBJECT = re.compile(r"刪|凍|砍|告|控|廢止|停播|關掉|對")
# a name in these clauses is not cited as a source (§6.2): what was NOT found (NOT_REPORTED), the post's own image, a D-tier outlet
# named only to say it is not used, or the outlet as the topic (its programme, its apology, its bid)
NOT_REPORTED = re.compile(r"未查到|沒有查到|沒有找到|未找到|找不到|沒有提到|沒有這句|沒有看到|沒看到|沒有寫|未能|無法開啟|未取得|也沒有|只在")
CLAUSE_TOPIC = re.compile(r"合辦|得標|標案|抗議|專題|下架|老三台|條款|邀約|專訪中|新聞網|改標題|無線台|報導中當事人|評價|開播")   # the outlet is what the sentence is about
RELAYED = re.compile(r"據.{1,20}?(?:報導|整理)|整理稱|整理，")                       # 「據中央社報導，路透引述…」: the relay is the source
IMAGE = re.compile(r"截圖|畫面|圖卡|新聞卡|附圖|貼文附")
NOT_USED = re.compile(r"D ?級|不作為判定依據|不作為依據")
TOPIC_AFTER = re.compile(r"^(?:致歉|道歉|得標|排第|貼文|節目|記者|稿|的標題|新聞排|《|\0|刪|凍)")
PART_OF_WORD = {"天下": "當", "明報": "說大", "上報": "線", "中時": "台訪高國初當小那這"}   # 「當天下午」「說明報導」「四季線上報導」「訪中時說」


def _clause(t: str, start: int, end: int) -> str:
    a = max(t.rfind(x, 0, start) for x in "。；") + 1
    b = min([i for i in (t.find(x, end) for x in "。；") if i >= 0] or [len(t)])
    return t[a:b]


def not_cited(t: str, start: int, end: int) -> bool:
    """The outlet named at t[start:end] is not cited as this claim's source (see NOT_REPORTED, IMAGE, NOT_USED…)."""
    name, cl = t[start:end], _clause(t, start, end)
    if t[max(0, start - 1):start] and t[start - 1] in PART_OF_WORD.get(name, ""):
        return True
    before = cl[:cl.find(name)] if name in cl else ""
    after = cl[cl.find(name) + len(name):] if name in cl else ""
    return bool(NOT_REPORTED.search(cl) or IMAGE.search(cl) or NOT_USED.search(cl) or CLAUSE_TOPIC.search(cl)
                or RELAYED.search(before) or (REPOST.search(after) and not REPOST.match(after.lstrip()))   # the outlet that reposted is still a source
                or REPOST.search(t[max(0, start - 4):start]) or TOPIC_AFTER.match(t[end:].lstrip())
                or SEARCHED.search(t[t.rfind("。", 0, start) + 1:start]))


def unattached_outlets(c: dict) -> list[str]:
    """Outlets named in a claim's explanation that are not among its attached sources (principles §6.2). The original
    in 「路透報導，新頭殼轉載」 (a name followed a few characters later by 轉載／引述), names in a search record (「搜尋
    中央社…」) and names inside quotation marks are left alone; the outlet that reposted must be attached."""
    t = QUOTED.sub(lambda m: "\0" * len(m.group()), c.get("explanation") or "")
    pubs = " ".join((e.get("publisher") or "") + " " + (e.get("title") or "") + " " + (e.get("url") or "")
                    for e in c.get("evidence") or [])
    out = []
    for m in OUTLET_RX.finditer(t):
        name = m.group()
        if not_cited(t, m.start(), m.end()):
            continue
        if (name in pubs or any(x.lower() in pubs.lower() for x in OUTLET_ALIAS.get(name, [])) or (REPOST.search(t[m.end():m.end() + 12]) and not REPOST.match(t[m.end():].lstrip()))   # 「路透報導，新頭殼轉載」: the original may be unattached, the repost may not
                or SEARCHED.search(t[max(0, m.start() - 20):m.start()])
                or SUBJECT.search(t[max(0, m.start() - 2):m.start()]) or t[m.end():m.end() + 2] in ("預算", "董事", "總經")):   # 「刪公視」: the outlet is the topic      # 「搜尋中央社、公視…均找不到」 is a search record
            continue
        if name not in out:
            out.append(name)
    return out


def tazi_without_stage(c: dict) -> bool:
    """他字案 written without saying it is the investigation stage (§9.4)."""
    t = c.get("text") or ""
    return "他字案" in t and not re.search(r"調查階段|調查中|屬調查", t)


# 「據聯合報報導」; a non-media source (an NGO, a museum, a database) is 「依某基金會資料」 (§8.3 point 6)
MEDIA_SAID = re.compile(r"據.{1,40}?報導|報導(?:指|稱|說|提到)|媒體報導|[報導]{2}中|[據依].{1,40}?(?:資料|整理|報告|統計)"
                        r"|^[^，。；]{1,20}?\s?\d{4}-\d{2}(?:-\d{2})?\s?\S{0,4}?(?:報導|刊出)")   # 「聯合報 2026-09-17 報導，…」 already says who


def media_only_unattributed(f: dict) -> bool:
    """A fact resting only on general media (C) with no 「據〇〇報導」 in its text (principles §8.3)."""
    return f.get("needs_sources") in ("c_only", "single") and not MEDIA_SAID.search(f.get("text") or "")


def _bigrams(t: str) -> set[str]:
    return {t[i:i + 2] for i in range(len(t) - 1)}


BACK_REF = re.compile(r"此事|這件事|此說|上述|這項")


def support_sentences(explanation: str, claim: str) -> list[str]:
    """The sentences of an explanation (quotes left out) the verdict rests on: the one sharing the most two-character
    pieces with the claim, any other sharing at least two, and any that refers back (「此事」「上述」). The rest
    usually tell who reacted or who spotted an error."""
    cb = _bigrams(QUOTED.sub("", claim))
    sents = [x for x in re.split(r"[。；]", QUOTED.sub("", explanation or "")) if x.strip()]
    if not sents:
        return []
    top = max(sents, key=lambda x: len(_bigrams(x) & cb))
    return [x for x in sents if x is top or len(_bigrams(x) & cb) >= 2 or BACK_REF.search(x)]


def one_side_claim(c: dict) -> bool:
    """A 正確-type verdict whose explanation rests on a politician's statement, with no A/B source. Only the sentences
    the verdict rests on are read (support_sentences), and a politician who is the claim's own subject (「立委某某質詢…」
    for a claim about that questioning, with no figure or 「揭露」 in it) is what happened, not a side's account of it."""
    text = c.get("text") or ""
    if c.get("verdict") not in ("正確", "數據正確", "事件屬實") or SAYS.search(text):
        return False
    tiers = {tier_for(e.get("url") or "", e.get("tier")) for e in c.get("evidence") or [] if e.get("role") != "被查核對象"}
    e = c.get("explanation") or ""
    backed = BACKED.search(e) or (RESPONDED.search(e) and not DENIED.search(e))
    def own_act(m: re.Match) -> bool:   # 「王某與部長爭…」 for 「立委王某質詢部長」: the act is the claim, not a figure from it
        name = m.group(2).strip()[:3]
        return len(name) >= 2 and name[:2] in text and not re.search(r"\d|揭露|爆料|指出", text)
    def labelled(m: re.Match) -> bool:  # the explanation already says so: 「這是某某的說法」
        name = m.group(2).strip()[:3]
        return len(name) >= 2 and bool(re.search(rf"{re.escape(name[:2])}[一-鿿]?的(?:說法|指控|主張)", e))
    side = any(not own_act(m) and not labelled(m) for x in support_sentences(e, text) for m in ONE_SIDE.finditer(x))
    return side and not backed and not tiers & {"A", "中國官方"}   # a B outlet relaying the councillor is still one side


TRUE_SET = {"正確", "大致屬實", "事件屬實", "政策屬實", "數據正確", "確實說過"}
NOT_FOUND = re.compile(r"未找到|查無|找不到|沒有查到|沒有找到")


def true_without_source(c: dict) -> bool:
    """A 屬實-type verdict with nothing attached (§6.2): a screenshot alone is the weakest evidence (§2.2). A roundup's
    overview claim, which points to the report's other claims, is left alone."""
    return (c.get("verdict") in TRUE_SET and not c.get("evidence")
            and not re.search(r"彙整|抽查|各項見本報告|被查核的對象", c.get("explanation") or ""))   # 「圖片即被查核的對象」: the image is what is checked


def not_found_unsearched(c: dict) -> bool:
    """「未找到」 in the explanation while the search record says nothing was searched (CLAUDE.md: 「找不到」要真的查過)."""
    return "未另行搜尋" in (c.get("search_summary") or "") and bool(NOT_FOUND.search(c.get("explanation") or "")) \
        and not c.get("official_search")


TEMPLATE_EXPL = re.compile(r"^貼文(?:所說的事件|所引的發言)?與.{1,40}的(?:報導|紀錄)(?:或(?:資料|紀錄))?一致。?$|^(?:依截圖|依截圖公告|未核對|未查證|未另查)。?$")
WIKI_AS_SOURCE = re.compile(r"[（(][^）)]*維基百科[^）)]*[）)]|據維基百科|依維基百科|維基百科[^，。；]{0,10}(?:記載|記述|寫)")


def template_explanation(c: dict) -> bool:
    """An explanation that says only that the post matches the reports, or only 「依截圖」 (§4: say what was found)."""
    return bool(TEMPLATE_EXPL.search((c.get("explanation") or "").strip()))


def empty_explanation(c: dict) -> bool:
    """No explanation at all on a claim that is judged (§4)."""
    return c.get("verdict") not in (None, "屬於意見") and not (c.get("explanation") or "").strip()


# ---- checks added 2026-12 (principles coverage review): reminders first; lint_text --warn shows how many ----

WIDER = re.compile(r"未核對(?!逐字稿)|未能核對|只有一方說法|僅有一方說法|未查閱全文|未看到全文|未能取得全文")


def wider_than_checked(c: dict) -> str:
    """§10.4 point 1: a firm 屬實-type verdict (大致屬實 may leave a detail unchecked) whose own explanation says the
    check did not reach that far. 「原貼文含影片，本站未檢視」 is the usual disclosure, not this."""
    m = WIDER.search(c.get("explanation") or "") if c.get("verdict") in TRUE_SET - {"大致屬實"} else None
    return m.group(0) if m else ""


def unknown_unsearched(c: dict) -> bool:
    """§0.4, §4: 無法確認／證據不足 with no record of where was searched (search_summary, search_log, official_search)."""
    return c.get("verdict") in ("無法確認", "證據不足") and not any(
        c.get(k) for k in ("search_summary", "search_log", "official_search"))


def unknown_without_missing(c: dict) -> bool:
    """OUTPUT_SPEC: 無法確認／證據不足 says what is missing (the page shows it under 還缺什麼)."""
    return c.get("verdict") in ("無法確認", "證據不足") and not (c.get("missing") or "").strip()


def wrong_without_rebuttal(c: dict) -> bool:
    """§4: 錯誤 needs a record that contradicts the post; sources only marked 支持／背景 may be the wrong role."""
    ev = [e for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("role") != "被查核對象"]
    return c.get("verdict") == "錯誤" and bool(ev) and not any("反駁" in (e.get("role") or "") for e in ev)


CLOSED = re.compile(r"簽結|(?<!起訴或)不起訴|無罪|查無不法")
CLEARED = re.compile(r"證實(?:清白|無|沒有|並無|根本)|清白|造謠|抹黑|誣告|冤枉")


def closed_case_as_proof(c: dict) -> bool:
    """§4: a closed case, 不起訴 or 無罪 does not prove someone innocent nor the accuser a liar. 大致屬實 is the most
    §4 allows for such a claim, with the explanation giving the actual legal result, so it passes; words inside quotes
    (the post's own 「抹黑」) don't count."""
    return (c.get("verdict") in TRUE_SET and c.get("verdict") != "大致屬實"
            and bool(CLOSED.search(c.get("explanation") or ""))
            and bool(CLEARED.search(QUOTED.sub("", c.get("text") or ""))))


ADMITTED = re.compile(r"(?<![不否])認罪")


def plea_unsourced(text: str, sources: str) -> bool:
    """§6.3: 「坦承」 is not 「認罪」 — 本站's own 認罪 needs a source or the claim to say so."""
    return bool(ADMITTED.search(QUOTED.sub("", text or ""))) and not ADMITTED.search(sources)


def _bigrams(t: str) -> set[str]:
    t = re.sub(r"[^\u4e00-\u9fff]", "", t or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def title_states_unproven(r: dict, ratio: float = 0.7) -> str:
    """§6.0: the event title written as fact from a claim judged 錯誤／證據不足／無法確認 (no 網傳／指 etc. in it)."""
    title = r.get("event_title") or ""
    tb = _bigrams(title)
    if len(tb) < 4 or TITLE_ATTRIB.search(title):
        return ""
    for c in r.get("claims") or []:
        if c.get("verdict") in ("錯誤", "證據不足", "無法確認") and len(tb & _bigrams(c.get("text") or "")) >= ratio * len(tb):
            return c.get("text") or ""
    return ""


UNCHECKED_PART = re.compile(r"本次未查[^。]*")
NOT_ACCUSATION = re.compile(r"檢舉[^、，；]{0,6}獎金|詐騙園區|防詐|反詐")   # a crime word that accuses no one


def roundup_unchecked_crime(r: dict) -> str:
    """§6.3: a roundup judged 屬實 while its 本次未查 list holds a named crime accusation."""
    if r.get("verdict_tag") not in TRUE_V or not ROUNDUP.search(r.get("summary") or ""):
        return ""
    m = UNCHECKED_PART.search(r.get("summary") or "")
    return m.group(0) if m and CRIME.search(NOT_ACCUSATION.sub("", m.group(0))) else ""


def undated_sources(c: dict) -> int:
    """§6.1: every source of a 屬實-type verdict carries its publication date."""
    if c.get("verdict") not in TRUE_SET:
        return 0
    return sum(1 for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("url") and not (e.get("date") or "").strip())


ONGOING = re.compile(r"仍在|仍未|尚未|審查中|審理中|偵查中|至今|迄今|目前仍")
SAID_BEFORE = re.compile(r"稱|表示|說|指出?|自述|供稱|作證|回應")    # 「某部長稱協定尚未生效」 reports what was said then
NOT_A_STATE = re.compile(r"偵查中羈押|審判中羈押|尚未死亡")              # a legal term or testimony, not a status


def ongoing_without_as_of(text: str) -> bool:
    """§6.1: a state that can change (「尚未」「審理中」) says 「截至〇〇」 so a reader knows when it was true; a dated
    clause (「2025-12 時尚未付委」, 「當時仍在審」) already says when."""
    t = QUOTED.sub("", text or "")
    if re.search(r"截至|截止|為止|當時|\d{4}[-年]\d{1,2}(?:[-月]|(?!\d))", t):
        return False
    return any((m := ONGOING.search(cl)) and not SAID_BEFORE.search(cl[:m.start()]) and not NOT_A_STATE.search(cl)
               for cl in re.split(r"[，。；！？]", t))


REPOSTER = re.compile(r"Yahoo|雅虎|LINE ?TODAY|LINE ?Today|MSN|PChome|HiNet|Google 新聞", re.I)
REPOSTED_AT = re.compile(r"[（(][^）)]*(?:刊登|轉載)[^）)]*[）)]")        # 「某新聞網（Yahoo 新聞刊登）」 names the outlet


def reposted_publisher(c: dict) -> list[str]:
    """§6.2: a portal that reposts another outlet's story: name the outlet that wrote it."""
    return sorted({e.get("publisher") for e in c.get("evidence") or []
                   if isinstance(e, dict) and REPOSTER.search(REPOSTED_AT.sub("", e.get("publisher") or ""))
                   and "編輯室" not in (e.get("publisher") or "")})         # 「Yahoo 新聞編輯室」 writes its own stories


INTERNAL_DATA = re.compile(r"政策庫|同主題報告")


def internal_data_notes(r: dict) -> list[tuple[str, str]]:
    """§6.0: the policy library and other internal files named in public text, including the revision notes the
    public 更正紀錄 shows."""
    out = [(f"revisions[{i}]", v.get("change") or "") for i, v in enumerate(r.get("revisions") or [])
           if isinstance(v, dict) and INTERNAL_DATA.search(v.get("change") or "")]
    return out


SCAM_METHOD = re.compile(r"[^。；]*詐騙手法[^。；]*")
COMPANY = re.compile(r"公司|企業|集團|股份|有限|工作室|商行|銀行")
CONVICTED = re.compile(r"判決|判刑|定讞|165|起訴|警方")


def scam_beside_company(text: str) -> bool:
    """§9.4: 「詐騙手法」 in the same sentence as a company, with no ruling or police finding to rest on."""
    return any(COMPANY.search(m.group(0)) and not CONVICTED.search(m.group(0))
               for m in SCAM_METHOD.finditer(QUOTED.sub("", text or "")))



# 「某某：「…」」 is a quote only when the quote ends the clause; 「某某：「晨星」基金會…」 names something
QUOTED_SPEAKER = re.compile(r"^(?:（截圖）\s*([^，。；：:「」（）\s]{2,6})[：:]|([^，。；：:「」（）\s]{2,6})(?:[：:]\s*「[^」]+」(?=[，。；、]|$)|稱|表示|說[：:]))")
JUDGES_SAYING = re.compile(r"，[^，]*(?:與.{0,12}不符|有誤)$")      # the claim goes on to judge what was said: its substance is judged
POST_ITSELF = re.compile(r"貼文|截圖|發文者|作者|附圖|網傳|報導|新聞|檢方|水利署|自")   # 自稱: the person on themself    # 「貼文稱…」 is the post's own claim, judged on substance


def quote_judged_true(c: dict) -> bool:
    """A claim that reports someone's words (「某某：…」「某某稱…」) judged 正確 or 大致屬實: such a claim is 確實說過
    (§6.3), or it reads as the site vouching for what was said. A reminder, since a roundup item can start with a
    name as its heading (「某某：涉案，一審判決」) and rightly be judged on the record."""
    m = QUOTED_SPEAKER.match(c.get("text") or "")
    return (c.get("verdict") in ("正確", "大致屬實") and bool(m) and not POST_ITSELF.search(m.group(1) or m.group(2))
            and not JUDGES_SAYING.search(c.get("text") or ""))


def said_label_without_said_claim(r: dict) -> bool:
    """The summary is labelled 確實說過 but no claim is (§6.3: the claim and the summary both say 確實說過)."""
    claims = r.get("claims") or []
    label = (r.get("summary") or "").split("：", 1)[0].strip()
    return label == "確實說過" and bool(claims) and all(c.get("verdict") != "確實說過" for c in claims)


# ---- 2026-12-17: the two rules the sample audit found wrong most often (原話 §3.1, 日期 §6.1); reminders only ----

# a quote said by someone: 「某某稱「…」」「某某：「…」」. The kit keeps no full text of sources: what it has is each
# source's headline (`title`) and the excerpt the checker copied from it (`quote`)
SAID_QUOTE = re.compile(r"(?:稱|表示|說|指出|強調|坦言|直言|回應|批評|批|質疑|宣稱|聲稱|寫道|提到|透露|說明|喊話|反駁|澄清|承認|坦承|自述|直指)"
                        r"\s*[：:，,]?\s*「([^「」]+)」|[：:]\s*「([^「」]+)」")
ELLIPSIS = re.compile(r"…+|⋯+|\.{3,}|（略）|\(略\)")
POST_SPEAKER = re.compile(r"(?:貼文|發文者|原文|作者|網傳|截圖|圖卡|附圖|網友|留言)[^，。；「」]{0,6}$")   # the post's own words: checked against the post (fix_wording lines), not the sources
QUOTE_MIN = 6          # shorter quotes are usually a term (「中配」「髮夾彎」), not someone's sentence


def _plain(t: str) -> str:
    return "".join(ch for ch in (t or "") if ch.isalnum()).lower()


def quote_not_in_source(c: dict) -> list[str]:
    """§3.1, §8.7: quotes attributed to someone (「某某稱「…」」) in a claim or its explanation that appear in none of
    the claim's sources as far as the kit can see: their headlines and the excerpts the checker copied (`quote`). The
    kit caches no full text, so a quote from deeper in an article is flagged too: open the source and check it. A
    quote cut with 「…」 counts when every piece of it is there; punctuation and spaces are ignored."""
    ev = [e for e in c.get("evidence") or [] if isinstance(e, dict)]
    hay = " ".join(_plain(e.get("title") or "") + " " + _plain(e.get("quote") or "") for e in ev)
    if not hay.strip():
        return []
    out = []
    for t in (c.get("text") or "", c.get("explanation") or ""):
        for m in SAID_QUOTE.finditer(t):
            q = m.group(1) or m.group(2)
            if POST_SPEAKER.search(t[max(0, m.start() - 12):m.end() - len(q) - 2]):
                continue
            parts = [_plain(x) for x in ELLIPSIS.split(q)]
            parts = [x for x in parts if len(x) >= 4]
            if len(_plain(q)) < QUOTE_MIN or not parts:
                continue
            if not all(x in hay for x in parts) and q not in out:
                out.append(q)
    return out


FULL_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
KEY_DATE_DAYS = 3


def _day(t) -> dt.date | None:
    m = FULL_DATE.match(str(t or "").strip())
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


def key_date_mismatch(r: dict) -> list[tuple[str, str]]:
    """§6.1: [(field, text)] for key dates more than KEY_DATE_DAYS days from the date of the source they cite
    (`source_url`, looked up in the report's evidence), when both are full dates. A report written later about an
    earlier event, or a date taken from the article's publication instead of the event, both show up: check which."""
    dates: dict[str, dt.date] = {}
    for c in r.get("claims") or []:
        for e in c.get("evidence") or []:
            if isinstance(e, dict) and e.get("url") and (d := _day(e.get("date"))):
                dates.setdefault(e["url"].rstrip("/"), d)
    rows = [("key_dates", i, k) for i, k in enumerate(r.get("key_dates") or [])]
    rows += [(f"claims[{j}].key_dates", i, k) for j, c in enumerate(r.get("claims") or []) for i, k in enumerate(c.get("key_dates") or [])]
    out = []
    for field, i, k in rows:
        if not isinstance(k, dict):
            continue
        d, s = _day(k.get("date")), dates.get((k.get("source_url") or "").rstrip("/"))
        if d and s and abs((d - s).days) > KEY_DATE_DAYS:
            out.append((f"{field}[{i}]", f"{k.get('date')} {k.get('event') or ''}／來源日期 {s.isoformat()}"))
    return out


def warn_report(r: dict) -> list[tuple[str, str, str]]:
    """(field, warning, text) — privacy patterns in a report's reader-facing text, for a person to judge."""
    out = []
    texts = [("summary", r.get("summary")), ("event_title", r.get("event_title"))]
    for i, c in enumerate(r.get("claims") or []):
        texts += [(f"claims[{i}].{k}", c.get(k)) for k in ("text", "explanation")]
    texts += [(f"{s.get('id')}.text", s.get("text")) for s in r.get("statements") or [] if not s.get("key")]
    texts += [(f"post {pid}.note", v.get("note")) for pid, v in (r.get("post_verdicts") or {}).items()]
    # privacy only (§9): the actors of statements not in facts.json, and the internal notes on related candidates
    private = [x for s in r.get("statements") or [] if not s.get("key") for x in _actors(s, f"{s.get('id')}.")]
    private += [(f"related_candidates[{i}].note", x.get("note")) for i, x in enumerate(r.get("related_candidates") or [])
                if isinstance(x, dict)]
    for field, t in texts + private:
        if isinstance(t, str):
            out.extend((field, w, t) for w in warnings(t))
    for field, t in texts:                  # 本站's own wording (not the post's claims): a loaded word only when attributed
        if isinstance(t, str) and not field.endswith(".text") and field != "event_title" and loaded_sentence(t):
            out.append((field, "用語：評價字眼", t))
    for field, t in texts:                  # 本站's own wording: a crime word without the case stage
        u = LEGAL_NAME.sub("", QUOTED.sub("", t)) if isinstance(t, str) else ""   # 「貪污治罪條例」 names a law, not a crime
        if u and not field.endswith(".text") and CRIME.search(u) and not STAGE.search(u) and not CRIME_SAID.search(u):
            out.append((field, "用語：罪名沒寫案件階段", t))
    out += [(f"{s.get('id')}.points", "寫法：適合寫成時間軸", h) for s in r.get("statements") or []
            if not s.get("key") and (h := timeline_hint(s))]
    out += [(f"{s.get('id')}.text", f"寫法：指控沒寫被指控方的回應（{w}）", s.get("text") or "") for s in r.get("statements") or []
            if not s.get("key") and (w := accused_no_response(s))]
    out += [(f"claims[{i}].verdict", "判定：一方說法", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if one_side_claim(c)]
    # searched and not found (judicial_a.searched) keeps the verdict and goes on the list for the organizer (§3.5);
    # never searched is the one that blocks (lint_baseline.PROMOTED)
    out += [(f"claims[{i}].verdict", "判定：司法查無 A 級來源（已查）" if (c.get("official_search") or {}).get("where")
             else "判定：司法沒有 A 級來源", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if judicial_without_a(c)]
    out += [(f"claims[{i}].verdict", "判定：司法細節來源不足（要 B 級或兩家媒體）", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if judicial_detail_thin(c)]
    out += [(f"claims[{i}].verdict", "判定：屬實類判定沒有任何來源", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if true_without_source(c)]
    out += [(f"claims[{i}].explanation", "寫法：寫未找到但沒有查詢紀錄", c.get("explanation") or "")
            for i, c in enumerate(r.get("claims") or []) if not_found_unsearched(c)]
    out += [(f"claims[{i}].explanation", "寫法：說明只有樣板句", c.get("explanation") or "")
            for i, c in enumerate(r.get("claims") or []) if template_explanation(c)]
    out += [(f"claims[{i}].explanation", "寫法：說明空白", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if empty_explanation(c)]
    out += [(field, "寫法：維基百科寫成出處（D 級）", t) for field, t in texts
            if isinstance(t, str) and not field.endswith(".text") and WIKI_AS_SOURCE.search(QUOTED.sub("", t))
            and not re.search(r"維基百科[（(]?D", t)]   # 「只查到維基百科（D 級參考）」 is a disclosure, not a citation
    out += [(f"claims[{i}].explanation", "寫法：說明沒寫出處", c.get("explanation") or "")
            for i, c in enumerate(r.get("claims") or []) if unsourced_explanation(c)]
    out += [(f"claims[{i}].explanation", "寫法：寫多家報導但來源不到兩家", c.get("explanation") or "")
            for i, c in enumerate(r.get("claims") or []) if many_outlets_thin(c)]
    lines = [(f"claims[{i}].text", c.get("text") or "") for i, c in enumerate(r.get("claims") or []) if c.get("verdict") != "屬於意見"]
    lines += [(f"post {pid}.said", v.get("said") or "") for pid, v in (r.get("post_verdicts") or {}).items()]
    out += [(field, f"寫法：貼文的評價字眼沒加引號（{w}）", t) for field, t in lines if (w := unquoted_judging(t))]
    out += [(f"claims[{i}].explanation", f"寫法：點名了沒附上的來源（{'、'.join(w)}）", c.get("explanation") or "")
            for i, c in enumerate(r.get("claims") or []) if (w := unattached_outlets(c))]
    pv = r.get("post_verdicts") or {}
    if len(r.get("post_ids") or []) > 1 and not ROUNDUP.search(r.get("summary") or ""):   # §6.3: each post judged on its own
        out += [(f"post {pid}", "貼文沒有判定（多則貼文要各自判）", r.get("summary") or "")
                for pid in r.get("post_ids") or [] if not (pv.get(pid) or {}).get("verdict_tag")]
    out += [(f"claims[{i}].text", "寫法：他字案沒寫調查階段", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if tazi_without_stage(c)]
    # what was not checked is a line in the summary's 本次未查, not a 無法確認 claim (report_edit.py drop_unchecked)
    out += [(f"claims[{i}].text", "寫法：未查證項目寫成主張", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if (c.get("text") or "").lstrip().startswith("未查證項目")]
    claims = list(enumerate(r.get("claims") or []))
    out += [(f"claims[{i}].verdict", f"判定：判定比查證寬（說明寫「{w}」）", c.get("text") or "")
            for i, c in claims if (w := wider_than_checked(c))]
    out += [(f"claims[{i}].search_summary", "判定：無法確認沒有查詢紀錄", c.get("text") or "")
            for i, c in claims if unknown_unsearched(c)]
    out += [(f"claims[{i}].missing", "寫法：無法確認沒寫還缺什麼", c.get("text") or "")
            for i, c in claims if unknown_without_missing(c)]
    out += [(f"claims[{i}].evidence", "判定：錯誤沒有反駁的來源", c.get("text") or "")
            for i, c in claims if wrong_without_rebuttal(c)]
    out += [(f"claims[{i}].verdict", "判定：不起訴／簽結當成證實清白", c.get("text") or "")
            for i, c in claims if closed_case_as_proof(c)]
    out += [(f"claims[{i}].verdict", "判定：轉述某人的話判正確（應判確實說過）", c.get("text") or "")
            for i, c in claims if quote_judged_true(c)]
    if said_label_without_said_claim(r):
        out.append(("summary", "判定：摘要標確實說過，主張沒有判確實說過", r.get("summary") or ""))
    if re.search(r"說法屬實", r.get("summary") or "") and any(c.get("verdict") == "確實說過" for _, c in claims):
        out.append(("summary", "用語：確實說過只代表說過（摘要寫了說法屬實）", r.get("summary") or ""))
    said = " ".join([c.get("text") or "" for _, c in claims] + [e.get("title") or "" for _, c in claims
                                                               for e in c.get("evidence") or [] if isinstance(e, dict)])
    out += [(field, "用語：寫了認罪，主張與來源都沒有", t) for field, t in texts
            if isinstance(t, str) and not field.endswith(".text") and plea_unsourced(t, said)]
    if t := title_states_unproven(r):
        out.append(("event_title", "用語：標題把未證實的主張寫成事件", f"{r.get('event_title')}／{t}"))
    if t := roundup_unchecked_crime(r):
        out.append(("verdict_tag", "判定：彙整未查的罪名指控，總判定卻是屬實類", t))
    out += [(f"claims[{i}].evidence", f"寫法：來源沒有日期（{n} 筆）", c.get("text") or "")
            for i, c in claims if (n := undated_sources(c))]
    out += [(field, "寫法：狀態沒寫截至何時", t) for field, t in texts
            if isinstance(t, str) and (field.endswith("explanation") or field == "summary") and ongoing_without_as_of(t)]
    out += [(f"claims[{i}].evidence", f"寫法：轉載平台沒標原始媒體（{'、'.join(w)}）", c.get("text") or "")
            for i, c in claims if (w := reposted_publisher(c))]
    out += [(field, "用語：寫了內部資料名稱（政策庫）", t) for field, t in texts
            if isinstance(t, str) and not field.endswith(".text") and INTERNAL_DATA.search(QUOTED.sub("", t))]
    out += [(field, "用語：寫了內部資料名稱（政策庫）", t) for field, t in internal_data_notes(r)]
    out += [(field, "用語：詐騙手法寫在公司旁", t) for field, t in texts
            if isinstance(t, str) and not field.endswith(".text") and scam_beside_company(t)]
    out += [(f"claims[{i}]", "寫法：引號裡的話在來源標題與摘錄都找不到（打開來源核對）", q)
            for i, c in claims for q in quote_not_in_source(c)]
    out += [(field, f"寫法：關鍵日期和所引來源的日期相差超過 {KEY_DATE_DAYS} 天", t) for field, t in key_date_mismatch(r)]
    return out


THIN_OK_V = {"事件屬實", "大致屬實", "確實說過"}
GOV_SAID = re.compile(r"(?:發言人|政府|國務院|外交部|國台辦|部|委員會|局|署|辦公室)[^，。；]{0,6}(?:宣布|發布|公告|表示|聲稱)")   # the government is the speaker
ROUNDUP_ITEMS = "見本報告其他主張"       # a roundup claim pointing at the claims that check its items
SOURCE_SEARCHED = "來源查證"           # the search_summary note the 來源強度 rule asks for when no second source turns up


def thin_c_only(c: dict) -> bool:
    """No A/B source and fewer than two general-media (C) outlets (principles 來源強度: C only needs two or three
    independent outlets). Outlets are told apart by publisher, else by the site's domain."""
    ev = [e for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("url") and e.get("role") != "被查核對象"]
    if not ev and ROUNDUP_ITEMS in (c.get("explanation") or ""):
        return False                    # a roundup claim: each checked item has its own claim and sources in the report
    tiers = [tier_for(e["url"], e.get("tier")) for e in ev]
    if {"A", "B"} & set(tiers):
        return False
    if "中國官方" in tiers and (c.get("verdict") == "確實說過" or GOV_SAID.search(c.get("text") or "")):
        return False                    # what that government said or announced: its own record is the first-hand source
    return len({e.get("publisher") or urlparse(e["url"]).netloc or e["url"] for e, t in zip(ev, tiers, strict=True) if t == "C"}) < 2


SUICIDE_TITLE = re.compile(r"輕生|自殺|自縊|燒炭|跳樓|墜樓身亡")


def warn_payload(payload: dict, redact=()) -> list[tuple[str, str, str]]:
    """(where, warning, text) across the built page: a judged post with an empty 貼文稱 line, the same post judged
    differently under the same fact by different reports, an opinion post whose 貼文稱 line lists factual claims, 正確 with no A/B source, and media-only facts
    without 「據〇〇報導」."""
    out, seen = [], {}
    for f in payload.get("facts") or []:
        out += [(f.get("key", ""), "隱私：可能是公眾人物，公開版卻不顯示（people.yaml 補職稱）", f"{name}：{why}")
                for name, why in hidden_public_hints(f)]
        for m in f.get("mentions") or []:
            cv = {c.get("text"): c for c in (m.get("report") or {}).get("claims") or []}
            for c in cv.values():
                if c.get("verdict") == "正確" and not {tier_for(e.get("url") or "", e.get("tier"))
                                                      for e in c.get("evidence") or []} & {"A", "B"}:
                    out.append((m.get("report_id", ""), "判定：正確沒有 A／B 級來源", c.get("text") or ""))
                elif c.get("verdict") in THIN_OK_V and thin_c_only(c):   # searched and nothing more found: listed apart
                    rule = "判定：屬實類查無第二家來源（已查）" if SOURCE_SEARCHED in (c.get("search_summary") or "") else "判定：屬實類只有一家一般媒體"
                    out.append((m.get("report_id", ""), rule, c.get("text") or ""))
            for p in m.get("posts") or []:
                pid, v = p.get("post_id"), p.get("verdict")
                if v and v not in ("屬於意見",) and not p.get("claims"):
                    out.append((m.get("report_id", ""), "貼文稱列空白", pid))
                if v in WRONG_V | {"證據不足"} and p.get("claims") and all((cv.get(t) or {}).get("verdict") in TRUE_V for t in p.get("claims") or []):
                    out.append((m.get("report_id", ""), "判定的理由不在貼文稱列", pid))
                if v == "屬於意見" and any((cv.get(t) or {}).get("verdict") not in (None, "屬於意見") for t in p.get("claims") or []):
                    out.append((m.get("report_id", ""), "屬於意見的貼文列了事實主張", pid))
                if v:                  # the same post under the same fact, from different reports
                    seen.setdefault((f.get("key", ""), pid), {})[m.get("report_id", "")] = v
    out += same_claim_conflicts(payload)
    out += [(f.get("key", ""), "寫法：只有一般媒體，沒寫「據〇〇報導」", f.get("text") or "")
            for f in payload.get("facts") or [] if media_only_unattributed(f)]
    for f in payload.get("facts") or []:       # §9.3: source headlines are kept verbatim, so suicide wording has to be redacted
        for e in list(f.get("sources") or []) + [e for m in f.get("mentions") or [] for c in (m.get("report") or {}).get("claims") or []
                                                 for e in c.get("evidence") or []]:
            title = e.get("title") or ""
            for rx, repl in redact:                # the public page shows the title after public-redact.txt
                title = rx.sub(repl, title)
            if SUICIDE_TITLE.search(title):
                out.append((f.get("key", ""), "隱私：來源標題有自殺字眼", e.get("title") or ""))
    for (key, pid), rv in seen.items():
        if len(set(rv.values())) > 1:
            out.append((pid, "同一則貼文判定不一致", f"{key}：" + "、".join(f"{r}:{v}" for r, v in sorted(rv.items()))))
    return list(dict.fromkeys(out))


NUMBERS = re.compile(r"[\d,.\-–~～]+")


def verdict_ok_pairs() -> set[tuple[str, frozenset]]:
    """(fact key, {report, report}) the organizer decided may be judged differently (paths.MERGE_DECISIONS
    "verdict_ok", written by `merge_candidates verdict-ok`)."""
    import json
    from twmemokit import paths
    p = paths.MERGE_DECISIONS
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {(x["fact"], frozenset((x["a"], x["b"]))) for x in d.get("verdict_ok") or []}


def same_claim_conflicts(payload: dict, ratio: float = 0.6, ok: set | None = None) -> list[tuple[str, str, str]]:
    """Claims under the same fact, from different reports, that say nearly the same thing but one is judged 屬實-type
    and the other not (a subsidy cut judged 事件屬實 in one report and 缺乏脈絡 in another): the same substance should get the same verdict. Numbers are left out
    of the comparison (two claims sharing a figure can say different things), two roundup overviews are not compared,
    and pairs the organizer decided may differ (`ok`, default verdict_ok_pairs()) are skipped."""
    from difflib import SequenceMatcher
    ok = verdict_ok_pairs() if ok is None else ok
    out = []
    for f in payload.get("facts") or []:
        key = f.get("key", "")
        cs = [(m.get("report_id", ""), c.get("text") or "", c.get("verdict"), ROUNDUP.search(c.get("explanation") or ""))
              for m in f.get("mentions") or []
              for c in (m.get("report") or {}).get("claims") or [] if c.get("verdict") not in ("屬於意見", None)]
        for i, (r1, t1, v1, u1) in enumerate(cs):
            for r2, t2, v2, u2 in cs[i + 1:]:
                if r1 == r2 or (v1 in TRUE_V) == (v2 in TRUE_V) or (u1 and u2) or (key, frozenset((r1, r2))) in ok:
                    continue
                if SequenceMatcher(None, NUMBERS.sub("", t1), NUMBERS.sub("", t2)).ratio() >= ratio:
                    out.append((key, "同一件事判定不一致", f"{r1}「{t1[:30]}」{v1}／{r2}「{t2[:30]}」{v2}"))
    return out
