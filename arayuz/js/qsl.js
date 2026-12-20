import { h, api } from './ortak.js';
import { t, ingilizce } from './dil.js';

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

export async function qslAc(kimlik, ayarlariAc) {
  const d = h('dialog', { id: 'qsl-studio', 'aria-labelledby': 'qsl-baslik' });
  const kapat = h('button', { class: 'dg', type: 'button', onclick: () => d.close() }, 'Kapat');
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
  d.addEventListener('close', () => { ciktiyiTemizle(); d.remove(); }, { once: true });
  d.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'qsl-baslik' }, 'QSL Studio'), kapat), icerik, durum, cikti);
  document.body.append(d);
  d.showModal();
  let veri;
  try {
    veri = await api(`qsl/${kimlik}`);
  } catch (e) {
    bildir(e.message, true);
    return;
  }
  if (!d.open) return;
  const { qso, cagri, profil, kayit } = veri;
  icerik.append(h('p', { class: 'not', textContent: `${qso.cagri} · ${qso.utc.replace('T', ' ').replace('Z', '')} UTC · ${qso.mhz} MHz · ${qso.mod}` }));
  if (!cagri) {
    bildir('QSL kartı için çağrı işaretini Ayarlar sayfasından girin.', true);
    icerik.append(h('button', { class: 'dg', type: 'button', onclick: () => { d.close(); ayarlariAc(); } }, 'Ayarlar'));
    return;
  }
  bildir('');
  const form = h('form');
  const onay = h('input', { id: 'qsl-onay', type: 'checkbox', required: true });
  const goruntu = h('fieldset', { class: 'qsl-alanlar' }, h('legend', {}, 'Kart görselleri'));
  const on = h('input', { type: 'file', name: 'on', accept: 'image/png,image/jpeg,.png,.jpg,.jpeg' });
  const arka = h('input', { type: 'file', name: 'arka', accept: on.accept });
  goruntu.append(h('label', {}, 'Ön yüz görseli', on), h('label', {}, 'Arka yüz görseli', arka),
    h('p', { class: 'not qsl-tam' }, 'PNG veya JPEG seçin. İki dosya seçerseniz boyutları eşit olmalı. Boş bıraktığınız yüz için varsayılan tasarım kullanılır.'));

  const alanlar = h('fieldset', { class: 'qsl-alanlar' }, h('legend', {}, 'Operatör kart profili (isteğe bağlı)'));
  const girdiler = ALANLAR.map(([ad, etiket, maxLength]) => {
    const girdi = h('input', { name: ad, maxLength, type: ad === 'qr_url' ? 'url' : 'text', value: profil[ad] ?? '' });
    alanlar.append(h('label', { class: ad === 'qr_url' ? 'qsl-tam' : '' }, etiket, girdi));
    return girdi;
  });
  const profilAl = () => Object.fromEntries(girdiler.map(girdi => [girdi.name, girdi.value]));
  const onizle = h('button', { class: 'dg ana' }, 'Kartı önizle');
  const kaydet = h('button', { class: 'dg', type: 'button' }, 'Profili kaydet');
  const kontrol = h('fieldset', { class: 'qsl-kontrol' }, goruntu, alanlar,
    h('p', { class: 'uyar' }, 'Defter, eski görüşmelerin operatör çağrısını saklamıyor. Kartı oluşturmadan önce bu görüşmedeki çağrınızı doğrulayın.'),
    h('label', { class: 'yan' }, onay, t('Bu görüşmede {0} çağrı işaretini kullandım.', cagri)),
    h('footer', { class: 'dugmeler' }, onizle, kaydet));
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
  form.addEventListener('input', () => { ciktiyiTemizle(); bildir(''); });
  form.addEventListener('submit', e => {
    e.preventDefault();
    if (!onay.checked) return;
    ciktiyiTemizle();
    isle('QSL kartı hazırlanıyor…', async () => {
      const [onGorsel, arkaGorsel] = await Promise.all([gorselOku(on.files[0]), gorselOku(arka.files[0])]);
      const kart = await api(`qsl/${kimlik}`, 'POST', {
        kayit, onayli_cagri: cagri, dil: ingilizce() ? 'en' : 'tr', profil: profilAl(), on: onGorsel, arka: arkaGorsel,
      });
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
