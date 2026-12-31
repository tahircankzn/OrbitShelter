import { api, h } from './ortak.js';
import { t } from './dil.js';
import { qsoOzet } from './qso.js';
import { qslDurumEtiketi } from './qsl_durum.js';

function kayitKarti(kayit, incele) {
  const { qso, qsl, atlanan } = kayit;
  const ayrinti = [
    qso.rst_g || qso.rst_a ? t('Rapor: {0} / {1}', qso.rst_g || '—', qso.rst_a || '—') : '',
    [qso.ad, qso.yer].filter(Boolean).join(' · '),
    qso.notlar,
    qsl.qsl_giden !== 'bekliyor' ? [t('Giden: {0}', qslDurumEtiketi(qsl.qsl_giden)), qsl.gonderim_tarihi].filter(Boolean).join(' · ') : '',
    qsl.qsl_gelen !== 'bekliyor' ? [t('Gelen: {0}', qslDurumEtiketi(qsl.qsl_gelen)), qsl.alim_tarihi].filter(Boolean).join(' · ') : '',
  ].filter(Boolean);
  const etiketler = atlanan.slice(0, 12).join(', ') + (atlanan.length > 12 ? ' …' : '');
  return h('li', {},
    h('section', { class: 'wsjtx-kayit-bas' },
      h('p', { textContent: qsoOzet(qso) }),
      h('section', { class: 'dugmeler' },
        h('button', { class: 'dg ana', 'aria-label': t('{0} kaydını deftere ekle', qso.cagri),
          onclick: () => incele(kayit, true) }, 'Deftere ekle'),
        h('button', { class: 'dg', 'aria-label': t('{0} kaydını atla', qso.cagri),
          onclick: () => incele(kayit, false) }, 'Atla'))),
    h('small', { class: 'not', textContent: t('WSJT-X örneği: {0}', kayit.istemci) }),
    atlanan.length ? h('small', { class: 'not', textContent: t('Tam aktarılmayan alanlar: {0}', etiketler) }) : null,
    ayrinti.length ? h('details', {}, h('summary', {}, 'Kayıt ayrıntıları'),
      ayrinti.map(metin => h('p', { textContent: metin }))) : null);
}

export function wsjtxAc(defterYenile) {
  const dialog = h('dialog', { id: 'wsjtx', 'aria-labelledby': 'wsjtx-baslik' });
  const kapat = h('button', { class: 'dg', onclick: () => dialog.close() }, 'Kapat');
  const etkin = h('input', { type: 'checkbox', name: 'etkin' });
  const port = h('input', { type: 'number', name: 'port', min: 1, max: 65535, step: 1, required: true, value: 2237 });
  const dinleyici = h('p', { role: 'status', class: 'not' }, 'WSJT-X ayarı okunuyor…');
  const mesaj = h('p', { role: 'status', class: 'not wsjtx-mesaj', hidden: true });
  const uyarilar = h('p', { class: 'uyar', hidden: true });
  const liste = h('ul', { class: 'wsjtx-kayitlar', 'aria-label': t('Bekleyen WSJT-X kayıtları') });
  const bos = h('p', { class: 'bos', hidden: true }, 'Bekleyen WSJT-X kaydı yok.');
  const ayarlar = h('fieldset', { class: 'wsjtx-ayar', disabled: true },
    h('label', { class: 'yan' }, etkin, 'WSJT-X kayıtlarını dinle'),
    h('label', {}, 'UDP portu', port),
    h('button', { class: 'dg' }, 'Bağlantı ayarlarını kaydet'));
  const form = h('form', {}, ayarlar);
  let zamanlayici, yaziVar = false, yuklendi = false, sonKuyruk = '', surum = 0;

  function bilgi(metin, hata = false) {
    mesaj.textContent = metin;
    mesaj.classList.toggle('uyar', hata);
    mesaj.hidden = !metin;
  }

  function goster(durum, ayariDoldur) {
    if (ayariDoldur || !yuklendi) {
      etkin.checked = durum.etkin;
      port.value = durum.port;
    }
    yuklendi = true;
    ayarlar.disabled = yaziVar;
    const metin = durum.hata ? t(durum.hata)
      : durum.dinliyor ? t('Dinleniyor · {0}:{1}', durum.adres, durum.port) : t('Dinleyici kapalı.');
    if (dinleyici.textContent !== metin) dinleyici.textContent = metin;
    dinleyici.classList.toggle('uyar', !!durum.hata);

    const uyarilarMetni = [
      durum.uyumsuz ? t('{0} tamamlanmış kayıt eklenemedi. Son neden: {1}', durum.uyumsuz, t(durum.son_neden)) : '',
      durum.dolu ? t('Kuyruk dolduğu için {0} kayıt alınamadı. Sınır {1} kayıt.', durum.dolu, durum.sinir) : '',
    ].filter(Boolean).join(' ');
    uyarilar.textContent = uyarilarMetni;
    uyarilar.hidden = !uyarilarMetni;

    const imza = JSON.stringify(durum.kayitlar);
    if (imza !== sonKuyruk) {
      sonKuyruk = imza;
      liste.replaceChildren(...durum.kayitlar.map(k => kayitKarti(k, incele)));
    }
    bos.hidden = durum.kayitlar.length > 0;
  }

  async function oku(ayariDoldur = false, islemSurumu = surum) {
    const durum = await api('wsjtx');
    if (dialog.open && islemSurumu === surum) goster(durum, ayariDoldur);
  }

  async function izle() {
    const islemSurumu = surum;
    try {
      if (!yaziVar) await oku();
    } catch (e) {
      if (dialog.open && surum === islemSurumu) {
        dinleyici.textContent = e.message;
        dinleyici.classList.add('uyar');
      }
    } finally {
      if (dialog.open) zamanlayici = setTimeout(izle, 2000);
    }
  }

  async function islemYap(islem) {
    if (yaziVar) return;
    yaziVar = true;
    surum++;
    ayarlar.disabled = liste.inert = kapat.disabled = true;
    bilgi('');
    try {
      await islem();
    } catch (e) {
      bilgi(e.message, true);
    } finally {
      yaziVar = liste.inert = kapat.disabled = false;
      ayarlar.disabled = !yuklendi;
    }
  }

  function incele(kayit, onay) {
    return islemYap(async () => {
      const r = await api(`wsjtx/kayitlar/${kayit.id}`, onay ? 'PUT' : 'DELETE');
      if (r.sonuc === 'eklendi') {
        bilgi(t('{0} deftere yazıldı', kayit.qso.cagri));
        defterYenile();
      } else {
        bilgi(t(r.sonuc === 'yinelenen' ? 'Aynı kayıt defterde var.' : 'WSJT-X kaydı atlandı.'));
      }
      await oku();
    });
  }

  form.addEventListener('submit', e => {
    e.preventDefault();
    islemYap(async () => {
      await api('ayar', 'PUT', { wsjtx: { etkin: etkin.checked, port: port.valueAsNumber } });
      await oku(true);
    });
  });
  dialog.addEventListener('cancel', e => { if (yaziVar) e.preventDefault(); });
  dialog.addEventListener('close', () => {
    clearTimeout(zamanlayici);
    dialog.remove();
  }, { once: true });
  dialog.append(h('header', { class: 'qsl-baslik' }, h('h2', { id: 'wsjtx-baslik' }, 'WSJT-X kayıtları'), kapat),
    h('p', { class: 'not' }, 'WSJT-X’te Ayarlar → Raporlama’da UDP sunucusunu 127.0.0.1 ve aynı porta ayarlayın.'),
    form, dinleyici,
    h('p', { class: 'not' }, 'WSJT-X’in kaydettiği görüşmeleri burada inceleyin. Bekleyen kayıtlar bu oturumda tutulur.'),
    mesaj, uyarilar, bos, liste);
  document.body.append(dialog);
  dialog.showModal();
  izle();
}
