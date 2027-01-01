// Facts page (prototype): a strip of months, then compact list | detail (data/facts.json, twmemokit/facts_data.py).
// The statement on each card is a verified fact. Verdicts belong to the posts that cited it, so the
// list stays greyscale and colour appears only in the detail's 「貼文如何引用這則事實」 section.
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const store = { set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
const LCOL = document.querySelector(".col.list");          // the list's scrolling column (desktop)
// narrow screens (facts.css @760px): the list doesn't scroll on its own, the page does, under the sticky month bar
const NARROW = matchMedia("(max-width: 760px)");
const TBAR = document.querySelector(".tbar");
// 所有月份: the strip opens over the list (nothing below moves) and closes on a pick, Esc or a click outside
function allMonths(open) {
  TBAR.classList.toggle("all", open);
  const b = $("#tall");
  b.setAttribute("aria-expanded", open); b.firstChild.textContent = open ? "收合" : "所有月份";
  if (!open) spy();
}
$("#tall").addEventListener("click", () => allMonths(!TBAR.classList.contains("all")));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && TBAR.classList.contains("all")) { allMonths(false); $("#tall").focus(); } });
document.addEventListener("click", (e) => { if (TBAR.classList.contains("all") && (!e.target.closest(".tbar") || e.target.closest(".mo"))) allMonths(false); });
const stickyTop = () => (NARROW.matches ? TBAR.offsetHeight : 0);
// site settings (config.yaml `site:`, twmemokit/settings.py) arrive as data/site.js
const SITE = window.FACTS_SITE || {};
const REPORT_FORM = SITE.report_form_url || "";        // 錯誤回報 form (hidden fields id, text, url, ver); empty = no link
const SITE_URL = SITE.url || "";
// FACTS_SITE.review: a review copy of the public site (a site's own export mode); no counting, no human review
const REVIEW = !!SITE.review;
// a site's own scripts, loaded before this one, add to the page through window.FACTS_EXT = [{…}]:
//   reportActions(id, text, hash, api) -> html beside the 回報 link; onClick(event, api) -> true when handled
//   init(api); facets {key: {label, get(f)}}; passes(f) -> bool; renderFilters(api, {opts, pop, counts});
//   selected(dropdown) / postsSelected() / pills() -> chips; postsFilters() / countExtras(api, matchQ, facetOk) -> html;
//   sorts {value: {cmp(a, b, byTime), timeNote}}; afterSort(shown); listGroup(api) -> {key(f), label(key)};
//   itemBadges(f) / cardBadges(f) / cardNotes(f) / reportBadges(report) -> html; factActions(f) -> html or undefined
//   (a site's internal page adds its review tools this way; see twmemokit/site_pages.py for *.internal.* files)
const EXT = window.FACTS_EXT || [];
let DATA, SEL = "", SHOWN = [], Q = "", U = false;   // U: also list 未證實說法 (無法確認／證據不足 claims)

const PC = { "國民黨": "var(--kmt)", "民進黨": "var(--dpp)", "民眾黨": "var(--tpp)" };
// post verdict -> one of six buckets, good -> bad (na: 無法判定, 意見, 未個別判定)
const BUCKET = { green: "true", lightgreen: "mostly" };
const bucket = (p) => p.sample ? "sample" : p.verdict === "缺乏脈絡" ? "ctx" : p.verdict === "部分錯誤" ? "part" : p.verdict === "錯誤" ? "false"
  : BUCKET[p.color] || "na";
const ORDER = ["true", "mostly", "ctx", "part", "false", "na", "sample"];
const BLABEL = { true: "屬實", mostly: "大致屬實", ctx: "缺乏脈絡", part: "部分錯誤", false: "錯誤", na: "無法判定／意見", sample: "彙整抽查（無總判定）" };
const SEVERITY = { false: 3, part: 2, ctx: 1 };
const TYPES = ["言論", "提案", "表決", "預算刪凍", "行政作為", "司法", "事件", "法規", "紀錄", "與中國官方往來", "軍事行動", "其他"];
const PARTIES = ["國民黨", "民進黨", "民眾黨", "時代力量", "新黨", "台灣基進", "無黨籍", "中國官方"];
const REGIONS = ["中央", "全國", "台北", "新北", "桃園", "台中", "台南", "高雄", "基隆", "新竹市", "新竹縣", "苗栗", "彰化", "南投", "雲林",
  "嘉義市", "嘉義縣", "屏東", "宜蘭", "花蓮", "台東", "澎湖", "金門", "連江", "其他縣市"];
const ABROAD = ["兩岸", "中國", "國際"];     // listed apart from 台灣; sub-topics per region group: twmemokit/topics.py

const F = { type: new Set(), party: new Set(), region: new Set(), topic: new Set() };
const P = { miscite: false, diff: false, tl: false, voice: false };      // 貼文 filters (extensions add their own keys); tl: has a timeline; voice: no 各方說法 yet
const LABEL = { type: "類型", party: "政黨", region: "地區", topic: "子分類" };
const isU = (f) => f.kind === "unverified";
const posts = (f) => isU(f) ? [] : f.mentions.flatMap((m) => m.posts);
// several reports linked to one fact can carry the same 說法有出入 item word for word: list it once
const diffs = (f) => {
  if (isU(f)) return [];
  const seen = new Set();
  return f.mentions.flatMap((m) => m.differs).filter((d) => {
    const k = typeof d === "string" ? d : `${d.post}\u0000${d.fact}`;
    return !seen.has(k) && seen.add(k);
  });
};
const mix = (f) => { const c = {}; for (const p of posts(f)) { const b = bucket(p); c[b] = (c[b] || 0) + 1; } return c; };
const wrong = (c) => (c.false || 0) + (c.part || 0);
const severity = (f) => Math.max(0, ...posts(f).map((p) => SEVERITY[bucket(p)] || 0));
const topicsIn = (f) => [...new Set((f.region_topics || []).filter(([r]) => F.region.has(r)).map(([, t]) => t))];
const GET = { type: (f) => isU(f) ? [] : [f.type], party: (f) => f.parties || [], region: (f) => f.regions, topic: topicsIn };
for (const x of EXT) for (const [k, fc] of Object.entries(x.facets || {})) { F[k] = new Set(); LABEL[k] = fc.label; GET[k] = fc.get; }
const extHtml = (hook, ...a) => EXT.map((x) => x[hook] ? x[hook](...a, API) : "").join("");
const facetOk = (f, skip) => Object.keys(F).every((k) => k === skip || !F[k].size || GET[k](f).some((v) => F[k].has(v)));
const hasTimeline = (f) => !isU(f) && (f.points || []).some((p) => typeof p !== "string");   // structured points: shown as a timeline
// 各方說法 that belong to this fact (facts_data marks them `own`), each once however many reports carry it
const voices = (f) => {
  if (isU(f)) return [];
  const seen = new Set();
  return f.mentions.flatMap((m) => m.perspectives || []).filter((p) => {
    const k = `${p.who}\u0000${p.says}`;
    return p.own && p.says && !seen.has(k) && seen.add(k);
  });
};
// a fact about a party or its people with nobody's account beside it: no 各方說法, no timeline with both sides.
// Statutes, votes and records state what is on paper, so they are not asked for one.
const NO_VOICE_NEEDED = new Set(["法規", "表決", "紀錄"]);
const bothSides = (f) => ["支持方", "質疑方"].every((s) => (f.points || []).some((p) => p.side === s));      // its timeline gives both
const lacksVoices = (f) => !isU(f) && (f.parties || []).length > 0 && !NO_VOICE_NEEDED.has(f.type) && !voices(f).length && !bothSides(f);
const ownPage = () => DATA.mode !== "public" && !REVIEW;       // the organizer's own page, never a shared one
const postsOk = (f) => (!P.voice || lacksVoices(f)) && (!P.miscite || wrong(mix(f)) > 0) && (!P.diff || diffs(f).length > 0) && (!P.tl || hasTimeline(f)) && EXT.every((x) => !x.passes || x.passes(f, API));
const ITEMS = () => U ? DATA.facts.concat(DATA.unverified || []) : DATA.facts;
const monthOf = (f) => { const m = String(f.date || f.last || "").match(/^(\d{4})(-\d{2})?/); return m ? m[1] + (m[2] || "") : "日期不明"; };
const mmdd = (d) => /^\d{4}-\d{2}-\d{2}/.test(d) ? `${+d.slice(5, 7)}/${+d.slice(8, 10)}` : /^\d{4}-\d{2}$/.test(d) ? `${+d.slice(5, 7)} 月` : d || "";
const srcName = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } };
// a point is a plain string, or {date, role, tags: [{label, title}], text} (twmemokit/fact_points.py)
const pointWords = (p) => typeof p === "string" ? [p] : [p.text, p.role, ...(p.tags || []).map((t) => t.label)];
const haystack = (f) => isU(f) ? [f.claim, f.event_title, f.missing, f.closest_finding].join(" ") : [f.text, ...f.points.flatMap(pointWords), ...f.actors, ...f.mentions.flatMap((m) => [m.event_title, ...m.differs.map((d) => d.post), ...m.posts.flatMap((p) => [p.note, ...p.claims])])].join(" ");
// click counts for the public site (functions/hit.js): which facts, reports and filters are opened. Only an
// opaque key or filter value is sent — no cookie, no id. Fire-and-forget: a failed count never affects the page.
const hit = (t, k, v) => {
  if (!SITE.hit_counter || DATA.mode !== "public" || REVIEW || location.protocol !== "https:" || !navigator.sendBeacon) return;
  try { navigator.sendBeacon("/hit", JSON.stringify({ t, k, v: v || "" })); } catch {}
};
// the round source badge holds one character: 中國官方 shows as 「中」 with the full name on hover
const TIER_MARK = { "中國官方": "中" };
const TIER_TIP = { A: "A 級：政府紀錄、判決等原始資料", B: "B 級：查證嚴謹的媒體與查核組織", C: "C 級：一般媒體", D: "D 級：只當參考，不當證據",
  "中國官方": "中國官方：可以證明「中國官方這樣說」，但不能單獨證明事情不存在" };
// fact cards whose sources don't meet §2.2 (facts_data: needs_sources)
const WEAK = { single: "只有一家一般媒體（C）報導，待補 A／B 級來源", c_only: "只有一般媒體（C）來源，待補 A／B 級來源",
  d_only: "只有 D 級參考來源，不作為判定依據，待補其他來源", none: "沒有來源連結，待補" };
const FIRM = new Set(["正確", "大致屬實", "缺乏脈絡", "部分錯誤", "錯誤", "確實說過", "事件屬實", "政策屬實", "數據正確"]);
const dOnly = (c) => FIRM.has(c.verdict) && c.evidence.length > 0 && c.evidence.every((e) => e.tier === "D");
const keyFromHash = () => new URLSearchParams(location.hash.slice(1)).get("f") || "";

// search highlight: escape, then wrap every occurrence of the query in <mark>
const hl = (s) => {
  const e = esc(s);
  if (!Q) return e;
  return e.replace(new RegExp(esc(Q).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), (m) => `<mark>${m}</mark>`);
};
const partyHtml = (f) => f.parties.slice(0, 2).map((p) => `<span class="party" style="--pc:${PC[p] || "var(--other)"}">${esc(p)}</span>`).join("");
const verified = (f, long) => f.status && f.status !== "已證實"
  ? `<span class="vf partial" title="只有部分內容查到來源，查不到的部分另外寫出；AI 查核，尚未經人工查核">${long ? "部分內容有來源" : "部分有來源"}</span>`
  : `<span class="vf" title="內容都查到來源；AI 查核，尚未經人工查核">${long ? "有來源支持（AI 查核）" : "有來源"}</span>`;

// the theme switch works even before (or without) the data
$("#theme").addEventListener("click", toggleTheme);
// the exported static site also ships the data as data/facts.js (window.FACTS_DATA), so the page
// works when opened straight from disk, where browsers block fetch() of file:// URLs
// data/facts.json writes each report once (`reports`) and each mention points at it by id
// (twmemokit/facts_export.pack_reports): put the report objects back before the page reads them
function unpackReports(d) {
  if (d && d.reports) {
    for (const f of d.facts || []) for (const m of f.mentions || []) if (typeof m.report === "string") m.report = d.reports[m.report];
    delete d.reports;
  }
  return d;
}
(window.FACTS_DATA ? Promise.resolve(window.FACTS_DATA)
  : fetch("data/facts.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }))
  .then((d) => { DATA = unpackReports(d); init(); })
  .catch(() => {
    $("#list").removeAttribute("aria-busy");
    $("#list").innerHTML = `<p class="muted">資料載入失敗。若是直接開啟本機檔案，請改用網頁伺服器開啟，或重新整理再試。</p>`;
  });

function init() {
  if (DATA.mode === "public") document.querySelector("nav.links")?.remove();   // the board and timeline stay internal
  EXT.forEach((x) => x.init && x.init(API));
  // the badge is in the HTML from the start (no layout shift when the data arrives); hide it once nothing is a draft
  if (DATA.counts.drafts) $("#ai").title = `本站多數內容由 AI 查核撰寫，還沒有人逐則查核（共 ${DATA.counts.facts} 則事實）；每則事實標示查核做到哪裡。`;
  else $("#ai").hidden = true;
  $("#q").addEventListener("input", render);
  $("#sort").addEventListener("change", render);
  document.addEventListener("click", onClick);
  document.addEventListener("change", (ev) => {
    if (ev.target.id === "show-u") { U = ev.target.checked; return render(); }
    const c = ev.target.closest("[data-p]"); if (c) { P[c.dataset.p] = c.checked; render(); }
  });
  if (keyFromHash().startsWith("u:")) U = true;          // a shared link to an unverified item turns the list on
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape") return;
    document.querySelectorAll(".dd[open],.hmenu[open]").forEach((d) => d.open = false);
    document.querySelectorAll(".ptag.on").forEach((t) => t.classList.remove("on"));
  });
  LCOL.addEventListener("scroll", spy, { passive: true });
  window.addEventListener("scroll", () => { if (NARROW.matches) spy(); }, { passive: true });
  window.addEventListener("hashchange", () => { const k = keyFromHash(); if (k && k !== SEL) select(k, false); });
  // A closing dialog hands focus back to the button that opened it, and Chrome draws the keyboard focus ring there
  // (the blue box on 查核報告 after reading a report). After a mouse or tap, drop that focus; keyboard users keep it.
  let byPointer = false;
  document.addEventListener("pointerdown", () => { byPointer = true; }, true);
  document.addEventListener("keydown", () => { byPointer = false; }, true);
  document.querySelectorAll("dialog").forEach((d) => d.addEventListener("close", () => setTimeout(() => {
    const a = document.activeElement;
    if (byPointer && a && a !== document.body && !d.contains(a)) a.blur();
  })));
  $("#rep").addEventListener("click", (ev) => { if (ev.target === $("#rep")) $("#rep").close(); });
  // 網站說明: shown on every visit until the reader ticks 下次不再顯示 (remembered in this browser);
  // reopened from the 關於 menu
  $("#open-intro").addEventListener("click", showIntro);
  const rm = $("#report-menu");                     // 回報錯誤 in the menu, when the site has a form
  if (rm && REPORT_FORM) { rm.href = REPORT_FORM; rm.hidden = false; }
  $("#intro").addEventListener("click", (ev) => { if (ev.target === $("#intro")) $("#intro").close(); });
  $("#intro").addEventListener("close", () => {
    if ($("#intro-nomore").checked) store.set("tm-intro-hide", "1");
    else { try { localStorage.removeItem("tm-intro-hide"); } catch {} }
  });
  let hide = ""; try { hide = localStorage.getItem("tm-intro-hide") || ""; } catch {}
  $("#intro-nomore").checked = !!hide;
  // a link to the 查核原則, a fact or a report (#rules, #f=…) goes straight there: no welcome popup on top of it
  const deepLink = location.hash === "#rules" || !!keyFromHash();
  if (!hide && !deepLink) showIntro();
  $("#open-stats").addEventListener("click", () => { $("#stats-body").innerHTML = statsHtml(); $("#stats").showModal(); });
  $("#stats").addEventListener("click", (ev) => { if (ev.target === $("#stats")) $("#stats").close(); });
  // 查核原則 popup: loaded once from principles.html (a summary of the profile principles)
  // showModal focuses the first focusable element — the 關閉 button at the bottom while the text is still loading —
  // and the dialog keeps it in view, so after loading (and on every open) move focus and scroll back to the top
  const rulesTop = () => { $("#rules-body").focus({ preventScroll: true }); $("#rules").scrollTop = 0; $("#rules-body").scrollTop = 0; };
  $("#open-rules").addEventListener("click", async () => {
    $("#rules").showModal();
    if (!$("#rules").dataset.loaded) {
      try {
        $("#rules-body").innerHTML = window.FACTS_PRINCIPLES ?? await (await fetch("principles.html")).text();
        if (typeof fillJoin === "function") fillJoin($("#rules-body"));             // join.js: 加入協作 link
        $("#rules").dataset.loaded = "1";
      } catch { $("#rules-body").innerHTML = `<p class="muted">查核原則載入失敗，請重新整理再試。</p>`; }
    }
    rulesTop();
  });
  $("#rules").addEventListener("click", (ev) => { if (ev.target === $("#rules")) $("#rules").close(); });
  if (location.hash === "#rules") $("#open-rules").click();      // after the handler above exists
  SEL = keyFromHash();
  render();
  // #f=<key>&r=<n> opens that fact's nth report: a shareable link to a report
  const r = new URLSearchParams(location.hash.slice(1)).get("r");
  if (SEL && r !== null) openReport(SEL, +r);
  $("#rep").addEventListener("close", () => { if (SEL) history.replaceState(null, "", "#" + new URLSearchParams({ f: SEL }).toString()); });
}

function onClick(e) {
  const o = e.target.closest(".opt,.achip");
  if (o) {
    if (o.dataset.p) { P[o.dataset.p] = false; return render(); }
    const s = F[o.dataset.k];
    if (s.has(o.dataset.v)) s.delete(o.dataset.v); else { s.add(o.dataset.v); hit("filter", o.dataset.k, o.dataset.v); }
    if (o.dataset.k === "region") for (const t of [...F.topic]) if (!DATA.facts.some((f) => topicsIn(f).includes(t))) F.topic.delete(t);
    return render();
  }
  const tip = e.target.closest(".ptag[data-tip]");      // touch: a tap shows the tag's title (hover and focus do it in CSS)
  document.querySelectorAll(".ptag.on").forEach((t) => { if (t !== tip) t.classList.remove("on"); });
  if (tip) return tip.classList.toggle("on");
  if (e.target.closest(".aclear,#clear")) { Object.values(F).forEach((s) => s.clear()); P.miscite = P.diff = P.tl = P.voice = false; $("#q").value = ""; return render(); }
  // one dropdown open at a time: a click outside closes all, opening one closes the others
  const own = e.target.closest(".dd,.hmenu");
  document.querySelectorAll(".dd[open],.hmenu[open]").forEach((d) => { if (d !== own) d.open = false; });
  if (e.target.closest(".hpop button,.hpop a")) e.target.closest(".hmenu").open = false;
  const it = e.target.closest(".item");
  if (it) return select(it.dataset.key, true);
  if (EXT.some((x) => x.onClick && x.onClick(e, API))) return;
  const r = e.target.closest(".openrep");
  if (r) { e.preventDefault(); return openReport(r.dataset.key, +r.dataset.m); }
  if (e.target.closest(".back")) { if (history.state && history.state.detail) history.back(); else closeDetail(); }
  const mo = e.target.closest(".mo");
  if (mo) {
    const h = document.getElementById("m-" + mo.dataset.m);
    // month headers are sticky, so measure from the first fact under the header, which sits where the header really is
    const below = h && (h.nextElementSibling || h);
    if (h && NARROW.matches) window.scrollTo({ top: below.getBoundingClientRect().top + scrollY - (below === h ? 0 : h.offsetHeight) - stickyTop(), behavior: "smooth" });
    else if (h) LCOL.scrollTo({ top: h.offsetTop - $("#list").offsetTop, behavior: "smooth" });
  }
}

function render() {
  Q = $("#q").value.trim();
  const matchQ = (f) => !Q || haystack(f).includes(Q);
  renderFilters(matchQ);
  SHOWN = ITEMS().filter((f) => matchQ(f) && facetOk(f) && postsOk(f));
  const byTime = (a, b) => monthOf(b).localeCompare(monthOf(a)) || String(b.last).localeCompare(String(a.last));
  const xs = EXT.map((x) => (x.sorts || {})[$("#sort").value]).find(Boolean);       // an extension's sort order
  SHOWN.sort($("#sort").value === "worst" ? (a, b) => severity(b) - severity(a) || wrong(mix(b)) - wrong(mix(a)) || byTime(a, b)
    : xs ? (a, b) => xs.cmp(a, b, byTime) : byTime);
  EXT.forEach((x) => x.afterSort && x.afterSort(SHOWN, API));
  const nf = SHOWN.filter((f) => !isU(f)).length;
  const nu = (DATA.unverified || []).filter((f) => matchQ(f) && facetOk(f) && postsOk(f)).length;
  // the count stays the same whether 未證實說法 are listed or not; the switch alone shows the state
  $("#count").innerHTML = `<span>${nf} 則事實</span>` + (DATA.unverified?.length ? `<span>· ${nu} 則無法確認／證據不足</span>` +
    `<label class="showu" title="列出查不到足夠資料的網傳說法，附查核過程"><input type="checkbox" role="switch" id="show-u"${U ? " checked" : ""}>` +
    `<span class="sw" aria-hidden="true"></span>顯示未證實說法</label>` : "") +
    EXT.map((x) => x.countExtras ? x.countExtras(API, matchQ, facetOk) : "").join("");
  renderList();
  renderTime();
  if (!SHOWN.some((f) => f.key === SEL) && !matchMedia("(max-width: 760px)").matches) SEL = SHOWN[0] ? SHOWN[0].key : "";
  renderDetail();
}

// dropdown contents: options with counts under the other filters; selected values as pills below the bar
function renderFilters(matchQ) {
  const counts = (k) => { const c = {}; for (const f of DATA.facts) if (matchQ(f) && facetOk(f, k) && postsOk(f)) for (const v of GET[k](f)) c[v] = (c[v] || 0) + 1; return c; };
  const opts = (k, order, only) => {
    const c = counts(k), rank = (v) => { const i = order.indexOf(v); return i < 0 ? 999 : i; };
    return Object.keys(c).concat([...F[k]].filter((v) => !(v in c))).filter(only || (() => true))
      .sort((a, b) => rank(a) - rank(b) || (c[b] || 0) - (c[a] || 0) || a.localeCompare(b))
      .map((v) => `<button type="button" class="opt${F[k].has(v) ? " on" : ""}${c[v] ? "" : " zero"}" data-k="${k}" data-v="${esc(v)}">${esc(v)}<span class="n">${c[v] || 0}</span></button>`).join("");
  };
  const pop = (k) => document.querySelector(`.dd[data-f="${k}"] .pop`);
  pop("type").innerHTML = opts("type", TYPES) + `<span class="hint">「與中國官方往來」包括各黨、政府與中國官方的接觸。</span>`;
  pop("party").innerHTML = opts("party", PARTIES) + `<span class="hint">依事實提到的政黨篩選；收錄有選擇性，數量不代表各黨的表現。</span>`;
  const tw = opts("region", REGIONS, (v) => !ABROAD.includes(v)), ab = opts("region", ABROAD, (v) => ABROAD.includes(v));
  pop("region").innerHTML = `<h4>台灣</h4>${tw}` + (ab ? `<h4>兩岸與國際</h4>${ab}` : "") + `<h4>子分類</h4>` +
    (F.region.size ? opts("topic", []) || `<span class="hint">這個地區沒有子分類</span>` : `<span class="hint">先選一個地區，這裡會出現該地區的子分類（如台北的交通與建設、環境與綠地）</span>`);
  pop("posts").innerHTML =
    `<label class="chk"><input type="checkbox" data-p="miscite"${P.miscite ? " checked" : ""}><span>只看有貼文誤引的事實<small>至少一則引用這則事實的貼文被判為錯誤或部分錯誤</small></span></label>` +
    `<label class="chk"><input type="checkbox" data-p="diff"${P.diff ? " checked" : ""}><span>只看貼文說法有出入的事實<small>貼文的寫法和查到的事實不同</small></span></label>` +
    `<label class="chk"><input type="checkbox" data-p="tl"${P.tl ? " checked" : ""}><span>只看有時間軸的事實<small>要點依日期與發言方排成時間軸</small></span></label>` +
    (ownPage() ? `<label class="chk"><input type="checkbox" data-p="voice"${P.voice ? " checked" : ""}><span>只看還沒有各方說法的事實（${DATA.facts.filter(lacksVoices).length}）<small>提到政黨或政黨人物，還沒列出任何一方的說法；法規、表決、紀錄不算</small></span></label>` : "") +
    extHtml("postsFilters");
  EXT.forEach((x) => x.renderFilters && x.renderFilters(API, { opts, pop, counts }));
  for (const dd of document.querySelectorAll(".dd")) {
    const k = dd.dataset.f;
    const own = EXT.map((x) => x.selected && x.selected(k, API)).find(Boolean);       // an extension's dropdown
    const on = k === "posts" ? [P.miscite && "有誤引", P.diff && "說法有出入", P.tl && "有時間軸", P.voice && "還沒有各方說法", ...EXT.flatMap((x) => x.postsSelected ? x.postsSelected(API) : [])].filter(Boolean)
      : k === "region" ? [...F.region, ...F.topic] : own || [...F[k]];
    dd.classList.toggle("has", on.length > 0);
    dd.querySelector("summary").textContent = on.length ? `${k === "posts" ? "貼文" : LABEL[k]}：${on.join("、")}` : (k === "posts" ? "貼文" : LABEL[k]);
  }
  const pills = Object.entries(F).flatMap(([k, s]) => [...s].map((v) => `<button type="button" class="achip" data-k="${k}" data-v="${esc(v)}">${esc(v)}</button>`))
    .concat(P.miscite ? [`<button type="button" class="achip" data-p="miscite">有貼文誤引</button>`] : [])
    .concat(P.diff ? [`<button type="button" class="achip" data-p="diff">說法有出入</button>`] : [])
    .concat(P.tl ? [`<button type="button" class="achip" data-p="tl">有時間軸</button>`] : [])
    .concat(P.voice ? [`<button type="button" class="achip" data-p="voice">還沒有各方說法</button>`] : [])
    .concat(EXT.flatMap((x) => x.pills ? x.pills(API) : []));
  $("#active").innerHTML = pills.length ? pills.join("") + `<button type="button" class="aclear">清除全部</button>` : "";
}

// a source's Internet Archive copy: a small text link after the original, for when the link breaks or changes
const archLink = (s) => s.archive_url ? `<a class="arch" href="${esc(s.archive_url)}" target="_blank" rel="noopener" title="Internet Archive 存檔：原連結失效或內容被修改時使用">存檔</a>` : "";

function renderList() {
  const byTime = $("#sort").value === "time";
  let html = "", cur = null, grp;
  const group = EXT.map((x) => x.listGroup && x.listGroup(API)).find(Boolean);       // an extension's sections
  for (const f of SHOWN) {
    const g = group ? group.key(f) : undefined;
    if (g !== undefined && g !== grp) {
      grp = g; cur = null;
      html += `<h3 class="mh grp">${group.label(g)}</h3>`;
    }
    const mo = monthOf(f);
    if (byTime && mo !== cur) {
      cur = mo;
      html += `<h3 class="mh" id="m-${esc(mo)}">${/^\d{4}-\d{2}$/.test(mo) ? `${mo.slice(0, 4)} 年 ${+mo.slice(5)} 月` : esc(mo)}</h3>`;
    }
    if (isU(f)) { html += uItem(f); continue; }
    const n = posts(f).length, w = wrong(mix(f));
    html += `<button type="button" class="item${f.key === SEL ? " sel" : ""}" data-key="${esc(f.key)}">` +
      `<div class="eyebrow">${f.status === "已證實" ? "" : verified(f)}<span class="t">${esc(f.type)}</span>${partyHtml(f)}<span>${esc(f.regions[0] || "")}</span>` +
      `${f.disputed ? `<span class="disp" title="${esc(f.disputed)}">說法不一</span>` : ""}` +
      `${extHtml("itemBadges", f)}<span class="d">${esc(mmdd(f.date || f.last))}</span></div>` +
      `<div class="headline"><span>${hl(f.text)}</span></div>` +
      (n > 1 || w ? `<div class="foot"><span>${n} 則貼文引用${w ? `，${w} 則有誤` : ""}</span></div>` : "") + `</button>`;
  }
  $("#list").innerHTML = html || `<div class="empty">沒有符合的事實<br><button type="button" class="more" id="clear">清除所有篩選</button></div>`;
  $("#list").removeAttribute("aria-busy");
}

// 未證實說法 in the list: what was claimed and how it was checked, greyscale, never styled as a fact
function uItem(u) {
  return `<button type="button" class="item uitem${u.key === SEL ? " sel" : ""}" data-key="${esc(u.key)}">` +
    `<div class="eyebrow"><span class="uv">未證實 · ${esc(u.verdict)}</span><span>${esc(u.regions[0] || "")}</span>` +
    `<span class="d">${esc(mmdd(u.date))}</span></div>` +
    `<div class="headline">貼文稱：${hl(u.claim)}</div>` +
    (u.missing ? `<div class="foot"><span>缺：${hl(u.missing)}</span></div>` : "") + `</button>`;
}

function renderTime() {
  const months = {};
  for (const f of SHOWN) months[monthOf(f)] = (months[monthOf(f)] || 0) + 1;
  const max = Math.max(1, ...Object.values(months));
  let t = "", yr = "";
  for (const m of Object.keys(months).sort().reverse()) {
    const y = /^\d{4}/.test(m) ? m.slice(0, 4) : m;
    if (y !== yr) { t += `${yr ? "</div>" : ""}<div class="yg"><div class="yr">${esc(y)}</div>`; yr = y; }
    const label = /^\d{4}-\d{2}$/.test(m) ? `${+m.slice(5)}` : /^\d{4}$/.test(m) ? "全年" : m;
    t += `<button type="button" class="mo" data-m="${esc(m)}" title="${months[m]} 則" aria-label="${esc(m.replace("-", " 年 "))}${m.includes("-") ? " 月" : " 年"}，${months[m]} 則"><span>${esc(label)}</span><span class="bar"><i style="--h:${months[m] / max * 100}%"></i></span></button>`;
  }
  if (yr) t += "</div>";
  const xs = EXT.map((x) => (x.sorts || {})[$("#sort").value]).find(Boolean);
  $("#tall").hidden = $("#sort").value === "worst" || Boolean(xs);      // nothing to open when the list is not in months
  $("#time").innerHTML = $("#sort").value === "worst" ? `<div class="yr">依貼文誤引排序中</div>` : xs ? `<div class="yr">${esc(xs.timeNote)}</div>` : t;
  spy();
}

// highlight the month whose header is at the top of the list
function spy() {
  let cur = null;
  for (const h of document.querySelectorAll(".mh")) {
    const past = NARROW.matches ? h.getBoundingClientRect().top <= stickyTop() + 8 : h.offsetTop - $("#list").offsetTop <= LCOL.scrollTop + 8;
    if (past) cur = h.id.slice(2);
  }
  cur = cur || (document.querySelector(".mh") || { id: "m-" }).id.slice(2);
  document.querySelectorAll(".mo").forEach((b) => b.classList.toggle("on", b.dataset.m === cur));
  // one-row strip: keep the month being read in view
  const on = document.querySelector(".mo.on"), T = $("#time");
  if (on && !TBAR.classList.contains("all")) {
    const a = on.getBoundingClientRect(), b = T.getBoundingClientRect();
    if (a.left < b.left + 60 || a.right > b.right - 20) T.scrollLeft += a.left - b.left - 76;
  }
}

function closeDetail() {
  document.body.classList.remove("show");
  if (location.hash.startsWith("#f=")) history.replaceState(null, "", location.pathname + location.search);
}
// back from a fact opened on a narrow screen: close it and show the list where it was
window.addEventListener("popstate", (ev) => {
  if (document.body.classList.contains("show") && !(ev.state && ev.state.detail)) document.body.classList.remove("show");
});

function select(key, push) {
  if (key !== SEL) hit("fact", key);
  SEL = key;
  document.querySelectorAll(".item").forEach((b) => b.classList.toggle("sel", b.dataset.key === key));
  const hash = "#" + new URLSearchParams({ f: key }).toString();
  // narrow screens show the fact over the list: give it its own history entry, so back closes it (popstate below)
  if (push && NARROW.matches && !document.body.classList.contains("show")) history.pushState({ detail: key }, "", hash);
  else if (push) history.replaceState(history.state, "", hash);
  renderDetail();
  document.body.classList.add("show");
  $("#detail").scrollTop = 0;
}

function renderDetail() {
  const u = (DATA.unverified || []).find((x) => x.key === SEL);
  if (u) { $("#detail").innerHTML = `<div class="dwrap"><button type="button" class="back">‹ 返回清單</button>${uHtml(u)}</div>`; return; }
  const f = DATA.facts.find((x) => x.key === SEL);
  $("#detail").innerHTML = f ? `<div class="dwrap"><button type="button" class="back">‹ 返回清單</button>${factHtml(f)}${postsZone(f)}</div>`
    : `<div class="empty">從清單選一則事實查看詳情</div>`;
  if (Q) $("#detail").querySelectorAll("details").forEach((d) => { if (d.querySelector("mark")) d.open = true; });   // reveal hits
}

// one 未證實說法: the claim, its verdict and the search trail
function uHtml(u) {
  const tl = u.event_id ? ` <a href="../timeline/#e=${encodeURIComponent(u.event_id)}" target="_blank" rel="noopener" title="在時間軸開啟">↗</a>` : "";
  const p = u.post;
  return `<div class="factcard ucard">` +
    `<div class="eyebrow deyebrow"><span class="uv">未證實說法 · ${esc(u.verdict)}</span><span>${esc(u.date)}</span>` +
    `${u.draft ? `<span class="ai" title="AI 生成：由 AI 查核撰寫，還沒有人逐則查核">尚未經人工查核</span>` : ""}</div>` +
    `<h1 class="stmt">貼文稱：${hl(u.claim)}</h1>` +
    `<dl class="utrail">` +
    (u.search_summary ? `<dt>查核過程</dt><dd>${hl(u.search_summary)}</dd>` : "") +
    (u.closest_finding ? `<dt>最接近的資料</dt><dd>${hl(u.closest_finding)}</dd>` : "") +
    (u.missing ? `<dt>缺什麼</dt><dd>${hl(u.missing)}</dd>` : "") + `</dl>` +
    `<p class="pnote">${u.verdict === "證據不足" ? "證據不足：貼文的推論有缺口，現有資料撐不起結論。" : "無法確認：我們找不到足夠資料判斷真假，查不到不代表不存在。"}</p>` +
    `<div class="meta"><span class="lbl">出處</span>${p ? `${esc(p.who)} · ${esc(mmdd(p.date))}` +
      (p.url ? ` · <a href="${esc(p.url)}" target="_blank" rel="noopener">原貼文</a>` : "") : "貼文"}</div>` +
    `<div class="meta"><span class="lbl">事件</span>${hl(u.event_title)}${tl}</div>` +
    ([...u.regions, ...(u.topics || [])].length ? `<div class="tags">${[...u.regions, ...(u.topics || [])].map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : "") +
    reportLink(u.key, u.claim, { f: u.key }) + `</div>`;
}

// 回報這則事實的錯誤: the site's form with the fact's key, its text, a link back to this view and the data version
// in hidden fields. hash = the page's #… parameters ({f: key} or {f: key, r: i}); keys may contain #, so encode.
function reportLink(id, text, hash) {
  if (!REPORT_FORM) return "";
  const base = DATA.mode === "public" && SITE_URL ? SITE_URL : location.href.split("#")[0];
  const q = new URLSearchParams({ id, text: String(text || "").slice(0, 150), url: base + "#" + new URLSearchParams(hash).toString(), ver: DATA.generated || "" });
  const link = `<a class="report" href="${esc(REPORT_FORM + "?" + q.toString())}" target="_blank" rel="noopener">回報這則事實的錯誤</a>`;
  const extra = EXT.map((x) => x.reportActions ? x.reportActions(id, text, hash, API) : "").join("");
  return extra ? `<div class="ract">${extra}${link}</div>` : link;
}
// what extensions may use
const API = { site: SITE, data: () => DATA, esc, mmdd, render: () => render(), reportLink, F, P, GET, LABEL, shown: () => SHOWN };

// public page: when this fact was checked (first check, re-checks) and whether a person has confirmed it
function checksHtml(f) {
  const c = f.checks;
  if (!c || !c.rows.length) return "";
  const row = (r) => r.kind === "確認" ? "" : `<span>${esc(r.last)} ${esc(r.kind)}${r.kind === "初查" ? `（${esc(r.by)}）` : r.n > 1 ? ` ${r.n} 次` : ""}</span>`;
  const done = c.rows.find((r) => r.kind === "確認");
  return `<div class="meta"><span class="lbl">查核</span>${c.rows.map(row).join("")}` +
    `<span class="${done ? "" : "muted"}">${done ? `${esc(done.last)} 已經 ${done.people || 1} 人查核` : "尚未經人工查核"}</span></div>`;
}

// internal page only: who checked this fact — first check, Claude's re-checks, other models, a person
function reviewsHtml(f) {
  if (!f.reviews) return "";
  const row = (r) => `<span title="${esc(r.notes.join("\n"))}">${esc(r.by)} ${esc(r.kind)}` +
    `${r.kind === "初查" ? (r.n > 1 ? ` ${r.n} 份報告` : "") : r.n > 1 ? ` ${r.n} 次` : ""}${r.last ? ` · ${esc(mmdd(r.last))}` : ""}</span>`;
  const other = f.reviews.some((r) => r.kind === "複查" && !r.by.startsWith("Claude"));
  return `<div class="meta"><span class="lbl">查核</span>${f.reviews.map(row).join("")}` +
    (other ? "" : `<span class="muted">尚無其他模型複查</span>`) + `</div>`;
}

// 修改紀錄: verdict changes, corrected facts, added or re-tiered sources (twmemokit/facts_data.py CHANGE), newest first;
// all of them are also listed on corrections.html
function changesHtml(list) {
  if (!list || !list.length) return "";
  return `<details class="pol chg"><summary>修改紀錄（${list.length}）</summary><ol class="phist">` +
    [...list].reverse().map((x) => `<li><span class="muted">${esc(x.date)}</span> ${esc(x.note)}</li>`).join("") +
    `</ol><a class="muted" href="corrections.html">全站更正紀錄 ›</a></details>`;
}

// a point's date in the timeline: 9/9 within the fact's year, with the year otherwise
function pointDate(d, factDate) {
  const y = String(factDate || "").slice(0, 4);
  let m = String(d || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  // another year's date: the year in its own span, which the timeline's narrow date column puts on a line of its own
  const yr = (year, sep) => year === y ? "" : `<span class="py">${year}</span><span class="ys">${sep}</span>`;
  if (m) return `<time datetime="${m[0]}">${yr(m[1], "/")}${+m[2]}/${+m[3]}</time>`;
  if ((m = String(d || "").match(/^(\d{2})-(\d{2})$/))) return `${+m[1]}/${+m[2]}`;
  if ((m = String(d || "").match(/^(\d{4})-(\d{2})$/))) return `${yr(m[1], " 年 ")}${+m[2]} 月`;
  return esc(d || "");
}

// points: a numbered list, or — once any point says when and who — a timeline of cards on a vertical line: the date
// and a dot on the line, then a card whose first line says who (role, name, title; a party dot for a person) and whose
// second line is the text, then its sources with their 存檔 links. 支持方 cards sit left, 質疑方 cards are indented right
// (point.side), and a point of neither side (a court, a news report) has a pale bar 「其他」. Greyscale
// only, as for every fact (docs/design-system.md §1.2); point.marks are highlighted with the 提醒 colour. Points are in
// date order (an MM-DD date is in the fact's year; a month sorts before its days), and points with no date go last,
// after a 「未標日期」 line.
function pointsHtml(f) {
  const pts = f.points || [];
  if (!pts.length) return "";
  if (pts.every((p) => typeof p === "string")) return `<ol class="points">${pts.map((x) => `<li>${hl(x)}</li>`).join("")}</ol>`;
  const dated = (p) => typeof p === "string" ? /^\s*\d{1,4}\s*[-/年月]/.test(p) : !!p.date;
  const y = String(f.date || "").slice(0, 4);
  const when = (p) => { const d = typeof p === "string" ? (/^\s*(\d{4}-\d{2}(?:-\d{2})?)\b/.exec(p) || [])[1] || "" : String(p.date || "");
    return /^\d{2}-\d{2}$/.test(d) && y ? `${y}-${d}` : d; };
  // a string point whose date is not written YYYY-MM(-DD) keeps its place among the dated ones (sort is stable)
  const order = [...pts.filter(dated).sort((a, b) => { const x = when(a), z = when(b); return x && z ? (x < z ? -1 : x > z ? 1 : 0) : 0; }),
    ...pts.filter((p) => !dated(p))];
  const [left, right] = ["支持方", "質疑方"];
  const sides = new Set(order.map((p) => p.side).filter((s) => s === left || s === right));
  const sided = sides.size > 1;                        // one side alone is no contrast: the cards stay as they are
  const cls = (s) => !sided || !s.role ? "" : s.side === right ? "civ" : s.side === left ? "" : "nside";     // a plain point stays plain
  const neither = sided && order.some((p) => typeof p !== "string" && p.role && p.side !== left && p.side !== right);
  const party = (t) => { const m = /（([^）]+)）$/.exec(t.title || ""); return m && PC[m[1]] ? `<span class="pdot" style="--pc:${PC[m[1]]}"></span>` : ""; };
  const who = (t) => `<span class="pwho${t.public === false ? " priv" : ""}">${party(t)}${hl(t.label)}` +
    (t.title && t.title !== "機構" ? `<span class="ptitle">${esc(t.title)}</span>` : "") +
    (t.public === false ? `<span class="ptitle">公開版不顯示</span>` : "") + `</span>`;
  // the text with each mark's first occurrence highlighted (no overlaps)
  const text = (p) => {
    const t = p.text || "", at = [];
    for (const m of p.marks || []) {
      const i = t.indexOf(m);
      if (i >= 0 && !at.some((x) => i < x.i + x.m.length && x.i < i + m.length)) at.push({ i, m });
    }
    at.sort((x, y) => x.i - y.i);
    let out = "", k = 0;
    for (const { i, m } of at) { out += hl(t.slice(k, i)) + `<span class="pkey">${hl(m)}</span>`; k = i + m.length; }
    return out + hl(t.slice(k));
  };
  // the point's sources (point.src: URLs among the fact's sources), each with its 存檔 link
  const byUrl = new Map((f.sources || []).map((x) => [x.url, x]));
  const srcs = (p) => {
    const list = (p.src || []).map((u) => byUrl.get(u)).filter(Boolean);
    const name = (x) => x.publisher || srcName(x.url);
    const twice = (x) => list.filter((y) => name(y) === name(x)).length > 1;     // same outlet twice: tell them apart by date
    return list.length ? `<div class="psrc">${list.map((x) => `<span class="srcw"><a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.title || "")}">` +
      `${esc(name(x))}${twice(x) && x.date ? ` <span class="psd">${pointDate(x.date, f.date)}</span>` : ""}</a>${archLink(x)}</span>`).join("")}</div>` : "";
  };
  let last = null;
  // undated points come after a 「未標日期」 line, so they do not read as happening on the last date
  const gap = order.findIndex((p) => !dated(p));
  const rows = order.map((p, i) => {
    const s = typeof p === "string" ? { text: p } : p;
    const d = s.date ? pointDate(s.date, f.date) : "";
    const day = s.date ? when(s) : "";                   // 09-09 and 2026-09-09 are the same day
    const show = day && day !== last;
    if (day) last = day;
    const head = s.role || (s.tags || []).length
      ? `<div class="ph">${s.role ? `<span class="prole">${hl(s.role)}</span>` : ""}${(s.tags || []).map(who).join("")}</div>` : "";
    const c = cls(s);
    return (i === gap && i > 0 ? `<li class="pgap"><span class="pd"></span><div class="pgl">未標日期</div></li>` : "") +
      `<li${c ? ` class="${c}"` : ""}><span class="pd${show ? " dot" : ""}">${show ? d : ""}</span>` +
      `<div class="pc${typeof p === "string" || !s.role ? " plain" : ""}">${head}<div class="pt">${typeof p === "string" ? hl(p) : text(s)}</div>${srcs(s)}</div></li>`;
  }).join("");
  const legend = sided ? `<div class="plegend"><span><i></i>${left}（靠左）</span><span class="civ"><i></i>${right}（靠右）</span>` +
    `${neither ? `<span class="nside"><i></i>其他</span>` : ""}</div>` : "";
  return legend + `<ol class="ptl">${rows}</ol>`;
}

// who reported it, for counting: a wire story reposted elsewhere (「中央社（自由時報轉載）」, 「華視（中央社稿）」) is the
// wire's, and 公視新聞網 is 公視
const outletOf = (s) => {
  const n = s.publisher || srcName(s.url), re = /^(.+?)（.+轉載）$/.exec(n), by = /^.+?（([^、]+?)(?:供稿|稿)）$/.exec(n);
  return ((re && re[1]) || (by && by[1]) || n).replace(/(?<=..)(新聞網|新聞)$/, "").trim();
};
const TIER_WORD = { A: "原始資料", B: "查證嚴謹", C: "一般媒體", D: "只當參考", "中國官方": "中國官方" };
const TIERS = ["A", "B", "C", "中國官方", "D"];
const tierMark = (t) => `<span class="tier ${t === "中國官方" ? "cn" : esc(t || "")}" title="${esc(TIER_TIP[t] || "")}">${esc(TIER_MARK[t] || t || "·")}</span>`;
// how many separate outlets the attached sources come from, by tier (an outlet counts once, at its best tier).
// It says 「附」, never 「N 家報導」: checking stops when the sources suffice, so this is not how widely it was reported.
function sourceCount(sources) {
  const best = new Map(), rank = (t) => { const i = TIERS.indexOf(t); return i < 0 ? 9 : i; };
  for (const s of sources) { const k = outletOf(s); if (!best.has(k) || rank(s.tier) < rank(best.get(k))) best.set(k, s.tier); }
  const by = {};
  for (const t of best.values()) by[t] = (by[t] || 0) + 1;
  return { n: best.size, by };
}
const OPEN_SOURCES = 3;                    // a short list stays open; a longer one opens on a click
function sourcesHtml(f) {
  if (!f.sources.length) return `<div class="meta"><span class="lbl">來源</span>${f.policy ? "" : `<span>法規條文</span>`}</div>`;
  const c = sourceCount(f.sources);
  const links = f.sources.map((s) => `<span class="srcw"><a class="src" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.title)}">` +
    `${tierMark(s.tier)}${esc(s.publisher || srcName(s.url))}</a>${archLink(s)}</span>`).join("");
  return `<details class="srcs"${f.sources.length <= OPEN_SOURCES ? " open" : ""}><summary title="同一家只算一次，轉載算原本的媒體。這是查核時附上的來源數，不是有多少家報導過">` +
    `<b>附 ${c.n} 家來源</b>${TIERS.filter((t) => c.by[t]).map((t) => `<span class="tc">${tierMark(t)}${TIER_WORD[t]} ${c.by[t]}</span>`).join("")}</summary>` +
    `<div class="meta">${links}</div></details>`;
}

// 各方說法 side by side, one column per role. Greyscale: a side is never a verdict.
const STANCES = ["當事人", "官方", "支持", "反對", "專家", "其他"], PER_SIDE = 2;
const sourceLink = (p) => p.source ? `<a href="${esc(p.source.url)}" target="_blank" rel="noopener" class="muted">${esc(p.source.publisher || "來源")}</a>` : "";
function voicesHtml(f) {
  const vs = bothSides(f) ? [] : voices(f), by = {};       // the timeline above already shows who says what
  if (!vs.length) return "";
  for (const p of vs) (by[STANCES.includes(p.stance) ? p.stance : "其他"] ||= []).push(p);
  const one = (p) => `<div class="voice"><b>${hl(p.who)}</b><p>${hl(p.says)}</p>${sourceLink(p)}</div>`;
  return `<section class="voices"><h2>各方說法</h2><div class="vgrid">` + STANCES.filter((s) => by[s]).map((s) =>
    `<div class="vside"><h3>${s}</h3>${by[s].slice(0, PER_SIDE).map(one).join("")}` +
    (by[s].length > PER_SIDE ? `<details><summary class="more">再看 ${by[s].length - PER_SIDE} 則</summary>${by[s].slice(PER_SIDE).map(one).join("")}</details>` : "") + `</div>`).join("") + `</div></section>`;
}

// the verified fact: statement, points, sources, people
function factHtml(f) {
  const party = F.party;
  const p = f.policy;
  const pol = p ? `<details class="pol"><summary>法案進度：${esc(p.name)}（${p.history.length} 個階段）</summary>` +
    `<div class="muted">${p.proposer ? `提案：${esc(p.proposer)} · ` : ""}狀態：${esc(p.status)}${p.status_as_of ? `（截至 ${esc(p.status_as_of)}）` : ""}</div><ol class="phist">` +
    p.history.map((h) => `<li><span class="muted">${esc(h.date)}</span> ${esc(h.stage)} ` +
      (h.url ? `<a href="${esc(h.url)}" target="_blank" rel="noopener">${esc(srcName(h.url))}</a>` : `<span class="nolink">無連結：${esc(h.source)}</span>`) + `</li>`).join("") + `</ol></details>` : "";
  const people = [...(f.actor_parties || [])].sort((a, b) => (b.party ? 1 : 0) - (a.party ? 1 : 0)).map((a) =>
    `<span class="person${party.has(a.party) ? " hit" : ""}" title="${esc(a.party || "")}"><span class="av" style="--pc:${PC[a.party] || "var(--muted)"}">${esc(a.name[0])}</span>${hl(a.name)}</span>`).join("");
  const tags = [...f.regions, ...(f.topics || [])];
  const draft = f.mentions.some((m) => m.draft);
  return `<div class="factcard">` +
    `<div class="eyebrow deyebrow">${verified(f, true)}<span class="t">${esc(f.type)}</span>${partyHtml(f)}` +
    `<span>${esc([f.date, f.place].filter(Boolean).join(" · "))}</span>${draft ? `<span class="ai" title="AI 生成：由 AI 查核撰寫，還沒有人逐則查核">尚未經人工查核</span>` : ""}${DATA.mode === "public" && SITE.card_label ? `<span class="cardlabel">${esc(SITE.card_label)}</span>` : ""}${extHtml("cardBadges", f)}</div>` +
    `<h1 class="stmt">${hl(f.text)}</h1>` +
    extHtml("cardNotes", f) +
    pointsHtml(f) +
    (f.unverified ? `<div class="unv">未證實：${esc(f.unverified)}</div>` : "") +
    (f.disputed ? `<div class="disp-note"><span class="disp">說法不一</span>${esc(f.disputed)}</div>` : "") +
    sourcesHtml(f) + pol +
    changesHtml(f.changes) +
    (f.needs_sources ? `<div class="weak" title="查核原則：一般媒體（C）需要至少一個 A／B 級來源交叉比對；D 級來源只當參考，不當證據">${WEAK[f.needs_sources] || ""}</div>` : "") +
    voicesHtml(f) +
    (DATA.mode === "public" ? checksHtml(f) : reviewsHtml(f)) +
    (people ? `<div class="meta"><span class="lbl">相關人物</span>${people}</div>` : "") +
    (tags.length ? `<div class="tags">${tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : "") +
    (EXT.map((x) => x.factActions && x.factActions(f, API)).find(Boolean) || reportLink(f.key, f.text, { f: f.key })) + `</div>`;
}

// 屬實 first, the ones with problems last; same verdict: newest post first
const VERDICT_ORDER = ["事件屬實", "確實說過", "政策屬實", "數據正確", "正確", "大致屬實", "事實釐清", "無法確認", "證據不足",
  "屬於意見", "缺乏脈絡", "部分錯誤", "錯誤"];
const vrank = (v) => { const i = VERDICT_ORDER.indexOf(v); return i < 0 ? VERDICT_ORDER.length : i; };
const byVerdict = (a, b) => vrank(a.verdict) - vrank(b.verdict) || String(b.date).localeCompare(String(a.date));

function showIntro() {
  // the text is the site's own: <template id="intro-tpl"> in index.html (short on purpose: everyone sees it on
  // arrival, often on a phone; limits, steps and origin belong on the about page)
  const tpl = $("#intro-tpl");
  if (!tpl) return;
  $("#intro-body").replaceChildren(tpl.content.cloneNode(true));
  $("#intro-rules")?.addEventListener("click", () => { $("#intro").close(); $("#open-rules").click(); });
  if (!$("#intro").open) $("#intro").showModal();
  $("#intro").scrollTop = 0;
  $("#intro-h").focus({ preventScroll: true });     // start at the top, not at the first link
}

// 統計 dialog: from collected posts to facts, then what the facts are. Greyscale bars; verdict colours
// only in the row about posts. No per-party counts: the collection is selective, counts are not a score.
function statsHtml() {
  const F = DATA.facts, st = DATA.stats || {}, num = (n) => (n ?? 0).toLocaleString("zh-TW");
  const count = (keys) => { const c = {}; for (const k of keys) c[k] = (c[k] || 0) + 1; return c; };
  const bars = (c, order) => {
    const rows = (order || Object.keys(c).sort((a, b) => c[b] - c[a])).filter((k) => c[k]);
    const max = Math.max(...rows.map((k) => c[k]), 1);
    return `<div class="sbars">${rows.map((k) => `<span class="sl">${esc(k)}</span><span class="sb"><i style="width:${(100 * c[k] / max).toFixed(1)}%"></i></span><span class="sn">${num(c[k])}</span>`).join("")}</div>`;
  };
  const types = count(F.map((f) => f.type));
  const taiwan = new Set(REGIONS);
  const scope = count(F.map((f) => { const r = f.regions[0] || ""; return taiwan.has(r) ? "台灣" : r || "其他"; }));
  const local = count(F.flatMap((f) => f.regions.filter((r) => taiwan.has(r))));
  const src = count(F.map((f) => ({ "": "有 A／B 級來源", c_only: "只有一般媒體（C）", single: "只有一家一般媒體", d_only: "只有 D 級參考來源", none: "沒有來源連結" })[f.needs_sources || ""]));
  const partial = F.filter((f) => f.status === "部分證實").length;
  const mixAll = {}; for (const f of F) { const c = mix(f); for (const b in c) mixAll[b] = (mixAll[b] || 0) + c[b]; }
  const cites = Object.values(mixAll).reduce((a, b) => a + b, 0);
  const segs = ORDER.filter((b) => mixAll[b]).map((b) => `<i style="flex:${mixAll[b]};background:var(--v-${b})" title="${BLABEL[b]} ${mixAll[b]}"></i>`).join("");
  const label = ORDER.filter((b) => mixAll[b]).map((b) => `${BLABEL[b]} ${mixAll[b]}`).join("、");
  const tile = (n, t) => `<div class="tile"><b>${num(n)}</b><span>${t}</span></div>`;
  return `<h2>統計</h2>` +
    `<p class="lead">資料來源是整理者儲存的 Threads 貼文，儲存的貼文本身有選擇性，數字反映的是本站收錄的範圍，不代表全面情況。${st.from ? `貼文發布期間 ${esc(st.from)} 至 ${esc(st.to)}。` : ""}</p>` +
    `<h3>從貼文到事實</h3><div class="tiles">${tile(st.posts, "則儲存的貼文")}<em>→</em>${tile(st.events, "個事件")}<em>→</em>${tile(st.reports, "份查核報告")}<em>→</em>${tile(F.length, "則事實")}</div>` +
    `<p class="note">貼文依內容歸成事件並逐則查核（同一事件的多則貼文常合寫一份報告），再把查證後的事實整理成本頁的卡片；純意見與查不到資料的說法不成為事實。</p>` +
    `<h3>事實狀態</h3><p class="line">全部內容查到來源 ${num(F.length - partial)} · 部分內容查到來源 ${num(partial)}</p>` +
    `<h3>來源強度</h3>${bars(src, ["有 A／B 級來源", "只有一般媒體（C）", "只有一家一般媒體", "只有 D 級參考來源", "沒有來源連結"])}` +
    `<h3>事實類型</h3>${bars(types, TYPES)}` +
    `<h3>範圍</h3>${bars(scope, ["台灣", ...ABROAD, "其他"])}` +
    `<h3>台灣各地</h3>${bars(local)}` +
    `<h3>貼文如何引用這些事實</h3><p class="note">以下判定針對貼文，不是事實。共 ${num(cites)} 次引用；同一則貼文可能引用多則事實。</p>` +
    `<div class="mix" role="img" aria-label="${esc(label)}">${segs}</div>` +
    `<div class="legend">${ORDER.filter((b) => mixAll[b]).map((b) => `<span><i style="background:var(--v-${b})"></i>${BLABEL[b]} ${num(mixAll[b])}</span>`).join("")}</div>`;
}

// how posts cited the fact: the only place with verdict colours, under a heading that names the posts
function postsZone(f) {
  const c = mix(f), n = posts(f).length, d = diffs(f);
  const segs = ORDER.filter((b) => c[b]).map((b) => `<i style="flex:${c[b]};background:var(--v-${b})" title="${BLABEL[b]} ${c[b]}"></i>`).join("");
  const label = ORDER.filter((b) => c[b]).map((b) => `${BLABEL[b]} ${c[b]}`).join("、");
  return `<section class="pzone"><h3>貼文如何引用這則事實<span class="n">${n} 則</span></h3>` +
    `<p class="pnote">以下判定針對貼文，不是上方的事實。</p>` +
    `<div class="sub">這些貼文的查核結果</div><div class="mix" role="img" aria-label="${esc(label)}">${segs}</div>` +
    `<div class="legend">${ORDER.filter((b) => c[b]).map((b) => `<span><i style="background:var(--v-${b})"></i>${BLABEL[b]} ${c[b]}</span>`).join("")}</div>` +
    (d.length ? `<div class="sub">說法有出入 · ${d.length} 處</div>` + d.map((x) =>
      `<div class="diff"><div class="k p">貼文寫</div><div class="v">${hl(x.post)}</div><div class="k f">查到的事實</div><div class="v">${hl(x.fact)}</div></div>`).join("") : "") +
    `<div class="sub">提到這則事實的貼文</div>` + f.mentions.map((m, i) => mentionHtml(f, m, i)).join("") + `</section>`;
}

function mentionHtml(f, m, i) {
  const tl = m.event_id ? ` <a href="../timeline/#e=${encodeURIComponent(m.event_id)}" target="_blank" rel="noopener" title="在時間軸開啟">↗</a>` : "";
  // spot-checked roundups show how much was checked, never an overall verdict
  const sampleTxt = (x) => `抽查 ${x.checked}${x.total ? `／${x.total}` : ""} 項`;
  const pill = (p) => {
    if (p.sample) return `<span class="pill none" title="彙整貼文只抽查部分項目，不下總判定">${sampleTxt(p.sample)}</span>`;
    if (!p.verdict) return `<span class="pill none" title="這份報告只有整體判定，這則貼文沒有個別判定">未個別判定</span>`;
    const b = bucket(p);
    return `<span class="pill${b === "true" || b === "false" ? "" : " light"}" style="background:var(--v-${b})">${esc(p.verdict)}</span>`;
  };
  // our own one-line summary of the post (never the post's text); personal accounts are not named
  // verdict in the top-left; to its right, stacked: 貼文稱 (what the post claimed), the check's summary, meta
  const postHtml = (p) => `<details class="post"><summary><span class="pv">${pill(p)}${extHtml("reportBadges", m.report)}</span><span class="pbody">` +
    (p.claims.length ? `<span class="said">貼文稱：${hl(p.claims.join("；"))}</span>` : "") +
    `<span class="ptxt">${p.note ? hl(p.note) : `<span class="muted">（未另寫查核總結，見查核報告）</span>`}</span>` +
    `<span class="pby">${esc(p.who)} · ${esc(mmdd(p.date))}` +
    (p.url ? ` · <a href="${esc(p.url)}" target="_blank" rel="noopener" title="在 Threads 開啟">原貼文</a>` : "") +
    ` <button type="button" class="openrep" data-key="${esc(f.key)}" data-m="${i}" title="查看查核報告">查核報告 ›</button></span></span></summary></details>`;
  const ps = [...m.posts].sort(byVerdict), PREVIEW = 3;
  // the ones about this fact are on its card (unless its timeline gives both sides); the rest of the event's stay here
  const rest = m.perspectives.filter((p) => (!p.own || bothSides(f)) && p.says);
  const persp = rest.length ? `<details class="persp"><summary>同一事件的其他說法（${rest.length}）</summary>` +
    rest.map((p) => `<p><span class="stance">${esc(p.stance)}</span><b>${hl(p.who)}</b>：${hl(p.says)} ${sourceLink(p)}</p>`).join("") + `</details>` : "";
  return `<div class="ev">${hl(m.event_title)}${tl}<span class="muted">${esc(mmdd(m.date))} · ${m.posts.length} 則</span></div>` +
    ps.slice(0, PREVIEW).map(postHtml).join("") +
    (ps.length > PREVIEW ? `<details class="morep"><summary class="more">再看 ${ps.length - PREVIEW} 則貼文</summary>${ps.slice(PREVIEW).map(postHtml).join("")}</details>` : "") + persp;
}

// full fact-check report of one mention, in a dialog
function openReport(key, i) {
  const f = DATA.facts.find((x) => x.key === key), m = f && f.mentions[i];
  if (!m) return;
  const r = m.report;
  hit("report", m.rkey, key);
  history.replaceState(null, "", "#" + new URLSearchParams({ f: key, r: i }).toString());
  const vpill = (v, color) => { const b = bucket({ verdict: v, color }); return `<span class="pill${b === "true" || b === "false" ? "" : " light"}" style="background:var(--v-${b})">${esc(v)}</span>`; };
  // 存檔 sits right after the outlet's name, as on the fact card's 來源 row
  const ev = (x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a> <span class="muted">${esc(x.publisher)}</span>${x.archive_url ? " " + archLink(x) : ""}` +
    `<span class="muted">${x.tier ? " · " + esc(x.tier) : ""}${x.date ? " · " + esc(x.date) : ""}${x.role ? " · " + esc(x.role) : ""}</span></li>`;
  const article = `<p>${esc(r.summary)}</p>` +
    claimGroups(r.claims, m.fact_claims, (c) => `<li>${vpill(c.verdict, c.color)} ` +
      (c.post_url ? `<a class="ctitle" href="${esc(c.post_url)}" target="_blank" rel="noopener" title="在 Threads 開啟${esc(c.post_author)}的貼文">${esc(c.text)}</a>` : esc(c.text)) +
      (c.explanation ? `<div class="expl">${esc(c.explanation)}</div>` : "") + trail(c) +
      (c.evidence.length ? `<ul class="rev">${c.evidence.map(ev).join("")}</ul>` : "") +
      (dOnly(c) ? `<div class="weak">這項判定只有 D 級參考來源，D 級來源不作為判定依據，待補其他來源</div>` : "") + `</li>`);
  $("#rep-body").innerHTML = `<h2>查核報告</h2>` +
    `<div class="rhead">${r.sample ? `<span class="pill none">抽查 ${r.sample.checked}${r.sample.total ? `／${r.sample.total}` : ""} 項，不下總判定</span>` : vpill(r.verdict, r.color)}${r.tags.map((t) => `<span class="stance">${esc(t)}</span>`).join("")}</div>` +
    `<div class="rmeta">貼文：${m.posts.map((p) => p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.who)} ${esc(p.date)}</a>` : esc(p.who)).join("、")}` +
    `${r.checked_at ? ` · 查核於 ${esc(String(r.checked_at).slice(0, 16).replace("T", " "))}` : ""}` +
    `${r.updated_at && r.updated_at.slice(0, 10) > String(r.checked_at || "").slice(0, 10) ? ` · 更新於 ${esc(r.updated_at.slice(0, 10))}` : ""}${r.checked_by !== "human-confirmed" ? " · 尚未經人工查核" : ""}</div>` +
    changesHtml(r.changes) +
    reportLink(key, f.text, { f: key, r: i }) +
    (r.brief ? reportTabs(briefHtml(r.brief), article) : article);
  if (r.brief) wireTabs($("#rep-body"));
  $("#rep").showModal();
}

// 重點: the check as short bullets, what holds apart from what doesn't; the full text is the other tab
const BRIEF = [["ok", "✅", "有依據的部分"], ["fix", "⚠️", "需要更正或補充的部分"], ["missing", "❓", "查不到或沒查的部分"], ["view", "💬", "評論或推測"]];
function briefHtml(b) {
  const head = (icon, label) => `<h3><span aria-hidden="true">${icon}</span> ${label}</h3>`;
  return head("📝", "小結") + `<p class="bend">${esc(b.end)}</p>` + BRIEF.filter(([k]) => (b[k] || []).length).map(([k, icon, label]) =>
    head(icon, label) + `<ul class="brief">${b[k].map((p) => `<li>${briefPoint(p)}</li>`).join("")}</ul>`).join("");
}
// each cited outlet in the text's （…） becomes a link, in order
function briefPoint(p) {
  let out = "", rest = p.text;
  for (const c of p.cites || []) {
    const at = ["（", "、"].flatMap((a) => ["、", "）"].map((z) => rest.indexOf(a + c.name + z))).filter((n) => n >= 0);
    if (!at.length) continue;
    const n = Math.min(...at) + 1;
    out += esc(rest.slice(0, n)) + `<a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.name)}</a>`;
    rest = rest.slice(n + c.name.length);
  }
  return out + esc(rest);
}
function reportTabs(brief, article) {
  const tab = (id, label, on) => `<button type="button" role="tab" id="rt-${id}" aria-controls="rp-${id}" aria-selected="${on}" tabindex="${on ? 0 : -1}">${label}</button>`;
  return `<div class="rtabs" role="tablist" aria-label="報告的寫法">${tab("brief", "重點", true)}${tab("article", "文章版", false)}</div>` +
    `<div role="tabpanel" id="rp-brief" aria-labelledby="rt-brief">${brief}</div>` +
    `<div role="tabpanel" id="rp-article" aria-labelledby="rt-article" hidden>${article}</div>`;
}
function wireTabs(root) {
  const tabs = [...root.querySelectorAll('[role="tab"]')];
  const show = (t) => tabs.forEach((x) => {
    const on = x === t;
    x.setAttribute("aria-selected", on);
    x.tabIndex = on ? 0 : -1;
    root.querySelector("#" + x.getAttribute("aria-controls")).hidden = !on;
  });
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(t));
    t.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const to = tabs[(i + 1) % tabs.length];      // two tabs: either arrow goes to the other one
      show(to);
      to.focus();
    });
  });
}

// claims under a heading for what the check found, so a reader sees what holds and what doesn't before the details.
// 查不到 has its own group: not found is not the same as wrong (principles §0 point 4).
const CLAIM_GROUPS = [
  ["有依據", ["正確", "事件屬實", "確實說過", "政策屬實", "數據正確", "大致屬實"]],
  ["需要更正或補充", ["錯誤", "部分錯誤", "缺乏脈絡"]],
  ["查不到或證據不足", ["無法確認", "證據不足"]],
  ["背景整理", ["事實釐清"]],
  ["評論或推測", ["屬於意見"]],
];
function byFinding(claims) {
  const known = CLAIM_GROUPS.flatMap(([, v]) => v);
  return [...CLAIM_GROUPS.map(([label, v]) => [label, claims.filter((c) => v.includes(c.verdict))]),
    ["其他", claims.filter((c) => !known.includes(c.verdict))]].filter(([, cs]) => cs.length);
}

// a report checks every claim in the post; the ones this fact came from go first, the rest (and their
// sources, which are not this fact's sources) under their own heading; each part is grouped by finding
function claimGroups(claims, mine, li) {
  const own = new Set(mine || []);
  let n = 1;      // one numbering through the whole report
  const list = (cs) => byFinding(cs).map(([label, g]) => {
    const start = n;
    n += g.length;
    return `<h4 class="rgroup">${label}<span class="n">${g.length} 項</span></h4><ol class="rclaims" start="${start}">${g.map(li).join("")}</ol>`;
  }).join("");
  if (!own.size || own.size >= claims.length) return `<h3>主張</h3>${list(claims)}`;
  const pick = (want) => list(claims.filter((_, i) => own.has(i) === want));
  return `<h3>與這則事實相關的主張</h3>${pick(true)}` +
    `<h3>這則貼文的其他主張</h3><p class="muted rnote">以下主張和來源屬於同一則貼文的其他內容，不是上方事實的來源。</p>${pick(false)}`;
}

// how a 無法確認／證據不足 claim was checked: sources looked at, the closest finding, what is missing
function trail(c) {
  if (!c.search_summary && !c.missing) return "";
  return `<div class="trail">${c.search_summary ? `<span>${esc(c.search_summary)}</span>` : ""}`
    + `${c.closest_finding ? `<span>最接近的資料：${esc(c.closest_finding)}</span>` : ""}`
    + `${c.missing ? `<span>缺：${esc(c.missing)}</span>` : ""}</div>`;
}

function toggleTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  for (const m of document.querySelectorAll('meta[name="theme-color"]')) m.content = dark ? "#ffffff" : "#17181a";   // browser bar follows
  store.set("tl-theme", root.dataset.theme);
}
