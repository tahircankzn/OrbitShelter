// Telsiz sayfası: Türkiye band planı ve "bu frekansta gönderebilir miyim?" denetleyicisi.
import { h, api } from './ortak.js';
import { t, yerel } from './dil.js';

const RENK = { serbest: 'iyi', role_cikis: 'iyi', role_giris: 'iyi', uydu: 'iyi', ozel: 'uyari', kapali: 'kotu', tanimsiz: 'kotu', amator_disi: 'kotu' };
const MHZ = khz => (khz / 1000).toFixed(khz % 5 ? 4 : 3);

function yorum(s) {
  switch (s.gonder) {
    case 'serbest': return t('Gönderme serbest. FM, el telsiziyle en çok 5 W.');
    case 'role_cikis': return t('Röle çıkışı: burayı dinlersin. Bu röleye konuşmak için telsiz {0} MHz\'den gönderir (kayma), rölenin tonu da gerekir.', s.role_gonder.toFixed(4));
    case 'role_giris': return t('Röle girişi: rölenin dinlediği yer. Röle sesi {0} MHz\'den yayınlar.', s.role_dinle.toFixed(4));
    case 'uydu': return t('Uydu bölümü: yalnız uydu dinleme ve görüşmesi için.');
    case 'ozel': return t('Bu bölüm CW, SSB ya da dijital modlar için. Telsizin FM; burada gönderme yapma, dinleyebilirsin.');
    case 'kapali': return t('Türkiye\'de KAPALI. Asla gönderme yapma.');
    default: return t('Gönderme yapma. Dinlemek serbest.');
  }
}

export async function bantKutusu() {
  const plan = await api('bandplan');
  const sonuc = h('div', { class: 'bant-sonuc' });
  const sor = async v => {
    const mhz = parseFloat(String(v).replace(',', '.'));
    if (!(mhz > 0)) return sonuc.replaceChildren();
    const s = await api('bandplan?mhz=' + mhz);
    sonuc.className = 'bant-sonuc ' + RENK[s.gonder];
    sonuc.replaceChildren(h('b', {}, `${s.mhz.toFixed(4)} MHz${s.bant ? ' · ' + s.bant : ''}`), h('span', {}, t(s.ad)), h('p', {}, yorum(s)));
  };
  const giris = h('input', { type: 'text', inputmode: 'decimal', placeholder: '145.500', class: 'mono', oninput: e => sor(e.target.value) });
  const liste = (ad, l) => h('div', {}, h('h4', {}, ad), h('table', { class: 'dinle-tablo bant-tablo' }, ...l.map(s =>
    h('tr', { class: RENK[s.gonder] }, h('td', { class: 'mono' }, s.alt === s.ust ? MHZ(s.alt) : `${MHZ(s.alt)}–${MHZ(s.ust)}`), h('td', {}, h('i'), t(s.ad))))));
  return h('div', { class: 'bant-plan' },
    h('div', { class: 'bas' }, h('h3', {}, 'Bu frekansta gönderebilir miyim?')),
    h('div', { class: 'ic' },
      h('label', { class: 'yan' }, h('span', {}, 'Frekans (MHz)'), giris), sonuc,
      h('p', { class: 'not' }, t('El telsizinde lisans sınıfı fark etmeksizin en çok {0} W. Rölelerde kanal aralığı 12,5 kHz: telsizi dar banda (N) al.', plan.el_w)),
      h('div', { class: 'bant-iki' }, liste('2 m (144–146 MHz)', plan.VHF), liste('70 cm (430–440 MHz)', plan.UHF)),
      h('p', { class: 'not' }, t('Röle kayması: VHF −0,6 MHz, UHF −7,6 MHz. Kaynak: {0}.', plan.kaynak))));
}

// Tropo tahmini: 3 gün, saat saat renkli şerit
const TROPO_RENK = { zayif: '#3a3e44', normal: '#3f5b4b', iyi: '#a8832e', cok_iyi: '#ffb000' };
export async function tropoKutusu() {
  let d;
  try { d = await api('tropo'); } catch (e) { return h('div', { class: 'bant-plan' }, h('h3', {}, 'VHF/UHF yayılım tahmini (tropo)'), h('p', { class: 'not', textContent: e.message })); }
  const s = d.saatler, simdi = Date.now() / 1000;
  const su = s.findLast?.(x => x.t <= simdi) ?? s[0];
  const gunler = new Map();
  for (const x of s) { const k = new Date(x.t * 1000).toLocaleDateString(yerel(), { weekday: 'long', day: 'numeric', month: 'long' }); gunler.set(k, [...(gunler.get(k) ?? []), x]); }
  const iyi = s.filter(x => x.t > simdi && (x.sinif === 'iyi' || x.sinif === 'cok_iyi'));
  const enIyi = s.filter(x => x.t > simdi).sort((a, b) => a.egim - b.egim)[0];
  const sa = x => new Date(x.t * 1000).toLocaleTimeString(yerel(), { hour: '2-digit', minute: '2-digit' });
  return h('div', { class: 'bant-plan tropo' },
    h('div', { class: 'bas' }, h('h3', {}, 'VHF/UHF yayılım tahmini (tropo)')),
    su ? h('div', { class: 'bant-sonuc ' + (su.sinif === 'zayif' ? 'kotu' : su.sinif === 'normal' ? '' : 'iyi') },
      h('b', {}, t('Şimdi')), h('span', { textContent: t(su.ad) }),
      h('p', {}, enIyi ? t('Önümüzdeki 3 günün en iyi zamanı: {0} {1}. Uzak röleleri ve simpleks çağrıyı o zaman dene.',
        new Date(enIyi.t * 1000).toLocaleDateString(yerel(), { weekday: 'long' }), sa(enIyi)) : '')) : '',
    h('div', { class: 'tropo-gunler' }, ...[...gunler].map(([gun, l]) => h('div', { class: 'tropo-gun' }, h('span', { textContent: gun }),
      h('div', { class: 'tropo-serit' }, ...l.map(x => h('i', { stil: { background: TROPO_RENK[x.sinif], opacity: x.t + 3600 < simdi ? .35 : 1 }, title: `${sa(x)} · ${t(x.ad)} (${x.egim} N/km)` })))))),
    h('div', { class: 'tropo-lejant' }, ...['zayif', 'normal', 'iyi', 'cok_iyi'].map(k => h('span', {}, h('i', { stil: { background: TROPO_RENK[k] } }), t({ zayif: 'Zayıf', normal: 'Normal', iyi: 'İyi', cok_iyi: 'Çok iyi' }[k])))),
    h('p', { class: 'not' }, t('{0} saat iyi ya da çok iyi görünüyor. Gece ve sabaha karşı, sıcaklık terselmesinde menzil artar. Kaba bir tahmindir: ince hava katmanlarını göremez. Kaynak: {1} hava tahmini.', iyi.length, d.kaynak)));
}
