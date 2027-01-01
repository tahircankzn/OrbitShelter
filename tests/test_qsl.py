import json
import os
import sqlite3
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from pypdf import PdfReader
from qrcode import QRCode

from istasyon import qsl, qsl_sablon, qsl_sakla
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
    qsl_once = istemci.get(yol + "/durum").json()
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
    assert istemci.get(yol + "/durum").json() == qsl_once
    assert istemci.get(yol).json()["profil"] == {}
    with sqlite3.connect(tmp_path / "defter.db") as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall() == [
            ("qsl_details",), ("qso",), ("role",)]


@pytest.mark.parametrize(("ekler", "beklenen"), [
    ({"ortam": "internet", "yayilim": "ECH", "mhz": None, "grid": "KN91UA"}, ("EchoLink", "KN91UA")),
    ({"ortam": "rf", "yayilim": "SAT", "uydu_adi": "ISS", "mhz": None, "alis_mhz": 145.8, "mod": "FT4"},
     ("ISS", "RX 145.8 MHz", "FT4")),
])
def test_qsl_karti_bilinmeyen_frekans_olmadan_uretilir(istemci, ekler, beklenen):
    kimlik = istemci.post("/api/kayit/qso", json={**QSO, **ekler}).json()["id"]
    yol = f"/api/qsl/{kimlik}"
    kaynak = istemci.get(yol).json()
    metinler = qsl_sablon._alan_metinleri(kaynak["qso"], OPERATOR, {}, "en")
    teknik = metinler["arka_utc"] + metinler["arka_qth"]
    assert all(m in teknik for m in beklenen)
    assert "None" not in teknik and "TX " not in teknik
    assert ("MHz" in teknik) == (ekler.get("alis_mhz") is not None)
    sonuc = istemci.post(yol, json={"kayit": kaynak["kayit"], "onayli_cagri": OPERATOR, "dil": "en"})
    _ciktilar(sonuc, qsl_sablon.BOYUT)
    assert istemci.get(yol + "/durum").json()["giden"] == "bekliyor"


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


def test_sablon_yeniden_acilir_ve_onizleme_png_pdf_eslesir(istemci, kart, tmp_path):
    yol, istek = kart
    bilgi = istemci.get("/api/qsl/sablon").json()
    assert bilgi["sablon"] is None and bilgi["surum"] is None
    v = bilgi["varsayilan"]
    on = {**v["alanlar"]["on_cagri"], "x": .25, "y": .29, "genislik": .63,
          "punto": .12, "renk": "#ff00ff", "hiza": "sag"}
    qr = {**v["qr"], "x": .66, "y": .55, "genislik": .25, "yukseklik": .30}
    yerlesim = {"alanlar": {"on_cagri": on}, "qr": qr}
    yer = tmp_path / "orijinal.png"
    kaynak = _gorsel((1000, 640), "#30373d")
    yer.write_bytes(kaynak)
    url = "https://orbit.example"
    istek |= {"yerlesim": yerlesim, "on": _base64(kaynak), "profil": {"qr_url": url}}
    onizleme = {yuz: istemci.post(yol, json={**istek, "onizleme_yuzu": yuz}).json() for yuz in ("on", "arka")}
    assert not (tmp_path / "qsl-sablon.json").exists()
    cevap = istemci.put(f"{yol}/sablon", json={**istek, "sablon_surum": None})
    assert cevap.status_code == 200, cevap.text
    assert yer.read_bytes() == kaynak

    with TestClient(olustur(tmp_path, cevrimici=False)) as yeniden:
        sablon = yeniden.get("/api/qsl/sablon").json()
        assert sablon["surum"] == cevap.json()["surum"]
        assert sablon["sablon"] == {"yerlesim": yerlesim, "on": _base64(kaynak), "arka": ""}
        dosyalar = yeniden.post(yol, json={**istek, **sablon["sablon"]})
    a, b = _ciktilar(dosyalar, (1000, 640))
    for yuz, veri in onizleme.items():
        assert veri == {yuz: dosyalar.json()[yuz]}
    # Sağ hizalanan metin seçtiğimiz renk ve kutudadır. Kutu dışındaki artwork olduğu gibi kalır.
    mor = [(x, y) for y in range(640) for x in range(1000) if a.getpixel((x, y)) == (255, 0, 255)]
    assert mor and 250 <= min(x for x, _ in mor) < 870 < max(x for x, _ in mor) <= 880
    assert all(round(.29 * 640) <= y <= round(.49 * 640) for _, y in mor)
    assert a.getpixel((0, 0)) == (48, 55, 61)

    # Taşınan QR'ın kare modüllerini ve dört modüllük beyaz çerçeveyi denetle.
    kod = QRCode(border=4, box_size=1)
    kod.add_data(url)
    matris = kod.get_matrix()
    x1, y1, x2, y2 = (660, 352, 910, 544)
    hucre = min(x2 - x1, y2 - y1) // len(matris)
    x1, y1 = x2 - hucre * len(matris), y2 - hucre * len(matris)
    for y, satir in enumerate(matris):
        for x, dolu in enumerate(satir):
            assert b.getpixel((x1 + x * hucre, y1 + y * hucre)) == ((0,) * 3 if dolu else (255,) * 3)


def test_sablon_gorunurluk(istemci, kart):
    yol, istek = kart
    v = istemci.get("/api/qsl/sablon").json()["varsayilan"]
    istek |= {"profil": {"qr_url": "https://orbit.example"}, "yerlesim": {
        "alanlar": {"on_cagri": {**v["alanlar"]["on_cagri"], "gorunur": False}}, "qr": {**v["qr"], "gorunur": False},
    }}
    a, b = _ciktilar(istemci.post(yol, json=istek), qsl_sablon.BOYUT)
    assert a.crop((120, 510, 1380, 700)).getcolors() == [(1260 * 190, (19, 36, 46))]
    assert b.crop((915, 430, 1380, 850)).getcolors() == [(465 * 420, (19, 36, 46))]


def test_gecersiz_duzen_ve_gorsel_kaydi_bozmaz(istemci, kart, tmp_path):
    yol, istek = kart
    v = istemci.get("/api/qsl/sablon").json()["varsayilan"]
    kaydet = f"{yol}/sablon"
    istek |= {"yerlesim": {}, "sablon_surum": None}
    r = istemci.put(kaydet, json=istek)
    assert r.status_code == 200, r.text
    yol = tmp_path / "qsl-sablon.json"
    once = yol.read_bytes()
    istek["sablon_surum"] = r.json()["surum"]
    on = v["alanlar"]["on_cagri"]
    for deger in ({"x": -.01}, {"x": .5}, {"yukseklik": .01}, {"punto": .99},
                  {"x": float("nan")}, {"genislik": float("inf")}, {"x": True}, {"renk": "red"}, {"hiza": "justify"}):
        r = istemci.put(kaydet, content=json.dumps({**istek, "yerlesim": {"alanlar": {"on_cagri": {**on, **deger}}}}),
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 400 and "QSL şablon alanları" in r.json()["detail"]
    cakisan = {"qr": {**v["qr"], "x": .08, "y": .31}}
    r = istemci.put(kaydet, json={**istek, "yerlesim": cakisan})
    assert r.status_code == 400 and "çakışıyor" in r.json()["detail"]
    kucuk_qr = {**v["qr"], "genislik": .02, "yukseklik": .02}
    r = istemci.put(kaydet, json={**istek, "yerlesim": {"qr": kucuk_qr}, "profil": {"qr_url": "https://orbit.example"}})
    assert r.status_code == 400 and "QR adresi karta sığmıyor" in r.json()["detail"]
    for ek in ({"on": "../../ayarlar.json"}, {"on_yol": str(yol)}, {"on": _base64(_gorsel((1700, 1500)))},
               {"on": _base64(_gorsel()), "arka": _base64(_gorsel((641, 400)))},
               {"yerlesim": {"alanlar": {"elle_yazilan": on}}}, {"on": _base64(b"bozuk PNG")}):
        assert istemci.put(kaydet, json={**istek, **ek}).status_code == 400
    assert yol.read_bytes() == once


@pytest.mark.parametrize("dosya", ["qsl-sablon.json", "qsl-sablon.lock"])
def test_sablon_sembolik_baglantiyi_izlemez(istemci, kart, tmp_path, dosya):
    hedef = tmp_path / "baska-dosya.txt"
    hedef.write_bytes(b"koru")
    bag = tmp_path / dosya
    try:
        bag.symlink_to(hedef)
    except OSError:
        pytest.skip("sembolik bağlantı oluşturma izni yok")
    yol, istek = kart
    assert istemci.put(f"{yol}/sablon", json={**istek, "yerlesim": {}, "sablon_surum": None}).status_code == 400
    assert bag.is_symlink() and hedef.read_bytes() == b"koru"


def test_sablon_yabanci_dosya_ve_sabit_baglantiyi_korur(istemci, kart, tmp_path):
    yol, istek = kart
    hedef = tmp_path / "yabanci.json"
    hedef.write_bytes(b'{"other": 123}')
    sablon = tmp_path / "qsl-sablon.json"
    sablon.write_bytes(hedef.read_bytes())
    d = {**istek, "yerlesim": {}, "sablon_surum": None}
    assert istemci.get("/api/qsl/sablon").status_code == 400
    assert istemci.put(f"{yol}/sablon", json=d).status_code == 400
    assert sablon.read_bytes() == hedef.read_bytes() == b'{"other": 123}'
    sablon.unlink()
    os.link(hedef, sablon)
    assert istemci.put(f"{yol}/sablon", json=d).status_code == 400
    assert os.path.samefile(sablon, hedef) and hedef.read_bytes() == b'{"other": 123}'


def test_eszamanli_sablon_kaydi_bir_taslagi_kabul_eder(istemci, kart, tmp_path):
    yol, istek = kart
    istek |= {"yerlesim": {}, "sablon_surum": None}
    with TestClient(olustur(tmp_path, cevrimici=False)) as diger, ThreadPoolExecutor(max_workers=2) as isler:
        a = isler.submit(istemci.put, f"{yol}/sablon", json=istek)
        b = isler.submit(diger.put, f"{yol}/sablon", json={**istek, "on": _base64(_gorsel())})
        cevaplar = [a.result(), b.result()]
    assert sorted(r.status_code for r in cevaplar) == [200, 409]
    kazanilan = next(r.json()["surum"] for r in cevaplar if r.is_success)
    assert istemci.get("/api/qsl/sablon").json()["surum"] == kazanilan


def test_yarida_kalan_sablon_yazimi_eski_dosyayi_korur(istemci, kart, tmp_path, monkeypatch):
    yol, istek = kart
    hedef = f"{yol}/sablon"
    yanit = istemci.put(hedef, json={**istek, "yerlesim": {}, "sablon_surum": None})
    assert yanit.is_success
    surum = yanit.json()["surum"]
    dosya = tmp_path / "qsl-sablon.json"
    once = dosya.read_bytes()

    def yazma_hatasi(gecici, asil):
        raise OSError("sentetik yazma hatası")

    monkeypatch.setattr(qsl_sakla.os, "replace", yazma_hatasi)
    assert istemci.put(hedef, json={**istek, "yerlesim": {}, "sablon_surum": surum}).status_code == 400
    assert dosya.read_bytes() == once and not list(tmp_path.glob(".qsl-*"))


SABLON_AKTAR = "/api/qsl/sablon"


def test_sablon_dosyasi_duzeni_ve_gorselleri_baska_deftere_tasir(istemci, kart, tmp_path):
    yol, istek = kart
    v = istemci.get(SABLON_AKTAR).json()["varsayilan"]
    istek |= {"profil": {"ad": "Yalnız yerel profil", "qr_url": "https://orbit.example/yerel-adres"}}
    sablon = {
        "yerlesim": {
            "alanlar": {
                "on_cagri": {**v["alanlar"]["on_cagri"], "x": .11, "renk": "#ff8800", "hiza": "orta"},
                "arka_cagrilar": {**v["alanlar"]["arka_cagrilar"], "gorunur": False},
            },
            "qr": {**v["qr"], "x": .63, "y": .50},
        },
        "on": _base64(_gorsel(renk="navy")),
        "arka": _base64(_gorsel(renk="orange", bicim="JPEG")),
    }
    beklenen = istemci.post(yol, json={**istek, **sablon})
    assert beklenen.is_success, beklenen.text[:160]
    qso_once = istemci.get("/api/kayit/qso").json()
    qsl_once = istemci.get(yol + "/durum").json()
    aktarilan = istemci.post(SABLON_AKTAR + "/disa-aktar", json=sablon)
    assert aktarilan.is_success
    assert aktarilan.headers["Cache-Control"] == "no-store"
    assert aktarilan.json() == {"bicim": "orbit-qsl-template-1", "sablon": sablon}
    for ozel in (OPERATOR, QSO["cagri"], istek["profil"]["qr_url"]):
        assert ozel not in aktarilan.text
    assert not (tmp_path / "qsl-sablon.json").exists()
    assert istemci.get("/api/kayit/qso").json() == qso_once
    assert istemci.get(yol + "/durum").json() == qsl_once

    hedef = tmp_path / "hedef"
    with TestClient(olustur(hedef, cevrimici=False)) as diger:
        # İçe aktarma dosyadan okunur; profil veya görüşme olmadan da doğrulanabilir.
        taslak = diger.post(SABLON_AKTAR + "/ice-aktar", content=aktarilan.content,
                            headers={"Content-Type": "application/json"})
        assert taslak.is_success and taslak.json() == sablon
        assert taslak.headers["Cache-Control"] == "no-store"
        assert not (hedef / "qsl-sablon.json").exists()
        assert diger.put("/api/ayar", json={"cagri": OPERATOR}).is_success
        kimlik = diger.post("/api/kayit/qso", json=QSO).json()["id"]
        hedef_yol = f"/api/qsl/{kimlik}"
        istek["kayit"] = diger.get(hedef_yol).json()["kayit"]
        assert diger.put(hedef_yol + "/sablon", json={**istek, **taslak.json(), "sablon_surum": None}).is_success
        kayit = diger.get(SABLON_AKTAR).json()["sablon"]
        assert kayit == sablon
        gercek = diger.post(hedef_yol, json={**istek, **kayit})
        assert gercek.is_success
        assert {k: gercek.json()[k] for k in ("on", "arka")} == {k: beklenen.json()[k] for k in ("on", "arka")}


def test_sablon_ice_aktarma_kayitli_sablonu_kendiliginden_degistirmez(istemci, kart, tmp_path):
    yol, istek = kart
    yaz = yol + "/sablon"
    onceki = istemci.put(yaz, json={**istek, "yerlesim": {}, "sablon_surum": None}).json()["surum"]
    once = (tmp_path / "qsl-sablon.json").read_bytes()
    veri = {"yerlesim": {}, "arka": _base64(_gorsel(renk="blue"))}
    dosya = istemci.post(SABLON_AKTAR + "/disa-aktar", json=veri).json()
    taslak = istemci.post(SABLON_AKTAR + "/ice-aktar", json=dosya).json()
    assert taslak["arka"] == veri["arka"]
    assert (tmp_path / "qsl-sablon.json").read_bytes() == once
    assert istemci.get(SABLON_AKTAR).json()["surum"] == onceki

    # Taslak açıkken başka bir pencerenin kaydettiği şablon korunur.
    yeni = istemci.put(yaz, json={**istek, "yerlesim": {}, "sablon_surum": onceki}).json()["surum"]
    assert istemci.put(yaz, json={**istek, **taslak, "sablon_surum": onceki}).status_code == 409
    assert istemci.get(SABLON_AKTAR).json()["surum"] == yeni


@pytest.mark.parametrize("bozukluk", [
    "surum", "ayristirma", "yerel_kayit", "profil", "yol_alani", "base64", "gorsel_bicimi", "piksel",
    "eslesmeyen_boyut", "qr_cakismasi", "bilinmeyen_alan",
])
def test_gecersiz_sablon_dosyasi_reddedilir(istemci, tmp_path, bozukluk):
    v = istemci.get(SABLON_AKTAR).json()["varsayilan"]
    sablon = {"yerlesim": {}}
    dosya = {"bicim": "orbit-qsl-template-1", "sablon": sablon}
    if bozukluk == "surum":
        dosya["bicim"] = "orbit-qsl-template-2"
    elif bozukluk == "yerel_kayit":
        dosya.update(bicim="orbit-qsl-1", surum="0" * 32)
    elif bozukluk == "profil":
        dosya["profil"] = {"ad": "Özel"}
    elif bozukluk == "yol_alani":
        sablon["on_yol"] = str(tmp_path / "private.png")
    elif bozukluk == "base64":
        sablon["on"] = "data:image/png;base64,%%%/"
    elif bozukluk == "gorsel_bicimi":
        sablon["on"] = _base64(_gorsel(bicim="GIF"))
    elif bozukluk == "piksel":
        sablon["on"] = _base64(_gorsel((1700, 1500)))
    elif bozukluk == "eslesmeyen_boyut":
        sablon.update(on=_base64(_gorsel()), arka=_base64(_gorsel((641, 400))))
    elif bozukluk == "qr_cakismasi":
        sablon["yerlesim"] = {"qr": {**v["qr"], "x": .10, "y": .30}}
    elif bozukluk == "bilinmeyen_alan":
        sablon["yerlesim"] = {"alanlar": {"bilinmeyen": v["alanlar"]["on_cagri"]}}
    govde = b'{"sablon": ' if bozukluk == "ayristirma" else json.dumps(dosya).encode()
    r = istemci.post(SABLON_AKTAR + "/ice-aktar", content=govde, headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)
    assert not (tmp_path / "qsl-sablon.json").exists()


@pytest.mark.parametrize("yol", ["ice-aktar", "disa-aktar"])
def test_sablon_dosyasi_istek_siniri_ve_json_turu(istemci, monkeypatch, yol):
    hedef = f"{SABLON_AKTAR}/{yol}"
    monkeypatch.setattr(qsl, "ISTEK_BAYT", 16)
    assert istemci.post(hedef, content=b"{}", headers={"Content-Type": "text/plain"}).status_code == 415
    r = istemci.post(hedef, content=iter([b" " * 10, b" " * 7]), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["detail"] == "QSL şablon dosyası çok büyük"


def test_gecersiz_taslak_disa_aktarilmaz(istemci):
    r = istemci.post(SABLON_AKTAR + "/disa-aktar", json={"yerlesim": {}, "on": _base64(b"bozuk PNG")})
    assert r.status_code == 400 and "PNG veya JPEG" in r.json()["detail"]
