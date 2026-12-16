// Sesli anons: bilgisayarın kendi konuşma sesi. Dile uygun ses yoksa susar.
import { ingilizce } from './dil.js';

const OKUNUS = { ISS: 'Uluslararası Uzay İstasyonu' };
export const ses = () => globalThis.speechSynthesis?.getVoices().find(v => v.localService && v.lang.toLowerCase().startsWith(ingilizce() ? 'en' : 'tr'));
export const adOku = ad => ingilizce() ? ad : OKUNUS[ad] ?? ad;
export function konus(metin) {
  const v = ses();
  if (!v) return false;
  const s = new SpeechSynthesisUtterance(metin);
  s.voice = v; s.lang = v.lang;
  speechSynthesis.cancel(); speechSynthesis.speak(s);
  return true;
}
globalThis.speechSynthesis?.getVoices();    // ses listesi geç dolar, önceden iste
