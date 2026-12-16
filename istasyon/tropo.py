"""Tropo tahmini: VHF/UHF sinyallerinin normalden uzağa gideceği saatler (troposferik kırılma).

Open-Meteo'nun ücretsiz hava tahmininden (yer ve 1000/925/850 hPa seviyeleri: sıcaklık, nem, yükseklik) kırılma indisi
N = 77,6/T · (P + 4810·e/T) hesaplanır ve yerden yukarı N'nin düşüş hızına (dN/dh, N/km) bakılır.
Standart atmosferde dN/dh ≈ −40; ince bir katmanda ≤ −157 tropo kanalı (duct) demektir. Ama basınç seviyeleri
birbirinden 200-800 m uzak, ince katman ortalamada kaybolur. Bu yüzden eşikler kalın katmana göre seçildi
(bizim yorumumuz, resmî bir ölçek değil):
  > −25    zayıf          −25…−55  normal
  −55…−79  iyi (katmanın tamamında süper kırılma)          ≤ −79   çok iyi (içinde kanal olması olası)
2 m'ye 200 m'den yakın seviye kullanılmaz: yer nemi ince katmanda eğimi abartır. Servise yuvarlanmış konum gider.
"""
import math
import time

import httpx

ADRES = "https://api.open-meteo.com/v1/forecast"
SEVIYE = (1000, 925, 850)
SINIF = [(-79, "cok_iyi", "Çok iyi: tropo kanalı olabilir, menzil çok uzar"), (-55, "iyi", "İyi: sinyaller normalden uzağa gider"),
         (-25, "normal", "Normal"), (math.inf, "zayif", "Zayıf: menzil normalden kısa")]


def kirilma(t_c, rh, p_hpa):
    T = t_c + 273.15
    e = rh / 100 * 6.1121 * math.exp(17.502 * t_c / (240.97 + t_c))
    return 77.6 / T * (p_hpa + 4810 * e / T)


def sinif(egim):
    for esik, kod, ad in SINIF:
        if egim <= esik:
            return kod, ad
    return SINIF[-1][1:]


def hesapla(veri):
    """Open-Meteo cevabı → [{t, egim, sinif, ad}] saat saat"""
    h, rakim = veri["hourly"], veri.get("elevation", 0) or 0
    cikan = []
    for i, zaman in enumerate(h["time"]):
        try:
            katman = [(rakim + 2, kirilma(h["temperature_2m"][i], h["relative_humidity_2m"][i], h["surface_pressure"][i]))]
            for p in SEVIYE:
                z = h[f"geopotential_height_{p}hPa"][i]
                if z is not None and z > katman[-1][0] + 200:      # 2 m ile ince katman, yer nemini abartır
                    katman.append((z, kirilma(h[f"temperature_{p}hPa"][i], h[f"relative_humidity_{p}hPa"][i], p)))
        except (TypeError, KeyError):
            continue
        if len(katman) < 2:
            continue
        egim = min((n2 - n1) / ((z2 - z1) / 1000) for (z1, n1), (z2, n2) in zip(katman, katman[1:]))
        kod, ad = sinif(egim)
        cikan.append({"t": zaman, "egim": round(egim), "sinif": kod, "ad": ad})
    return cikan


class Tropo:
    def __init__(self):
        self._bellek = (None, 0.0, None)

    def al(self, konum):
        if not konum:
            raise ValueError("Önce konumunu seç")
        e, b = round(konum[0], 1), round(konum[1], 1)
        anahtar, zaman, sonuc = self._bellek
        if anahtar == (e, b) and time.time() - zaman < 3600:
            return sonuc
        degisken = ["temperature_2m", "relative_humidity_2m", "surface_pressure"] + [
            f"{v}_{p}hPa" for p in SEVIYE for v in ("temperature", "relative_humidity", "geopotential_height")]
        try:
            r = httpx.get(ADRES, params={"latitude": e, "longitude": b, "hourly": ",".join(degisken), "forecast_days": 3,
                                         "timezone": "auto", "timeformat": "unixtime"},
                          headers={"User-Agent": "OrbitShelter"}, timeout=20)
            r.raise_for_status()
        except httpx.HTTPError:
            raise ValueError("Hava tahmini alınamadı. İnternet bağlantısını kontrol et.") from None
        sonuc = {"saatler": hesapla(r.json()), "kaynak": "Open-Meteo", "alindi": time.time()}
        self._bellek = ((e, b), time.time(), sonuc)
        return sonuc
