// The book page (twmemokit/kb/build.py writes data.js with window.KB_DATA). No inline script: the page works
// under a strict Content-Security-Policy (script-src 'self').
const DATA = window.KB_DATA;
const S = DATA.sources, P = DATA.pages, BOOK = DATA.book;
const ID_RE = /〔([^〔〕\s]+)〕/g, LINK_RE = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g;
const MAINT = DATA.maint;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const href = slug => '#' + encodeURIComponent(slug);
const concepts = cat => Object.values(P).filter(p => p.kind === 'concept' && p.category === cat);

function toHtml(md){
  md = md.replace(ID_RE, (_, g) => g.split(',').filter(i => S[i]).map(i =>
    `<a class="cite" href="${S[i].url}" target="_blank" rel="noopener" data-src="${i}">${esc(S[i].label)}</a>`).join(''));
  md = md.replace(LINK_RE, (_, slug, text) => {
    slug = slug.trim(); const p = P[slug];
    if (p) return `<a class="wl" href="${href(slug)}">${esc(text || p.title)}</a>`;
    return P._wanted ? `<a class="wl missing" href="${href('_wanted')}" title="還沒寫的條目">${esc(text || slug)}</a>`
                     : esc(text || slug);
  });
  return marked.parse(md);
}

function card(slug){ const p = P[slug];
  return `<a href="${href(slug)}">${esc(p.title)}<small>${esc(p.summary)}</small></a>`; }

function siblings(p){
  if (p.kind === 'guide') return BOOK.guides;
  if (p.kind === 'generated' && p.slug.startsWith('_')) return MAINT;
  if (p.slug.startsWith('cat:')) return BOOK.categories.map(c => 'cat:' + c);
  return concepts(p.category).map(q => q.slug);
}

function render(p){
  const box = document.getElementById('content');
  let crumb;
  if (p.kind === 'concept') crumb = `<a href="${href('cat:' + p.category)}">${esc(p.category)}</a>`;
  else if (p.kind === 'guide') crumb = p.slug === 'home' ? '' : '指南';
  else crumb = p.slug.startsWith('cat:') ? '分類' : '維護';
  let html = `<div class="crumb">${crumb}</div><h1>${esc(p.title)}</h1>`;
  if (p.summary) html += `<div class="summary">${esc(p.summary)}</div>`;
  if (BOOK.cite === 'posts' && p.kind !== 'generated') html += `<div class="notice">這本引用的是貼文的說法，不是查核過的事實。數字與規定以官方資料為準。</div>`;
  const ms = [];
  if (p.meta.n) ms.push(`${p.meta.n} 則來源`);
  if (p.meta.from) ms.push(p.meta.from === p.meta.to ? p.meta.from : `${p.meta.from} – ${p.meta.to}`);
  if (p.updated) ms.push(`更新 ${p.updated}`);
  if (p.backlinks.length) ms.push(`${p.backlinks.length} 頁連到這裡`);
  if (ms.length) html += `<div class="metastrip">${ms.map(esc).join('<span>·</span>')}</div>`;
  html += toHtml(p.md);

  if (p.slug === 'home') {
    html += `<h2>分類</h2><div class="cards">` + BOOK.categories.filter(c => concepts(c).length).map(c =>
      `<a href="${href('cat:' + c)}">${esc(c)}<small>${concepts(c).length} 個條目</small></a>`).join('') + `</div>`;
  }

  let foot = '';
  const back = p.backlinks.filter(s => P[s]), rel = p.related.filter(s => P[s]);
  if (back.length) foot += `<h3>連到這頁</h3><div class="cards">${back.map(card).join('')}</div>`;
  if (rel.length) foot += `<h3>相關條目（共用來源）</h3><div class="cards">${rel.map(card).join('')}</div>`;
  const ids = p.sources.filter(i => S[i]);
  if (ids.length && p.kind !== 'generated') foot += `<h3>來源（${ids.length}）</h3><ol class="srclist">` +
    ids.map(i => `<li>${esc(S[i].date || '')} ${S[i].label !== S[i].date ? esc(S[i].label) + ' — ' : ''}${S[i].url ? `<a href="${S[i].url}" target="_blank" rel="noopener">${esc(S[i].title || i)}</a>` : esc(S[i].title || i)}</li>`).join('') + `</ol>`;
  if (foot) html += `<div class="foot">${foot}</div>`;

  const sib = siblings(p).filter(s => P[s]), k = sib.indexOf(p.slug);
  if (k >= 0 && sib.length > 1) {
    const prev = P[sib[k - 1]], next = P[sib[k + 1]];
    html += `<div class="pager">${prev ? `<a href="${href(prev.slug)}"><small>← 上一篇</small>${esc(prev.title)}</a>` : '<span></span>'}${next ? `<a class="next" href="${href(next.slug)}"><small>下一篇 →</small>${esc(next.title)}</a>` : '<span></span>'}</div>`;
  }
  box.innerHTML = html;
  box.querySelectorAll('h2').forEach((h, i) => h.id = 'sec-' + i);
  const hs = [...box.querySelectorAll('h2')];
  document.getElementById('toc').innerHTML = hs.length ? '<h4>本頁</h4>' + hs.map(h => {
    const c = h.cloneNode(true); c.querySelectorAll('.cite').forEach(x => x.remove());
    return `<a href="${href(p.slug)}::${h.id}">${esc(c.textContent.trim())}</a>`; }).join('') : '';
}

function renderNav(cur){
  const a = (slug, label, extra = '') => `<a href="${href(slug)}" class="${slug === cur.slug ? 'on' : ''}">${esc(label)}${extra}</a>`;
  let html = '<div class="sec">指南</div>' + BOOK.guides.filter(s => P[s]).map(s => a(s, P[s].title)).join('');
  html += '<div class="sec">條目</div>';
  BOOK.categories.filter(c => concepts(c).length).forEach(c => {
    const kids = concepts(c), open = cur.category === c ? ' open' : '';
    html += `<div class="grp${open}"><a href="${href('cat:' + c)}" class="cat ${cur.slug === 'cat:' + c ? 'on' : ''}"><span class="tw">▶</span>${esc(c)}<span class="n" style="margin-left:auto">${kids.length}</span></a><div class="kids">` +
      kids.map(q => a(q.slug, q.title)).join('') + '</div></div>';
  });
  html += '<div class="sec">維護</div>' + MAINT.filter(s => P[s]).map(s => {
    const m = P[s].summary.match(/^(\d+)/); return a(s, P[s].title, m ? `<span class="n">${m[1]}</span>` : '');
  }).join('');
  document.getElementById('side').innerHTML = html;
}

function route(){
  const [slug, anchor] = decodeURIComponent(location.hash.slice(1)).split('::');
  const p = P[slug] || P.home;
  renderNav(p); render(p);
  document.querySelector('.brand small').textContent = BOOK.mode === 'public' ? '知識庫' : '個人知識庫';
  const back = document.getElementById('factsLink');
  if (BOOK.facts_url && back) { back.href = BOOK.facts_url; back.hidden = false; }
  const shelf = document.getElementById('shelfLink');
  if (BOOK.shelf_url && shelf) { shelf.href = BOOK.shelf_url; shelf.hidden = false; }
  document.getElementById('side').classList.remove('open');
  document.title = (p.slug === 'home' ? '' : p.title + ' · ') + BOOK.title;
  if (anchor) document.getElementById(anchor)?.scrollIntoView(); else window.scrollTo(0, 0);
}
document.getElementById('menuBtn').onclick = () => document.getElementById('side').classList.toggle('open');
window.addEventListener('hashchange', route);

const tip = document.getElementById('tip');
document.addEventListener('mouseover', e => {
  const a = e.target.closest('[data-src]'); if (!a) return;
  const s = S[a.dataset.src];
  tip.innerHTML = `<b>${esc(s.title || a.dataset.src)}</b><span>${esc([s.label !== s.date ? s.label : '', s.date].filter(Boolean).join(' · '))}</span>`;
  const r = a.getBoundingClientRect();
  tip.style.display = 'block';
  tip.style.left = Math.max(8, Math.min(r.left, innerWidth - 340)) + 'px';
  tip.style.top = (r.bottom + 6) + 'px';
});
document.addEventListener('mouseout', e => { if (e.target.closest('[data-src]')) tip.style.display = 'none'; });

const q = document.getElementById('q'), res = document.getElementById('results');
q.addEventListener('input', () => {
  const t = q.value.trim(); if (!t) { res.style.display = 'none'; return; }
  const hits = Object.values(P).filter(p => !p.slug.startsWith('_')).map(p => {
    const plain = p.md.replace(ID_RE, '').replace(LINK_RE, (_, s, x) => x || (P[s.trim()] || {}).title || s).replace(/[#*|>`]/g, '');
    const i = plain.indexOf(t), inTitle = p.title.includes(t), inSum = p.summary.includes(t);
    if (i < 0 && !inTitle && !inSum) return null;
    const snip = inSum ? p.summary : plain.slice(Math.max(0, i - 24), i + 40).replace(/\s+/g, ' ');
    return {p, snip, score: (inTitle ? 20 : 0) + (inSum ? 5 : 0) + plain.split(t).length};
  }).filter(Boolean).sort((a, b) => b.score - a.score).slice(0, 12);
  res.innerHTML = hits.length ? hits.map(h => `<a href="${href(h.p.slug)}">${esc(h.p.title)}<small>${esc(h.snip)}</small></a>`).join('') : '<a>沒有結果</a>';
  res.style.display = 'block';
});
q.addEventListener('blur', () => setTimeout(() => res.style.display = 'none', 200));
route();
