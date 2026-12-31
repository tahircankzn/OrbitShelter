import { t } from './dil.js';

export const QSO_BAGLANTILARI = { '': 'RF', SAT: 'Uydu (RF)', INTERNET: 'İnternet', ECH: 'EchoLink', IRL: 'IRLP' };

export const qsoOrtam = yayilim => ['INTERNET', 'ECH', 'IRL'].includes(yayilim) ? 'internet' : 'rf';

export function qsoBaglanti(q) {
  return t(QSO_BAGLANTILARI[q.yayilim || (q.ortam === 'internet' ? 'INTERNET' : '')]);
}

export function qsoFrekans(q) {
  const gonder = q.mhz == null ? '' : `${q.mhz} MHz`;
  const al = q.alis_mhz == null ? '' : `RX ${q.alis_mhz} MHz`;
  const yonlu = al || q.yayilim === 'SAT';
  return [gonder && (yonlu ? 'TX ' + gonder : gonder), al].filter(Boolean).join(' · ');
}

export function qsoOzet(q) {
  return [q.cagri, q.utc.replace('T', ' ').replace('Z', '') + ' UTC', qsoBaglanti(q),
    q.uydu_adi, qsoFrekans(q), q.mod, q.grid].filter(Boolean).join(' · ');
}
