import json
import time
import wave

import pytest
from fastapi.testclient import TestClient

from istasyon import yorunge
from istasyon.ayarlar import VARSAYILAN
from istasyon.duzeltme import Duzeltme, tle_kaydir
from istasyon.ilerleme import Ilerleme, hesapla
from istasyon.ses import EN_UZUN, SesKayit
from istasyon.sunucu import olustur
from istasyon.uydular import tle_coz
from tests.test_istasyon import AN, L1, L2, YER


class SahteAkis:
    def __init__(self, geri):
        self.geri = geri

    def start(self):
        self.geri(b"\x00\x40" * 22050)

    def stop(self):
        pass
    close = stop


def sahte(_, geri):
    return SahteAkis(geri)


def test_tle_kaydirma_gecisi_o_kadar_oteler():
    for sn in (30, -45):
        l1 = tle_kaydir(L1, sn)
        assert tle_coz(l1 + "\n" + L2, 25544)
        a, = yorunge.gecisler(yorunge.uydu(L1, L2), yorunge.gozlemci(YER), an=AN, saat=24)[:1]
        b, = yorunge.gecisler(yorunge.uydu(l1, L2), yorunge.gozlemci(YER), an=AN, saat=24)[:1]
        assert abs((b["tepe"] - a["tepe"]) - sn) < 4     # Dünya da döndüğü için tam eşit olmaz
    assert tle_kaydir(L1, 0)[18:32] == L1[18:32]


def test_duzeltme_ogrenir_saklar_ve_yeni_veriyle_duser(tmp_path):
    d = Duzeltme(str(tmp_path))
    assert d.ogren(25544, "eski", 20) == 20
    assert d.ogren(25544, "eski", 10) == 25      # ikinci gözlem yarım ağırlıkla
    assert Duzeltme(str(tmp_path)).fark(25544, "eski") == 25
    assert d.fark(25544, "yeni") == 0
    with pytest.raises(ValueError):
        d.ogren(25544, "eski", 500)
    d.sil(25544)
    assert Duzeltme(str(tmp_path)).fark(25544, "eski") == 0


def test_ses_kaydi(tmp_path):
    s = SesKayit(str(tmp_path), sahte)
    s.basla("ISS/../x")
    assert s.durum()["seviye"] > 0.4 and s.liste() == []
    ad = s.dur()
    k, = s.liste()
    assert k["ad"] == ad and k["uydu"] == "ISSx" and k["sn"] == 1
    with wave.open(s.yol(ad)) as w:
        assert w.getnframes() == 22050
    assert s.yol("../ayarlar.json") is None and s.yol("..\\defter.db") is None


def test_mikrofon_yoksa_bos_dosya_kalmaz(tmp_path):
    def bozuk(*_):
        raise OSError("yok")
    s = SesKayit(str(tmp_path), bozuk)
    with pytest.raises(ValueError):
        s.basla("ISS")
    assert s.ad is None and s.liste() == []


def test_otomatik_kayit_yalniz_acikken(tmp_path):
    s = SesKayit(str(tmp_path), sahte)
    g, adlar = [{"norad": 25544, "bas": 1000, "son": 1600}], {25544: "ISS"}
    s.bak(g, VARSAYILAN, adlar, an=1100)
    assert s.ad is None                          # varsayılan kapalı
    a = {**VARSAYILAN, "oto_kayit": True}
    s.bak(g, a, adlar, an=900)
    assert s.ad is None
    s.bak(g, a, adlar, an=1100)
    assert s.ad.endswith("_ISS.wav")
    s.bak([], a, adlar, an=1601)
    assert s.ad is None
    s.basla("x")
    s.bak([], VARSAYILAN, adlar, an=time.time() + EN_UZUN + 1)
    assert s.ad is None                          # unutulan kayıt durur


def qso(mhz, mod="FM", yer=""):
    return {"mhz": mhz, "mod": mod, "yer": yer}


def test_rozet_ve_rutbe(tmp_path):
    i = Ilerleme(str(tmp_path))
    var = lambda r: {x["id"] for x in r["rozetler"] if x["var"]}  # noqa: E731
    bos = hesapla(VARSAYILAN, [], [], [], i.al())
    assert bos["puan"] == 0 and bos["rutbe"] == "cirak" and not var(bos)
    i.izlendi({"norad": 25544, "bas": 1000, "el": 80}, True)
    i.izlendi({"norad": 25544, "bas": 1010, "el": 80}, True)      # aynı geçiş
    r = hesapla({**VARSAYILAN, "cagri": "TA7TCK", "enlem": 40}, [qso(436.795), qso(145.65, yer="Bursa")], [], [], i.al())
    assert var(r) == {"kurulum", "nobet", "zirve", "gece", "ilkqso", "uyduqso", "role", "ikibant"}
    assert i.yeni_rozet(r["rozetler"]) and i.yeni_rozet(r["rozetler"]) == []
    assert Ilerleme(str(tmp_path)).yeni_rozet(r["rozetler"]) == []
    (tmp_path / "ilerleme.json").write_text(json.dumps({"izlenen": "x"}))
    assert Ilerleme(str(tmp_path)).al()["izlenen"] == []


def test_yeni_qso_turleri_gercek_rf_rozetlerini_ayirir(tmp_path):
    d = Ilerleme(str(tmp_path)).al()
    internet = {**qso(145.65, mod="SSTV"), "ortam": "internet", "yayilim": "ECH", "alis_mhz": 435.0}
    frekanssiz = {**qso(None), "ortam": "rf"}
    uydu = {**qso(None, mod="FT4"), "ortam": "rf", "yayilim": "SAT", "alis_mhz": 435.0}

    def rozetler(kayitlar):
        return {r["id"]: r for r in hesapla(VARSAYILAN, kayitlar, [], [], d)["rozetler"]}

    r = rozetler([internet, frekanssiz])
    assert r["qso10"]["n"] == 2
    assert all(not r[k]["var"] for k in ("role", "uyduqso", "sstv", "ikibant"))
    r = rozetler([internet, uydu, qso(145.65)])
    assert r["uyduqso"]["var"] and r["role"]["var"] and r["ikibant"]["n"] == 1
    r = rozetler([qso(145.65), {**uydu, "mhz": 435.0}])
    assert r["uyduqso"]["var"] and r["ikibant"]["var"]


def test_uclar(tmp_path):
    with TestClient(olustur(str(tmp_path), cevrimici=False)) as c:
        assert c.get("/api/hafta").json() == []
        assert c.post("/api/duzelt", json={"norad": 25544}).status_code == 400
        assert c.get("/api/ses").json()["ad"] is None
        assert c.get("/api/ses/dosya/x.wav").status_code == 404
        assert c.delete("/api/ses/dosya/..%5Cdefter.db").status_code == 404
        assert c.post("/api/rozetler", json={}).json() == {"yeni": []}
        assert c.get("/api/rozetler").json()["rutbe"] == "cirak"
