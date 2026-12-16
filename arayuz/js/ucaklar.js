// Uçak ekranı: USB alıcı yönetimi ve uçak listesi. Uçaklar ortak haritada çizilir.
import { $, h, api, dene } from './ortak.js';
import { t, yerel } from './dil.js';
import * as harita from './harita.js';
import { kart } from './ucakbilgi.js';

let durum = null, usb, secili = null, acik = false, meydanListe = [];
const MOD = [['kapali', 'Kapalı'], ['internet', 'İnternet'], ['alici', 'USB alıcı'], ['deneme', 'Deneme']];

export function ucakSayfasi() {
  $('#u-mod').replaceChildren(...MOD.map(([m, ad]) => h('button', { 'data-m': m, onclick: dene(async () => { await api('adsb', 'POST', { mod: m }); secili = null; await al(); }) }, ad)));
  $('#u-usb').onclick = usbBak;
  meydanlar();
  renkCizelgesi();
  al(); setInterval(() => { if (!document.hidden && (acik || (durum && durum.mod !== 'kapali'))) al(); }, 1000);
}
// İrtifa renk çizelgesi: haritadaki renklerle aynı işlevden üretilir (tema değişince de doğru kalır)
function renkCizelgesi() {
  const dur = [0, 5000, 10000, 15000, 20000, 25000, 30000, 35000, 40000].map(ft => `${harita.irtifaRenk(ft)} ${ft / 400}%`);
  const isaret = [[0, '0'], [10000, '10.000'], [20000, '20.000'], [30000, '30.000'], [40000, '40.000+']];
  $('#u-renk').replaceChildren(
    h('div', { class: 'renk-bas' }, h('b', {}, 'İrtifa renkleri'), h('span', {}, 'feet (1 ft ≈ 0,3 m)')),
    h('div', { class: 'renk-serit', stil: { background: `linear-gradient(90deg, ${dur.join(', ')})` } }),
    h('div', { class: 'renk-olcek' }, ...isaret.map(([ft, ad]) => h('span', { stil: { left: ft / 400 + '%' } }, ad))),
    h('div', { class: 'renk-acik' },
      h('div', {}, h('i', { stil: { background: harita.irtifaRenk(2000) } }), t('0–5.000 ft: iniyor ya da kalkıyor. Telsizde en iyi bunlar duyulur.')),
      h('div', {}, h('i', { stil: { background: harita.irtifaRenk(15000) } }), t('5.000–25.000 ft: tırmanıyor ya da alçalıyor.')),
      h('div', {}, h('i', { stil: { background: harita.irtifaRenk(37000) } }), t('25.000 ft üstü: seyir irtifasında, üstümüzden geçiyor.')),
      h('div', {}, h('i', { stil: { background: harita.irtifaRenk(undefined) } }), t('Gri: irtifa bilinmiyor ya da yerde.'))));
}

export function sayfaDegisti(s) {
  acik = s === 'ucaklar';
  if (acik) renkCizelgesi();
  harita.meydanGoster(acik);
  if (acik) { al(); if (usb === undefined) usbBak(); }
}

// Rehberde Yenişehir dışındaki havalimanları (DHMİ AIP), uzaklığıyla
async function meydanlar() {
  try {
    const hepsi = await api('havalimanlari'), l = hepsi.filter(m => m.icao !== 'LTBR');
    meydanListe = hepsi;
    harita.meydanlariCiz(hepsi, 55);
    const satir = m => h('tr', {}, h('td', { class: 'mono' }, ...m.frekans.map(([f]) => h('div', {}, f.toFixed(3)))),
      h('td', {}, h('b', {}, m.ad), m.km === null ? '' : ` · ${m.km} km`, h('br'), m.frekans.map(([, ad]) => t(ad)).join(' · ')));
    $('#u-meydanlar').replaceChildren(h('h4', {}, 'Diğer havalimanları'), h('table', { class: 'dinle-tablo' }, ...l.map(satir)),
      h('p', { class: 'not' }, 'Uzak meydanlarda kulenin sesi ulaşmaz; havadaki pilotu duyarsın. ATIS sürekli yayın yapar, menzil denemesi için iyidir.'));
  } catch { /* rehber durağan tabloyla kalır */ }
}
const usbBak = dene(async () => { usb = undefined; ciz(); usb = (await api('adsb/usb')).takili; ciz(); });
async function al() {
  try { durum = await api('adsb'); ciz(); } catch { /* sunucu durumu üst barda görünür */ }
}
function sec(hex, git) {
  secili = secili === hex && !git ? null : hex;
  const u = durum.ucaklar.find(x => x.hex === hex);
  if (git && u?.enlem !== undefined) harita.odakla(u.enlem, u.boylam);
  ciz();
}

// İnternet verisi 10-15 sn'de bir gelir; arada uçağı hızı ve yönüyle ilerletiriz (en çok 60 sn, yerdekiler hariç).
const R = 6371;
export function tahmin(u, sn = u.once) {
  if (u.enlem === undefined || !u.hiz_kt || u.yon === undefined || u.yerde || !(sn > 0)) return u;
  const yol = u.hiz_kt * 1.852 / 3600 * Math.min(sn, 60) / R, y = u.yon * Math.PI / 180;
  const e1 = u.enlem * Math.PI / 180, b1 = u.boylam * Math.PI / 180;
  const e2 = Math.asin(Math.sin(e1) * Math.cos(yol) + Math.cos(e1) * Math.sin(yol) * Math.cos(y));
  const b2 = b1 + Math.atan2(Math.sin(y) * Math.sin(yol) * Math.cos(e1), Math.cos(yol) - Math.sin(e1) * Math.sin(e2));
  return { ...u, enlem: e2 * 180 / Math.PI, boylam: ((b2 * 180 / Math.PI + 540) % 360) - 180 };
}

function ciz() {
  if (!durum) return;
  const d = durum, l = [...d.ucaklar].sort((a, b) => !!b.meydan - !!a.meydan);   // Yenişehir'i kullananlar başta
  harita.ucaklariCiz(l.map(u => tahmin(u)), secili, hex => sec(hex));
  if (!acik) return;
  document.querySelectorAll('#u-mod button').forEach(b => b.classList.toggle('acik', b.dataset.m === d.mod));
  const satir = (renk, metin) => h('div', { class: 'hap ' + renk }, h('i'), h('span', {}, metin));
  const net = d.mod === 'internet', usbMod = d.mod === 'alici' || d.mod === 'kapali';
  $('#u-usb').hidden = !usbMod;
  $('#u-durum').replaceChildren(
    ...(usbMod ? [
      satir(usb ? 'iyi' : usb === false ? '' : 'uyari', usb === undefined ? 'USB kontrol ediliyor' : usb === null ? 'USB durumu bilinmiyor' : usb ? 'USB alıcı takılı' : 'USB alıcı bulunamadı'),
      satir(d.cozucu ? 'iyi' : '', d.cozucu ? 'Çözücü programı hazır' : 'Çözücü programı yok')] : []),
    satir(d.mod === 'deneme' ? 'uyari' : d.bagli ? 'iyi' : d.hata ? 'kotu' : '', d.mod === 'deneme' ? 'DENEME: bu uçaklar gerçek değil.' : d.hata || (d.bagli ? 'Veri geliyor' : 'Veri yok')),
    ...(net ? [h('p', { class: 'not' }, t('Veri: {0}. Gönüllülerin alıcılarından, birkaç saniye gecikmeli. Servise yalnız yuvarlanmış konum gider.', d.kaynak))] : []),
    ...(d.mod !== 'alici' || d.cozucu ? [] : [h('p', { class: 'not' }, t('dump1090 veya readsb programını şu klasöre koy: {0}', d.araclar))]));
  const su = secili && l.find(x => x.hex === secili);
  $('#u-dinle').hidden = !!su;
  $('#u-kart').replaceChildren(su ? kart(su, () => { secili = null; ciz(); }, meydanListe) : '');
  $('#u-say').textContent = l.length;
  $('#u-msn').textContent = d.mesaj_sn.toLocaleString(yerel());
  $('#u-uzak').textContent = d.en_uzak ? d.en_uzak + ' km' : '—';
  const kutu = $('#u-liste');
  if (kutu.matches(':hover, :focus-within') && kutu.querySelector('.gecis') && l.length) { /* fare üstündeyken sıra kaymasın */
    kutu.querySelectorAll('.gecis').forEach(b => b.classList.toggle('sec', b.dataset.hex === secili));
    return;
  }
  if (!l.length) return kutu.replaceChildren(h('p', { class: 'kur not' }, d.mod === 'kapali' ? 'Kapalı. USB alıcın yoksa İnternet ile gerçek uçakları görebilirsin.' : 'Henüz uçak yok.'));
  const say = (v, b) => v === undefined ? '—' : Math.round(v).toLocaleString(yerel()) + b;
  kutu.replaceChildren(...l.map(u => h('button', { class: 'gecis' + (u.hex === secili ? ' sec' : ''), 'data-hex': u.hex, stil: { '--c': harita.irtifaRenk(u.irtifa_ft) }, onclick: () => sec(u.hex, true) },
    h('i'), h('b', { textContent: u.cagri || u.hex }),
    h('span', { class: 'sa' + (u.duyulur ? ' yakin duy' : ''), title: u.duyulur ? t('Telsizle duyulabilir') : '' }, u.km === undefined ? '' : say(u.km, ' km')),
    h('span', { class: u.meydan ? 'meydan' : '' }, u.enlem === undefined ? 'konum yok' : u.yerde ? t('yerde')
      : u.meydan ? (u.meydan.hareket === 'iniyor' ? t("Yenişehir'e iniyor") : t("Yenişehir'den kalktı")) + ' · ' + say(u.irtifa_ft, ' ft')
      : say(u.irtifa_ft, ' ft') + (u.tip ? ' · ' + u.tip : '')),
    h('span', { class: 'sa' }, u.hiz_kt === undefined ? '' : say(u.hiz_kt * 1.852, ' km/h')))));
}
