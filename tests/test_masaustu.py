import socket
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from istasyon import baglanti
from istasyon.alarm import Alarm
from istasyon.ayarlar import VARSAYILAN
from istasyon.sunucu import olustur

AN = datetime(2026, 12, 11, 14, 0).timestamp()
GECE = datetime(2026, 12, 11, 2, 0).timestamp()


def kur(bas, norad=25544, **ek):
    cikan = []
    g = {"norad": norad, "bas": bas, "son": bas + 600, "el": 57.4, "az_bas": 225}
    a = Alarm(lambda: [g], lambda: {**VARSAYILAN, **ek}, {25544: "ISS", 59051: "METEOR"}, lambda m, s: cikan.append((m, s)), lambda: "tr")
    return a, g, cikan


def test_alarm_bir_kez_once_bir_kez_dogunca():
    a, g, cikan = kur(AN + 600)
    a.bak(AN)
    assert cikan == []
    a.bak(AN + 300)
    a.bak(AN + 305)
    assert cikan == [("ISS, 5 dk sonra GB yönünden doğuyor. En fazla 57°", True)]
    a.bak(AN + 600)
    g["son"] += 4       # yeniden hesap birkaç saniye oynatır
    a.bak(AN + 700)
    assert len(cikan) == 2 and "görünüyor" in cikan[1][0]
    a.bak(g["son"] + 1)
    assert len(cikan) == 2
    g.update(bas=AN + 6000, son=AN + 6600)
    a.bak(AN + 5800)
    assert len(cikan) == 3      # sonraki geçiş yeniden haber verilir


def test_alarm_gece_sessiz_ve_secili_uydu():
    a, _, cikan = kur(GECE + 60)
    a.bak(GECE)
    assert cikan[0][1] is False
    a, _, cikan = kur(GECE + 60, gece_sessiz=False)
    a.bak(GECE)
    assert cikan[0][1] is True
    a, _, cikan = kur(AN + 60, norad=59051)
    a.bak(AN)
    assert cikan == [] and a.siradaki(AN) is None


def test_dolu_port_atlanir():
    with socket.create_server(("127.0.0.1", 0)) as dolu:
        p = dolu.getsockname()[1]
        with pytest.raises(OSError):
            baglanti.yuva((p,))
        with baglanti.yuva((p, 0)) as s:
            assert s.getsockname()[1] not in (0, p)
            with pytest.raises(OSError):        # bizim port da paylaşılamaz
                baglanti.yuva((s.getsockname()[1],))


def test_tek_ornek(tmp_path):
    k = baglanti.tek_ornek(str(tmp_path))
    assert k and baglanti.tek_ornek(str(tmp_path)) is None


def test_pencere_istegi(tmp_path):
    app = olustur(str(tmp_path), cevrimici=False)
    istek = []
    with TestClient(app) as c:
        b = {baglanti.BASLIK: "1"}
        assert c.post("/api/pencere", json={"is": "goster"}, headers=b).status_code == 403     # masaüstü değil
        app.state.pencere = istek.append
        assert c.post("/api/pencere", json={"is": "goster"}).status_code == 403                # başlık yok
        assert c.post("/api/pencere", json={"is": "goster"}, headers=b).json()["uygulama"] == "yer-istasyonu"
        assert c.put("/api/ayar", json={"alarm_uydular": [1]}).status_code == 400
        assert c.put("/api/ayar", json={"alarm_uydular": []}).status_code == 200
    assert istek == ["goster"]
