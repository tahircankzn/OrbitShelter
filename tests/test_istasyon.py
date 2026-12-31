from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from istasyon import yorunge
from istasyon.defter import adif, bant
from istasyon.sunucu import olustur
from istasyon.uydular import TleDeposu, tle_coz

L1 = "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927"
L2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"
AN = datetime(2008, 9, 20, 12, 25, 40, tzinfo=timezone.utc)
YER = {"enlem": 41.0, "boylam": 39.72, "rakim": 0}


@pytest.fixture
def istemci(tmp_path):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        yield c


def test_tle_saglama():
    assert tle_coz(f"ISS\n{L1}\n{L2}\n", 25544) == (L1, L2)
    for bozuk in ("No GP data found", f"{L1}\n{L2[:-1]}0", ""):
        with pytest.raises(ValueError):
            tle_coz(bozuk, 25544)
    with pytest.raises(ValueError):
        tle_coz(f"{L1}\n{L2}", 27607)


def test_bozuk_onbellek_acilisi_engellemez(tmp_path):
    (tmp_path / "tle.json").write_text('{"25544": {"l1": "x"}}')
    assert TleDeposu(str(tmp_path)).al() == {}


def test_anlik_konum_makul():
    d = yorunge.anlik(yorunge.uydu(L1, L2), yorunge.gozlemci(YER), AN)
    assert 320 < d["irtifa"] < 400 and abs(d["enlem"]) < 52 and 0 <= d["az"] < 360


def test_gecisler():
    s, y = yorunge.uydu(L1, L2), yorunge.gozlemci(YER)
    hepsi = yorunge.gecisler(s, y, 48, 0, AN)
    assert 6 <= len(hepsi) <= 16
    for g in hepsi:
        assert g["bas"] < g["tepe"] < g["son"] and g["son"] - g["bas"] < 800
        assert max(e for _, e in g["yol"]) <= g["el"] + 0.1
    yuksek = yorunge.gecisler(s, y, 48, 30, AN)
    assert len(yuksek) < len(hepsi) and all(g["el"] >= 30 for g in yuksek)
    # geçişin ortasında sorulursa süren geçiş listede kalmalı
    orta = datetime.fromtimestamp(hepsi[0]["tepe"], timezone.utc)
    assert abs(yorunge.gecisler(s, y, 48, 0, orta)[0]["bas"] - hepsi[0]["bas"]) < 2


def test_doppler_yonu():
    assert yorunge.doppler(145_800_000, -7) > 145_800_000 > yorunge.doppler(145_800_000, 7)
    assert abs(yorunge.doppler(145_800_000, -7) - 145_803_404) < 2


def test_lokator():
    assert yorunge.lokator(48.14666, 11.60833) == "JN58td"
    assert yorunge.lokator(90, 180) == "RR99xx"


def test_konumsuz_acilis(istemci):
    assert istemci.get("/api/durum").json()["lokator"] is None
    assert istemci.get("/api/gecisler").json() == [] and istemci.get("/").status_code == 200


def test_ayar(istemci):
    r = istemci.put("/api/ayar", json={"cagri": "ta7tck", "enlem": 41.0, "boylam": 39.72})
    assert r.json()["cagri"] == "TA7TCK"
    assert istemci.get("/api/durum").json()["lokator"] == "KN91ua"
    for kotu in ({"enlem": 95}, {"enlem": None}, {"cagri": "<b>"}, {"yok": 1}, {"takip": 5}, {"alarm_dk": True}):
        assert istemci.put("/api/ayar", json=kotu).status_code == 400, kotu
    assert istemci.get("/api/durum").json()["ayar"]["enlem"] == 41.0


def test_yabanci_host_reddedilir(istemci):
    assert istemci.get("/api/durum", headers={"host": "kotu.example"}).status_code == 400


def test_qso(istemci):
    q = {"cagri": "ta1abc", "mhz": "145,5", "mod": "FM", "rst_g": "59", "ad": "Çağrı Şen", "utc": "2026-12-11T15:00:00+03:00"}
    kimlik = istemci.post("/api/kayit/qso", json=q).json()["id"]
    k = istemci.get("/api/kayit/qso").json()[0]
    assert (k["cagri"], k["mhz"], k["utc"]) == ("TA1ABC", 145.5, "2026-12-11T12:00:00Z")
    m = istemci.get("/api/defter.adi").text
    assert "<CALL:6>TA1ABC<QSO_DATE:8>20261211<TIME_ON:6>120000<FREQ:5>145.5<BAND:2>2m<MODE:2>FM" in m
    assert "<NAME:9>Cagri Sen" in m
    assert istemci.put(f"/api/kayit/qso/{kimlik}", json={**q, "mod": "CW"}).status_code == 200
    assert istemci.get("/api/kayit/qso").json()[0]["mod"] == "CW"
    for kotu in ({"cagri": "!!"}, {"mhz": "x"}, {"mod": "XX"}, {"utc": "dün"}):
        assert istemci.post("/api/kayit/qso", json={**q, **kotu}).status_code == 400, kotu
    assert istemci.delete(f"/api/kayit/qso/{kimlik}").status_code == 200
    assert istemci.delete(f"/api/kayit/qso/{kimlik}").status_code == 404
    assert istemci.get("/api/kayit/sqlite_master").status_code == 404


def test_qso_formu_baglanti_ve_frekanslari_bagimsiz_saklar(istemci):
    q = {"cagri": "TA1ABC", "mod": "FT4", "utc": "2026-12-11T15:00:00Z"}
    assert "FT4" in istemci.get("/api/durum").json()["modlar"]
    r = istemci.post("/api/kayit/qso", json={**q, "ortam": "internet", "mhz": "", "grid": "kn91ua12xb34"})
    assert r.is_success, r.text
    kimlik = r.json()["id"]
    kayit, = istemci.get("/api/kayit/qso").json()
    assert (kayit["ortam"], kayit["yayilim"], kayit["mhz"], kayit["alis_mhz"], kayit["grid"]) == (
        "internet", "INTERNET", None, None, "KN91UA12XB34",
    )
    # Eski istemcinin düzenlemesi yeni alanları silmemeli.
    assert istemci.put(f"/api/kayit/qso/{kimlik}", json={**q, "notlar": "Önceki istemci"}).is_success
    kayit, = istemci.get("/api/kayit/qso").json()
    assert kayit["grid"] == "KN91UA12XB34" and kayit["yayilim"] == "INTERNET"
    assert kayit["notlar"] == "Önceki istemci"
    uydu = {**q, "ortam": "rf", "yayilim": "SAT", "grid": "KN91", "uydu_adi": "ISS",
            "mhz": "", "alis_mhz": "145,800"}
    assert istemci.put(f"/api/kayit/qso/{kimlik}", json=uydu).is_success
    kayit, = istemci.get("/api/kayit/qso").json()
    assert kayit["id"] == kimlik and kayit["uydu_adi"] == "ISS"
    assert kayit["yayilim"] == "SAT" and kayit["mhz"] is None and kayit["alis_mhz"] == 145.8


@pytest.mark.parametrize("ekler", [
    {"ortam": "bilinmiyor"}, {"ortam": "rf", "yayilim": "ECH"},
    {"ortam": "internet", "yayilim": "SAT"}, {"ortam": "internet", "uydu_adi": "ISS"},
    {"uydu_adi": "X" * 49}, {"grid": "KN91ABC"}, {"grid": "ZZ91UA"}, {"grid": "KN91YZ"},
    {"grid": "KN91UA12XXab"}, {"alis_mhz": "NaN"}, {"alis_mhz": -1},
])
def test_qso_ayrintilari_gecersizse_deftere_yazilmaz(istemci, ekler):
    r = istemci.post("/api/kayit/qso", json={"cagri": "TA1ABC", "mod": "FM", **ekler})
    assert r.status_code == 400
    assert istemci.get("/api/kayit/qso").json() == []


def test_role_csv_ya_hep_ya_hic(istemci):
    b = {"Content-Type": "text/csv"}
    iyi = "ad;sehir;dinle;gonder;ton\nDağ;Deneme;145,600;145,000;88,5\nUHF;Deneme;439.000;431.400;\n"
    assert istemci.post("/api/role-csv", content=iyi.encode("cp1254"), headers=b).json() == {"eklenen": 2}
    kotu = "ad,dinle\nBir,145.600\nIki,150.000\n"       # amatör bant dışı
    r = istemci.post("/api/role-csv", content=kotu.encode(), headers=b)
    assert r.status_code == 400 and "3. satır" in r.json()["detail"]
    assert len(istemci.get("/api/kayit/role").json()) == 2
    assert istemci.post("/api/role-csv", content=iyi.encode(), headers={"Content-Type": "text/plain"}).status_code == 415


def test_bant_ve_dmr():
    assert bant(145.5) == "2m" and bant(435) == "70cm" and bant(137) == ""
    q = dict(cagri="DL1ABC", utc="2026-01-01T00:00:00Z", mhz=14.2, mod="DMR", rst_g="", rst_a="", ad="", yer="", notlar="")
    assert "<MODE:12>DIGITALVOICE<SUBMODE:3>DMR" in adif([q])
