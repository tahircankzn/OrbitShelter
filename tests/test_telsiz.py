"""Telsiz bağlantısı (F4HWN K5Viewer protokolü), sahte seri portla."""
import base64
import struct
import threading
import time
from types import SimpleNamespace

import pytest
import serial
from fastapi.testclient import TestClient

from istasyon import telsiz
from istasyon.sunucu import olustur


def kare(parcalar, bayrak=0):
    g = b"".join(bytes([i]) + d for i, d in parcalar)
    return bytes([0xF0 | bayrak, 0xAA, 0x55, 2, len(g) >> 8, len(g) & 255]) + g + b"\n"


def test_cozucu_tam_ve_fark():
    c = telsiz.Cozucu()
    c.isle(kare([(i, bytes([i]) * 8) for i in range(128)], 4))
    assert c.kare == 1 and c.bayrak == 4
    assert c.ekran == b"".join(bytes([i]) * 8 for i in range(128))
    c.isle(kare([(3, b"\xff" * 8)], 2))
    assert c.bayrak == 2 and c.ekran[24:32] == b"\xff" * 8 and c.ekran[32:40] == b"\x04" * 8


def test_cozucu_bayt_bayt_ve_copluk():
    """Parça parça gelen, araya çöp ve başka tür paket karışmış, içinde AA 55 geçen akış."""
    kayit = b"\xaa\x55\x05\x00\x04\x02\x00\x40\x00\n"
    akis = (b"cop\xaa\x55\x02\x00\x05xxxxx" + kare([(0, b"\xaa\x55\x02\x00\x09\xaa\x55\x0a")]) + kayit
            + b"\xf1\xaa\x55\x02\x00\x09bozuk" + kare([(127, b"12345678")], 1) + b"\xaa")
    for adim in (1, 7, len(akis)):
        c = telsiz.Cozucu()
        for i in range(0, len(akis), adim):
            c.isle(akis[i:i + adim])
        assert c.kare == 2 and c.bayrak == 1, adim
        assert c.ekran[:8] == b"\xaa\x55\x02\x00\x09\xaa\x55\x0a" and c.ekran[-8:] == b"12345678"


def test_tus_paketi():
    assert telsiz.tus_paketi("menu") == b"\xaa\x55\x03\x0a"
    assert telsiz.tus_paketi("5", True) == b"\xaa\x55\x04\x05"
    assert 16 not in telsiz.TUSLAR.values()         # PTT hiçbir zaman gönderilmez
    for ad in ("ptt", "16", ""):
        with pytest.raises(ValueError):
            telsiz.tus_paketi(ad)


class SahtePort:
    """Telsiz gibi davranır: "buradayım" gelince ekran yollar."""
    yazilan, acik, kopuk, kayip, bellek = [], 0, False, False, b""

    def __init__(self, port, *a, **k):
        self._c, self._k = b"", threading.Lock()
        type(self).acik += 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        type(self).acik -= 1

    @property
    def in_waiting(self):
        return len(self._c)

    def reset_input_buffer(self):
        self._c = b""

    def _cevapla(self, b):
        """Bellek okuma komutları: 1. ve 9. kanal dolu; ilk okumanın cevabı bir kez kaybolur."""
        g = telsiz._karistir(b[4:-2])[:-2]
        assert telsiz.komut_paketi(g) == b
        if g[:2] == b"\x14\x05":
            c = b"\x15\x05\x24\x00" + b"F4HWN v7.0.0".ljust(36, b"\0")
        else:
            assert g[:2] == b"\x1b\x05" and g[-4:] == telsiz.OTURUM        # yalnız okuma komutu
            adres = struct.unpack_from("<H", g, 4)[0]
            if adres == 0 and not self.kayip:
                type(self).kayip = True
                return
            c = b"\x1c\x05\x84\x00" + struct.pack("<HBB", adres, 128, 0) + self.bellek[adres:adres + 128]
        self._c += kare([(1, b"\xab\xcd" * 4)]) + b"\xab\xcd" + struct.pack("<H", len(c)) + telsiz._karistir(c) + b"??\xdc\xba"

    def write(self, b):
        if b[:2] == b"\xab\xcd":
            return self._cevapla(b)
        if self.kopuk:
            raise serial.SerialException("ClearCommError failed")
        self.yazilan.append((time.monotonic(), bytes(b)))
        if b == telsiz.BURADAYIM:
            self._c += kare([(0, b"\x01" * 8)], 4)

    def read(self, n):
        if not self._c:
            time.sleep(0.02)
        r, self._c = self._c[:n], self._c[n:]
        return r


@pytest.fixture
def sahte(monkeypatch):
    portlar = [SimpleNamespace(device="COM3", vid=None, pid=None), SimpleNamespace(device="COM9", vid=telsiz.VID, pid=telsiz.PID_F4HWN)]
    SahtePort.yazilan, SahtePort.acik, SahtePort.kopuk, SahtePort.kayip = [], 0, False, False
    monkeypatch.setattr(telsiz.list_ports, "comports", lambda: portlar)
    monkeypatch.setattr(telsiz.serial, "Serial", SahtePort)
    return portlar


def bekle(kosul, sn=5):
    son = time.monotonic() + sn
    while not kosul():
        assert time.monotonic() < son, "zaman aşımı"
        time.sleep(0.01)


def test_api(tmp_path, sahte):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        al = lambda k=-1: c.get("/api/telsiz", params={"kare": k}).json()
        tus = lambda ad, uzun=False: c.post("/api/telsiz", json={"is": "tus", "tus": ad, "uzun": uzun})
        assert tus("1").status_code == 400                          # bağlı değilken
        assert c.post("/api/telsiz", json={"is": "baglan"}).status_code == 200
        bekle(lambda: al()["bagli"])
        d = al()
        assert d["port"] == "COM9" and d["aliyor"] and not d["gonderiyor"]
        assert base64.b64decode(d["ekran"])[:8] == b"\x01" * 8
        assert tus("ptt").status_code == 400
        for ad in "145":
            assert tus(ad).status_code == 200
        assert tus("menu", True).status_code == 200
        t = lambda: [x for x in SahtePort.yazilan if x[1][:2] == b"\xaa\x55"]
        bekle(lambda: len(t()) == 4)
        assert [x[1][2:] for x in t()] == [b"\x03\x01", b"\x03\x04", b"\x03\x05", b"\x04\x0a"]
        araliklar = [b[0] - a[0] for a, b in zip(t(), t()[1:])]
        assert min(araliklar) > telsiz.TUS_SN * 0.9                 # art arda basılan tuşlar yutulmasın
        d = c.post("/api/telsiz", json={"is": "kes"}).json()
        assert not d["acik"] and SahtePort.acik == 0                # port CHIRP'e bırakıldı


def test_kopma_ve_takili_degil(tmp_path, sahte):
    r = telsiz.Telsiz()
    r.basla()
    try:
        bekle(r.bagli)
        SahtePort.kopuk = True
        bekle(lambda: not r.bagli())
        assert "koptu" in r.durum()["hata"] and "ekran" not in r.durum()
        SahtePort.kopuk = False
        bekle(r.bagli)                                              # kendiliğinden geri bağlanır
        assert r.durum()["hata"] == ""
    finally:
        r.dur()
    sahte[1].pid = 1
    with pytest.raises(ValueError, match="F4HWN"):
        r.basla()
    sahte.pop()
    with pytest.raises(ValueError, match="bulunamadı"):
        r.basla()
    assert not r.acik


def satir(mhz, sira=1, sure=5, kanal=0xFFFF, bayrak=0, seviye=9, pil=180, ad=b""):
    return telsiz.SATIR.pack(round(mhz * 1e5), sira, sure, kanal, bayrak, seviye, pil, ad)


def test_sinyal_kaydi():
    def paket(*s, durum=2):
        g = bytes([2, durum, 64, 0]) + b"".join(s).ljust(65 * 25, b"\0")
        return b"\xaa\x55\x05" + struct.pack(">H", len(g)) + g + b"\n"
    c = telsiz.Cozucu()
    bos, eski = satir(0), satir(145.775, 1, 12, 0, 0, 24, 180, b"BKCK TRAC")
    c.isle(paket(bos, satir(100, 2, bayrak=8), eski))
    k = c.kayit
    assert k["acik"] and k["suren"] is None and len(k["satirlar"]) == 1         # açılış işareti sinyal sayılmaz
    x = k["satirlar"][0]
    assert (x["hz"], x["kanal"], x["ad"], x["s"], x["db"], x["volt"], x["t"]) == (145775000, 1, "BKCK TRAC", 9, 15, 7.8, None)
    c.isle(paket(satir(433.5, 4), satir(145.175, 3, 2, bayrak=1, seviye=7, pil=255), eski, durum=3))
    k = c.kayit
    assert k["suren"]["hz"] == 433500000
    tx, x = k["satirlar"]
    assert tx["gonderme"] and tx["guc"] == "5 W" and tx["s"] is None and tx["volt"] is None
    assert abs(tx["t"] - time.time() + 2) < 1 and x["t"] is None                # bağlanmadan öncekinin saati bilinmez
    onceki = tx["t"]
    c.isle(paket(bos, satir(145.175, 3, 2, bayrak=1, seviye=7, pil=255)))
    assert c.kayit["satirlar"][0]["t"] == onceki
    c.isle(b"\xaa\x55\x05\x00\x04\x02\x08\x00\x00\n")
    assert c.kayit == {"acik": False, "suren": None, "satirlar": []} and c.kayit_no == 4


def test_kanal_coz():
    k = lambda f, kay=0, ton=0, tur=0, yon=0, mod=0, d=0: telsiz.kanal_coz(struct.pack("<IIBBBBBBBB", round(f * 1e5), round(kay * 1e5), 0, ton, tur << 4, mod << 4 | yon, d, 0, 0, 0))
    assert k(145.775, 0.6, 16, 1, 2, 0, 7 << 2) == {"hz": 145775000, "tx_hz": 145175000, "mod": "FM", "guc": "5 W", "ton": "114.8"}
    assert k(121.5, mod=1, d=0x40)["mod"] == "AM" and k(121.5, d=0x40)["tx_hz"] is None
    assert k(433.5, d=2)["mod"] == "NFM" and k(145, 7.6, yon=1)["tx_hz"] == 152600000
    assert telsiz.kanal_coz(b"\xff" * 16) is None and telsiz.kanal_coz(bytes(16)) is None


def test_kanal_oku(tmp_path, sahte):
    m = bytearray(b"\xff" * 0x8000)
    for i, (f, ad) in {0: (145.775, b"BKCK TRAC"), 8: (433.5, b"U CAGRI")}.items():
        m[i * 16:i * 16 + 16] = struct.pack("<IIBBBBBBBB", round(f * 1e5), 0, 0, 0, 0, 0, 7 << 2, 0, 0, 0)
        m[0x4000 + i * 16:0x4010 + i * 16] = ad.ljust(16, b"\0")
    SahtePort.bellek = bytes(m)
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        assert c.get("/api/telsiz/kanallar").json() == {"kanallar": None}
        assert c.post("/api/telsiz/kanallar").status_code == 400                # bağlı değilken
        c.post("/api/telsiz", json={"is": "baglan"})
        bekle(lambda: c.get("/api/telsiz").json()["bagli"])
        r = c.post("/api/telsiz/kanallar").json()["kanallar"]
        assert [(k["no"], k["ad"], k["hz"]) for k in r] == [(1, "BKCK TRAC", 145775000), (9, "U CAGRI", 433500000)]
        assert c.get("/api/telsiz/kanallar").json()["kanallar"] == r
        bekle(lambda: c.get("/api/telsiz").json()["bagli"])                     # ekran sürüyor


def test_kilit_simgesi():
    """Ekran satır satır gelir; simge üst satırda dikey sütunlarla çizilir."""
    def ekran(x0, desen, ters=False):
        e = bytearray(b"\xff" * 1024 if ters else 1024)
        for i, b in enumerate(desen):
            for y in range(8):
                if b >> y & 1:
                    e[y * 16 + (x0 + i) // 8] ^= 1 << ((x0 + i) % 8)
        return e
    assert telsiz.kilitli(ekran(83, telsiz.KILIT)) and telsiz.kilitli(ekran(70, telsiz.KILIT, True))
    assert not telsiz.kilitli(ekran(83, bytes((0x0C, 0x12, 0x21, 0x6D, 0x79, 0x6D, 0x21, 0x12, 0x0C))))     # ampul
    assert not telsiz.kilitli(bytearray(1024))


def test_kilidi_ac(monkeypatch):
    t, basilan = telsiz.Telsiz(), []
    monkeypatch.setattr(telsiz.time, "sleep", lambda s: None)
    monkeypatch.setattr(t, "bagli", lambda: True)
    durum = {"kilit": True, "acilir": True}
    monkeypatch.setattr(t, "kilitli", lambda: durum["kilit"])
    def bas(ad, uzun=False):
        basilan.append((ad, uzun))
        if ad == "f" and uzun and durum["acilir"]:
            durum["kilit"] = False
    monkeypatch.setattr(t, "_tus", bas)
    t.kanala_git(7)
    assert basilan == [("f", True), ("cikis", False), ("0", False), ("0", False), ("0", False), ("7", False)]
    basilan.clear()
    t.kilidi_ac()
    assert basilan == []                        # kilit yokken uzun F kilitlerdi: basılmaz
    durum.update(kilit=True, acilir=False)
    monkeypatch.setattr(telsiz.time, "monotonic", iter(range(0, 100)).__next__)
    with pytest.raises(ValueError, match="açılamadı"):
        t.kanala_git(7)
    assert basilan == [("f", True)]
    for no in (0, 1025):
        with pytest.raises(ValueError, match="geçersiz"):
            t.kanala_git(no)
