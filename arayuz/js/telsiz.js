// Telsiz ekranı: USB'den bağlı telsizin ekranını gösterir, tuşlarına basar (F4HWN yazılımı).
import { $, h, api, dene, gun, saat, kalan, yon, bildir } from './ortak.js';
import { t, yerel } from './dil.js';

const TUSLAR = [['menu', 'M'], ['yukari', '▲'], ['asagi', '▼'], ['cikis', 'EXIT'], ['1', '1'], ['2', '2'], ['3', '3'], ['yildiz', '*'],
  ['4', '4'], ['5', '5'], ['6', '6'], ['0', '0'], ['7', '7'], ['8', '8'], ['9', '9'], ['f', 'F']];
const KLAVYE = { Enter: 'menu', Escape: 'cikis', ArrowUp: 'yukari', ArrowDown: 'asagi', ArrowLeft: 'asagi', ArrowRight: 'yukari', '*': 'yildiz', '#': 'f', f: 'f', F: 'f' };
const UZUN_MS = 500;
let kanalListesi = null, uyduAnahtar = '';
let kutu = null, mini = null, acik = false, d = null, kare = -1, kayitNo = -1, zaman = 0, okunuyor = false, otoBekle = false;

const bas = dene((tus, uzun) => api('telsiz', 'POST', { is: 'tus', tus, uzun }));

function tusDugmesi(ad, yazi, sinif = '') {
  let bekle = 0;
  const birak = () => { clearTimeout(bekle); bekle = 0; };
  return h('button', { class: 'dg ' + sinif, disabled: true, 'data-tus': ad,
    onpointerdown: e => { if (e.button === 0) { birak(); bekle = setTimeout(() => { bekle = 0; bas(ad, true); }, UZUN_MS); } },
    onpointerup: () => { if (bekle) { birak(); bas(ad, false); } },
    onpointerleave: birak, onpointercancel: birak, oncontextmenu: e => e.preventDefault(),
    onclick: e => { if (e.detail === 0) bas(ad, false); } }, yazi);      // klavyeyle (Enter/boşluk) basıldı
}

const baglanDegis = dene(async () => { d = await api('telsiz', 'POST', { is: d?.acik ? 'kes' : 'baglan' }); ciz(); });
const kilitKutusu = () => h('div', { class: 't-kilit', hidden: true }, h('span', {}, 'Telsizin tuşları kilitli.'),
  h('button', { class: 'dg kucuk', onclick: dene(async () => { d = await api('telsiz', 'POST', { is: 'kilit_ac' }); ciz(); }) }, 'Kilidi aç'));
const otoKutusu = () => h('div', { class: 't-oto' }, h('label', { class: 'yan' }, h('input', { type: 'checkbox', class: 't-oto-tik', onchange: otoDegis }), 'Uydu geçişinde kanalı otomatik değiştir'),
  h('div', { class: 'hap t-oto-durum' }, h('i'), h('span')));

function kur() {
  const cv = h('canvas', { width: 128, height: 64, tabIndex: 0, role: 'img', 'aria-label': t('Telsizin ekranı'), onclick: () => cv.focus(), onkeydown: e => {
    const ad = /^[0-9]$/.test(e.key) ? e.key : KLAVYE[e.key];
    if (!ad || e.ctrlKey || e.altKey || e.metaKey || e.repeat || !d?.bagli) return;
    e.preventDefault(); bas(ad, e.shiftKey && e.key !== '*' && e.key !== 'F');
  } });
  const panel = h('div', { class: 't-panel' }, h('div', { class: 't-psekme', id: 't-psekme' }), h('div', { class: 't-pic', id: 't-pic' }));
  kanalPanel = h('div', {},
    h('div', { id: 't-kayit-kutu', hidden: true }, h('div', { class: 'bas' }, h('h3', {}, 'Sinyal kaydı')), h('div', { id: 't-kayit' })),
    h('div', { class: 'bas' }, h('h3', {}, 'Kanal listesi'), h('em', { id: 't-kanal-say' }), h('button', { class: 'dg kucuk', id: 't-oku', onclick: kanalOku }, 'Kanalları oku')),
    h('div', { id: 't-kanallar' }));
  return h('div', { class: 't-kutu' },
    h('div', { class: 't-sol' },
      h('div', { class: 'bas' }, h('h3', {}, 'Telsiz ekranı'), h('div', { class: 'hap t-durum' }, h('i'), h('span')),
        h('button', { class: 'dg ana t-baglan', onclick: baglanDegis }, 'Bağlan')),
      h('div', { class: 't-govde' },
        h('div', { class: 't-ekran kapali' }, cv, h('div', { class: 't-isik' }), kilitKutusu()),
        h('div', { class: 't-tus', role: 'group', 'aria-label': t('Telsizin tuşları') }, tusDugmesi('yan1', 'S1', 'genis'), tusDugmesi('yan2', 'S2', 'genis'), TUSLAR.map(x => tusDugmesi(...x)))),
      h('details', { class: 't-bilgi' }, h('summary', {}, 'Kullanım ve güvenlik'),
        h('p', { class: 'not' }, 'Uzun basmak için tuşu basılı tut. Ekrana tıklarsan klavyeyi de kullanabilirsin: rakamlar, Enter (M), Esc, oklar, * ve F.'),
        h('p', { class: 'not' }, 'Buradan PTT\'ye basılamaz. Ama yayın yapan uygulamalar (Beacon, APRS TX, SSTV, CW) ve PTT ya da 1750 Hz atanmış yan tuşlar (S1, S2) yayın başlatabilir; kullanırken anten takılı olsun ve frekansa dikkat et.'),
        h('p', { class: 'not' }, 'F4HWN Fusion yazılımlı Quansheng UV-K1 / UV-K5 V3 içindir. Bağlıyken CHIRP ve UV Studio telsizi göremez; önce bağlantıyı kes.'),
        h('p', { class: 'not' }, 'Otomatik kanal: uydu doğmadan az önce ilk kanala, geçerken Doppler\'e göre sıradaki kanala geçer; bitince eski kanalına döner. Yalnız röle çalışan uydular ve alarm verdiklerin içindir. Telsiz ana ekranda ve kanal modunda kalsın. Sen konuşurken kanal değişmez; yayını yalnız sen başlatırsın.'))),
    h('div', { class: 't-sag' },
      h('div', { class: 't-uydu', id: 't-uydu' }),
      otoKutusu(),
      panel));
}

// Kule'deki küçük telsiz: aynı bağlantı, ekran, kanal okları ve otomatik kanal
function miniKur(sayfayiAc) {
  return h('div', { class: 't-mini' },
    h('div', { class: 'bas' }, h('h3', {}, 'Telsiz'), h('div', { class: 'hap t-durum' }, h('i'), h('span')), h('button', { class: 'dg kucuk ana t-baglan', onclick: baglanDegis }, 'Bağlan')),
    h('div', { class: 't-ekran kapali' }, h('canvas', { width: 128, height: 64, role: 'img', 'aria-label': t('Telsizin ekranı'), title: t('Telsiz sayfasını aç'), onclick: sayfayiAc }), kilitKutusu()),
    h('div', { class: 't-mini-alt' }, tusDugmesi('asagi', '▼'), tusDugmesi('yukari', '▲'), h('div', { class: 't-isik' })),
    otoKutusu());
}

// sağ alttaki sekmeli pano: Kanallar her zaman, ötekiler sayfa her açıldığında yeniden kurulur
let kanalPanel = null, panoSecili = 'Kanallar';
function panoKur(ekler) {
  const hepsi = [['Kanallar', kanalPanel], ...ekler];
  if (!hepsi.some(([ad]) => ad === panoSecili)) panoSecili = 'Kanallar';
  const goster = () => {
    $('#t-psekme', kutu).replaceChildren(...hepsi.map(([ad]) => h('button', { class: ad === panoSecili ? 'acik' : '', onclick: () => { panoSecili = ad; goster(); } }, ad)));
    $('#t-pic', kutu).replaceChildren(hepsi.find(([ad]) => ad === panoSecili)[1]);
  };
  goster();
}

const mhz = hz => (hz / 1e6).toFixed(5).replace(/0{1,2}$/, '');
const tablo = (baslik, satirlar) => h('div', { class: 'tablo t-liste' }, h('table', {}, h('thead', {}, h('tr', {}, baslik.map(x => h('th', {}, x)))),
  h('tbody', {}, satirlar.map(s => h('tr', { class: (s.sinif ?? '') + (s.no ? ' t-gec' : ''), title: s.no ? 'Tıkla: telsiz bu kanala geçsin' : '', onclick: s.no ? () => { if (d?.bagli) kanalaGec(s.no); } : null }, s.map(x => h('td', { class: 'm', textContent: x })))))));

function kayitCiz(k) {
  $('#t-kayit-kutu', kanalPanel).hidden = !k.acik;       // telsizde bir tuşa "RF LOG" atanmamışsa kayıt tutulmaz
  if (!k.acik) return;
  const hepsi = [...(k.suren ? [k.suren] : []), ...k.satirlar];
  $('#t-kayit', kanalPanel).replaceChildren(...(!hepsi.length ? [h('p', { class: 'not' }, 'Henüz sinyal yok. Telsiz bir şey duyunca buraya yazılır.')]
      : [tablo(['Saat', 'Frekans', 'Kanal', 'Süre', 'Sinyal', 'Pil'], hepsi.map(x => Object.assign([
        x === k.suren ? t('şimdi') : x.t ? new Date(x.t * 1000).toLocaleTimeString(yerel()) : t('önce'), mhz(x.hz), x.kanal ? `${x.kanal} ${x.ad}` : '—', t('{0} sn', x.sure),
        x.gonderme ? 'TX ' + t(x.guc ?? '') : x.s === null ? '—' : `S${x.s}${x.db ? '+' + x.db : ''}`, x.volt ? x.volt.toFixed(2) + ' V' : '—'],
      { sinif: x.gonderme ? 't-tx' : x === k.suren ? 't-suren' : '' }))),
      h('p', { class: 'not' }, 'Saat, sinyal geldiğinde program bağlıysa yazılır; telsiz saati bilmez.')]));
}

function kanalCiz(l) {
  kanalListesi = l;
  uyduAnahtar = '';
  $('#t-kanal-say', kanalPanel).textContent = l ? t('{0} kanal', l.length) : '';
  $('#t-oku', kanalPanel).textContent = t(l ? 'Yeniden oku' : 'Kanalları oku');
  $('#t-kanallar', kanalPanel).replaceChildren(!l ? h('p', { class: 'not' }, 'Telsizdeki kanalları görmek için oku. Yalnız okunur, telsize bir şey yazılmaz.')
    : !l.length ? h('p', { class: 'not' }, 'Telsizde kayıtlı kanal yok.')
      : tablo(['No', 'Adı', 'Alma (MHz)', 'Gönderme (MHz)', 'Mod', 'Ton', 'Güç'], l.map(k =>
        Object.assign([k.no, k.ad || '—', mhz(k.hz), k.tx_hz === null ? t('Kapalı (kilitli)') : mhz(k.tx_hz), k.mod, k.ton || '—', t(k.guc)], { no: k.no }))));
}
const kanalaGec = dene(async no => {
  d = await api('telsiz', 'POST', { is: 'kanal', no }); ciz();
  bildir(t('Telsiz {0}. kanala geçiyor', no));
});
const otoDegis = dene(async e => {
  const k = e.target;
  k.disabled = otoBekle = true;
  try { d = await api('telsiz', 'POST', { is: 'oto', acik: k.checked }); }
  finally { otoBekle = false; k.checked = !!d?.oto?.acik; ciz(); }
});
function otoCiz(o, yer) {
  const k = $('.t-oto-tik', yer), e = $('.t-oto-durum', yer);
  if (!otoBekle) { k.checked = o.acik; k.disabled = !d.bagli && !o.acik; }
  e.className = 'hap t-oto-durum ' + (o.hata ? 'kotu' : o.uyari ? 'uyari' : o.acik ? 'iyi' : '');
  e.hidden = !(o.acik || o.hata || otoBekle);
  $('span', e).textContent = otoBekle ? t('Telsiz okunuyor…') : o.hata ? t(o.hata) : o.uydu ? t('{0} için kanal {1}', o.uydu, `${o.kanal.no} ${o.kanal.ad}`)
    : (o.sonraki ? t('Sıradaki: {0}, {1}', o.sonraki.ad, `${gun(o.sonraki.bas)} ${saat(o.sonraki.bas)}`) : t('Yakında uygun geçiş yok')) + (o.uyari ? ' · ' + t(o.uyari) : '');
}
// ---------------------------------------------------------------- uydu geçişi (Kule'nin özeti)
const roleNo = u => Math.max(0, u.inis.findIndex(f => f.cikis_hz));
function uygunKanal(f, hz) {
  const l = (kanalListesi ?? []).filter(k => k.tx_hz === f.cikis_hz && k.ton === f.ton && Math.abs(k.hz - f.hz) <= 15000);
  return l.length ? l.reduce((a, b) => Math.abs(b.hz - hz) < Math.abs(a.hz - hz) ? b : a) : null;
}
// küçük gökyüzü dairesi (Kule'nin radarı): dış halka ufuk, merkez tepe; yol, doğuş noktası ve uydunun yeri
const NS = 'http://www.w3.org/2000/svg';
const sv = (ad, oz, metin) => { const e = document.createElementNS(NS, ad); for (const k in oz) e.setAttribute(k, oz[k]); if (metin !== undefined) e.textContent = metin; return e; };
const xy = (az, el) => { const r = (90 - Math.max(el, 0)) / 90 * 80, a = az * Math.PI / 180; return [r * Math.sin(a), -r * Math.cos(a)].map(v => v.toFixed(1)); };
function gokyuzu(g, c, renk, simdi) {
  const s = sv('svg', { viewBox: '-100 -100 200 200', class: 't-gok', role: 'img', 'aria-label': t('Gökyüzü') });
  s.style.setProperty('--c', renk);
  for (const r of [80, 53.3, 26.7]) s.append(sv('circle', { r, class: 'halka' }));
  s.append(sv('path', { d: 'M-80 0H80M0-80V80', class: 'arti' }));
  for (const [a, x, y] of [[0, 0, -86], [90, 90, 4], [180, 0, 96], [270, -90, 4]]) s.append(sv('text', { x, y, class: 'yon' }, yon(a)));
  if (g.yol?.length) {
    s.append(sv('polyline', { points: g.yol.map(([a, e]) => xy(a, e).join()).join(' '), class: 'yol' }));
    const [bx, by] = xy(...g.yol[0]);
    s.append(sv('circle', { cx: bx, cy: by, r: 5, class: 'bas' }));
  }
  if (simdi && c?.el !== undefined && c.el >= 0) { const [x, y] = xy(c.az, c.el); s.append(sv('circle', { cx: x, cy: y, r: 8, class: 'uydu' })); }
  return s;
}

export function telsizUydu({ D, canli, gecisler }) {
  if (!kutu || !D) return;
  const an = Date.now() / 1000, izle = n => D.ayar.alarm_uydular.includes(n) || n === D.ayar.takip;
  const g = gecisler.find(x => izle(x.norad) && x.son > an);
  const yer = $('#t-uydu', kutu);
  if (!g) { if (uyduAnahtar !== 'yok') { uyduAnahtar = 'yok'; yer.replaceChildren(h('p', { class: 'not' }, D.ayar.enlem === null ? 'Uydu geçişleri için Ayarlar\'dan konumunu gir.' : '48 saat içinde uygun geçiş yok.')); } return; }
  const u = D.uydular[g.norad], c = canli[g.norad], i = roleNo(u), f = u.inis[i], simdi = g.bas <= an;
  const hz = simdi && c?.doppler ? c.doppler[i] : f.hz, k = uygunKanal(f, hz);
  const anahtar = [g.norad, g.bas, simdi, k?.no, Math.round(hz / 100), Math.round(c?.el ?? 0), Math.round(an)].join();
  if (anahtar === uyduAnahtar) return;
  uyduAnahtar = anahtar;
  yer.replaceChildren(
    h('div', { class: 't-uydu-bas', stil: { '--c': u.renk } }, h('i'), h('b', { textContent: u.ad }),
      h('span', { class: 'mono' + (simdi ? ' yakin' : '') }, simdi ? t('batışa {0}', kalan(g.son - an)) : t('doğuşa {0}', kalan(g.bas - an)))),
    h('div', { class: 't-uydu-govde' }, h('div', { class: 't-uydu-ic' },
      simdi && c?.el !== undefined ? h('span', {}, t('Şimdi {0}°, {1}', c.el.toFixed(0), `${c.az.toFixed(0)}° ${yon(c.az)}`))
        : h('span', {}, t('{0} {1}, {2} yönünden doğar, en fazla {3}°', gun(g.bas), saat(g.bas), yon(g.az_bas), g.el.toFixed(0))),
      h('span', {}, t('Dinle: {0} MHz', (hz / 1e6).toFixed(4)) + (simdi ? ` (Doppler ${((hz - f.hz) / 1000).toFixed(1)} kHz)` : '')),
      f.cikis ? h('span', {}, t('Gönder: {0}', t(f.cikis))) : h('span', {}, 'Yalnız dinleme.'),
      !f.cikis_hz ? '' : k ? h('span', { class: 't-oneri' }, t('Kanal: {0}', `${k.no} ${k.ad}`),
        d?.bagli && !d?.oto?.acik ? h('button', { class: 'dg kucuk', onclick: () => kanalaGec(k.no) }, 'Bu kanala geç') : '')
        : h('span', { class: 'not' }, kanalListesi ? 'Telsizde bu uydu için kanal yok.' : 'Hangi kanala geçileceğini görmek için kanalları oku.')),
      gokyuzu(g, c, u.renk, simdi)));
}

const kanalOku = dene(async () => {
  const b = $('#t-oku', kanalPanel);
  b.disabled = okunuyor = true; b.textContent = t('Okunuyor…');
  try { kanalCiz((await api('telsiz/kanallar', 'POST', {})).kanallar); }
  catch (e) { b.textContent = t('Kanalları oku'); throw e; }
  finally { okunuyor = false; b.disabled = !d?.bagli; }
});

export async function telsizKutusu(ekler = []) {
  if (!await hazirla()) return '';      // telefon sürümünde bu bölüm yok
  panoKur(ekler);
  ciz();
  return kutu;
}
async function hazirla() {
  try { d = await api('telsiz'); } catch { return false; }
  if (!kutu) { kutu = kur(); kanalCiz((await api('telsiz/kanallar')).kanallar); }
  return true;
}
// Otomatik kanalın şu an izlediği uydu (telsiz onun röle kanalında)
export const otoUydu = () => d?.bagli && d.oto?.acik ? d.oto.uydu : null;
export async function telsizMini(sayfayiAc) {
  if (!await hazirla()) return '';
  mini ??= miniKur(sayfayiAc);
  ciz();
  return mini;
}
export function telsizSayfaDegisti(s) {
  const once = acik;
  acik = s === 'telsiz' || s === 'kule';
  if (acik && !once) dongu();
}

async function dongu() {
  clearTimeout(zaman);
  if (!acik) return;
  if (kutu && d?.acik && !document.hidden) {
    try { d = await api(`telsiz?kare=${kare}&kayit=${kayitNo}`); ciz(); } catch { /* sunucu durumu üst barda görünür */ }
  }
  clearTimeout(zaman);
  zaman = setTimeout(dongu, d?.acik ? 150 : 500);
}

const yerler = () => [kutu, mini].filter(Boolean);
function ekranCiz(b64) {
  const b = atob(b64), r = new ImageData(128, 64);
  for (let i = 0; i < 8192; i++) {
    const dolu = b.charCodeAt(i >> 3) >> (i & 7) & 1;
    r.data.set(dolu ? [28, 19, 0, 255] : [255, 176, 0, 255], i * 4);
  }
  for (const yer of yerler()) $('canvas', yer).getContext('2d').putImageData(r, 0, 0);
}

function ciz() {
  if (d.ekran) { ekranCiz(d.ekran); kare = d.kare; }
  if (d.kayit) { kayitCiz(d.kayit); kayitNo = d.kayit_no; }
  $('#t-oku', kanalPanel).disabled = okunuyor || !d.bagli;
  for (const yer of yerler()) {
    otoCiz(d.oto, yer);
    $('.t-kilit', yer).hidden = !d.kilit;
    $('.t-durum', yer).className = 'hap t-durum ' + (d.bagli ? 'iyi' : d.hata ? 'kotu' : d.acik ? 'uyari' : '');
    $('.t-durum span', yer).textContent = d.bagli ? t('Bağlı · {0}', d.port) : t(d.hata || (d.acik ? 'Bağlanıyor…' : 'Bağlı değil'));
    const b = $('.t-baglan', yer);
    b.textContent = t(d.acik ? 'Bağlantıyı kes' : 'Bağlan'); b.classList.toggle('ana', !d.acik);
    $('.t-ekran', yer).classList.toggle('kapali', !d.bagli);
    const isik = $('.t-isik', yer);
    isik.className = 't-isik' + (d.gonderiyor ? ' gonder' : d.aliyor ? ' al' : '');
    isik.textContent = d.gonderiyor ? t('GÖNDERİYOR') : d.aliyor ? t('ALIYOR') : d.uyku ? t('Telsiz uykuda') : '';
    for (const x of yer.querySelectorAll('[data-tus]')) x.disabled = !d.bagli;
  }
}
