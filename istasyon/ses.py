"""Geçiş ses kaydı: bilgisayarın mikrofonundan veri/kayitlar/*.wav. Yalnız kullanıcı başlatınca ya da otomatik kaydı açınca."""
import os
import re
import threading
import time
import wave

ORNEK = 22050
EN_UZUN = 20 * 60       # saniye: unutulan kayıt diski doldurmasın
AD = re.compile(r"\d{4}-\d{2}-\d{2}_\d{6}_[A-Za-z0-9-]{1,20}\.wav")


class SesKayit:
    def __init__(self, klasor, akis=None):
        self.klasor = os.path.join(klasor, "kayitlar")
        self._akis_ac = akis or self._mikrofon
        self._kilit = threading.RLock()
        self._akis = self._dosya = None
        self.ad, self.bas, self.seviye, self.hata, self.oto = None, 0.0, 0.0, "", None

    @staticmethod
    def _mikrofon(aygit, geri):
        import sounddevice as sd
        no = None
        if aygit:       # kayıtlı mikrofon çıkarılmışsa varsayılana dönülür
            no = next((i for i, d in enumerate(sd.query_devices()) if d["hostapi"] == 0 and d["max_input_channels"] and d["name"] == aygit), None)
        return sd.RawInputStream(samplerate=ORNEK, channels=1, dtype="int16", device=no, callback=lambda veri, *_: geri(bytes(veri)))

    @staticmethod
    def aygitlar():
        try:
            import sounddevice as sd
            return [d["name"] for d in sd.query_devices() if d["hostapi"] == 0 and d["max_input_channels"]][1:]   # ilki "varsayılan" eşleyicisi
        except Exception:
            return []

    def basla(self, uydu, aygit=""):
        with self._kilit:
            if self.ad:
                return
            os.makedirs(self.klasor, exist_ok=True)
            self.hata, self.seviye = "", 0.0
            uydu = re.sub(r"[^A-Za-z0-9-]", "", uydu)[:20] or "kayit"
            self.ad, self.bas = time.strftime("%Y-%m-%d_%H%M%S_") + uydu + ".wav", time.time()
            yol = os.path.join(self.klasor, self.ad)
            try:
                self._dosya = wave.open(yol, "wb")
                self._dosya.setnchannels(1)
                self._dosya.setsampwidth(2)
                self._dosya.setframerate(ORNEK)
                self._akis = self._akis_ac(aygit, self._gelen)
                self._akis.start()
            except Exception as e:
                self._birak()
                try:
                    os.remove(yol)
                except OSError:
                    pass
                self.hata = "Mikrofon açılamadı"
                raise ValueError(self.hata) from e

    def _gelen(self, veri):
        d = self._dosya
        if d is None:
            return
        try:
            d.writeframesraw(veri)
        except (OSError, ValueError):
            self.hata = "Ses kaydedilemedi"
        ornek = memoryview(veri).cast("h")[::8]
        tepe = max((abs(x) for x in ornek), default=0) / 32768
        self.seviye = max(tepe, self.seviye * 0.8)

    def _birak(self):
        a, d, ad = self._akis, self._dosya, self.ad
        self._akis = self._dosya = self.ad = self.oto = None
        self.seviye = 0.0
        if a:
            try:
                a.stop()
                a.close()
            except Exception:
                pass
        if d:
            d.close()
        return ad

    def dur(self):
        with self._kilit:
            return self._birak()

    def bak(self, gecisler, ayar, adlar, an=None):
        """Otomatik kayıt: izlenen uydu doğunca başlar, batınca biter."""
        an = an or time.time()
        with self._kilit:
            if self.ad and (an - self.bas > EN_UZUN or (self.oto and an > self.oto)):
                self._birak()
            if not self.ad and ayar["oto_kayit"]:
                g = next((g for g in gecisler if g["norad"] in ayar["alarm_uydular"] and g["bas"] <= an < g["son"] - 5), None)
                if g:
                    try:
                        self.basla(adlar[g["norad"]], ayar["mikrofon"])
                        self.oto = g["son"]
                    except ValueError:
                        pass    # hata durumda gösterilir

    def durum(self):
        return {"ad": self.ad, "bas": self.bas if self.ad else None, "seviye": round(self.seviye, 3), "hata": self.hata}

    def liste(self):
        try:
            adlar = [a for a in os.listdir(self.klasor) if AD.fullmatch(a) and a != self.ad]
        except FileNotFoundError:
            return []
        cikan = []
        for a in sorted(adlar, reverse=True):
            b = os.path.getsize(os.path.join(self.klasor, a))
            cikan.append({"ad": a, "t": time.mktime(time.strptime(a[:17], "%Y-%m-%d_%H%M%S")), "uydu": a[18:-4], "sn": max(0, (b - 44) // (ORNEK * 2)), "mb": round(b / 1e6, 1)})
        return cikan

    def yol(self, ad):
        y = os.path.join(self.klasor, ad)
        return y if AD.fullmatch(ad) and ad != self.ad and os.path.isfile(y) else None
