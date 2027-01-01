import { h } from './ortak.js';
import { t } from './dil.js';

const YUZLER = { on: 'Ön yüz', arka: 'Arka yüz' };
const yuzAlani = k => k === 'qr' ? 'arka' : k.split('_', 1)[0];
const oran = n => Math.round(n * 10000) / 10000;
const sinirla = (n, ust) => oran(Math.min(Math.max(n, 0), ust));

export function qslEditor({ varsayilan, sablon, qrAdresiVar, onizle, kaydet, kapat, pngAdresi, dosyaSiniri, iceAktar, disaAktar }) {
  let taslak = structuredClone({ ...sablon, yerlesim: sablon.yerlesim ?? { alanlar: {}, qr: null } });
  let yuz = 'on', secili = 'on_cagri', surukleme = null;
  let zaman, istek = 0, resimAdresi = '', calisiyor = false, onizleniyor = false, onizlemeHazir = false;
  const adlar = { ...varsayilan.etiketler, qr: 'QR kodu' };
  const alan = k => k === 'qr' ? taslak.yerlesim.qr ?? varsayilan.qr : taslak.yerlesim.alanlar[k] ?? varsayilan.alanlar[k];

  const durum = h('p', { class: 'not qsl-editor-durum', role: 'status' });
  function mesaj(yazi, hata = false) {
    durum.textContent = t(yazi);
    durum.classList.toggle('uyar', hata);
  }
  const resim = h('img', { alt: t('Kart önizlemesi'), draggable: false });
  const sahne = h('section', { class: 'qsl-sahne', 'aria-label': t('Kart önizlemesi') }, resim);
  const secici = h('select', { 'aria-label': t('Kart alanı') });
  const sayilar = Object.fromEntries([
    ['x', 'Soldan (%)', 0, 100], ['y', 'Üstten (%)', 0, 100], ['genislik', 'Genişlik (%)', 2, 100],
    ['yukseklik', 'Yükseklik (%)', 2, 100], ['punto', 'Yazı boyutu (%)', 1, 35],
  ].map(([k, etiket, min, max]) => {
    const girdi = h('input', { type: 'number', min, max, step: .01, required: true });
    return [k, { girdi, etiket: h('label', {}, etiket, girdi) }];
  }));
  const renk = h('input', { type: 'color' });
  const renkEtiketi = h('label', {}, 'Yazı rengi', renk);
  const hiza = h('select', { 'aria-label': t('Hizalama') },
    [['sol', 'Sol'], ['orta', 'Orta'], ['sag', 'Sağ']].map(([value, etiket]) => h('option', { value }, etiket)));
  const hizaEtiketi = h('label', {}, 'Hizalama', hiza);
  const gorunur = h('input', { type: 'checkbox' });
  const qrNotu = h('p', { class: 'not qsl-tam' }, 'QR kodu için operatör profilinde bir QR adresi gerekir.');
  const ayarlar = h('fieldset', { class: 'qsl-editor-ayar' }, h('legend', {}, 'Alan ayarları'),
    h('label', { class: 'qsl-tam' }, 'Kart alanı', secici), Object.values(sayilar).map(a => a.etiket),
    renkEtiketi, hizaEtiketi, h('label', { class: 'yan qsl-tam' }, gorunur, 'Kartta göster'), qrNotu);
  const kaydetDugmesi = h('button', { type: 'button', class: 'dg ana', disabled: true }, 'Şablonu kaydet');
  const iptal = h('button', { type: 'button', class: 'dg', onclick: kapat }, 'İptal');
  const sifirla = h('button', { type: 'button', class: 'dg' }, 'Varsayılan şablon');
  const dosya = h('input', { type: 'file', accept: '.json,application/json', hidden: true });
  const ice = h('button', { type: 'button', class: 'dg qsl-sablon-ice', onclick: () => dosya.click() }, 'Şablonu içe aktar');
  const disa = h('button', { type: 'button', class: 'dg qsl-sablon-disa' }, 'Şablonu dışa aktar');
  const indir = h('a', { download: 'OrbitShelter-QSL-Sablonu.json', hidden: true });
  const sekmeler = Object.entries(YUZLER).map(([k, etiket]) =>
    h('button', { type: 'button', 'data-qsl-yuz': k, onclick: () => yuzuGoster(k) }, etiket));
  const kok = h('section', { class: 'qsl-editor' },
    h('header', { class: 'qsl-editor-bas' }, h('h3', {}, 'Şablonu düzenle'),
      h('section', { class: 'parcali', role: 'group', 'aria-label': t('Kart yüzü') }, sekmeler)),
    h('section', { class: 'qsl-editor-govde' }, sahne, ayarlar),
    h('p', { class: 'not' }, 'Alanları kartta sürükleyin veya konumu ok tuşlarıyla değiştirin.'),
    h('section', { class: 'dugmeler' }, ice, disa, dosya, indir),
    durum, h('footer', { class: 'dugmeler' }, kaydetDugmesi, iptal, sifirla));

  function dugmeleriGuncelle() {
    kaydetDugmesi.disabled = disa.disabled = calisiyor || !onizlemeHazir;
    ice.disabled = calisiyor || onizleniyor;
    ayarlar.disabled = sifirla.disabled = iptal.disabled = calisiyor;
  }

  function resmiKaldir() {
    resim.removeAttribute('src');
    if (resimAdresi) URL.revokeObjectURL(resimAdresi);
    resimAdresi = '';
  }
  resim.addEventListener('load', () => sahne.style.setProperty('--qsl-oran', resim.naturalWidth / resim.naturalHeight));

  function resmiGoster(veri) {
    const adres = pngAdresi(veri);
    resmiKaldir();
    resimAdresi = adres;
    resim.src = adres;
  }

  function onizlemeyiYenile() {
    clearTimeout(zaman);
    const numara = ++istek, gosterilen = yuz;
    onizlemeHazir = false;
    onizleniyor = true;
    dugmeleriGuncelle();
    mesaj('QSL kartı hazırlanıyor…');
    zaman = setTimeout(async () => {
      try {
        const veri = await onizle(taslak, gosterilen);
        if (numara !== istek) return;
        resmiGoster(veri[gosterilen]);
        onizlemeHazir = true;
        mesaj('QSL kartı hazır');
      } catch (e) {
        if (numara === istek) mesaj(e.message, true);
      } finally {
        if (numara === istek) {
          onizleniyor = false;
          dugmeleriGuncelle();
        }
      }
    }, 130);
  }

  function kutuyuGoster(kutu, k) {
    const a = alan(k);
    Object.assign(kutu.style, { left: `${a.x * 100}%`, top: `${a.y * 100}%`, width: `${a.genislik * 100}%`, height: `${a.yukseklik * 100}%` });
    kutu.classList.toggle('qsl-alan-gizli', !a.gorunur);
    kutu.classList.toggle('secili', k === secili);
    kutu.setAttribute('aria-pressed', String(k === secili));
    kutu.tabIndex = k === secili ? 0 : -1;
  }

  function sec(k) {
    secili = k;
    secici.value = k;
    const a = alan(k);
    for (const [ad, { girdi, etiket }] of Object.entries(sayilar)) {
      etiket.hidden = a[ad] === undefined;
      girdi.value = a[ad] === undefined ? '' : Math.round(a[ad] * 10000) / 100;
    }
    renkEtiketi.hidden = hizaEtiketi.hidden = k === 'qr';
    qrNotu.hidden = k !== 'qr' || qrAdresiVar;
    renk.value = a.renk ?? '#000000';
    hiza.value = a.hiza ?? 'sol';
    gorunur.checked = a.gorunur;
    sahne.querySelectorAll('.qsl-alan').forEach(kutu => kutuyuGoster(kutu, kutu.dataset.qslAlan));
  }

  function degistir(k, deger) {
    const yeni = { ...alan(k), ...deger };
    if (k === 'qr') taslak.yerlesim.qr = yeni;
    else taslak.yerlesim.alanlar[k] = yeni;
    sec(k);
  }

  function kutuOlustur(k) {
    const kutu = h('button', { type: 'button', class: 'qsl-alan', 'data-qsl-alan': k, 'aria-label': t(adlar[k]), title: adlar[k] }, h('span', {}, adlar[k]));
    kutu.addEventListener('pointerdown', e => {
      if (calisiyor || e.button !== 0 || surukleme) return;
      const a = alan(k);
      const olcu = sahne.getBoundingClientRect();
      surukleme = { x: a.x, y: a.y, istemciX: e.clientX, istemciY: e.clientY, olcu, id: e.pointerId };
      kutu.setPointerCapture(e.pointerId);
      sec(k);
    });
    kutu.addEventListener('pointermove', e => {
      if (surukleme?.id !== e.pointerId) return;
      const a = alan(k), s = surukleme;
      const x = sinirla(s.x + (e.clientX - s.istemciX) / s.olcu.width, 1 - a.genislik);
      const y = sinirla(s.y + (e.clientY - s.istemciY) / s.olcu.height, 1 - a.yukseklik);
      if (x === a.x && y === a.y) return;
      if (!s.degisti) {
        clearTimeout(zaman);
        istek++;
        onizlemeHazir = false;
        onizleniyor = true;
        dugmeleriGuncelle();
      }
      s.degisti = true;
      degistir(k, { x, y });
    });
    function suruklemeyiBitir(e) {
      if (surukleme?.id !== e.pointerId) return;
      if (surukleme.degisti) onizlemeyiYenile();
      surukleme = null;
    }
    kutu.addEventListener('pointerup', suruklemeyiBitir);
    kutu.addEventListener('lostpointercapture', suruklemeyiBitir);
    kutu.addEventListener('click', () => sec(k));
    kutu.addEventListener('keydown', e => {
      const yon = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!yon || calisiyor) return;
      e.preventDefault();
      const [dx, dy] = yon;
      const a = alan(k), adim = e.shiftKey ? .02 : .005;
      degistir(k, { x: sinirla(a.x + dx * adim, 1 - a.genislik), y: sinirla(a.y + dy * adim, 1 - a.yukseklik) });
      onizlemeyiYenile();
    });
    return kutu;
  }

  function yuzuGoster(k) {
    if (calisiyor || surukleme) return;
    yuz = k;
    for (const dugme of sekmeler) {
      const aktif = dugme.dataset.qslYuz === k;
      dugme.classList.toggle('acik', aktif);
      dugme.setAttribute('aria-pressed', String(aktif));
    }
    const alanlar = Object.keys(adlar).filter(a => yuzAlani(a) === k);
    secici.replaceChildren(...alanlar.map(a => h('option', { value: a }, adlar[a])));
    sahne.replaceChildren(resim, ...alanlar.map(kutuOlustur));
    resmiKaldir();
    sec(alanlar.includes(secili) ? secili : alanlar[0]);
    onizlemeyiYenile();
  }

  secici.addEventListener('change', () => sec(secici.value));
  for (const [k, { girdi }] of Object.entries(sayilar)) {
    girdi.addEventListener('change', () => {
      if (!girdi.reportValidity()) { sec(secili); return; }
      degistir(secili, { [k]: oran(girdi.valueAsNumber / 100) });
      onizlemeyiYenile();
    });
  }
  for (const [k, girdi, ozellik] of [['renk', renk, 'value'], ['hiza', hiza, 'value'], ['gorunur', gorunur, 'checked']]) {
    girdi.addEventListener('change', () => { degistir(secili, { [k]: girdi[ozellik] }); onizlemeyiYenile(); });
  }
  sifirla.addEventListener('click', () => {
    taslak = { yerlesim: { alanlar: {}, qr: null }, on: '', arka: '' };
    sec(secili);
    onizlemeyiYenile();
  });
  async function isle(bilgi, yap) {
    if (calisiyor || surukleme) return;
    calisiyor = true;
    dugmeleriGuncelle();
    mesaj(bilgi);
    try {
      await yap();
    } catch (e) {
      mesaj(e.message, true);
    } finally {
      calisiyor = false;
      dugmeleriGuncelle();
    }
  }

  dosya.addEventListener('change', () => {
    const secilen = dosya.files[0];
    dosya.value = '';
    if (!secilen || onizleniyor) return;
    isle('QSL şablon dosyası okunuyor…', async () => {
      if (secilen.size > dosyaSiniri) throw new Error(t('QSL şablon dosyası çok büyük'));
      const yeni = await iceAktar(secilen);
      const veri = await onizle(yeni, yuz);
      resmiGoster(veri[yuz]);
      taslak = yeni;
      sec(secili);
      onizlemeHazir = true;
      mesaj('Şablon taslağa alındı. Uygulamak için Şablonu kaydet’i seçin.');
    });
  });
  function indirmeTemizle() {
    if (indir.hasAttribute('href')) URL.revokeObjectURL(indir.href);
    indir.removeAttribute('href');
  }
  disa.addEventListener('click', () => isle('QSL şablon dosyası hazırlanıyor…', async () => {
    const veri = await disaAktar(taslak);
    indirmeTemizle();
    indir.href = URL.createObjectURL(new Blob([JSON.stringify(veri)], { type: 'application/json' }));
    indir.click();
    mesaj('QSL şablon dosyası hazır');
  }));
  kaydetDugmesi.addEventListener('click', () => isle('QSL şablonu kaydediliyor…', () => kaydet(taslak)));
  yuzuGoster(yuz);
  return { kok, get calisiyor() { return calisiyor; }, bitir() {
    istek++;
    clearTimeout(zaman);
    resmiKaldir();
    indirmeTemizle();
    kok.remove();
  } };
}
