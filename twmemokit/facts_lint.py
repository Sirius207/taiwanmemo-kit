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
PRIVACY = {name: re.compile(pat) for name, (_, pat) in PRIVACY_RULES.items()}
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
GENERIC_KG = re.compile(rf"(?:一家|私立|公立|該|這家|某|一所|家|間|市立|非營利|立案|區|市|縣|對|的|在|起|與|和|及|於|席|另|{PLACES})$")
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
TITLE_ATTRIB = re.compile(r"網傳|被指|遭指|被控|指控|稱|批|質疑|說法|回應|指|評論|諷刺|貼文")


# in 本站's summaries, explanations and post notes: the clearly evaluative words, checked sentence by sentence
OWN_LOADED = re.compile(r"逼問|正告|痛批|狂批|怒批|怒嗆|狂嗆|開嗆|嗆聲|(?<!變)酸(?!性|雨|辣|菜|奶|鹼|痛|梅|甜|楚)|轟(?!炸|動|隆)|卸責|甩鍋|護航|抹黑|作秀|打臉|賣國|洗腦|封殺|癱瘓|扭曲|謠言|造謠|惡意(?!程式|檔案|軟體|連結)|掐頭去尾|側翼|強推|強行|羞辱|阻擾|推給|說謊")
# principles §9.4: a crime word in our own text says the case stage in the same sentence
CRIME = re.compile(r"謊報|圖利|詐騙|詐欺|遭詐|造假|偽造|吃案|貪污|收賄|共諜|賄選|洗錢|背信|侵占")
CRIME_SAID = re.compile(r"評論|評價|說法|貼文|網傳|報導|稱|指|批|質疑")      # someone's claim, not 本站's finding
STAGE = re.compile(r"起訴|判決|判刑|判處|判\d|判[一二三四五六七八九十]|[一二三]審|更[一二三]審|改判|宣判|定讞|不起訴|緩起訴|他字案|偵查|偵辦|移送|未確定|尚未判決|上訴|無罪|檢方指|涉嫌|罪嫌|羈押|收押|聲押|交保|搜索|約談|法第|條文|續押|裁定|判有罪|有罪|查扣")
OWN_ATTRIB = re.compile(r"主張|認為|表示|報告|報導|所稱|說|評論|評價")


def loaded_sentence(text: str) -> bool:
    """A sentence of our own text uses an evaluative word without saying whose word it is."""
    t = QUOTED.sub("", text or "")
    return any(OWN_LOADED.search(x) and not TITLE_ATTRIB.search(x) and not OWN_ATTRIB.search(x) for x in re.split(r"[。；]", t))


# statute and place names that contain a loaded or crime word (貪污治罪條例, 澄清湖), and debates about a legal standard
LEGAL_NAME = re.compile(r"[\u4e00-\u9fff]{0,10}條例|[\u4e00-\u9fff]{0,6}修正案|澄清湖|[\u4e00-\u9fff]{0,2}認定標準")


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
    out = [f"隱私：{name}" for name, pat in PRIVACY.items() if pat.search(t)]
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
        add(f"{s.get('id')}.disputed", s.get("disputed"))
        if disputed_issue(s):
            out.append((f"{s.get('id')}.disputed", "說法不一未標示", s.get("text") or ""))
        if d_only(s.get("evidence") or [], s.get("text")) and not s.get("unverified"):   # 部分證實 says what is unsupported
            out.append((f"{s.get('id')}.evidence", "D級當判定依據", s.get("text") or ""))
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


def lint_fact(f: dict) -> list[tuple[str, str, str]]:
    out = [("text", rule, f.get("text") or "") for rule in lint(f.get("text") or "")]
    for j, p in enumerate(f.get("points") or []):
        out.extend((f"points[{j}]{part}", rule, t) for part, t in _point_fields(p) for rule in lint(t))
    if disputed_issue(f):
        out.append(("disputed", "說法不一未標示", f.get("text") or ""))
    out.extend(("disputed", rule, f["disputed"]) for rule in lint(f.get("disputed") or ""))
    if d_only(f.get("evidence") or [], f.get("text")) and not f.get("unverified"):
        out.append(("evidence", "D級當判定依據", f.get("text") or ""))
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
                                                                     for part, t in _point_fields(p)]
           if isinstance(t, str) for w in warnings(t)]
    if hint := timeline_hint(f):            # a story over time or several sides: write the points as a timeline (tools/points.py)
        out.append(("points", "寫法：適合寫成時間軸", hint))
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
                    r"|逼問|正告|痛批|狂批|怒批|怒嗆|狂嗆|開嗆|嗆聲|(?<!變)酸(?!性|雨|辣|菜|奶|鹼|痛|梅|甜|楚)|轟(?!炸|動|隆)")      # tone verbs (逼問, 酸, 正告…): rewrite as 追問, 批評, 稱
SAID_BY = re.compile(r"網傳|被指|遭指|被控|指控|稱|批|嘆|質疑|說法|回應|表示|認為|主張|報告|報導|聲明|起訴書|判決|說|掌握|疑似|新聞卡|標題")


# crime words that name a kind of crime, not an accusation against someone (詐騙園區, 打詐條例, 防詐騙)
GENERIC_CRIME = re.compile(r"詐騙(?:園區|集團|件數|案件數|產業)|打詐|防詐騙|反詐騙|賄選(?:界定|認定)|[\u4e00-\u9fff]{0,10}條例|造假的說法")


def attack_beside_true(mention: dict) -> list[tuple[dict, str]]:
    """(post, line) for a 屬實-type post whose 網傳 line uses an accusation word nobody is named as saying."""
    expl = {c.get("text"): c.get("explanation") or "" for c in (mention.get("report") or {}).get("claims") or []}

    def bare(t: str) -> bool:      # a crime word passes when the line or its claim's explanation gives the case stage
        u = GENERIC_CRIME.sub("", t)          # a quoted accusation word still needs a speaker (quotation marks alone don't say who)
        return any(not SAID_BY.search(u[:m.start()]) and not (CRIME.search(m.group()) and (STAGE.search(u) or STAGE.search(expl.get(t, ""))))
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
ONE_SIDE = re.compile(r"(議員|立委|黨團|發言人|參選人|候選人|黨部|競總|陣營)[^。；，]{0,14}?(質詢|指出|指稱|爆料|記者會|批評|批|稱|指)")
SAYS = re.compile(r"說|稱|指|批|表示|質疑|宣稱|強調")
# the explanation already says what else supports it: the other side confirmed or did not deny, or a record
BACKED = re.compile(r"未否認|沒有否認|證實|承認|坦承|附圖為|議事錄|會議紀錄|公報|說是")
# the side being criticised (agency, prosecutors, the official named) responded — counts unless the explanation says it denied
RESPONDED = re.compile(r"(市府|市長|縣府|局|處|署|地檢|檢方|警方|部|公司|業者)[^。；，]{0,6}?(稱|表示|說明|回應|致歉|道歉)")
DENIED = re.compile(r"(?<!未)(?<!沒有)否認")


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
    ev = [(tier_for(e.get("url") or "", e.get("tier")), e.get("publisher") or e.get("url", "").split("/")[2:3][0] if e.get("url") else "")
          for e in c.get("evidence") or [] if e.get("url")]
    if any(t in ("A", "B") for t, _ in ev):
        return False
    return len({p for t, p in ev if t == "C" and p}) < 2


def unsourced_explanation(c: dict) -> bool:
    """A judged claim whose explanation names none of the sources attached to it (principles §6.2): 「報導指」「有報導」
    say nothing about who reported it."""
    if c.get("verdict") in ("屬於意見", "無法確認", "證據不足") or not (c.get("explanation") or "").strip():
        return False
    pubs = [(e.get("publisher") or "").strip() for e in c.get("evidence") or [] if e.get("url")]
    pubs = [p for p in pubs if p]
    return bool(pubs) and not any(re.sub(r"^(?:臺灣|台灣)", "", p)[:2] in c["explanation"] for p in pubs)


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
REPOST = re.compile(r"轉載|轉述|引述|引用")
SEARCHED = re.compile(r"搜尋|查過|查詢|檢索")
SUBJECT = re.compile(r"刪|凍|砍|告|控")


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
        if name == "中時" and t[max(0, m.start() - 1):m.start()] in ("高", "國", "初", "當", "小", "那", "這"):   # 「高中時」「當中時」 are not 中時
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


def one_side_claim(c: dict) -> bool:
    """A 正確-type verdict whose explanation rests on a politician's statement, with no A/B source."""
    if c.get("verdict") not in ("正確", "數據正確", "事件屬實") or SAYS.search(c.get("text") or ""):
        return False
    tiers = {tier_for(e.get("url") or "", e.get("tier")) for e in c.get("evidence") or [] if e.get("role") != "被查核對象"}
    e = c.get("explanation") or ""
    backed = BACKED.search(e) or (RESPONDED.search(e) and not DENIED.search(e))
    return bool(ONE_SIDE.search(e)) and not backed and not tiers & {"A", "中國官方"}   # a B outlet relaying the councillor is still one side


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


def warn_report(r: dict) -> list[tuple[str, str, str]]:
    """(field, warning, text) — privacy patterns in a report's reader-facing text, for a person to judge."""
    out = []
    texts = [("summary", r.get("summary")), ("event_title", r.get("event_title"))]
    for i, c in enumerate(r.get("claims") or []):
        texts += [(f"claims[{i}].{k}", c.get(k)) for k in ("text", "explanation")]
    texts += [(f"{s.get('id')}.text", s.get("text")) for s in r.get("statements") or [] if not s.get("key")]
    texts += [(f"post {pid}.note", v.get("note")) for pid, v in (r.get("post_verdicts") or {}).items()]
    for field, t in texts:
        if isinstance(t, str):
            out.extend((field, w, t) for w in warnings(t))
    for field, t in texts:                  # 本站's own wording (not the post's claims): a loaded word only when attributed
        if isinstance(t, str) and not field.endswith(".text") and field != "event_title" and loaded_sentence(t):
            out.append((field, "用語：評價字眼", t))
    for field, t in texts:                  # 本站's own wording: a crime word without the case stage
        u = QUOTED.sub("", t) if isinstance(t, str) else ""
        if u and not field.endswith(".text") and CRIME.search(u) and not STAGE.search(u) and not CRIME_SAID.search(u):
            out.append((field, "用語：罪名沒寫案件階段", t))
    out += [(f"{s.get('id')}.points", "寫法：適合寫成時間軸", h) for s in r.get("statements") or []
            if not s.get("key") and (h := timeline_hint(s))]
    out += [(f"claims[{i}].verdict", "判定：一方說法", c.get("text") or "")
            for i, c in enumerate(r.get("claims") or []) if one_side_claim(c)]
    out += [(f"claims[{i}].verdict", "判定：司法沒有 A 級來源", c.get("text") or "")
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
    return out


SUICIDE_TITLE = re.compile(r"輕生|自殺|自縊|燒炭|跳樓|墜樓身亡")


def warn_payload(payload: dict) -> list[tuple[str, str, str]]:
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
                if c.get("verdict") == "正確" and not {e.get("tier") for e in c.get("evidence") or []} & {"A", "B"}:
                    out.append((m.get("report_id", ""), "判定：正確沒有 A／B 級來源", c.get("text") or ""))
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
            if SUICIDE_TITLE.search(e.get("title") or ""):
                out.append((f.get("key", ""), "隱私：來源標題有自殺字眼", e.get("title") or ""))
    for (key, pid), rv in seen.items():
        if len(set(rv.values())) > 1:
            out.append((pid, "同一則貼文判定不一致", f"{key}：" + "、".join(f"{r}:{v}" for r, v in sorted(rv.items()))))
    return list(dict.fromkeys(out))


def same_claim_conflicts(payload: dict, ratio: float = 0.6) -> list[tuple[str, str, str]]:
    """Claims under the same fact, from different reports, that say nearly the same thing but one is judged 屬實-type
    and the other not (the 老福法 subsidy case): the same substance should get the same verdict."""
    from difflib import SequenceMatcher
    out = []
    for f in payload.get("facts") or []:
        cs = [(m.get("report_id", ""), c.get("text") or "", c.get("verdict")) for m in f.get("mentions") or []
              for c in (m.get("report") or {}).get("claims") or [] if c.get("verdict") not in ("屬於意見", None)]
        for i, (r1, t1, v1) in enumerate(cs):
            for r2, t2, v2 in cs[i + 1:]:
                if r1 != r2 and (v1 in TRUE_V) != (v2 in TRUE_V) and SequenceMatcher(None, t1, t2).ratio() >= ratio:
                    out.append((f.get("key", ""), "同一件事判定不一致", f"{r1}「{t1[:30]}」{v1}／{r2}「{t2[:30]}」{v2}"))
    return out
