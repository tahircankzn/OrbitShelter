"""Canlı SSTV: mikrofondan (telsizin sesi) dinler, resim gelirken satır satır çözer, bitince PNG olarak kaydeder.

Çözme işi sstv.py'dedir; burada ses parça parça frekansa çevrilir, resim başlayınca (VIS) birikenler aralıklarla yeniden çözülür.
"""
import io
import logging
import os
import queue
import threading
import time

import numpy as np

from . import ses_aygitlari, sstv

ORNEK = 22050
BLOK, PAY = 16384, 4096         # ~0,75 sn'lik parça; iki yanında süzgecin kenar hatasını örten pay
KOPUK = 30                      # bu kadar satır üst üste senkron yoksa yayın bitmiştir
KOYU = 22


class Cozucu:
    """Ses parçalarını alır; resim: {no, mod, satir, toplam, bitti, rgb}. Biten resimde bitince(resim) çağrılır."""

    def __init__(self, fs=ORNEK, bitince=lambda resim: None):
        self.fs, self.bitince, self.resim, self.no = fs, bitince, None, 0
        self._ham, self._f = np.zeros(PAY, np.float32), np.empty(0, np.float32)
        self._bas = self._kod = None
        self._son, self._sure = 0, 0.0

    def isle(self, x):
        self._ham = np.concatenate([self._ham, x])
        while len(self._ham) >= BLOK + 2 * PAY:
            fr = sstv.anlik_frekans(self._ham[:BLOK + 2 * PAY], self.fs)[PAY:PAY + BLOK]
            self._f, self._ham = np.concatenate([self._f, fr]), self._ham[BLOK:]
            self._adim()

    def bitir(self):
        """Dinleme durdu: yarım resim varsa olduğu kadarıyla biter."""
        self.isle(np.zeros(BLOK + PAY, np.float32))
        if self._kod is not None:
            self._coz(son=True)

    def _adim(self):
        if self._kod is not None:                               # yayın koptu, yenisi başladı: eskisi biter
            a = max(0, len(self._f) - int(2.5 * self.fs))
            v = sstv.vis_bul(self._f[a:], self.fs)
            kes = a + v[0][0] - int(0.91 * self.fs) if v else 0     # VIS başlığı 910 ms
            if kes > self._bas:
                kalan, self._f = self._f[kes:].copy(), self._f[:kes]
                self._coz(son=True)
                self._f = kalan
        if self._kod is None:
            v = sstv.vis_bul(self._f, self.fs)
            if not v:
                self._f = self._f[-int(1.5 * self.fs):]
                return
            bas, self._kod = v[0]
            a = max(0, bas - self.fs // 20)
            self._f, self._bas, self._son, self._sure = self._f[a:].copy(), bas - a, 0, 0.0
            self.no += 1
        if len(self._f) - self._son >= max(1.5, 4 * self._sure) * self.fs or self._doldu():
            self._coz()

    def _olcu(self):
        m, ms = sstv.MODLAR[self._kod], self.fs / 1000
        kat = 2 if m["tur"] == "pd" else 1                      # PD'de bir taramada iki satır gelir
        return m, m["ilk"] * ms, m["T"] * ms, kat, m["sat"] // kat

    def _doldu(self):
        _, ilk, T, _, tarama = self._olcu()
        return len(self._f) - self._bas >= ilk + tarama * T * 1.003     # ses kartı saat farkı payı

    def _coz(self, son=False):
        m, ilk, T, kat, tarama = self._olcu()
        t0 = time.perf_counter()
        rgb, ad, gecerli = sstv.resim_coz(self._f, self.fs, self._bas, self._kod)
        self._sure, self._son = time.perf_counter() - t0, len(self._f)
        gecen = min(tarama, max(0, int((len(self._f) - self._bas - ilk) / T)))
        gecerli = min(gecerli, gecen * kat)
        koptu = gecen * kat - gecerli > KOPUK * kat
        bitti = son or koptu or self._doldu()
        rgb[(gecerli if koptu or son else gecen * kat):] = KOYU
        resim = {"no": self.no, "mod": ad, "satir": gecerli if bitti else gecen * kat, "toplam": m["sat"], "bitti": bitti, "rgb": rgb}
        if not bitti:
            self.resim = resim
            return
        # kopan yayının ardından gelen yeni resmin başlangıcı kaybolmasın: son geçerli satırdan sonrası yeniden aranır
        self._f = self._f[min(len(self._f), self._bas + int(ilk + gecerli / kat * T)):].copy()
        self._kod = self._bas = None
        if gecerli < 16:                                        # gürültüden çıkan yanlış başlangıç
            self.resim = None
            return
        self.resim = resim
        self.bitince(resim)


class DenemeSesi:
    """Mikrofon yerine programın ürettiği resim sesini dört kat hızlı verir."""

    def __init__(self, geri, bitince, hiz=4):
        self.geri, self.bitince, self.hiz, self._dur = geri, bitince, hiz, threading.Event()

    def start(self):
        threading.Thread(target=self._calis, daemon=True).start()

    def _calis(self):
        x = sstv.kodla(deneme_resmi(), 8)
        x = np.concatenate([np.zeros(ORNEK // 2, np.float32), x, np.zeros(ORNEK, np.float32)])
        x += np.random.default_rng(1).normal(0, 0.02, len(x)).astype(np.float32)
        ham = (np.clip(x, -1, 1) * 32767).astype(np.int16)
        for i in range(0, len(ham), 2048):
            if self._dur.wait(2048 / ORNEK / self.hiz):
                return
            self.geri(ham[i:i + 2048].tobytes())
        self.bitince(self)

    def stop(self):
        self._dur.set()

    def close(self):
        pass


def deneme_resmi():
    """Robot 36 boyunda renk çubukları ve yazı."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (320, 240), (12, 18, 40))
    c = ImageDraw.Draw(im)
    for i, r in enumerate([(255, 255, 255), (255, 220, 0), (0, 220, 230), (0, 200, 70), (220, 60, 200), (230, 40, 40), (40, 70, 230), (20, 20, 20)]):
        c.rectangle([i * 40, 150, i * 40 + 39, 239], fill=r)
    c.arc([-60, 95, 380, 420], 180, 360, fill=(70, 130, 255), width=5)
    c.text((160, 45), "ORBITSHELTER", fill=(255, 176, 0), font=ImageFont.load_default(34), anchor="mm")
    c.text((160, 82), "SSTV DENEME / TEST", fill=(235, 235, 235), font=ImageFont.load_default(20), anchor="mm")
    return np.asarray(im)


class CanliSstv:
    def __init__(self, klasor, akis=None):
        self.klasor, self._akis_ac = klasor, akis or self._mikrofon
        self._kilit = threading.RLock()
        self._akis = self._kuyruk = None
        self._cozucu, self._kaydedilen = Cozucu(), None
        self.acik, self.deneme, self.hata, self.seviye, self.oturum = False, False, "", 0.0, 0

    @staticmethod
    def _mikrofon(aygit, geri):
        import sounddevice as sd
        no = ses_aygitlari.sec(sd, aygit)
        return sd.RawInputStream(samplerate=ORNEK, channels=1, dtype="int16", device=no, blocksize=2048,
                                 callback=lambda veri, *_: geri(bytes(veri)))

    def basla(self, aygit="", deneme=False):
        with self._kilit:
            if self.acik:
                return
            self.hata, self.seviye = "", 0.0
            k = queue.Queue(maxsize=400)

            def gelen(veri):
                try:
                    k.put_nowait(veri)
                except queue.Full:
                    pass
            try:
                akis = DenemeSesi(gelen, self._deneme_bitti) if deneme else self._akis_ac(aygit, gelen)
                self._akis, self._kuyruk = akis, k
                self._cozucu, self._kaydedilen = Cozucu(bitince=lambda r: None if deneme else self._kaydet(r)), None
                akis.start()
            except Exception as e:
                self._akis = self._kuyruk = None
                self.hata = "Ses girişi açılamadı"
                raise ValueError(self.hata) from e
            self.acik, self.deneme, self.oturum = True, deneme, self.oturum + 1
            threading.Thread(target=self._calis, args=(k, self._cozucu), daemon=True).start()

    def dur(self):
        with self._kilit:
            a, k, self._akis, self._kuyruk, self.acik = self._akis, self._kuyruk, None, None, False
            self.seviye = 0.0
        if a:
            try:
                a.stop()
                a.close()
            except Exception:
                pass
            k.put(None)

    def _deneme_bitti(self, akis):
        with self._kilit:
            if self._akis is akis:
                self.dur()

    def _calis(self, k, c):
        try:
            while (veri := k.get()) is not None:
                x = np.frombuffer(veri, dtype=np.int16).astype(np.float32) / 32768
                if self._kuyruk is k:
                    self.seviye = max(float(np.abs(x).max()) if len(x) else 0.0, self.seviye * 0.8)
                c.isle(x)
            c.bitir()
        except Exception:
            logging.exception("Canlı SSTV durdu")
            if self._kuyruk is k:
                self.dur()
                self.hata = "SSTV çözücü beklenmedik bir hatayla durdu"

    def _kaydet(self, r):
        from PIL import Image
        os.makedirs(self.klasor, exist_ok=True)
        ad = time.strftime("canli_%Y-%m-%d_%H%M%S_") + r["mod"].replace(" ", "") + ".png"
        try:
            Image.fromarray(r["rgb"]).save(os.path.join(self.klasor, ad))
            self._kaydedilen = ad
        except OSError:
            self.hata = "Resim kaydedilemedi"

    def durum(self):
        r = self._cozucu.resim
        return {"acik": self.acik, "deneme": self.deneme, "hata": self.hata, "seviye": round(self.seviye, 3),
                "kaydedilen": self._kaydedilen, "oturum": self.oturum, "resim": r and {k: v for k, v in r.items() if k != "rgb"}}

    def png(self):
        from PIL import Image
        r = self._cozucu.resim
        if r is None:
            return None
        b = io.BytesIO()
        Image.fromarray(r["rgb"]).save(b, "PNG", compress_level=1)
        return b.getvalue()
