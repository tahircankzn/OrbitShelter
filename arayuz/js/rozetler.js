// Rozetler, ses kayıtları ve cep kartı sayfaları.
import { $, h, api, bildir, dene, saat, kalan, yon, onayla } from './ortak.js';
import { t, yerel } from './dil.js';
import { ikon, uyduIkon } from './simge.js';

const ROZET = {
  kurulum: ['anten', '#ffb000', 'İstasyon kuruldu', 'Çağrını ve konumunu gir'],
  nobet: ['kule', '#7fa7c9', 'İlk nöbet', 'Kule ekranında bir geçiş izle'],
  nobet10: ['goz', '#7fa7c9', 'Sadık gözcü', 'On geçiş izle'],
  zirve: ['dag', '#a597d0', 'Tepeden geçti', '70° üstü bir geçiş izle'],
  gece: ['ay', '#8ea2ff', 'Gece kuşu', 'Gece yarısından sonra geçiş izle'],
  bes: ['kup', '#86b897', 'Bütün filo', 'Beş uyduyu da izle'],
  kayit: ['mikrofon', '#ff6b6b', 'İlk kayıt', 'Bir geçişi kaydet'],
  nisanci: ['hedef', '#c98d9e', 'Nişancı', 'Veri eskiyken yörüngeyi düzelt'],
  ilkqso: ['konus', '#ffb000', 'İlk görüşme', 'Deftere ilk görüşmeni yaz'],
  qso10: ['defter', '#ffb000', 'Onluk', 'On görüşme yap'],
  qso50: ['yildiz', '#ffb000', 'Elli görüşme', 'Elli görüşme yap'],
  role: ['anten', '#86b897', 'Röle dostu', 'Bir röleden konuş'],
  ikibant: ['iki', '#7fa7c9', 'Çift bant', '2 m ve 70 cm bandında konuş'],
  kasif: ['harita', '#86b897', 'Kâşif', 'Beş ayrı yerle konuş'],
  uyduqso: ['iss', '#a597d0', 'Uzaydan ses', 'Uydu üzerinden konuş'],
  sstv: ['resim', '#c98d9e', 'Uzaydan resim', 'Deftere SSTV ekle'],
  rehber: ['kitap', '#8ea2ff', 'Rehberli', 'Rehberine beş röle ekle'],
};
const RUTBE = { cirak: 'Çırak', dinleyici: 'Dinleyici', operator: 'Operatör', avci: 'Uydu avcısı', sef: 'İstasyon şefi', efsane: 'Efsane' };

const rozetEl = (id, kilitli) => h('i', { class: 'rozet' + (kilitli ? ' kilitli' : ''), stil: { '--c': ROZET[id][1] } }, ikon(ROZET[id][0]));

export async function rozetBak(norad) {
  const { yeni } = await api('rozetler', 'POST', norad ? { norad } : {});
  for (const id of yeni) if (ROZET[id]) {
    const e = h('div', { class: 'yeni-rozet' }, rozetEl(id), h('span', {}, h('em', {}, 'Yeni rozet'), h('b', {}, ROZET[id][2])));
    $('#bildirimler').append(e);
    setTimeout(() => e.remove(), 9000);
  }
}

export const rozetSayfasi = kok => dene(async () => {
  const d = await api('rozetler'), no = d.rutbeler.indexOf(d.rutbe), alinan = d.rozetler.filter(r => r.var).length;
  const oran = d.sonraki ? (d.puan - d.taban) / (d.sonraki - d.taban) * 100 : 100;
  const cubuk = y => h('div', { class: 'cubuk' }, h('i', { stil: { width: y + '%' } }));
  kok.replaceChildren(
    h('div', { class: 'rutbe' }, h('div', { class: 'apolet' }, d.rutbeler.map((_, i) => h('i', { class: i <= no ? 'dolu' : '' }))),
      h('div', {}, h('span', {}, 'Rütben'), h('h2', {}, RUTBE[d.rutbe])), h('div', { class: 'rutbe-puan' }, h('b', { textContent: d.puan }), h('span', {}, 'puan')), cubuk(oran),
      h('p', { class: 'not' }, d.sonraki ? t('{0} rütbesine {1} puan kaldı', t(RUTBE[d.rutbeler[no + 1]]), d.sonraki - d.puan) : 'En yüksek rütbedesin.')),
    h('div', { class: 'baslik' }, h('h3', {}, 'Rozetler'), h('em', {}, `${alinan} / ${d.rozetler.length}`)),
    h('div', { class: 'rozetler' }, d.rozetler.map(r => h('div', { class: 'rozet-kart' }, rozetEl(r.id, !r.var), h('b', {}, ROZET[r.id][2]), h('span', {}, ROZET[r.id][3]),
      !r.var && r.hedef > 1 && cubuk(r.n / r.hedef * 100), !r.var && r.hedef > 1 && h('em', {}, `${r.n} / ${r.hedef}`)))));
});

export const kayitSayfasi = kok => {
  const coz = (ne, k) => dene(async e => {
    const b = e.target, eski = b.textContent;
    b.disabled = true; b.textContent = t('Çözülüyor…');
    try {
      if (ne === 'sstv') {
        const { resimler } = await api('sstv/coz', 'POST', { ad: k.ad });
        bildir(resimler.length ? t('{0} SSTV resmi bulundu', resimler.length) : t('Bu kayıtta SSTV resmi yok'), resimler.length ? 'iyi' : '');
      } else {
        const { bulunan } = await api('aprs/kayit', 'POST', { ad: k.ad });
        bildir(bulunan ? t('{0} APRS paketi bulundu, APRS sayfasına eklendi', bulunan) : t('Bu kayıtta APRS paketi yok'), bulunan ? 'iyi' : '');
      }
    } finally { b.disabled = false; b.textContent = eski; }
    await ac();
  });
  const ac = dene(async () => {
    const [{ kayitlar }, resimler] = await Promise.all([api('ses/liste'), api('sstv')]);
    kok.replaceChildren(h('h2', {}, 'Ses kayıtları'), h('p', { class: 'not' }, 'Kayıtlar yalnız bu bilgisayarda, veri/kayitlar klasöründe durur.'),
      kayitlar.length ? h('div', { class: 'kayitlar' }, kayitlar.map(k => h('div', { class: 'kayit' }, ikon('dalga'),
        h('div', {}, h('b', { textContent: k.uydu }), h('span', { textContent: `${new Date(k.t * 1000).toLocaleDateString(yerel(), { day: 'numeric', month: 'long' })} ${saat(k.t)}, ${kalan(k.sn)}, ${k.mb} MB` })),
        h('audio', { controls: true, preload: 'none', src: '/api/ses/dosya/' + encodeURIComponent(k.ad) }),
        h('button', { class: 'dg kucuk', title: t('Kayıttaki SSTV resimlerini çöz'), onclick: coz('sstv', k) }, 'SSTV çöz'),
        h('button', { class: 'dg kucuk', title: t('Kayıttaki APRS paketlerini çöz'), onclick: coz('aprs', k) }, 'APRS çöz'),
        h('button', { class: 'dg kucuk', onclick: dene(async () => { if (await onayla(t('Bu kayıt silinsin mi? Geri alınamaz.'))) { await api('ses/dosya/' + encodeURIComponent(k.ad), 'DELETE'); await ac(); } }) }, 'Sil'))))
        : h('div', { class: 'bos bos-kutu' }, ikon('mikrofon'), h('b', {}, 'Henüz kayıt yok'), h('p', {}, 'Kule ekranında "Kaydı başlat"a bas. İstersen Ayarlar sayfasından her geçişin kendiliğinden kaydedilmesini aç.')),
      h('h2', { class: 'ara-bas' }, 'SSTV resimleri'),
      h('p', { class: 'not' }, 'ISS resim yayını yaptığında (genelde PD120) geçişi kaydet; kayıt bitince program resmi kendisi arar. Elle çözmek için kayıttaki "SSTV çöz"e bas.'),
      resimler.length ? h('div', { class: 'sstv-galeri' }, resimler.map(r => h('figure', {},
        h('a', { href: '/api/sstv/dosya/' + encodeURIComponent(r.ad), target: '_blank' }, h('img', { src: '/api/sstv/dosya/' + encodeURIComponent(r.ad), alt: r.ad, loading: 'lazy' })),
        h('figcaption', {}, h('span', { textContent: `${r.ad.replace(/\.png$/, '')}` }),
          h('button', { class: 'dg kucuk', onclick: dene(async () => { if (await onayla(t('Bu resim silinsin mi? Geri alınamaz.'))) { await api('sstv/dosya/' + encodeURIComponent(r.ad), 'DELETE'); await ac(); } }) }, 'Sil')))))
        : h('p', { class: 'bos' }, 'Henüz SSTV resmi yok.'));
  });
  return ac;
};

export const kartSayfasi = (kok, durum, geri) => dene(async () => {
  const D = durum(), a = D.ayar;
  kok.replaceChildren(h('p', { class: 'bos' }, 'Geçişler hesaplanıyor'));
  const gunler = new Map();
  for (const g of await api('hafta')) { const k = new Date(g.bas * 1000).toDateString(); gunler.set(k, [...(gunler.get(k) ?? []), g]); }
  // günde en iyi 3 geçiş: tek sayfaya sığsın
  const satir = [...gunler.values()].slice(0, 7).flatMap(l => l.sort((x, y) => y.el - x.el).slice(0, 3).sort((x, y) => x.bas - y.bas));
  let onceki = '';
  const kisa = s => new Date(s * 1000).toLocaleDateString(yerel(), { weekday: 'short', day: 'numeric', month: 'short' });
  const satirEl = g => {
    const k = kisa(g.bas), yeni = k !== onceki;
    onceki = k;
    return h('tr', { class: yeni ? 'yeni-gun' : '' }, [yeni ? k : '', D.uydular[g.norad].ad, saat(g.bas), saat(g.son), `${yon(g.az_bas)} → ${yon(g.az_son)}`, g.el.toFixed(0) + '°'].map(x => h('td', { textContent: x })));
  };
  const fm = u => u.inis.filter(f => f.mod === 'FM');
  kok.replaceChildren(
    h('div', { class: 'kart-bas' }, h('button', { class: 'dg', onclick: geri }, 'Geri'), h('div', {}, h('h2', {}, 'Cep kartı'), h('p', { class: 'not' }, 'Yazdır, telsizin yanına koy. Geçiş saatleri en çok bir hafta geçerli.')),
      h('button', { class: 'dg ana', onclick: () => print() }, ikon('yazdir'), 'Yazdır')),
    h('div', { class: 'kagit' },
      h('header', {}, h('img', { src: 'simge.svg', alt: '' }), h('div', {}, h('b', { textContent: a.cagri || t('Çağrı yok') }), h('span', { textContent: [a.sehir, D.lokator].filter(Boolean).join(' · ') })), h('em', { textContent: t('Hazırlandı: {0}', new Date().toLocaleDateString(yerel())) })),
      h('div', { class: 'k-frek' }, Object.entries(D.uydular).filter(([n, u]) => a.alarm_uydular.includes(+n) && fm(u).length).map(([n, u]) => h('div', { stil: { '--c': u.renk } }, uyduIkon(n), h('b', { textContent: u.ad }),
        fm(u).map(f => h('p', {}, h('strong', { textContent: (f.hz / 1e6).toFixed(3) }), ' ', h('span', {}, f.ad), f.cikis && h('small', { textContent: t('Gönderme: {0}', t(f.cikis)) })))))),
      satir.length ? h('table', {}, h('thead', {}, h('tr', {}, ['Gün', 'Uydu', 'Doğuş', 'Batış', 'Yön', 'Açı'].map(x => h('th', {}, x)))), h('tbody', {}, satir.map(satirEl)))
        : h('p', {}, 'Bu hafta 20° üstü geçiş yok ya da konum seçilmedi.'),
      h('footer', {}, 'Uydu yaklaşırken frekans yüksek, uzaklaşırken düşük duyulur. Sesin en temiz olduğu frekansı takip et. Göndermeden önce uydunun açık olduğunu doğrula.')));
});
