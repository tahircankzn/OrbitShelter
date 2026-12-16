"""APRS, SSTV, gemi (AIS) ve tropo."""
import os
import time

import numpy as np
from fastapi.testclient import TestClient

from istasyon import ais, aprs, sstv, tropo
from istasyon.sunucu import olustur


# ---------------------------------------------------------------- APRS
def _ses(*paketler, gurultu=0.0):
    p = [np.zeros(2000, np.float32)]
    for k, hdf, b in paketler:
        p += [aprs.kodla_ses(aprs.kodla_cerceve(k, hdf, b, ("WIDE1-1",))), np.zeros(1500, np.float32)]
    x = np.concatenate(p)
    return x + np.random.default_rng(1).normal(0, gurultu, len(x)).astype(np.float32)


def test_aprs_gidis_donus_gurultulu():
    x = _ses(*[(f"TA7T{i}", "APRS", f"!4012.{i:02d}N/02904.56E>deneme {i}") for i in range(10)], gurultu=0.2)
    d, cerceve = aprs.CokluAfsk(), []
    for i in range(0, len(x), 2048):
        cerceve += d.isle(x[i:i + 2048], i / 22050)
    paket = [aprs.cozumle(aprs.ax25(c)) for c in cerceve]
    assert len(paket) == 10
    assert paket[0]["cagri"] == "TA7T0" and paket[0]["yol"] == ["WIDE1-1"]
    assert abs(paket[0]["enlem"] - 40.2) < 0.01 and abs(paket[0]["boylam"] - 29.076) < 0.01


def test_aprs_bicimleri():
    coz = lambda b, h="APRS": aprs.cozumle(aprs.ax25(aprs.kodla_cerceve("TA7TCK", h, b)))
    s = coz("=/5L!!<*e7>7P[Compressed")                       # APRS belgesindeki sıkışık örnek: 49.5 N, 72.75 W
    assert abs(s["enlem"] - 49.5) < 1e-3 and abs(s["boylam"] + 72.75) < 1e-3
    s = coz("@092345z4012.34N/02904.56E_220/004g005t077")
    assert s["simge"] == "/_" and s["yon"] == 220 and s["hiz_kmh"] == 7
    assert coz(">Bursa'dan selam")["tur"] == "durum"
    assert aprs.ax25(aprs.kodla_cerceve("TA7TCK", "APRS", "x")[:-1] + b"\x00") is None or not aprs.fcs_dogru(aprs.kodla_cerceve("TA7TCK", "APRS", "x")[:-1] + b"\x00")


def test_aprs_kayittan(tmp_path):
    yol = str(tmp_path / "a.wav")
    aprs.kaydet_wav(yol, _ses(("TA7TCK-9", "APRS", "!4012.34N/02904.56E>mobil")))
    r = aprs.dosya_coz(yol)
    assert [x["cagri"] for x in r] == ["TA7TCK-9"]


# ---------------------------------------------------------------- SSTV
def _resim(W, H):
    y, x = np.mgrid[0:H, 0:W]
    r = np.zeros((H, W, 3))
    r[..., 0], r[..., 1], r[..., 2] = x / W * 255, y / H * 255, ((x // 40 + y // 40) % 2) * 200 + 20
    return r


def test_sstv_modlari_saat_kaymasiyla():
    for kod in (95, 8, 44, 60):
        m = sstv.MODLAR[kod]
        img = _resim(m["gen"], m["sat"])
        x = np.concatenate([np.zeros(11025, np.float32), sstv.kodla(img, kod, oran=1.0005), np.zeros(11025, np.float32)])
        f = sstv.anlik_frekans(x, 22050)
        v = sstv.vis_bul(f, 22050)
        assert [k for _, k in v] == [kod], m["ad"]
        rgb, ad, satir = sstv.resim_coz(f, 22050, *v[0])
        assert ad == m["ad"] and satir == m["sat"]
        assert np.median(np.abs(rgb.astype(float) - img)) < 6, ad


def test_sstv_kayittan_png(tmp_path):
    m = sstv.MODLAR[8]
    x = np.concatenate([np.zeros(22050, np.float32), sstv.kodla(_resim(m["gen"], m["sat"]), 8), np.zeros(22050, np.float32)])
    aprs.kaydet_wav(str(tmp_path / "k.wav"), x)
    r = sstv.coz(str(tmp_path / "k.wav"), str(tmp_path / "png"))
    assert len(r) == 1 and r[0]["mod"] == "Robot 36" and r[0]["tam"]
    assert sstv.liste(str(tmp_path / "png"))[0]["ad"] == r[0]["ad"]


def test_sstv_sessizlikte_resim_yok(tmp_path):
    aprs.kaydet_wav(str(tmp_path / "s.wav"), np.random.default_rng(0).normal(0, 0.3, 22050 * 20).astype(np.float32))
    assert sstv.coz(str(tmp_path / "s.wav"), str(tmp_path / "png")) == []


# ---------------------------------------------------------------- gemiler
def test_ais_mesajlari():
    g = ais.GemiAlici(lambda: (40.19, 29.06), lambda: "")
    g.isle({"MessageType": "PositionReport", "MetaData": {"MMSI": 271000001, "ShipName": "TEST GEMI  "},
            "Message": {"PositionReport": {"Latitude": 40.43, "Longitude": 29.1, "Sog": 12.3, "Cog": 90, "TrueHeading": 511, "NavigationalStatus": 0}}})
    g.isle({"MessageType": "ShipStaticData", "MetaData": {"MMSI": 271000001},
            "Message": {"ShipStaticData": {"Name": "TEST GEMI", "Type": 70, "Destination": "GEMLIK", "CallSign": "TCAB", "Dimension": {"A": 100, "B": 20}}}})
    d = g.durum()
    s = d["gemiler"][0]
    assert s["ad"] == "TEST GEMI" and s["tip"] == "Yük gemisi" and s["yon"] == 90 and s["boy_m"] == 120 and 25 < s["km"] < 30
    assert ais.alan((40.19, 29.06)) == [[38.75, 27.25], [41.25, 30.75]]


def test_ais_internet_anahtarsiz_acilmaz():
    g = ais.GemiAlici(lambda: (40.19, 29.06), lambda: "")
    try:
        g.sec("internet")
        assert False
    except ValueError as e:
        assert "anahtar" in str(e)


# ---------------------------------------------------------------- tropo
def test_tropo_sinif():
    def veri(t2, rh2, t925, rh925):
        return {"elevation": 150, "hourly": {"time": [0], "temperature_2m": [t2], "relative_humidity_2m": [rh2], "surface_pressure": [1000],
                **{f"{v}_{p}hPa": [x] for p, (te, rh, z) in {1000: (None, None, 110), 925: (t925, rh925, 800), 850: (t925 - 5, 30, 1500)}.items()
                   for v, x in (("temperature", te), ("relative_humidity", rh), ("geopotential_height", z))}}}
    assert tropo.hesapla(veri(12, 60, 7, 55))[0]["sinif"] == "normal"          # standart atmosfer
    assert tropo.hesapla(veri(8, 95, 14, 20))[0]["sinif"] == "cok_iyi"         # nemli soğuk yer, kuru sıcak üst: terselme
    assert [tropo.sinif(g)[0] for g in (-10, -40, -60, -100)] == ["zayif", "normal", "iyi", "cok_iyi"]
    assert tropo.kirilma(15, 0, 1013.25) > 270


# ---------------------------------------------------------------- uç noktalar
def test_uc_noktalar(tmp_path):
    app = olustur(tmp_path, cevrimici=False)
    with TestClient(app) as c:
        b = {"X-Yer-Istasyonu": "1"}
        c.put("/api/ayar", json={"enlem": 40.18, "boylam": 29.06}, headers=b)
        d = c.post("/api/aprs", json={"is": "deneme"}).json()
        assert len(d["istasyonlar"]) == 5 and all(s["deneme"] for s in d["istasyonlar"]) and "km" in d["istasyonlar"][0]
        assert c.post("/api/gemiler", json={"mod": "internet"}).status_code == 400
        d = c.post("/api/gemiler", json={"mod": "deneme"}).json()
        for _ in range(20):
            if c.get("/api/gemiler").json()["gemiler"]:
                break
            time.sleep(0.1)
        assert len(c.get("/api/gemiler").json()["gemiler"]) == 6
        c.post("/api/gemiler", json={"mod": "kapali"})
        assert c.get("/api/durum").json()["ayar"]["gemi_mod"] == "kapali"
        assert c.get("/api/sstv").json() == []
        assert c.post("/api/sstv/coz", json={"ad": "../x.wav"}).status_code == 404
        assert c.get("/api/sstv/dosya/..%2Fayarlar.json").status_code == 404
        r = c.put("/api/ayar", json={"ais_anahtar": "abc<script>123"}).json()
        assert r["ais_anahtar"] == "abcscript123"
