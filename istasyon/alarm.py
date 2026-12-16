"""Geçiş alarmı. Pencere kapalıyken de çalışsın diye tarayıcıda değil burada tutulur."""
import logging
import threading
import time
from datetime import datetime

YON = {"tr": ("K", "KD", "D", "GD", "G", "GB", "B", "KB"), "en": ("N", "NE", "E", "SE", "S", "SW", "W", "NW")}
METIN = {
    "tr": {"yakin": "{ad}, {dk} dk sonra {yon} yönünden doğuyor. En fazla {el}°", "dogdu": "{ad} şu an görünüyor. Batışa {dk} dk"},
    "en": {"yakin": "{ad} rises in {dk} min from {yon}, up to {el}°", "dogdu": "{ad} is visible now, sets in {dk} min"},
}


def gece(an):
    return not 8 <= datetime.fromtimestamp(an).hour < 23


class Alarm:
    def __init__(self, gecisler, ayar, adlar, bildir, dil):
        """gecisler(): liste, ayar(): sözlük, adlar: {norad: ad}, bildir(metin, sesli), dil(): tr|en"""
        self.gecisler, self.ayar, self.adlar, self.bildir, self.dil = gecisler, ayar, adlar, bildir, dil
        self._duyuruldu = []        # (norad, bitiş, tür)

    def _ilk(self, g, tur, an):
        # bitiş saati yeniden hesapta birkaç saniye oynayabilir
        if any(n == g["norad"] and t == tur and abs(s - g["son"]) < 600 for n, s, t in self._duyuruldu):
            return False
        self._duyuruldu = [x for x in self._duyuruldu if x[1] > an - 86400] + [(g["norad"], g["son"], tur)]
        return True

    def bak(self, an=None):
        an = an or time.time()
        a = self.ayar()
        dil = self.dil()
        for g in self.gecisler():
            if g["norad"] not in a["alarm_uydular"] or g["son"] <= an:
                continue
            kala = g["bas"] - an
            tur = "dogdu" if kala <= 0 else "yakin" if kala <= a["alarm_dk"] * 60 else None
            if not tur or not self._ilk(g, tur, an):
                continue
            dk = max(1, round((g["son"] - an if tur == "dogdu" else kala) / 60))
            metin = METIN[dil][tur].format(ad=self.adlar[g["norad"]], dk=dk, yon=YON[dil][round(g["az_bas"] / 45) % 8], el=round(g["el"]))
            self.bildir(metin, a["alarm_ses"] and not (a["gece_sessiz"] and gece(an)))

    def siradaki(self, an=None):
        an = an or time.time()
        izlenen = self.ayar()["alarm_uydular"]
        return next((g for g in self.gecisler() if g["norad"] in izlenen and g["bas"] > an), None)

    def surekli(self, dur: threading.Event, aralik=5):
        while not dur.wait(aralik):
            try:
                self.bak()
            except Exception:       # bir hata alarmı tümüyle susturmasın
                logging.exception("Alarm denetimi başarısız")
