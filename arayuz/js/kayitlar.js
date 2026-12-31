// Görüşme defteri ve röle rehberi: aynı form + tablo düzeni.
import { t } from './dil.js';
import { h, api, bildir, dene, onayla } from './ortak.js';
import { qslAc } from './qsl.js';
import { qslDurumAc, qslDurumEtiketi, qslDurumSec } from './qsl_durum.js';
import { adifAktarAc } from './adif_aktar.js';
import { QSO_BAGLANTILARI, qsoBaglanti, qsoFrekans, qsoOrtam } from './qso.js';
import { wsjtxAc } from './wsjtx.js';
import { qslServisAc } from './qsl_servis.js';

function kayitSayfasi({ kok, baslik, aciklama, tablo, alanlar, sutunlar, bosMetin, dugmeler = [], satirDugmesi,
  hazirla = d => d, ac = d => d, formAyarla = () => {}, adi, listeYolu = () => 'kayit/' + tablo }) {
  let duzenlenen = null, listeSurumu = 0;
  const form = h('form', { class: 'form' });
  for (const a of alanlar) {
    const g = a.secenek ? h('select', { name: a.ad }, a.secenek.map(s => h('option', { value: s }, a.secenekMetni?.[s] ?? s)))
      : h('input', { name: a.ad, type: a.tur || 'text', placeholder: a.ornek || '', required: !!a.zorunlu,
        maxLength: a.uzunluk ?? 120, inputMode: a.giris || '', ...(a.tur === 'datetime-local' && { step: 1 }) });
    if (a.buyuk) g.style.textTransform = 'uppercase';
    form.append(h('label', { class: a.tam ? 'tam' : '' }, a.etiket, g));
  }
  form.addEventListener('change', () => formAyarla(form));
  const kaydet = h('button', { class: 'dg ana' }, 'Kaydet');
  const vazgec = h('button', { class: 'dg', type: 'button', hidden: true, onclick: () => sifirla() }, 'Vazgeç');
  form.append(h('div', { class: 'dugmeler tam' }, kaydet, vazgec));
  const govde = h('div', { class: 'tablo' });
  const sayac = h('em', { class: 'not' });

  function sifirla() {
    duzenlenen = null; form.reset(); vazgec.hidden = true; kaydet.textContent = t('Kaydet');
    alanlar.forEach(a => { if (a.varsayilan) form.elements[a.ad].value = a.varsayilan; });
    formAyarla(form);
  }
  const yenile = dene(async () => {
    const surum = ++listeSurumu;
    const l = await api(listeYolu());
    if (surum !== listeSurumu) return;
    sayac.textContent = l.length ? t('{0} kayıt', l.length) : '';
    if (!l.length) return govde.replaceChildren(h('p', { class: 'bos' }, typeof bosMetin === 'function' ? bosMetin() : bosMetin));
    govde.replaceChildren(h('table', {}, h('thead', {}, h('tr', {}, sutunlar.map(s => h('th', {}, s.baslik)), h('th'))),
      h('tbody', {}, l.map(k => h('tr', {}, sutunlar.map(s => s.ciz ? h('td', {}, s.ciz(k, yenile))
        : h('td', { class: s.sinif || '', textContent: String(s.deger(k) ?? '') })),
        h('td', {}, satirDugmesi?.(k), h('button', { class: 'dg kucuk', onclick: () => duzenle(k) }, 'Düzenle'),
          h('button', { class: 'dg kucuk', onclick: () => sil(k) }, 'Sil')))))));
  });
  function duzenle(k) {
    duzenlenen = k.id;
    const d = ac(k);
    alanlar.forEach(a => { form.elements[a.ad].value = d[a.ad] ?? ''; });
    formAyarla(form);
    vazgec.hidden = false; kaydet.textContent = t('Değişikliği kaydet');
    form.elements[alanlar[0].ad].focus();
  }
  const sil = dene(async k => {
    if (!await onayla(t('{0} silinsin mi? Bu geri alınamaz.', adi(k)))) return;
    await api(`kayit/${tablo}/${k.id}`, 'DELETE');
    if (duzenlenen === k.id) sifirla();
    bildir('Silindi'); yenile();
  });
  form.addEventListener('submit', dene(async e => {
    e.preventDefault();
    const d = hazirla(Object.fromEntries(new FormData(form)));
    await api(`kayit/${tablo}` + (duzenlenen ? '/' + duzenlenen : ''), duzenlenen ? 'PUT' : 'POST', d);
    bildir(t('{0} kaydedildi', adi(d))); sifirla(); yenile();
  }));
  kok.replaceChildren(h('h2', {}, baslik), h('p', { class: 'not' }, aciklama),
    h('div', { class: 'iki' }, form, h('div', {}, h('div', { class: 'dugmeler' }, dugmeler.map(f => f(yenile)), sayac), govde)));
  sifirla();
  return yenile;
}

function qslDurumDugmesi(k, yenile) {
  const giden = t('Giden: {0}', qslDurumEtiketi(k.qsl_giden));
  const gelen = t('Gelen: {0}', qslDurumEtiketi(k.qsl_gelen));
  return h('button', { class: 'dg kucuk qsl-durum-ac', title: 'QSL durumu',
    'aria-label': `${t('QSL durumu')} ${k.cagri}. ${giden}. ${gelen}.`, onclick: () => qslDurumAc(k.id, yenile) },
    h('span', { textContent: giden }), h('span', { textContent: gelen }));
}

export const defterSayfasi = (kok, modlar, ayarlariAc) => {
  const giden = qslDurumSec('giden', true), gelen = qslDurumSec('gelen', true);
  function listeYolu() {
    const sorgu = new URLSearchParams();
    for (const secici of [giden, gelen]) if (secici.value) sorgu.set(secici.name, secici.value);
    return sorgu.size ? `qsl/durumlar?${sorgu}` : 'qsl/durumlar';
  }
  return kayitSayfasi({
    kok, tablo: 'qso', baslik: 'Görüşme defteri',
    aciklama: 'Kayıtlar bu bilgisayarda saklanır. ADIF dosyası diğer defter programlarında açılır.',
    bosMetin: () => giden.value || gelen.value ? 'Seçilen QSL durumlarına uyan görüşme yok.' : 'Henüz görüşme yok. İlk görüşmeni forma yaz.',
    listeYolu, adi: k => k.cagri.toUpperCase(),
    alanlar: [
      { ad: 'cagri', etiket: 'Çağrı işareti', zorunlu: true, buyuk: true, ornek: 'TA1ABC', tam: true },
      { ad: 'yayilim', etiket: 'Bağlantı', secenek: Object.keys(QSO_BAGLANTILARI), secenekMetni: QSO_BAGLANTILARI },
      { ad: 'mod', etiket: 'Mod', secenek: modlar },
      { ad: 'uydu_adi', etiket: 'Uydu adı (isteğe bağlı)', uzunluk: 48, tam: true },
      { ad: 'mhz', etiket: 'TX / uplink (MHz)', giris: 'decimal' }, { ad: 'alis_mhz', etiket: 'RX / downlink (MHz)', giris: 'decimal' },
      { ad: 'rst_g', etiket: 'Verdiğin rapor', varsayilan: '59' }, { ad: 'rst_a', etiket: 'Aldığın rapor', varsayilan: '59' },
      { ad: 'ad', etiket: 'Adı' }, { ad: 'yer', etiket: 'Yeri (QTH)' },
      { ad: 'grid', etiket: 'Maidenhead karesi', ornek: 'KN91UA', buyuk: true, uzunluk: 12, tam: true },
      { ad: 'utc', etiket: 'Yerel saat (boşsa şimdi)', tur: 'datetime-local', tam: true }, { ad: 'notlar', etiket: 'Not', tam: true }],
    formAyarla: form => {
      const uydu = form.elements.uydu_adi;
      uydu.disabled = uydu.closest('label').hidden = form.elements.yayilim.value !== 'SAT';
    },
    hazirla: d => ({ ...d, ortam: qsoOrtam(d.yayilim), uydu_adi: d.uydu_adi ?? '',
      utc: d.utc ? new Date(d.utc).toISOString() : '' }),
    ac: k => {
      const saat = new Date(k.utc);
      return { ...k, utc: new Date(saat - saat.getTimezoneOffset() * 60000).toISOString().slice(0, 19) };
    },
    sutunlar: [
      { baslik: 'UTC', sinif: 'm', deger: k => k.utc.slice(0, 16).replace('T', ' ') }, { baslik: 'Çağrı', sinif: 'm', deger: k => k.cagri },
      { baslik: 'Bağlantı', ciz: k => {
        const frekans = qsoFrekans(k);
        return h('span', { class: 'qso-baglanti' },
          h('span', { textContent: [qsoBaglanti(k), k.uydu_adi].filter(Boolean).join(' · ') }),
          frekans ? h('small', { textContent: frekans }) : null);
      } },
      { baslik: 'Mod', deger: k => k.mod }, { baslik: 'Rapor', sinif: 'm', deger: k => `${k.rst_g || '-'} / ${k.rst_a || '-'}` },
      { baslik: 'QSL', ciz: qslDurumDugmesi },
      { baslik: 'Adı', deger: k => k.ad }, { baslik: 'Yeri', deger: k => [k.yer, k.grid].filter(Boolean).join(' · ') },
      { baslik: 'Not', sinif: 'n', deger: k => k.notlar }],
    dugmeler: [
      () => h('a', { class: 'dg', href: '/api/defter.adi', download: 'defter.adi' }, 'ADIF indir'),
      yenile => h('button', { class: 'dg adif-ac', onclick: () => adifAktarAc(yenile) }, 'ADIF içe aktar'),
      yenile => h('button', { class: 'dg wsjtx-ac', onclick: () => wsjtxAc(yenile) }, 'WSJT-X kayıtları'),
      yenile => {
        giden.addEventListener('change', yenile);
        gelen.addEventListener('change', yenile);
        return h('section', { class: 'qsl-filtreler' }, h('label', {}, 'Giden QSL', giden), h('label', {}, 'Gelen QSL', gelen));
      },
    ],
    satirDugmesi: k => h('span', { class: 'defter-qsl-islemleri' },
      h('button', { class: 'dg kucuk qsl-ac', onclick: () => qslAc(k.id, ayarlariAc) }, 'QSL oluştur'),
      h('button', { class: 'dg kucuk qsl-servis-ac', 'aria-label': t('{0} görüşmesinin QSL servisleri', k.cagri),
        onclick: () => qslServisAc(k) }, 'QSL servisleri')),
  });
};

export const roleSayfasi = kok => kayitSayfasi({
  kok, tablo: 'role', baslik: 'Röle rehberi',
  aciklama: 'Yakınındaki röleleri ekle. Frekansları güncel bir kaynaktan ya da yerel amatörlerden doğrula.',
  bosMetin: 'Henüz röle yok. Formdan ekle ya da CSV dosyası yükle (başlıklar: ad, sehir, dinle, gonder, ton, notlar).', adi: k => k.ad,
  alanlar: [{ ad: 'ad', etiket: 'Röle adı', zorunlu: true, tam: true }, { ad: 'sehir', etiket: 'Şehir' }, { ad: 'ton', etiket: 'Ton (Hz)', ornek: '88.5' },
    { ad: 'dinle', etiket: 'Dinleme (MHz)', zorunlu: true, ornek: '145.600' }, { ad: 'gonder', etiket: 'Gönderme (MHz)', ornek: '145.000' }, { ad: 'notlar', etiket: 'Not', tam: true }],
  sutunlar: [{ baslik: 'Röle', deger: k => k.ad }, { baslik: 'Şehir', deger: k => k.sehir }, { baslik: 'Dinleme', sinif: 'm', deger: k => k.dinle.toFixed(4) },
    { baslik: 'Gönderme', sinif: 'm', deger: k => k.gonder.toFixed(4) }, { baslik: 'Ton', sinif: 'm', deger: k => k.ton ?? '—' }, { baslik: 'Not', sinif: 'n', deger: k => k.notlar }],
  dugmeler: [yenile => {
    const dosya = h('input', { type: 'file', accept: '.csv', hidden: true, onchange: dene(async () => {
      const f = dosya.files[0];
      if (!f) return;
      const r = await fetch('/api/role-csv', { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: await f.arrayBuffer() });
      dosya.value = '';
      const d = await r.json();
      if (!r.ok) throw new Error(t(d.detail));
      bildir(t('{0} röle eklendi', d.eklenen)); yenile();
    }) });
    return h('span', {}, dosya, h('button', { class: 'dg', onclick: () => dosya.click() }, 'CSV yükle'));
  }],
});
