"""Uydu geçişinde telsizi Doppler'e en uygun kanala geçirir. Yalnız kanal seçer, yayın başlatmaz. Tuşlar kilitliyse önce kilidi açar.

Kanallar telsizden okunan listeden bulunur: uydu rölesinin iniş frekansına yakın, aynı çıkış frekansı ve tonu olanlar.
Bellek okumak telsizin mandalını 6 sn kilitlediği için geçiş sırasında yapılmaz; yalnız geçiş başında bir kez doğrulanır.
"""
import logging
import threading
import time

from .telsiz import Yayinda

ONCE_SN = 45                # uydu doğmadan bu kadar önce ilk kanala geç (doğrulama ve mandal kilidi geçişten önce bitsin)
YAKIN_HZ = 15_000           # nominal inişten bu kadar uzaktaki kanallar uydunun Doppler basamağı sayılır
PAY_HZ = 500                # iki kanalın ortasında gidip gelmesin


def basamaklar(inis, kanallar):
    """Uydu rölesinin telsizdeki kanalları, yüksek frekanstan alçağa."""
    return sorted((k for k in kanallar if abs(k["hz"] - inis["hz"]) <= YAKIN_HZ and k["tx_hz"] == inis["cikis_hz"]
                   and k["ton"] == inis["ton"]), key=lambda k: -k["hz"])


def sec(adaylar, hz, simdiki=None):
    """Duyulacak frekansa en yakın kanal; şimdiki kanal neredeyse o kadar yakınsa değiştirme."""
    iyi = min(adaylar, key=lambda k: abs(k["hz"] - hz))
    eski = next((k for k in adaylar if k["no"] == simdiki), None)
    return eski if eski and abs(eski["hz"] - hz) <= abs(iyi["hz"] - hz) + PAY_HZ else iyi


class OtoKanal:
    def __init__(self, radyo, uydular, gecisler, duyulan):
        """uydular: {norad: {ad, inis}}; gecisler(): izlenen geçişler; duyulan(norad, hz): Doppler'li frekans ya da None"""
        self.radyo, self.uydular, self.gecisler, self.duyulan = radyo, uydular, gecisler, duyulan
        self.acik, self.hata, self.uyari = False, "", ""
        self.gecis, self.kanal, self._ilk, self._adaylar = None, None, None, {}
        self._dur, self._kilit = threading.Event(), threading.Lock()

    def ac(self):
        with self._kilit:
            if self.acik:
                return
            kanallar = self.radyo.kanallar or self.radyo.kanal_oku()
            a = {}
            for n, u in self.uydular.items():
                for i in u["inis"]:
                    if "cikis_hz" in i and (b := basamaklar(i, kanallar)):
                        a[n] = (i["hz"], b)
            if not a:
                raise ValueError("Telsizde uydu rölesi kanalı bulunamadı")
            k = self._konum()
            self.uyari = "Telsizde çift dinleme açık. Uydu için RxMode menüsünü MAIN ONLY yap." if k["cift"] else ""
            self._adaylar, self.gecis, self.kanal, self._ilk, self.hata = a, None, None, k["kanal"], ""
            self._dur, self.acik = threading.Event(), True
            threading.Thread(target=self._dongu, args=(self._dur,), daemon=True).start()

    def kapat(self, hata=""):
        self._dur.set()
        self.acik, self.gecis, self.kanal, self.hata = False, None, None, hata

    def _konum(self):
        k = self.radyo.konum_oku()
        if k["kanal"] is None:
            raise ValueError("Telsiz frekans modunda. Kanal moduna al (VFO / MR), sonra yeniden dene.")
        return k

    def _dongu(self, dur):
        while not dur.wait(1):
            try:
                self.adim(time.time(), dur)
            except Yayinda:
                pass                            # konuşma bitince yeniden denenir
            except ValueError as e:
                if not dur.is_set():
                    self.kapat(str(e))
                return
            except Exception:
                logging.exception("Otomatik kanal durdu")
                self.kapat("Otomatik kanal beklenmedik bir hatayla durdu")
                return

    def adim(self, an, dur=None):
        if not self.radyo.acik:
            raise ValueError("Telsiz bağlı değil")
        if not self.radyo.bagli() or self.radyo.yayinda():
            return
        if self.gecis and an > self.gecis["son"]:
            if self._ilk:
                self.radyo.kanala_git(self._ilk)        # geçişten önceki kanala dön
            self.gecis = self.kanal = self._ilk = None
        g = self.gecis or next((g for g in self.gecisler() if g["norad"] in self._adaylar and g["bas"] - ONCE_SN <= an <= g["son"]), None)
        if g is None:
            return
        hz, adaylar = self._adaylar[g["norad"]]
        duyulan = self.duyulan(g["norad"], hz)
        if duyulan is None or (dur and dur.is_set()):
            return
        k = sec(adaylar, duyulan, self.kanal and self.kanal["no"])
        if self.kanal and k["no"] == self.kanal["no"]:
            return
        ilk = self.gecis is None
        dogrula = ilk and an < g["bas"] - 10            # geçiş sürerken mandalı kilitleme
        if dogrula:
            self._ilk = self._konum()["kanal"]
        self.radyo.kanala_git(k["no"])
        if dogrula and self.radyo.konum_oku()["kanal"] != k["no"]:
            raise ValueError("Telsiz kanalı değiştirmedi. Ana ekranda ve kanal modunda olduğuna bak, sonra yeniden aç.")
        if not (dur and dur.is_set()):
            self.gecis, self.kanal = g, k

    def durum(self):
        s = None
        if self.acik and not self.gecis:
            g = next((g for g in self.gecisler() if g["norad"] in self._adaylar), None)
            s = g and {"ad": self.uydular[g["norad"]]["ad"], "bas": g["bas"]}
        return {"acik": self.acik, "hata": self.hata, "uyari": self.uyari if self.acik else "", "sonraki": s,
                "uydu": self.uydular[self.gecis["norad"]]["ad"] if self.gecis else None,
                "kanal": {"no": self.kanal["no"], "ad": self.kanal["ad"]} if self.kanal else None}
