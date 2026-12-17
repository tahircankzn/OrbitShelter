import json
import sqlite3
from base64 import b64decode, b64encode
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from pypdf import PdfReader
from qrcode import QRCode

from istasyon import qsl, qsl_sablon
from istasyon.defter import Defter
from istasyon.sunucu import olustur

QSO = {"cagri": "TA1ABC/P", "utc": "2026-04-12T17:12:45+03:00", "mhz": "145.5125", "mod": "FM",
       "rst_g": "59", "rst_a": "57", "ad": "Çağrı Şen", "yer": "Iğdır · Şanlıurfa", "notlar": "Özel not"}
OPERATOR = "TA2ABC"


@pytest.fixture
def istemci(tmp_path):
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert c.put("/api/ayar", json={"cagri": OPERATOR}).is_success
        yield c


@pytest.fixture
def kart(istemci):
    kimlik = istemci.post("/api/kayit/qso", json=QSO).json()["id"]
    yol = f"/api/qsl/{kimlik}"
    kaynak = istemci.get(yol).json()
    return yol, {"kayit": kaynak["kayit"], "onayli_cagri": kaynak["cagri"], "dil": "tr"}


def _gorsel(boyut=(640, 400), renk="red", bicim="PNG", **secenekler):
    dosya = BytesIO()
    Image.new("RGB", boyut, renk).save(dosya, format=bicim, **secenekler)
    return dosya.getvalue()


def _base64(ham):
    return b64encode(ham).decode("ascii")


def _ciktilar(cevap, boyut):
    assert cevap.status_code == 200, cevap.text[:160]
    assert cevap.headers["Cache-Control"] == "no-store"
    d = cevap.json()
    pdf = PdfReader(BytesIO(b64decode(d["pdf"])))
    assert len(pdf.pages) == 2
    sonuc = []
    for sayfa, yuz in zip(pdf.pages, ("on", "arka"), strict=True):
        png = Image.open(BytesIO(b64decode(d[yuz])))
        assert png.format == "PNG" and png.size == boyut
        assert sayfa.rotation == 0
        assert list(sayfa.mediabox) == pytest.approx((0, 0, boyut[0] * .24, boyut[1] * .24))
        assert sayfa.cropbox == sayfa.mediabox
        gomulu, = sayfa.images
        assert gomulu.image.size == boyut and gomulu.image.tobytes() == png.tobytes()
        sonuc.append(png)
    return sonuc


def test_mevcut_qso_esleme_ve_kayipsiz_iki_sayfa(istemci, kart, tmp_path, monkeypatch):
    yol, istek = kart
    once = istemci.get("/api/kayit/qso").json()
    kaynak = istemci.get(yol)
    assert kaynak.headers["Cache-Control"] == "no-store"
    assert kaynak.json()["qso"] == {**{k: QSO[k] for k in ("cagri", "mod", "rst_g", "rst_a", "ad", "yer")},
                                     "utc": "2026-04-12T14:12:45Z", "mhz": 145.5125}

    metinler = []
    metin = qsl_sablon._metin

    def izle(ciz, boyut, yazi, *args, **kwargs):
        metinler.append(yazi)
        return metin(ciz, boyut, yazi, *args, **kwargs)

    monkeypatch.setattr(qsl_sablon, "_metin", izle)
    profil = {"ad": "Özge Ünal", "qth": "İzmir", "lokator": "km38aa"}
    on, arka = _ciktilar(istemci.post(yol, json={**istek, "profil": profil}), qsl_sablon.BOYUT)
    assert on.tobytes() != arka.tobytes()
    assert {"Özge Ünal", "İzmir", "KM38AA", "Çağrı Şen", "QTH  Iğdır · Şanlıurfa", "TA2ABC  →  TA1ABC/P",
            "RST TX 59    RST RX 57", "2026-04-12 14:12:45 UTC  /  145.5125 MHz  /  FM"} <= set(metinler)
    assert QSO["notlar"] not in metinler
    assert istemci.get("/api/kayit/qso").json() == once
    assert istemci.get(yol).json()["profil"] == {}
    with sqlite3.connect(tmp_path / "defter.db") as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall() == [("qso",), ("role",)]


def test_ozel_png_jpeg_ve_kaynak_degismez(istemci, kart, tmp_path):
    boyut = (700, 430)
    bilgi = PngImagePlugin.PngInfo()
    bilgi.add_text("Comment", "Özel resim bilgisi")
    on = _gorsel(boyut, pnginfo=bilgi)
    arka = _gorsel(boyut, "blue", "JPEG")
    kaynak = tmp_path / "orijinal.png"
    kaynak.write_bytes(on)
    yol, istek = kart
    a, b = _ciktilar(istemci.post(yol, json={**istek, "on": _base64(kaynak.read_bytes()), "arka": _base64(arka)}), boyut)
    assert a.getpixel((0, 0)) == (255, 0, 0)
    assert b.getpixel((0, 0)) == Image.open(BytesIO(arka)).getpixel((0, 0))
    assert "Comment" not in a.info
    assert kaynak.read_bytes() == on
    _ciktilar(istemci.post(yol, json={**istek, "arka": _base64(arka)}), boyut)


def test_qr_beyaz_quiet_zone_ve_moduller(istemci, kart):
    yol, istek = kart
    url = "https://orbit.example/istasyon"
    cevap = istemci.post(yol, json={**istek, "profil": {"qr_url": url}})
    arka = Image.open(BytesIO(b64decode(cevap.json()["arka"])))
    qr = QRCode(border=4, box_size=1)
    qr.add_data(url)
    matris = qr.get_matrix()
    en, boy = arka.size
    x2, y2 = round(.92 * en), round(.89 * boy)
    hucre = min(x2 - round(.61 * en), y2 - round(.42 * boy)) // len(matris)
    kenar = len(matris) * hucre
    kod = arka.crop((x2 - kenar, y2 - kenar, x2, y2))
    assert kod.size == (kenar, kenar) and hucre >= 2
    for y, satir in enumerate(matris):
        for x, dolu in enumerate(satir):
            beklenen = 0 if dolu else 255
            assert kod.getpixel((x * hucre, y * hucre)) == (beklenen,) * 3
            if x < 4 or y < 4 or x >= len(matris) - 4 or y >= len(matris) - 4:
                assert not dolu


def test_bos_defter_ve_gecersiz_kimlik(istemci):
    assert istemci.get("/api/kayit/qso").json() == []
    assert istemci.get("/api/qsl/1").status_code == 404
    for kimlik in ("-1", "0", "nan", str(2**63)):
        assert istemci.get(f"/api/qsl/{kimlik}").status_code == 422


def test_ingilizce_kartta_turkce_qso_kullanilir(istemci, kart):
    yol, istek = kart
    _ciktilar(istemci.post(yol, json={**istek, "dil": "en"}), qsl_sablon.BOYUT)


def test_cagri_onayi_ve_eski_qso_korunur(istemci, kart):
    yol, istek = kart
    assert istemci.post(yol, json={k: v for k, v in istek.items() if k != "onayli_cagri"}).status_code == 400
    assert istemci.put("/api/ayar", json={"cagri": "TA3ABC"}).is_success
    assert istemci.post(yol, json=istek).status_code == 409
    assert istemci.put("/api/ayar", json={"cagri": ""}).is_success
    assert istemci.get(yol).json()["cagri"] == ""
    assert istemci.post(yol, json={**istek, "onayli_cagri": ""}).status_code == 400


def test_degisen_ve_yeniden_kullanilan_kayit(istemci, kart):
    yol, istek = kart
    kimlik = int(yol.rsplit("/", 1)[1])
    kayit = f"/api/kayit/qso/{kimlik}"
    assert istemci.put(kayit, json={**QSO, "mod": "SSB"}).is_success
    assert istemci.post(yol, json=istek).status_code == 409
    assert istemci.delete(kayit).is_success
    assert istemci.post(yol, json=istek).status_code == 404
    assert istemci.post("/api/kayit/qso", json={**QSO, "cagri": "TA4ABC"}).json()["id"] == kimlik
    assert istemci.post(yol, json=istek).status_code == 409


def test_profil_eski_ayarlar_role_ve_qso_ile_acilir(tmp_path):
    (tmp_path / "ayarlar.json").write_text(json.dumps({"cagri": OPERATOR, "sehir": "Iğdır", "tema": "klasik"}), encoding="utf-8")
    defter = Defter(tmp_path)
    kimlik = defter.ekle("qso", QSO)
    defter.ekle("role", {"ad": "Deneme", "dinle": 145.5})
    once = {t: defter.liste(t) for t in ("qso", "role")}
    profil = {"cagri": OPERATOR, "ad": "Çağrı Şen", "qr_url": "https://orbit.example"}
    yol = f"/api/qsl/{kimlik}"
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert c.get(yol).json()["profil"] == {}
        assert c.put("/api/ayar", json={"qsl_profil": profil}).is_success
        assert c.put("/api/ayar", json={"cagri": "TA3ABC"}).is_success
        assert c.get(yol).json()["profil"] == {}
        assert c.put("/api/ayar", json={"qsl_profil": profil}).status_code == 400
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert c.put("/api/ayar", json={"cagri": OPERATOR}).is_success
        assert c.get(yol).json()["profil"]["ad"] == profil["ad"]
        for tablo in once:
            assert c.get(f"/api/kayit/{tablo}").json() == once[tablo]
        a = c.get("/api/durum").json()["ayar"]
        assert (a["sehir"], a["tema"]) == ("Iğdır", "klasik")


@pytest.mark.parametrize("ek", [
    {"on": "../../orijinal.png"}, {"on_yol": "/tmp/orijinal.png"}, {"arka": _base64(b"not an image")},
    {"on": _base64(_gorsel(bicim="GIF"))}, {"on": _base64(_gorsel((400, 299)))},
    {"on": _base64(_gorsel((1700, 1500)))},
    {"on": _base64(_gorsel()), "arka": _base64(_gorsel((641, 400)))},
    {"profil": {"qr_url": "file:///etc/passwd"}}, {"profil": {"qr_url": "https://user:pass@orbit.example"}},
    {"profil": {"lokator": "ZZ91zz"}}, {"profil": {"ad": "a" * 121}}, {"dil": "fr"},
])
def test_gecersiz_istek_reddedilir(istemci, kart, ek):
    yol, istek = kart
    assert istemci.post(yol, json={**istek, **ek}).status_code == 400
    assert istemci.get(yol).json()["profil"] == {}


def test_istek_boyutu_ve_json_dogrulama(istemci, kart, monkeypatch):
    yol, _ = kart
    assert istemci.post(yol, content="{}", headers={"Content-Type": "text/plain"}).status_code == 415
    assert istemci.post(yol, content="{", headers={"Content-Type": "application/json"}).status_code == 400
    monkeypatch.setattr(qsl, "ISTEK_BAYT", 10)
    assert istemci.post(yol, content=iter([b"12345", b"67890", b"1"]),
                        headers={"Content-Type": "application/json"}).status_code == 413


def test_uzun_metin_sigdirilir_veya_dogrulama_hatasi(istemci, kart):
    yol, istek = kart
    profil = {"ad": "Ş" * 120, "qth": "Ü" * 120}
    assert istemci.post(yol, json={**istek, "profil": profil}).is_success
    kucuk = _base64(_gorsel((480, 300)))
    r = istemci.post(yol, json={**istek, "profil": profil, "on": kucuk})
    assert r.status_code == 400 and "sığmıyor" in r.json()["detail"]
