import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from struct import pack
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from istasyon import wsjtx
from istasyon.ayarlar import Ayarlar
from istasyon.defter import adif
from istasyon.sunucu import olustur

ADRES = "127.0.0.1"
YOL = "/api/wsjtx"
ADI_ALANLARI = {
    "CALL": "TA1ABC", "QSO_DATE": "20261231", "TIME_ON": "091501", "FREQ": "14.074000",
    "MODE": "FT8", "GRIDSQUARE": "KN91UA", "RST_SENT": "-07", "RST_RCVD": "-11",
}


@pytest.fixture
def istemci(tmp_path):
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        yield c


def _port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soket:
        soket.bind((ADRES, 0))
        return soket.getsockname()[1]


def _adi(**degisiklik):
    alanlar = {**ADI_ALANLARI, **degisiklik}
    d = "".join(f"<{k}:{len(v)}>{v}" for k, v in alanlar.items() if v is not None)
    return "\n<adif_ver:5>3.1.0\n<programid:6>WSJT-X\n<EOH>\n" + d + " <EOR>"


def _paket(adi=None, *, tur=12, sema=2, istemci_adi=b"WSJT-X"):
    metin = _adi() if adi is None else adi
    veri = metin.encode("utf-8") if isinstance(metin, str) else metin
    return (pack(">4I", 0xADBCCBDA, sema, tur, len(istemci_adi)) + istemci_adi
            + pack(">I", len(veri)) + veri)


def _durum(c):
    r = c.get(YOL)
    assert r.is_success and r.headers["Cache-Control"] == "no-store"
    return r.json()


def _etkinlestir(c, port=None):
    port = _port() if port is None else port
    r = c.put("/api/ayar", json={"wsjtx": {"etkin": True, "port": port}})
    assert r.is_success, r.text
    assert _durum(c)["dinliyor"], _durum(c)
    return port


def _gonder(port, *paketler):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soket:
        for paket in paketler:
            soket.sendto(paket, (ADRES, port))


def _bekle(c, kosul):
    son = monotonic() + 4
    while monotonic() < son:
        d = _durum(c)
        if kosul(d):
            return d
        sleep(0.02)
    pytest.fail(f"Beklenen WSJT-X durumu oluşmadı: {_durum(c)}")


def _taslak(c, port, **degisiklik):
    _gonder(port, _paket(_adi(**degisiklik)))
    kayit, = _bekle(c, lambda d: len(d["kayitlar"]) == 1)["kayitlar"]
    return f"{YOL}/kayitlar/{kayit['id']}"


@pytest.mark.parametrize("sema", (2, 3))
def test_logged_adif_qt_semasi_ve_ft4(sema):
    istemci, satir = wsjtx.paket_oku(_paket(
        _adi(MODE="MFSK", SUBMODE="FT4", FREQ=None, FREQ_RX="437.8", SAT_NAME="ISS", PROP_MODE="SAT"), sema=sema))
    assert istemci == "WSJT-X"
    assert satir.qso["cagri"] == "TA1ABC" and satir.qso["utc"] == "2026-12-31T09:15:01Z"
    assert satir.qso["mod"] == "FT4" and satir.qso["grid"] == "KN91UA"
    assert satir.qso["mhz"] is None and satir.qso["alis_mhz"] == 437.8 and satir.qso["uydu_adi"] == "ISS"


def test_qt_uzunlugu_unicode_not_ve_sonraki_alani_korur():
    adi = _adi().replace(" <EOR>", " <COMMENT:8>Iğdır 🛰 <NAME:3>Ada <EOR>")
    _, satir = wsjtx.paket_oku(_paket(adi))
    assert satir.qso["notlar"] == "Iğdır 🛰" and satir.qso["ad"] == "Ada"


@pytest.mark.parametrize(("mod", "alt", "beklenen"), [
    ("JT4", None, "JT4"), ("JT9", None, "JT9"), ("JT65", None, "JT65"), ("MSK144", None, "MSK144"),
    ("MFSK", "FST4", "FST4"), ("MFSK", "Q65", "Q65"),
])
def test_wsjtx_gorusme_modlari_adif_ile_eslenir(mod, alt, beklenen):
    _, satir = wsjtx.paket_oku(_paket(_adi(MODE=mod, SUBMODE=alt)))
    assert satir.qso["mod"] == beklenen
    cikti = adif([satir.qso])
    assert f"<MODE:{len(mod)}>{mod}" in cikti
    if alt:
        assert f"<SUBMODE:{len(alt)}>{alt}" in cikti


@pytest.mark.parametrize("paket", [
    b"", _paket(tur=0), _paket(tur=1), _paket(tur=2), _paket(tur=5), _paket(tur=10), _paket(sema=1), _paket(sema=4),
    _paket()[:-1], _paket() + b"a", b"XXXX" + _paket()[4:], _paket(istemci_adi=b"\xff"),
    _paket(istemci_adi=b"WSJT-X\x00"), _paket(istemci_adi=b"x" * 257), _paket(istemci_adi=b""),
    _paket(b"\xff"), _paket(_adi() + _adi(CALL="TA2ABC")), _paket(b"x" * wsjtx.PAKET_SINIRI),
    _paket()[:12] + b"\xff\xff\xff\xff" + _paket()[16:],
])
def test_diger_mesajlar_ve_bozuk_datagramlar_yok_sayilir(paket):
    assert wsjtx.paket_oku(paket) is None


def test_varsayilan_kapali_ve_ayar_yalniz_acikca_etkinlesir(istemci):
    d = _durum(istemci)
    assert d["etkin"] is False and d["dinliyor"] is False
    assert d["port"] == 2237 and d["adres"] == ADRES and d["kayitlar"] == []
    for veri in (None, {"etkin": "true"}, {"port": 0}, {"port": 1.2}, {"port": True}, {"adres": "0.0.0.0"}):
        assert istemci.put("/api/ayar", json={"wsjtx": veri}).status_code == 400
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soket:
        soket.bind((ADRES, 0))
        port = soket.getsockname()[1]
        assert istemci.put("/api/ayar", json={"wsjtx": {"etkin": False, "port": port}}).is_success
        assert not _durum(istemci)["hata"]
    _etkinlestir(istemci, port)


def test_pasif_loopback_yalniz_onaylanan_gorusmeyi_bir_kez_yazar(istemci):
    port = _etkinlestir(istemci)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as gonderen:
        gonderen.bind((ADRES, 0))
        for tur in (0, 1, 2, 5, 10, 15):
            gonderen.sendto(_paket(_adi(CALL="TA9XYZ"), tur=tur), (ADRES, port))
        gonderen.sendto(_paket(), (ADRES, port))
        gonderen.sendto(_paket(sema=3, istemci_adi=b"WSJT-X - secondary"), (ADRES, port))
        kayit, = _bekle(istemci, lambda d: len(d["kayitlar"]) == 1)["kayitlar"]
        assert kayit["qso"]["cagri"] == "TA1ABC"
        gonderen.settimeout(0.2)
        with pytest.raises(socket.timeout):
            gonderen.recvfrom(1024)
    assert istemci.get("/api/kayit/qso").json() == []
    assert len(_durum(istemci)["kayitlar"]) == 1
    yol = f"{YOL}/kayitlar/{kayit['id']}"
    with ThreadPoolExecutor(max_workers=2) as havuz:
        r = list(havuz.map(lambda _: istemci.put(yol), range(2)))
    assert sorted(cevap.status_code for cevap in r) == [200, 404]
    qso, = istemci.get("/api/kayit/qso").json()
    assert (qso["cagri"], qso["mhz"], qso["grid"], qso["rst_g"], qso["rst_a"]) == (
        "TA1ABC", 14.074, "KN91UA", "-07", "-11",
    )
    assert istemci.get(f"/api/qsl/{qso['id']}/durum").json()["giden"] == "bekliyor"
    ikinci = _paket(_adi(CALL="TA2ABC"))
    _gonder(port, _paket(), ikinci)
    kalan, = _bekle(istemci, lambda d: any(k["qso"]["cagri"] == "TA2ABC" for k in d["kayitlar"]))["kayitlar"]
    assert kalan["qso"]["cagri"] == "TA2ABC"


def test_atla_yinelenen_olayi_ve_eksik_gorusmeyi_kaydettirmez(istemci):
    port = _etkinlestir(istemci)
    yol = _taslak(istemci, port)
    assert istemci.delete(yol).json() == {"sonuc": "atlandi"}
    _gonder(port, _paket(), _paket(_adi(CALL="TA2ABC", QSO_COMPLETE="N")))
    d = _bekle(istemci, lambda d: d["uyumsuz"] == 1)
    assert d["kayitlar"] == [] and "tamamlanmış" in d["son_neden"]
    assert istemci.get("/api/kayit/qso").json() == []


def test_mevcut_yinelenen_ve_cakisma_qso_ve_qsl_durumlarini_degistirmez(istemci):
    port = _etkinlestir(istemci)
    ad = {"cagri": "TA1ABC", "mod": "FT8", "utc": "2026-12-31T09:15:01Z", "mhz": 14.074, "grid": "KN91UA",
          "rst_g": "-07", "rst_a": "-11"}
    kimlik = istemci.post("/api/kayit/qso", json=ad).json()["id"]
    once = istemci.get(f"/api/qsl/{kimlik}/durum").json()
    ayni = _taslak(istemci, port)
    assert istemci.put(ayni).json() == {"sonuc": "yinelenen"}
    farkli = _taslak(istemci, port, FREQ="14.075000")
    assert istemci.put(farkli).status_code == 409
    assert len(_durum(istemci)["kayitlar"]) == 1
    kayit, = istemci.get("/api/kayit/qso").json()
    assert kayit["id"] == kimlik and kayit["mhz"] == 14.074
    assert istemci.get(f"/api/qsl/{kimlik}/durum").json() == once


def test_yazma_hatasinda_qso_ve_qsl_geri_alinir_taslak_kalir(istemci, tmp_path):
    port = _etkinlestir(istemci)
    yol = _taslak(istemci, port)
    with closing(sqlite3.connect(tmp_path / "defter.db")) as db:
        db.execute("""
            CREATE TRIGGER sentetik_hata BEFORE UPDATE ON qsl_details
            BEGIN SELECT RAISE(ABORT, 'sentetik yazma hatasi'); END
        """)
        assert istemci.put(yol).status_code == 500
        assert istemci.get("/api/kayit/qso").json() == []
        assert db.execute("SELECT * FROM qsl_details").fetchall() == []
        assert len(_durum(istemci)["kayitlar"]) == 1
        db.execute("DROP TRIGGER sentetik_hata")
        assert istemci.put(yol).json()["sonuc"] == "eklendi"


def test_kuyruk_doluysa_onceki_taslaklar_korunur(istemci, monkeypatch):
    monkeypatch.setattr(wsjtx, "KUYRUK_SINIRI", 2)
    port = _etkinlestir(istemci)
    _gonder(port, *(_paket(_adi(CALL=f"TA{i}ABC")) for i in (1, 2, 3)))
    d = _bekle(istemci, lambda d: d["dolu"] == 1)
    assert d["sinir"] == 2 and [k["qso"]["cagri"] for k in d["kayitlar"]] == ["TA1ABC", "TA2ABC"]
    assert istemci.get("/api/kayit/qso").json() == []


def test_cakisan_port_yeniden_denenebilir_ve_durdurulunca_serbest_kalir(istemci):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as kullanan:
        kullanan.bind((ADRES, 0))
        port = kullanan.getsockname()[1]
        assert istemci.put("/api/ayar", json={"wsjtx": {"etkin": True, "port": port}}).is_success
        d = _durum(istemci)
        assert d["etkin"] and not d["dinliyor"] and d["hata"]
    _etkinlestir(istemci, port)
    yeni_port = _etkinlestir(istemci)
    assert yeni_port != port
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tekrar:
        tekrar.bind((ADRES, port))
    assert istemci.put("/api/ayar", json={"wsjtx": {"etkin": False, "port": yeni_port}}).is_success
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tekrar:
        tekrar.bind((ADRES, yeni_port))
    assert not _durum(istemci)["dinliyor"]


def test_acik_ayar_cevrimdisi_baslangicta_geri_yuklenir_taslak_oturuma_aittir(tmp_path):
    port = _port()
    ayar = Ayarlar(tmp_path)
    ayar.guncelle({"wsjtx": {"etkin": True, "port": port}})
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert _durum(c)["dinliyor"]
        eski = _taslak(c, port)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tekrar:
        tekrar.bind((ADRES, port))
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert _durum(c)["dinliyor"] and not _durum(c)["kayitlar"]
        assert c.put(eski).status_code == 404 and c.get("/api/kayit/qso").json() == []
        assert _taslak(c, port) != eski
