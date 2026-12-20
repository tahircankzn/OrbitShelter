"""Uydu listesi ve yörünge verisi (CelesTrak TLE, yerel önbellekli).

Frekanslar yayımlanmış değerlerdir; uyduların çalışma durumu zamanla değişir, kullanmadan önce kontrol edin.
"""
import json
import os
import threading
import time

import httpx

# inis: dinleme frekansları (Hz); cikis: gönderme bilgisi (yazılım yayın yapmaz); cikis_hz ve ton telsizdeki kanalı bulmak için
UYDULAR = {
    25544: {"ad": "ISS", "tur": "SSTV · röle · APRS", "renk": "#ffb000", "inis": [
        {"hz": 145_800_000, "ad": "Ses ve SSTV (yalnız etkinlikte)", "mod": "FM"},
        {"hz": 437_800_000, "ad": "Röle", "mod": "FM", "cikis": "145.990 MHz, ton 67.0 Hz", "cikis_hz": 145_990_000, "ton": "67.0"},
        {"hz": 145_825_000, "ad": "APRS", "mod": "FM"}]},
    27607: {"ad": "SO-50", "tur": "FM röle", "renk": "#7fa7c9", "inis": [
        {"hz": 436_795_000, "ad": "Röle", "mod": "FM", "cikis": "145.850 MHz, ton 67.0 Hz (uyandırma 74.4 Hz)", "cikis_hz": 145_850_000, "ton": "67.0"}]},
    61781: {"ad": "AO-123", "tur": "FM röle", "renk": "#86b897", "inis": [
        {"hz": 435_400_000, "ad": "Röle", "mod": "FM", "cikis": "145.850 MHz, ton 67.0 Hz", "cikis_hz": 145_850_000, "ton": "67.0"}]},
    57166: {"ad": "METEOR-M2 3", "tur": "Hava görüntüsü (RTL-SDR ister)", "renk": "#a597d0", "inis": [
        {"hz": 137_900_000, "ad": "LRPT görüntü", "mod": "LRPT"}]},
    59051: {"ad": "METEOR-M2 4", "tur": "Hava görüntüsü (RTL-SDR ister)", "renk": "#c98d9e", "inis": [
        {"hz": 137_900_000, "ad": "LRPT görüntü", "mod": "LRPT"}]},
}

URL = "https://celestrak.org/NORAD/elements/gp.php"
YENILEME = 6 * 3600     # CelesTrak en sık 2 saatte bir istenmesini ister


def tle_coz(metin, norad):
    """TLE metninden (satır1, satır2) çıkar; bozuksa ValueError."""
    s = [x.rstrip() for x in metin.splitlines() if x.strip()]
    l1 = next((x for x in s if x.startswith("1 ")), "")
    l2 = next((x for x in s if x.startswith("2 ")), "")
    for l in (l1, l2):
        if len(l) != 69 or l[2:7] != f"{norad:05d}":
            raise ValueError(f"{norad} için geçersiz TLE")
        toplam = sum(int(c) if c.isdigit() else c == "-" for c in l[:68]) % 10
        if str(toplam) != l[68]:
            raise ValueError(f"{norad} için TLE sağlama hatası")
    return l1, l2


class TleDeposu:
    def __init__(self, klasor):
        self.yol = os.path.join(klasor, "tle.json")
        self._kilit = threading.Lock()
        self.kayit = {}         # norad -> {"l1","l2","t"}
        self.hatalar = {}
        self.surum = 0          # her yeni veride artar (önbellek anahtarı)
        try:
            with open(self.yol, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    tle_coz(v["l1"] + "\n" + v["l2"], int(k))
                    self.kayit[int(k)] = v
            self.surum = 1
        except (OSError, ValueError, KeyError, TypeError):
            self.kayit = {}

    def al(self):
        with self._kilit:
            return dict(self.kayit)

    def yenile(self, simdi=None):
        simdi = simdi or time.time()
        degisti = False
        with httpx.Client(timeout=20, follow_redirects=True) as c:
            for n in UYDULAR:
                eski = self.kayit.get(n)
                if eski and simdi - eski["t"] < YENILEME:
                    continue
                try:
                    r = c.get(URL, params={"CATNR": n, "FORMAT": "TLE"})
                    r.raise_for_status()
                    l1, l2 = tle_coz(r.text, n)
                    with self._kilit:
                        self.kayit[n] = {"l1": l1, "l2": l2, "t": simdi}
                        self.hatalar.pop(n, None)
                    degisti = True
                except (httpx.HTTPError, ValueError) as e:
                    self.hatalar[n] = str(e) or type(e).__name__
        if degisti:
            self.surum += 1
            gecici = self.yol + ".tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(self.al(), f)
            os.replace(gecici, self.yol)

    def surekli_yenile(self):
        def dongu():
            while True:
                try:
                    self.yenile()
                except Exception as e:      # iş parçacığı ölmesin; hata arayüzde görünür
                    self.hatalar[0] = str(e)
                # hata varsa 10 dk sonra yeniden dene
                time.sleep(600 if self.hatalar else 1800)
        threading.Thread(target=dongu, daemon=True).start()
