// Kule: geçişi baştan sona yöneten ekran (radar, geri sayım, görüşme yardımcısı, ses kaydı).
import { $, $$, h, api, dene, bildir, saat, kalan, yon, frek, onayla } from './ortak.js';
import { t } from './dil.js';
import { ikon, uyduIkon } from './simge.js';
import { konus, adOku } from './anons.js';
import { otoUydu } from './telsiz.js';
import { qsoFrekans } from './qso.js';

const NS = 'http://www.w3.org/2000/svg';
const sv = (ad, oz, metin) => { const e = document.createElementNS(NS, ad); for (const k in oz) e.setAttribute(k, oz[k]); if (metin !== undefined) e.textContent = metin; return e; };
const xy = (az, el) => { const r = 90 - Math.max(el, 0), a = az * Math.PI / 180; return [r * Math.sin(a), -r * Math.cos(a)]; };
const HECE = { A: 'Alfa', B: 'Bravo', C: 'Charlie', D: 'Delta', E: 'Echo', F: 'Foxtrot', G: 'Golf', H: 'Hotel', I: 'India', J: 'Juliett', K: 'Kilo', L: 'Lima', M: 'Mike', N: 'November', O: 'Oscar', P: 'Papa', Q: 'Quebec', R: 'Romeo', S: 'Sierra', T: 'Tango', U: 'Uniform', V: 'Victor', W: 'Whiskey', X: 'X-ray', Y: 'Yankee', Z: 'Zulu',
  0: 'zero', 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine' };
const hecele = s => [...s.toUpperCase()].map(c => HECE[c] ?? '').filter(Boolean).join(' ');
const adimla = hz => (Math.round(hz / 5000) * 5 / 1000).toFixed(3);     // el telsizinde 5 kHz adım
const DOGUS = 1.000021;     // alçak uydu doğarken duyulan frekansın yaklaşık Doppler oranı

let S, cizilen = '', adimAnahtar = '', kayit = { ad: null, seviye: 0 };
const izlendi = new Set();
const acik = () => !$('[data-p=kule]').hidden;

/** kaynak: () => ({D, gecisler, canli, secili, frekNo}); eylem: {sec, sayfa, yenile, rozet} */
export function kuleKur(kaynak, eylem) {
  S = { kaynak, eylem };
  $('#k-genis').onclick = () => document.fullscreenElement ? document.exitFullscreen() : $('[data-p=kule]').requestFullscreen().catch(() => {});
  $('#k-kayit').onclick = dene(async () => {
    const g = hedef(), vardi = kayit.ad;
    kayit = await api('ses', 'POST', vardi ? { is: 'dur' } : { is: 'basla', uydu: g ? ad(g) : 'kayit' });
    kayitYaz();
    if (vardi) bildir(t('Kayıt saklandı'));
  });
  $('#k-tepe').onclick = dene(async () => {
    const g = hedef(), an = Date.now() / 1000;
    if (!g || !await onayla(t('{0} tam şu an en yüksek noktadaydı, öyle mi? Yörüngesi buna göre düzeltilecek.', ad(g)), t('Düzelt'))) return;
    const r = await api('duzelt', 'POST', { norad: g.norad, t: an });
    bildir(t('Yörünge düzeltildi: {0} sn', (r.fark > 0 ? '+' : '') + r.fark)); await S.eylem.yenile();
  });
  $('#k-sifirla').onclick = dene(async () => { const g = hedef(); if (g) { await api('duzelt/' + g.norad, 'DELETE'); await S.eylem.yenile(); } });
  $('#k-deftere').onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); S.eylem.sayfa('defter'); };
  kayitYaz();
  setInterval(() => { if ((acik() && !document.hidden) || kayit.ad) api('ses').then(d => { kayit = d; kayitYaz(); }).catch(() => {}); }, 1000);
}

// Sağdaki telsiz sütunu: telsizin ekranı, canlı SSTV ve hızlı defter. Dar pencerede rehberle sekmeli durur.
let telsizSutun = null, sonGecis = null;
export function kuleTelsiz(telsiz, sstv) {
  const kok = $('[data-p=kule]');
  if (!telsizSutun) {
    const sekme = h('div', { class: 'k-sekme t-psekme' }, [['Rehber', false], ['Telsiz ve defter', true]].map(([yazi, tel]) => h('button', { class: tel ? '' : 'acik', onclick: e => {
      kok.classList.toggle('tel-acik', tel);
      for (const b of sekme.children) b.classList.toggle('acik', b === e.currentTarget);
    } }, yazi)));
    telsizSutun = h('div', { class: 'k-tel' }, h('div', { id: 'k-tel-telsiz' }), h('div', { id: 'k-tel-sstv' }), hizliDefter());
    kok.append(telsizSutun, sekme);
    kok.classList.add('uclu');
  }
  $('#k-tel-telsiz').replaceChildren(telsiz);
  $('#k-tel-sstv').replaceChildren(sstv);
  kuleCiz();
}

// Çağrı işaretini yaz, Enter: uydu, saat ve frekans kendiliğinden dolar. Yalnız süren ya da yeni biten geçiş için.
function hizliDefter() {
  const f = h('form', { id: 'k-hizli', class: 'k-hizli' },
    h('div', { class: 'bas' }, h('h3', {}, 'Hızlı defter'), h('button', { class: 'dg kucuk', type: 'button', onclick: () => $('#k-deftere').click() }, 'Defteri aç')),
    h('div', { class: 'k-hizli-giris' }, h('input', { name: 'cagri', required: true, maxLength: 20, autocomplete: 'off', spellcheck: false, placeholder: t('Çağrı işareti'), 'aria-label': t('Çağrı işareti') }),
      h('input', { name: 'kare', maxLength: 12, autocomplete: 'off', spellcheck: false, placeholder: t('Kare'), 'aria-label': t('Kare') }), h('button', { class: 'dg ana' }, 'Kaydet')),
    h('p', { class: 'not', id: 'k-hizli-not' }));
  f.addEventListener('submit', dene(async e => {
    e.preventDefault();
    const b = defterBilgi(), al = n => f.elements[n], dugme = $('.ana', f);
    if (!b || dugme.disabled) return;
    const cagri = al('cagri').value.trim().toUpperCase();
    dugme.disabled = true;
    try { await api('kayit/qso', 'POST', { ...b, cagri, mod: 'FM', rst_g: '59', rst_a: '59', grid: al('kare').value }); }
    finally { dugme.disabled = false; }
    bildir(t('{0} deftere yazıldı', cagri));
    f.reset(); al('cagri').focus();
  }));
  return f;
}
// Uydu kanalının bilinen uplink ve downlink değerleri ayrı saklanır.
function defterBilgi() {
  const { D } = S.kaynak(), an = Date.now() / 1000;
  if (!sonGecis || an - sonGecis.son > 900) return null;
  const f = kanalSec(sonGecis);
  if (f?.mod !== 'FM') return null;
  return { ortam: 'rf', yayilim: 'SAT', uydu_adi: D.uydular[sonGecis.norad].ad,
    mhz: f.cikis_hz ? f.cikis_hz / 1e6 : null, alis_mhz: f.hz / 1e6 };
}
function hizliYaz() {
  const f = $('#k-hizli'); if (!f) return;
  const b = defterBilgi();
  for (const x of $$('.k-hizli-giris > *', f)) if (x.tagName === 'INPUT') x.disabled = !b;
  $('.ana', f).hidden = !b;
  $('#k-hizli-not').textContent = b ? t('{0} · {1} · RST 59. Saat kendiliğinden yazılır.', b.uydu_adi, qsoFrekans(b))
    : t('Uydu geçişi başlayınca açılır.');
}

// Otomatik kanal çalışıyorsa telsiz röle kanalındadır: ekran ve defter de onu göstersin
const kanalNo = g => {
  const { D, frekNo } = S.kaynak(), b = D.uydular[g.norad], role = b.inis.findIndex(f => f.cikis_hz);
  if (role >= 0 && otoUydu() === b.ad) return role;
  return g.norad === D.ayar.takip ? frekNo : g.norad === 25544 ? 1 : 0;      // ISS'in rölesi varsayılan, ses kanalı yalnız etkinlikte açık
};
const kanalSec = g => S.kaynak().D.uydular[g.norad].inis[kanalNo(g)];
const ad = g => S.kaynak().D.uydular[g.norad].ad;
// Süren ya da sıradaki geçiş; kullanıcı listeden birini seçtiyse o
function hedef() {
  const { D, gecisler, secili } = S.kaynak(), an = Date.now() / 1000;
  const izlenen = gecisler.filter(g => D.ayar.alarm_uydular.includes(g.norad));
  return gecisler.includes(secili) ? secili : izlenen.find(g => g.bas <= an && g.son > an) ?? izlenen[0] ?? gecisler[0];
}

export function kuleCiz(zorla) {
  if (!S || !acik()) return;
  const { D, canli, gecisler } = S.kaynak(), g = hedef(), kok = $('[data-p=kule]');
  if (g && g.bas <= Date.now() / 1000) sonGecis = g;
  hizliYaz();
  if (zorla) cizilen = adimAnahtar = '';
  kok.classList.toggle('bos-kule', !g);
  if (!g) {
    $('#k-ad').textContent = t('Geçiş yok'); $('#k-sayac').textContent = '--:--';
    $('#k-durum').textContent = t(D.ayar.enlem === null ? 'Önce Ayarlar sayfasından konumunu seç.' : 'Yörünge verisi bekleniyor. İnternet bağlantısı gerekli.');
    return;
  }
  const an = Date.now() / 1000, b = D.uydular[g.norad], suruyor = g.bas <= an, c = canli[g.norad];
  kok.style.setProperty('--c', b.renk);
  kok.classList.toggle('canli', suruyor);
  const anahtar = [g.norad, Math.round(g.bas), D.ayar.alarm_uydular].join();
  if (anahtar !== cizilen) { cizilen = anahtar; radarCiz(g); siradakiler(gecisler, g, D); $('#k-simge').replaceChildren(uyduIkon(g.norad)); }
  $('#k-ad').textContent = b.ad;
  $('#k-durum').textContent = suruyor ? t(an < g.tepe ? 'Yükseliyor' : 'Alçalıyor') : t('{0} doğuyor, {1} yönünden', saat(g.bas), yon(g.az_bas));
  $('#k-sayac').textContent = (suruyor ? '' : 'T−') + kalan(suruyor ? g.son - an : g.bas - an);
  $('#k-sayac-ad').textContent = t(suruyor ? 'batışa kalan' : 'doğuşa kalan');

  // radar üstünde uydu ve antenin yönü
  const gor = suruyor && c?.el > 0, m = $('#k-nokta'), yonAz = gor ? c.az : g.az_bas, [x, y] = xy(yonAz, gor ? c.el : 0);
  m.setAttribute('transform', `translate(${x} ${y})`); m.classList.toggle('bekler', !gor);
  const [ux, uy] = xy(yonAz, 0); $('#k-ibre').setAttribute('x2', ux); $('#k-ibre').setAttribute('y2', uy);
  $('#k-az').textContent = `${Math.round(yonAz)}° ${yon(yonAz)}`;
  $('#k-el').textContent = gor ? c.el.toFixed(0) + '°' : t('en çok {0}°', g.el.toFixed(0));
  $('#k-km').textContent = gor && c.km ? Math.round(c.km) + ' km' : '—';
  $('#k-ok').style.transform = `rotate(${yonAz}deg)`;
  $('#k-simdi').setAttribute('transform', `translate(${Math.min(1, Math.max(0, (an - g.bas) / (g.son - g.bas))) * 400} 0)`);

  const no = kanalNo(g), f = b.inis[no];
  const hz = gor && c.doppler ? c.doppler[no] : f.mod === 'FM' ? f.hz * DOGUS : f.hz, [p, q] = frek(hz);
  $('#k-frek').replaceChildren(p, h('small', {}, q));
  $('#k-telsiz').textContent = f.mod === 'FM' ? t(gor ? 'Telsize yaz: {0}' : 'Doğuşta yaz: {0}', adimla(hz)) : '';
  $('#k-mod').textContent = f.mod;
  $('#k-kanal').textContent = t(f.ad);
  $('#k-cikis').textContent = f.cikis ? t('Gönderme: {0}', t(f.cikis)) : t('Yalnız dinleme.');
  adimlar(g, f, an, D);

  // yörünge düzeltme: yalnız veri eskiyse anlamlı, taze veri elle basmaktan doğrudur
  const eski = an - (b.tle_t ?? 0) > 3 * 86400;
  $('#k-tepe').hidden = !(eski && suruyor && Math.abs(an - g.tepe) < 170);
  $('#k-sifirla').hidden = !b.duzeltme;
  $('#k-duz').textContent = b.duzeltme ? t('Yörünge düzeltmesi {0} sn', (b.duzeltme > 0 ? '+' : '') + b.duzeltme) : t(eski ? 'Yörünge verisi eskimiş. Geçiş sırasında düzeltebilirsin.' : 'Yörünge verisi taze.');

  // bir dakika izlenen geçiş rozete sayılır
  const iz = g.norad + ':' + Math.round(g.tepe / 1200);
  if (suruyor && an - g.bas > 60 && !document.hidden && !izlendi.has(iz)) { izlendi.add(iz); S.eylem.rozet(g.norad); }
}

function radarCiz(g) {
  const p = g.yol.map(([a, e]) => xy(a, e)), n = p.length - 1, el = [];
  for (let a = 0; a < 360; a += 10) { const u = a % 30 ? 92.5 : 95, s = Math.sin(a * Math.PI / 180), c = -Math.cos(a * Math.PI / 180); el.push(sv('line', { x1: 90 * s, y1: 90 * c, x2: u * s, y2: u * c, class: 'cizik' })); }
  for (const r of [90, 60, 30]) el.push(sv('circle', { r, class: 'halka' }));
  el.push(sv('path', { d: 'M-90 0H90M0-90V90', class: 'arti' }), sv('text', { x: 3, y: -64, class: 'derece' }, '30°'), sv('text', { x: 3, y: -34, class: 'derece' }, '60°'));
  for (const [a, x, y] of [[0, 0, -103], [90, 103, 0], [180, 0, 103], [270, -103, 0]]) el.push(sv('text', { x, y, class: 'yon' }, yon(a)));
  el.push(sv('line', { id: 'k-ibre', x1: 0, y1: 0, class: 'ibre' }), sv('polyline', { points: p.map(x => x.join()).join(' '), class: 'yol' }));
  // her dakikaya bir nokta
  for (let s = 60; s < g.son - g.bas; s += 60) {
    const k = s / (g.son - g.bas) * n, i = Math.floor(k), [x, y] = p[i].map((v, j) => v + (p[i + 1][j] - v) * (k - i));
    el.push(sv('circle', { cx: x, cy: y, r: 1.2, class: 'dk' }));
  }
  const uc = (i, yazi) => { const [x, y] = p[i]; return [sv('circle', { cx: x, cy: y, r: 3, class: 'uc' }), sv('text', { x: x * .8, y: y * .84 + (y > 0 ? -6 : 8), class: 'uc-yazi' }, yazi)]; };
  const nokta = sv('g', { id: 'k-nokta' });
  nokta.append(sv('circle', { r: 5, class: 'hale' }), sv('circle', { r: 4.2, class: 'ic-nokta' }));
  $('#k-radar').replaceChildren(...el, ...uc(0, `${t('doğuş')} ${saat(g.bas)}`), ...uc(n, `${t('batış')} ${saat(g.son)}`), nokta);

  // yükseklik eğrisi
  const e = g.yol.map(([, v], i) => `${i / n * 400},${88 - v * .8}`), tx = (g.tepe - g.bas) / (g.son - g.bas) * 400, ty = 88 - g.el * .8;
  const simdi = sv('g', { id: 'k-simdi' }); simdi.append(sv('line', { y1: 6, y2: 88, class: 'simdi' }));
  $('#k-profil').replaceChildren(sv('path', { d: `M0,88 L${e.join(' L')} L400,88Z`, class: 'alan' }), sv('polyline', { points: e.join(' '), class: 'yol' }), sv('path', { d: 'M0 88H400', class: 'arti' }),
    sv('circle', { cx: tx, cy: ty, r: 3, class: 'uc' }), sv('text', { x: tx, y: Math.max(ty - 8, 8), class: 'orta' }, `${g.el.toFixed(0)}°  ${saat(g.tepe)}`),
    sv('text', { x: 0, y: 99 }, saat(g.bas)), sv('text', { x: 400, y: 99, class: 'son' }, saat(g.son)), simdi);
}

function siradakiler(liste, g, D) {
  $('#k-sira').replaceChildren(...liste.filter(x => x !== g && D.ayar.alarm_uydular.includes(x.norad)).slice(0, 3).map(x =>
    h('button', { class: 'k-cip', stil: { '--c': D.uydular[x.norad].renk }, onclick: () => S.eylem.sec(x) }, uyduIkon(x.norad), h('b', { textContent: ad(x) }), h('span', { textContent: `${saat(x.bas)}  ${x.el.toFixed(0)}°` }))));
}

// Görüşme yardımcısı: o anda yapılacak iş açık, öbürleri kapalı görünür
function adimlar(g, f, an, D) {
  const role = !!f.cikis, cagri = D.ayar.cagri, kare = (D.lokator ?? '').slice(0, 4);
  const no = an < g.bas - 120 ? 0 : an < g.bas + 45 ? 1 : an < g.son - 45 ? 2 : 3;
  const anahtar = [g.norad, Math.round(g.bas), no, f.hz, cagri, kare].join();
  if (anahtar === adimAnahtar) return;
  adimAnahtar = anahtar;
  const A = f.mod !== 'FM' ? [
    ['pusula', 'Hazırlan', 'Hava görüntüsü için RTL-SDR gerekir. Telsizle yalnız yolunu izleyebilirsin.'],
    ['goz', 'Doğuyor', t('{0} yönüne bak.', yon(g.az_bas))], ['dalga', 'Geçiş sürüyor', 'Radardaki noktayı izle.'], ['bayrak', 'Bitti', 'Geçiş tamam.'],
  ] : [
    ['pusula', 'Hazırlan', t('Açık bir yere çık, {0} yönünü bul. Susturucuyu (SQL) 0 yap.', yon(g.az_bas))],
    ['kulaklik', 'Dinle', t('Anteni {0} yönüne çevir ve telsize {1} yaz. Ses gelince anteni oynatıp en iyisini bul.', yon(g.az_bas), adimla(f.hz * DOGUS))],
    role ? ['konus', 'Çağır', 'Boşluk bekle, kısa konuş.'] : ['dalga', 'Dinlemeye devam', 'Anteni radardaki noktaya çevir, frekansı büyük rakama göre düşür.'],
    role ? ['defter', 'Deftere yaz', 'Çağrı işaretini ve kareyi unutmadan kaydet.'] : ['bayrak', 'Bitti', 'Duyduklarını deftere yazabilirsin.'],
  ];
  $('#k-adim').replaceChildren(...A.map(([i, bas, metin], k) => h('li', { class: k === no ? 'su-an' : k < no ? 'gecti' : '' }, ikon(k < no ? 'tamam' : i), h('div', {}, h('b', {}, bas), h('p', {}, metin),
    k === 2 && role && (cagri ? h('div', { class: 'soz' }, h('span', {}, 'Şunu söyle'), h('q', { textContent: hecele(cagri) + (kare ? ', ' + hecele(kare) : '') }),
      h('span', {}, 'Cevap gelirse'), h('q', { textContent: `You're five nine${kare ? ', grid ' + hecele(kare) : ''}. 73!` })) : h('p', { class: 'uyar' }, 'Çağrı işaretini Ayarlar sayfasından gir.')),
    k === 2 && role && h('p', { class: 'kucuk-not' }, 'Önce uydunun açık olduğunu doğrula. Kendi sesini duymak için kulaklık tak.')))));
}

function kayitYaz() {
  const b = $('#k-kayit');
  b.classList.toggle('kayitta', !!kayit.ad);
  b.lastElementChild.textContent = t(kayit.ad ? 'Kaydı durdur' : 'Kaydı başlat');
  $('#k-ses').textContent = kayit.ad ? kalan(Date.now() / 1000 - kayit.bas) : t(kayit.hata || 'Bilgisayarın mikrofonundan');
  $('#k-seviye').style.width = Math.min(100, Math.sqrt(kayit.seviye) * 100) + '%';
}

// Konuşarak haber verme: alarm döngüsünden çağrılır
const YONLER = { K: 'kuzey', KD: 'kuzeydoğu', D: 'doğu', GD: 'güneydoğu', G: 'güney', GB: 'güneybatı', B: 'batı', KB: 'kuzeybatı', N: 'north', NE: 'northeast', E: 'east', SE: 'southeast', S: 'south', SW: 'southwest', W: 'west', NW: 'northwest' };
export function anonsBak(g, ilkKez, D, sessiz) {
  if (!D.ayar.sesli_anons || sessiz) return;
  const an = Date.now() / 1000, k = g.bas - an, b = adOku(D.uydular[g.norad].ad);
  const ilk = tur => ilkKez(g, 'anons-' + tur);
  if (k > 60 && k <= D.ayar.alarm_dk * 60 && ilk('yakin')) konus(t('{0} {1} dakika sonra geliyor. {2} yönüne dön.', b, Math.round(k / 60), YONLER[yon(g.az_bas)]));
  else if (k > 10 && k <= 60 && ilk('dakika')) konus(t('{0} bir dakika sonra doğuyor.', b));
  else if (k <= 0 && k > -30 && ilk('dogdu')) konus(t('{0} doğdu. Dinlemeye başla.', b));
  else if (Math.abs(an - g.tepe) < 15 && ilk('tepe')) konus(t('{0} en yüksek noktada.', b));
  else if (g.son - an < 60 && g.son - an > 20 && ilk('son')) konus(t('Son bir dakika.'));
}
