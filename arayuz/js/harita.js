// Dünya haritası: uydular, yer izi, kaplama dairesi, kendi konumumuz.
import { h } from './ortak.js';
import { t } from './dil.js';
import { uyduIkon } from './simge.js';

const harita = L.map('harita', { worldCopyJump: true, zoomControl: false, minZoom: 2 }).setView([39, 35], 3);
L.control.zoom({ position: 'bottomright' }).addTo(harita);
harita.attributionControl.setPrefix(false);

// Yazısız zemin: Natural Earth ülke sınırları (yerel dosya, internet istemez). Üç kopya: dünya yana kayınca boşluk kalmasın.
harita.createPane('zemin').style.zIndex = 150;
const sade = L.layerGroup().addTo(harita);
fetch('vendor/dunya.json').then(r => r.json()).then(ulkeler => {
  const cizer = L.canvas({ pane: 'zemin', padding: .5 });
  for (const kay of [-360, 0, 360]) {
    L.polygon(ulkeler.map(u => u.map(halka => halka.map(([b, e]) => [e, b + kay]))),
      { renderer: cizer, pane: 'zemin', interactive: false, color: '#3d4a44', weight: .8, fillColor: '#1a211e', fillOpacity: 1 }).addTo(sade);
  }
}).catch(e => console.warn('Harita zemini yüklenemedi', e));
const yazili = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19,
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' });

// yer adları istenirse OpenStreetMap açılır
export function yerAdlari(ac) {
  if (ac) { sade.remove(); yazili.addTo(harita); } else { yazili.remove(); sade.addTo(harita); }
}

const isaret = new Map();
const iz = L.layerGroup().addTo(harita), daire = L.layerGroup().addTo(harita);
let ev = null;

export function uyduYolu(goster) { for (const k of [iz, daire]) goster ? k.addTo(harita) : k.remove(); }
export const boyutla = () => harita.invalidateSize();

// 180° boylamını geçen çizgiyi parçalara ayırır, yoksa harita boyunca düz çizgi çıkar
function parcala(noktalar) {
  const p = [[]];
  noktalar.forEach((n, i) => {
    if (i && Math.abs(n[1] - noktalar[i - 1][1]) > 180) p.push([]);
    p.at(-1).push(n);
  });
  return p;
}

// Geçilen yol soluk noktalı, gidilecek yol düz ve uca doğru silinir. Uçlar birleşmez: uydu dönerken Dünya da döner.
export function izCiz({ once, sonra }, renk) {
  iz.clearLayers();
  const ciz = (n, oz) => L.polyline(parcala(n), { color: renk, weight: 2, interactive: false, ...oz }).addTo(iz);
  ciz(once, { opacity: .35, dashArray: '1 7' });
  const ADIM = 5;
  for (let i = 0; i < sonra.length - 1; i += ADIM) ciz(sonra.slice(i, i + ADIM + 1), { opacity: .9 * (1 - i / sonra.length) + .05, lineCap: 'butt' });
}

function kaplama(u, renk) {
  const R = Math.PI / 180, d = u.kaplama / 6371, e = u.enlem * R, n = [];
  for (let i = 0; i <= 90; i++) {
    const a = i * 4 * R;
    const e2 = Math.asin(Math.sin(e) * Math.cos(d) + Math.cos(e) * Math.sin(d) * Math.cos(a));
    const b = u.boylam + Math.atan2(Math.sin(a) * Math.sin(d) * Math.cos(e), Math.cos(d) - Math.sin(e) * Math.sin(e2)) / R;
    n.push([e2 / R, b]);
  }
  daire.clearLayers();
  const st = { color: renk, weight: 1.2, opacity: .6, fillOpacity: .04, interactive: false, smoothFactor: .2 };
  // kutbu içine alan daire bu haritada kapanmaz: yalnız çizgi
  if (Math.abs(u.enlem) + d / R >= 89) L.polyline(parcala(n), { ...st, fill: false }).addTo(daire);
  else L.polygon(n, st).addTo(daire);
}

export function uydulariCiz(canli, bilgi, secili, sec) {
  for (const [n, u] of Object.entries(canli)) {
    let m = isaret.get(n);
    if (!m) {
      const el = h('div', { class: 'uydu-im', stil: { '--c': bilgi[n].renk } }, h('i', {}, uyduIkon(n)), h('span', { textContent: bilgi[n].ad }));
      m = L.marker([0, 0], { icon: L.divIcon({ className: '', html: el, iconSize: [130, 28], iconAnchor: [14, 14] }) }).addTo(harita).on('click', () => sec(+n));
      m.kutu = el;
      isaret.set(n, m);
    }
    m.setLatLng([u.enlem, u.boylam]);
    m.kutu.classList.toggle('sec', +n === secili);
    if (+n === secili) kaplama(u, bilgi[n].renk);
  }
  adlariAyir(secili);
}

// Yakın uyduların adları üst üste binmesin: önce yanına, olmazsa altına ya da üstüne; yer yoksa ad gizlenir (üstüne gelince çıkar)
function adlariAyir(secili) {
  const l = [...isaret].map(([n, m]) => ({ n: +n, m, p: harita.latLngToLayerPoint(m.getLatLng()) })).sort((a, b) => (b.n === secili) - (a.n === secili));
  const dolu = l.map(({ n, p }) => ({ n, x1: p.x - 13, x2: p.x + 13, y1: p.y - 13, y2: p.y + 13 }));
  for (const { n, m, p } of l) {
    const ad = m.kutu.lastElementChild, en = ad.offsetWidth;
    const yer = [0, 17, -17].find(k => {
      const r = { n, x1: p.x + 14, x2: p.x + 20 + en, y1: p.y + k - 8, y2: p.y + k + 8 };
      if (dolu.some(d => d.n !== n && r.x1 < d.x2 && r.x2 > d.x1 && r.y1 < d.y2 && r.y2 > d.y1)) return false;
      dolu.push(r); return true;
    });
    ad.style.transform = yer ? `translateY(${yer}px)` : '';
    m.kutu.classList.toggle('adsiz', yer === undefined && n !== secili);
  }
}

// Her harita türü kendi görünümünü hatırlar: takip dünyayı, uçak, gemi, APRS ve röle sayfaları çevreni gösterir
const gorunumler = {};
let gorunumAdi = 'dunya';
export function gorunum(ad, a) {
  if (ad === gorunumAdi) return;
  gorunumler[gorunumAdi] = [harita.getCenter(), harita.getZoom()];
  gorunumAdi = ad;
  const g = gorunumler[ad] ?? (a.enlem === null ? null : [[a.enlem, a.boylam], 7]);
  if (g) harita.setView(...g, { animate: false });
}

export function evKoy(a) {
  if (ev && a.enlem !== null && ev.getLatLng().distanceTo([a.enlem, a.boylam]) > 1000) delete gorunumler.yakin;      // konum değişti
  ev?.remove(); ev = null;
  if (a.enlem === null) return;
  ev = L.marker([a.enlem, a.boylam], { icon: L.divIcon({ className: '', html: h('div', { class: 'ev-im' }), iconSize: [14, 14] }), title: a.cagri || t('Konumun') }).addTo(harita);
}

const ucak = new Map();
const ucakIz = L.layerGroup().addTo(harita);
// alçak turuncu, yüksek mor
export const irtifaRenk = ft => {
  const klasik = document.documentElement.dataset.tema === 'klasik';
  if (ft === undefined) return klasik ? '#8a949e' : '#b3bab0';
  const o = Math.min(Math.max(ft, 0), 40000) / 40000;
  return klasik ? `hsl(${205 + o * 20} ${28 + o * 22}% ${48 + o * 26}%)` : `hsl(${20 + o * 260} 60% 63%)`;      // doygunluk düşük: göz yormasın
};

export function ucaklariCiz(liste, secili, sec) {
  const var_ = new Set();
  ucakIz.clearLayers();
  for (const u of liste) {
    if (u.enlem === undefined) continue;
    var_.add(u.hex);
    let m = ucak.get(u.hex);
    if (!m) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.append(document.createElementNS('http://www.w3.org/2000/svg', 'path'));
      svg.firstChild.setAttribute('d', 'M12 1.5c1 0 1.6 1.6 1.6 3.6v4l8 5v2.2l-8-2.5v4.4l2.3 1.9v1.6L12 20.6l-3.9 1.1v-1.6l2.3-1.9v-4.4l-8 2.5v-2.2l8-5v-4c0-2 .6-3.6 1.6-3.6z');
      const el = h('div', { class: 'ucak-im' }, svg, h('span'));
      m = L.marker([0, 0], { icon: L.divIcon({ className: 'ucak-isaret', html: el, iconSize: [24, 24] }) }).addTo(harita).on('click', () => sec(u.hex));
      m.kutu = el;
      ucak.set(u.hex, m);
    }
    const renk = irtifaRenk(u.irtifa_ft);
    m.setLatLng([u.enlem, u.boylam]);
    m.kutu.style.setProperty('--c', renk);
    m.kutu.firstChild.style.transform = `rotate(${u.yon ?? 0}deg)`;
    m.kutu.lastChild.textContent = u.cagri || u.hex;
    m.kutu.classList.toggle('sec', u.hex === secili);
    if (u.hex === secili) L.polyline(parcala(u.iz), { color: renk, weight: 2.5, opacity: .9, interactive: false }).addTo(ucakIz);
  }
  for (const [k, m] of ucak) if (!var_.has(k)) { m.remove(); ucak.delete(k); }
}

// Havalimanları: pist simgesi, üstünde ICAO; uyarı veren meydanın çevresinde uyarı alanı (kesik daire)
const meydanKat = L.layerGroup();
export function meydanlariCiz(liste, yaricapKm) {
  meydanKat.clearLayers();
  for (const m of liste) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    svg.setAttribute('viewBox', '0 0 20 20'); p.setAttribute('d', 'M10 1.5a8.5 8.5 0 1 0 0 17a8.5 8.5 0 1 0 0-17zM5 13.5l9-8.5 1.2 1.2-9 8.5z'); svg.append(p);
    const el = h('div', { class: 'meydan-im' + (m.uyari ? ' uyari' : '') }, svg, h('span', { textContent: m.icao }));
    const ipucu = h('div', {}, h('b', { textContent: `${m.ad} (${m.icao})` }), h('br'),
      ...m.frekans.flatMap(([f, ad]) => [h('span', { class: 'mono', textContent: f.toFixed(3) + '  ' }), h('span', { textContent: t(ad) }), h('br')]),
      h('span', { textContent: m.km === null ? '' : t('{0} km uzakta', m.km) }));
    L.marker([m.enlem, m.boylam], { icon: L.divIcon({ className: '', html: el, iconSize: [20, 20], iconAnchor: [10, 10] }), zIndexOffset: -500, alt: m.ad })
      .bindTooltip(ipucu, { direction: 'top', offset: [0, -10], className: 'ipucu' }).addTo(meydanKat);
    if (m.uyari) L.circle([m.enlem, m.boylam], { radius: yaricapKm * 1000, color: '#ffb000', weight: 1, opacity: .55, dashArray: '4 6', fill: false, interactive: false }).addTo(meydanKat);
  }
}
export const meydanGoster = goster => goster ? meydanKat.addTo(harita) : meydanKat.remove();

// APRS istasyonları ve gemiler: yönü belli olan ok, olmayan nokta; seçilinin izi çizilir
const NSS = 'http://www.w3.org/2000/svg';
function okIsaret(sinif, renk, yon, ad, sec) {
  const svg = document.createElementNS(NSS, 'svg'), p = document.createElementNS(NSS, yon === undefined || yon === null ? 'circle' : 'path');
  svg.setAttribute('viewBox', '0 0 20 20');
  if (yon === undefined || yon === null) { p.setAttribute('cx', 10); p.setAttribute('cy', 10); p.setAttribute('r', 5.5); }
  else { p.setAttribute('d', 'M10 1.5l6 16-6-3.5-6 3.5z'); svg.style.transform = `rotate(${yon}deg)`; }
  svg.append(p);
  return h('div', { class: sinif + (sec ? ' sec' : ''), stil: { '--c': renk } }, svg, h('span', { textContent: ad }));
}
function noktaKatmani() {
  const kat = L.layerGroup();
  return {
    kat,
    ciz(liste, secili, sec, sinif) {
      kat.clearLayers();
      for (const n of liste) {
        if (n.enlem === undefined) continue;
        if (n.kimlik === secili && n.iz?.length > 1) L.polyline(n.iz, { color: n.renk, weight: 2, opacity: .85, interactive: false }).addTo(kat);
        L.marker([n.enlem, n.boylam], { icon: L.divIcon({ className: '', html: okIsaret(sinif, n.renk, n.yon, n.ad, n.kimlik === secili), iconSize: [20, 20], iconAnchor: [10, 10] }),
          zIndexOffset: n.kimlik === secili ? 1000 : 0, alt: n.ad }).on('click', () => sec(n.kimlik)).addTo(kat);
      }
    },
    goster(g) { g ? kat.addTo(harita) : kat.remove(); },
  };
}
const aprsK = noktaKatmani(), gemiK = noktaKatmani();
export const aprsCiz = (l, secili, sec) => aprsK.ciz(l, secili, sec, 'nokta-im');
export const aprsGoster = g => aprsK.goster(g);
export const gemiCiz = (l, secili, sec) => gemiK.ciz(l, secili, sec, 'nokta-im gemi');
export const gemiGoster = g => gemiK.goster(g);

// Röleler: içi dolu üçgen kesin yer, içi boş üçgen yalnız ili bilinen
const roleKat = L.layerGroup().addTo(harita);
export function roleleriCiz(liste, sec) {
  roleKat.clearLayers();
  for (const r of liste) {
    const el = h('div', { class: 'role-im' + (r.kesin ? '' : ' bos') + (r.sec ? ' sec' : '') + (r.acik ? '' : ' kapali'), stil: { '--c': r.renk } });
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    svg.setAttribute('viewBox', '0 0 16 16'); p.setAttribute('d', 'M8 2l6 11H2z'); svg.append(p); el.append(svg);
    L.marker([r.enlem, r.boylam], { icon: L.divIcon({ className: '', html: el, iconSize: [16, 16] }), zIndexOffset: r.sec ? 1000 : 0, alt: r.yer })
      .bindTooltip(h('span', { textContent: `${r.mhz.toFixed(4).replace(/0$/, '')}  ${r.yer || r.il}` }), { direction: 'top', offset: [0, -8], className: 'ipucu' })
      .on('click', () => sec(r.asil)).addTo(roleKat);
  }
}

// Gece tarafı: Güneş'in o anki yerinden hesaplanır (yaklaşık, harita için yeterli)
const geceKat = L.layerGroup().addTo(harita);
harita.createPane('gece').style.zIndex = 250;
export function geceCiz() {
  const R = Math.PI / 180, an = new Date(), gun = an / 864e5 - 10957.5;      // J2000'den beri gün
  const g = (357.529 + .98560028 * gun) * R, q = 280.459 + .98564736 * gun, l = (q + 1.915 * Math.sin(g) + .02 * Math.sin(2 * g)) * R, eg = 23.439 * R;
  const dek = Math.asin(Math.sin(eg) * Math.sin(l)), sag = Math.atan2(Math.cos(eg) * Math.sin(l), Math.cos(l)) / R;
  const gunes = sag - (280.46062 + 360.98564737 * gun);     // Güneş'in tepede olduğu boylam
  const n = [], kutup = dek > 0 ? -90 : 90;
  for (let b = -540; b <= 540; b += 3) n.push([Math.atan(-Math.cos((b - gunes) * R) / Math.tan(dek)) / R, b]);
  geceKat.clearLayers();
  L.polygon([[kutup, -540], ...n, [kutup, 540]], { pane: 'gece', stroke: false, fillColor: '#000', fillOpacity: .38, interactive: false, smoothFactor: .5 }).addTo(geceKat);
}

export const odakla = (e, b) => harita.setView([e, b], Math.max(harita.getZoom(), 7));

export function tiklaBekle(fn) { harita.once('click', e => fn(e.latlng.wrap())); }
