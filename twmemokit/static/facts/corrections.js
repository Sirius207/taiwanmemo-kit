// every change from the facts' and reports' 修改紀錄 (twmemokit/facts_data.py CHANGE), grouped by day, then by note
(function () {
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const box = document.getElementById("chg");
  const link = (f, r) => "./#" + new URLSearchParams(r == null ? { f: f.key } : { f: f.key, r }).toString();
  function render(d) {
    const rows = new Map(), seen = new Set();
    const add = (x, f, r) => {
      const id = `${x.date}|${x.note}`, who = f.key + "|" + (r ?? "");
      if (seen.has(id + "|" + who)) return;
      seen.add(id + "|" + who);
      if (!rows.has(id)) rows.set(id, { date: x.date, note: x.note, items: [] });
      rows.get(id).items.push({ text: f.text, href: link(f, r) });
    };
    const reports = new Set();
    for (const f of d.facts) {
      (f.changes || []).forEach((x) => add(x, f));
      f.mentions.forEach((m, i) => {
        const r = m.report || {};
        if (!r.changes || !r.changes.length || reports.has(m.rkey)) return;   // one report can back several facts
        reports.add(m.rkey);
        r.changes.forEach((x) => add(x, f, i));
      });
    }
    const list = [...rows.values()].sort((a, b) => b.date.localeCompare(a.date) || b.items.length - a.items.length);
    if (!list.length) { box.innerHTML = `<p class="muted">目前沒有更正紀錄。</p>`; return; }
    const days = new Map();
    list.forEach((x) => { if (!days.has(x.date)) days.set(x.date, []); days.get(x.date).push(x); });
    const item = (it) => `<li><a href="${esc(it.href)}">${esc(it.text)}</a></li>`;
    box.innerHTML = `<p class="muted">共 ${list.reduce((n, x) => n + x.items.length, 0)} 筆。</p>` + [...days].map(([day, xs]) =>
      `<h2>${esc(day)}</h2><ul class="chglog">` + xs.map((x) => `<li><b>${esc(x.note)}</b>` +
        (x.items.length > 3 ? `<details><summary>${x.items.length} 則</summary><ul>${x.items.map(item).join("")}</ul></details>`
                            : `<ul>${x.items.map(item).join("")}</ul>`) + `</li>`).join("") + `</ul>`).join("");
    box.removeAttribute("aria-busy");
  }
  (window.FACTS_DATA ? Promise.resolve(window.FACTS_DATA) : fetch("data/facts.json").then((r) => r.json()))
    .then((d) => {             // reports are written once and referenced by id (facts_export.pack_reports)
      if (d && d.reports) for (const f of d.facts || []) for (const m of f.mentions || []) if (typeof m.report === "string") m.report = d.reports[m.report];
      return render(d);
    }).catch(() => { box.innerHTML = `<p class="muted">資料載入失敗，請重新整理再試。</p>`; });
})();
