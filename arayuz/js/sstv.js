// Canlı SSTV kutusu (Telsiz sayfasında sekme, Kule'de bölüm; aynı kutu açık olan sayfaya taşınır): ses gelirken resim satır satır oluşur.
import { $, h, api, dene } from './ortak.js';
import { t } from './dil.js';

let kutu = null, d = null, cizili = '', zaman = 0;

export async function sstvKutusu(kayitlariAc) {
  if (!kutu) {
    const is = ne => dene(async () => { d = await api('sstv/canli', 'POST', { is: ne() }); ciz(); });
    kutu = h('div', { class: 'sstv-canli' },
      h('div', { class: 'bas' }, h('h3', {}, 'Canlı SSTV'), h('button', { class: 'dg kucuk', id: 'sc-deneme', onclick: is(() => 'deneme') }, 'Deneme'),
        h('button', { class: 'dg kucuk ana', id: 'sc-basla', onclick: is(() => d?.acik ? 'dur' : 'basla') }, 'Dinlemeye başla')),
      h('div', { class: 'seviye', title: t('Ses seviyesi') }, h('i', { id: 'sc-seviye' })),
      h('div', { class: 'hap', id: 'sc-durum' }, h('i'), h('span')),
      h('p', { class: 'not', id: 'sc-uyari', hidden: true }),
      h('img', { id: 'sc-resim', alt: t('Gelen SSTV resmi'), hidden: true }),
      h('p', { class: 'not sc-aciklama' }, 'Telsizi 145.800 FM\'e al (ISS), sesini aç, bilgisayarın mikrofonuna yaklaştır ya da ses kablosu kullan. USB kablosu ses taşımaz. Mikrofonu Ayarlar\'dan seçebilirsin.'),
      h('div', {}, h('button', { class: 'dg kucuk', onclick: kayitlariAc }, 'Kaydedilen resimler')));
  }
  try { d = await api('sstv/canli'); ciz(); } catch { /* sunucu durumu üst barda görünür */ }
  clearTimeout(zaman);
  zaman = setTimeout(dongu, 700);
  return kutu;
}

async function dongu() {
  if (kutu.isConnected && kutu.offsetParent && !document.hidden) try { d = await api('sstv/canli'); ciz(); } catch { /* üst barda görünür */ }
  clearTimeout(zaman);
  zaman = setTimeout(dongu, 700);
}

function ciz() {
  const r = d.resim, yuzde = r ? Math.round(r.satir / r.toplam * 100) : 0, uyari = $('#sc-uyari', kutu), img = $('#sc-resim', kutu);
  $('#sc-basla', kutu).textContent = t(d.acik ? 'Dinlemeyi durdur' : 'Dinlemeye başla');
  $('#sc-basla', kutu).classList.toggle('ana', !d.acik);
  $('#sc-deneme', kutu).disabled = d.acik;
  $('#sc-seviye', kutu).style.width = Math.min(100, Math.sqrt(d.seviye) * 100) + '%';
  const e = $('#sc-durum', kutu);
  e.className = 'hap ' + (d.hata ? 'kotu' : d.acik ? 'iyi' : '');
  $('span', e).textContent = d.hata ? t(d.hata) : r && !r.bitti ? t('{0} resmi geliyor · %{1}', r.mod, yuzde)
    : r ? t('{0} resmi bitti · %{1}', r.mod, yuzde) + ' · ' + t(d.deneme ? 'deneme, kaydedilmedi' : d.kaydedilen ? 'kaydedildi' : 'kaydediliyor') : t(d.acik ? 'Dinleniyor, resim bekleniyor' : 'Kapalı');
  const u = !d.acik || d.deneme ? '' : d.seviye < 0.02 ? 'Ses çok düşük: kablo takılı mı, telsizin sesi açık mı?' : d.seviye > 0.95 ? 'Ses çok yüksek (kırpılıyor): telsizin sesini biraz kıs.' : '';
  uyari.hidden = !u;
  uyari.textContent = t(u);
  img.hidden = !r;
  const a = r ? `${d.oturum}-${r.no}-${r.satir}-${r.bitti}` : '';
  if (r && a !== cizili) img.src = '/api/sstv/canli/resim?s=' + a;
  cizili = a;
}
