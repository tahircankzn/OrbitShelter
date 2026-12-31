import sqlite3
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from istasyon import adif_aktar, defter
from istasyon.sunucu import olustur

ONIZLE = "/api/defter/adif/onizle"
AKTAR = "/api/defter/adif/aktar"
HAM_QSO = {"cagri": "TA1ABC", "utc": "2026-04-12T14:12:45Z", "mhz": 145.5125, "mod": "FM"}
ADI_QSO = {"call": "TA1ABC", "qso_date": "20260412", "time_on": "141245", "freq": "145.5125", "mode": "FM"}


@pytest.fixture
def istemci(tmp_path):
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        yield c


def _alan(ad, deger):
    return f"<{ad}:{len(deger)}>{deger}"


def _adi(**degisiklik):
    return "".join(_alan(a, v) for a, v in {**ADI_QSO, **degisiklik}.items() if v is not None) + "<eor>\n"


def _dosya(metin):
    ham = metin.encode("utf-8") if isinstance(metin, str) else metin
    return {"dosya": b64encode(ham).decode("ascii")}


def _onizle(c, metin):
    dosya = _dosya(metin)
    r = c.post(ONIZLE, json=dosya)
    assert r.is_success, r.text
    assert r.headers["Cache-Control"] == "no-store"
    return r.json(), {**dosya, "parmak_izi": r.json()["parmak_izi"]}


def _qso_ekle(c, **degisiklik):
    r = c.post("/api/kayit/qso", json={**HAM_QSO, **degisiklik})
    assert r.is_success, r.text
    return r.json()["id"]


def test_onizleme_dort_sinifi_ve_salt_okunur_akis(istemci, tmp_path):
    _qso_ekle(istemci)
    once = istemci.get("/api/kayit/qso").json()
    yeni = _adi(call="TA2ABC")
    metin = ("\ufeffOrbitShelter\n<ADIF_VER:05:S>3.1.4<eOh>\r\n" + _adi() + yeni + yeni
             + _adi(call="TA1ABC", time_on="1412", freq="145.6") + _adi(call="TA3ABC", freq="hatalı", band="2m")
             + _adi(call="TA4ABC", freq="433.5") + _adi(call="TA4ABC", freq="433.7"))
    taslak, _ = _onizle(istemci, metin)
    assert taslak["sayilar"] == {"gecerli": 1, "gecersiz": 1, "yinelenen": 2, "cakisma": 3}
    assert [s["durum"] for s in taslak["satirlar"]] == [
        "yinelenen", "gecerli", "yinelenen", "cakisma", "gecersiz", "cakisma", "cakisma",
    ]
    assert istemci.get("/api/kayit/qso").json() == once
    assert not list(tmp_path.glob("defter-adif-oncesi-*.db"))


def test_alan_uzunlugu_icerikteki_sahte_bitisi_ve_unicode_metni_korur():
    yorum = "Iğdır <eor>\n<CALL:3>AAA <EOH>"
    metin = ("Başlık\n" + _alan("PROGRAMID", "Yazılım <EOH>") + "<EOH>"
             + _adi(call="ta1abc", time_on="1412", mode="DigitalVoice", submode="dmr",
                    name="Çağrı Şen", qth="Iğdır", comment=yorum, rst_sent="59", rst_rcvd="57",
                    station_callsign="TA2ABC", gridsquare="KN91UA"))
    s, = adif_aktar.oku(metin)
    assert s.durum == "gecerli"
    assert s.qso == {**HAM_QSO, "utc": "2026-04-12T14:12:00Z", "mod": "DMR", "rst_g": "59", "rst_a": "57",
                     "ad": "Çağrı Şen", "yer": "Iğdır", "notlar": yorum, "grid": "KN91UA", "ortam": "rf", "yayilim": "",
                     "uydu_adi": "", "alis_mhz": None}
    assert s.atlanan == ["STATION_CALLSIGN"]


@pytest.mark.parametrize("metin", [
    _adi(call="geçersiz"),
    _adi(qso_date="20260229"),
    _adi(time_on="240000"),
    _adi(time_on=None),
    _adi(freq="1e2"),
    _adi(freq="300001"),
    _adi(freq_rx="-145.5"),
    _adi(mode="MFSK", submode="JS8"),
    _adi(prop_mode="ECH", sat_name="SO-50"),
    _adi(qso_complete="N"),
    _adi(qsl_sent="Z"),
    _adi(qsl_rcvd="Y", qslrdate="20260631"),
    _adi(comment="X" * 501),
    _adi().replace("<eor>", "<CALL:6>TA4ABC<EOR>"),
    _adi().replace("<eor>", ""),
    _adi().replace("<eor>", "<comment:999>cut"),
])
def test_gecersiz_kayit_secilemez(metin, istemci, tmp_path):
    taslak, veri = _onizle(istemci, metin)
    s, = taslak["satirlar"]
    assert s["durum"] == "gecersiz" and s["neden"]
    assert istemci.post(AKTAR, json={**veri, "secimler": [1]}).status_code == 400
    assert istemci.get("/api/kayit/qso").json() == []
    assert not list(tmp_path.glob("defter-adif-oncesi-*.db"))


def test_bozuk_etiketten_sonraki_kayit_onizlenir():
    a, b = adif_aktar.oku("<CALL:bad>TA1ABC<EOR>" + _adi(call="TA2ABC"))
    assert a.durum == "gecersiz" and b.durum == "gecerli" and b.no == 2


def test_qsl_durum_eslemesi_ve_tam_aktarilmayan_alanlar():
    a, b, c = adif_aktar.oku(
        _adi(qsl_sent="N", qsl_rcvd="N") + _adi(qsl_sent="R", qslsdate="20260420", qsl_rcvd="I")
        + _adi(mode="SSB", submode="LSB", qsl_sent="Y", qslsdate="20260420", qsl_rcvd="V", qslrdate="20260501"))
    assert a.qsl == {"qsl_giden": "istenmedi", "qsl_gelen": "bekliyor", "gonderim_tarihi": "", "alim_tarihi": ""}
    assert b.qsl == {"qsl_giden": "bekliyor", "qsl_gelen": "istenmedi", "gonderim_tarihi": "", "alim_tarihi": ""}
    assert b.atlanan == ["QSLSDATE", "QSL_SENT"]
    assert c.qsl == {"qsl_giden": "gonderildi", "qsl_gelen": "alindi",
                     "gonderim_tarihi": "2026-04-20", "alim_tarihi": "2026-05-01"}
    assert c.qso["mod"] == "SSB" and c.atlanan == ["QSL_RCVD", "SUBMODE"]


def test_secimli_aktarim_wal_yedegi_ve_ayni_dosyayi_tekrar_aktarma(istemci, tmp_path):
    yol = tmp_path / "defter.db"
    with closing(sqlite3.connect(yol)) as eski:
        assert eski.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        eski.execute("PRAGMA wal_autocheckpoint=0")
        with eski:
            eski_id = eski.execute(
                "INSERT INTO qso(cagri, utc, mhz, mod) VALUES(:cagri, :utc, :mhz, :mod)", HAM_QSO
            ).lastrowid
            eski.execute("UPDATE qsl_details SET giden='istenmedi' WHERE qso_id=?", (eski_id,))
            eski.execute("INSERT INTO role(ad, dinle, gonder) VALUES('Test', 145.6, 145)")
        assert yol.with_name("defter.db-wal").stat().st_size > 0
        once = {t: eski.execute(f"SELECT * FROM {t}").fetchall() for t in ("qso", "role", "qsl_details")}
        taslak, istek = _onizle(istemci, _adi(call="TA2ABC", qsl_sent="Y", qslsdate="20260429", qsl_rcvd="I",
                                             comment="Dışa aktarılan görüşme") + _adi(call="TA3ABC"))
        assert taslak["sayilar"] == {"gecerli": 2}
        secim = {**istek, "secimler": [1]}
        r = istemci.post(AKTAR, json=secim)
        assert r.is_success, r.text
        yedek = tmp_path / r.json()["yedek"]
        assert r.json() == {"eklenen": 1, "yinelenen": 0, "yedek": yedek.name}
        with closing(sqlite3.connect(yedek)) as kopya:
            assert kopya.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert {t: kopya.execute(f"SELECT * FROM {t}").fetchall() for t in once} == once
        assert eski.execute("PRAGMA foreign_key_check").fetchall() == []
        kayitlar = {q["cagri"]: q for q in istemci.get("/api/kayit/qso").json()}
        assert set(kayitlar) == {"TA1ABC", "TA2ABC"}
        assert kayitlar["TA1ABC"]["id"] == eski_id
        assert kayitlar["TA2ABC"]["notlar"] == "Dışa aktarılan görüşme"
        kimlik = kayitlar["TA2ABC"]["id"]
        durum = istemci.get(f"/api/qsl/{kimlik}/durum").json()
        assert (durum["giden"], durum["gelen"], durum["gonderim_tarihi"]) == ("gonderildi", "istenmedi", "2026-04-29")
        assert istemci.post(AKTAR, json=secim).json() == {"eklenen": 0, "yinelenen": 1, "yedek": None}
        assert list(tmp_path.glob("defter-adif-oncesi-*.db")) == [yedek]
        yeni_taslak = istemci.post(ONIZLE, json={"dosya": istek["dosya"]}).json()
        assert yeni_taslak["sayilar"] == {"yinelenen": 1, "gecerli": 1}


def test_disa_aktarilan_adif_yeni_deftere_gorusme_ve_qsl_durumunu_tasir(istemci, tmp_path):
    kimlik = _qso_ekle(istemci, mod="DMR", rst_g="59", ad="Test")
    yol = f"/api/qsl/{kimlik}/durum"
    surum = istemci.get(yol).json()["surum"]
    assert istemci.put(yol, json={"surum": surum, "giden": "gonderildi", "gelen": "alindi",
                                "gonderim_tarihi": "2026-06-01", "alim_tarihi": "2026-06-02",
                                "notlar": "Yerel takip notu"}).is_success
    adi = istemci.get("/api/defter.adi").text
    with TestClient(olustur(tmp_path / "hedef", cevrimici=False)) as yeni:
        _, istek = _onizle(yeni, adi)
        assert yeni.post(AKTAR, json={**istek, "secimler": [1]}).is_success
        assert yeni.get("/api/kayit/qso").json() == istemci.get("/api/kayit/qso").json()
        durum = yeni.get(yol).json()
        assert durum["giden"] == "gonderildi" and durum["gelen"] == "alindi"
        assert durum["gonderim_tarihi"] == "2026-06-01" and durum["alim_tarihi"] == "2026-06-02"
        assert durum["notlar"] == ""


def test_yeni_qso_alanlari_adif_gidis_donus_ve_tekrarda_korunur(istemci, tmp_path):
    metin = (
        _adi(call="TA2ABC", prop_mode="ECH", freq=None, gridsquare="kn91ua", qsl_rcvd="Y")
        + _adi(call="TA3ABC", prop_mode="SAT", sat_name="ISS", freq="145.99", freq_rx="437.8",
               mode="MFSK", submode="FT4", gridsquare="KN91UA12", gridsquare_ext="XB34")
        + _adi(call="TA4ABC", prop_mode="SAT", freq=None, freq_rx="145.8")
        + _adi(call="TA5ABC", freq=None, band="2m")
    )
    taslak, istek = _onizle(istemci, metin)
    assert taslak["sayilar"] == {"gecerli": 4}
    assert taslak["satirlar"][-1]["atlanan"] == ["BAND"]
    assert istemci.post(AKTAR, json={**istek, "secimler": [1, 2, 3, 4]}).json()["eklenen"] == 4
    assert istemci.post(ONIZLE, json=_dosya(metin)).json()["sayilar"] == {"yinelenen": 4}
    veri = {q["cagri"]: q for q in istemci.get("/api/kayit/qso").json()}
    assert veri["TA2ABC"]["ortam"] == "internet" and veri["TA2ABC"]["mhz"] is None
    assert veri["TA3ABC"]["grid"] == "KN91UA12XB34" and veri["TA3ABC"]["mod"] == "FT4"
    assert veri["TA4ABC"]["mhz"] is None and veri["TA4ABC"]["alis_mhz"] == 145.8
    assert veri["TA5ABC"]["mhz"] is None and veri["TA5ABC"]["alis_mhz"] is None
    adi = istemci.get("/api/defter.adi").text
    a, b, c, d = (next(s for s in adi.splitlines() if s.startswith(f"<CALL:6>TA{i}ABC")) for i in (2, 3, 4, 5))
    assert "<PROP_MODE:3>ECH" in a and "<QSL_RCVD:1>Y" in a and "<FREQ" not in a and "<BAND" not in a
    assert "<FREQ:6>145.99<BAND:2>2m<FREQ_RX:5>437.8<BAND_RX:4>70cm<MODE:4>MFSK<SUBMODE:3>FT4" in b
    assert "<GRIDSQUARE:8>KN91UA12<GRIDSQUARE_EXT:4>XB34<PROP_MODE:3>SAT<SAT_NAME:3>ISS" in b
    assert "<FREQ:" not in c and "<FREQ_RX:5>145.8" in c and "<SAT_NAME" not in c
    assert "<FREQ" not in d and "<BAND" not in d and "<PROP_MODE" not in d
    with TestClient(olustur(tmp_path / "ikinci-defter", cevrimici=False)) as ikinci:
        _, veri = _onizle(ikinci, adi)
        assert ikinci.post(AKTAR, json={**veri, "secimler": [1, 2, 3, 4]}).json()["eklenen"] == 4
        assert sorted(ikinci.get("/api/defter.adi").text.splitlines()) == sorted(adi.splitlines())


def test_kaydetmeden_once_yeni_cakisma_tum_secimi_engeller(istemci, tmp_path):
    _, istek = _onizle(istemci, _adi() + _adi(call="TA2ABC"))
    _qso_ekle(istemci, mhz=145.55)
    r = istemci.post(AKTAR, json={**istek, "secimler": [1, 2]})
    assert r.status_code == 409
    kayit, = istemci.get("/api/kayit/qso").json()
    assert kayit["cagri"] == "TA1ABC" and kayit["mhz"] == 145.55
    assert not list(tmp_path.glob("defter-adif-oncesi-*.db"))


def test_es_zamanli_tekrar_tek_kayit_ve_yedek_uretir(istemci, tmp_path):
    _, istek = _onizle(istemci, _adi())
    with ThreadPoolExecutor(max_workers=2) as havuz:
        sonuclar = list(havuz.map(lambda _: istemci.post(AKTAR, json={**istek, "secimler": [1]}), range(2)))
    assert all(r.is_success for r in sonuclar)
    assert sorted((r.json()["eklenen"], r.json()["yinelenen"]) for r in sonuclar) == [(0, 1), (1, 0)]
    assert len(istemci.get("/api/kayit/qso").json()) == 1
    assert len(list(tmp_path.glob("defter-adif-oncesi-*.db"))) == 1


def test_yedek_hatasi_aktarimi_engeller(istemci, tmp_path, monkeypatch):
    _, istek = _onizle(istemci, _adi())

    def yayinlama_hatasi(*_):
        raise OSError("sentetik yedek hatası")

    monkeypatch.setattr(defter.os, "replace", yayinlama_hatasi)
    r = istemci.post(AKTAR, json={**istek, "secimler": [1]})
    assert r.status_code == 500 and r.json()["detail"] == "Defter yedeği alınamadı. ADIF aktarılmadı."
    assert istemci.get("/api/kayit/qso").json() == []
    assert not list(tmp_path.glob("*defter-adif-oncesi-*"))


def test_ikinci_ekleme_hatasinda_ilk_kayit_ve_qsl_geri_alinir(istemci, tmp_path):
    _, istek = _onizle(istemci, _adi(qsl_rcvd="Y") + _adi(call="TA2ABC"))
    with closing(sqlite3.connect(tmp_path / "defter.db")) as db:
        db.execute("""
            CREATE TRIGGER sentetik_hata BEFORE INSERT ON qso WHEN NEW.cagri = 'TA2ABC'
            BEGIN SELECT RAISE(ABORT, 'sentetik veri hatasi'); END
        """)
        r = istemci.post(AKTAR, json={**istek, "secimler": [1, 2]})
        assert r.status_code == 500
        assert db.execute("SELECT COUNT(*) FROM qso").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM qsl_details").fetchone() == (0,)
    assert len(list(tmp_path.glob("defter-adif-oncesi-*.db"))) == 1


def test_istek_icerigi_secim_ve_dosya_kimligi_dogrulanir(istemci):
    _, istek = _onizle(istemci, _adi())
    assert istemci.post(ONIZLE, content=_adi(), headers={"Content-Type": "text/plain"}).status_code == 415
    assert istemci.post(ONIZLE, json=_dosya(b"\xff")).status_code == 400
    assert istemci.post(ONIZLE, json=_dosya("<?xml version='1.0'?><ADX></ADX>")).status_code == 400
    assert istemci.post(ONIZLE, json={"dosya": "!!!!"}).status_code == 400
    for secimler in ([], [False], [0], [1, 2], ["1"]):
        assert istemci.post(AKTAR, json={**istek, "secimler": secimler}).status_code == 400
    assert istemci.post(AKTAR, json={**istek, **_dosya(_adi(call="TA2ABC")), "secimler": [1]}).status_code == 409
    assert istemci.get("/api/kayit/qso").json() == []


def test_dosya_ve_kayit_siniri(istemci, monkeypatch):
    assert istemci.post(ONIZLE, json=_dosya(b" " * (adif_aktar.DOSYA_BAYT + 1))).status_code == 413
    monkeypatch.setattr(adif_aktar, "KAYIT_SINIRI", 2)
    assert istemci.post(ONIZLE, json=_dosya(_adi() * 3)).status_code == 400
    assert istemci.post(ONIZLE, json=_dosya("<ADIF_VER:5>3.1.4<EOH>")).json()["satirlar"] == []
