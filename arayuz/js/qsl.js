import { h, api } from './ortak.js';
import { t, ingilizce } from './dil.js';
import { qslEditor } from './qsl_editor.js';
import { qsoOzet } from './qso.js';

const ALANLAR = [
  ['ad', 'Operatör adı', 120], ['lokator', 'Locator', 8], ['qth', 'Operatör QTH', 120],
  ['cihaz', 'Telsiz cihazı', 120], ['anten', 'Anten', 120], ['guc', 'Güç', 32], ['qr_url', 'QR adresi', 240],
];

function gorselOku(dosya) {
  if (!dosya) return '';
  if (dosya.size > 6 * 1024 * 1024) throw new Error(t('QSL görseli 6 MiB sınırını aşıyor'));
  return new Promise((resolve, reject) => {
    const okuyucu = new FileReader();
    okuyucu.onload = () => resolve(okuyucu.result.split(',', 2)[1]);
    okuyucu.onerror = () => reject(new Error(t('QSL görseli okunamadı')));
    okuyucu.readAsDataURL(dosya);
  });
}

function kartAdresi(metin, type) {
  const ham = atob(metin);
  const baytlar = new Uint8Array(ham.length);
  for (let i = 0; i < ham.length; i++) baytlar[i] = ham.charCodeAt(i);
  return URL.createObjectURL(new Blob([baytlar], { type }));
}

async function sablonIceAktar(dosya) {
  const cevap = await fetch('/api/qsl/sablon/ice-aktar',
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: dosya });
  const veri = await cevap.json().catch(() => ({}));
  if (!cevap.ok) throw new Error(t(typeof veri.detail === 'string' ? veri.detail : 'QSL şablon dosyası okunamadı'));
  return veri;
}

export async function qslAc(kimlik, ayarlariAc) {
  const d = h('dialog', { id: 'qsl-studio', 'aria-labelledby': 'qsl-baslik' });
  let editor;
  const kapat = h('button', { class: 'dg', type: 'button', onclick: () => {
    if (!editor) d.close();
    else if (!editor.calisiyor) editorKapat();
  } }, 'Kapat');
  const icerik = h('section');
  const durum = h('p', { class: 'not', role: 'status' }, 'QSL kaydı açılıyor…');
  const cikti = h('section', { class: 'qsl-cikti', hidden: true });
  let adresler = [];
  function ciktiyiTemizle() {
    cikti.replaceChildren();
    cikti.hidden = true;
    adresler.forEach(url => URL.revokeObjectURL(url));
    adresler = [];
  }
  const bildir = (mesaj, hata = false) => {
    durum.textContent = t(mesaj);
    durum.classList.toggle('uyar', hata);
  };
  function editorKapat() {
    editor.bitir();
    editor = null;
    icerik.hidden = durum.hidden = false;
    cikti.hidden = !cikti.childElementCount;
    bildir(cikti.hidden ? '' : 'QSL kartı hazır');
    d.querySelector('.qsl-duzenle')?.focus();
  }
  d.addEventListener('cancel', e => {
    if (!editor) return;
    e.preventDefault();
    if (!editor.calisiyor) editorKapat();
  });
  d.addEventListener('close', () => { editor?.bitir(); ciktiyiTemizle(); d.remove(); }, { once: true });
  d.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'qsl-baslik' }, 'QSL Studio'), kapat), icerik, durum, cikti);
  document.body.append(d);
  d.showModal();
  const [kaynak, saklanan] = await Promise.allSettled([api(`qsl/${kimlik}`), api('qsl/sablon')]);
  if (kaynak.status === 'rejected') {
    bildir(kaynak.reason.message, true);
    return;
  }
  if (!d.open) return;
  const { qso, cagri, profil, kayit } = kaynak.value;
  icerik.append(h('p', { class: 'not', textContent: qsoOzet(qso) }));
  if (!cagri) {
    bildir('QSL kartı için çağrı işaretini Ayarlar sayfasından girin.', true);
    icerik.append(h('button', { class: 'dg', type: 'button', onclick: () => { d.close(); ayarlariAc(); } }, 'Ayarlar'));
    return;
  }
  const sablonBilgisi = saklanan.status === 'fulfilled' ? saklanan.value : null;
  let sablon = sablonBilgisi?.sablon ?? { on: '', arka: '', yerlesim: null };
  let sablonSurum = sablonBilgisi?.surum ?? null;
  bildir(sablonBilgisi ? '' : saklanan.reason.message, !sablonBilgisi);
  const form = h('form');
  const onay = h('input', { id: 'qsl-onay', type: 'checkbox', required: true });
  const goruntu = h('fieldset', { class: 'qsl-alanlar' }, h('legend', {}, 'Kart görselleri'));
  const on = h('input', { type: 'file', name: 'on', accept: 'image/png,image/jpeg,.png,.jpg,.jpeg' });
  const arka = h('input', { type: 'file', name: 'arka', accept: on.accept });
  const gorselGirdileri = { on, arka };
  const gorselKontrolleri = Object.entries(gorselGirdileri).map(([yuz, girdi]) => {
    const not = h('small', { class: 'not' }, 'Kayıtlı şablon görseli kullanılıyor');
    const sil = h('button', { type: 'button', class: 'dg kucuk', onclick: () => {
      girdi.value = '';
      sablon = { ...sablon, [yuz]: '' };
      gorselDurumu();
      ciktiyiTemizle();
    } }, 'Varsayılan görseli kullan');
    goruntu.append(h('section', { class: 'qsl-gorsel-sec' }, h('label', {}, yuz === 'on' ? 'Ön yüz görseli' : 'Arka yüz görseli', girdi), not, sil));
    return { yuz, girdi, not, sil };
  });
  function gorselDurumu() {
    for (const { yuz, girdi, not, sil } of gorselKontrolleri) {
      not.hidden = !sablon[yuz] || !!girdi.files.length;
      sil.hidden = !sablon[yuz] && !girdi.files.length;
    }
  }
  gorselDurumu();
  goruntu.append(h('p', { class: 'not qsl-tam' }, 'PNG veya JPEG seçin. İki dosya seçerseniz boyutları eşit olmalı.'));

  const alanlar = h('fieldset', { class: 'qsl-alanlar' }, h('legend', {}, 'Operatör kart profili (isteğe bağlı)'));
  const girdiler = ALANLAR.map(([ad, etiket, maxLength]) => {
    const girdi = h('input', { name: ad, maxLength, type: ad === 'qr_url' ? 'url' : 'text', value: profil[ad] ?? '' });
    alanlar.append(h('label', { class: ad === 'qr_url' ? 'qsl-tam' : '' }, etiket, girdi));
    return girdi;
  });
  const profilAl = () => Object.fromEntries(girdiler.map(girdi => [girdi.name, girdi.value]));
  const onizle = h('button', { class: 'dg ana' }, 'Kartı önizle');
  const kaydet = h('button', { class: 'dg', type: 'button' }, 'Profili kaydet');
  const duzenle = h('button', { class: 'dg qsl-duzenle', type: 'button', disabled: !sablonBilgisi }, 'Şablonu düzenle');
  const kontrol = h('fieldset', { class: 'qsl-kontrol' }, goruntu, alanlar,
    h('p', { class: 'uyar' }, 'Defter, eski görüşmelerin operatör çağrısını saklamıyor. Kartı oluşturmadan önce bu görüşmedeki çağrınızı doğrulayın.'),
    h('label', { class: 'yan' }, onay, t('Bu görüşmede {0} çağrı işaretini kullandım.', cagri)),
    h('footer', { class: 'dugmeler' }, onizle, duzenle, kaydet));
  form.append(kontrol);
  icerik.append(form);

  async function isle(mesaj, yap) {
    kontrol.disabled = true;
    bildir(mesaj);
    try {
      await yap();
    } catch (e) {
      bildir(e.message, true);
    } finally {
      kontrol.disabled = false;
    }
  }

  kaydet.addEventListener('click', () => {
    if (!girdiler.every(g => g.reportValidity())) return;
    isle('QSL profili kaydediliyor…', async () => {
      await api('ayar', 'PUT', { qsl_profil: { ...profilAl(), cagri } });
      bildir('QSL profili kaydedildi');
    });
  });
  async function sablonAl() {
    const [onGorsel, arkaGorsel] = await Promise.all([
      on.files[0] ? gorselOku(on.files[0]) : sablon.on,
      arka.files[0] ? gorselOku(arka.files[0]) : sablon.arka,
    ]);
    return { yerlesim: sablon.yerlesim, on: onGorsel, arka: arkaGorsel };
  }
  const kartIstegi = taslak => ({ kayit, onayli_cagri: cagri, dil: ingilizce() ? 'en' : 'tr', profil: profilAl(), ...taslak });
  duzenle.addEventListener('click', () => {
    if (!form.reportValidity()) return;
    isle('QSL kartı hazırlanıyor…', async () => {
      const taslak = await sablonAl();
      if (!d.open) return;
      editor = qslEditor({ varsayilan: sablonBilgisi.varsayilan, sablon: taslak, kapat: editorKapat,
        dosyaSiniri: sablonBilgisi.dosya_siniri,
        iceAktar: sablonIceAktar,
        disaAktar: s => api('qsl/sablon/disa-aktar', 'POST', s),
        qrAdresiVar: !!profilAl().qr_url.trim(),
        pngAdresi: veri => kartAdresi(veri, 'image/png'),
        onizle: (s, yuz) => api(`qsl/${kimlik}`, 'POST', { ...kartIstegi(s), onizleme_yuzu: yuz }),
        kaydet: async s => {
          const sonuc = await api(`qsl/${kimlik}/sablon`, 'PUT', { ...kartIstegi(s), sablon_surum: sablonSurum });
          sablon = s;
          sablonSurum = sonuc.surum;
          on.value = arka.value = '';
          gorselDurumu();
          ciktiyiTemizle();
          editorKapat();
          bildir('QSL şablonu kaydedildi');
        } });
      icerik.hidden = durum.hidden = cikti.hidden = true;
      d.append(editor.kok);
      d.scrollTop = 0;
      editor.kok.querySelector('select').focus();
    });
  });
  form.addEventListener('input', () => { gorselDurumu(); ciktiyiTemizle(); bildir(''); });
  form.addEventListener('submit', e => {
    e.preventDefault();
    if (!onay.checked) return;
    ciktiyiTemizle();
    isle('QSL kartı hazırlanıyor…', async () => {
      const kart = await api(`qsl/${kimlik}`, 'POST', kartIstegi(await sablonAl()));
      if (!d.open) return;
      const dosya = `QSL-${qso.cagri.replace('/', '-')}-${qso.utc.slice(0, 10)}`;
      const yuzler = [['on', 'Ön yüz', 'Ön PNG indir', 'front'], ['arka', 'Arka yüz', 'Arka PNG indir', 'back']];
      const kartlar = yuzler.map(([anahtar, etiket, indir, ek]) => {
        const href = kartAdresi(kart[anahtar], 'image/png');
        adresler.push(href);
        return h('figure', {}, h('figcaption', {}, etiket), h('img', { src: href, alt: t(etiket) }),
          h('a', { class: 'dg', href, download: `${dosya}-${ek}.png` }, indir));
      });
      const pdf = kartAdresi(kart.pdf, 'application/pdf');
      adresler.push(pdf);
      cikti.replaceChildren(h('section', { class: 'qsl-yuzler' }, kartlar),
        h('a', { class: 'dg ana', href: pdf, download: `${dosya}.pdf` }, 'İki sayfalı PDF indir'));
      cikti.hidden = false;
      bildir('QSL kartı hazır');
      cikti.scrollIntoView({ block: 'nearest' });
    });
  });
}
