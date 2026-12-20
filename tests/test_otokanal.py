"""Uydu geçişinde otomatik kanal: gerçek kanal düzeni, sahte telsiz."""
import pytest

from istasyon import otokanal, telsiz, yorunge
from istasyon.uydular import UYDULAR


def k(no, ad, hz, tx, ton="67.0"):
    return {"no": no, "ad": ad, "hz": hz, "tx_hz": tx, "ton": ton, "mod": "FM", "guc": "5 W"}


KANALLAR = [k(1, "BKCK TRAC", 145775000, 145175000, "114.8"), k(12, "ISS RPT +", 437810000, 145990000), k(13, "ISS RPT =", 437800000, 145990000),
            k(14, "ISS RPT -", 437790000, 145990000), k(15, "ISS SES", 145800000, 145200000, ""), k(18, "ISS SSTV", 437550000, 437550000, ""),
            k(19, "SO50 ARM", 436795000, 145850000, "74.4"), k(20, "SO50 +", 436805000, 145850000), k(21, "SO50 =", 436795000, 145850000),
            k(22, "SO50 -", 436785000, 145850000)]


class Radyo:
    """Tuşlara uyan telsiz; yapilan: sırayla ne istendi."""
    def __init__(self):
        self.acik, self.kanallar, self.simdi, self.yapilan = True, KANALLAR, 1, []
        self.kilit = self.cift = self.konusuyor = self.sagir = False

    def bagli(self):
        return self.acik

    def yayinda(self):
        return self.konusuyor

    def kanala_git(self, no):
        self.yapilan.append(no)
        if not self.sagir:
            self.simdi = no

    def konum_oku(self):
        self.yapilan.append("oku")
        return {"kanal": self.simdi, "kilit": self.kilit, "cift": self.cift}


@pytest.fixture
def kur(monkeypatch):
    monkeypatch.setattr(otokanal.threading, "Thread", lambda **k: type("T", (), {"start": lambda s: None})())
    r, durum = Radyo(), {"hiz": -7.0}
    gecis = {"norad": 25544, "bas": 1000, "son": 1600}
    o = otokanal.OtoKanal(r, UYDULAR, lambda: [{"norad": 57166, "bas": 900, "son": 2000}, gecis],
                          lambda n, hz: yorunge.doppler(hz, durum["hiz"]))
    return r, o, durum


def test_basamaklar():
    iss, so50 = (next(i for i in UYDULAR[n]["inis"] if "cikis_hz" in i) for n in (25544, 27607))
    assert [x["no"] for x in otokanal.basamaklar(iss, KANALLAR)] == [12, 13, 14]
    assert [x["no"] for x in otokanal.basamaklar(so50, KANALLAR)] == [20, 21, 22]       # uyandırma kanalı (74.4) karışmaz


def test_butun_gecis(kur):
    r, o, d = kur
    o.ac()
    assert o.durum()["sonraki"] == {"ad": "ISS", "bas": 1000}
    r.yapilan.clear()
    o.adim(900)
    assert r.yapilan == []                                      # daha erken
    for an in range(955, 1603):
        d["hiz"] = -7 + 14 * (an - 1000) / 600                  # yaklaşıyor, tepede 0, uzaklaşıyor
        r.konusuyor = 1380 < an < 1420                          # kanal değişecekken konuşuyor
        once = len(r.yapilan)
        o.adim(an)
        if r.konusuyor:
            assert len(r.yapilan) == once
        if an == 1200:
            assert o.durum()["uydu"] == "ISS" and o.durum()["kanal"] == {"no": 13, "ad": "ISS RPT ="}
    # bellek yalnız doğmadan önce okunur; her kanala bir kez geçilir; sonunda eski kanala döner
    assert r.yapilan == ["oku", 12, "oku", 13, 14, 1]
    assert o.durum()["uydu"] is None and o.acik


def test_gecis_ortasinda_acilirsa(kur):
    r, o, d = kur
    r.simdi = 9
    o.ac()
    r.yapilan.clear()
    d["hiz"] = 0
    o.adim(1300)
    o.adim(1601)
    assert r.yapilan == [13, 9]                                 # geçişte bellek okunmaz (mandal kilitlenmesin)


def test_sorunlar(kur):
    r, o, _ = kur
    for alan, deger, metin in (("simdi", None, "frekans modunda"), ("kanallar", KANALLAR[:1], "bulunamadı")):
        eski = getattr(r, alan)
        setattr(r, alan, deger)
        with pytest.raises(ValueError, match=metin):
            o.ac()
        assert not o.acik
        setattr(r, alan, eski)
    r.cift = True
    o.ac()
    assert "MAIN ONLY" in o.durum()["uyari"]
    r.sagir = True
    with pytest.raises(ValueError, match="değiştirmedi"):
        o.adim(960)
    r.acik = False
    with pytest.raises(ValueError, match="bağlı değil"):
        o.adim(960)


def test_tuslar_ve_konum(monkeypatch):
    t, basilan = telsiz.Telsiz(), []
    monkeypatch.setattr(telsiz, "TUS_SN", 0)
    monkeypatch.setattr(telsiz.time, "sleep", lambda s: None)
    monkeypatch.setattr(t, "bagli", lambda: True)
    monkeypatch.setattr(t, "_tus", lambda ad: basilan.append(ad))
    t.kanala_git(13)
    assert basilan == ["cikis", "0", "0", "1", "3"]
    t._cozucu.bayrak = 2                                        # yayında: tuş DTMF olur, bellek okumak yayını keser
    for f in (lambda: t.kanala_git(14), t.konum_oku, t.kanal_oku):
        with pytest.raises(telsiz.Yayinda):
            f()
    assert len(basilan) == 5
    m = bytearray(b"\xff" * 0x200)
    m[0x04], m[0x0A], m[0x0C], m[0xC3] = 0x41, 0, 0, 1
    m[0x10:0x1A] = bytes([5, 0, 5, 0, 0, 4, 12, 0, 12, 0])
    monkeypatch.setattr(t, "_bellek", lambda s, a: bytes(m[a - 0xA000:a - 0xA000 + 128]))
    assert t._konumu_oku(None) == {"kanal": 13, "kilit": True, "cift": False}
    m[0x04], m[0x0C], m[0xC3], m[0x10:0x12] = 0x40, 1, 0, bytes([5, 4])
    assert t._konumu_oku(None) == {"kanal": None, "kilit": False, "cift": True}
