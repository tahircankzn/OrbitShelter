// Görüşme defteri ve röle rehberi: aynı form + tablo düzeni.
import { t } from './dil.js';
import { h, api, bildir, dene, onayla } from './ortak.js';
import { qslAc } from './qsl.js';

function kayitSayfasi({ kok, baslik, aciklama, tablo, alanlar, sutunlar, bosMetin, dugmeler = [], satirDugmesi,
  hazirla = d => d, ac = d => d, adi }) {
  let duzenlenen = null;
  const form = h('form', { class: 'form' });
  for (const a of alanlar) {
    const g = a.secenek ? h('select', { name: a.ad }, a.secenek.map(s => h('option', {}, s)))
      : h('input', { name: a.ad, type: a.tur || 'text', placeholder: a.ornek || '', required: !!a.zorunlu, maxLength: 120, ...(a.tur === 'datetime-local' && { step: 1 }) });
    if (a.buyuk) g.style.textTransform = 'uppercase';
    form.append(h('label', { class: a.tam ? 'tam' : '' }, a.etiket, g));
  }
  const kaydet = h('button', { class: 'dg ana' }, 'Kaydet');
  const vazgec = h('button', { class: 'dg', type: 'button', hidden: true, onclick: () => sifirla() }, 'Vazgeç');
  form.append(h('div', { class: 'dugmeler tam' }, kaydet, vazgec));
  const govde = h('div', { class: 'tablo' });
  const sayac = h('em', { class: 'not' });

  function sifirla() {
    duzenlenen = null; form.reset(); vazgec.hidden = true; kaydet.textContent = t('Kaydet');
    alanlar.forEach(a => { if (a.varsayilan) form.elements[a.ad].value = a.varsayilan; });
  }
  const yenile = dene(async () => {
    const l = await api('kayit/' + tablo);
    sayac.textContent = l.length ? t('{0} kayıt', l.length) : '';
    if (!l.length) return govde.replaceChildren(h('p', { class: 'bos' }, bosMetin));
    govde.replaceChildren(h('table', {}, h('thead', {}, h('tr', {}, sutunlar.map(s => h('th', {}, s.baslik)), h('th'))),
      h('tbody', {}, l.map(k => h('tr', {}, sutunlar.map(s => h('td', { class: s.sinif || '', textContent: String(s.deger(k) ?? '') })),
        h('td', {}, satirDugmesi?.(k), h('button', { class: 'dg kucuk', onclick: () => duzenle(k) }, 'Düzenle'),
          h('button', { class: 'dg kucuk', onclick: () => sil(k) }, 'Sil')))))));
  });
  function duzenle(k) {
    duzenlenen = k.id;
    const d = ac(k);
    alanlar.forEach(a => { form.elements[a.ad].value = d[a.ad] ?? ''; });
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

export const defterSayfasi = (kok, modlar, ayarlariAc) => kayitSayfasi({
  kok, tablo: 'qso', baslik: 'Görüşme defteri',
  aciklama: 'Kayıtlar yalnız bu bilgisayarda durur. ADIF dosyası diğer defter programlarında açılır.',
  bosMetin: 'Henüz görüşme yok. İlk görüşmeni forma yaz.', adi: k => k.cagri.toUpperCase(),
  alanlar: [
    { ad: 'cagri', etiket: 'Çağrı işareti', zorunlu: true, buyuk: true, ornek: 'TA1ABC', tam: true },
    { ad: 'mhz', etiket: 'Frekans (MHz)', zorunlu: true, varsayilan: '145.500' }, { ad: 'mod', etiket: 'Mod', secenek: modlar },
    { ad: 'rst_g', etiket: 'Verdiğin rapor', varsayilan: '59' }, { ad: 'rst_a', etiket: 'Aldığın rapor', varsayilan: '59' },
    { ad: 'ad', etiket: 'Adı' }, { ad: 'yer', etiket: 'Yeri (QTH)' },
    { ad: 'utc', etiket: 'Yerel saat (boşsa şimdi)', tur: 'datetime-local', tam: true }, { ad: 'notlar', etiket: 'Not', tam: true }],
  hazirla: d => ({ ...d, utc: d.utc ? new Date(d.utc).toISOString() : '' }),
  ac: k => { const t = new Date(k.utc); return { ...k, utc: new Date(t - t.getTimezoneOffset() * 60000).toISOString().slice(0, 19) }; },
  sutunlar: [
    { baslik: 'UTC', sinif: 'm', deger: k => k.utc.slice(0, 16).replace('T', ' ') }, { baslik: 'Çağrı', sinif: 'm', deger: k => k.cagri },
    { baslik: 'MHz', sinif: 'm', deger: k => k.mhz.toFixed(3) }, { baslik: 'Mod', deger: k => k.mod }, { baslik: 'Rapor', sinif: 'm', deger: k => `${k.rst_g || '-'} / ${k.rst_a || '-'}` },
    { baslik: 'Adı', deger: k => k.ad }, { baslik: 'Yeri', deger: k => k.yer }, { baslik: 'Not', sinif: 'n', deger: k => k.notlar }],
  dugmeler: [() => h('a', { class: 'dg', href: '/api/defter.adi', download: 'defter.adi' }, 'ADIF indir')],
  satirDugmesi: k => h('button', { class: 'dg kucuk qsl-ac', onclick: () => qslAc(k.id, ayarlariAc) }, 'QSL oluştur'),
});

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
