from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from threading import Event
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from istasyon import qsl_servis, sunucu
from istasyon.ayarlar import Ayarlar
from istasyon.baglanti import BASLIK
from istasyon.defter import Defter

BASLIKLAR = {BASLIK: "1", "Sec-Fetch-Site": "same-origin"}
ANAHTAR = "A123-B456-C789-D012"
KAYIT = {
    "cagri": "TA1ABC", "utc": "2026-04-12T14:12:45Z", "mhz": 435.1, "alis_mhz": 145.9, "mod": "FT4",
    "yayilim": "SAT", "uydu_adi": "JO-97", "grid": "KN91UA", "ad": "Özel ad",
    "yer": "Özel QTH", "notlar": "gizli not", "rst_g": "-08", "rst_a": "-09",
}
EQSL_BASLIK = "<!-- Reply form eQSL.cc ADIF Real-time Interface -->"


@pytest.fixture
def istemci(tmp_path):
    Ayarlar(tmp_path).guncelle({"cagri": "TA2ABC"})
    defter = Defter(tmp_path)
    defter.ekle("qso", KAYIT)
    # The ASGI data routes work without starting the background consumers.
    return TestClient(sunucu.olustur(tmp_path)), defter


def onizle(istemci, servis="qrz", kimlik=1, **alanlar):
    return istemci.post(f"/api/qsl-servis/onizleme/{kimlik}", json={"servis": servis, "cagri": "TA2ABC", **alanlar})


def gonder(istemci, onizleme, **alanlar):
    return istemci.post("/api/qsl-servis/gonder", headers=BASLIKLAR,
                        json={"belirtec": onizleme["belirtec"], "onay": True, **alanlar})


@pytest.mark.parametrize("servis", qsl_servis.SERVISLER)
def test_onizleme_yalniz_servis_alanlarini_icerir(istemci, servis, monkeypatch):
    client, _ = istemci
    with monkeypatch.context() as m:
        m.setattr(qsl_servis, "_http_gonder", lambda *_: pytest.fail("Preview made a network call"))
        m.setattr(qsl_servis, "_lotw_gonder", lambda *_: pytest.fail("Preview launched TQSL"))
        r = onizle(client, servis, cagri="ta3xyz/p", eqsl_qth="Home QTH")
    assert r.status_code == 200
    metin = r.json()["adif"]
    assert all(a in metin for a in ("<CALL:6>TA1ABC", "<QSO_DATE:8>20260412", "<TIME_ON:6>141245",
                                  "<STATION_CALLSIGN:8>TA3XYZ/P", "<BAND:4>70cm", "<FREQ:5>435.1",
                                  "<FREQ_RX:5>145.9", "<MODE:4>MFSK<SUBMODE:3>FT4", "<PROP_MODE:3>SAT",
                                  "<SAT_NAME:5>JO-97", "<EOR>"))
    assert not any(a in metin for a in ("COMMENT", "<NAME", "<QTH", "GRIDSQUARE", "QSL_SENT", "QSL_RCVD"))
    assert not {"grid", "ad", "yer", "notlar"} & r.json()["qso"].keys()
    assert ("<EOH>" in metin) == (servis != "qrz")
    assert ("<APP_EQSL_QTH_NICKNAME:8>Home QTH" in metin) == (servis == "eqsl")


@pytest.mark.parametrize(("servis", "degisiklik", "neden"), [
    ("qrz", {"mhz": None}, "TX frekansı"),
    ("eqsl", {"uydu_adi": ""}, "uydu adı"),
    ("lotw", {"ortam": "internet", "yayilim": "ECH", "uydu_adi": ""}, "RF görüşmesi"),
    ("eqsl", {"uydu_adi": "UNSUPPORTED-LONG-NAME"}, "sınırı"),
])
def test_eksik_ya_da_uyumsuz_gorusme(istemci, servis, degisiklik, neden):
    client, defter = istemci
    kimlik = defter.ekle("qso", {**KAYIT, **degisiklik})
    r = onizle(client, servis, kimlik)
    assert r.status_code == 400 and neden in r.json()["detail"]


def test_onay_tek_kullanimlik_ve_defter_durumlari_sabit(istemci, monkeypatch, tmp_path):
    client, defter = istemci
    once = defter.qsl_durumu_al(1)
    konusmalar = []
    monkeypatch.setattr(qsl_servis, "_http_gonder", lambda *a: konusmalar.append(a) or "kabul")
    taslak = onizle(client).json()
    assert gonder(client, taslak, onay=False, parola=ANAHTAR).status_code == 400
    assert gonder(client, taslak, parola="x").status_code == 400
    assert gonder(client, taslak, parola="A123B456C789D012").json() == {"sonuc": "kabul"}
    assert konusmalar == [("qrz", taslak["adif"], "TA2ABC", ANAHTAR)]
    assert gonder(client, taslak, parola=ANAHTAR).status_code == 409
    assert defter.qsl_durumu_al(1) == once
    assert len(defter.liste("qso")) == 1
    assert all(ANAHTAR.encode() not in p.read_bytes() for p in tmp_path.iterdir() if p.is_file())


@pytest.mark.parametrize("islem", ["duzenle", "sil", "zaman_asimi"])
def test_eski_onizleme_gonderilmez(istemci, monkeypatch, islem):
    client, defter = istemci
    monkeypatch.setattr(qsl_servis, "monotonic", lambda: 42)
    monkeypatch.setattr(qsl_servis, "_http_gonder", lambda *_: pytest.fail("Stale preview went out"))
    taslak = onizle(client, "eqsl").json()
    if islem == "duzenle":
        defter.degistir("qso", 1, {**KAYIT, "mhz": 435.2})
    elif islem == "sil":
        defter.sil("qso", 1)
    else:
        monkeypatch.setattr(qsl_servis, "monotonic", lambda: 642)
    assert gonder(client, taslak, parola="test & parola").status_code == 409


def test_gonderim_sadece_ayni_kaynak_json_ve_onay_ile(istemci, monkeypatch):
    client, _ = istemci
    monkeypatch.setattr(qsl_servis, "_http_gonder", lambda *_: pytest.fail("Unapproved submission"))
    taslak = onizle(client, "eqsl").json()
    veri = {"belirtec": taslak["belirtec"], "onay": True, "parola": "sentinel-pass"}
    assert client.post("/api/qsl-servis/gonder", json=veri).status_code == 403
    assert client.post("/api/qsl-servis/gonder", headers={**BASLIKLAR, "Sec-Fetch-Site": "cross-site"}, json=veri).status_code == 403
    assert client.post("/api/qsl-servis/gonder", headers=BASLIKLAR, data=veri).status_code == 415
    r = client.post("/api/qsl-servis/gonder", headers={**BASLIKLAR, "Content-Type": "application/json"},
                    content=b'{"parola":"sentinel-pass",')
    assert r.status_code == 400 and "sentinel-pass" not in r.text
    assert gonder(client, taslak, onay="true", parola="sentinel-pass").status_code == 400
    assert gonder(client, taslak, parola="a" * 4096).status_code == 413


def test_gonderimler_eszamanli_calistirilmaz(istemci, monkeypatch):
    client, _ = istemci
    ilk, ikinci = onizle(client).json(), onizle(client, "eqsl").json()
    basladi, devam = Event(), Event()

    def tasima(servis, *_):
        if servis == "qrz":
            basladi.set()
            assert devam.wait(5)
        return "kabul"

    monkeypatch.setattr(qsl_servis, "_http_gonder", tasima)
    with ThreadPoolExecutor() as havuz:
        istek = havuz.submit(gonder, client, ilk, parola=ANAHTAR)
        try:
            assert basladi.wait(5)
            assert gonder(client, ikinci, parola="test").status_code == 409
            assert gonder(client, ilk, parola=ANAHTAR).status_code == 409
        finally:
            devam.set()
        assert istek.result(timeout=5).json()["sonuc"] == "kabul"
    assert gonder(client, ikinci, parola="test").json()["sonuc"] == "kabul"


def test_cevrimdisi_lotw_onizleme_var_gonderim_yok(tmp_path, monkeypatch):
    Defter(tmp_path).ekle("qso", KAYIT)
    client = TestClient(sunucu.olustur(tmp_path, cevrimici=False))
    monkeypatch.setattr(qsl_servis, "_lotw_gonder", lambda *_: pytest.fail("Offline mode started TQSL"))
    assert client.get("/api/qsl-servis").json()["cevrimici"] is False
    taslak = onizle(client, "lotw").json()
    assert "<STATION_CALLSIGN:6>TA2ABC" in taslak["adif"]
    assert gonder(client, taslak, konum="Home").status_code == 403


def test_lotw_ayrik_konum_ve_servis_yolu(istemci, monkeypatch):
    client, _ = istemci
    taslak = onizle(client, "lotw").json()
    calls = []
    monkeypatch.setattr(qsl_servis, "_lotw_gonder", lambda *a: calls.append(a) or "kabul")
    monkeypatch.setattr(qsl_servis, "_tqsl_yolu", lambda: None)
    assert gonder(client, taslak, konum="My home station").status_code == 409
    monkeypatch.setattr(qsl_servis, "_tqsl_yolu", lambda: "trusted-tqsl")
    assert gonder(client, taslak, konum="-u").status_code == 400
    assert gonder(client, taslak, konum="My home station").json()["sonuc"] == "kabul"
    assert calls == [(taslak["adif"], "My home station", "trusted-tqsl")]


def http_ile_yakala(monkeypatch, handler):
    client_class = httpx.Client

    def client(**kwargs):
        assert kwargs["trust_env"] is kwargs["follow_redirects"] is False
        return client_class(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(qsl_servis.httpx, "Client", client)


def test_qrz_post_tek_kayit_guncelleme_yapmaz(monkeypatch):
    kayit = "<CALL:6>TA1ABC<EOR>"

    def handler(istek):
        assert str(istek.url) == qsl_servis.QRZ_URL
        assert istek.method == "POST"
        assert istek.headers["User-Agent"].startswith("OrbitShelter/")
        assert parse_qs(istek.content.decode("ascii")) == {"ACTION": ["INSERT"], "KEY": [ANAHTAR], "ADIF": [kayit]}
        return httpx.Response(200, text="RESULT=OK&LOGID=123&COUNT=1")

    http_ile_yakala(monkeypatch, handler)
    assert qsl_servis._http_gonder("qrz", kayit, "TA2ABC", ANAHTAR) == "kabul"


def test_eqsl_parola_ve_adif_ayri_multipart_alanlar(monkeypatch):
    kayit = "<ADIF_VER:5>3.1.4<EOH>\n<CALL:6>TA1ABC<EOR>\n"
    parola = "test & x=y"

    def handler(istek):
        assert str(istek.url) == qsl_servis.EQSL_URL
        assert istek.method == "POST"
        assert istek.headers["Content-Type"].startswith("multipart/form-data;")
        assert b'name="EQSL_USER"\r\n\r\nTA2ABC\r\n' in istek.content
        assert b'name="EQSL_PSWD"\r\n\r\n' + parola.encode() + b"\r\n" in istek.content
        assert b'name="Filename"; filename="orbitshelter.adi"' in istek.content
        return httpx.Response(200, text=f"{EQSL_BASLIK}<br>Result: 1 out of 1 records added<br>")

    http_ile_yakala(monkeypatch, handler)
    assert qsl_servis._http_gonder("eqsl", kayit, "TA2ABC", parola) == "kabul"


@pytest.mark.parametrize("hata", ["yonlendirme", "zaman_asimi", "buyuk_yanit"])
def test_http_hatada_tek_istek_ve_sonuc_belirsiz(monkeypatch, hata):
    istekler = []

    def handler(istek):
        istekler.append(istek.url.host)
        if hata == "yonlendirme":
            return httpx.Response(307, headers={"Location": "https://example.invalid/"})
        if hata == "zaman_asimi":
            raise httpx.ReadTimeout("synthetic timeout", request=istek)
        return httpx.Response(200, content=b"x" * 65537)

    http_ile_yakala(monkeypatch, handler)
    assert qsl_servis._http_gonder("qrz", "<EOR>", "TA2ABC", ANAHTAR) == "belirsiz"
    assert istekler == ["logbook.qrz.com"]


@pytest.mark.parametrize(("kod", "metin", "beklenen"), [
    (200, "RESULT=OK&COUNT=1", "kabul"),
    (200, "RESULT=OK&COUNT=0", "belirsiz"),
    (401, "RESULT=AUTH&REASON=invalid+api+key", "yetki"),
    (200, "RESULT=FAIL&REASON=duplicate+qso", "yinelenen"),
    (200, "RESULT=FAIL&REASON=invalid+band", "reddedildi"),
    (503, "RESULT=OK&COUNT=1", "belirsiz"),
])
def test_qrz_sonuc_kodlari(kod, metin, beklenen):
    assert qsl_servis._qrz_yaniti(kod, metin) == beklenen


@pytest.mark.parametrize(("metin", "beklenen"), [
    ("Result: 1 out of 1 records added<br>", "kabul"),
    ("Warning: Y=2026 M=04 D=12 Bad record: Duplicate<br>Result: 0 out of 1 records added<br>", "yinelenen"),
    ("Warning: Bad Callsign<br>Result: 0 out of 1 records added", "reddedildi"),
    ("Error: No match on eQSL_User/eQSL_Pswd", "hesap"),
    ("Error: File not saved", "reddedildi"),
    ("Result: 1 out of 2 records added", "belirsiz"),
])
def test_eqsl_sonuc_kodlari(metin, beklenen):
    assert qsl_servis._eqsl_yaniti(200, EQSL_BASLIK + "<br>" + metin) == beklenen
    assert qsl_servis._eqsl_yaniti(200, metin) == "belirsiz"


@pytest.mark.parametrize(("kod", "son_kod", "beklenen"), [
    (0, 0, "kabul"), (0, None, "belirsiz"), (1, 1, "iptal"), (2, 2, "reddedildi"),
    (8, 8, "atlandi"), (11, 11, "belirsiz"), (14, 14, "yinelenen"), (4, 4, "tqsl_hata"),
])
def test_tqsl_argumanlari_gecici_dosya_ve_sonuc(monkeypatch, kod, son_kod, beklenen):
    yollar = []

    def run(args, **kwargs):
        yol = Path(args[-1])
        yollar.append(yol)
        assert args[:-1] == ["tqsl-test", "-x", "-d", "-a", "compliant", "-f", "report", "-l", "My Station", "-u"]
        assert yol.parent == Path(kwargs["cwd"])
        assert yol.read_bytes() == b"<EOH>\n<EOR>\n"
        stderr = f"00:00:00 PM: Final Status: TQSL result ({son_kod})\n".encode() if son_kod is not None else b""
        return CompletedProcess(args, kod, stderr=stderr)

    monkeypatch.setattr(qsl_servis.subprocess, "run", run)
    assert qsl_servis._lotw_gonder("<EOH>\n<EOR>\n", "My Station", "tqsl-test") == beklenen
    assert len(yollar) == 1 and not yollar[0].parent.exists()


def test_tqsl_zaman_asimi_dosyayi_temizler(monkeypatch):
    yollar = []

    def run(args, **kwargs):
        yollar.append(Path(args[-1]))
        raise TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(qsl_servis.subprocess, "run", run)
    assert qsl_servis._lotw_gonder("<EOR>", "My Station", "tqsl-test") == "belirsiz"
    assert not yollar[0].parent.exists()
