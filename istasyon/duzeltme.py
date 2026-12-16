"""Yörünge düzeltmesi: kullanıcının gözlediği geçiş anıyla hesaplanan an arasındaki farkı saklar ve uygular.

Uydu hesaptan "fark" saniye geç geçiyorsa TLE'nin başlangıç anı o kadar ileri alınır. Yeni yörünge verisi inince
düzeltme kendiliğinden geçersiz olur, çünkü yeni veri zaten daha doğrudur.
"""
import json
import os
import threading
from datetime import datetime, timedelta, timezone

EN_COK = 180        # saniye; daha büyüğü büyük olasılıkla yanlış basmadır


def tle_kaydir(l1, saniye):
    yil = int(l1[18:20])
    an = datetime(yil + (2000 if yil < 57 else 1900), 1, 1, tzinfo=timezone.utc) + timedelta(days=float(l1[20:32]) - 1, seconds=saniye)
    gun = (an - datetime(an.year, 1, 1, tzinfo=timezone.utc)) / timedelta(days=1) + 1
    y = f"{l1[:18]}{an.year % 100:02}{gun:012.8f}{l1[32:68]}"
    return y + str(sum(int(c) if c.isdigit() else c == "-" for c in y) % 10)


class Duzeltme:
    def __init__(self, klasor):
        self.yol = os.path.join(klasor, "duzeltme.json")
        self._kilit = threading.Lock()
        self.surum = 0
        try:
            with open(self.yol, encoding="utf-8") as f:
                self._d = {int(k): {"l1": str(v["l1"]), "fark": float(v["fark"]), "n": int(v["n"])} for k, v in json.load(f).items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self._d = {}

    def fark(self, norad, l1):
        k = self._d.get(norad)
        return k["fark"] if k and k["l1"] == l1 else 0.0

    def uygula(self, norad, l1):
        f = self.fark(norad, l1)
        return tle_kaydir(l1, f) if f else l1

    def ogren(self, norad, l1, sapma):
        """sapma: gözlenen - hesaplanan (sn), bugünkü düzeltmenin üstüne. Elle basma hatası yarıya bölünerek yumuşatılır."""
        with self._kilit:
            k = self._d.get(norad)
            n = k["n"] if k and k["l1"] == l1 else 0
            yeni = self.fark(norad, l1) + (sapma if n == 0 else sapma / 2)
            if abs(sapma) > EN_COK or abs(yeni) > EN_COK:
                raise ValueError("Fark çok büyük. Geçişin tam ortasında bastığından emin ol.")
            self._d[norad] = {"l1": l1, "fark": round(yeni, 1), "n": n + 1}
            self._yaz()
            return self._d[norad]["fark"]

    def sil(self, norad):
        with self._kilit:
            if self._d.pop(norad, None):
                self._yaz()

    def _yaz(self):
        with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self._d, f)
        os.replace(self.yol + ".tmp", self.yol)
        self.surum += 1
