import socket
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from istasyon import adsb
from istasyon.adsb import OMUR, UcakAlici, ac_coz, sbs_coz, ufuk_km
from istasyon.sunucu import olustur

KONUM = "MSG,3,1,1,4BA9C1,1,2026/12/11,12:00:00.000,2026/12/11,12:00:00.000,,36000,,,41.10000,39.80000,,,0,0,0,0"
CAGRI = "MSG,1,1,1,4BA9C1,1,2026/12/11,12:00:00.000,2026/12/11,12:00:00.000,THY1AB  ,,,,,,,,,,,"
HIZ = "MSG,4,1,1,4BA9C1,1,2026/12/11,12:00:00.000,2026/12/11,12:00:00.000,,,450,87.5,,,-64,,,,,"


def bekle(kosul, sn=5):
    son = time.time() + sn
    while time.time() < son:
        if kosul():
            return True
        time.sleep(0.02)
    return False


def test_sbs():
    assert sbs_coz(KONUM) == {"hex": "4BA9C1", "irtifa_ft": 36000, "enlem": 41.1, "boylam": 39.8}
    assert sbs_coz(CAGRI) == {"hex": "4BA9C1", "cagri": "THY1AB"}
    assert sbs_coz(HIZ) == {"hex": "4BA9C1", "hiz_kt": 450, "yon": 87.5, "dikey": -64}
    for bozuk in ("", "STA,,5,,4BA9C1", "MSG,3,1", KONUM.replace("41.10000", "nan"), KONUM.replace("41.10000", "x"),
                  KONUM.replace("41.10000", "95"), KONUM.replace("39.80000", "")):
        assert sbs_coz(bozuk) is None, bozuk


def test_birlesir_ve_duser(tmp_path):
    a = UcakAlici(str(tmp_path), lambda: (41.0, 39.7))
    for s in (KONUM, CAGRI, HIZ):
        a.isle(sbs_coz(s), an=1000)
    (u,) = a.durum(an=1001)["ucaklar"]
    assert u["cagri"] == "THY1AB" and u["hiz_kt"] == 450 and 13 < u["km"] < 15 and len(u["iz"]) == 1
    assert a.durum(an=1000 + OMUR + 1)["ucaklar"] == []


def test_akis_parcali_gelir_ve_yeniden_baglanir(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as s:
        a = UcakAlici(str(tmp_path), lambda: None, adres=s.getsockname())
        a.sec("alici")
        c, _ = s.accept()
        c.sendall(KONUM[:30].encode())
        time.sleep(0.1)
        c.sendall((KONUM[30:] + "\r\n").encode())
        assert bekle(lambda: len(a.ucaklar) == 1) and a.bagli
        c.close()
        assert bekle(lambda: not a.bagli)
        c, _ = s.accept()
        assert bekle(lambda: a.bagli)
        a.kapat()
        c.close()
    assert a.mod == "kapali" and not a.bagli


def test_api(tmp_path):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        assert c.get("/api/adsb").json()["mod"] == "kapali"
        assert c.post("/api/adsb", json={"mod": "yok"}).status_code == 400
        assert c.post("/api/adsb", json={"mod": "deneme"}).json()["mod"] == "deneme"
        assert bekle(lambda: len(c.get("/api/adsb").json()["ucaklar"]) == 8)
        assert c.post("/api/adsb", json={"mod": "kapali"}).json()["ucaklar"] == []
    assert [t for t in threading.enumerate() if t.name.startswith("Thread") and "_deneme" in t.name] == []


def test_ac_coz():
    a = {"hex": "4d24ba", "flight": "KMM785  ", "t": "A20N", "r": "9H-NEE", "alt_baro": 36000, "gs": 430.1,
         "track": 268.8, "lat": 40.92, "lon": 26.97, "baro_rate": 0, "seen_pos": 18.3}
    assert ac_coz(a) == {"hex": "4D24BA", "cagri": "KMM785", "tip": "A20N", "tescil": "9H-NEE", "irtifa_ft": 36000,
                         "hiz_kt": 430.1, "yon": 268.8, "enlem": 40.92, "boylam": 26.97, "dikey": 0}
    assert ac_coz({"hex": "~abc123", "alt_baro": "ground"}) == {"hex": "ABC123", "irtifa_ft": 0, "yerde": True}
    for bozuk in (None, {}, {"hex": "xyz"}, {"hex": "abc123", "lat": 95, "lon": 1}, {"hex": "abc123", "lat": 40},
                  {"hex": "abc123", "lat": 40, "lon": 29, "seen_pos": OMUR + 5}):
        assert ac_coz(bozuk) is None, bozuk
    assert ac_coz({"hex": "abc123", "gs": float("nan"), "alt_baro": True}) == {"hex": "ABC123"}


def test_radyo_ufku(tmp_path):
    assert 420 < ufuk_km(36000) < 450 and ufuk_km(0) < 10
    a = UcakAlici(str(tmp_path), lambda: (40.2, 29.1))
    a.isle({"hex": "AAAAAA", "enlem": 41.0, "boylam": 29.1, "irtifa_ft": 36000.0}, an=1000)   # ~90 km, yüksek
    a.isle({"hex": "BBBBBB", "enlem": 41.0, "boylam": 29.1, "irtifa_ft": 500.0}, an=1000)     # ~90 km, alçak
    d = {u["hex"]: u["duyulur"] for u in a.durum(an=1001)["ucaklar"]}
    assert d == {"AAAAAA": True, "BBBBBB": False}


def test_internet_modu(tmp_path, monkeypatch):
    istekler = []

    def sahte_get(self, url):
        istekler.append(url)
        return httpx.Response(200, json={"ac": [{"hex": "4d24ba", "flight": "THY1", "lat": 40.5, "lon": 29.2, "alt_baro": 30000}]},
                              request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx.Client, "get", sahte_get)
    a = UcakAlici(str(tmp_path), lambda: (40.2345, 29.0612))
    a.sec("internet")
    assert bekle(lambda: a.bagli and len(a.ucaklar) == 1)
    assert istekler[0].endswith("/40.2/29.1/135")          # yalnız yuvarlanmış konum gider
    assert a.durum()["kaynak"].startswith("adsb.lol")
    a.kapat()


def test_internet_429_bekler_hata_saymaz(tmp_path, monkeypatch):
    cevaplar = [httpx.Response(429, headers={"retry-after": "0"})] * 4 + [httpx.Response(200, json={"ac": []})]

    def sahte_get(self, url):
        r = cevaplar.pop(0) if len(cevaplar) > 1 else cevaplar[0]
        r.request = httpx.Request("GET", url)
        return r
    monkeypatch.setattr(httpx.Client, "get", sahte_get)
    monkeypatch.setattr(adsb, "INTERNET_SN", 0.05)
    a = UcakAlici(str(tmp_path), lambda: (40.2, 29.1))
    a.sec("internet")
    assert bekle(lambda: a.bagli) and a.hata == ""
    a.kapat()


def test_internet_konumsuz_ve_hata(tmp_path, monkeypatch):
    a = UcakAlici(str(tmp_path), lambda: None)
    a.sec("internet")
    assert bekle(lambda: "konum" in a.hata)
    a.kapat()

    def bozuk(self, url):
        raise httpx.ConnectError("yok")
    monkeypatch.setattr(httpx.Client, "get", bozuk)
    monkeypatch.setattr(adsb, "INTERNET_SN", 0.05)       # üç ardışık hatadan sonra uyarı çıkar
    a = UcakAlici(str(tmp_path), lambda: (40.2, 29.1))
    a.sec("internet")
    assert bekle(lambda: a.hata == "İnternetten uçak verisi alınamadı") and not a.bagli
    a.kapat()


def test_arayuz_onbellege_takilmaz(tmp_path):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        assert c.get("/js/app.js").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("tema,kod", [("klasik", 200), ("", 200), ("pembe", 400)])
def test_tema(tmp_path, tema, kod):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        r = c.put("/api/ayar", json={"tema": tema})
        assert r.status_code == kod
        if kod == 200:
            assert r.json()["tema"] == tema


@pytest.mark.parametrize("dil,kod", [("en", 200), ("tr", 200), ("", 200), ("xx", 400)])
def test_dil(tmp_path, dil, kod):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        assert c.put("/api/ayar", json={"dil": dil}).status_code == kod
