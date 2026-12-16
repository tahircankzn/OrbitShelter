// Gemi ekranı: aisstream.io'dan (ya da denemeden) gemiler, haritada ve listede; deniz telsizi rehberi.
import { $, h, api, dene } from './ortak.js';
import { t, yerel } from './dil.js';
import * as harita from './harita.js';

let d = null, acik = false, secili = null;
const MOD = [['kapali', 'Kapalı'], ['internet', 'İnternet'], ['deneme', 'Deneme']];

export function gemiSayfasi() {
  $('#g-mod').replaceChildren(...MOD.map(([m, ad]) => h('button', { 'data-m': m, onclick: dene(async () => { d = await api('gemiler', 'POST', { mod: m }); secili = null; ciz(); }) }, ad)));
  al(); setInterval(() => { if (!document.hidden && (acik || (d && d.mod !== 'kapali'))) al(); }, 3000);
}
export function gemiSayfaDegisti(s) {
  acik = s === 'gemiler';
  harita.gemiGoster(acik);
  if (acik) al();
}
async function al() { try { d = await api('gemiler'); ciz(); } catch { /* sunucu durumu üst barda görünür */ } }

function sec(k, git) {
  secili = secili === k && !git ? null : k;
  const g = d.gemiler.find(x => x.mmsi === k);
  if (git && g) harita.odakla(g.enlem, g.boylam);
  ciz();
}

const kt = v => v === null || v === undefined ? '—' : `${v.toFixed(1)} kn (${Math.round(v * 1.852)} km/h)`;
function ciz() {
  if (!d) return;
  harita.gemiCiz(d.gemiler.map(g => ({ ...g, kimlik: g.mmsi, ad: g.ad || String(g.mmsi) })), secili, k => sec(k));
  if (!acik) return;
  document.querySelectorAll('#g-mod button').forEach(b => b.classList.toggle('acik', b.dataset.m === d.mod));
  const satir = (renk, metin) => h('div', { class: 'hap ' + renk }, h('i'), h('span', {}, metin));
  $('#g-durum').replaceChildren(
    d.mod === 'kapali' ? satir('', 'Kapalı') : d.mod === 'deneme' ? satir('uyari', 'DENEME: bu gemiler gerçek değil.')
      : satir(d.hata ? 'kotu' : d.bagli ? 'iyi' : 'uyari', d.hata || (d.bagli ? t('Veri geliyor · {0} mesaj', d.mesaj) : 'Bağlanıyor…')),
    ...(d.anahtar ? [] : [h('p', { class: 'not' }, 'İnternet modu için aisstream.io sitesinden ücretsiz bir hesap aç (GitHub ile giriş), "API Keys" bölümünden anahtar oluştur ve Ayarlar sayfasına yapıştır.')]),
    ...(d.mod === 'internet' ? [h('p', { class: 'not' }, t('Veri: {0}. Kıyıdaki gönüllü alıcılardan. Servise yalnız yuvarlanmış bir bölge gider.', d.kaynak))] : []));
  const g = secili && d.gemiler.find(x => x.mmsi === secili);
  $('#g-ayrinti').hidden = !g;
  if (g) $('#g-ayrinti').replaceChildren(h('div', { class: 'bas' }, h('h3', { textContent: g.ad || String(g.mmsi) }), h('button', { class: 'dg kucuk', onclick: () => sec(g.mmsi) }, '×')),
    h('div', { class: 'ic' },
      h('p', {}, h('span', { class: 'g-tip', stil: { '--c': g.renk } }, t(g.tip)), g.boy_m ? ` · ${g.boy_m} m` : '', g.durum ? ' · ' + t(g.durum) : ''),
      h('div', { class: 'uk-izgara' },
        h('div', {}, h('span', {}, 'Hız'), h('b', {}, kt(g.hiz_kt))),
        h('div', {}, h('span', {}, 'Yön'), h('b', {}, g.yon === null || g.yon === undefined ? '—' : Math.round(g.yon) + '°')),
        h('div', {}, h('span', {}, 'Uzaklık'), h('b', {}, g.km === undefined ? '—' : g.km.toLocaleString(yerel()) + ' km')),
        h('div', {}, h('span', {}, 'Gidiyor'), h('b', { textContent: g.hedef || '—' }))),
      h('p', { class: 'not', textContent: ['MMSI ' + g.mmsi, g.cagri && t('Çağrı işareti: {0}', g.cagri)].filter(Boolean).join(' · ') }),
      h('p', { class: 'not' }, 'Bu gemi çağrılırsa Kanal 16\'da (156.800) adıyla duyulur.')));
  const l = d.gemiler;
  $('#g-say').textContent = l.length || '';
  const kutu = $('#g-liste');
  if (kutu.matches(':hover') && kutu.querySelector('.gecis') && l.length) return;
  kutu.replaceChildren(...(l.length ? l.map(g => h('button', { class: 'gecis' + (g.mmsi === secili ? ' sec' : ''), stil: { '--c': g.renk }, onclick: () => sec(g.mmsi, true) },
    h('i'), h('b', { textContent: g.ad || String(g.mmsi) }), h('span', { class: 'sa' }, g.km === undefined ? '' : g.km.toLocaleString(yerel()) + ' km'),
    h('span', { textContent: [t(g.tip), g.durum && t(g.durum)].filter(Boolean).join(' · ') }),
    h('span', { class: 'sa' }, g.hiz_kt ? `${g.hiz_kt.toFixed(1)} kn` : '')))
    : [h('p', { class: 'kur not' }, d.mod === 'kapali' ? 'Kapalı. İnternet ile gerçek gemileri, Deneme ile örnek ekranı görebilirsin.' : 'Henüz gemi yok.')]));
}
