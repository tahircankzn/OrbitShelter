import { $, $$, h, api, bildir, dene, saat, gun, kalan, yon, frek } from './ortak.js';
import { t, yerel, ingilizce, dilAyarla, sayfayiCevir } from './dil.js';
import { SEHIRLER } from './sehirler.js';
import * as harita from './harita.js';
import { ucakSayfasi, sayfaDegisti } from './ucaklar.js';
import { roleHaritasi, roleSayfaDegisti } from './roleler.js';
import { uyduIkon } from './simge.js';
import { kuleKur, kuleCiz, anonsBak, kuleTelsiz } from './kule.js';
import { rozetBak, rozetSayfasi, kayitSayfasi, kartSayfasi } from './rozetler.js';
import { ses } from './anons.js';
import { defterSayfasi, roleSayfasi } from './kayitlar.js';
import { bantKutusu, tropoKutusu } from './bandplan.js';
import { aprsSayfasi, aprsSayfaDegisti } from './aprs.js';
import { gemiSayfasi, gemiSayfaDegisti } from './gemiler.js';
import { sstvKutusu } from './sstv.js';
import { telsizKutusu, telsizMini, telsizSayfaDegisti, telsizUydu } from './telsiz.js';

let D = null, canli = {}, gecisler = [], seciliGecis = null, frekNo = 0;
const yenileyici = {};

// ---------------------------------------------------------------- sayfalar
// Masaüstünde yan menü dört grup; grubun sayfaları başlıkta sekme. Telefon kendi alt menüsünü kurar, ona dokunulmaz.
const GRUPLAR = window.Capacitor ? [] : [['Uydular', 'takip', 'kule', 'rozetler'], ['Trafik', 'ucaklar', 'aprs', 'gemiler'], ['İstasyon', 'telsiz', 'roleler', 'defter', 'kayitlar']];
const grupBasi = {}, sonSayfa = {}, sekmeler = h('nav', { class: 'sekmeler', 'aria-label': 'Sekmeler' });
for (const [ad, bas, ...alt] of GRUPLAR) {
  const b = $(`#ray button[data-s=${bas}]`);
  for (const s of [bas, ...alt]) {
    grupBasi[s] = bas;
    const a = $(`#ray button[data-s=${s}]`);
    sekmeler.append(h('button', { 'data-s': s, 'data-g': bas, onclick: () => sayfaAc(s) }, a.lastChild.data.trim()));
    if (s !== bas) a.classList.add('alt');
  }
  b.lastChild.data = ad;
}
$('.ust .marka').after(sekmeler);
if (GRUPLAR.length) $('.ust .saat').before($('#bant'));        // duyuru içeriğin üstünü kapatmasın
$('#bant').onclick = () => sayfaAc('kule');
$$('button', sekmeler).forEach(b => { b.hidden = b.dataset.g !== 'takip'; b.classList.toggle('acik', b.dataset.s === 'takip'); });
function sayfaAc(s) {
  const ust = { rehber: 'roleler', kart: 'takip' }[s] ?? s, bas = grupBasi[ust] ?? ust;
  sonSayfa[bas] = ust;
  $$('#ray button').forEach(b => b.classList.toggle('acik', b.dataset.s === bas));
  $$('button', sekmeler).forEach(b => { b.hidden = b.dataset.g !== bas; b.classList.toggle('acik', b.dataset.s === ust); });
  $$('[data-p]').forEach(p => { p.hidden = p.dataset.p !== s; });
  const yakin = ['ucaklar', 'roleler', 'aprs', 'gemiler'].includes(s);
  if (yakin || s === 'takip') { harita.boyutla(); harita.gorunum(yakin ? 'yakin' : 'dunya', D.ayar); }
  sayfaDegisti(s); roleSayfaDegisti(s); aprsSayfaDegisti(s); gemiSayfaDegisti(s); telsizSayfaDegisti(s);
  harita.uyduYolu(!yakin);
  yenileyici[s]?.();
}
$$('[data-git]').forEach(b => { b.onclick = () => sayfaAc(b.dataset.git); });
// Klavye: 1-4 yan menü grupları, K Kule ekranı. Yazı alanındayken ve telsizin ekranı seçiliyken karışmaz.
if (GRUPLAR.length) {
  const gruplar = $$('#ray button[data-s]:not(.alt)');
  addEventListener('keydown', e => {
    if (!D || e.defaultPrevented || e.repeat || e.ctrlKey || e.altKey || e.metaKey || e.target.closest?.('input, select, textarea, canvas, [contenteditable]') || $('dialog[open]')) return;
    if (e.key.toLowerCase() === 'k') sayfaAc('kule'); else if (/^[1-9]$/.test(e.key)) gruplar[e.key - 1]?.click();
  });
}
$('#ray').addEventListener('click', e => { const b = e.target.closest('button'); if (b) sayfaAc(sonSayfa[b.dataset.s] ?? b.dataset.s); });

// ---------------------------------------------------------------- durum
async function durumAl() {
  D = await api('durum');
  const a = D.ayar, zamanlar = Object.values(D.uydular).map(u => u.tle_t), dolu = zamanlar.filter(Boolean);
  const eksik = zamanlar.length - dolu.length, enEski = Math.min(...dolu);
  $('#cagri').textContent = a.cagri || t('Çağrı yok');
  const ht = $('#h-tle');
  ht.className = 'hap ' + (!dolu.length ? 'kotu' : eksik || Date.now() / 1000 - enEski > 3 * 86400 ? 'uyari' : 'iyi');
  ht.title = eksik ? t('{0} uydunun verisi yok. İnternet bağlantısını kontrol et.', eksik) : t('En eski veri: {0}', new Date(enEski * 1000).toLocaleString(yerel()));
  $('#h-konum').className = 'hap ' + (a.enlem === null ? 'uyari' : 'iyi');
  $('#h-konum-y').textContent = a.enlem === null ? t('Konum seçilmedi') : `${a.sehir || t('Konum')} ${D.lokator}`;
}

// ---------------------------------------------------------------- takip
const bilgi = () => D.uydular[D.ayar.takip];

const uyduSec = dene(async (n, g = null) => {
  seciliGecis = g;
  if (D.ayar.takip !== n) { D.ayar = await api('ayar', 'PUT', { takip: n }); frekNo = 0; }
  seciciDoldur(); gecisCiz(); gokCiz(); canliYaz(); await izAl();
});
function seciciDoldur() {
  $('#uydu-simge').replaceChildren(uyduIkon(D.ayar.takip)); $('#uydu-simge').style.setProperty('--c', bilgi().renk);
  $('#uydu-sec').replaceChildren(...Object.entries(D.uydular).map(([n, u]) => h('option', { value: n, selected: +n === D.ayar.takip }, `${u.ad} · ${t(u.tur)}`)));
  $('#frek-sec').replaceChildren(...bilgi().inis.map((f, i) => h('option', { value: i, selected: i === frekNo }, `${(f.hz / 1e6).toFixed(3)} · ${t(f.ad)}`)));
}
$('#uydu-sec').onchange = e => uyduSec(+e.target.value);
$('#frek-sec').onchange = e => { frekNo = +e.target.value; canliYaz(); };

async function izAl() {
  const n = D.ayar.takip;
  if (!canli[n]) return;
  const iz = await api('iz/' + n);
  if (n === D.ayar.takip) harita.izCiz(iz, bilgi().renk);
}

function canliYaz() {
  const u = canli[D.ayar.takip], f = bilgi().inis[frekNo];
  harita.uydulariCiz(canli, D.uydular, D.ayar.takip, n => uyduSec(n));
  const gor = u?.el > 0, hz = u?.doppler && gor ? u.doppler[frekNo] : f.hz;
  const [b, k] = frek(hz);
  $('#lcd').classList.toggle('gizli', !gor);
  $('#lcd-ad').textContent = bilgi().ad;
  $('#lcd-durum').textContent = t(!u ? 'VERİ YOK' : u.el === undefined ? 'KONUM YOK' : gor ? 'GÖRÜNÜYOR' : 'UFUK ALTINDA');
  $('#lcd-f').replaceChildren(b, h('small', {}, k));
  $('#lcd-mod').textContent = f.mod;
  $('#lcd-kayma').textContent = gor ? `Doppler ${((hz - f.hz) / 1000).toFixed(1)} kHz` : t('merkez frekans');
  $('#cikis').textContent = f.cikis ? t('Gönderme: {0}. Önce uydunun açık olduğunu kontrol et.', t(f.cikis)) : t('Yalnız dinleme.');
  const yaz = (s, v) => { $(s).textContent = v; };
  yaz('#o-el', u?.el === undefined ? '—' : u.el.toFixed(1) + '°');
  yaz('#o-az', u?.az === undefined ? '—' : `${u.az.toFixed(0)}° ${yon(u.az)}`);
  yaz('#o-km', u?.km === undefined ? '—' : Math.round(u.km).toLocaleString(yerel()) + ' km');
  yaz('#o-alt', u ? Math.round(u.irtifa) + ' km' : '—');
  gokNokta(u);
}

function gecisCiz() {
  const kutu = $('#gecisler');
  if (D.ayar.enlem === null) {
    return kutu.replaceChildren(h('div', { class: 'kur' }, h('p', {}, 'Geçişleri hesaplamak için şehrini seç. Konumun yalnız bu bilgisayarda kalır.'), sehirSecici(),
      h('p', { class: 'not' }, 'Türkiye dışındaysan konumunu Ayarlar sayfasından gir.'), h('button', { class: 'dg kucuk', onclick: () => sayfaAc('ayarlar') }, 'Ayarları aç')));
  }
  if (!gecisler.length) {
    return kutu.replaceChildren(h('p', { class: 'kur not' }, Object.keys(canli).length ? '48 saat içinde uygun geçiş yok.' : 'Yörünge verisi bekleniyor. İnternet bağlantısı gerekli.'));
  }
  const kaydir = kutu.scrollTop, simdi = Date.now() / 1000;
  kutu.replaceChildren(...gecisler.slice(0, 40).map(g => {
    const u = D.uydular[g.norad], k = g.bas - simdi;
    return h('button', { class: 'gecis' + (g === gokGecisi() ? ' sec' : ''), stil: { '--c': u.renk }, 'data-bas': g.bas, onclick: () => uyduSec(g.norad, g) },
      h('i', {}, uyduIkon(g.norad)), h('b', {}, u.ad), h('span', { class: 'sa kalan' + (k < 3600 ? ' yakin' : '') }, k <= 0 ? 'şimdi' : kalan(k)),
      h('span', {}, `${gun(g.bas)} ${saat(g.bas)}, ${t('{0} dk', Math.round((g.son - g.bas) / 60))}`), h('span', { class: 'sa', title: 'En yüksek açı' }, `${g.el.toFixed(0)}°`));
  }));
  kutu.scrollTop = kaydir;
  cizilenGecis = gecisler.length;
}
// Her saniye listeyi baştan kurmak yerine yalnız geri sayımları yaz
let cizilenGecis = -1;
function sayaclariYaz() {
  const simdi = Date.now() / 1000;
  for (const b of $$('#gecisler .gecis[data-bas]')) {
    const k = +b.dataset.bas - simdi, s = b.querySelector('.kalan');
    s.textContent = k <= 0 ? t('şimdi') : kalan(k);
    s.classList.toggle('yakin', k < 3600);
  }
}

// ---------------------------------------------------------------- gökyüzü (kuzey yukarıda, merkez başucu)
const NS = 'http://www.w3.org/2000/svg';
const sv = (ad, oz, metin) => { const e = document.createElementNS(NS, ad); for (const k in oz) e.setAttribute(k, oz[k]); if (metin) e.textContent = metin; return e; };
const gokXY = (az, el) => { const r = 90 - Math.max(el, 0), a = az * Math.PI / 180; return [r * Math.sin(a), -r * Math.cos(a)]; };
const gokGecisi = () => seciliGecis ?? gecisler.find(g => g.norad === D.ayar.takip);

function gokCiz() {
  const s = $('#gok');
  s.replaceChildren(...[90, 60, 30].map(r => sv('circle', { r, fill: 'none', stroke: '#3b443d' })),
    sv('path', { d: 'M-90 0H90M0-90V90', stroke: '#2a302b' }),
    ...[[0, 0, -103], [90, 103, 0], [180, 0, 103], [270, -103, 0]].map(([az, x, y]) => sv('text', { x, y }, yon(az))));
  const g = gokGecisi();
  $('#gok-not').textContent = g ? `${saat(g.bas)} ${yon(g.az_bas)} → ${yon(g.az_son)} ${saat(g.son)}` : '';
  if (g) {
    const c = D.uydular[g.norad].renk, p = g.yol.map(([a, e]) => gokXY(a, e));
    s.append(sv('polyline', { points: p.map(x => x.join()).join(' '), fill: 'none', stroke: c, 'stroke-width': 2.5 }), sv('circle', { cx: p[0][0], cy: p[0][1], r: 3.5, fill: c }));
  }
  s.append(sv('circle', { id: 'gok-n', r: 6, fill: '#fff', stroke: '#0b0d0c', 'stroke-width': 2, visibility: 'hidden' }));
  gokNokta(canli[D.ayar.takip]);
}
function gokNokta(u) {
  const n = $('#gok-n');
  if (!n) return;
  if (!(u?.el > 0)) return n.setAttribute('visibility', 'hidden');
  const [x, y] = gokXY(u.az, u.el);
  n.setAttribute('visibility', 'visible'); n.setAttribute('cx', x); n.setAttribute('cy', y);
}

// ---------------------------------------------------------------- alarm
const duyuruldu = [];   // {norad, bas, tur}: geçiş saati yenilemede birkaç saniye oynayabilir
function ilkKez(g, tur) {
  if (duyuruldu.some(x => x.norad === g.norad && x.tur === tur && Math.abs(x.bas - g.bas) < 600)) return false;
  duyuruldu.push({ norad: g.norad, bas: g.bas, tur });
  return true;
}
let sesCtx = null;
addEventListener('pointerdown', () => { sesCtx ??= new AudioContext(); sesCtx.resume(); });  // tarayıcı sesi ilk tıklamadan sonra açar
const gece = () => { const s = new Date().getHours(); return D.ayar.gece_sessiz && (s >= 23 || s < 8); };
function bip() {
  if (D.masaustu || gece() || !D.ayar.alarm_ses || !sesCtx) return;   // masaüstünde sesi program çalar
  [0, .25, .5].forEach(g => {
    const o = sesCtx.createOscillator(), v = sesCtx.createGain(), t = sesCtx.currentTime + g;
    o.frequency.value = 880; v.gain.setValueAtTime(.15, t); v.gain.exponentialRampToValueAtTime(.001, t + .2);
    o.connect(v).connect(sesCtx.destination); o.start(t); o.stop(t + .2);
  });
}
function alarmBak() {
  const an = Date.now() / 1000;
  const izlenen = gecisler.filter(g => D.ayar.alarm_uydular.includes(g.norad));
  for (const g of izlenen) {
    const k = g.bas - an, ad = D.uydular[g.norad].ad;
    if (k > 0 && k <= D.ayar.alarm_dk * 60 && ilkKez(g, 'yakin')) {
      bip(); bildir(t('{0} {1} sonra {2} yönünden doğuyor, en fazla {3}°', ad, kalan(k), yon(g.az_bas), g.el.toFixed(0)), 'alarm', 15000);
    }
    if (k <= 0 && g.son > an && ilkKez(g, 'dogdu')) {
      bip(); bildir(t('{0} şu an görünüyor', ad), 'alarm', 10000);
      if (D.ayar.kule_oto && !$('[data-p=takip]').hidden) sayfaAc('kule');    // başka sayfada iş bölünmesin
    }
    anonsBak(g, ilkKez, D, gece() || !D.ayar.alarm_ses);
  }
  const s = izlenen.find(g => g.bas <= an && g.son > an), y = izlenen.find(g => g.bas > an && g.bas - an <= D.ayar.alarm_dk * 60);
  const b = $('#bant');
  b.hidden = !(s || y) || !$('[data-p=kule]').hidden;
  if (s) b.textContent = t('{0} görünüyor, batışa {1}', D.uydular[s.norad].ad, kalan(s.son - an));
  else if (y) b.textContent = t('{0} doğuşuna {1}', D.uydular[y.norad].ad, kalan(y.bas - an));
}

// ---------------------------------------------------------------- ayarlar
async function ayarKaydet(d) {
  await api('ayar', 'PUT', d);
  seciliGecis = null;
  await durumAl(); harita.evKoy(D.ayar); harita.yerAdlari(D.ayar.yer_adlari); await gecisAl(); await ayarSayfasi(); bildir(t('Ayarlar kaydedildi'));
}
function sehirSecici(degisince) {
  return h('select', { onchange: dene(async e => {
    const s = SEHIRLER[e.target.value];
    if (!s) return;
    if (degisince) degisince(s); else await ayarKaydet({ sehir: s.ad, enlem: s.enlem, boylam: s.boylam });
  }) }, h('option', { value: '' }, 'Şehir seç'), SEHIRLER.map((s, i) => h('option', { value: i, selected: s.ad === D.ayar.sehir, textContent: s.ad })));
}
// Maidenhead lokatöründen karenin ortası: dünyanın her yerinde geçerli
function lokatorCoz(m) {
  const k = /^([A-R])([A-R])(\d)(\d)(?:([A-X])([A-X]))?$/.exec(m.trim().toUpperCase());
  if (!k) return null;
  const s = (x, a) => x.charCodeAt(0) - a.charCodeAt(0);
  const alt = k[5] ? [(s(k[6], 'A') + .5) / 24, (s(k[5], 'A') + .5) / 12] : [.5, 1];
  return [s(k[2], 'A') * 10 + +k[4] + alt[0] - 90, s(k[1], 'A') * 20 + +k[3] * 2 + alt[1] - 180].map(x => +x.toFixed(4));
}
async function ayarSayfasi() {
  const { mikrofonlar } = await api('ses/liste');
  const a = D.ayar, f = h('form', { class: 'ayar-form' }), al = n => f.elements[n];
  const giris = (ad, etiket, oz = {}, tam = false) => h('label', { class: tam ? 'tam' : '' }, etiket, h('input', { ...oz, name: ad, value: a[ad] ?? '' }));
  const sayi = { type: 'number', step: 'any' };
  const lok = h('input', { value: D.lokator ?? '', placeholder: 'KN91ua', maxLength: 6, onchange: dene(async () => {
    const k = lokatorCoz(lok.value);
    if (!k) throw new Error(t('Lokatör geçersiz (örnek: KN91ua)'));
    [al('enlem').value, al('boylam').value] = k; f.dataset.sehir = '';
  }) });
  const dilSec = h('select', { onchange: dene(async () => { await api('ayar', 'PUT', { dil: dilSec.value }); location.reload(); }) },
    [['tr', 'Türkçe'], ['en', 'English']].map(([v, ad]) => h('option', { value: v, selected: ingilizce() === (v === 'en'), textContent: ad })));
  const temaSec = h('select', { onchange: dene(async () => { await api('ayar', 'PUT', { tema: temaSec.value }); location.reload(); }) },
    [['', 'Canlı (amber)'], ['klasik', 'Klasik (sade, resmi)']].map(([v, ad]) => h('option', { value: v, selected: (D.ayar.tema || '') === v }, ad)));
  const kutu = (ad, ...ic) => h('fieldset', { class: 'ayar-kutu' }, h('legend', {}, ad), ...ic);
  const isaret = (ad, yazi, tam = true) => h('label', { class: 'yan' + (tam ? ' tam' : '') }, h('input', { type: 'checkbox', name: ad, checked: a[ad] }), yazi);
  f.append(h('div', { class: 'ayar-izgara' },
    kutu('İstasyon',
      giris('cagri', 'Çağrı işaretin', {}, true),
      h('label', {}, 'Şehir', sehirSecici(s => { al('enlem').value = s.enlem; al('boylam').value = s.boylam; f.dataset.sehir = s.ad; })),
      h('label', {}, 'QTH lokatörü', lok),
      giris('enlem', 'Enlem', sayi), giris('boylam', 'Boylam', sayi), giris('rakim', 'Rakım (m)', sayi),
      h('label', {}, ' ', h('button', { class: 'dg', type: 'button', onclick: () => {
        sayfaAc('takip'); bildir(t('Haritada bulunduğun yere tıkla'), 'alarm', 8000);
        harita.tiklaBekle(dene(k => ayarKaydet({ sehir: '', enlem: +k.lat.toFixed(4), boylam: +k.lng.toFixed(4) })));
      } }, 'Haritadan seç'))),
    kutu('Geçiş ve alarm',
      giris('min_yukseklik', 'En az geçiş açısı (°)', sayi), giris('alarm_dk', 'Alarm kaç dk önce', sayi),
      isaret('alarm_ses', 'Sesli alarm', false), isaret('gece_sessiz', 'Gece sessiz (23.00 - 08.00)', false),
      isaret('sesli_anons', 'Geçişleri konuşarak haber ver'), isaret('kule_oto', 'Uydu doğunca Kule ekranını aç'),
        isaret('ucak_uyari', "Yenişehir'e inen ve kalkan uçağı haber ver"),
      ses() ? '' : h('p', { class: 'uyar tam' }, 'Bu bilgisayarda bu dilde konuşma sesi yok, anons çalmaz.'),
      h('div', { class: 'tam uydu-kutu' }, h('span', {}, 'Alarm verilecek uydular'), Object.entries(D.uydular).map(([n, u]) =>
        h('label', { class: 'yan' }, h('input', { type: 'checkbox', name: 'alarm_uydu', value: n, checked: a.alarm_uydular.includes(+n) }), h('span', { textContent: u.ad }))))),
    kutu('Görünüm ve ses',
      h('label', {}, 'Dil', dilSec), h('label', {}, 'Görünüm', temaSec),
      isaret('yer_adlari', 'Haritada yer adlarını göster (internet ister)'),
      h('label', { class: 'tam' }, 'Mikrofon', h('select', { name: 'mikrofon' }, h('option', { value: '' }, 'Sistem varsayılanı'), mikrofonlar.map(m => h('option', { value: m, selected: m === a.mikrofon, textContent: m })))),
      isaret('oto_kayit', 'Alarm verilen geçişleri mikrofondan kaydet'),
      h('label', { class: 'tam' }, 'aisstream.io anahtarı (gemi haritası için, ücretsiz)', h('input', { name: 'ais_anahtar', type: 'password', autocomplete: 'off', value: a.ais_anahtar, placeholder: t('Boş bırakılabilir') })))),
    h('div', { class: 'dugmeler' }, h('button', { class: 'dg ana' }, 'Kaydet')));
  f.addEventListener('submit', dene(async e => {
    e.preventDefault();
    const s = n => al(n).value === '' ? null : +al(n).value;
    const enlem = s('enlem'), boylam = s('boylam'), ayni = enlem === a.enlem && boylam === a.boylam;
    await ayarKaydet({ cagri: al('cagri').value, enlem, boylam, sehir: f.dataset.sehir ?? (ayni ? a.sehir : ''), rakim: s('rakim') ?? 0,
      min_yukseklik: s('min_yukseklik') ?? 10, alarm_dk: s('alarm_dk') ?? 5, alarm_ses: al('alarm_ses').checked, gece_sessiz: al('gece_sessiz').checked, yer_adlari: al('yer_adlari').checked,
      sesli_anons: al('sesli_anons').checked, kule_oto: al('kule_oto').checked, oto_kayit: al('oto_kayit').checked, mikrofon: al('mikrofon').value,
      ucak_uyari: al('ucak_uyari').checked, ais_anahtar: al('ais_anahtar').value.trim(),
      alarm_uydular: $$('[name=alarm_uydu]:checked', f).map(x => +x.value) });
  }));
  $('[data-p=ayarlar]').replaceChildren(h('h2', {}, 'Ayarlar'), h('p', { class: 'not' }, 'Konumun ve görüşmelerin yalnız bu bilgisayarda, veri klasöründe durur.'),
    f);
}
yenileyici.ayarlar = dene(ayarSayfasi);

// ---------------------------------------------------------------- telsiz
yenileyici.telsiz = dene(async () => {
  const p = await api('portlar');
  const usb = x => x.vid ? [x.vid, x.pid].map(v => v.toString(16).padStart(4, '0')).join(':') : '—';
  const portlar = h('div', {}, h('div', { class: 'bas' }, h('h3', {}, 'Seri portlar'), h('button', { class: 'dg kucuk', onclick: yenileyici.telsiz }, 'Portları yenile')),
    h('div', { class: 'tablo' }, p.length ? h('table', {}, h('thead', {}, h('tr', {}, ['Port', 'Cihaz', 'USB kimliği'].map(x => h('th', {}, x)))),
      h('tbody', {}, p.map(x => h('tr', {}, h('td', { class: 'm' }, x.port), h('td', {}, x.ad), h('td', { class: 'm' }, usb(x)))))) : h('p', { class: 'bos' }, 'Bağlı seri port yok.')));
  const ekler = [['SSTV', await sstvKutusu(() => sayfaAc('kayitlar'))], ['Yayılım', await tropoKutusu()], ['Bant planı', await bantKutusu()], ['Portlar', portlar]];
  const k = await telsizKutusu(ekler);
  const s = $('[data-p=telsiz]');
  s.classList.toggle('t-sayfa', !!k);
  s.replaceChildren(...(k ? [k] : [h('h2', {}, 'Telsiz'), ...ekler.map(e => e[1])]));
});

// ---------------------------------------------------------------- döngüler
async function gecisAl() {
  gecisler = await api('gecisler');
  const e = seciliGecis;
  if (e) seciliGecis = gecisler.find(g => g.norad === e.norad && Math.abs(g.bas - e.bas) < 120) ?? null;
  gecisCiz(); gokCiz();
}
let uyduSayisi = 0, tikZaman = 0;
async function tik() {
  try {
    canli = (await api('canli')).uydular;
    $('#h-sunucu').className = 'hap iyi';
    if (!document.hidden) { canliYaz(); kuleCiz(); }
    const n = Object.keys(canli).length;
    if (n > uyduSayisi) { await Promise.all([durumAl(), izAl(), gecisAl()]); uyduSayisi = n; }   // yörünge verisi yeni geldi
  } catch (e) { $('#h-sunucu').className = 'hap kotu'; console.warn(e); }
  clearTimeout(tikZaman);
  tikZaman = setTimeout(tik, document.hidden ? 5000 : 1000);     // gizliyken seyrek
}
function saniye() {
  const d = new Date(), an = d / 1000, once = gecisler.length;
  $('#saat-y').textContent = d.toLocaleTimeString(yerel());
  $('#saat-u').textContent = d.toISOString().slice(11, 19);
  gecisler = gecisler.filter(g => g.son > an);
  if (seciliGecis && seciliGecis.son <= an) seciliGecis = null;
  if (gecisler.length !== once) gokCiz();
  alarmBak();
  if (document.hidden) return;        // pencere gizli (tepside): çizim yok, alarm sürer
  if (!$('[data-p=telsiz]').hidden) telsizUydu({ D, canli, gecisler });
  kuleCiz();
  if (D.ayar.enlem === null || $('[data-p=takip]').hidden) return;
  // liste değiştiyse yeniden kur (fare üstündeyken değil: tıklama yarıda kalmasın), yoksa yalnız sayaçlar
  if (gecisler.length !== cizilenGecis && !$('#gecisler').matches(':hover, :focus-within')) gecisCiz();
  else sayaclariYaz();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) { clearTimeout(tikZaman); tik(); } });

{ const ilk = (await api('durum')).ayar; dilAyarla(ilk.dil); document.documentElement.dataset.tema = ilk.tema || ''; }
sayfayiCevir();
if (GRUPLAR.length) $$('#ray button[data-s]:not(.alt)').forEach((b, i) => { b.title = t('Kısayol: {0}', i + 1); });
await durumAl();
seciciDoldur(); harita.evKoy(D.ayar); harita.yerAdlari(D.ayar.yer_adlari); gecisCiz(); gokCiz();
yenileyici.defter = defterSayfasi($('[data-p=defter]'), D.modlar, () => sayfaAc('ayarlar'));
yenileyici.rehber = roleSayfasi($('[data-p=rehber]'));
yenileyici.roleler = dene(() => roleHaritasi(D.ayar));
ucakSayfasi(); aprsSayfasi(); gemiSayfasi();
yenileyici.kule = dene(async () => {
  kuleCiz(true);
  if (!GRUPLAR.length) return;                                   // telefonda telsiz ve canlı SSTV yok
  const [telsiz, sstv] = await Promise.all([telsizMini(() => sayfaAc('telsiz')), sstvKutusu(() => sayfaAc('kayitlar'))]);
  kuleTelsiz(telsiz, sstv);
});
yenileyici.kayitlar = kayitSayfasi($('[data-p=kayitlar]'));
yenileyici.rozetler = rozetSayfasi($('[data-p=rozetler]'));
yenileyici.kart = kartSayfasi($('[data-p=kart]'), () => D, () => sayfaAc('takip'));
const rozet = n => rozetBak(n).catch(e => console.warn(e));
kuleKur(() => ({ D, gecisler, canli, secili: seciliGecis, frekNo }), { sec: async g => { await uyduSec(g.norad, g); kuleCiz(true); }, sayfa: sayfaAc, rozet,
  yenile: async () => { await durumAl(); await Promise.all([izAl(), gecisAl()]); kuleCiz(true); } });
rozet(); setInterval(() => rozet(), 60000);
tik();
harita.geceCiz(); setInterval(harita.geceCiz, 60000);
setInterval(saniye, 1000);
setInterval(async () => { try { await durumAl(); await Promise.all([izAl(), gecisAl()]); } catch { /* sunucu kapalı: üst bar gösterir */ } }, 60000);
