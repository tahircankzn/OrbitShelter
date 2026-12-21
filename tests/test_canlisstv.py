"""Canlı SSTV: ses parça parça verilir; resim ilerledikçe oluşur, kopunca biter, bitince kaydedilir."""
import os
import time

import numpy as np
import pytest

from istasyon import canlisstv, sstv

FS = canlisstv.ORNEK


def resim(kod):
    m = sstv.MODLAR[kod]
    y, x = np.mgrid[0:m["sat"], 0:m["gen"]]
    return np.stack([x * 255 // m["gen"], y * 255 // m["sat"], np.full_like(x, 90)], axis=-1).astype(np.uint8)


def sessiz(sn):
    return np.random.default_rng(2).normal(0, 0.01, int(sn * FS)).astype(np.float32)


def ver(c, x, boy=2048):
    gorulen = []
    for i in range(0, len(x), boy):
        c.isle(x[i:i + boy])
        r = c.resim
        if r and (not gorulen or (r["no"], r["satir"]) != gorulen[-1]):
            gorulen.append((r["no"], r["satir"]))
    return gorulen


@pytest.mark.parametrize("kod", [8, 95, 60])
def test_resim_satir_satir_olusur(kod):
    biten = []
    c = canlisstv.Cozucu(bitince=biten.append)
    asil = resim(kod)
    g = ver(c, np.concatenate([sessiz(1.3), sstv.kodla(asil, kod, oran=1.0005), sessiz(3)]))
    satirlar = [s for _, s in g]
    assert len(satirlar) > 8 and satirlar == sorted(satirlar)       # ilerleyerek geldi
    assert len(biten) == 1 and biten[0]["mod"] == sstv.MODLAR[kod]["ad"]
    assert biten[0]["satir"] >= len(asil) * 0.97
    fark = np.abs(biten[0]["rgb"][4:-8, 8:-8].astype(int) - asil[4:-8, 8:-8]).mean()
    assert fark < 12


def test_kopan_yayin_biter_yenisi_yakalanir():
    biten = []
    c = canlisstv.Cozucu(bitince=biten.append)
    x = sstv.kodla(resim(8), 8)
    ver(c, np.concatenate([sessiz(1), x[:len(x) // 2], sessiz(2.5), x, sessiz(3)]))
    assert [b["no"] for b in biten] == [1, 2]
    assert 100 < biten[0]["satir"] < 140 and (biten[0]["rgb"][200:] == canlisstv.KOYU).all()
    assert biten[1]["satir"] >= 230


def test_yalniz_gurultu_resim_vermez():
    c = canlisstv.Cozucu(bitince=lambda r: pytest.fail("resim yok"))
    ver(c, np.random.default_rng(3).normal(0, 0.3, 20 * FS).astype(np.float32))
    c.bitir()
    assert c.resim is None and len(c._f) <= 3 * FS


class Akis:
    def __init__(self, aygit, geri):
        self.geri = geri
    start = stop = close = lambda self: None


def bekle(kosul, sn=20):
    son = time.time() + sn
    while not kosul():
        assert time.time() < son
        time.sleep(0.02)


def test_kayit_ve_durum(tmp_path):
    a = []
    s = canlisstv.CanliSstv(str(tmp_path), akis=lambda ay, g: a.append(Akis(ay, g)) or a[-1])
    assert s.durum()["resim"] is None and s.png() is None
    s.basla()
    x = (np.concatenate([sessiz(1), sstv.kodla(resim(8), 8)[:20 * FS]]) * 32767).astype(np.int16)
    for i in range(0, len(x), 2048):
        a[0].geri(x[i:i + 2048].tobytes())
    bekle(lambda: s.durum()["resim"])
    assert s.png()[:4] == b"\x89PNG" and s.durum()["acik"]
    s.dur()                                                         # yarım resim olduğu kadarıyla kaydedilir
    bekle(lambda: s.durum()["kaydedilen"])
    ad = s.durum()["kaydedilen"]
    assert sstv.AD.fullmatch(ad) and os.path.isfile(tmp_path / ad) and s.durum()["resim"]["bitti"]


def test_ses_girisi_yoksa(tmp_path):
    def yok(*_):
        raise OSError
    s = canlisstv.CanliSstv(str(tmp_path), akis=yok)
    with pytest.raises(ValueError, match="Ses girişi"):
        s.basla()
    assert not s.durum()["acik"] and s.durum()["hata"]


def test_deneme_kaydedilmez(tmp_path, monkeypatch):
    asil = canlisstv.DenemeSesi
    monkeypatch.setattr(canlisstv, "DenemeSesi", lambda g, b: asil(g, b, hiz=60))
    s = canlisstv.CanliSstv(str(tmp_path))
    s.basla(deneme=True)
    bekle(lambda: not s.durum()["acik"] and (s.durum()["resim"] or {}).get("bitti"))
    assert s.durum()["resim"]["satir"] >= 230 and not os.listdir(tmp_path)


def test_api(tmp_path):
    from fastapi.testclient import TestClient
    from istasyon.sunucu import olustur
    with TestClient(olustur(str(tmp_path), cevrimici=False), base_url="http://127.0.0.1:41710") as c:
        assert c.get("/api/sstv/canli").json()["acik"] is False
        assert c.get("/api/sstv/canli/resim").status_code == 404
        assert c.post("/api/sstv/canli", json={"is": "yok"}).status_code == 400
        assert c.post("/api/sstv/canli", json={"is": "deneme"}).json()["deneme"]
        assert not c.post("/api/sstv/canli", json={"is": "dur"}).json()["acik"]
