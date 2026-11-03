// Timeline page: reads data/events.json; layout A (shared month axis) or B (per-lane board).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const store = { get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
                set(k, v) { try { localStorage.setItem(k, v); } catch {} } };
let DATA = null, VIEW = null;          // VIEW: sidebar path of the shown timeline
let TERMS = [];                        // active global search: lowercased keyword (+ synonyms)
// timelines whose posts carry a site's extra lanes (台灣備忘錄: 台北局處) have `depts` set
const hasDepts = (id) => !!(DATA.timelines[id] || {}).depts;
const cur = () => DATA.timelines[VIEW];

const yymmdd = (d) => d ? d.slice(2, 4) + d.slice(5, 7) + d.slice(8, 10) : "";

// 查核 verdict as a symbol in the card's top-left corner (colour alone is hard to tell apart):
// 屬實 / 大致屬實 O, 部分錯誤 / 缺乏脈絡 △, 錯誤 ✕; other verdicts (證據不足, 無法確認…) none.
const FC_MARKS = { green: "O", lightgreen: "O", orange: "△", red: "✕" };
function fcMark(e) {
  const s = fcEventReport(e).s, mark = s && FC_MARKS[s.color];
  return mark ? `<span class="fc-mark fc-mark-${esc(s.color)}" title="${esc(s.verdict_tag)}">${mark}</span>` : "";
}

function card(e) {
  const src = e.date_source === "post" ? ' <span class="src">(發文日)</span>' : "";
  const loc = e.location ? `<div class="loc">${esc(e.location)}</div>` : "";
  const checked = e.posts.some((p) => (DATA.factchecks || {})[p.post_id]);   // has a 查核 report
  const checking = fcRunning(e);                                             // being checked now
  const v = checked && fcEventReport(e).s?.color;                             // verdict -> left-edge style
  const unsure = e.uncertain ? `<span class="unsure" title="分類待確認:${esc(e.uncertain_reason || "")}">分類?</span>` : "";
  return `<div class="ev${checked ? " checked" : ""}${v ? ` v-${esc(v)}` : ""}${checking ? " checking" : ""}" data-id="${esc(e.id)}"${DATA.editable && !e.is_roundup ? ' draggable="true"' : ""}>
    <span class="n">${unsure}${e.posts.length} 則</span><div class="d">${fcMark(e)}${yymmdd(e.date)}${src}</div>
    <div>${esc(e.title)}</div>${loc}${checking ? '<div class="checking-label">查核中…</div>' : ""}</div>`;
}

// Global search (sidebar box, applied on submit): a title matches when it contains the keyword,
// case-insensitive; 中配 and 陸配 find each other. An event matches by its own title or any of
// its posts' titles.
const SYNONYMS = [["中配", "陸配"]];
function searchTerms(q) {
  q = q.trim().toLowerCase();
  if (!q) return [];
  const out = new Set([q]);
  for (const group of SYNONYMS) for (const w of group) if (q.includes(w))
    for (const alt of group) out.add(q.replaceAll(w, alt));
  return [...out];
}
const hit = (text) => TERMS.some((t) => String(text || "").toLowerCase().includes(t));
function matchesSearch(e) {
  // same rule as the sidebar counts: a post also matches by the title of any event it is in,
  // in any timeline (e.g. 「六改四」 in its 中配與移民 event while its 親中 event is titled otherwise)
  if (!TERMS.length || hit(e.title)) return true;
  const et = eventTitles();
  return e.posts.some((p) => hit(p.title) || (et[p.post_id] || []).some(hit));
}

// Matching posts per sidebar node (each post counted once per node, ancestors included).
// A post matches by its own title or by the title of any timeline event it belongs to
// (event titles can be corrected by hand, post titles cannot).
let EVENT_TITLES = null;
function eventTitles() {
  if (!EVENT_TITLES) {
    EVENT_TITLES = {};
    for (const t of Object.values(DATA.timelines)) for (const e of t.events)
      for (const p of e.posts) (EVENT_TITLES[p.post_id] ||= []).push(e.title);
  }
  return EVENT_TITLES;
}
function searchCounts() {
  const counts = {}, et = eventTitles();
  let total = 0;
  for (const [title, nodes, pid] of DATA.search || []) {
    if (!hit(title) && !(et[pid] || []).some(hit)) continue;
    total++;
    const seen = new Set();
    for (const i of nodes) {
      const parts = DATA.tree[i].split("/");
      for (let k = 1; k <= parts.length; k++) seen.add(parts.slice(0, k).join("/"));
    }
    for (const n of seen) counts[n] = (counts[n] || 0) + 1;
  }
  return { counts, total };
}

function runSearch() {
  TERMS = searchTerms($("#q").value);
  const info = $("#q-info");
  if (!TERMS.length) {
    info.hidden = true;
  } else {
    const { total } = searchCounts();
    info.hidden = false;
    info.innerHTML = `「${esc($("#q").value.trim())}」:${total.toLocaleString()} 則貼文・<a id="q-clear">清除</a>`;
    // Stay on this timeline if it has matches; otherwise jump to the one with the most.
    const n = (id) => DATA.timelines[id].events.filter(matchesSearch).length;
    if (!n(VIEW)) {
      const best = DATA.cities.map((id) => [id, n(id)]).sort((a, b) => b[1] - a[1])[0];
      if (best && best[1]) return selectView(best[0]);
    }
  }
  selectView(VIEW);
}

// 查核 filter: toggle chips above the board, one per verdict in this view (+ 未查核). None on =
// show everything; several on = events with any of them. Remembered per browser.
const FC_ORDER = ["事件屬實", "確實說過", "政策屬實", "數據正確", "大致屬實", "缺乏脈絡", "部分錯誤", "錯誤",
  "證據不足", "無法確認", "事實釐清", "屬於意見"];
const FC_NONE = "未查核";
let FC_FILTER = new Set((() => { try { return JSON.parse(store.get("tl-fc-filter", "[]")); } catch { return []; } })());
const fcVerdict = (e) => fcEventReport(e).s?.verdict_tag || FC_NONE;
const fcPass = (e) => !FC_FILTER.size || FC_FILTER.has(fcVerdict(e));
function renderFcFilter() {
  const counts = {};
  for (const e of cur().events) if (matchesSearch(e)) counts[fcVerdict(e)] = (counts[fcVerdict(e)] || 0) + 1;
  const tags = [...FC_ORDER, ...Object.keys(counts).filter((t) => t !== FC_NONE && !FC_ORDER.includes(t)), FC_NONE]
    .filter((t) => counts[t] || FC_FILTER.has(t));
  const color = {};
  for (const s of Object.values(DATA.factchecks || {})) color[s.verdict_tag] ||= s.color;
  $("#fc-filter").innerHTML = `<span class="muted">查核:</span>` + tags.map((t) => {
    const on = FC_FILTER.has(t);
    return `<button type="button" class="fc-chip${on ? ` on fc-${esc(color[t] || "gray")}` : ""}" data-fc-filter="${esc(t)}"`
      + ` aria-pressed="${on}">${esc(t)} <small>${counts[t] || 0}</small></button>`;
  }).join("") + (FC_FILTER.size ? `<button type="button" class="fc-chip-clear" data-fc-filter="">清除</button>` : "");
}
function toggleFcFilter(tag) {
  if (!tag) FC_FILTER.clear();
  else FC_FILTER.has(tag) ? FC_FILTER.delete(tag) : FC_FILTER.add(tag);
  store.set("tl-fc-filter", JSON.stringify([...FC_FILTER]));
  renderBoard(); renderRoundups();
}

function visibleEvents() {
  const evs = cur().events.filter((e) => !e.is_roundup && matchesSearch(e) && fcPass(e));
  return $("#only-uncertain").checked ? evs.filter((e) => e.uncertain) : evs;
}

function renderBoard() {
  renderFcFilter();
  const evs = visibleEvents();
  const descs = $("#by-dept").checked && hasDepts(VIEW) ? {} : cur().lane_desc || {};
  // lane header: name + its 政治 tree description (full text on hover)
  const head = (l) => `<div class="head" title="${esc(descs[l] || "")}">${esc(l)}`
    + (descs[l] ? `<small>${esc(descs[l])}</small>` : "") + `</div>`;
  // 看局處: lanes are city-government departments; an event sits under each of its departments.
  const byDept = $("#by-dept").checked && hasDepts(VIEW);
  const inLane = byDept ? (e, l) => (e.departments || []).includes(l) : (e, l) => e.lane === l;
  // 只看待確認 shows every lane, so a card can be dragged into a lane that has no 待確認 events
  const allLanes = !byDept && $("#only-uncertain").checked && evs.length;
  const lanes = (byDept ? DATA.dept_lanes || [] : cur().lanes).filter((l) => allLanes || evs.some((e) => inLane(e, l)));
  const drop = (l) => DATA.editable && !byDept ? ` data-lane="${esc(l)}"` : "";
  const layout = store.get("tl-layout", "A");
  $("#layout-a").classList.toggle("on", layout === "A");
  $("#layout-b").classList.toggle("on", layout === "B");
  if (!lanes.length) {
    // matches that are all roundups live in the 彙整 sidebar: say so (it may be collapsed)
    const rs = TERMS.length || FC_FILTER.size
      ? cur().events.filter((e) => e.is_roundup && matchesSearch(e) && fcPass(e)).length : 0;
    $("#board").innerHTML = `<p class="empty-city">${rs ? `符合條件的 ${rs} 則在右側「彙整」`
      : TERMS.length ? "這個時間軸沒有符合搜尋的事件"
      : FC_FILTER.size ? "這個時間軸沒有符合查核篩選的事件" : "沒有事件"}</p>`;
    return;
  }
  let html;
  if (layout === "A") {
    const months = [...new Set(evs.map((e) => e.date.slice(0, 7)))].sort().reverse();
    html = `<div class="grid" style="grid-template-columns:70px repeat(${lanes.length},190px)">`
      + `<div class="head"></div>` + lanes.map((l) => head(l)).join("");
    for (const m of months) {
      html += `<div class="month">${m}</div>`;
      for (const l of lanes) {
        const cell = evs.filter((e) => inLane(e, l) && e.date.startsWith(m));
        html += `<div class="cell"${drop(l)}>${cell.map(card).join("")}</div>`;
      }
    }
  } else {
    html = `<div class="grid" style="grid-template-columns:repeat(${lanes.length},190px)">`
      + lanes.map((l) => head(l)).join("")
      + lanes.map((l) => `<div class="cell"${drop(l)}>${evs.filter((e) => inLane(e, l)).map(card).join("")}</div>`).join("");
  }
  $("#board").innerHTML = html + "</div>";
}

const PANEL_ICON = (collapsed) => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
  + 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/>'
  + '<path d="M15 4v16"/>' + (collapsed ? '<path d="M10 10l-2 2 2 2"/>' : '<path d="M8 10l2 2-2 2"/>') + "</svg>";

// Left sidebar: icon next to the title collapses it to a thin strip (remembered per browser).
const TREE_ICON = (collapsed) => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
  + 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/>'
  + '<path d="M9 4v16"/>' + (collapsed ? '<path d="M14 10l2 2-2 2"/>' : '<path d="M16 10l-2 2 2 2"/>') + "</svg>";
function renderNav() {
  const collapsed = store.get("tl-nav", "open") === "closed", label = collapsed ? "展開側欄" : "收合側欄";
  $("#nav").classList.toggle("collapsed", collapsed);
  $("#toggle-tree").innerHTML = TREE_ICON(collapsed);
  $("#toggle-tree").title = label; $("#toggle-tree").setAttribute("aria-label", label);
}
$("#toggle-tree").onclick = () => {
  store.set("tl-nav", store.get("tl-nav", "open") === "closed" ? "open" : "closed"); renderNav();
};
renderNav();

function renderRoundups() {
  const rs = cur().events.filter((e) => e.is_roundup && matchesSearch(e) && fcPass(e));
  $("#roundups-title").textContent = `彙整(${rs.length})`;
  $("#roundup-list").innerHTML = rs.map(card).join("") || '<p class="muted">沒有彙整貼文</p>';
  // while searching, a collapsed 彙整 sidebar opens if it holds matches (not remembered)
  const hidden = store.get("tl-roundups", "open") === "closed" && !(TERMS.length && rs.length);
  $("#roundups").classList.toggle("hidden", hidden);
  // panel icon: arrow points the way the sidebar will move
  const btn = $("#toggle-roundups"), label = hidden ? `展開彙整(${rs.length})` : "收合彙整";
  btn.innerHTML = PANEL_ICON(hidden);
  btn.title = label; btn.setAttribute("aria-label", label);
}

// Collapsible tree: ▸/▾ toggles a branch (remembered per browser); 台灣 → 地方 open by default.
// A node with a timeline (a city or a 中央 view) is clickable; others (e.g. 人事同意權) are not.
function openSet() {
  try { return new Set(JSON.parse(store.get("tl-open", "null")) || ["台灣", "台灣/地方"]); }
  catch { return new Set(["台灣", "台灣/地方"]); }
}

function renderTree() {
  const open = openSet();
  // While searching: only categories with matching posts, all expanded, counts = matches.
  const sc = TERMS.length ? searchCounts().counts : null;
  const hasKids = (path) => DATA.tree.some((p) => p.startsWith(path + "/"));
  const visible = (path) => {                       // every ancestor must be open
    const parts = path.split("/");
    return parts.slice(0, -1).every((_, i) => open.has(parts.slice(0, i + 1).join("/")));
  };
  // (a timeline whose events match only by event title also stays, with its ancestors)
  const viewHits = sc ? DATA.cities.filter((id) => DATA.timelines[id].events.some(matchesSearch)) : [];
  const shown = sc ? (path) => sc[path] > 0 || viewHits.some((v) => v === path || v.startsWith(path + "/"))
                   : (path) => visible(path) && (DATA.tree_counts || {})[path] !== 0;   // no empty nodes
  $("#tree").innerHTML = DATA.tree.filter(shown).map((path) => {
    const parts = path.split("/"), name = parts[parts.length - 1];
    const isView = path in DATA.timelines;
    const cls = "node" + (isView ? " city" : "") + (path === VIEW ? " cur" : "");
    const arrow = hasKids(path) && !sc
      ? `<span class="arrow" data-toggle="${esc(path)}">${open.has(path) ? "▾" : "▸"}</span>`
      : `<span class="arrow"></span>`;
    const count = sc ? ` <small class="hit">(${sc[path] || 0})</small>`
      : DATA.tree_counts && DATA.tree_counts[path] != null ? ` <small>(${DATA.tree_counts[path]})</small>` : "";
    return `<div class="${cls}" style="padding-left:${2 + (parts.length - 1) * 12}px"`
      + (isView ? ` data-view="${esc(path)}"` : "") + `>${arrow}${esc(name)}${count}</div>`;
  }).join("");
}

// Shareable URL: #v=<timeline>&e=<event id> — the open timeline and event (replaceState, so
// clicking around does not fill the back-button history).
function setHash(eventId) {
  const h = new URLSearchParams({ v: VIEW });
  if (eventId) h.set("e", eventId);
  history.replaceState(null, "", "#" + h.toString());
}
// Opens what the URL names: the event (searched in every timeline if not in #v), else the view.
function applyHash() {
  const h = new URLSearchParams(location.hash.slice(1)), v = h.get("v"), id = h.get("e");
  let view = v in DATA.timelines ? v : null;
  if (id && !(view && DATA.timelines[view].events.some((x) => x.id === id)))
    view = DATA.cities.find((c) => DATA.timelines[c].events.some((x) => x.id === id)) || view;
  if (!view) return false;
  selectView(view);
  if (id) openEvent(id);
  return true;
}

function selectView(id) {
  VIEW = id; store.set("tl-view", id); setHash(null);
  const t = cur(), shown = t.events.filter(matchesSearch);
  const n = shown.filter((e) => !e.is_roundup).length;
  $("#city-title").textContent = `${t.title} 時間軸`;
  $("#by-dept-label").hidden = !hasDepts(id);
  $("#view-desc").textContent = t.desc || "";
  $("#view-desc").title = t.desc || "";
  $("#counts").textContent = `${n} 個事件・${shown.reduce((s, e) => s + e.posts.length, 0)} 則貼文`
    + (TERMS.length ? "(符合搜尋)" : "");
  renderTree(); renderBoard(); renderRoundups();
}

function openEvent(id) {
  const e = cur().events.find((x) => x.id === id);
  if (!e) return;
  const posts = e.posts.map((p) => {
    const tierCls = p.tier <= 4 && p.tier_label !== "個人" ? ` t${p.tier}` : "";
    const tier = tierCls ? `<span class="tier">${esc(p.tier_label)}</span>` : "";
    // A screenshot that fails to load is replaced by the post's text.
    // A shimmering skeleton shows until the screenshot loads; a failed image becomes the post text.
    const body = p.shot ? `<div class="shot loading"><img src="${esc(p.shot)}" loading="lazy" alt="${esc(p.title)}" data-text="${esc(p.text)}"`
        + ` onload="this.parentNode.classList.remove('loading')"`
        + ` onerror="this.parentNode.classList.remove('loading');this.replaceWith(Object.assign(document.createElement('div'),{className:'text',textContent:this.dataset.text}))"></div>`
                        : `<div class="text">${esc(p.text)}</div>`;
    return `<div class="post${tierCls}"><div class="meta">${tier}@${esc(p.author)}・${esc(p.posted_at)}・`
      + `<a href="${esc(p.url)}" target="_blank" rel="noopener">原始貼文</a>`
      + `<span class="fc-post-tag" data-pid="${esc(p.post_id)}">${fcPostTag(e, p.post_id)}</span></div>${body}</div>`;
  }).join("");
  const depts = (e.departments || []).map((d) => `<span class="dept">${esc(d)}</span>`).join("");
  const unsure = e.uncertain ? `<p class="muted">待確認:${esc(e.uncertain_reason)}</p>` : "";
  // 不是彙整 / 設為彙整 (single-post events only; only when served by Vault QA, not the export)
  const pid = e.posts.length === 1 ? e.posts[0].post_id : null;
  const toggle = DATA.editable && pid
    ? `<button type="button" class="roundup-toggle" data-roundup="${e.is_roundup ? "0" : "1"}" data-pid="${esc(pid)}">`
      + `${e.is_roundup ? "不是彙整,放回欄位" : "設為彙整"}</button>` : "";
  // 查核: the verdict tag next to the title; one bar for the whole event under the summary
  const checks = fcBar(e);
  OPEN_EVENT = e;
  $("#modal-body").innerHTML = `<h2>${esc(e.title)}<span class="fc-title-tags">${fcTitleTags(e)}</span></h2><p class="muted">${esc(e.date)}`
    + `${e.date_source === "post" ? "(發文日)" : ""}・${esc(e.lane)}${e.location ? "・" + esc(e.location) : ""}`
    + `・${esc(e.id)}${e.is_roundup ? "・彙整" : ""}</p>${toggle}`
    + `${depts ? `<p>${depts}</p>` : ""}<p>${esc(e.summary)}</p>${checks}${unsure}${posts}`;
  if (!$("#modal").open) $("#modal").showModal();
  setHash(e.id);
}

document.addEventListener("click", (ev) => {
  const t = ev.target.closest("[data-toggle]");
  if (t) {
    const open = openSet(), path = t.dataset.toggle;
    open.has(path) ? open.delete(path) : open.add(path);
    store.set("tl-open", JSON.stringify([...open]));
    return renderTree();
  }
  const v = ev.target.closest("[data-view]");
  if (v) {                                   // a timeline with sub-timelines (台北 → 行道樹) opens too
    const open = openSet();
    if (DATA.tree.some((p) => p.startsWith(v.dataset.view + "/")) && !open.has(v.dataset.view)) {
      open.add(v.dataset.view); store.set("tl-open", JSON.stringify([...open]));
    }
    return selectView(v.dataset.view);
  }
  const ff = ev.target.closest("[data-fc-filter]");
  if (ff) return toggleFcFilter(ff.dataset.fcFilter);
  const r = ev.target.closest("[data-roundup]");
  if (r) return setRoundup(r);
  const f = ev.target.closest("[data-fc]");
  if (f) return factcheckAction(f);
  if (ev.target.closest("#q-clear")) { $("#q").value = ""; return runSearch(); }
  const e = ev.target.closest(".ev");
  if (e) openEvent(e.dataset.id);
});
// Drag a card into another lane to reclassify it, or back into its own lane to confirm it
// (clears 分類?). Written to 手動修正.md as `- lane` + `- ok`; no model call.
let DRAG = null;
$("#board").addEventListener("dragstart", (ev) => {
  const c = ev.target.closest(".ev[draggable]");
  if (!c) return;
  DRAG = c.dataset.id; ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", DRAG);
  c.classList.add("dragging"); $("#board").classList.add("drag-on");
});
$("#board").addEventListener("dragend", () => {
  DRAG = null; $("#board").classList.remove("drag-on");
  document.querySelectorAll(".dragging,.drop-over").forEach((x) => x.classList.remove("dragging", "drop-over"));
});
$("#board").addEventListener("dragover", (ev) => {
  const cell = DRAG && ev.target.closest("[data-lane]");
  if (!cell) return;
  ev.preventDefault();
  document.querySelectorAll(".drop-over").forEach((x) => x !== cell && x.classList.remove("drop-over"));
  cell.classList.add("drop-over");
});
$("#board").addEventListener("drop", async (ev) => {
  const cell = DRAG && ev.target.closest("[data-lane]");
  if (!cell) return;
  ev.preventDefault();
  const id = DRAG, lane = cell.dataset.lane, e = cur().events.find((x) => x.id === id);
  if (!e || (e.lane === lane && !e.uncertain)) return;
  const card = $("#board").querySelector(`.ev[data-id="${CSS.escape(id)}"]`);
  card?.classList.add("saving");
  try {
    const r = await fetch("lane", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_id: id, lane }) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    DATA = await (await fetch("data/events.json")).json(); EVENT_TITLES = null;
    selectView(VIEW);
  } catch (err) {
    card?.classList.remove("saving");
    card?.insertAdjacentHTML("beforeend", `<div class="drop-err">重新分類失敗(${esc(err.message)})</div>`);
  }
});

// Writes the correction, then reloads the data (corrections apply on read) and reopens the event.
async function setRoundup(btn) {
  btn.disabled = true; btn.textContent = "更新中…";
  try {
    const r = await fetch("roundup", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ post_id: btn.dataset.pid, roundup: btn.dataset.roundup === "1" }) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    DATA = await (await fetch("data/events.json")).json(); EVENT_TITLES = null;
    const t = cur(), ev = t.events.find((x) => x.posts.length === 1 && x.posts[0].post_id === btn.dataset.pid);
    selectView(VIEW);
    if (ev) openEvent(ev.id); else $("#modal").close();
  } catch (err) {
    btn.disabled = false; btn.textContent = `失敗(${err.message}),再試一次`;
  }
}

// ---- 查核 (fact-check, the principles): a bar above each post's screenshot ----
// Checked posts show their verdict tag + summary; clicking the bar expands the saved report below it.
const fcBadge = (tag, color) => `<span class="fc-verdict fc-${esc(color || "gray")}">${esc(tag)}</span>`;
const fcChecked = (s, open) => `${fcBadge(s.verdict_tag, s.color)}<span class="fc-summary">${esc(s.summary)}</span>`
  + `<span class="fc-toggle">${open ? "▾ 收合報告" : "▸ 展開報告"}</span>`;
let OPEN_EVENT = null;                       // the event shown in the modal
// An event is checked as a whole (all its posts in one report). Its report: the one covering the
// most of its posts (latest first); covered < posts.length when posts were added after the check.
function fcEventReport(e) {
  let best = null, covered = 0;
  for (const p of e.posts) {
    const s = (DATA.factchecks || {})[p.post_id];
    if (!s) continue;
    const n = e.posts.filter((q) => (s.post_ids || [p.post_id]).includes(q.post_id)).length;
    if (n > covered || (n === covered && String(s.checked_at) > String(best.checked_at))) { best = s; covered = n; }
  }
  return { s: best, covered };
}
// A post's own verdict inside a multi-post event report (note on hover).
function fcPostTag(e, pid) {
  const v = fcEventReport(e).s?.post_verdicts?.[pid];
  return v ? `<span title="${esc(v.note)}">${fcBadge(v.verdict_tag, v.color)}</span>` : "";
}
function fcRefreshPostTags(e) {
  document.querySelectorAll("#modal-body .fc-post-tag").forEach((el) => { el.innerHTML = fcPostTag(e, el.dataset.pid); });
}
function fcTitleTags(e) {
  const { s } = fcEventReport(e);
  return s ? fcBadge(s.verdict_tag, s.color) : "";
}
// Checks keep running on the server when the modal closes (or the page reloads); the bar shows that
// and updates itself when the report is saved.
const FC_LOCAL = new Set(), FC_REMOTE = new Set();   // post ids being checked: by this tab / elsewhere
const fcRunning = (e) => e.posts.some((p) => FC_LOCAL.has(p.post_id) || FC_REMOTE.has(p.post_id));
function fcBar(e) {
  if (!DATA.editable) return "";
  const { s, covered } = fcEventReport(e), n = e.posts.length;
  const runLabel = n > 1 ? `查核全部 ${n} 則貼文` : "查核";
  const pids = esc(JSON.stringify(e.posts.map((p) => p.post_id)));
  if (fcRunning(e)) return `<div class="fc" data-pids="${pids}"><div class="fc-bar">`
    + `<span class="fc-summary muted">查核中…(約 2–5 分鐘;關掉視窗也會繼續,完成後自動更新)</span></div></div>`;
  const bar = s
    ? `<div class="fc-bar fc-open" data-fc="open" role="button" tabindex="0" title="展開 / 收合查核報告">${fcChecked(s, false)}</div>`
      + (covered < n ? `<p class="fc-partial muted">這份報告只涵蓋 ${covered}/${n} 則貼文 `
        + `<button type="button" class="fc-btn" data-fc="run">${runLabel}</button></p>` : "")
    : `<div class="fc-bar"><span class="fc-summary muted">尚未查核${n > 1 ? `(${n} 則貼文會一起查)` : ""}</span>`
      + `<button type="button" class="fc-btn" data-fc="run">${runLabel}</button></div>`;
  return `<div class="fc" data-rid="${esc(s ? s.report_id : "")}" data-pids="${pids}">`
    + `${bar}<div class="fc-report" hidden></div></div>`;
}

const fcLink = (url, text) => /^https?:\/\//.test(url || "")
  ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text || url)}</a>` : esc(text || "");
const fcDates = (ds) => (ds || []).length ? `<ol class="fc-dates">${ds.map((d) =>
  `<li><b>${esc(d.date || "日期不明")}</b> ${esc(d.event)}${d.source_url ? " " + fcLink(d.source_url, "來源") : ""}</li>`).join("")}</ol>` : "";
const SOURCE_GROUPS = [["政府資料", ["政府網站"]], ["媒體", ["媒體"]], ["其他", null]];

function fcPostVerdicts(r) {
  const pv = r.post_verdicts || {};
  const rows = (r.posts || []).filter((p) => pv[p.post_id]).map((p) => {
    const v = pv[p.post_id];
    return `<li>${fcBadge(v.verdict_tag, v.color)} ${fcLink(p.url, "@" + p.author)}:${esc(v.note)}</li>`;
  }).join("");
  return rows ? `<h4>各貼文判定</h4><ul class="fc-pv">${rows}</ul>` : "";
}

function fcReport(r) {
  const cost = r.usage?.cost_usd;                    // cost chip at the end of the tags
  const costTitle = r.cost_total_usd != null && r.cost_total_usd > cost
    ? `這次查核 US$${cost.toFixed(2)}・含重新查核累計 US$${r.cost_total_usd.toFixed(2)}` : "這次查核的 API 費用";
  const tags = (r.tags || []).map((t) => `<span class="fc-tag${t === "待人工確認" ? " warn" : ""}">${esc(t)}</span>`).join("")
    + (r.via === "claude-code" ? `<span class="fc-tag fc-cost" title="在 Claude Code session 查核,不用 API 費用">Claude Code・US$0</span>`
       : cost != null ? `<span class="fc-tag fc-cost" title="${esc(costTitle)}">US$${cost.toFixed(2)}</span>` : "");
  const sp = r.speaker || {};
  const speaker = sp.type ? `<p class="muted">發言者:${esc(sp.type)}${sp.name ? "・" + esc(sp.name) : ""}`
    + `${sp.source_tier ? `・來源等級 ${esc(sp.source_tier)}` : ""}`
    + `${sp.original_source ? "・原始出處:" + esc(sp.original_source) : ""}</p>` : "";
  const claims = (r.claims || []).map((c) => {
    const ev = (c.evidence || []).map((e) => `<li>[${esc(e.role || "")}・${esc(e.tier || "?")}] `
      + `${fcLink(e.url, e.title)}・${esc(e.publisher)}・${esc(e.date || "日期不明")}`
      + `${e.quote ? `<blockquote>${esc(e.quote)}</blockquote>` : ""}</li>`).join("");
    const trail = c.search_summary || c.missing
      ? `<p class="muted">${esc(c.search_summary || "")}${c.closest_finding ? `<br>最接近的資料:${esc(c.closest_finding)}` : ""}`
        + `${c.missing ? `<br>缺:${esc(c.missing)}` : ""}</p>` : "";
    const log = (c.search_log || []).length
      ? `<details><summary>搜尋紀錄</summary><ul>${c.search_log.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></details>` : "";
    return `<div class="fc-claim"><p><span class="fc-tag">${esc(c.kind)}</span><b>${esc(c.verdict)}</b>`
      + `<span class="muted">(信心${esc(c.confidence)})</span> ${esc(c.text)}</p>`
      + `<p>${esc(c.explanation)}</p>${trail}${fcDates(c.key_dates)}${ev ? `<ul class="fc-ev">${ev}</ul>` : ""}${log}</div>`;
  }).join("");
  // 參考來源: every evidence item, de-duplicated by URL, grouped 政府 → 媒體 → 其他
  const seen = new Set(), all = [];
  for (const c of r.claims || []) for (const e of c.evidence || [])
    if (e.url && !seen.has(e.url)) { seen.add(e.url); all.push(e); }
  const used = new Set();
  const sources = SOURCE_GROUPS.map(([name, types]) => {
    const items = all.filter((e) => !used.has(e) && (!types || types.includes(e.source_type)));
    items.forEach((e) => used.add(e));
    return items.length ? `<h4>${name}</h4><ul>${items.map((e) =>
      `<li>${esc(e.publisher)}・${fcLink(e.url, e.title)}・${esc(e.date || "日期不明")}</li>`).join("")}</ul>` : "";
  }).join("");
  const searches = ((r.searches || []).length
    ? `<details><summary>實際搜尋關鍵字(${r.searches.length})</summary><ul>${r.searches.map((q) => `<li>${esc(q)}</li>`).join("")}</ul></details>` : "")
    + ((r.fetches || []).length
    ? `<details><summary>打開閱讀的網頁(${r.fetches.length})</summary><ul>${r.fetches.map((f) => typeof f === "string" ? `<li>${fcLink(f)}</li>`   // older reports: urls only
      : `<li>${f.ok ? "✓" : `<span class="fc-fail">✗ ${esc(f.error)}</span>`} ${fcLink(f.url)}</li>`).join("")}</ul></details>` : "");
  const skip = r.worth_checking === false ? `<p class="muted">不需查核:${esc(r.skip_reason)}</p>` : "";
  const by = r.checked_by === "human-confirmed" ? "已人工確認" : "AI 草稿";
  const revs = (r.revisions || []).length ? `<details><summary>修改紀錄</summary><ul>${r.revisions.map((v) =>
    `<li>${esc(v.date)} ${esc(v.change)}${v.from ? `:${esc(v.from)} → ${esc(v.to)}` : ""}</li>`).join("")}</ul></details>` : "";
  return `<p class="fc-head">${fcBadge(r.verdict_tag, r.color)}<b>${esc(r.summary)}</b></p>`
    + `<p>${tags}</p><p class="muted">查核時間:${esc(r.checked_at)}・${by}`
    + (r.posts?.length ? `・涵蓋 ${r.posts.length} 則貼文:` + r.posts.map((p) =>
        fcLink(p.url, `@${p.author} ${p.posted_at}`)).join("、") : `・發文日 ${esc(r.posted_at)}`)
    + (r.images_checked ? `・含 ${r.images_checked} 張圖片` : r.images_checked === 0 ? "・沒有圖片" : "")
    + (r.model ? `・${esc(r.model)}${r.effort ? ` (${esc(r.effort)})` : ""}` : "")
    + `</p>`
    + speaker + skip + fcPostVerdicts(r)
    + (r.key_dates?.length ? `<h4>重要時間點</h4>${fcDates(r.key_dates)}` : "")
    + (claims ? `<h4>主張查核</h4>${claims}` : "")
    + (sources ? `<h4 class="fc-src-title">參考來源</h4>${sources}` : "") + searches + revs
    + `<p class="fc-actions"><button type="button" class="fc-btn" data-fc="run">重新查核</button>`
    + (r.checked_by === "human-confirmed" ? "" : `<button type="button" class="fc-btn" data-fc="confirm">確認無誤</button>`)
    + `</p>`;
}

function fcStore(r) {
  const entry = { report_id: r.report_id, post_ids: r.post_ids, verdict_tag: r.verdict_tag,
                  color: r.color, summary: r.summary, checked_at: r.checked_at,
                  post_verdicts: r.post_verdicts || {} };
  DATA.factchecks = { ...(DATA.factchecks || {}) };
  for (const pid of r.post_ids || []) DATA.factchecks[pid] = entry;
}
// The open modal's 查核 box, if it is for these posts (null after the modal closed or moved on).
function fcLiveBox(pidsJson) {
  const live = $("#modal").open && document.querySelector("#modal-body .fc");
  return live && live.dataset.pids === pidsJson ? live : null;
}
function fcRedrawOpen() {                            // re-render the open event's bar + title tag
  const live = $("#modal").open && OPEN_EVENT && document.querySelector("#modal-body .fc");
  if (!live) return;
  live.outerHTML = fcBar(OPEN_EVENT);
  const tags = document.querySelector("#modal-body .fc-title-tags");
  if (tags) tags.innerHTML = fcTitleTags(OPEN_EVENT);
  fcRefreshPostTags(OPEN_EVENT);
}

// 查核 the open event's posts. The request stays alive when the modal closes; whatever is on
// screen when it finishes gets updated.
async function fcRun(box) {
  const pidsJson = box.dataset.pids, pids = JSON.parse(pidsJson), ev = OPEN_EVENT;
  pids.forEach((p) => FC_LOCAL.add(p));
  fcRedrawOpen(); renderBoard(); renderRoundups();   // the card starts glowing
  let report = null, error = null;
  try {
    const res = await fetch("factcheck", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ post_ids: pids, title: ev?.title || "", summary: ev?.summary || "" }) });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
    report = body;
  } catch (err) { error = err; }
  pids.forEach((p) => FC_LOCAL.delete(p));
  if (report) fcStore(report);
  renderBoard(); renderRoundups();                   // the event's card turns green
  fcRedrawOpen();
  const live = fcLiveBox(pidsJson);
  if (live && report) fcShow(live, report);
  else if (live && error) {
    const msg = document.createElement("p");
    msg.className = "fc-error"; msg.textContent = `查核失敗:${error.message}`;
    live.querySelector(".fc-bar").after(msg);
  }
}

// After a reload, checks still running on the server: poll until they finish.
let FC_POLL = null;
function fcPoll() {
  if (FC_POLL || !FC_REMOTE.size) return;
  FC_POLL = setInterval(async () => {
    try {
      const st = await (await fetch("factcheck/state")).json();
      DATA.factchecks = st.factchecks;
      FC_REMOTE.clear(); st.running.forEach((p) => FC_LOCAL.has(p) || FC_REMOTE.add(p));
      renderBoard(); renderRoundups();
      if (!document.querySelector("#modal-body .fc-report:not([hidden])")) fcRedrawOpen();
    } catch { /* try again next tick */ }
    if (!FC_REMOTE.size) { clearInterval(FC_POLL); FC_POLL = null; }
  }, 15000);
}

function fcShow(box, r) {
  fcStore(r);
  box.dataset.rid = r.report_id;
  box.querySelector(".fc-partial")?.remove();
  const bar = box.querySelector(".fc-bar");
  bar.className = "fc-bar fc-open"; bar.dataset.fc = "open"; bar.setAttribute("role", "button"); bar.tabIndex = 0;
  bar.innerHTML = fcChecked(r, true);
  const rep = box.querySelector(".fc-report");
  rep.innerHTML = fcReport(r); rep.hidden = false;
  renderBoard(); renderRoundups();                   // the event's card turns green
  const tags = document.querySelector("#modal-body .fc-title-tags");
  if (tags && OPEN_EVENT) tags.innerHTML = fcTitleTags(OPEN_EVENT);
  if (OPEN_EVENT) fcRefreshPostTags(OPEN_EVENT);
}

async function factcheckAction(el) {
  const box = el.closest(".fc"), rid = box.dataset.rid, rep = box.querySelector(".fc-report");
  const action = el.dataset.fc, toggle = box.querySelector(".fc-toggle");
  if (box.dataset.busy) return;
  if (action === "run") return fcRun(box);
  if (action === "open" && rep.innerHTML) {          // already loaded: just show / hide it
    rep.hidden = !rep.hidden; toggle.textContent = rep.hidden ? "▸ 展開報告" : "▾ 收合報告"; return;
  }
  // the bar's toggle text shows loading when expanding; a button shows it otherwise
  const label = action === "open" ? toggle : el, text = label.textContent;
  box.dataset.busy = "1"; if (el.tagName === "BUTTON") el.disabled = true;
  label.textContent = "載入中…";
  try {
    const post = (url, body) => fetch(url, { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const req = action === "open" ? fetch(`factcheck/${encodeURIComponent(rid)}`)
      : post("factcheck/confirm", { report_id: rid });
    const res = await req, body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
    box.querySelector(".fc-error")?.remove();
    fcShow(box, body);
  } catch (err) {
    if (el.tagName === "BUTTON") el.disabled = false;
    label.textContent = text;
    const msg = document.createElement("p");
    msg.className = "fc-error"; msg.textContent = `${action === "open" ? "載入失敗" : "確認失敗"}:${err.message}`;
    box.querySelector(".fc-error")?.remove(); box.querySelector(".fc-bar").after(msg);
  } finally {
    delete box.dataset.busy;
  }
}
// Enter / Space on the focused bar toggles the report too.
document.addEventListener("keydown", (ev) => {
  const bar = ev.target.closest?.(".fc-bar[data-fc]");
  if (bar && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); factcheckAction(bar); }
});

$("#modal").addEventListener("close", () => setHash(null));       // URL back to just the timeline
window.addEventListener("hashchange", () => { if (DATA) applyHash(); });   // a pasted link

// Clicking the backdrop (anywhere outside the dialog box) closes the post preview.
$("#modal").addEventListener("click", (ev) => {
  const r = ev.currentTarget.getBoundingClientRect();
  if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) {
    ev.currentTarget.close();
  }
});
$("#layout-a").onclick = () => { store.set("tl-layout", "A"); renderBoard(); };
$("#layout-b").onclick = () => { store.set("tl-layout", "B"); renderBoard(); };
$("#only-uncertain").onchange = renderBoard;
$("#gsearch").addEventListener("submit", (ev) => { ev.preventDefault(); runSearch(); });
// Clearing the box (✕ or emptying it) ends the search right away.
$("#q").addEventListener("search", () => { if (!$("#q").value) runSearch(); });
$("#by-dept").checked = store.get("tl-by-dept", "0") === "1";
$("#by-dept").onchange = () => { store.set("tl-by-dept", $("#by-dept").checked ? "1" : "0"); renderBoard(); };
$("#toggle-roundups").onclick = () => {
  store.set("tl-roundups", store.get("tl-roundups", "open") === "closed" ? "open" : "closed");
  renderRoundups();
};

// Theme toggle (same as the review page): sun in dark mode (click → light), moon in light mode.
const SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
const MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
const isDark = () => (document.documentElement.dataset.theme
  || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
function renderTheme() {
  const dark = isDark();
  $("#theme").innerHTML = dark ? SUN : MOON;
  $("#theme").title = dark ? "切換為淺色" : "切換為深色";
}
$("#theme").onclick = () => {
  const next = isDark() ? "light" : "dark";
  document.documentElement.dataset.theme = next; store.set("tl-theme", next); renderTheme();
};
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", renderTheme);
renderTheme();

const loaded = () => document.querySelectorAll("[aria-busy]").forEach((el) => el.removeAttribute("aria-busy"));
fetch("data/events.json").then((r) => {
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}).then((d) => {
  DATA = d; loaded();
  (d.factcheck_running || []).forEach((p) => FC_REMOTE.add(p)); fcPoll();
  if (d.total_posts) $("#total").textContent = ` (${d.total_posts.toLocaleString()})`;
  if (!d.cities.length) {
    $("#tree").innerHTML = $("#roundup-list").innerHTML = "";
    $("#board").innerHTML = '<p class="empty-city">尚未建立時間軸:uv run python -m twmemokit.timeline_build</p>';
    return;
  }
  if (!applyHash()) selectView(d.cities.includes(store.get("tl-view")) ? store.get("tl-view") : d.cities[0]);
}).catch((err) => {          // replace the skeleton so a failed load doesn't look like loading
  loaded();
  $("#tree").innerHTML = $("#roundup-list").innerHTML = "";
  $("#city-title").textContent = "時間軸";
  $("#board").innerHTML = `<p class="empty-city">載入失敗(${esc(err.message)}),請重新整理</p>`;
});
