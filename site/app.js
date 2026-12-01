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
const S = { tab: store.get('tab', 'picks'), day: 'all', slip: store.get('slip', []).filter(x => x && x.o), stake: store.get('stake', 100),
  minOdd: store.get('minOdd', 1.5), pcat: store.get('pcat', 'all'), leagues: new Set(store.get('leagues', [])),
  b: Object.assign({ type: 'kgkg', n: 3, scope: 'leagues' }, store.get('builder', {})), proposal: null,
  readyCount: store.get('readyCount', 3), ready: null };
if (!['kgkg', 'g6', 'mix'].includes(S.b.type)) S.b.type = 'kgkg';  // eski kayıtlı tür
const detailCache = new Map();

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
    S.ready = null;
    detailCache.clear();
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
const lgOf = e => e.lgName || e.league || 'Diğer';
// Türkçe karakter ve büyük/küçük harf farkını yok sayan arama metni ("Türkiye" = "turkiye")
const TR_FOLD = { 'ç': 'c', 'ğ': 'g', 'ı': 'i', 'ö': 'o', 'ş': 's', 'ü': 'u', 'â': 'a', 'î': 'i', 'û': 'u' };
const fold = t => String(t).toLocaleLowerCase('tr').split('').map(c => TR_FOLD[c] || c).join('');
const inLeague = e => !S.leagues.size || S.leagues.has(e.league);
const visible = () => upcoming().filter(inDay).filter(inLeague);

/* ---------- çizim ---------- */
const TITLES = { picks: 'En Olası', matches: 'Maçlar', uefa: 'Avrupa', record: 'Başarı', slip: 'Kupon' };
function render(animate) {
  if (!D) return;
  $('#title').textContent = TITLES[S.tab];
  $('#updated').textContent = D.demo ? 'Örnek veri' : `Oranlar ${ago(D.odds_fetched_at || D.generated_at)}`;
  $('#banner').innerHTML = D.demo ? `<div class="banner"><b>Örnek veri.</b> Bu ekran tasarım için üretilmiş sahte maç ve oranları gösteriyor.</div>` : '';
  $$('.tab').forEach(t => t.setAttribute('aria-current', t.dataset.tab === S.tab ? 'page' : 'false'));
  $$('.view').forEach(v => v.hidden = v.dataset.view !== S.tab);
  $('#days').hidden = !(S.tab === 'picks' || S.tab === 'matches' || S.tab === 'uefa');
  $('#lgCount').hidden = !S.leagues.size; $('#lgCount').textContent = S.leagues.size;
  renderDays();
  const n = S.slip.length; $('#slipCount').hidden = !n; $('#slipCount').textContent = n;
  if (S.tab === 'picks') vPicks();
  else if (S.tab === 'matches') vMatches();
  else if (S.tab === 'uefa') vUefa();
  else if (S.tab === 'record') vRecord();
  else vSlip();
  if (animate && !reduceMotion) $$('.view:not([hidden]) > *').forEach((el, i) => { el.classList.remove('enter'); void el.offsetWidth; el.style.animationDelay = ([0, 40, 75, 105, 130][i] ?? 150) + 'ms'; el.classList.add('enter'); });
}

function renderDays() {
  const ev = S.tab === 'uefa' ? upcoming().filter(e => e.uefa) : upcoming().filter(inLeague);
  const keys = [...new Set(ev.map(e => dayKey(e.kickoff)))].sort();
  if (S.day !== 'all' && !keys.includes(S.day)) S.day = 'all';
  const cnt = k => ev.filter(e => k === 'all' || dayKey(e.kickoff) === k).length;
  $('#days').innerHTML = ['all', ...keys].map(k => `<button class="chip" role="tab" data-day="${k}" aria-selected="${S.day === k}">${k === 'all' ? 'Tümü' : dayLabel(k)}<small class="num">${cnt(k)}</small></button>`).join('');
}

function inSlip(id, m, s) { return S.slip.some(x => x.id === id && x.m === m && x.s === s); }
const addAttr = (e, m, s, o, p) => `data-add="${esc(encodeURIComponent(JSON.stringify({ id: e.id, m, s, o, p, mbs: e.mbs || 1 })))}"`;

/* En olası seçimler: her maçtan, en düşük oran filtresini geçen ve olasılığı en yüksek seçim */
// Özet pazar anahtarı → pazar türü (maç detayı yüklenmemiş maçlar için yedek)
const SUMMARY_CAT = mk => mk === 'MS' || mk === 'CS' ? 'MS' : /^(AU\d|KG$|TG$)/.test(mk) ? 'Gol' : /^(IY$|IYAU)/.test(mk) ? 'Yarılar' : null;
const PCATS = [['all', 'Tümü'], ['MS', 'MS'], ['Gol', 'Gol'], ['Yarılar', 'Yarılar'], ['Kombine', 'Kombine'], ['Handikap', 'Handikap'], ['Skor', 'Skor'], ['İY Skor', 'İY Skor'], ['Korner', 'Korner']];
function bestPick(e) {
  let best = null;
  const better = (p, ev) => !best || p > best.p || (p === best.p && ev > best.ev);
  if (e.top && e.top.length) {
    // maç detayındaki tüm pazarlardan
    for (const x of e.top) {
      if (x.o < S.minOdd || (S.pcat !== 'all' && x.c !== S.pcat)) continue;
      if (better(x.p, x.ev)) best = { id: e.id, m: x.m, s: x.l, o: x.o, p: x.p, ev: x.ev, margin: x.mg, raw: true };
    }
    return best;
  }
  for (const m of e.markets) {
    const c = SUMMARY_CAT(m.m);
    if (!c || (S.pcat !== 'all' && c !== S.pcat)) continue;
    for (const x of m.sel) {
      if (x.o < S.minOdd) continue;
      if (better(x.p, x.ev)) best = { id: e.id, m: m.m, s: x.s, o: x.o, p: x.p, ev: x.ev, margin: m.margin };
    }
  }
  return best;
}
function vPicks() {
  const el = $('#view-picks');
  const evs = visible().filter(e => new Date(e.kickoff) > Date.now());
  const picks = evs.map(bestPick).filter(Boolean).sort((a, b) => b.p - a.p);
  const filt = [1.3, 1.5, 1.8, 2.0].map(v => `<button class="chip" data-minodd="${v}" aria-selected="${S.minOdd === v}">Oran ≥ ${nf(v)}</button>`).join('')
    + `</div><div class="chips" style="margin:8px 0 0">` + PCATS.map(([k, l]) => `<button class="chip" data-pcat="${k}" aria-selected="${S.pcat === k}">${l}</button>`).join('');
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
      <div class="group-head"><h2>Olasılığa göre sıralı</h2><span>${S.pcat === 'all' ? 'tüm pazarlar' : esc(S.pcat)} · maç başına bir seçim</span></div>
      <div class="list">${top.map(pickRow).join('')}</div>
    </div>
    <p class="note"><b>Nasıl okunur?</b> Yüzde, seçimin tutma olasılığı; iddaa'nın kâr payı ayıklanarak hesaplanır. "100 ₺'de" satırı, bu seçimi çok kez oynasaydınız 100 ₺ başına ortalama ne kadar kazanıp kaybedeceğinizi gösterir. Geriye dönük testlerde model piyasayı geçemediği için olasılıklar ağırlıklı olarak piyasadan gelir; çoğu seçimde bu değer eksidir.</p>`;
}
function pickRow(p) {
  const e = byId.get(p.id);
  const implied = 1 / p.o;
  const mN = p.raw ? p.m : marketName(p.m), sN = p.raw ? p.s : selName(p.m, p.s);
  const on = inSlip(p.id, mN, sN);
  const v = p.ev > 0;
  const showMkt = mN && mN !== sN;  // pazar adı her zaman ("Üst" tek başına hangi çizgi olduğunu söylemez)
  return `<div class="pick" data-open="${esc(e.id)}" role="button" tabindex="0">
    <div style="min-width:0">
      <div class="what">${esc(sN)}${v ? ' <span class="tag pos" style="vertical-align:2px">değer</span>' : ''}</div>
      ${showMkt ? `<div class="si-mkt">${esc(mN)}</div>` : ''}
      <div class="who">${hhmm(e.kickoff)} · ${esc(e.home)} – ${esc(e.away)}</div>
    </div>
    <div class="right" style="display:flex;align-items:center;gap:12px">
      <div><div class="o num">${nf(p.o)}</div><div class="ev num" style="color:${v ? 'var(--pos)' : 'var(--ink-3)'}">${pct(p.p)}</div></div>
      <button class="add" ${addAttr(e, mN, sN, p.o, p.p)} aria-pressed="${on}" aria-label="Kupona ekle">${on ? '✓' : '+'}</button>
    </div>
    <div class="meter">
      <div class="track"><span class="fill" style="transform:scaleX(${p.p.toFixed(3)});background:${v ? 'var(--pos)' : 'var(--accent)'}"></span><span class="mk" style="left:calc(${(implied * 100).toFixed(1)}% - 1px)"></span></div>
      <small class="num">100 ₺'de ${p.ev >= 0 ? '+' : '−'}${nf(Math.abs(p.ev * 100), 1)} ₺${p.margin != null ? ` · marj ${pct(p.margin, 1)}` : ''}${e.mbs ? ` · MBS ${e.mbs}` : ''}</small>
    </div>
  </div>`;
}

function vMatches() {
  const ev = visible();
  const el = $('#view-matches');
  if (!ev.length) { el.innerHTML = `<div class="empty"><h3>Bu gün için maç yok</h3></div>`; return; }
  const groups = new Map();
  for (const e of ev) { const k = lgOf(e); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e); }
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
    e.tv ? `<span class="tag">${esc(e.tv)}</span>` : '',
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
/* curDetail aşağıda tanımlı */
function openMatch(id) {
  const e = byId.get(id); if (!e) return;
  curEvent = e; curCat = 0;
  $('#sheetBody').innerHTML = matchHTML(e);
  $('#sheetBody').scrollTop = 0;
  openSheet();
  if (e.detail) loadDetail(e);
}
async function loadDetail(e) {
  try {
    let d = detailCache.get(e.id);
    if (!d) {
      const r = await fetch(`data/e/${e.id}.json?t=${Date.parse(D.generated_at) || 0}`);
      if (!r.ok) throw new Error(r.status);
      d = await r.json(); detailCache.set(e.id, d);
    }
    if (curEvent !== e) return;
    curDetail = d;
    const cats = DCATS.filter(c => d.markets.some(m => c === 'Popüler' ? m.pop : m.cat === c));
    curCat = cats[0];
    const n = d.markets.reduce((a, m) => a + m.sel.length, 0);
    $('#mcats').innerHTML = cats.map((c, k) => `<button class="chip" data-dcat="${esc(c)}" aria-selected="${k === 0}">${esc(c)}</button>`).join('');
    $('#mlist').innerHTML = detailHTML(e, curCat);
    $('#mcount').textContent = `${d.markets.length} pazar · ${n} seçenek`;
  } catch (err) { /* özet pazarlar ekranda kalır */ }
}
const DCATS = ['Popüler', 'Gol', 'Yarılar', 'Kombine', 'Handikap', 'Skor', 'Korner', 'Oyuncu', 'Diğer'];
let curDetail = null;
function detailHTML(e, cat) {
  const list = curDetail.markets.filter(m => cat === 'Popüler' ? m.pop : m.cat === cat);
  return list.map(m => {
    if (m.mrst === 86 && m.sel.length > 12) return detailScoreHTML(e, m);
    const valid = m.sel.filter(x => x.p != null);
    const best = valid.length ? Math.max(...valid.map(x => x.p)) : null;
    const long = m.sel.some(x => x.l.length > 14);
    const cols = long ? (m.sel.length > 1 ? 2 : 1) : m.sel.length === 2 || m.sel.length === 4 ? 2 : 3;
    return `<div class="market"><h3>${esc(m.name)}${m.margin != null ? `<small class="num">marj ${pct(m.margin, 1)}</small>` : '<small>olasılık yok</small>'}</h3>
      <div class="sels" style="--cols:${cols}">${m.sel.map(x => dSelHTML(e, m, x, x.p != null && x.p === best)).join('')}</div></div>`;
  }).join('') || '<p class="note">Bu kategoride seçenek yok.</p>';
}
function dSelHTML(e, m, x, top) {
  const on = inSlip(e.id, m.name, x.l);
  const v = x.ev != null && x.ev > 0;
  const sub = x.p == null ? 'oran ' + pct(1 / x.o) : x.pd != null ? `${pct(x.p)} · model ${pct(x.pd)}` : pct(x.p);
  return `<button class="sel${v ? ' value' : ''}${top ? ' top' : ''}" ${addAttr(e, m.name, x.l, x.o, x.p)} aria-pressed="${on}" ${v ? `data-ev="${sgn(x.ev)}"` : ''}>
    <span class="l${x.l.length > 14 ? ' full' : ''}">${esc(x.l)}</span><span class="o num">${nf(x.o)}</span><span class="p num">${sub}</span></button>`;
}
function detailScoreHTML(e, m) {
  const g = {}; let max = 0;
  for (const x of m.sel) { const k = x.l.replace(':', '-'); g[k] = x; if (x.p) max = Math.max(max, x.p); }
  const acc = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
  let h = `<div class="heat num"><div class="ax"></div>${[0, 1, 2, 3, 4, 5].map(j => `<div class="ax">${j}</div>`).join('')}`;
  for (let i = 0; i <= 5; i++) {
    h += `<div class="ax">${i}</div>`;
    for (let j = 0; j <= 5; j++) {
      const x = g[`${i}-${j}`];
      h += x && x.p ? `<div class="c" style="background:color-mix(in srgb, ${acc} ${Math.round(x.p / max * 85)}%, var(--raised))">${(x.p * 100).toLocaleString('tr-TR', { maximumFractionDigits: x.p < .1 ? 1 : 0 })}</div>` : `<div></div>`;
    }
  }
  h += '</div>';
  const top = m.sel.filter(x => x.p != null).sort((a, b) => b.p - a.p).slice(0, 9);
  return `<div class="market"><h3>Skor olasılıkları<small>satır ev, sütun deplasman (%)</small></h3>${h}</div>
    <div class="market"><h3>${esc(m.name)}${m.margin != null ? `<small class="num">marj ${pct(m.margin, 1)}</small>` : ''}</h3><div class="sels" style="--cols:3">${top.map((x, k) => dSelHTML(e, m, x, k === 0)).join('')}</div></div>`;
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
    ${e.detail ? '<p class="eyebrow" id="mcount" style="margin:0">Tüm seçenekler yükleniyor…</p>' : '<p class="eyebrow" id="mcount" style="margin:0">Bu maç için şimdilik özet seçenekler var</p>'}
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
  const mN = marketName(mk), sN = selName(mk, x.s);
  const on = inSlip(e.id, mN, sN);
  const sub = x.pd != null ? `${pct(x.p)} · piyasa ${pct(x.pm)}` : pct(x.p);
  return `<button class="sel${v ? ' value' : ''}${top ? ' top' : ''}" ${addAttr(e, mN, sN, x.o, x.p)} aria-pressed="${on}" ${v ? `data-ev="${sgn(x.ev)}"` : ''}>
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
function toggleSlip(it) {
  const i = S.slip.findIndex(x => x.id === it.id && x.m === it.m && x.s === it.s);
  if (i >= 0) { S.slip.splice(i, 1); toast('Kupondan çıkarıldı'); }
  else {
    const j = S.slip.findIndex(x => x.id === it.id);
    if (j >= 0) { S.slip.splice(j, 1); toast('Aynı maçtan tek seçim olabilir; değiştirildi'); } else toast('Kupona eklendi');
    S.slip.push(it);
  }
  saveSlip();
}
function saveSlip() {
  store.set('slip', S.slip);
  const n = S.slip.length; $('#slipCount').hidden = !n; $('#slipCount').textContent = n;
}
function slipItems() { return S.slip.map(x => ({ ...x, e: byId.get(x.id) })).filter(x => x.e); }
// Kupon satırı: seçim büyük, pazar adı altında, maç bilgisi en altta; hiçbir şey kesilmez
const slipLabel = x => x.s;
function slipInfo(x, e) {
  const same = x.m && x.s && (x.m.toLocaleLowerCase('tr').includes(x.s.toLocaleLowerCase('tr')) || x.s.length > 18);
  return `<div class="si">
    <div class="si-sel">${esc(x.s)}</div>
    ${x.m && !same ? `<div class="si-mkt">${esc(x.m)}</div>` : ''}
    <div class="si-match">${esc(e.home)} – ${esc(e.away)}</div>
    <div class="si-meta num">${dayLabel(dayKey(e.kickoff))} ${hhmm(e.kickoff)} · ${esc(lgOf(e))}${x.mbs ? ` · MBS ${x.mbs}` : ''}</div>
  </div>`;
}

/* ---------- sürpriz kupon üretici ---------- */
// Kupon türleri ve kabul ettikleri seçimler
const BTYPES = {
  kgkg: { label: 'Her iki yarıda KG', keys: new Set(['YARIKG|E/E']) },
  g6: { label: '6+ Gol', keys: new Set(['TG|6+', 'AU5.5|U']) },
  mix: { label: 'Karışık', keys: null },
};
function buildCoupon(shuffle) {
  const pool = upcoming().filter(e => new Date(e.kickoff) > Date.now() && e.sur && e.sur.length)
    .filter(e => S.b.scope === 'uefa' ? e.uefa : inLeague(e));
  const jitter = () => (shuffle ? (Math.random() - 0.5) * 0.12 : 0);
  // her maç için aday listesi, en iyiden kötüye
  const per = pool.map(e => {
    const ks = BTYPES[S.b.type].keys;
    const c = e.sur.filter(x => !ks || ks.has(x.k)).map(x => ({ x, score: x.ev + jitter() }));
    c.sort((a, b) => b.score - a.score);  // aynı türde en az kaybettiren (ör. 6+ Gol ile 5,5 Üst'ten oranı iyi olan)
    return { e, c };
  }).filter(r => r.c.length);
  per.sort((a, b) => b.c[0].score - a.c[0].score);
  const n = S.b.n, chosen = [], used = new Map();
  const cap = S.b.type === 'mix' ? 2 : n;  // karışık modda aynı pazar türünden en fazla 2 seçim
  for (const r of per) {
    if (chosen.length >= n) break;
    if ((r.e.mbs || 1) > n) continue;  // MBS: kupondaki maç sayısı en az bu kadar olmalı
    const pick = r.c.find(({ x }) => (x.mbs || 1) <= n && (used.get(x.k) || 0) < cap);
    if (!pick) continue;
    used.set(pick.x.k, (used.get(pick.x.k) || 0) + 1);
    chosen.push({ e: r.e, x: pick.x });
  }
  const FRIENDLY = { 'YARIKG|E/E': 'Her iki yarıda KG Var', 'AU5.5|U': '5,5 Üst (6+ gol)' };
  S.proposal = { items: chosen.map(c => ({ id: c.e.id, m: c.x.m, s: FRIENDLY[c.x.k] || c.x.l, o: c.x.o, p: c.x.p, mbs: Math.max(c.e.mbs || 1, c.x.mbs || 1) })), pool: pool.length };
}
function couponStats(items) {
  const odd = items.reduce((a, x) => a * x.o, 1);
  const p = items.every(x => x.p != null) ? items.reduce((a, x) => a * x.p, 1) : null;
  return { odd, p, ev: p == null ? null : p * odd - 1 };
}
function builderHTML() {
  const seg = (k, opts) => `<div class="seg" role="group">${opts.map(([v, l]) => `<button data-b="${k}" data-v="${v}" aria-pressed="${String(S.b[k]) === String(v)}">${l}</button>`).join('')}</div>`;
  const pr = S.proposal;
  let res = '';
  if (pr) {
    if (!pr.items.length) res = `<p class="note">Bu seçimlerle uygun maç bulunamadı. ${pr.pool ? 'Bu tür her maçta bültene açılmıyor; maç sayısını azaltmayı, lig filtresini genişletmeyi ya da türü "Karışık" yapmayı deneyin.' : 'Seçili liglerde önümüzdeki 48 saatte tüm seçenekleri yüklenmiş maç yok; lig filtresini genişletin.'}</p>`;
    else {
      const st = couponStats(pr.items);
      res = `${pr.items.length < S.b.n ? `<p class="note" style="margin:0">Bu türde yalnızca ${pr.items.length} uygun maç bulundu; kupon ${pr.items.length} maçlık oluşturuldu.</p>` : ''}<div class="list">${pr.items.map(x => { const e = byId.get(x.id); return `<div class="slip-row" style="grid-template-columns:1fr auto">
        ${slipInfo(x, e)}
        <div style="text-align:right"><div class="num" style="font-weight:700">${nf(x.o)}</div><div class="num" style="font-size:12px;color:var(--ink-3)">${pct(x.p, x.p < .1 ? 1 : 0)}</div></div></div>`; }).join('')}</div>
        <dl class="slip-total">
          <div class="stat"><dt>Toplam oran</dt><dd class="num">${nf(st.odd)}</dd></div>
          <div class="stat"><dt>Tutma olasılığı</dt><dd class="num">${st.p == null ? '–' : pct(st.p, st.p < .01 ? 2 : 1)}</dd></div>
          <div class="stat"><dt>100 ₺'de ort.</dt><dd class="num" style="color:var(--neg)">${st.ev == null ? '–' : (st.ev >= 0 ? '+' : '−') + nf(Math.abs(st.ev * 100), 0) + ' ₺'}</dd></div>
        </dl>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px"><button class="btn" data-act="reroll">Yeniden karıştır</button><button class="btn primary" data-act="useprop">Kupona aktar</button></div>`;
    }
  }
  return `<div class="builder">
    <div><h3>Sürpriz kupon önerisi</h3><p>${{ kgkg: 'Her maçtan "1. Yarı ve 2. Yarı Karşılıklı Gol: Evet/Evet" seçimi.', g6: 'Her maçtan "Toplam Gol 6+" seçimi; maçta bu pazar yoksa "5,5 Üst".', mix: 'Her maçtan bir sürpriz seçim; aynı türden en fazla 2.' }[S.b.type]} ${S.b.scope === 'uefa' ? 'Avrupa kupası' : 'Seçili lig'} maçlarından, en az kaybettirenler öne alınır. Bu seçimler yüksek oranlı ve düşük olasılıklıdır; kupon büyüdükçe tutma olasılığı hızla düşer.</p></div>
    <label class="l">Tür</label>${seg('type', Object.entries(BTYPES).map(([k, v]) => [k, v.label]))}
    <label class="l">Maç sayısı</label>${seg('n', [[2, '2'], [3, '3'], [4, '4'], [5, '5'], [6, '6']])}
    <label class="l">Kapsam</label>${seg('scope', [['leagues', S.leagues.size ? `Seçili ${S.leagues.size} lig` : 'Tüm ligler'], ['uefa', 'Avrupa kupaları']])}
    <button class="btn primary block" data-act="build">Kupon oluştur</button>
    ${res}
  </div>`;
}


/* ---------- hazır kuponlar: toplam oranı en az 100 ---------- */
// Amaç: hedef orana, tutma olasılığını en az düşürerek ulaşmak. Her seçimin "maliyeti" -ln(p),
// "katkısı" ln(oran). Maliyet/katkı oranı küçük olanlar (marjı düşük, verimli seçimler) önce alınır.
const READY_TARGET = 100;
const READY_KINDS = [
  { id: 'denge', label: 'Dengeli', desc: 'Tüm pazarlardan en verimli seçimler', min: 1.3, max: 4, src: 'top' },
  { id: 'az', label: 'Az maçlı', desc: 'Daha yüksek oranlarla, en az maçla', min: 2.2, max: 9, src: 'top' },
  { id: 'surpriz', label: 'Sürpriz', desc: 'İY/2Y KG Var, her iki yarıda KG, 6+ gol…', min: 2, max: 40, src: 'sur' },
];
function readyCandidates(e, kind) {
  const out = [];
  // p×oran 1,25'i aşan seçenek veri hatasıdır (iddaa marjıyla mümkün değil): alınmaz
  const add = (m, l, o, p, ev) => { if (p && o >= kind.min && o <= kind.max && p < 0.97 && p * o <= 1.25) out.push({ id: e.id, m, s: l, o, p, ev, cost: -Math.log(p) / Math.log(o) }); };
  if (kind.src === 'sur') (e.sur || []).forEach(x => add(x.m, x.l, x.o, x.p, x.ev));
  else if (e.top && e.top.length) e.top.forEach(x => add(x.m, x.l, x.o, x.p, x.ev));
  else (e.markets || []).forEach(m => m.sel.forEach(x => add(marketName(m.m), selName(m.m, x.s), x.o, x.p, x.ev)));
  return out.sort((a, b) => a.cost - b.cost);
}
const MAX_SAME_MARKET = 2;  // bir kuponda aynı pazardan en fazla 2 seçim
function buildReady(count, shuffle) {
  const pool = upcoming().filter(e => new Date(e.kickoff) > Date.now()).filter(inLeague);
  const usedMatches = new Set();
  const coupons = [];
  for (const kind of READY_KINDS.slice(0, count)) {
    // her maçın bu türdeki adayları (en verimliden başlayarak)
    let cands = [];
    for (const e of pool) {
      readyCandidates(e, kind).slice(0, 4).forEach((c, k) => cands.push({ ...c, mbs: e.mbs || 1, score: c.cost + k * 0.01 + (shuffle ? Math.random() * 0.08 : 0) }));
    }
    cands.sort((a, b) => (usedMatches.has(a.id) - usedMatches.has(b.id)) || a.score - b.score);
    const items = [], inCoupon = new Set(), perMarket = new Map();
    let odd = 1;
    const fits = c => !inCoupon.has(c.id) && (perMarket.get(c.m) || 0) < MAX_SAME_MARKET;
    const take = c => { items.push(c); inCoupon.add(c.id); perMarket.set(c.m, (perMarket.get(c.m) || 0) + 1); odd *= c.o; };
    for (const c of cands) {
      if (odd >= READY_TARGET) break;
      if (!fits(c)) continue;
      if (odd * c.o >= READY_TARGET) {
        // son seçim: 100'ü geçmeye yeten adaylar içinde olasılığı en yüksek olanı al (gereksiz yüksek oran yok)
        const last = cands.filter(x => fits(x) && odd * x.o >= READY_TARGET).sort((x, y) => y.p - x.p)[0];
        take(last); break;
      }
      take(c);
    }
    // MBS: kupondaki maç sayısı, içindeki en yüksek MBS'den az olamaz
    let need = Math.max(0, ...items.map(x => x.mbs));
    while (items.length < need) {
      const extra = cands.find(c => fits(c) && c.mbs <= Math.max(need, items.length + 1));
      if (!extra) break;
      take(extra); need = Math.max(need, extra.mbs);
    }
    if (odd < READY_TARGET || items.length < need) { coupons.push({ kind, items: [], short: true }); continue; }
    items.forEach(x => usedMatches.add(x.id));
    coupons.push({ kind, items: items.map(x => ({ id: x.id, m: x.m, s: x.s, o: x.o, p: x.p, mbs: x.mbs })) });
  }
  S.ready = { count, coupons, pool: pool.length };
}
function readyHTML() {
  const count = S.readyCount;
  if (!S.ready || S.ready.count !== count) buildReady(count, false);
  const R = S.ready;
  const cards = R.coupons.map((c, i) => {
    if (!c.items.length) return `<div class="ready-card"><div class="ready-head"><b>Kupon ${i + 1} · ${esc(c.kind.label)}</b></div><p class="note" style="margin:0">Seçili liglerde bu türle 100 orana ulaşacak kadar uygun maç yok. Lig filtresini genişletin.</p></div>`;
    const st = couponStats(c.items);
    return `<div class="ready-card">
      <div class="ready-head"><div><b>Kupon ${i + 1} · ${esc(c.kind.label)}</b><small>${esc(c.kind.desc)}</small></div><div class="ready-odd num">${nf(st.odd)}</div></div>
      <div class="list">${c.items.map(x => { const e = byId.get(x.id); return `<div class="slip-row" style="grid-template-columns:1fr auto">${slipInfo(x, e)}
        <div style="text-align:right"><div class="num" style="font-weight:700">${nf(x.o)}</div><div class="num" style="font-size:12px;color:var(--ink-3)">${pct(x.p)}</div></div></div>`; }).join('')}</div>
      <dl class="slip-total">
        <div class="stat"><dt>Maç</dt><dd class="num">${c.items.length}</dd></div>
        <div class="stat"><dt>Tutma olasılığı</dt><dd class="num">${st.p == null ? '–' : pct(st.p, st.p < .01 ? 2 : 1)}</dd></div>
        <div class="stat"><dt>100 ₺'de ort.</dt><dd class="num" style="color:var(--neg)">${st.ev == null ? '–' : (st.ev >= 0 ? '+' : '−') + nf(Math.abs(st.ev * 100), 0) + ' ₺'}</dd></div>
      </dl>
      <button class="btn primary block" data-act="useready" data-i="${i}">Bu kuponu kuponuma aktar</button>
    </div>`;
  }).join('');
  return `<div class="builder">
    <div><h3>Hazır kuponlar · oran ≥ 100</h3><p>${S.leagues.size ? `Seçili ${S.leagues.size} ligdeki` : 'Tüm liglerdeki'} maçlardan, 100 orana tutma olasılığını en az düşürerek ulaşan kuponlar. Kuponlar mümkün olduğunca farklı maçlardan oluşur. 100 oranlı bir kuponun tutma olasılığı %1'in altındadır.</p></div>
    <div style="display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center">
      <div class="seg" role="group">${[2, 3].map(n => `<button data-rc="${n}" aria-pressed="${count === n}">${n} kupon</button>`).join('')}</div>
      <button class="btn" data-act="rerollready">Yenile</button>
    </div>
  </div>
  ${cards}`;
}

function vSlip() {
  const el = $('#view-slip');
  const it = slipItems();
  let mine = '';
  if (!it.length) mine = `<div class="empty" style="padding:24px"><h3>Kuponunuz boş</h3><p>Yukarıdan bir öneri oluşturun ya da maç sayfasında bir seçeneğe dokunun.</p></div>`;
  else {
    const st = couponStats(it);
    const mbsNeed = Math.max(...it.map(x => x.mbs || 1));
    mine = `<div class="group"><div class="group-head"><h2>Kuponum</h2><span class="num">${it.length} maç</span></div>
      <div class="list">${it.map(x => `<div class="slip-row">
        ${slipInfo(x, x.e)}
        <div style="text-align:right"><div class="num" style="font-weight:700">${nf(x.o)}</div><div class="num" style="font-size:12px;color:var(--ink-3)">${pct(x.p)}</div></div>
        <button class="x" data-del="${esc(encodeURIComponent(JSON.stringify({ id: x.id, m: x.m, s: x.s })))}" aria-label="Çıkar">×</button></div>`).join('')}</div></div>
      ${it.length >= mbsNeed ? '' : `<p class="banner" style="margin:0"><b>MBS yetersiz.</b> Bu kupondaki bir seçim en az ${mbsNeed} maçlık kupon istiyor; ${mbsNeed - it.length} maç daha ekleyin.</p>`}
      <dl class="slip-total">
        <div class="stat"><dt>Toplam oran</dt><dd class="num">${nf(st.odd)}</dd></div>
        <div class="stat"><dt>Tutma olasılığı</dt><dd class="num">${st.p == null ? '–' : pct(st.p, st.p < .1 ? 1 : 0)}</dd></div>
        <div class="stat"><dt>100 ₺'de ort.</dt><dd class="num" style="color:${(st.ev ?? -1) >= 0 ? 'var(--pos)' : 'var(--neg)'}">${st.ev == null ? '–' : (st.ev >= 0 ? '+' : '−') + nf(Math.abs(st.ev * 100), 0) + ' ₺'}</dd></div>
      </dl>
      <div class="stake"><label for="stake">Yatırılacak tutar (₺)</label><input id="stake" type="number" inputmode="decimal" min="0" value="${S.stake}"></div>
      <div class="stake"><label>Olası kazanç</label><b class="num" id="win" style="font-size:20px">${nf(S.stake * st.odd)} ₺</b></div>
      <button class="btn block" data-act="clear">Kuponu temizle</button>`;
  }
  el.innerHTML = readyHTML() + builderHTML() + mine + `<p class="note">Olasılık, seçimlerin birbirinden bağımsız olduğu varsayımıyla hesaplanır. Kâr payları kupondaki her maçla çarpılarak birikir.</p>`;
  const st = $('#stake');
  if (st) st.addEventListener('input', ev2 => { S.stake = Math.max(0, +ev2.target.value || 0); store.set('stake', S.stake); $('#win').textContent = nf(S.stake * couponStats(it).odd) + ' ₺'; });
}

/* ---------- Avrupa ---------- */
function vUefa() {
  const el = $('#view-uefa');
  const ev = upcoming().filter(e => e.uefa).filter(inDay);
  const groups = new Map();
  for (const e of ev) { const k = lgOf(e); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e); }
  const order = k => /şampiyonlar/i.test(k) ? 0 : /avrupa ligi/i.test(k) ? 1 : /konferans/i.test(k) ? 2 : 3;
  el.innerHTML = `<div class="uefa-hero"><h2>Avrupa kupaları</h2><p>Şampiyonlar Ligi, Avrupa Ligi ve Konferans Ligi maçları. ${ev.length ? `${ev.length} maç bültende.` : 'Bu tarihte bültende Avrupa kupası maçı yok.'}</p>
      <button class="btn primary" data-act="uefacoupon" ${ev.length ? '' : 'disabled'}>Avrupa sürpriz kuponu</button></div>
    ${[...groups].sort((a, b) => order(a[0]) - order(b[0])).map(([lg, list]) => `
    <div class="group"><div class="group-head"><h2>${esc(lg)}</h2><span class="num">${list.length}</span></div>
      <div class="list">${list.map(matchRow).join('')}</div></div>`).join('')}`;
}

/* ---------- lig filtresi ---------- */
const PRESETS = [
  { id: 'big5', label: 'Büyük 5 Lig', re: /^(ingiltere premier lig|ispanya la liga|italya serie a|almanya bundesliga|fransa ligue 1)$/ },
  { id: 'elite', label: 'Diğer elit ligler', re: /^(turkiye super lig|hollanda eredivisie|portekiz (premier lig|liga portugal|1\. lig)|belcika pro lig|brezilya serie a|arjantin (lig profesyonel|profesyonel lig|primera( division)?)|abd (mls|major league soccer)|suudi arabistan (pro|profesyonel) lig(i)?)$/ },
  { id: 'ucl', label: 'Şampiyonlar Ligi', re: /^(uefa )?sampiyonlar ligi\b/ },
  { id: 'uel', label: 'Avrupa & Konferans Ligi', re: /^(uefa )?(avrupa ligi|avrupa konferans ligi|konferans ligi)\b/ },
];
const presetLeagues = (pr, all) => all.filter(l => pr.re.test(fold(l).trim()));
function presetChips(all) {
  return PRESETS.map(pr => {
    const ls = presetLeagues(pr, all);
    const on = ls.length > 0 && ls.every(l => S.leagues.has(l));
    return `<button class="chip preset" data-preset="${pr.id}" aria-pressed="${on}" ${ls.length ? '' : 'disabled'}>${esc(pr.label)}<small class="num">${ls.length}</small></button>`;
  }).join('');
}
function refreshLeagueSheet(all) {
  $$('#lglist .lg-row').forEach(r => r.setAttribute('aria-checked', S.leagues.has(r.dataset.lg)));
  $('#presets').innerHTML = presetChips(all);
  const c = $('[data-act="lgclear"]'); if (c) c.textContent = S.leagues.size ? 'Temizle' : 'Tümü seçili';
  $('#lgCount').hidden = !S.leagues.size; $('#lgCount').textContent = S.leagues.size;
}
let sheetLeagues = [];
function openLeagues() {
  const ev = upcoming();
  const counts = new Map();
  for (const e of ev) counts.set(e.league, (counts.get(e.league) || 0) + 1);
  const isU = l => /^(uefa\b|şampiyonlar ligi|avrupa ligi|avrupa konferans ligi|konferans ligi)/i.test(l);
  const top = /^(Türkiye|İngiltere|İspanya|Almanya|İtalya|Fransa|Hollanda|Portekiz|Belçika)/;
  const sel = l => S.leagues.has(l);
  const leagues = [...counts].sort((a, b) => (sel(b[0]) - sel(a[0])) || (isU(b[0]) - isU(a[0])) || (top.test(b[0]) - top.test(a[0])) || a[0].localeCompare(b[0], 'tr'));
  $('#sheetBody').innerHTML = `
    <div class="sheet-head"><h2 id="sheetTitle">Ligler</h2><button class="btn" data-act="lgclear">${S.leagues.size ? 'Temizle' : 'Tümü seçili'}</button></div>
    <p class="note" style="margin:0">Seçtiğiniz ligler En Olası, Maçlar ve sürpriz kuponda kullanılır. Hiçbiri seçili değilse tüm ligler gösterilir.</p>
    <div><p class="eyebrow" style="margin:0 0 8px">Hızlı seçim</p><div class="chips" id="presets" style="margin-top:0;flex-wrap:wrap">${presetChips(leagues.map(x => x[0]))}</div></div>
    <div class="lg-search"><input id="lgq" type="search" inputmode="search" autocomplete="off" placeholder="Lig ya da ülke ara" aria-label="Lig ara"></div>
    <div class="list" id="lglist">${leagues.map(([l, n]) => `<button class="lg-row" role="checkbox" data-lg="${esc(l)}" data-q="${esc(fold(l))}" aria-checked="${S.leagues.has(l)}"><span class="box"></span><span class="nm">${esc(l)}</span><span class="ct num">${n}</span></button>`).join('')}<div class="lg-empty" id="lgnone" hidden>Bu aramayla eşleşen lig yok.</div></div>`;
  sheetLeagues = leagues.map(x => x[0]);
  $('#lgq').addEventListener('input', ev => {
    const q = fold(ev.target.value.trim());
    let shown = 0;
    $$('#lglist .lg-row').forEach(r => { const ok = !q || r.dataset.q.includes(q); r.hidden = !ok; if (ok) shown++; });
    $('#lgnone').hidden = shown > 0;
  });
  $('#sheetBody').scrollTop = 0;
  curEvent = null;
  openSheet();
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
  curDetail = null;
  S.ready = null;
  render(false);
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
    const it = JSON.parse(decodeURIComponent(add.dataset.add));
    toggleSlip(it);
    const on = inSlip(it.id, it.m, it.s);
    add.setAttribute('aria-pressed', on);
    if (add.classList.contains('add')) add.textContent = on ? '✓' : '+';
    if (!sheet.hidden) $$('#sheetBody [data-add]').forEach(b => { const x = JSON.parse(decodeURIComponent(b.dataset.add)); b.setAttribute('aria-pressed', inSlip(x.id, x.m, x.s)); });
    return;
  }
  const del = e.target.closest('[data-del]');
  if (del) { const x = JSON.parse(decodeURIComponent(del.dataset.del)); toggleSlip(x); render(false); return; }
  const pre = e.target.closest('[data-preset]');
  if (pre) {
    const pr = PRESETS.find(x => x.id === pre.dataset.preset);
    const ls = presetLeagues(pr, sheetLeagues);
    const allOn = ls.length > 0 && ls.every(l => S.leagues.has(l));
    ls.forEach(l => allOn ? S.leagues.delete(l) : S.leagues.add(l));
    store.set('leagues', [...S.leagues]);
    refreshLeagueSheet(sheetLeagues);
    return;
  }
  const lg = e.target.closest('[data-lg]');
  if (lg) {
    const l = lg.dataset.lg;
    S.leagues.has(l) ? S.leagues.delete(l) : S.leagues.add(l);
    lg.setAttribute('aria-checked', S.leagues.has(l));
    store.set('leagues', [...S.leagues]);
    refreshLeagueSheet(sheetLeagues);
    return;
  }
  const rc = e.target.closest('[data-rc]');
  if (rc) { S.readyCount = +rc.dataset.rc; store.set('readyCount', S.readyCount); S.ready = null; vSlip(); return; }
  const bopt = e.target.closest('[data-b]');
  if (bopt) { const k = bopt.dataset.b; S.b[k] = k === 'n' ? +bopt.dataset.v : bopt.dataset.v; store.set('builder', S.b); S.proposal = null; vSlip(); return; }
  const act = e.target.closest('[data-act]');
  if (act) {
    const a = act.dataset.act;
    if (a === 'build') { buildCoupon(false); vSlip(); }
    else if (a === 'reroll') { buildCoupon(true); vSlip(); }
    else if (a === 'useprop' && S.proposal) { S.slip = S.proposal.items.slice(); saveSlip(); toast('Öneri kupona aktarıldı'); vSlip(); }
    else if (a === 'clear') { S.slip = []; saveSlip(); vSlip(); }
    else if (a === 'rerollready') { buildReady(S.readyCount, true); vSlip(); }
    else if (a === 'useready') { const c = S.ready.coupons[+act.dataset.i]; S.slip = c.items.slice(); saveSlip(); toast('Kupon aktarıldı'); vSlip(); }
    else if (a === 'uefacoupon') { S.b.scope = 'uefa'; store.set('builder', S.b); S.tab = 'slip'; buildCoupon(false); render(true); }
    else if (a === 'lgclear') { S.leagues.clear(); store.set('leagues', []); refreshLeagueSheet(sheetLeagues); }
    return;
  }
  const dcat = e.target.closest('[data-dcat]');
  if (dcat && curEvent && curDetail) {
    curCat = dcat.dataset.dcat;
    $$('#mcats .chip').forEach(c => c.setAttribute('aria-selected', c === dcat));
    $('#mlist').innerHTML = detailHTML(curEvent, curCat);
    return;
  }
  const open = e.target.closest('[data-open]');
  if (open) { openMatch(open.dataset.open); return; }
  const tab = e.target.closest('[data-tab]');
  if (tab) { S.tab = tab.dataset.tab; store.set('tab', S.tab); $('#scroller').scrollTop = 0; render(true); return; }
  const pc = e.target.closest('[data-pcat]');
  if (pc) { S.pcat = pc.dataset.pcat; store.set('pcat', S.pcat); render(false); return; }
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
$('#leaguesBtn').addEventListener('click', openLeagues);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && D && Date.now() - new Date(D.generated_at) > 15 * 6e4) load(false); });

// Eski sürümden kalan service worker ve önbellekleri temizle (iOS'ta beyaz ekranın sebebiydi)
if ('serviceWorker' in navigator) navigator.serviceWorker.getRegistrations().then(rs => rs.forEach(r => r.unregister())).catch(() => {});
if (window.caches) caches.keys().then(ks => ks.forEach(k => caches.delete(k))).catch(() => {});
window.__appStarted = true;
load(false);
})();
