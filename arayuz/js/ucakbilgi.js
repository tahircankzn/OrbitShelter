// Seçili uçağın bilgi kartı: havayolu, tip, ülke, pusula (yön + rüzgâr), irtifa çubuğu, telsizle duyulur mu.
import { h } from './ortak.js';
import { t, yerel } from './dil.js';

const HAVAYOLU = {
  THY: 'Türk Hava Yolları', PGT: 'Pegasus', SXS: 'SunExpress', CAI: 'Corendon', AEE: 'Aegean', OAL: 'Olympic',
  DLH: 'Lufthansa', AFR: 'Air France', BAW: 'British Airways', KLM: 'KLM', AUA: 'Austrian', SWR: 'Swiss',
  RYR: 'Ryanair', WZZ: 'Wizz Air', EZY: 'easyJet', LOT: 'LOT', ROT: 'Tarom', UAE: 'Emirates', QTR: 'Qatar Airways',
  ETD: 'Etihad', FDB: 'flydubai', SVA: 'Saudia', MSR: 'EgyptAir', MSC: 'Air Cairo', ELY: 'El Al', AHY: 'Azerbaijan Airlines',
  AFL: 'Aeroflot', KMM: 'KM Malta Airlines', IBE: 'Iberia', ITY: 'ITA Airways', SAS: 'SAS', FIN: 'Finnair',
};
const TIP = {
  A319: 'Airbus A319', A320: 'Airbus A320', A20N: 'Airbus A320neo', A321: 'Airbus A321', A21N: 'Airbus A321neo',
  A332: 'Airbus A330-200', A333: 'Airbus A330-300', A339: 'Airbus A330-900neo', A359: 'Airbus A350-900', A35K: 'Airbus A350-1000',
  A388: 'Airbus A380', A400: 'Airbus A400M', B737: 'Boeing 737-700', B738: 'Boeing 737-800', B739: 'Boeing 737-900',
  B38M: 'Boeing 737 MAX 8', B39M: 'Boeing 737 MAX 9', B752: 'Boeing 757-200', B763: 'Boeing 767-300', B772: 'Boeing 777-200',
  B77W: 'Boeing 777-300ER', B788: 'Boeing 787-8', B789: 'Boeing 787-9', B78X: 'Boeing 787-10', B744: 'Boeing 747-400',
  B748: 'Boeing 747-8', E190: 'Embraer 190', E195: 'Embraer 195', AT75: 'ATR 72-500', AT76: 'ATR 72-600',
  DH8D: 'Dash 8 Q400', CRJ9: 'Bombardier CRJ900', GLEX: 'Bombardier Global Express', C130: 'Lockheed C-130 Hercules',
};
const ULKE = {
  TC: 'Türkiye', SX: 'Yunanistan', '9H': 'Malta', D: 'Almanya', F: 'Fransa', G: 'Birleşik Krallık', EI: 'İrlanda',
  HZ: 'Suudi Arabistan', A6: 'BAE', A7: 'Katar', '4X': 'İsrail', SU: 'Mısır', '4K': 'Azerbaycan', UR: 'Ukrayna',
  YR: 'Romanya', LZ: 'Bulgaristan', SP: 'Polonya', OE: 'Avusturya', HB: 'İsviçre', PH: 'Hollanda', I: 'İtalya',
  EC: 'İspanya', RA: 'Rusya', EP: 'İran', '9A': 'Hırvatistan', YU: 'Sırbistan', OK: 'Çekya', HA: 'Macaristan',
  OY: 'Danimarka', SE: 'İsveç', LN: 'Norveç', OH: 'Finlandiya', CS: 'Portekiz', '5B': 'Kıbrıs', LY: 'Litvanya', YL: 'Letonya',
};
const SQUAWK = { 7700: 'ACİL DURUM bildiriyor', 7600: 'Telsiz arızası bildiriyor', 7500: 'Kaçırma kodu' };

export const ufukKm = ft => 4.12 * (Math.sqrt(Math.max(ft, 0) * 0.3048) + Math.sqrt(2));
const ulke = r => {
  if (!r) return '';
  if (/^N\d/.test(r)) return 'ABD';
  const on = r.split('-')[0];
  return ULKE[on] ?? '';
};
const NS = 'http://www.w3.org/2000/svg';
function s(ad, oz = {}, ...cocuk) {
  const e = document.createElementNS(NS, ad);
  for (const [k, v] of Object.entries(oz)) e.setAttribute(k, v);
  e.append(...cocuk);
  return e;
}

function pusula(u) {
  const cizgiler = [];
  for (let a = 0; a < 360; a += 30) {
    const r = Math.PI * a / 180, uzun = a % 90 === 0;
    cizgiler.push(s('line', { x1: 50 + 40 * Math.sin(r), y1: 50 - 40 * Math.cos(r), x2: 50 + (uzun ? 34 : 37) * Math.sin(r), y2: 50 - (uzun ? 34 : 37) * Math.cos(r), class: 'pz-cizgi' }));
  }
  const harf = [['K', 0], ['D', 90], ['G', 180], ['B', 270]].map(([m, a]) => {
    const r = Math.PI * a / 180;
    return s('text', { x: 50 + 27 * Math.sin(r), y: 50 - 27 * Math.cos(r) + 3.5, class: 'pz-harf' }, t(m));
  });
  const ucak = s('path', { d: 'M12 1.5c1 0 1.6 1.6 1.6 3.6v4l8 5v2.2l-8-2.5v4.4l2.3 1.9v1.6L12 20.6l-3.9 1.1v-1.6l2.3-1.9v-4.4l-8 2.5v-2.2l8-5v-4c0-2 .6-3.6 1.6-3.6z',
    transform: `translate(50 50) rotate(${u.yon ?? 0}) translate(-14 -14) scale(1.17)`, class: 'pz-ucak' });
  const ek = [];
  if (u.ruzgar_yon !== undefined && u.ruzgar_kt > 0) {        // rüzgâr nereden esiyorsa oradan içeri doğru ok
    ek.push(s('g', { transform: `rotate(${u.ruzgar_yon} 50 50)` },
      s('line', { x1: 50, y1: 4, x2: 50, y2: 17, class: 'pz-ruzgar' }), s('path', { d: 'M46 13 L50 19 L54 13 Z', class: 'pz-ruzgar-uc' })));
  }
  return s('svg', { viewBox: '0 0 100 100', class: 'pusula' }, s('circle', { cx: 50, cy: 50, r: 44, class: 'pz-daire' }), ...cizgiler, ...harf, ...ek, ucak);
}

function irtifaCubugu(u) {
  const ust = 45000, yuzde = ft => Math.min(Math.max(ft, 0), ust) / ust * 100;
  const cubuk = h('div', { class: 'irt-cubuk' }, h('div', { class: 'irt-dolu', stil: { width: yuzde(u.irtifa_ft ?? 0) + '%' } }));
  if (u.hedef_ft !== undefined && Math.abs(u.hedef_ft - (u.irtifa_ft ?? 0)) > 300) cubuk.append(h('div', { class: 'irt-hedef', stil: { left: yuzde(u.hedef_ft) + '%' }, title: t('Hedef irtifa') }));
  return h('div', { class: 'irt' }, cubuk, h('div', { class: 'irt-olcek' }, h('span', {}, '0'), h('span', {}, '15.000'), h('span', {}, '30.000'), h('span', {}, '45.000 ft')));
}

// "Bu uçağı dinle": uçağın evresine göre (yerde / meydana yakın alçakta / seyirde) hangi frekansın dinleneceği
const kmArasi = (e1, b1, e2, b2) => {
  const r = Math.PI / 180, a = Math.sin((e2 - e1) * r / 2) ** 2 + Math.cos(e1 * r) * Math.cos(e2 * r) * Math.sin((b2 - b1) * r / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(Math.min(1, a)));
};
export function dinleOneri(u, meydanlar) {
  if (u.enlem === undefined || !meydanlar?.length) return null;
  const m = meydanlar.map(m => ({ ...m, uz: kmArasi(u.enlem, u.boylam, m.enlem, m.boylam) })).sort((a, b) => a.uz - b.uz)[0];
  const bul = re => m.frekans.find(([, ad]) => re.test(ad));
  if (u.yerde && m.uz < 10) {
    const f = bul(/^Yer/) || m.frekans[0];
    return { f, m, neden: t('Uçak {0} meydanında yerde: taksi konuşmaları Yer frekansında.', m.ad) };
  }
  if (!u.yerde && m.uz < 55 && (u.irtifa_ft ?? 0) < 11000) {
    const yak = m.uz > 15 && bul(/Yaklaşma/) && !/Kule/.test(bul(/Yaklaşma/)[1]) ? bul(/Yaklaşma/) : null;
    const f = yak || bul(/Kule/) || m.frekans[0];
    return { f, m, neden: yak ? t('{0} km uzakta alçalıyor ya da tırmanıyor: yaklaşma kontrolüyle konuşuyor.', Math.round(m.uz))
      : t('{0} meydanına {1} km, alçakta: kuleyle konuşuyor.', m.ad, Math.round(m.uz)) };
  }
  return { f: null, m, neden: t('Seyir irtifasında: pilot Ankara Kontrol (saha kontrol) ile konuşur, frekansı bölgeye göre değişir. Telsizde 118–137 MHz arasını tarayarak (Scan) bulabilirsin.') };
}
const tuslar = mhz => mhz.toFixed(3).replace('.', '').split('').join(' ');
function dinleKutusu(u, meydanlar) {
  const o = dinleOneri(u, meydanlar);
  if (!o) return '';
  return h('div', { class: 'uk-dinle' + (o.f ? '' : ' seyir') },
    h('div', { class: 'uk-dinle-bas' }, h('b', {}, 'Bu uçağı dinle'), o.f ? h('strong', { class: 'mono', textContent: o.f[0].toFixed(3) + ' AM' }) : ''),
    o.f ? h('p', {}, h('span', { textContent: `${o.m.ad} · ${t(o.f[1])}` })) : '',
    h('p', { class: 'not', textContent: o.neden }),
    o.f ? h('p', { class: 'not' }, t('Telsizde: F + 3 (frekans modu), sonra {0}. Ekranda AM görünmeli. Yalnız dinle, PTT yok.', tuslar(o.f[0]))) : '');
}

export function kart(u, kapat, meydanlar) {
  const say = (v, b, k = 1) => v === undefined ? '—' : Math.round(v * k).toLocaleString(yerel()) + b;
  const on = (u.cagri || '').slice(0, 3).toUpperCase(), hy = /^[A-Z]{3}\d/.test(u.cagri || '') ? HAVAYOLU[on] : '';
  const ulkeAd = ulke(u.tescil);
  const ufuk = u.irtifa_ft !== undefined && !u.yerde ? ufukKm(u.irtifa_ft) : undefined;
  let trend = '';
  if (u.hedef_ft !== undefined && u.irtifa_ft !== undefined && Math.abs(u.hedef_ft - u.irtifa_ft) > 300)
    trend = (u.hedef_ft > u.irtifa_ft ? '↑ ' : '↓ ') + say(u.hedef_ft, ' ft');
  const acil = SQUAWK[u.squawk] || (u.acil ? t('Acil durum: {0}', u.acil) : '');
  const satir = (ad, deger, ek = '') => h('div', {}, h('span', {}, ad), h('b', {}, deger), ek ? h('small', {}, ek) : '');
  return h('div', { class: 'panel ucak-kart' },
    h('div', { class: 'bas' }, h('h3', {}, u.cagri || u.hex), h('button', { class: 'dg kucuk', onclick: kapat, title: t('Kapat') }, '×')),
    h('div', { class: 'ic' },
      acil ? h('div', { class: 'acil' }, '⚠ ' + t(acil) + ' (' + u.squawk + ')') : '',
      h('p', { class: 'uk-ad' }, hy || t('Havayolu bilinmiyor'), u.tip ? ' · ' + (TIP[u.tip] ?? u.tip) : ''),
      h('p', { class: 'not' }, [u.tescil, ulkeAd && t(ulkeAd), 'ICAO ' + u.hex].filter(Boolean).join(' · ')),
      h('div', { class: 'uk-ust' }, pusula(u),
        h('div', { class: 'uk-deger' },
          satir(t('İrtifa'), u.yerde ? t('yerde') : say(u.irtifa_ft, ' ft'), u.irtifa_ft !== undefined && !u.yerde ? say(u.irtifa_ft, ' m', 0.3048) : ''),
          satir(t('Hız'), say(u.hiz_kt, ' km/h', 1.852), u.mach ? 'Mach ' + u.mach.toFixed(2) : ''),
          satir(t('Yön'), say(u.yon, '°'), trend))),
      irtifaCubugu(u),
      h('div', { class: 'uk-izgara' },
        satir(t('Dikey'), u.dikey === undefined ? '—' : (u.dikey > 0 ? '+' : '') + say(u.dikey, ' ft/dk')),
        satir(t('Dış hava'), u.sicaklik === undefined ? '—' : say(u.sicaklik, ' °C')),
        satir(t('Rüzgâr'), u.ruzgar_kt === undefined ? '—' : say(u.ruzgar_kt, ' km/h', 1.852), u.ruzgar_yon === undefined ? '' : say(u.ruzgar_yon, '°')),
        satir('Squawk', u.squawk || '—')),
      dinleKutusu(u, meydanlar),
      h('p', { class: 'uk-duy' + (u.duyulur ? ' evet' : '') },
        u.km === undefined || ufuk === undefined ? t('Uzaklık bilinmiyor')
          : u.duyulur ? t('Pilotu telsizle duyabilirsin: uçak {0} km uzakta, radyo ufku {1} km.', Math.round(u.km), Math.round(ufuk))
            : t('Telsizle duyulmaz: uçak {0} km uzakta, radyo ufku {1} km.', Math.round(u.km), Math.round(ufuk)))));
}
