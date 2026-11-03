// 問題分類複查: one post at a time on the left, the 政治 tree on the right.
// 送出 writes the chosen categories to 手動分類.md (and Obsidian); 跳過 hides the post for good.
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const store = { get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
                set(k, v) { try { localStorage.setItem(k, v); } catch {} } };
const PROBLEM = "問題分類";
let TREE = [], POSTS = [], BUCKET = store.get("rv-bucket", ""), chosen = new Set(), busy = false;
let canUndo = 0;                       // submits/skips the server can still undo

// 「已跳過」 lists skipped posts not yet passed over again this session; the other tabs never
// show skipped posts.
const queue = () => BUCKET === "skipped"
  ? POSTS.filter((p) => p.skipped && !p.passed)
  : POSTS.filter((p) => !p.skipped && (!BUCKET || p.bucket === BUCKET));
const current = () => queue()[0];

function renderCounts() {
  const open = POSTS.filter((p) => !p.skipped);
  $("#n-all").textContent = open.length;
  for (const b of ["非政治", "內容不足"]) $(`#n-${b}`).textContent = open.filter((p) => p.bucket === b).length;
  $("#n-skipped").textContent = POSTS.filter((p) => p.skipped && !p.passed).length;
  document.querySelectorAll("[data-bucket]").forEach((el) => el.classList.toggle("on", el.dataset.bucket === BUCKET));
}

function renderPost() {
  const p = current();
  renderCounts();
  if (!p) {
    $("#post").innerHTML = `<p class="done">${BUCKET === "skipped" ? "跳過的都看完了(重新整理可再看一次)" : "這一類都看完了 🎉"}</p>`;
    return;
  }
  // A shimmering skeleton shows until the screenshot loads; a missing one is noted instead.
  const text = [p.caption, p.ocr && `【圖片文字】\n${p.ocr}`].filter(Boolean).join("\n\n");
  $("#post").innerHTML = `
    <div class="meta"><span class="bucket">${esc(p.bucket)}</span>@${esc(p.author)}・${esc(p.posted_at)}・`
    + `<a href="${esc(p.url)}" target="_blank" rel="noopener">原始貼文</a>・剩 ${queue().length} 則</div>
    <h2>${esc(p.title)}</h2><p class="summary">${esc(p.summary)}</p>
    <h3>貼文文字</h3><div class="text">${esc(text) || '<span class="muted">(沒有文字)</span>'}</div>
    <h3>截圖</h3><div class="shot loading"><img src="${esc(p.shot)}" alt="${esc(p.title)}"
      onload="this.parentNode.classList.remove('loading')"
      onerror="this.parentNode.classList.remove('loading');this.replaceWith(Object.assign(document.createElement('p'),{className:'muted',textContent:'(沒有截圖)'}))"></div>`;
  $(".scroller").scrollTop = 0;
}

// Collapsible tree; a search shows matching nodes (and their ancestors) fully expanded.
function openSet() {
  try { return new Set(JSON.parse(store.get("rv-open", "null")) || []); } catch { return new Set(); }
}

function renderTree() {
  const q = $("#q").value.trim().toLowerCase(), open = openSet();
  const hasKids = (path) => TREE.some((n) => n.path.startsWith(path + "/"));
  let show;
  if (q) {
    // search lists only choosable (leaf) categories; a parent's name still finds its children
    const hits = TREE.filter((n) => n.leaf && (n.path + " " + n.desc).toLowerCase().includes(q)).map((n) => n.path);
    show = (path) => hits.includes(path);          // matches only, labelled with full path
  } else {
    show = (path) => {
      const parts = path.split("/");
      return parts.slice(0, -1).every((_, i) => open.has(parts.slice(0, i + 1).join("/")));
    };
  }
  $("#tree").innerHTML = TREE.filter((n) => show(n.path)).map((n) => {
    const parts = n.path.split("/"), name = parts[parts.length - 1];
    const arrow = hasKids(n.path) && !q
      ? `<span class="arrow" data-toggle="${esc(n.path)}">${open.has(n.path) ? "▾" : "▸"}</span>`
      : `<span class="arrow"></span>`;
    const label = q ? n.path : name;
    const cls = "node" + (chosen.has(n.path) ? " on" : "") + (parts[0] === PROBLEM ? " problem" : "")
      + (n.leaf ? "" : " parent");
    const text = `<span>${esc(label)} <small>(${n.count})</small>`
      + (n.desc ? `<span class="desc">${esc(n.desc)}</span>` : "") + `</span>`;
    // Only leaf categories have a checkbox; clicking a parent opens/closes it instead.
    const body = n.leaf
      ? `<label><input type="checkbox" value="${esc(n.path)}"${chosen.has(n.path) ? " checked" : ""}>${text}</label>`
      : `<div class="label" data-toggle="${esc(n.path)}">${text}</div>`;
    return `<div class="${cls}" style="padding-left:${4 + (q ? 0 : (parts.length - 1) * 14)}px">${arrow}${body}</div>`;
  }).join("") || '<p class="muted">找不到分類</p>';
}

function renderChosen() {
  $("#chosen").innerHTML = chosen.size
    ? [...chosen].map((c) => `<span class="chip" data-unchoose="${esc(c)}" title="點一下取消">${esc(c)} ✕</span>`).join("")
    : "尚未選擇分類";
  $("#submit").disabled = busy || !chosen.size || !current();
  $("#skip").disabled = busy || !current();
  $("#back").disabled = busy || !canUndo;
}

function say(text, err = false) {
  $("#msg").textContent = text;
  $("#msg").classList.toggle("err", err);
}

async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
                               body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}

async function act(kind) {
  const p = current();
  if (!p || busy || (kind === "submit" && !chosen.size)) return;
  busy = true; renderChosen();
  try {
    if (kind === "submit") {
      const paths = [...chosen];
      const roundup = $("#is-roundup").checked;
      canUndo = (await post("submit", { post_id: p.post_id, paths, roundup })).can_undo;
      say(`已送出:${paths.join("、")}${roundup ? "(彙整)" : ""}`);
      pollSync();
      POSTS = POSTS.filter((x) => x.post_id !== p.post_id);
    } else {
      canUndo = (await post("skip", { post_id: p.post_id })).can_undo;
      say("已跳過");
      // stays in the list as skipped; passed over until the page is reloaded
      p.skipped = true; p.passed = true;
    }
    chosen = new Set(); $("#is-roundup").checked = false;
    renderPost(); renderTree();
  } catch (e) {
    say(`失敗:${e.message}`, true);
  } finally {
    busy = false; renderChosen();
  }
}

// 上一則: undo the newest submit/skip on the server; the post comes back first in the queue
// with its earlier categories ticked, ready to change and send again.
async function back() {
  if (busy || !canUndo) return;
  busy = true; renderChosen();
  try {
    const d = await post("undo", {});
    canUndo = d.can_undo;
    if (d.post) {
      POSTS = [d.post, ...POSTS.filter((x) => x.post_id !== d.post.post_id)];
      // show it in a tab that lists it: 已跳過 for a skipped post, else its bucket (or 全部)
      const fits = d.post.skipped ? BUCKET === "skipped"
                                  : BUCKET !== "skipped" && (!BUCKET || d.post.bucket === BUCKET);
      if (!fits) { BUCKET = d.post.skipped ? "skipped" : ""; store.set("rv-bucket", BUCKET); }
    }
    chosen = new Set(d.kind === "submit" ? d.paths.filter((p) => TREE.some((n) => n.path === p && n.leaf)) : []);
    for (const c of chosen) openPath(c);
    $("#is-roundup").checked = !!d.roundup;
    say(d.kind === "submit" ? `已回復送出(原本:${d.paths.join("、")})` : "已回復跳過");
    if (d.kind === "submit") pollSync();
    renderPost(); renderTree();
  } catch (e) {
    say(`回復失敗:${e.message}`, true);
  } finally {
    busy = false; renderChosen();
  }
}

// Open every ancestor of a path so a ticked category is visible in the tree.
function openPath(path) {
  const open = openSet(), parts = path.split("/");
  for (let i = 1; i < parts.length; i++) open.add(parts.slice(0, i).join("/"));
  store.set("rv-open", JSON.stringify([...open]));
}

// Theme toggle: sun shows in dark mode (click → light), moon in light mode (click → dark).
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
  document.documentElement.dataset.theme = next; store.set("rv-theme", next); renderTheme();
};
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", renderTheme);
renderTheme();

// Obsidian page sync status (pages are rewritten a few seconds after the last submit).
let polling = null;
function pollSync() {
  clearTimeout(polling);
  fetch("status").then((r) => r.json()).then((s) => {
    const label = { pending: `Obsidian 頁面待更新(${s.pending} 則)…`, writing: "Obsidian 頁面更新中…",
                    error: `Obsidian 頁面更新失敗:${s.error || ""}`,
                    idle: s.at ? `Obsidian 已更新 ${s.at.slice(11, 16)}` : "" }[s.state];
    const tl = { pending: "時間軸待更新…", updating: `時間軸更新中(${(s.timeline_views || []).join("、")})…`,
                 error: `時間軸更新失敗:${(s.timeline_failed || []).join("、")}`,
                 idle: s.timeline_at ? `時間軸已更新 ${s.timeline_at.slice(11, 16)}` : "" }[s.timeline];
    $("#sync").textContent = [label, tl].filter(Boolean).join("・");
    if (["pending", "writing"].includes(s.state) || ["pending", "updating"].includes(s.timeline)) {
      polling = setTimeout(pollSync, 1500);
    }
  }).catch(() => {});
}

document.addEventListener("click", (ev) => {
  const t = ev.target.closest("[data-toggle]");
  if (t) {
    const open = openSet(), path = t.dataset.toggle;
    open.has(path) ? open.delete(path) : open.add(path);
    store.set("rv-open", JSON.stringify([...open]));
    return renderTree();
  }
  const u = ev.target.closest("[data-unchoose]");
  if (u) { chosen.delete(u.dataset.unchoose); renderTree(); return renderChosen(); }
  const b = ev.target.closest("[data-bucket]");
  if (b) { BUCKET = b.dataset.bucket; store.set("rv-bucket", BUCKET); chosen = new Set(); $("#is-roundup").checked = false; renderPost(); renderTree(); renderChosen(); }
});
$("#tree").addEventListener("change", (ev) => {
  const box = ev.target;
  if (box.type !== "checkbox") return;
  box.checked ? chosen.add(box.value) : chosen.delete(box.value);
  renderTree(); renderChosen();
});
$("#q").addEventListener("input", renderTree);
$("#submit").onclick = () => act("submit");
$("#skip").onclick = () => act("skip");
$("#back").onclick = back;
// ⌘/Ctrl+Enter 送出 (works while typing in the search box).
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) { ev.preventDefault(); act("submit"); }
  if (ev.key === "Backspace" && (ev.metaKey || ev.ctrlKey)) { ev.preventDefault(); back(); }
});

fetch("data/queue.json").then((r) => {
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}).then((d) => {
  TREE = d.tree; POSTS = d.posts; canUndo = d.can_undo || 0;
  document.querySelectorAll("[aria-busy]").forEach((el) => el.removeAttribute("aria-busy"));
  renderPost(); renderTree(); renderChosen(); pollSync();
}).catch((err) => {
  $("#tree").innerHTML = "";
  $("#post").innerHTML = `<p class="done">載入失敗(${esc(err.message)}),請重新整理</p>`;
});
