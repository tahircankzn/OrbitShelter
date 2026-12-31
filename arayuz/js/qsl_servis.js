import { api, h } from './ortak.js';
import { t } from './dil.js';
import { qsoOzet } from './qso.js';

const SERVISLER = { qrz: 'QRZ Logbook', eqsl: 'eQSL', lotw: 'LoTW' };
const SONUCLAR = {
  kabul: 'Servis gönderimi kabul etti.',
  yinelenen: 'Servis bu görüşmenin daha önce yüklendiğini bildirdi.',
  yetki: 'QRZ Logbook anahtarı veya abonelik yetkisi geçersiz.',
  hesap: 'eQSL hesap bilgileri ya da görüşme tarihine karşılık gelen QTH eşleşmedi.',
  reddedildi: 'Servis gönderimi reddetti.',
  iptal: 'TQSL gönderimi iptal edildi.',
  atlandi: 'TQSL kaydı atladı. Önceki yüklemeleri ve sertifikanın tarih aralığını kontrol edin.',
  tqsl_hata: 'TQSL gönderimi tamamlayamadı. Sertifikayı ve istasyon konumunu TQSL’de kontrol edin.',
  belirsiz: 'Gönderim doğrulanamadı. Yeniden denemeden önce servisteki kaydı kontrol edin.',
};

export async function qslServisAc(qso) {
  const dialog = h('dialog', { id: 'qsl-servis', 'aria-labelledby': 'qsl-servis-baslik' });
  const kapat = h('button', { type: 'button', class: 'dg', onclick: () => dialog.close() }, 'Kapat');
  const ozet = h('p', { class: 'not', textContent: qsoOzet(qso) });
  const servis = h('select', { name: 'servis' },
    Object.entries(SERVISLER).map(([deger, ad]) => h('option', { value: deger }, ad)));
  const cagri = h('input', { name: 'cagri', required: true, maxLength: 20, autocapitalize: 'characters' });
  const qth = h('input', { name: 'eqsl_qth', maxLength: 80 });
  const qthEtiket = h('label', { hidden: true }, 'eQSL QTH takma adı (isteğe bağlı)', qth);
  const onizle = h('button', { type: 'submit', class: 'dg' }, 'Gönderimi önizle');
  const form = h('form', { class: 'qsl-servis-form', inert: true },
    h('label', {}, 'QSL servisi', servis), h('label', {}, 'Görüşmede kullandığınız çağrı işareti', cagri),
    qthEtiket, onizle);

  const parola = h('input', { name: 'parola', type: 'password', autocomplete: 'off', maxLength: 512 });
  const parolaAdi = h('span');
  const parolaEtiket = h('label', {}, parolaAdi, parola);
  const konum = h('input', { name: 'konum', maxLength: 120 });
  const konumEtiket = h('label', {}, 'TQSL istasyon konumu', konum);
  const gonder = h('button', { type: 'submit', class: 'dg ana' });
  const gonderFormu = h('form', { class: 'qsl-servis-form', autocomplete: 'off', hidden: true },
    parolaEtiket, konumEtiket, gonder);
  const adi = h('pre', { class: 'qsl-servis-adif' });
  const indir = h('a', { class: 'dg', download: 'orbitshelter-lotw.adi', hidden: true }, 'LoTW için ADIF indir');
  const bilgi = h('p', { class: 'not', hidden: true });
  const onizleme = h('section', { hidden: true },
    h('h3', {}, 'ADIF önizlemesi'), adi, bilgi, indir, gonderFormu);
  const durum = h('p', { role: 'status', class: 'not' }, 'QSL servisleri açılıyor…');
  let ayarlar, belirtec, dosyaAdresi, calisiyor = false;

  function mesaj(metin, hata = false) {
    durum.textContent = t(metin);
    durum.classList.toggle('uyar', hata);
  }

  function onizlemeyiKapat() {
    belirtec = undefined;
    parola.value = '';
    onizleme.hidden = true;
    if (dosyaAdresi) URL.revokeObjectURL(dosyaAdresi);
    dosyaAdresi = undefined;
    indir.removeAttribute('href');
  }

  async function islem(fn, gonderim = false) {
    if (calisiyor) return;
    calisiyor = form.inert = gonderFormu.inert = kapat.disabled = true;
    try {
      await fn();
    } catch (e) {
      mesaj(e instanceof TypeError && gonderim ? SONUCLAR.belirsiz : e.message, true);
    } finally {
      calisiyor = form.inert = gonderFormu.inert = kapat.disabled = false;
    }
  }

  form.addEventListener('input', () => {
    qthEtiket.hidden = servis.value !== 'eqsl';
    onizlemeyiKapat();
    mesaj('');
  });
  form.addEventListener('submit', e => {
    e.preventDefault();
    const secim = Object.fromEntries(new FormData(form));
    islem(async () => {
      onizlemeyiKapat();
      mesaj('');
      const r = await api(`qsl-servis/onizleme/${qso.id}`, 'POST', secim);
      const lotw = secim.servis === 'lotw';
      belirtec = r.belirtec;
      ozet.textContent = qsoOzet(r.qso);
      adi.textContent = r.adif;
      if (lotw) {
        dosyaAdresi = URL.createObjectURL(new Blob([r.adif], { type: 'text/plain' }));
        indir.href = dosyaAdresi;
      }
      indir.hidden = !lotw;
      const gonderilebilir = ayarlar.cevrimici && (!lotw || ayarlar.tqsl);
      bilgi.hidden = false;
      bilgi.textContent = t(!ayarlar.cevrimici ? 'Çevrimdışı mod açık. Gönderim kapalı.'
        : lotw ? (ayarlar.tqsl ? 'TQSL, kurulu çağrı işareti sertifikasıyla imzalar ve LoTW’ye gönderir.'
          : 'TQSL bulunamadı. ADIF dosyasını indirip TQSL’de açın.')
          : secim.servis === 'qrz' ? 'Gönderim için bu çağrı işaretinin QRZ Logbook API anahtarını kullanın.'
            : 'eQSL hesabı olarak önizlemedeki istasyon çağrı işareti kullanılır.');
      parolaAdi.textContent = t(secim.servis === 'qrz' ? 'QRZ Logbook API anahtarı' : 'eQSL parolası');
      parolaEtiket.hidden = !(parola.required = !lotw);
      konumEtiket.hidden = !(konum.required = lotw);
      gonder.textContent = t('{0} servisine gönder', SERVISLER[secim.servis]);
      gonder.disabled = gonderFormu.hidden = !gonderilebilir;
      onizleme.hidden = false;
    });
  });

  gonderFormu.addEventListener('submit', e => {
    e.preventDefault();
    if (!belirtec || gonderFormu.hidden || gonder.disabled) return;
    const veri = { belirtec, onay: true, ...(servis.value === 'lotw' ? { konum: konum.value } : { parola: parola.value }) };
    parola.value = '';
    belirtec = undefined;
    gonder.disabled = true;
    islem(async () => {
      mesaj('Görüşme gönderiliyor…');
      const { sonuc } = await api('qsl-servis/gonder', 'POST', veri, { 'X-Yer-Istasyonu': '1' });
      mesaj(SONUCLAR[sonuc] || SONUCLAR.belirsiz, sonuc !== 'kabul' && sonuc !== 'yinelenen');
    }, true);
  });

  dialog.addEventListener('cancel', e => { if (calisiyor) e.preventDefault(); });
  dialog.addEventListener('close', () => { onizlemeyiKapat(); dialog.remove(); }, { once: true });
  dialog.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'qsl-servis-baslik' }, 'QSL servisleri'), kapat),
    ozet, form, onizleme, durum);
  document.body.append(dialog);
  dialog.showModal();
  try {
    ayarlar = await api('qsl-servis');
    cagri.value = ayarlar.cagri;
    form.inert = false;
    mesaj('');
  } catch (e) {
    mesaj(e.message, true);
  }
}
