// Simgeler: tek renk çizgi, rengi yazıdan alır. 24x24.
const YOL = {
  iss: 'M10 10h4v4h-4zM12 5v5M12 14v5M3 6h5v12H3zM16 6h5v12h-5zM8 12h2M14 12h2M3 10h5M3 14h5M16 10h5M16 14h5',
  kup: 'M7 7h10v10H7zM7 12h10M12 7v10M7 7 3 3M17 7l4-4M7 17l-4 4M17 17l4 4',
  hava: 'M9 8h6v6H9zM3 9h6v4H3zM15 9h6v4h-6zM12 14v2M8 20a4 4 0 0 1 8 0M10.5 22a1.5 1.5 0 0 1 3 0',
  kule: 'M12 12 18.5 5.5M4 12a8 8 0 1 0 8-8M8 12a4 4 0 1 0 4-4M12 12h.01',
  kulaklik: 'M4 14v-2a8 8 0 0 1 16 0v2M4 14h3v6H5a1 1 0 0 1-1-1zM20 14h-3v6h2a1 1 0 0 0 1-1z',
  pusula: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M15.5 8.5l-2 5-5 2 2-5z',
  konus: 'M4 5h16v11H9l-5 4zM8 9h8M8 12h5',
  defter: 'M6 3h12v18H6zM6 8h12M10 12h5M10 16h5',
  mikrofon: 'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3M8 21h8',
  dalga: 'M3 12h2M7 8v8M11 4v16M15 7v10M19 10v4',
  hedef: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M12 1v4M12 19v4M1 12h4M19 12h4',
  yazdir: 'M7 9V3h10v6M7 17H4V9h16v8h-3M7 14h10v7H7z',
  genis: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  anten: 'M12 9v12M8 21h8M8.5 5.5a5 5 0 0 0 0 7M15.5 5.5a5 5 0 0 1 0 7M12 9h.01',
  goz: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
  yildiz: 'M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.5l-5.4 3 1.2-6-4.5-4.2 6.1-.7z',
  dag: 'M2 20 9 7l4 7 2-3 7 9zM9 3h.01',
  ay: 'M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5',
  tamam: 'M5 13l4 4L19 7',
  iki: 'M2 9c2-5 5-5 7 0s5 5 7 0 4-4 6-1M2 17c1-3 2.5-3 4 0s3 3 4 0 2.5-3 4 0 3 3 4 0',
  harita: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14',
  resim: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9h.01',
  kitap: 'M12 6c-2-2-5-2-8-2v14c3 0 6 0 8 2 2-2 5-2 8-2V4c-3 0-6 0-8 2zM12 6v14',
  ok: 'M12 3v18M12 3l-6 7M12 3l6 7',
  bayrak: 'M6 21V4M6 4h12l-3 4 3 4H6',
};
const NS = 'http://www.w3.org/2000/svg';
export function ikon(ad) {
  const s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'ikon'); s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', YOL[ad]); s.append(p);
  return s;
}
const UYDU = { 25544: 'iss', 57166: 'hava', 59051: 'hava' };
export const uyduIkon = n => ikon(UYDU[n] ?? 'kup');
document.querySelectorAll('[data-ikon]').forEach(e => e.prepend(ikon(e.dataset.ikon)));
