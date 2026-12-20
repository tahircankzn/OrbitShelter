"""Telsiz bağlantısı: F4HWN yazılımlı Quansheng UV-K1 / UV-K5 V3'ün ekranını USB'den okur, tuşlarına basar.

Protokol (F4HWN "K5Viewer", v7.0.0 App/k5viewer.c ve App/driver/vcp.c):
  telsizden: F0|bayrak, AA 55 02, uzunluk (2 bayt), 9 baytlık parçalar (sıra no + 8 bayt ekran), 0A
  telsize:   55 AA 00 00 "buradayım" · AA 55 03 tuş (kısa) · AA 55 04 tuş (uzun)
             55 AA 05 bayrak "buradayım, sinyal kaydını da gönder" (cevabı: AA 55 05 paketleri)
PTT gönderilmez; telsiz de USB'den gelen PTT'yi kabul etmez.
Kanal listesi CHIRP'in kullandığı komutlarla okunur (0514 merhaba, 051B bellek oku). Belleğe yazılmaz.
"""
import base64
import queue
import struct
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as ZamanAsimi

import serial
from serial.tools import list_ports

VID, PID_F4HWN = 0x36B7, 0xFFFF
TUSLAR = {**{str(i): i for i in range(10)}, "menu": 10, "yukari": 11, "asagi": 12, "cikis": 13, "yildiz": 14, "f": 15,
          "yan2": 17, "yan1": 18}
BURADAYIM, BASTAN = b"\x55\xaa\x05\x01", b"\x55\xaa\x05\x81"    # BASTAN: kaydı yeniden gönder
BURADAYIM_SN = 0.25
TUS_SN, UZUN_SN = 0.2, 0.8      # telsiz tuşu 50 / 450 ms basılı tutar; arada bırakıldığını da görmeli
SESSIZ_SN = 3                   # bu kadar süre ekran gelmezse bağlı sayılmaz
PARCA, EKRAN = 9, 1024          # 128 x 64 nokta, satır satır, düşük bit solda
AZAMI = {2: 128 * PARCA, 5: 4096, 6: 4096}
SATIR = struct.Struct("<IIHHBBB10s")    # sinyal kaydı: frekans, sıra, süre, kanal, bayrak, seviye, pil, ad
OTURUM = b"\x6a\x39\x57\x64"
KARMA = bytes((22, 108, 20, 230, 46, 145, 13, 64, 33, 53, 213, 64, 19, 3, 233, 128))
KANAL_SAYISI, AD_ADRES, BLOK = 1024, 0x4000, 128
GUCLER = ["Telsizin ayarı", "< 20 mW", "125 mW", "250 mW", "500 mW", "1 W", "2 W", "5 W"]
MODLAR = ["FM", "NFM", "AM", "NAM", "USB", "USB"]
CTCSS = [67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8, 97.4, 100.0, 103.5, 107.2, 110.9, 114.8, 118.8, 123.0,
         127.3, 131.8, 136.5, 141.3, 146.2, 151.4, 156.7, 159.8, 162.2, 165.5, 167.9, 171.3, 173.8, 177.3, 179.9, 183.5, 186.2,
         189.9, 192.8, 196.6, 199.5, 203.5, 206.5, 210.7, 218.1, 225.7, 229.1, 233.6, 241.8, 250.3, 254.1]


KILIT = bytes((0x7C, 0x46, 0x45, 0x45, 0x45, 0x45, 0x45, 0x46, 0x7C))     # üst satırdaki asma kilit (ui/status.c, bitmaps.c)


def kilitli(ekran):
    """Tuş kilidi simgesi üst satırda görünüyor mu? Renkleri ters ekranı da tanır."""
    sutun = bytes(sum((ekran[y * 16 + x // 8] >> (x % 8) & 1) << y for y in range(8)) for x in range(128))
    return KILIT in sutun or bytes(~b & 0xFF for b in KILIT) in sutun


class Yayinda(ValueError):
    """Telsiz yayındayken tuş gönderilmez (DTMF tonu olarak yayına gider), bellek okunmaz (yayını keser)."""

    def __init__(self):
        super().__init__("Telsiz yayında, bitince yeniden dene")


def tus_paketi(ad, uzun=False):
    if ad not in TUSLAR:
        raise ValueError("Bilinmeyen tuş")
    return bytes((0xAA, 0x55, 4 if uzun else 3, TUSLAR[ad]))


def _metin(b):
    return b.split(b"\0")[0].split(b"\xff")[0].decode("ascii", "replace").strip()


def kayit_coz(b):
    """Sinyal kaydı paketi: ilk satır süren sinyal, sonrakiler yeniden eskiye geçmiş."""
    if b[1] & 8:
        return {"acik": False, "suren": None, "satirlar": []}
    satirlar = []
    for i in range(4, len(b) - SATIR.size + 1, SATIR.size):
        f, sira, sure, kanal, bayrak, seviye, pil, ad = SATIR.unpack_from(b, i)
        bos = not f or bayrak & 8           # 8: telsizin açıldığı an, sinyal değil
        satirlar.append(None if bos else {
            "hz": f * 10, "sira": sira, "sure": sure, "kanal": None if kanal == 0xFFFF else kanal + 1, "ad": _metin(ad),
            "gonderme": bool(bayrak & 1), "guc": GUCLER[seviye] if bayrak & 1 and seviye < 8 else None,
            "s": None if bayrak & 1 or seviye == 255 else min(seviye, 9), "db": seviye - 9 if not bayrak & 1 and 9 < seviye < 255 else 0,
            "volt": None if pil == 255 else round(6 + pil / 100, 2)})
    return {"acik": True, "suren": satirlar[0] if satirlar and b[1] & 1 else None, "satirlar": [x for x in satirlar[1:] if x]}


def kanal_coz(b):
    """16 baytlık kanal kaydı; boşsa None."""
    f, kayma, _, tx_kod, kod_tur, yon, d = struct.unpack_from("<IIBBBBB", b)
    if f in (0, 0xFFFFFFFF):
        return None
    tur, m = kod_tur >> 4, (yon >> 4) * 2 + (d >> 1 & 1)
    ton = f"{CTCSS[tx_kod]:.1f}" if tur == 1 and tx_kod < len(CTCSS) else "DCS" if tur in (2, 3) else ""
    tx = f + (kayma if yon & 15 == 1 else -kayma if yon & 15 == 2 else 0)
    return {"hz": f * 10, "tx_hz": None if d & 0x40 else tx * 10, "mod": MODLAR[m] if m < len(MODLAR) else "?",
            "guc": GUCLER[d >> 2 & 7], "ton": ton}


def _karistir(b):
    return bytes(x ^ KARMA[i % 16] for i, x in enumerate(b))


def komut_paketi(govde):
    crc = 0
    for x in govde:
        crc ^= x << 8
        for _ in range(8):
            crc = (crc << 1 ^ (0x1021 if crc & 0x8000 else 0)) & 0xFFFF
    return b"\xab\xcd" + struct.pack("<H", len(govde)) + _karistir(govde + struct.pack("<H", crc)) + b"\xdc\xba"


def cevap_bul(b):
    """Akıştaki (araya ekran görüntüsü karışmış olabilir) komut cevapları."""
    i = b.find(b"\xab\xcd")
    while i >= 0 and len(b) >= i + 4:
        n = b[i + 2] | b[i + 3] << 8
        if n <= 256 and b[i + 6 + n:i + 8 + n] == b"\xdc\xba":
            yield _karistir(b[i + 4:i + 4 + n])
        i = b.find(b"\xab\xcd", i + 1)


class Cozucu:
    """Gelen bayt akışından ekranı ve sinyal kaydını kurar."""

    def __init__(self):
        self.ekran, self.bayrak, self.kare = bytearray(EKRAN), 0, 0
        self.kayit, self.kayit_no, self._gorulen = None, 0, {}
        self._artik = b""

    def _kayit(self, govde):
        """Telsiz saati bilmez: bağlıyken gelen yeni sinyallere saati bilgisayar yazar."""
        k, ilk = kayit_coz(govde), self.kayit is None or not self.kayit["acik"]
        an, eski = time.time(), self._gorulen
        self._gorulen = {}
        for x in k["satirlar"]:
            a = (x["sira"], x["hz"])
            x["t"] = self._gorulen[a] = eski.get(a) if ilk or a in eski else an - x["sure"]
        self.kayit, self.kayit_no = k, self.kayit_no + 1

    def isle(self, veri):
        b = self._artik + veri
        while True:
            i = b.find(b"\xaa\x55")
            if i < 0:
                b = b[-2:]              # bayrak ve AA bölünmüş gelmiş olabilir
                break
            if len(b) < i + 5:
                b = b[max(i - 1, 0):]
                break
            tur, n = b[i + 2], b[i + 3] << 8 | b[i + 4]
            if n > AZAMI.get(tur, -1) or (tur == 2 and n % PARCA):
                b = b[i + 1:]           # başlık değilmiş
                continue
            if len(b) < i + 6 + n:
                b = b[max(i - 1, 0):]
                break
            govde = b[i + 5:i + 5 + n]
            if b[i + 5 + n] != 0x0A or (tur == 2 and any(x > 127 for x in govde[::PARCA])):
                b = b[i + 1:]
                continue
            if tur == 2:
                for k in range(0, n, PARCA):
                    self.ekran[govde[k] * 8:govde[k] * 8 + 8] = govde[k + 1:k + PARCA]
                if i and b[i - 1] & 0xF0 == 0xF0:
                    self.bayrak = b[i - 1] & 0x0F
                self.kare += 1
            elif tur == 5 and n >= 4:
                self._kayit(govde)
            b = b[i + 6 + n:]
        self._artik = b


def port_bul():
    """Telsizin portu. Yalnız Quansheng'in USB kimliğine bakılır, başka cihazların portu açılmaz."""
    p = [x for x in list_ports.comports() if x.vid == VID]
    for x in p:
        if x.pid == PID_F4HWN:
            return x.device
    if p:
        raise ValueError("Telsiz takılı ama F4HWN yazılımıyla açılmamış. Kapatıp normal şekilde aç.")
    raise ValueError("Telsiz bulunamadı. USB-C kablosunu tak ve telsizi aç.")


class Telsiz:
    def __init__(self):
        self.acik, self.port, self.hata = False, "", ""
        self._cozucu, self._son = Cozucu(), 0.0
        self._kuyruk = queue.Queue(maxsize=32)
        self._dur, self._is = threading.Event(), None
        self._kilit, self._istek, self._tus_kilit = threading.Lock(), queue.Queue(), threading.Lock()
        self.kanallar = None

    def basla(self):
        with self._kilit:
            if self.acik:
                return
            port_bul()                  # takılı değilse hemen söyle
            self._dur, self._son, self.hata, self.acik = threading.Event(), 0.0, "", True
            self._is = threading.Thread(target=self._dongu, args=(self._dur,), daemon=True)
            self._is.start()

    def dur(self):
        with self._kilit:
            self._dur.set()
            if self._is:
                self._is.join(5)        # port bırakılsın ki CHIRP açabilsin
            self._is, self.acik, self.port, self.hata = None, False, "", ""

    def bagli(self):
        return self.acik and time.monotonic() - self._son < SESSIZ_SN

    def yayinda(self):
        return self.bagli() and bool(self._cozucu.bayrak & 2)

    def tus(self, ad, uzun=False):
        with self._tus_kilit:               # otomatik kanal numarasının arasına girmesin
            self._tus(ad, uzun)

    def kilitli(self):
        return self.bagli() and kilitli(self._cozucu.ekran)

    def kilidi_ac(self):
        """Tuş kilidini F'ye uzun basarak açar. Kilit yoksa basmaz: kilitli değilken uzun F kilitler."""
        with self._tus_kilit:
            self._kilidi_ac()

    def _kilidi_ac(self):
        if not self.kilitli():
            return
        if self.yayinda():
            raise Yayinda
        self._tus("f", True)
        son = time.monotonic() + 4
        while time.monotonic() < son:
            time.sleep(0.2)
            if not self.kilitli():
                return
        raise ValueError("Tuş kilidi açılamadı. F'ye telsizden uzun bas.")

    def kanala_git(self, no):
        """Kanal modundaki telsizi numarayla kanala geçirir: gerekirse kilidi açar, EXIT (ekranı uyandırır, taramayı durdurur) ve dört hane."""
        if not 1 <= no <= KANAL_SAYISI:
            raise ValueError("Kanal numarası geçersiz")
        with self._tus_kilit:
            self._kilidi_ac()
            for i, ad in enumerate(("cikis", *f"{no:04d}")):
                if self.yayinda():
                    if i > 1:
                        time.sleep(3)       # yarım kalan numarayı telsiz 2 sn sonra siler
                    raise Yayinda
                self._tus(ad)
                time.sleep(TUS_SN + 0.05)

    def _tus(self, ad, uzun=False):
        p = tus_paketi(ad, uzun)
        if not self.bagli():
            raise ValueError("Telsiz bağlı değil")
        try:
            self._kuyruk.put_nowait((p, UZUN_SN if uzun else TUS_SN))
        except queue.Full:
            raise ValueError("Telsiz tuşlara yetişemiyor, biraz bekle") from None

    def kanal_oku(self):
        """Kanal listesini telsizden okur (birkaç saniye sürer)."""
        self.kanallar = self._iste(self._kanallari_oku)
        return self.kanallar

    def konum_oku(self):
        """Telsizin şu anki kanalı (frekans modundaysa None), tuş kilidi ve çift dinleme ayarı."""
        return self._iste(self._konumu_oku)

    def _iste(self, is_):
        if not self.bagli():
            raise ValueError("Telsiz bağlı değil")
        if self.yayinda():
            raise Yayinda
        f = Future()
        self._istek.put((is_, f))
        try:
            return f.result(30)
        except ZamanAsimi:
            f.cancel()
            raise ValueError("Kanallar okunamadı, yeniden dene") from None

    def durum(self, kare=-1, kayit=-1):
        """Ekran ve sinyal kaydı yalnız istemcinin gördüğünden (kare, kayit) farklıysa gönderilir."""
        c, bagli = self._cozucu, self.bagli()
        d = {"acik": self.acik, "bagli": bagli, "port": self.port, "hata": self.hata, "kare": c.kare,
             "gonderiyor": bagli and bool(c.bayrak & 2), "aliyor": bagli and bool(c.bayrak & 4), "uyku": bagli and bool(c.bayrak & 1), "kilit": bagli and kilitli(c.ekran)}
        if bagli and c.kare != kare:
            d["ekran"] = base64.b64encode(bytes(c.ekran)).decode()
        d["kayit_no"] = c.kayit_no
        if c.kayit and c.kayit_no != kayit:
            d["kayit"] = c.kayit
        return d

    # ------------------------------------------------------------ iş parçacığı
    def _dongu(self, dur):
        while not dur.is_set():
            try:
                port = port_bul()
                with serial.Serial(port, 38400, timeout=0.05, write_timeout=1) as s:
                    self.port = port
                    self._konus(s, dur)
            except ValueError as e:
                self.hata = str(e)
            except (serial.SerialException, OSError) as e:
                self.hata = ("Port başka bir programda açık. CHIRP ve UV Studio'yu kapat."
                             if "PermissionError" in str(e) and not self.port else "Telsizin bağlantısı koptu, yeniden deneniyor")
            self.port, self._son = "", 0.0
            self._istekleri_birak()
            dur.wait(2)

    def _istekleri_birak(self):
        while not self._istek.empty():
            _, f = self._istek.get_nowait()
            if f.set_running_or_notify_cancel():
                f.set_exception(ValueError("Telsizin bağlantısı koptu, yeniden deneniyor"))

    def _sor(self, s, govde, uygun):
        """Komut gönderir, uygun cevabı bekler. Cevap kaybolursa iki kez daha dener."""
        for _ in range(3):
            s.reset_input_buffer()
            s.write(komut_paketi(govde))
            b, son = b"", time.monotonic() + 1
            while time.monotonic() < son:
                b += s.read(max(1, s.in_waiting))
                for c in cevap_bul(b):
                    if uygun(c):
                        self._son = time.monotonic()
                        return c
        raise ValueError("Kanallar okunamadı, yeniden dene")

    def _bellek(self, s, adres):
        c = self._sor(s, b"\x1b\x05\x08\x00" + struct.pack("<HBB", adres, BLOK, 0) + OTURUM,
                      lambda c: c[:2] == b"\x1c\x05" and c[4:6] == struct.pack("<H", adres) and len(c) >= 8 + BLOK)
        return c[8:8 + BLOK]

    def _konumu_oku(self, s):
        a, b = self._bellek(s, 0xA000), self._bellek(s, 0xA080)
        vfo = 1 if b[0x43] == 1 else 0
        ekran = struct.unpack_from("<H", a, 0x10 + vfo * 6)[0]
        return {"kanal": ekran + 1 if ekran < KANAL_SAYISI else None, "kilit": bool(a[4] & 1), "cift": a[0x0C] in (1, 2, 3) or a[0x0A] in (1, 2)}

    def _kanallari_oku(self, s):
        liste, adlar = [], {}
        for adres in range(0, KANAL_SAYISI * 16, BLOK):
            b = self._bellek(s, adres)
            for i in range(0, BLOK, 16):
                k = kanal_coz(b[i:i + 16])
                if k:
                    a = AD_ADRES + adres
                    if a not in adlar:
                        adlar[a] = self._bellek(s, a)
                    liste.append({"no": (adres + i) // 16 + 1, "ad": _metin(adlar[a][i:i + 16]), **k})
        return liste

    def _konus(self, s, dur):
        c = self._cozucu
        while not self._kuyruk.empty():         # eski bağlantıdan kalan tuşlar sonradan basılmasın
            self._kuyruk.get_nowait()
        bas = time.monotonic()
        son_ping = sonraki_tus = 0.0
        s.write(BASTAN)
        while not dur.is_set():
            an = time.monotonic()
            if an - son_ping >= BURADAYIM_SN:
                s.write(BURADAYIM)
                son_ping = an
            if an >= sonraki_tus and not self._kuyruk.empty():
                p, bekle = self._kuyruk.get_nowait()
                s.write(p)
                sonraki_tus = an + bekle
            if not self._istek.empty():
                is_, f = self._istek.get_nowait()
                if f.set_running_or_notify_cancel():
                    try:
                        self._sor(s, b"\x14\x05\x04\x00" + OTURUM, lambda c: c[:2] == b"\x15\x05")
                        f.set_result(is_(s))
                    except Exception as e:
                        f.set_exception(e if isinstance(e, ValueError) else ValueError("Kanallar okunamadı, yeniden dene"))
                        if not isinstance(e, ValueError):
                            raise
                continue
            veri = s.read(max(1, s.in_waiting))
            if veri:
                once = c.kare
                c.isle(veri)
                if c.kare != once:
                    self._son, self.hata = time.monotonic(), ""
            if an - max(bas, self._son) > SESSIZ_SN:
                self.hata = "Telsiz cevap vermiyor. Açık mı, yazılımı F4HWN Fusion mı?"
