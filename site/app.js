(() => {
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const nf = (n, d = 2) => n == null || isNaN(n) ? '–' : Number(n).toLocaleString('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (p, d = 0) => p == null ? '–' : '%' + (p * 100).toLocaleString('tr-TR', { maximumFractionDigits: d });
const sgn = (x, d = 0) => (x >= 0 ? '+' : '−') + Math.abs(x * 100).toLocaleString('tr-TR', { maximumFractionDigits: d }) + '%';
const TZ = 'Europe/Istanbul';
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- etiketler ---------- */
const LINE = x => x.replace('.', ',');
function marketName(mk) {
  let m;
  if (mk === 'MS') return 'Maç Sonucu';
  if (mk === 'CS') return 'Çifte Şans';
  if (mk === 'KG') return 'Karşılıklı Gol';
  if (mk === 'TC') return 'Tek / Çift';
  if (mk === 'TG') return 'Toplam Gol';
  if (mk === 'SKOR') return 'Skor';
  if (mk === 'IY') return 'İlk Yarı Sonucu';
  if (mk === 'IYKG') return 'İlk Yarı Karşılıklı Gol';
  if (mk === 'IYMS') return 'İlk Yarı / Maç Sonucu';
  if (mk === '2Y') return 'İkinci Yarı Sonucu';
  if (mk === 'MSKG') return 'Maç Sonucu + KG';
  if (mk === 'MSAU2.5') return 'Maç Sonucu + 2,5 A/Ü';
  if ((m = mk.match(/^AU([\d.]+)$/))) return `${LINE(m[1])} Alt / Üst`;
  if ((m = mk.match(/^IYAU([\d.]+)$/))) return `İlk Yarı ${LINE(m[1])} A/Ü`;
  if ((m = mk.match(/^EVAU([\d.]+)$/))) return `Ev Sahibi ${LINE(m[1])} A/Ü`;
  if ((m = mk.match(/^DEPAU([\d.]+)$/))) return `Deplasman ${LINE(m[1])} A/Ü`;
  if ((m = mk.match(/^HND([+-]\d+)$/))) { const h = +m[1]; return `Handikaplı MS (${h > 0 ? h + ':0' : '0:' + -h})`; }
  return mk;
}
function selName(mk, s) {
  const map = { U: 'Üst', A: 'Alt', VAR: 'Var', YOK: 'Yok', TEK: 'Tek', CIFT: 'Çift', DIGER: 'Diğer' };
  if (mk.startsWith('MSAU') || mk === 'MSKG') return s.split('/').map(x => map[x] || x).join(' & ');
  return map[s] || s;
}
function shortPick(mk, s) {
  const n = marketName(mk);
  if (mk === 'MS') return `MS ${s}`;
  if (mk === 'IYMS') return `İY/MS ${s}`;
  if (mk === 'SKOR') return `Skor ${s}`;
  if (mk === 'CS') return `ÇŞ ${s}`;
  if (mk === 'KG') return `KG ${selName(mk, s)}`;
  if (/^AU/.test(mk)) return `${LINE(mk.slice(2))} ${selName(mk, s)}`;
  return `${n} · ${selName(mk, s)}`;
}
const CATS = [
  ['Popüler', mk => ['MS', 'CS', 'AU2.5', 'KG', 'AU1.5', 'AU3.5'].includes(mk)],
  ['Gol', mk => /^(AU|TG|TC|EVAU|DEPAU|KG)/.test(mk)],
  ['Yarılar', mk => /^(IY|2Y)/.test(mk)],
  ['Handikap', mk => mk.startsWith('HND')],
  ['Skor', mk => mk === 'SKOR'],
  ['Kombine', mk => mk === 'MSKG' || mk === 'MSAU2.5'],
];
const SEL_ORDER = ['1', 'X', '2', '1X', '12', 'X2', 'A', 'U', 'VAR', 'YOK', 'TEK', 'CIFT', '0-1', '2-3', '4-5', '6+'];

/* ---------- arma ---------- */
function crest(name, size) {
  let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const hue = h % 360;
  const ini = name.replace(/[^A-Za-zÇĞİÖŞÜçğıöşü ]/g, '').split(' ').filter(Boolean).slice(0, 2).map(w => w[0]).join('').toLocaleUpperCase('tr');
  return `<span class="crest" style="background:hsl(${hue} 55% 42%)${size ? `;width:${size}px;height:${size}px` : ''}" aria-hidden="true">${esc(ini || '?')}</span>`;
}

/* ---------- durum ---------- */
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* özel mod */ } },
};
let D = null;
let byId = new Map();
let pickKey = new Set();
const S = { tab: store.get('tab', 'picks'), day: 'all', slip: store.get('slip', []), stake: store.get('stake', 100), minOdd: store.get('minOdd', 1.5) };

/* ---------- veri ---------- */
async function load(manual) {
  const btn = $('#refresh');
  btn.classList.add('spin');
  try {
    const r = await fetch('data/predictions.json?t=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) throw new Error(r.status);
    D = await r.json();
    byId = new Map(D.events.map(e => [e.id, e]));
    pickKey = new Set(D.picks.map(p => `${p.id}|${p.m}|${p.s}`));
    S.slip = S.slip.filter(x => byId.has(x.id));
    if (manual) toast('Güncellendi');
    render(true);
  } catch (e) {
    if (!D) { $('#view-picks').innerHTML = `<div class="empty"><h3>Veri alınamadı</h3><p>İnternet bağlantınızı kontrol edip yenileyin.</p></div>`; }
    toast('Veri alınamadı');
  } finally {
    btn.classList.remove('spin');
  }
}

function dayKey(iso) { return new Date(iso).toLocaleDateString('en-CA', { timeZone: TZ }); }
function dayLabel(key) {
  const today = new Date().toLocaleDateString('en-CA', { timeZone: TZ });
  const tm = new Date(Date.now() + 864e5).toLocaleDateString('en-CA', { timeZone: TZ });
  if (key === today) return 'Bugün';
  if (key === tm) return 'Yarın';
  return new Date(key + 'T12:00:00').toLocaleDateString('tr-TR', { weekday: 'long' });
}
const hhmm = iso => new Date(iso).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit', timeZone: TZ });
const ago = iso => {
  if (!iso) return '';
  const m = Math.round((Date.now() - new Date(iso)) / 6e4);
  return m < 1 ? 'az önce' : m < 60 ? `${m} dk önce` : m < 1440 ? `${Math.round(m / 60)} sa önce` : `${Math.round(m / 1440)} gün önce`;
};
const upcoming = () => D.events.filter(e => new Date(e.kickoff) > Date.now() - 110 * 6e4);
const inDay = e => S.day === 'all' || dayKey(e.kickoff) === S.day;

/* ---------- çizim ---------- */
const TITLES = { picks: 'En Olası', matches: 'Maçlar', record: 'Başarı', slip: 'Kupon' };
function render(animate) {
  if (!D) return;
  $('#title').textContent = TITLES[S.tab];
  $('#updated').textContent = D.demo ? 'Örnek veri' : `Oranlar ${ago(D.odds_fetched_at || D.generated_at)}`;
  $('#banner').innerHTML = D.demo ? `<div class="banner"><b>Örnek veri.</b> Bu ekran tasarım için üretilmiş sahte maç ve oranları gösteriyor.</div>` : '';
  $$('.tab').forEach(t => t.setAttribute('aria-current', t.dataset.tab === S.tab ? 'page' : 'false'));
  $$('.view').forEach(v => v.hidden = v.dataset.view !== (S.tab === 'slip' ? 'record' : S.tab));
  $('#days').hidden = !(S.tab === 'picks' || S.tab === 'matches');
  renderDays();
  const n = S.slip.length; $('#slipCount').hidden = !n; $('#slipCount').textContent = n;
  if (S.tab === 'picks') vPicks();
  else if (S.tab === 'matches') vMatches();
  else if (S.tab === 'record') vRecord();
  else vSlip();
  if (animate && !reduceMotion) $$('.view:not([hidden]) > *').forEach((el, i) => { el.classList.remove('enter'); void el.offsetWidth; el.style.animationDelay = ([0, 40, 75, 105, 130][i] ?? 150) + 'ms'; el.classList.add('enter'); });
}

function renderDays() {
  const ev = upcoming();
  const keys = [...new Set(ev.map(e => dayKey(e.kickoff)))].sort();
  if (S.day !== 'all' && !keys.includes(S.day)) S.day = 'all';
  const cnt = k => ev.filter(e => k === 'all' || dayKey(e.kickoff) === k).length;
  $('#days').innerHTML = ['all', ...keys].map(k => `<button class="chip" role="tab" data-day="${k}" aria-selected="${S.day === k}">${k === 'all' ? 'Tümü' : dayLabel(k)}<small class="num">${cnt(k)}</small></button>`).join('');
}

function inSlip(id, m, s) { return S.slip.some(x => x.id === id && x.m === m && x.s === s); }

/* En olası seçimler: her maçtan, en düşük oran filtresini geçen ve olasılığı en yüksek seçim */
const PICK_MARKETS = mk => mk === 'MS' || mk === 'CS' || /^AU\d/.test(mk) || mk === 'KG' || mk === 'TG' || mk === 'IY' || /^IYAU/.test(mk);
function bestPick(e) {
  let best = null;
  for (const m of e.markets) {
    if (!PICK_MARKETS(m.m)) continue;
    for (const x of m.sel) {
      if (x.o < S.minOdd) continue;
      if (!best || x.p > best.p || (x.p === best.p && x.ev > best.ev)) best = { id: e.id, m: m.m, s: x.s, o: x.o, p: x.p, ev: x.ev, margin: m.margin, model: x.pd != null };
    }
  }
  return best;
}
function vPicks() {
  const el = $('#view-picks');
  const evs = upcoming().filter(inDay).filter(e => new Date(e.kickoff) > Date.now());
  const picks = evs.map(bestPick).filter(Boolean).sort((a, b) => b.p - a.p);
  const filt = [1.3, 1.5, 1.8, 2.0].map(v => `<button class="chip" data-minodd="${v}" aria-selected="${S.minOdd === v}">Oran ≥ ${nf(v)}</button>`).join('');
  if (!picks.length) {
    el.innerHTML = `<div class="chips" style="margin:0">${filt}</div><div class="empty"><h3>Bu filtreye uyan seçim yok</h3><p>Oran filtresini düşürmeyi ya da başka bir günü seçmeyi deneyin.</p></div>`;
    return;
  }
  const top = picks.slice(0, 60);
  const avgP = top.reduce((a, p) => a + p.p, 0) / top.length;
  const avgLoss = top.reduce((a, p) => a + p.ev, 0) / top.length;
  el.innerHTML = `
    <div class="chips" style="margin:0">${filt}</div>
    <dl class="summary">
      <div class="stat"><dt>Seçim</dt><dd class="num">${top.length}</dd></div>
      <div class="stat"><dt>Ort. olasılık</dt><dd class="num">${pct(avgP)}</dd></div>
      <div class="stat"><dt>100 ₺'de ort.</dt><dd class="num" style="color:${avgLoss >= 0 ? 'var(--pos)' : 'var(--neg)'}">${avgLoss >= 0 ? '+' : '−'}${nf(Math.abs(avgLoss * 100), 1)} ₺</dd></div>
    </dl>
    <div class="group">
      <div class="group-head"><h2>Olasılığa göre sıralı</h2><span>maç başına bir seçim</span></div>
      <div class="list">${top.map(pickRow).join('')}</div>
    </div>
    <p class="note"><b>Nasıl okunur?</b> Yüzde, seçimin tutma olasılığı; iddaa'nın kâr payı ayıklanarak hesaplanır. "100 ₺'de" satırı, bu seçimi çok kez oynasaydınız 100 ₺ başına ortalama ne kadar kazanıp kaybedeceğinizi gösterir. Geriye dönük testlerde model piyasayı geçemediği için olasılıklar ağırlıklı olarak piyasadan gelir; çoğu seçimde bu değer eksidir.</p>`;
}
function pickRow(p) {
  const e = byId.get(p.id);
  const implied = 1 / p.o;
  const on = inSlip(p.id, p.m, p.s);
  const v = p.ev > 0;
  return `<div class="pick" data-open="${esc(e.id)}" role="button" tabindex="0">
    <div style="min-width:0">
      <div class="what">${esc(shortPick(p.m, p.s))}${v ? ' <span class="tag pos" style="vertical-align:2px">değer</span>' : ''}</div>
      <div class="who">${hhmm(e.kickoff)} · ${esc(e.home)} – ${esc(e.away)}</div>
    </div>
    <div class="right" style="display:flex;align-items:center;gap:12px">
      <div><div class="o num">${nf(p.o)}</div><div class="ev num" style="color:${v ? 'var(--pos)' : 'var(--ink-3)'}">${pct(p.p)}</div></div>
      <button class="add" data-add="${esc(p.id)}|${esc(p.m)}|${esc(p.s)}" aria-pressed="${on}" aria-label="Kupona ekle">${on ? '✓' : '+'}</button>
    </div>
    <div class="meter">
      <div class="track"><span class="fill" style="transform:scaleX(${p.p.toFixed(3)});background:${v ? 'var(--pos)' : 'var(--accent)'}"></span><span class="mk" style="left:calc(${(implied * 100).toFixed(1)}% - 1px)"></span></div>
      <small class="num">100 ₺'de ${p.ev >= 0 ? '+' : '−'}${nf(Math.abs(p.ev * 100), 1)} ₺${p.margin != null ? ` · marj ${pct(p.margin, 1)}` : ''}${e.mbs ? ` · MBS ${e.mbs}` : ''}</small>
    </div>
  </div>`;
}

function vMatches() {
  const ev = upcoming().filter(inDay);
  const el = $('#view-matches');
  if (!ev.length) { el.innerHTML = `<div class="empty"><h3>Bu gün için maç yok</h3></div>`; return; }
  const groups = new Map();
  for (const e of ev) { const k = e.lgName || e.league; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e); }
  el.innerHTML = [...groups].map(([lg, list]) => `
    <div class="group">
      <div class="group-head"><h2>${esc(lg)}</h2><span class="num">${list.length}</span></div>
      <div class="list">${list.map(matchRow).join('')}</div>
    </div>`).join('');
}
function matchRow(e) {
  const ms = e.markets.find(m => m.m === 'MS');
  const nValue = D.picks.filter(p => p.id === e.id).length;
  const odds = ['1', 'X', '2'].map(s => {
    const r = ms && ms.sel.find(x => x.s === s);
    if (!r) return `<div class="odd"><b>–</b></div>`;
    const v = pickKey.has(`${e.id}|MS|${s}`);
    return `<div class="odd${v ? ' value' : ''}"><b class="num">${nf(r.o)}</b><i class="num">${pct(r.p)}</i><span class="pbar" style="width:100%;transform:scaleX(${r.p.toFixed(3)})"></span></div>`;
  }).join('');
  const tags = [
    e.mbs ? `<span class="tag mbs">MBS ${e.mbs}</span>` : '',
    nValue ? `<span class="tag pos">${nValue} değer</span>` : '',
    e.status === 'piyasa' ? '<span class="tag">Yalnızca piyasa</span>' : e.status === 'uyumsuz' ? '<span class="tag warn">Model kapalı</span>' : e.status === 'az-veri' ? '<span class="tag warn">Az veri</span>' : '',
  ].join('');
  return `<button class="match" data-open="${esc(e.id)}">
    <div class="time num">${hhmm(e.kickoff)}<small>${dayLabel(dayKey(e.kickoff)).slice(0, 3)}</small></div>
    <div class="teams">
      <div class="team">${crest(e.home)}<span>${esc(e.home)}</span></div>
      <div class="team">${crest(e.away)}<span>${esc(e.away)}</span></div>
      ${tags.trim() ? `<div class="tags">${tags}</div>` : ''}
    </div>
    <div class="odds3">${odds}</div>
  </button>`;
}

/* ---------- maç sayfası ---------- */
let curEvent = null, curCat = 0;
function openMatch(id) {
  const e = byId.get(id); if (!e) return;
  curEvent = e; curCat = 0;
  $('#sheetBody').innerHTML = matchHTML(e);
  $('#sheetBody').scrollTop = 0;
  openSheet();
}
function matchHTML(e) {
  const ms = e.markets.find(m => m.m === 'MS');
  const p = ms ? Object.fromEntries(ms.sel.map(s => [s.s, s.p])) : null;
  const form = arr => `<div class="formrow">${(arr || []).map(r => `<span class="fd ${r}">${r}</span>`).join('') || '<span class="tag">Form yok</span>'}</div>`;
  const xg = e.map && e.map.xg;
  const cats = CATS.map(([n, f], i) => [n, i, e.markets.filter(m => f(m.m))]).filter(c => c[2].length);
  const statusNote = {
    piyasa: 'Bu lig ya da takımlar için geçmiş veri yok. Olasılıklar yalnızca oranlardan, kâr payı ayıklanarak hesaplandı; değer önerisi verilmez.',
    uyumsuz: 'Model ile piyasa bu maçta çok farklı düşünüyor. Bu çoğunlukla takım adı eşleşmesi hatası ya da sakatlık gibi modelin görmediği bir haber demektir. Güvenlik için model kapatıldı.',
    'az-veri': 'Takımlardan birinin bu ligde yeterli maçı yok (yeni yükselmiş olabilir). Tahminler zayıf güvenilirlikte; öneri verilmez.',
  }[e.status];
  return `
    <div class="mhead">
      <div class="side">${crest(e.home, 52)}<div class="nm">${esc(e.home)}</div>${form(e.form.home)}</div>
      <div class="mid"><b class="num">${hhmm(e.kickoff)}</b>${esc(dayLabel(dayKey(e.kickoff)))}<br>${esc(e.lgName || e.league)}${e.mbs ? `<br><span class="tag mbs" style="display:inline-block;margin-top:6px">MBS ${e.mbs}</span>` : ''}</div>
      <div class="side">${crest(e.away, 52)}<div class="nm">${esc(e.away)}</div>${form(e.form.away)}</div>
    </div>
    <h2 id="sheetTitle" hidden>${esc(e.home)} – ${esc(e.away)}</h2>
    ${p ? `<div><div class="probbar num">
        <div class="p1" style="flex:${p['1']}">${pct(p['1'])}</div><div class="px" style="flex:${p.X}">${pct(p.X)}</div><div class="p2" style="flex:${p['2']}">${pct(p['2'])}</div>
      </div><div class="legend3"><span>Ev sahibi</span><span>Beraberlik</span><span>Deplasman</span></div></div>` : ''}
    ${xg ? `<div class="xg num"><span>${nf(xg[0])} beklenen gol</span><span style="color:var(--ink-3)">model</span><span style="text-align:right">${nf(xg[1])} beklenen gol</span></div>` : ''}
    ${statusNote ? `<p class="note">${statusNote}</p>` : ''}
    <div class="mtabs"><div class="chips" id="mcats">${cats.map(([n, i, ms], k) => `<button class="chip" data-cat="${i}" aria-selected="${k === 0}">${n}</button>`).join('')}</div></div>
    <div id="mlist" class="stack" style="display:flex;flex-direction:column;gap:10px">${marketsHTML(e, cats[0] ? cats[0][1] : 0)}</div>
    <p class="note">Her seçenekte büyük rakam oran, altındaki yüzde modelin ve piyasanın harmanlanmış olasılığı. <b>Yeşil</b> kutular değer önerisi, çerçeveli kutu o pazarın en olası sonucudur.</p>`;
}
function marketsHTML(e, cat) {
  const f = CATS[cat][1];
  return e.markets.filter(m => f(m.m)).map(m => {
    if (m.m === 'SKOR') return scoreHTML(e, m);
    const sel = [...m.sel].sort((a, b) => (SEL_ORDER.indexOf(a.s) + 99) % 99 - (SEL_ORDER.indexOf(b.s) + 99) % 99 || a.s.localeCompare(b.s));
    const best = Math.max(...sel.map(x => x.p));
    const cols = sel.length === 2 ? 2 : sel.length === 4 ? 2 : sel.length > 6 ? 3 : Math.min(3, sel.length);
    return `<div class="market"><h3>${esc(marketName(m.m))}${m.margin != null ? `<small class="num">marj ${pct(m.margin, 1)}</small>` : ''}</h3>
      <div class="sels" style="--cols:${cols}">${sel.map(x => selHTML(e, m.m, x, x.p === best)).join('')}</div></div>`;
  }).join('') || '<p class="note">Bu kategoride bültende seçenek yok.</p>';
}
function selHTML(e, mk, x, top) {
  const v = pickKey.has(`${e.id}|${mk}|${x.s}`);
  const on = inSlip(e.id, mk, x.s);
  const sub = x.pd != null ? `${pct(x.p)} · piyasa ${pct(x.pm)}` : pct(x.p);
  return `<button class="sel${v ? ' value' : ''}${top ? ' top' : ''}" data-add="${esc(e.id)}|${esc(mk)}|${esc(x.s)}" aria-pressed="${on}" ${v ? `data-ev="${sgn(x.ev)}"` : ''}>
    <span class="l">${esc(selName(mk, x.s))}</span><span class="o num">${nf(x.o)}</span><span class="p num">${sub}</span></button>`;
}
function scoreHTML(e, m) {
  const g = {}; let max = 0;
  for (const x of m.sel) { g[x.s] = x; max = Math.max(max, x.p); }
  const acc = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
  let h = `<div class="heat num"><div class="ax"></div>${[0, 1, 2, 3, 4, 5].map(j => `<div class="ax">${j}</div>`).join('')}`;
  for (let i = 0; i <= 5; i++) {
    h += `<div class="ax">${i}</div>`;
    for (let j = 0; j <= 5; j++) {
      const x = g[`${i}-${j}`];
      const a = x ? Math.round(x.p / max * 85) : 0;
      h += x ? `<div class="c" style="background:color-mix(in srgb, ${acc} ${a}%, var(--raised))" title="${i}-${j}: ${nf(x.o)}">${(x.p * 100).toLocaleString('tr-TR', { maximumFractionDigits: x.p < .1 ? 1 : 0 })}</div>` : `<div></div>`;
    }
  }
  h += '</div>';
  const top = [...m.sel].filter(x => x.s !== 'DIGER').sort((a, b) => b.p - a.p).slice(0, 6);
  return `<div class="market"><h3>Skor olasılıkları<small>satır ev, sütun deplasman (%)</small></h3>${h}</div>
    <div class="market"><h3>En olası skorlar${m.margin != null ? `<small class="num">marj ${pct(m.margin, 1)}</small>` : ''}</h3><div class="sels" style="--cols:3">${top.map((x, k) => selHTML(e, 'SKOR', x, k === 0)).join('')}</div></div>`;
}

/* ---------- kupon ---------- */
function toggleSlip(id, m, s) {
  const i = S.slip.findIndex(x => x.id === id && x.m === m && x.s === s);
  if (i >= 0) { S.slip.splice(i, 1); toast('Kupondan çıkarıldı'); }
  else {
    const j = S.slip.findIndex(x => x.id === id);
    if (j >= 0) { S.slip.splice(j, 1); toast('Aynı maçtan tek seçim olabilir; değiştirildi'); } else toast('Kupona eklendi');
    S.slip.push({ id, m, s });
  }
  store.set('slip', S.slip);
  const n = S.slip.length; $('#slipCount').hidden = !n; $('#slipCount').textContent = n;
}
function slipItems() {
  return S.slip.map(x => {
    const e = byId.get(x.id); const mk = e && e.markets.find(m => m.m === x.m); const r = mk && mk.sel.find(y => y.s === x.s);
    return e && r ? { ...x, e, r } : null;
  }).filter(Boolean);
}
function slipHint() { return S.slip.length ? '' : ''; }
function vSlip() {
  const el = $('#view-record');
  const it = slipItems();
  if (!it.length) { el.innerHTML = `<div class="empty"><h3>Kupon boş</h3><p>Öneriler ya da maç sayfasından bir seçeneğe dokunarak kupona ekleyin.</p></div>`; return; }
  const odd = it.reduce((a, x) => a * x.r.o, 1);
  const p = it.reduce((a, x) => a * x.r.p, 1);
  const ev = p * odd - 1;
  const mbsNeed = Math.max(...it.map(x => x.e.mbs || 1));
  const mbsOk = it.length >= mbsNeed;
  el.innerHTML = `
    <div class="list">${it.map(x => `<div class="slip-row">
      <div style="min-width:0"><div style="font-weight:650">${esc(shortPick(x.m, x.s))}</div><div class="who" style="font-size:13px;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(x.e.home)} – ${esc(x.e.away)} · ${hhmm(x.e.kickoff)}${x.e.mbs ? ` · MBS ${x.e.mbs}` : ''}</div></div>
      <div style="text-align:right"><div class="num" style="font-weight:700">${nf(x.r.o)}</div><div class="num" style="font-size:12px;color:var(--ink-3)">${pct(x.r.p)}</div></div>
      <button class="x" data-del="${esc(x.id)}|${esc(x.m)}|${esc(x.s)}" aria-label="Çıkar">×</button></div>`).join('')}</div>
    ${mbsOk ? '' : `<p class="banner" style="margin:0"><b>MBS yetersiz.</b> Bu kupondaki bir maç en az ${mbsNeed} maçlık kupon istiyor; ${mbsNeed - it.length} maç daha ekleyin.</p>`}
    <dl class="slip-total">
      <div class="stat"><dt>Toplam oran</dt><dd class="num">${nf(odd)}</dd></div>
      <div class="stat"><dt>Tutma olasılığı</dt><dd class="num">${pct(p, p < .1 ? 1 : 0)}</dd></div>
      <div class="stat"><dt>Beklenen değer</dt><dd class="num" style="color:${ev >= 0 ? 'var(--pos)' : 'var(--neg)'}">${sgn(ev, 1)}</dd></div>
    </dl>
    <div class="stake"><label for="stake">Yatırılacak tutar (₺)</label><input id="stake" type="number" inputmode="decimal" min="0" value="${S.stake}"></div>
    <div class="stake"><label>Olası kazanç</label><b class="num" id="win" style="font-size:20px">${nf(S.stake * odd)} ₺</b></div>
    <p class="note">Olasılık, seçimlerin birbirinden bağımsız olduğu varsayımıyla hesaplanır. Maç sayısı arttıkça tutma olasılığı hızla düşer ve kâr payları çarpılarak birikir; tekli ve kısa kuponlar uzun vadede daha az kaybettirir.</p>`;
  $('#stake').addEventListener('input', ev2 => { S.stake = Math.max(0, +ev2.target.value || 0); store.set('stake', S.stake); $('#win').textContent = nf(S.stake * odd) + ' ₺'; });
}

/* ---------- başarı ---------- */
function vRecord() {
  const el = $('#view-record');
  const bt = D.backtest || {};
  if (!bt.MS) {
    el.innerHTML = `<div class="empty"><h3>Henüz test sonucu yok</h3><p>Model her hafta geçmiş sezonlar üzerinde, geleceği görmeden sınanır. İlk test tamamlanınca sonuçlar burada görünecek.</p></div>`;
    return;
  }
  const row = (name, v, best) => `<div class="hrow num" style="grid-template-columns:1fr 70px"><span>${name}</span><b style="color:${v === best ? 'var(--pos)' : 'var(--ink)'}">${v == null ? '–' : v.toFixed(4)}</b></div>`;
  const sec = (title, s) => {
    const L = s.logloss || {};
    const best = Math.min(...Object.values(L).filter(x => x != null));
    const sh = s.sharp && s.sharp['0.0'];
    return `<div class="chart">
      <h3>${title}</h3>
      <p>Hiç görülmemiş ${Number(s.n_test).toLocaleString('tr-TR')} maçta log kaybı (düşük olan daha isabetli).</p>
      <div class="rows">
        ${row('Piyasa (bahis sitesinin oranı)', L.piyasa, best)}
        ${row('Model', L.model, best)}
        ${row('Yalnızca gol modeli', L.gol_modeli, best)}
        ${row('Model + piyasa harmanı', L.harman, best)}
      </div>
      <p style="margin:12px 0 0">${s.beats ? '<b style="color:var(--pos)">Model piyasadan daha isabetli.</b>' : `<b>Model piyasayı geçemedi.</b> Bu yüzden olasılıklarda modelin payı %${Math.round((s.w || 0) * 100)}.`}${sh ? ` İddaa marjıyla, oranın piyasa ortalamasının üstünde kaldığı yalnızca <b>${sh.bets}</b> durum bulundu.` : ''}</p>
    </div>`;
  };
  el.innerHTML = `
    <p class="note"><b>Özet.</b> Model; Dixon-Coles gol modeli, geçmiş kapanış oranlarından çıkarılan takım güçleri ve bunların piyasayla harmanı olarak dört farklı yolla sınandı. Hiçbiri, maç öncesi oranlardan daha isabetli tahmin yapamadı. İddaa'nın kâr payı yüksek olduğu için oranları gerçek olasılığın üstüne pratikte hiç çıkmıyor; bu yüzden uygulama kazanç vaat etmez, en olası seçimleri ve beklenen kaybı gösterir.</p>
    ${sec('Maç Sonucu (1X2)', bt.MS)}
    ${bt['AU2.5'] ? sec('2,5 Alt / Üst', bt['AU2.5']) : ''}
    <p class="note">Test her pazartesi yeniden çalışır. Model bir gün piyasayı geçerse ağırlığı kendiliğinden artar ve bu ekran bunu gösterir.</p>`;
}

/* ---------- sheet: aç/kapat + sürükleyerek kapatma ---------- */
const sheet = $('#sheet'), scrim = $('#scrim'), appEl = $('#app'), body = $('#sheetBody');
let lastFocus = null;
function openSheet() {
  lastFocus = document.activeElement;
  sheet.hidden = scrim.hidden = false;
  sheet.style.transform = '';
  requestAnimationFrame(() => requestAnimationFrame(() => { sheet.classList.add('open'); scrim.classList.add('open'); appEl.classList.add('pushed'); }));
  history.pushState({ sheet: 1 }, '');
}
function closeSheet(fromPop) {
  if (sheet.hidden) return;
  sheet.classList.remove('open', 'dragging'); scrim.classList.remove('open'); appEl.classList.remove('pushed');
  sheet.style.transform = ''; scrim.style.opacity = '';
  setTimeout(() => { if (!sheet.classList.contains('open')) { sheet.hidden = scrim.hidden = true; } }, 470);
  if (!fromPop && history.state && history.state.sheet) history.back();
  if (lastFocus) lastFocus.focus({ preventScroll: true });
  if (S.tab === 'picks' || S.tab === 'slip') render(false);
  else $$('#view-matches .match').length && render(false);
}
addEventListener('popstate', () => closeSheet(true));
scrim.addEventListener('click', () => closeSheet());
addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });

(function dragToDismiss() {
  let y0 = 0, t0 = 0, dy = 0, dragging = false, tracking = false, hist = [];
  const rubber = (o, dim, c = 0.55) => (o * dim * c) / (dim + c * Math.abs(o));
  const start = (y, fromGrabber) => { tracking = true; dragging = false; y0 = y; t0 = performance.now(); dy = 0; hist = [{ y, t: t0 }]; tracking = fromGrabber || body.scrollTop <= 0; };
  const move = (y, ev) => {
    if (!tracking) return;
    const d = y - y0;
    if (!dragging) { if (d > 8) { dragging = true; sheet.classList.add('dragging'); y0 = y; } else if (d < -8) { tracking = false; return; } else return; }
    dy = y - y0;
    const tY = dy >= 0 ? dy : rubber(dy, sheet.offsetHeight);
    sheet.style.transform = `translateY(${tY}px)`;
    scrim.style.opacity = String(Math.max(0, 1 - dy / sheet.offsetHeight));
    hist.push({ y, t: performance.now() }); if (hist.length > 5) hist.shift();
    if (ev && ev.cancelable) ev.preventDefault();
  };
  const end = () => {
    if (!tracking) return; tracking = false;
    if (!dragging) return;
    dragging = false; sheet.classList.remove('dragging');
    const a = hist[0], b = hist[hist.length - 1];
    const v = (b.y - a.y) / Math.max(1, b.t - a.t); // px/ms
    if (dy > sheet.offsetHeight * 0.25 || v > 0.11) closeSheet();
    else { sheet.style.transform = ''; scrim.style.opacity = ''; }
  };
  sheet.addEventListener('touchstart', e => start(e.touches[0].clientY, !!e.target.closest('.grabber')), { passive: true });
  sheet.addEventListener('touchmove', e => move(e.touches[0].clientY, e), { passive: false });
  sheet.addEventListener('touchend', end); sheet.addEventListener('touchcancel', end);
  const g = $('#grabber');
  g.addEventListener('pointerdown', e => { if (e.pointerType === 'touch') return; g.setPointerCapture(e.pointerId); start(e.clientY, true); });
  g.addEventListener('pointermove', e => { if (e.pointerType !== 'touch') move(e.clientY, e); });
  g.addEventListener('pointerup', e => { if (e.pointerType !== 'touch') end(); });
})();

/* ---------- aşağı çekip yenile ---------- */
(function pullToRefresh() {
  const sc = $('#scroller'), ptr = $('#ptr');
  let y0 = null, d = 0, busy = false;
  const rubber = o => (o * 400 * 0.55) / (400 + 0.55 * o);
  sc.addEventListener('touchstart', e => { if (sc.scrollTop <= 0 && !busy) y0 = e.touches[0].clientY; }, { passive: true });
  sc.addEventListener('touchmove', e => {
    if (y0 == null) return;
    d = e.touches[0].clientY - y0;
    if (d <= 0) { ptr.style.opacity = '0'; return; }
    const r = rubber(d);
    ptr.style.transition = 'none';
    ptr.style.opacity = String(Math.min(1, r / 60));
    ptr.style.transform = `translateY(${Math.min(r, 70) - 10}px) scale(${0.9 + Math.min(r, 70) / 700})`;
  }, { passive: true });
  sc.addEventListener('touchend', async () => {
    if (y0 == null) return; y0 = null;
    ptr.style.transition = 'transform 300ms var(--ease-out), opacity 200ms ease';
    if (rubber(d) > 64 && !busy) {
      busy = true; ptr.classList.add('go'); ptr.style.transform = 'translateY(40px)';
      await load(true);
      busy = false; ptr.classList.remove('go');
    }
    ptr.style.opacity = '0'; ptr.style.transform = ''; d = 0;
  });
  sc.addEventListener('scroll', () => { $('#topbar').style.setProperty('--edge', sc.scrollTop > 4 ? '1' : '0'); }, { passive: true });
})();

/* ---------- toast ---------- */
let toastT;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg; t.hidden = false; t.classList.remove('show'); t.classList.add('hide');
  requestAnimationFrame(() => requestAnimationFrame(() => { t.classList.remove('hide'); t.classList.add('show'); }));
  clearTimeout(toastT);
  toastT = setTimeout(() => { t.classList.remove('show'); t.classList.add('hide'); setTimeout(() => { t.hidden = true; }, 400); }, 1800);
}

/* ---------- olaylar ---------- */
document.addEventListener('click', e => {
  const add = e.target.closest('[data-add]');
  if (add) {
    e.stopPropagation();
    const [id, m, s] = add.dataset.add.split('|');
    toggleSlip(id, m, s);
    const on = inSlip(id, m, s);
    add.setAttribute('aria-pressed', on);
    if (add.classList.contains('add')) add.textContent = on ? '✓' : '+';
    if (!sheet.hidden) $$('#sheetBody [data-add]').forEach(b => { const [i2, m2, s2] = b.dataset.add.split('|'); b.setAttribute('aria-pressed', inSlip(i2, m2, s2)); });
    return;
  }
  const del = e.target.closest('[data-del]');
  if (del) { const [id, m, s] = del.dataset.del.split('|'); toggleSlip(id, m, s); render(false); return; }
  const open = e.target.closest('[data-open]');
  if (open) { openMatch(open.dataset.open); return; }
  const tab = e.target.closest('[data-tab]');
  if (tab) { S.tab = tab.dataset.tab; store.set('tab', S.tab); $('#scroller').scrollTop = 0; render(true); return; }
  const mo = e.target.closest('[data-minodd]');
  if (mo) { S.minOdd = +mo.dataset.minodd; store.set('minOdd', S.minOdd); render(false); return; }
  const day = e.target.closest('[data-day]');
  if (day) { S.day = day.dataset.day; render(true); return; }
  const cat = e.target.closest('[data-cat]');
  if (cat && curEvent) {
    curCat = +cat.dataset.cat;
    $$('#mcats .chip').forEach(c => c.setAttribute('aria-selected', c === cat));
    $('#mlist').innerHTML = marketsHTML(curEvent, curCat);
  }
});
document.addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.pick[data-open]')) { e.preventDefault(); openMatch(e.target.dataset.open); }
});
$('#refresh').addEventListener('click', () => load(true));
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && D && Date.now() - new Date(D.generated_at) > 15 * 6e4) load(false); });

if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
load(false);
})();
