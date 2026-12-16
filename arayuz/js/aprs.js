// APRS ekranı: telsizin sesini (144.800) bilgisayarda çözer, istasyonları haritada gösterir.
import { $, h, api, dene, saat } from './ortak.js';
import { t, yerel } from './dil.js';
import * as harita from './harita.js';

let d = null, acik = false, secili = null;
// sade, birbirinden ayrılan tonlar; sarı seçili istasyona ve uyarılara kalsın
const RENK = { '>': '#c9b27f', k: '#c9b27f', u: '#c9b27f', j: '#c9b27f', v: '#c9b27f', '<': '#c9b27f', b: '#c9b27f', '[': '#86b897',
  '-': '#7fa7c9', y: '#7fa7c9', '#': '#a597d0', '&': '#a597d0', r: '#a597d0', _: '#8fb8c4' };
const renk = s => RENK[(s.simge || '  ')[1]] || '#9aa0a6';

export function aprsSayfasi() {
  $('#a-basla').onclick = dene(async () => { d = await api('aprs', 'POST', { is: d?.acik ? 'dur' : 'basla' }); ciz(); });
  $('#a-deneme').onclick = dene(async () => { d = await api('aprs', 'POST', { is: 'deneme' }); ciz(); });
  setInterval(() => { if (!document.hidden && (acik || d?.acik)) al(); }, 2000);
}
export function aprsSayfaDegisti(s) {
  acik = s === 'aprs';
  harita.aprsGoster(acik);
  if (acik) al();
}
async function al() { try { d = await api('aprs'); ciz(); } catch { /* sunucu durumu üst barda görünür */ } }

function sec(k, git) {
  secili = secili === k && !git ? null : k;
  const s = d.istasyonlar.find(x => x.cagri === k);
  if (git && s?.enlem !== undefined) harita.odakla(s.enlem, s.boylam);
  ciz();
}

function ciz() {
  if (!d) return;
  harita.aprsCiz(d.istasyonlar.map(s => ({ ...s, kimlik: s.cagri, ad: s.cagri, renk: renk(s) })), secili, k => sec(k));
  if (!acik) return;
  $('#a-basla').textContent = t(d.acik ? 'Dinlemeyi durdur' : 'Dinlemeye başla');
  $('#a-basla').classList.toggle('ana', !d.acik);
  $('#a-seviye').style.width = Math.min(100, Math.sqrt(d.seviye) * 100) + '%';
  $('#a-durum').replaceChildren(h('div', { class: 'hap ' + (d.hata ? 'kotu' : d.acik ? 'iyi' : '') }, h('i'),
    h('span', {}, d.hata || (d.acik ? t('Dinleniyor · {0} paket', d.paket_say) : 'Kapalı'))),
    d.acik && d.seviye < 0.02 ? h('p', { class: 'not' }, 'Ses çok düşük: kablo takılı mı, telsizin sesi açık mı?') : '',
    d.acik && d.seviye > 0.95 ? h('p', { class: 'not' }, 'Ses çok yüksek (kırpılıyor): telsizin sesini biraz kıs.') : '');
  $('#a-paketler').replaceChildren(...(d.paketler.length ? d.paketler.slice(0, 12).map(p => h('div', { class: 'a-paket' },
    h('span', { class: 'mono', textContent: saat(p.t) }), h('b', { textContent: p.kaynak }), h('span', { textContent: p.bilgi }))) : [h('p', { class: 'not' }, 'Henüz paket yok.')]));
  const su = secili && d.istasyonlar.find(x => x.cagri === secili);
  $('#a-ayrinti').hidden = !su;
  if (su) $('#a-ayrinti').replaceChildren(h('div', { class: 'bas' }, h('h3', { textContent: su.cagri }), h('button', { class: 'dg kucuk', onclick: () => sec(su.cagri) }, '×')),
    h('div', { class: 'ic' },
      su.deneme ? h('p', { class: 'not' }, 'DENEME: bu istasyon gerçek değil.') : '',
      h('p', {}, [su.simge_ad && t(su.simge_ad), su.km !== undefined && t('{0} km uzakta', su.km), su.hiz_kmh ? `${su.hiz_kmh} km/h` : '', su.yon !== undefined && su.hiz_kmh ? `${su.yon}°` : ''].filter(Boolean).join(' · ')),
      su.yorum ? h('p', { textContent: su.yorum }) : '',
      h('p', { class: 'not', textContent: t('Yol: {0}', su.yol?.length ? su.yol.join(', ') : t('doğrudan')) }),
      h('p', { class: 'not', textContent: t('Son paket {0}, toplam {1}', saat(su.t), su.say) })));
  const l = d.istasyonlar;
  $('#a-say').textContent = l.length ? l.length : '';
  $('#a-liste').replaceChildren(...(l.length ? l.map(s => h('button', { class: 'gecis' + (s.cagri === secili ? ' sec' : ''), stil: { '--c': renk(s) }, onclick: () => sec(s.cagri, true) },
    h('i'), h('b', { textContent: s.cagri }), h('span', { class: 'sa' }, s.km === undefined ? '' : s.km.toLocaleString(yerel()) + ' km'),
    h('span', { textContent: [s.simge_ad && t(s.simge_ad), s.enlem === undefined ? t('konum yok') : '', s.yorum].filter(Boolean).join(' · ').slice(0, 70) }),
    h('span', { class: 'sa', textContent: saat(s.t) })))
    : [h('p', { class: 'kur not' }, d.acik ? 'Dinleniyor. APRS paketleri genelde birkaç dakikada bir gelir.' : 'Dinlemeye başla. Telsiz yoksa Deneme ile ekranı görebilirsin.')]));
}
