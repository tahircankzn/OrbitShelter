from fastapi.testclient import TestClient

from istasyon import havalimani as hv
from istasyon.sunucu import olustur

LTBR = hv.UYARI


def ucak(**k):
    return {"enlem": LTBR["enlem"] + 0.15, "boylam": LTBR["boylam"] - 0.2, "irtifa_ft": 6000, "yon": 120, "dikey": -800, **k}


def test_iniyor():
    # Yenişehir'in batısında, doğuya (havalimanına) dönük ve alçalıyor
    assert hv.hareket(ucak()) == "iniyor"


def test_kalkti():
    assert hv.hareket(ucak(yon=300, dikey=1500)) == "kalkti"


def test_yuksekten_gecen_ve_uzaktaki_sayilmaz():
    assert hv.hareket(ucak(irtifa_ft=35000, dikey=0)) is None
    assert hv.hareket(ucak(enlem=LTBR["enlem"] + 2)) is None
    assert hv.hareket(ucak(yerde=True)) is None
    assert hv.hareket({"hex": "abc"}) is None


def test_alcalip_uzaklasan_inmiyor():
    assert hv.hareket(ucak(yon=300, dikey=-800, irtifa_ft=9000)) is None


def test_baska_meydandan_kalkan_sayilmaz():
    # canlı veride görülen durum: Sabiha Gökçen'den kalkıp Yenişehir'e 48 km'ye gelen, tırmanan uçak
    ltfj = next(h for h in hv.HAVALIMANLARI if h["icao"] == "LTFJ")
    u = {"enlem": ltfj["enlem"] - 0.3, "boylam": ltfj["boylam"] - 0.1, "irtifa_ft": 9500, "yon": 300, "dikey": 2368}
    assert 40 < hv._km(LTBR["enlem"], LTBR["boylam"], u["enlem"], u["boylam"]) < 55
    assert hv.hareket(u) is None


def test_uzakta_cok_yuksek_ya_da_iz_ters_ise_sayilmaz():
    assert hv.hareket(ucak(irtifa_ft=10500, enlem=LTBR["enlem"] + 0.05, boylam=LTBR["boylam"] - 0.15)) is None   # 14 km'de 10.500 ft: yaklaşma değil
    yakin, uzak = [LTBR["enlem"] + 0.05, LTBR["boylam"] - 0.05], [LTBR["enlem"] + 0.3, LTBR["boylam"] - 0.4]
    assert hv.hareket(ucak(iz=[yakin, [LTBR["enlem"] + 0.15, LTBR["boylam"] - 0.2]])) is None      # iz meydandan uzaklaşıyor: inmiyor
    assert hv.hareket(ucak(iz=[uzak, [LTBR["enlem"] + 0.15, LTBR["boylam"] - 0.2]])) == "iniyor"
    assert hv.hareket(ucak(yon=300, dikey=1500, iz=[yakin, [LTBR["enlem"] + 0.15, LTBR["boylam"] - 0.2]])) == "kalkti"


def test_frekanslar_dogru_bantta():
    for h in hv.HAVALIMANLARI:
        assert h["frekans"]
        for f, _ in h["frekans"]:
            assert 118 <= f <= 137, (h["icao"], f)


def test_havalimani_listesi_ve_mod_hatirlanir(tmp_path):
    app = olustur(tmp_path, cevrimici=False)
    with TestClient(app) as c:
        b = {"X-Yer-Istasyonu": "1"}
        c.put("/api/ayar", json={"enlem": 40.18, "boylam": 29.06}, headers=b)
        l = c.get("/api/havalimanlari", headers=b).json()
        assert l[0]["icao"] == "LTBR" and 30 < l[0]["km"] < 60      # Bursa merkezden en yakını Yenişehir
        c.post("/api/adsb", json={"mod": "deneme"}, headers=b)
        assert c.get("/api/durum", headers=b).json()["ayar"]["ucak_mod"] == "kapali"     # deneme hatırlanmaz
        assert c.get("/api/durum", headers=b).json()["ayar"]["ucak_uyari"] is True
        c.post("/api/adsb", json={"mod": "kapali"}, headers=b)
