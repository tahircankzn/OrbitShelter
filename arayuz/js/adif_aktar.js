import { api, h } from './ortak.js';
import { t } from './dil.js';
import { qslDurumEtiketi } from './qsl_durum.js';
import { qsoBaglanti, qsoFrekans } from './qso.js';

const DOSYA_BAYT = 5 * 1024 * 1024;
const SAYFA_BOYUTU = 50;
const DURUMLAR = { gecerli: 'Geçerli', gecersiz: 'Geçersiz', yinelenen: 'Yinelenen', cakisma: 'Çakışma' };

function dosyayiOku(dosya) {
  return new Promise((coz, reddet) => {
    const okuyucu = new FileReader();
    okuyucu.onload = () => coz(okuyucu.result.split(',', 2)[1]);
    okuyucu.onerror = () => reddet(new Error(t('ADIF dosyası okunamadı.')));
    okuyucu.readAsDataURL(dosya);
  });
}

function ayrintilar(satir) {
  const { qso, qsl, atlanan, neden } = satir;
  if (!qso) return h('span', { textContent: t(neden) });
  const notlar = [
    qso.rst_g || qso.rst_a ? t('Rapor: {0} / {1}', qso.rst_g || '—', qso.rst_a || '—') : '',
    [qsoBaglanti(qso), qso.uydu_adi].filter(Boolean).join(' · '),
    [qso.ad, qso.yer, qso.grid].filter(Boolean).join(' · '),
    qso.notlar,
    qsl.qsl_giden !== 'bekliyor' || qsl.gonderim_tarihi
      ? [t('Giden: {0}', qslDurumEtiketi(qsl.qsl_giden)), qsl.gonderim_tarihi].filter(Boolean).join(' · ') : '',
    qsl.qsl_gelen !== 'bekliyor' || qsl.alim_tarihi
      ? [t('Gelen: {0}', qslDurumEtiketi(qsl.qsl_gelen)), qsl.alim_tarihi].filter(Boolean).join(' · ') : '',
  ].filter(Boolean);
  const etiketler = atlanan.slice(0, 12).join(', ') + (atlanan.length > 12 ? ' …' : '');
  return [
    neden ? h('span', { textContent: t(neden) }) : null,
    atlanan.length ? h('small', { textContent: t('Tam aktarılmayan alanlar: {0}', etiketler) }) : null,
    notlar.length ? h('details', {}, h('summary', {}, 'Kayıt ayrıntıları'),
      notlar.map(metin => h('p', { textContent: metin }))) : null,
  ];
}

export function adifAktarAc(yenile) {
  const dialog = h('dialog', { id: 'adif-aktar', 'aria-labelledby': 'adif-baslik' });
  const kapat = h('button', { class: 'dg', onclick: () => dialog.close() }, 'Kapat');
  const dosya = h('input', { type: 'file', accept: '.adi,.adif' });
  const durum = h('p', { class: 'not', role: 'status', hidden: true });
  const sonuc = h('section', { class: 'adif-sonuc', hidden: true });
  const ozet = h('p', { class: 'not' });
  const filtre = h('select', {}, h('option', { value: '' }, 'Tüm kayıtlar'),
    Object.entries(DURUMLAR).map(([value, ad]) => h('option', { value }, ad)));
  const hepsiniSec = h('button', { class: 'dg', onclick: () => topluSec(true) }, 'Tüm geçerli kayıtları seç');
  const secimiKaldir = h('button', { class: 'dg', onclick: () => topluSec(false) }, 'Seçimi kaldır');
  const tekrar = h('button', { class: 'dg', disabled: true, onclick: () => onizle(dosya.files[0]) }, 'Önizlemeyi yenile');
  const satirlar = h('tbody');
  const tablo = h('div', { class: 'tablo', tabIndex: 0, role: 'region', 'aria-label': t('ADIF önizlemesi') },
    h('table', {}, h('thead', {}, h('tr', {}, ['Seç', 'Kayıt no', 'Çağrı', 'Sonuç', 'UTC', 'Frekans', 'Mod', 'Ayrıntılar']
      .map(baslik => h('th', { scope: 'col' }, baslik)))), satirlar));
  const bos = h('p', { class: 'bos', hidden: true }, 'Gösterilecek ADIF kaydı yok.');
  const sayfaDurumu = h('span', { class: 'not', 'aria-live': 'polite' });
  const onceki = h('button', { class: 'dg kucuk', onclick: () => sayfaDegistir(sayfa - 1) }, 'Önceki kayıtlar');
  const sonraki = h('button', { class: 'dg kucuk', onclick: () => sayfaDegistir(sayfa + 1) }, 'Sonraki kayıtlar');
  const aktar = h('button', { class: 'dg ana', disabled: true, onclick: kaydet });
  const secilen = new Set();
  let veri = null, kodluDosya = '', sayfa = 0, mesgul = false;

  function mesaj(metin, hata = false) {
    durum.textContent = metin;
    durum.classList.toggle('uyar', hata);
    durum.hidden = !metin;
  }

  function secimiGuncelle() {
    const gecerliSayisi = veri?.sayilar.gecerli ?? 0;
    aktar.textContent = secilen.size ? t('Seçilen {0} kaydı aktar', secilen.size) : t('Seçilenleri aktar');
    aktar.disabled = mesgul || !secilen.size;
    secimiKaldir.disabled = !secilen.size;
    hepsiniSec.disabled = secilen.size === gecerliSayisi;
  }

  function satirCiz(s) {
    const secim = h('input', { type: 'checkbox', checked: secilen.has(s.no),
      'aria-label': t('{0} numaralı kaydı seç', s.no), onchange: () => {
        if (secim.checked) secilen.add(s.no);
        else secilen.delete(s.no);
        secimiGuncelle();
      } });
    return h('tr', {},
      h('td', {}, s.durum === 'gecerli' ? secim : null),
      h('td', { textContent: s.no }),
      h('td', { class: 'm', textContent: s.cagri || '—' }),
      h('td', {}, DURUMLAR[s.durum]),
      h('td', { class: 'm', textContent: s.qso?.utc.slice(0, 19).replace('T', ' ') || '—' }),
      h('td', { class: 'm', textContent: s.qso ? qsoFrekans(s.qso) || '—' : '—' }),
      h('td', { textContent: s.qso?.mod || '—' }),
      h('td', { class: 'adif-ayrinti' }, ayrintilar(s)));
  }

  function sayfaDegistir(hedef) {
    const eslesen = veri.satirlar.filter(s => !filtre.value || filtre.value === s.durum);
    const sayfaSayisi = Math.ceil(eslesen.length / SAYFA_BOYUTU);
    sayfa = Math.max(0, Math.min(hedef, sayfaSayisi - 1));
    satirlar.replaceChildren(...eslesen.slice(sayfa * SAYFA_BOYUTU, (sayfa + 1) * SAYFA_BOYUTU).map(satirCiz));
    tablo.hidden = eslesen.length === 0;
    bos.hidden = eslesen.length > 0;
    sayfaDurumu.textContent = sayfaSayisi > 1 ? t('Sayfa {0} / {1}', sayfa + 1, sayfaSayisi) : '';
    onceki.hidden = sonraki.hidden = sayfaSayisi < 2;
    onceki.disabled = sayfa === 0;
    sonraki.disabled = sayfa >= sayfaSayisi - 1;
  }

  function topluSec(sec) {
    secilen.clear();
    if (sec) for (const s of veri.satirlar) if (s.durum === 'gecerli') secilen.add(s.no);
    sayfaDegistir(sayfa);
    secimiGuncelle();
  }

  function mesgulAyarla(deger, yaziyor = false) {
    mesgul = dosya.disabled = deger;
    tekrar.disabled = deger || !dosya.files.length;
    kapat.disabled = yaziyor;
    sonuc.inert = deger;
    secimiGuncelle();
  }

  async function onizle(f) {
    if (!f || mesgul) return;
    veri = null;
    secilen.clear();
    sonuc.hidden = true;
    mesgulAyarla(true);
    mesaj(t('ADIF dosyası inceleniyor…'));
    try {
      if (f.size > DOSYA_BAYT) throw new Error(t('ADIF dosyası 5 MiB sınırını aşıyor.'));
      if (!f.size) throw new Error(t('ADIF dosyası boş.'));
      kodluDosya = await dosyayiOku(f);
      veri = await api('defter/adif/onizle', 'POST', { dosya: kodluDosya });
      if (!dialog.open) return;
      ozet.textContent = t('{0} geçerli · {1} geçersiz · {2} yinelenen · {3} çakışma',
        ...Object.keys(DURUMLAR).map(d => veri.sayilar[d] ?? 0));
      filtre.value = '';
      sonuc.hidden = false;
      sayfaDegistir(0);
      mesaj('');
    } catch (e) {
      mesaj(e.message, true);
    } finally {
      mesgulAyarla(false);
    }
  }

  async function kaydet() {
    if (mesgul || !secilen.size) return;
    mesgulAyarla(true, true);
    mesaj(t('Seçilen ADIF kayıtları kaydediliyor…'));
    try {
      const r = await api('defter/adif/aktar', 'POST', {
        dosya: kodluDosya, parmak_izi: veri.parmak_izi, secimler: [...secilen],
      });
      sonuc.hidden = true;
      secilen.clear();
      const toplam = t('{0} kayıt eklendi · {1} yinelenen atlandı.', r.eklenen, r.yinelenen);
      mesaj(r.yedek ? toplam + ' ' + t('Defter yedeği: {0}', r.yedek) : toplam);
      yenile();
      kapat.disabled = false;
      kapat.focus();
    } catch (e) {
      mesaj(e.message, true);
    } finally {
      mesgulAyarla(false);
    }
  }

  dialog.addEventListener('cancel', e => { if (kapat.disabled) e.preventDefault(); });
  dialog.addEventListener('close', () => dialog.remove(), { once: true });
  dosya.addEventListener('change', () => onizle(dosya.files[0]));
  filtre.addEventListener('change', () => sayfaDegistir(0));
  sonuc.append(ozet, h('section', { class: 'dugmeler' }, h('label', {}, 'Sonuca göre süz', filtre), hepsiniSec, secimiKaldir),
    tablo, bos, h('footer', { class: 'dugmeler' }, onceki, sayfaDurumu, sonraki, aktar));
  dialog.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'adif-baslik' }, 'ADIF içe aktar'), kapat),
    h('section', { class: 'dugmeler adif-dosya' }, h('label', {}, 'ADIF dosyası (.adi veya .adif)', dosya), tekrar),
    durum, sonuc);
  document.body.append(dialog);
  dialog.showModal();
  dosya.focus();
}
