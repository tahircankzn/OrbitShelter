// Röle haritası. Veriler: kullanıcı isteyince indirilen liste (veri/roleler.json).
import { $, h, api, dene, bildir, yon } from './ortak.js';
import { t, yerel } from './dil.js';
import { SEHIRLER } from './sehirler.js';
import * as harita from './harita.js';

const TUR = { VHF: ['VHF', '#ffb000'], UHF: ['UHF', '#7fa7c9'], ECHO: ['EchoLink', '#86b897'], APRS: ['APRS', '#a597d0'] };
const acikTur = new Set(['VHF', 'UHF']);
let veri, ev, secili = null, arama = '', dijital = false, acik = false;

const sade = s => s.toLocaleLowerCase('tr').normalize('NFD').replace(/ı/g, 'i').replace(/[^a-z]/g, '');
const IL = SEHIRLER.map(s => ({ ...s, k: sade(s.ad) })).sort((a, b) => b.k.length - a.k.length);
const YAZIM = { afyon: 'afyonkarahisar', baliesir: 'balikesir', elezig: 'elazig', kmaras: 'kahramanmaras', kony: 'konya' };
function ilBul(ad) {
  const k = sade(ad);
  const bas = IL.find(s => k.startsWith(s.k));
  if (bas) return bas;
  const y = Object.keys(YAZIM).find(x => k.startsWith(x));
  return y && IL.find(s => s.k === YAZIM[y]);
}

const R = Math.PI / 180;
function km(a, b) {
  const x = Math.sin((b.enlem - a.enlem) * R / 2) ** 2 + Math.cos(a.enlem * R) * Math.cos(b.enlem * R) * Math.sin((b.boylam - a.boylam) * R / 2) ** 2;
  return 12742 * Math.asin(Math.min(1, Math.sqrt(x)));
}
function aci(a, b) {
  const d = (b.boylam - a.boylam) * R, e1 = a.enlem * R, e2 = b.enlem * R;
  return (Math.atan2(Math.sin(d) * Math.cos(e2), Math.cos(e1) * Math.sin(e2) - Math.sin(e1) * Math.cos(e2) * Math.cos(d)) / R + 360) % 360;
}

function hazirla(d) {
  const sira = {};
  d.liste.forEach((r, i) => {
    r.no = i;
    const il = ilBul(r.il);
    // ilinden çok uzağa düşen konum kodu yanlış yazılmıştır
    if (r.enlem !== undefined && il && km(il, r) > 200) { delete r.enlem; delete r.boylam; }
    r.kesin = r.enlem !== undefined;
    if (!r.kesin && il) {       // yalnız ili biliniyor: merkezin çevresine dizilir, üst üste binmesin
      const n = sira[il.ad] = (sira[il.ad] ?? -1) + 1, a = n * 2.4, y = .025 * Math.sqrt(n);
      r.enlem = il.enlem + y * Math.cos(a); r.boylam = il.boylam + y * Math.sin(a) * 1.3;
    }
  });
  return d;
}

export async function roleHaritasi(konum) {
  ev = konum.enlem === null ? null : konum;
  if (veri === undefined) { const d = await api('roleler'); veri = d && hazirla(d); }
  ciz();
}
export function roleSayfaDegisti(s) {
  acik = s === 'roleler';
  harita.uyduYolu(!acik);
  if (!acik) harita.roleleriCiz([]);
}

const indir = dene(async e => {
  const b = e.target; b.disabled = true;
  try { veri = hazirla(await api('roleler', 'POST', {})); secili = null; bildir(t('{0} röle indirildi', veri.liste.length)); } finally { b.disabled = false; }
  ciz();
});

const gorunen = () => veri.liste.filter(r => acikTur.has(r.tur) && (dijital || !r.dijital) &&
  (!arama || (/\d/.test(arama) ? r.mhz.toFixed(4).includes(arama.replace(',', '.')) : sade(r.il + r.yer).includes(sade(arama)))));

$('#r-ara').addEventListener('input', e => { arama = e.target.value.trim(); ciz(); });

function sec(r, git) {
  secili = r;
  if (git && r.enlem !== undefined) harita.odakla(r.enlem, r.boylam);
  ciz();
}
const eski = r => !r.tarih || Date.now() - new Date(r.tarih) > 3 * 365 * 864e5;
const mhz = f => f.toFixed(4).replace(/0$/, '');

function ciz() {
  $('#r-ust').replaceChildren(
    h('p', { class: 'not', stil: { margin: 0 } }, !veri ? t('Türkiye röle listesini internetten indir. Kaynak: DARD81, Düzce derneği.')
      : t('Kaynak: {0}, indirme {1}', veri.kaynak, new Date(veri.t * 1000).toLocaleDateString(yerel()))),
    h('div', { class: 'dugmeler', stil: { 'margin-top': '8px' } }, h('button', { class: 'dg kucuk' + (veri ? '' : ' ana'), onclick: indir }, veri ? 'Listeyi yenile' : 'Röleleri indir')));
  $('#r-suz').hidden = !veri;
  if (!veri) { $('#r-liste').replaceChildren(); $('#r-ayrinti').hidden = true; harita.roleleriCiz([]); return; }
  $('#r-tur').replaceChildren(...Object.entries(TUR).map(([k, [ad, renk]]) => h('button', { class: acikTur.has(k) ? 'acik' : '', stil: { '--c': renk },
    onclick: () => { acikTur.has(k) ? acikTur.delete(k) : acikTur.add(k); ciz(); } }, ad)));
  const l = gorunen().map(r => ({ r, km: ev && r.enlem !== undefined ? km(ev, r) : null }));
  l.sort((a, b) => (a.km ?? 1e9) - (b.km ?? 1e9));
  if (acik) harita.roleleriCiz(l.map(x => x.r).filter(r => r.enlem !== undefined).map(r => ({ ...r, renk: TUR[r.tur][1], sec: r === secili, asil: r })), r => sec(r));
  $('#r-say').textContent = l.length;
  const kutu = $('#r-liste'), y = kutu.scrollTop;
  kutu.replaceChildren(...l.slice(0, 120).map(({ r, km: u }) => h('button', { class: 'gecis' + (r === secili ? ' sec' : '') + (r.acik && !eski(r) ? '' : ' solgun'), stil: { '--c': TUR[r.tur][1] }, onclick: () => sec(r, true) },
    h('i'), h('b', { textContent: mhz(r.mhz) }), h('span', { class: 'sa' }, u === null ? '' : (r.kesin ? '' : '~') + Math.round(u) + ' km'),
    h('span', { textContent: [r.yer, r.il].filter(Boolean).join(', ') }), h('span', { class: 'sa', textContent: r.ton ? r.ton + ' Hz' : '' }))));
  kutu.scrollTop = y;
  ayrinti();
}

function ayrinti() {
  const r = secili, p = $('#r-ayrinti');
  p.hidden = !r;
  if (!r) return;
  const bilgi = (ad, deger) => h('div', {}, h('span', {}, ad), h('b', { textContent: deger }));
  const varKonum = ev && r.enlem !== undefined;
  p.replaceChildren(
    h('div', { class: 'bas' }, h('h3', { textContent: [r.yer, r.il].filter(Boolean).join(', ') }), h('button', { class: 'dg kucuk', onclick: () => { secili = null; ciz(); } }, 'Kapat')),
    h('div', { class: 'lcd' + (r.acik ? '' : ' gizli') },
      h('div', { class: 'lcd-ust' }, h('span', {}, 'DİNLEME'), h('span', { textContent: r.dijital ? t('DİJİTAL') : TUR[r.tur][0] })),
      h('div', { class: 'lcd-f', textContent: mhz(r.mhz) }),
      h('div', { class: 'lcd-alt' }, h('span', { textContent: r.ton ? t('TON {0}', r.ton) : t('TON YOK') }), h('span', { textContent: r.gonder ? t('GÖNDERME {0}', mhz(r.gonder)) : '' }))),
    h('div', { class: 'olcu', stil: { 'margin-top': '10px' } }, bilgi('Uzaklık', varKonum ? (r.kesin ? '' : '~') + Math.round(km(ev, r)) + ' km' : '—'),
      bilgi('Anten yönü', varKonum && r.kesin ? `${Math.round(aci(ev, r))}° ${yon(aci(ev, r))}` : '—')),
    h('div', { class: 'ic' },
      !r.acik && h('p', { class: 'uyar' }, 'Listeye göre şu an çalışmıyor.'),
      r.dijital && h('p', { class: 'uyar' }, 'Dijital röle: Quansheng ile konuşulmaz.'),
      eski(r) && h('p', { class: 'uyar' }, 'Bilgi 3 yıldan eski, değişmiş olabilir.'),
      !r.kesin && h('p', { class: 'not' }, 'Tam yeri bilinmiyor, il merkezinde gösteriliyor.'),
      r.gonder && h('p', { class: 'not' }, 'Gönderme frekansı standart kaymadan hesaplandı. Göndermeden önce doğrula.'),
      r.tarih && h('p', { class: 'not' }, t('Bilginin tarihi: {0}', new Date(r.tarih).toLocaleDateString(yerel()))),
      h('div', { class: 'dugmeler', stil: { 'margin-top': '10px' } }, h('button', { class: 'dg kucuk', onclick: dene(async () => {
        const ton = parseFloat(r.ton);
        await api('kayit/role', 'POST', { ad: r.yer || r.il, sehir: r.il, dinle: r.mhz, gonder: r.gonder ?? r.mhz, ton: ton >= 60 && ton <= 260 ? ton : '', notlar: 'DARD81 ' + r.tarih });
        bildir(t('Rehberine eklendi'));
      }) }, 'Rehberime ekle'))));
}

$('#r-dijital').addEventListener('change', e => { dijital = e.target.checked; ciz(); });
