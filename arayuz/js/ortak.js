// Küçük yardımcılar. Kullanıcı verisi her zaman metin olarak yazılır (innerHTML yok).
// h() içindeki yazılar sözlükten çevrilir; çevrilmemesi gereken kullanıcı verisi textContent ile verilir.
import { t, yerel, ingilizce } from './dil.js';
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export function h(ad, oz = {}, ...cocuk) {
  const e = document.createElement(ad);
  for (const [k, v] of Object.entries(oz)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (k === 'stil') for (const [a, b] of Object.entries(v)) e.style.setProperty(a, b);
    else if (k === 'title') e.title = t(v);
    else if (k in e) e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...cocuk.flat().filter(c => c !== null && c !== undefined && c !== false && c !== '').map(c => typeof c === 'string' ? t(c) : c));
  return e;
}

export async function api(yol, yontem = 'GET', govde, basliklar = {}) {
  const r = await fetch('/api/' + yol, govde === undefined ? { method: yontem }
    : { method: yontem, headers: { 'Content-Type': 'application/json', ...basliklar }, body: JSON.stringify(govde) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === 'string' ? t(d.detail) : t('İstek başarısız ({0})', r.status));
  return d;
}

export function bildir(metin, tur = '', sure = 5000) {
  const e = h('div', { class: tur }, metin);
  $('#bildirimler').append(e);
  setTimeout(() => e.remove(), sure);
}
export const dene = fn => async (...a) => { try { return await fn(...a); } catch (e) { bildir(e.message, 'kotu'); } };

export function onayla(metin, evet) {
  const d = $('#onay');
  $('p', d).textContent = metin;
  const b = $('#onay-evet');
  b.textContent = evet ?? t('Sil'); b.classList.toggle('kotu', !evet);
  d.returnValue = '';
  d.showModal();
  return new Promise(ok => d.addEventListener('close', () => ok(d.returnValue === '1'), { once: true }));
}

export const saat = an => new Date(an * 1000).toLocaleTimeString(yerel(), { hour: '2-digit', minute: '2-digit' });
export function gun(an) {
  const d = new Date(an * 1000), b = new Date(); b.setHours(0, 0, 0, 0);
  const f = Math.floor((d - b) / 864e5);
  return f === 0 ? t('Bugün') : f === 1 ? t('Yarın') : d.toLocaleDateString(yerel(), { weekday: 'long' });
}
export function kalan(s) {
  s = Math.max(0, Math.round(s));
  const p = n => String(n).padStart(2, '0');
  return s >= 3600 ? t('{0} sa {1} dk', Math.floor(s / 3600), p(Math.floor(s % 3600 / 60))) : `${p(Math.floor(s / 60))}:${p(s % 60)}`;
}
const YON = ['K', 'KD', 'D', 'GD', 'G', 'GB', 'B', 'KB'];
const YON_EN = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
export const yon = az => (ingilizce() ? YON_EN : YON)[Math.round(az / 45) % 8];
export const frek = hz => {
  const s = String(Math.round(hz / 10)).padStart(8, '0');
  return [s.slice(0, -5) + '.' + s.slice(-5, -2), s.slice(-2)];
};
