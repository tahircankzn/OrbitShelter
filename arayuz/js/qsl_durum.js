import { h, api, bildir } from './ortak.js';
import { ingilizce, t } from './dil.js';
import { QSO_BAGLANTILARI, qsoFrekans, qsoOzet } from './qso.js';

const DURUMLAR = { bekliyor: 'Bekliyor', gonderildi: 'Gönderildi', alindi: 'Alındı', istenmedi: 'İstenmedi' };
export const qslDurumEtiketi = durum => t(DURUMLAR[durum] ?? DURUMLAR.bekliyor);

export function qslDurumSec(yon, filtre = false) {
  const etiket = yon === 'giden' ? 'Giden QSL' : 'Gelen QSL';
  const durumlar = ['bekliyor', yon === 'giden' ? 'gonderildi' : 'alindi', 'istenmedi'];
  return h('select', { name: yon, 'aria-label': filtre ? t('{0} filtresi', t(etiket)) : t(etiket) },
    filtre ? h('option', { value: '' }, 'Tüm durumlar') : null,
    durumlar.map(value => h('option', { value }, DURUMLAR[value])));
}

function epostaTaslagi(kayit, mesaj) {
  const dil = h('select', { 'aria-label': t('Taslak dili') }, h('option', { value: 'tr' }, 'Türkçe'), h('option', { value: 'en' }, 'English'));
  dil.value = ingilizce() ? 'en' : 'tr';
  const metin = h('textarea', { readOnly: true, rows: 6, 'aria-label': t('E-posta taslağı') });
  const an = `${kayit.utc.slice(0, 10)} ${kayit.utc.slice(11, 19)} UTC`;
  function yaz() {
    const turkce = dil.value === 'tr';
    const kanal = kayit.ortam === 'internet'
      ? (kayit.yayilim === 'INTERNET' ? (turkce ? 'İnternet' : 'Internet') : QSO_BAGLANTILARI[kayit.yayilim])
      : kayit.uydu_adi;
    const ayrinti = [kayit.mod, kanal, qsoFrekans(kayit)].filter(Boolean).join(' · ');
    metin.value = turkce
      ? `Konu: QSL · ${kayit.cagri} · ${kayit.utc.slice(0, 10)}\n\nMerhaba ${kayit.cagri},\n\n${an} tarihindeki görüşmemiz (${ayrinti}) için teşekkürler. QSL kartı değişimi yapabilir miyiz?\n\n73`
      : `Subject: QSL · ${kayit.cagri} · ${kayit.utc.slice(0, 10)}\n\nHello ${kayit.cagri},\n\nThank you for our contact (${ayrinti}) at ${an}. Would you like to exchange QSL cards?\n\n73`;
  }
  dil.addEventListener('change', yaz);
  yaz();
  const kopyala = h('button', { type: 'button', class: 'dg', onclick: async () => {
    try {
      await navigator.clipboard.writeText(metin.value);
      mesaj('Taslak panoya kopyalandı');
    } catch {
      metin.focus();
      metin.select();
      mesaj('Taslak seçildi. Panoya kopyalamak için kopyala kısayolunu kullanın.');
    }
  } }, 'Taslağı kopyala');
  return h('details', { class: 'qsl-eposta' }, h('summary', {}, 'E-posta taslağı'),
    h('label', {}, 'Taslak dili', dil), metin, kopyala);
}

export async function qslDurumAc(kimlik, yenile) {
  const d = h('dialog', { id: 'qsl-durum', 'aria-labelledby': 'qsl-durum-baslik' });
  const kapat = h('button', { type: 'button', class: 'dg', onclick: () => d.close() }, 'Kapat');
  const durum = h('p', { class: 'not', role: 'status' }, 'QSL kaydı açılıyor…');
  const mesaj = (metin, hata = false) => {
    durum.textContent = t(metin);
    durum.classList.toggle('uyar', hata);
    durum.hidden = !metin;
  };
  let kaydediyor = false;
  d.addEventListener('cancel', e => { if (kaydediyor) e.preventDefault(); });
  d.addEventListener('close', () => d.remove(), { once: true });
  d.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'qsl-durum-baslik' }, 'QSL durumu'), kapat), durum);
  document.body.append(d);
  d.showModal();
  const yol = `qsl/${kimlik}/durum`;
  let kayit;
  try {
    kayit = await api(yol);
  } catch (e) {
    mesaj(e.message, true);
    return;
  }
  if (!d.open) return;
  mesaj('');

  const giden = qslDurumSec('giden');
  const gelen = qslDurumSec('gelen');
  giden.value = kayit.giden;
  gelen.value = kayit.gelen;
  const gonderim = h('input', { type: 'date', name: 'gonderim_tarihi', min: '1930-01-01', value: kayit.gonderim_tarihi });
  const alim = h('input', { type: 'date', name: 'alim_tarihi', min: '1930-01-01', value: kayit.alim_tarihi });
  function tarihleriAyarla() {
    gonderim.disabled = giden.value !== 'gonderildi';
    alim.disabled = gelen.value !== 'alindi';
  }
  giden.addEventListener('change', tarihleriAyarla);
  gelen.addEventListener('change', tarihleriAyarla);
  tarihleriAyarla();
  const notlar = h('textarea', { name: 'notlar', maxLength: 500, rows: 3, value: kayit.notlar });
  const alanlar = h('fieldset', { class: 'qsl-durum-alanlar' },
    h('label', {}, 'Giden QSL', giden), h('label', {}, 'Gelen QSL', gelen),
    h('label', {}, 'Gönderim tarihi (UTC)', gonderim), h('label', {}, 'Alım tarihi (UTC)', alim),
    h('label', { class: 'qsl-tam' }, 'QSL notu', notlar),
    h('footer', { class: 'dugmeler qsl-tam' }, h('button', { class: 'dg ana' }, 'Kaydet')));
  const form = h('form', {}, alanlar);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (kaydediyor) return;
    const veri = { surum: kayit.surum, ...Object.fromEntries(new FormData(form)) };
    kapat.disabled = alanlar.disabled = kaydediyor = true;
    mesaj('QSL durumu kaydediliyor…');
    try {
      await api(yol, 'PUT', veri);
      d.close();
      bildir('QSL durumu kaydedildi');
      yenile();
    } catch (e) {
      mesaj(e.message, true);
    } finally {
      kapat.disabled = alanlar.disabled = kaydediyor = false;
    }
  });
  durum.before(h('p', { class: 'not', textContent: qsoOzet(kayit) }), form, epostaTaslagi(kayit, mesaj));
}
