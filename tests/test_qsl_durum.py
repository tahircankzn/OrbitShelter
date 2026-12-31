import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from istasyon import defter
from istasyon.sunucu import olustur

QSO = {"cagri": "TA1ABC", "utc": "2026-04-12T14:12:45Z", "mhz": 145.5125, "mod": "FM", "notlar": "Eski görüşme notu"}


@pytest.fixture
def istemci(tmp_path):
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        yield c


def _qso_ekle(c, **degisiklik):
    r = c.post("/api/kayit/qso", json={**QSO, **degisiklik})
    assert r.is_success, r.text
    return r.json()["id"]


def _durum_yolu(kimlik):
    return f"/api/qsl/{kimlik}/durum"


def _taslak(c, yol, **degisiklik):
    r = c.get(yol)
    assert r.is_success, r.text
    k = r.json()
    return {**{ad: k[ad] for ad in ("surum", "giden", "gelen", "gonderim_tarihi", "alim_tarihi", "notlar")}, **degisiklik}


def _eski_sema(db):
    db.execute("""
        CREATE TABLE qso(id INTEGER PRIMARY KEY, cagri TEXT NOT NULL, utc TEXT NOT NULL, mhz REAL NOT NULL,
                         mod TEXT NOT NULL, rst_g TEXT, rst_a TEXT, ad TEXT, yer TEXT, notlar TEXT)
    """)
    db.execute("""
        CREATE TABLE role(id INTEGER PRIMARY KEY, ad TEXT NOT NULL, sehir TEXT, dinle REAL NOT NULL,
                          gonder REAL NOT NULL, ton REAL, notlar TEXT)
    """)
    db.execute("INSERT INTO qso VALUES(4,'TA1ABC','2026-04-12T14:12:45Z',145.5,'FM','59','58','Şen','Iğdır','önceki not')")
    db.execute("INSERT INTO role VALUES(7,'Test rölesi','Iğdır',145.6,145.0,88.5,'önceki röle')")
    db.commit()


def _eski_kayitlar(db):
    return [db.execute("SELECT id,cagri,utc,mhz,mod,rst_g,rst_a,ad,yer,notlar FROM qso").fetchall(),
            db.execute("SELECT * FROM role").fetchall()]


def test_eski_wal_defteri_dogrulanmis_yedekle_gecer(tmp_path):
    yol = tmp_path / "defter.db"
    ayarlar = tmp_path / "ayarlar.json"
    ayarlar.write_text('{"cagri":"TA2ABC", "sehir":"Şanlıurfa"}', encoding="utf-8")
    onceki_ayar = ayarlar.read_bytes()
    with closing(sqlite3.connect(yol)) as eski:
        assert eski.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        eski.execute("PRAGMA wal_autocheckpoint=0")
        _eski_sema(eski)
        assert yol.with_name("defter.db-wal").stat().st_size > 0
        onceki = _eski_kayitlar(eski)

        d = defter.Defter(tmp_path)
        ilk = d.qsl_durumu_al(4)
        assert ilk["giden"] == ilk["gelen"] == "bekliyor"
        assert ilk["gonderim_tarihi"] == ilk["alim_tarihi"] == ilk["notlar"] == ""
        yedek, = tmp_path.glob("defter-qsl-oncesi-*.db")
        with closing(sqlite3.connect(yedek)) as kopya:
            assert kopya.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert _eski_kayitlar(kopya) == onceki
            assert not kopya.execute("SELECT 1 FROM sqlite_master WHERE name='qsl_details'").fetchone()
        assert _eski_kayitlar(eski) == onceki
        assert eski.execute("PRAGMA foreign_key_check(qsl_details)").fetchall() == []

    assert defter.Defter(tmp_path).qsl_durumu_al(4) == ilk
    assert list(tmp_path.glob("defter-qsl-oncesi-*.db")) == [yedek]
    assert ayarlar.read_bytes() == onceki_ayar
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert c.get("/api/kayit/role").json()[0]["sehir"] == "Iğdır"
        satir = next(s for s in c.get("/api/defter.adi").text.splitlines() if s.startswith("<CALL:"))
        assert "<QSL" not in satir and "onceki not" in satir


def test_eszamanli_gecis_tek_yedek_uretir(tmp_path):
    with closing(sqlite3.connect(tmp_path / "defter.db")) as db:
        _eski_sema(db)
    with ThreadPoolExecutor(max_workers=2) as isler:
        a, b = isler.map(defter.Defter, (tmp_path, tmp_path))
    assert a.qsl_durumu_al(4) == b.qsl_durumu_al(4)
    assert len(list(tmp_path.glob("defter-qsl-oncesi-*.db"))) == 1


def test_gecis_yarida_kalinca_schema_geri_alinir(tmp_path, monkeypatch):
    yol = tmp_path / "defter.db"
    with closing(sqlite3.connect(yol)) as db:
        _eski_sema(db)
        onceki = _eski_kayitlar(db)
    with monkeypatch.context() as m:
        m.setattr(defter, "QSL_SEMA", (*defter.QSL_SEMA, "gecersiz SQL"))
        with pytest.raises(sqlite3.OperationalError):
            defter.Defter(tmp_path)
    with closing(sqlite3.connect(yol)) as db:
        assert _eski_kayitlar(db) == onceki
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='qsl_details' OR name='qsl_qso_ekle'").fetchone()
    assert len(list(tmp_path.glob("defter-qsl-oncesi-*.db"))) == 1
    assert defter.Defter(tmp_path).qsl_durumu_al(4)["giden"] == "bekliyor"


def test_yedek_yayinlanamazsa_gecis_baslamaz(tmp_path, monkeypatch):
    yol = tmp_path / "defter.db"
    with closing(sqlite3.connect(yol)) as db:
        _eski_sema(db)
        onceki = _eski_kayitlar(db)

    def yazma_hatasi(kaynak, hedef):
        raise OSError("sentetik yedek yayımlama hatası")

    monkeypatch.setattr(defter.os, "replace", yazma_hatasi)
    with pytest.raises(OSError, match="yedek yayımlama"):
        defter.Defter(tmp_path)
    with closing(sqlite3.connect(yol)) as db:
        assert _eski_kayitlar(db) == onceki
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='qsl_details'").fetchone()
    assert not list(tmp_path.glob("*defter-qsl-oncesi-*"))


def _qsl_gecisli_eski_defter(db):
    _eski_sema(db)
    with db:
        for sorgu in defter.QSL_SEMA:
            db.execute(sorgu)
        db.execute("""
            UPDATE qsl_details SET giden='gonderildi', gelen='alindi', gonderim_tarihi='2026-04-20',
                alim_tarihi='2026-05-02', notlar='QSL takip notu' WHERE qso_id=4
        """)
        db.execute("CREATE INDEX cagri_eski_idx ON qso(cagri)")


def test_qsl_gecisli_eski_wal_defterinin_qso_semasi_veriyi_korur(tmp_path):
    yol = tmp_path / "defter.db"
    with closing(sqlite3.connect(yol)) as eski:
        assert eski.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        eski.execute("PRAGMA wal_autocheckpoint=0")
        _qsl_gecisli_eski_defter(eski)
        onceki = _eski_kayitlar(eski)
        durum_once = eski.execute("SELECT * FROM qsl_details").fetchall()
        assert yol.with_name("defter.db-wal").stat().st_size > 0
        with ThreadPoolExecutor(max_workers=2) as isler:
            a, b = isler.map(defter.Defter, (tmp_path, tmp_path))
        assert _eski_kayitlar(eski) == onceki
        assert eski.execute("SELECT * FROM qsl_details").fetchall() == durum_once
        assert eski.execute("PRAGMA foreign_key_check").fetchall() == []
        assert eski.execute("SELECT 1 FROM sqlite_master WHERE name='cagri_eski_idx'").fetchone()
        assert a.qsl_durumu_al(4) == b.qsl_durumu_al(4)
        tasinan = a.qso_al(4)
        assert tasinan["ortam"] == "rf" and tasinan["mhz"] == 145.5 and tasinan["alis_mhz"] is None
        assert tasinan["grid"] == tasinan["uydu_adi"] == tasinan["yayilim"] == ""
        yedek, = tmp_path.glob("defter-qso-oncesi-*.db")
        with closing(sqlite3.connect(yedek)) as kopya:
            assert kopya.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert "ortam" not in [s[1] for s in kopya.execute("PRAGMA table_info(qso)")]
            assert _eski_kayitlar(kopya) == onceki and kopya.execute("SELECT * FROM qsl_details").fetchall() == durum_once
        adi = defter.adif(a.qsl_listesi())
        assert "<FREQ:5>145.5<BAND:2>2m<MODE:2>FM" in adi and "<QSL_SENT:1>Y<QSL_RCVD:1>Y" in adi
        assert all(etiket not in adi for etiket in ("<PROP_MODE", "<GRIDSQUARE", "<FREQ_RX", "<SAT_NAME"))
        eski_surum = a.qsl_durumu_al(4)["surum"]
        assert a.degistir("qso", 4, {**tasinan, "ad": "Diğer ad"})
        assert a.qsl_durumu_al(4)["surum"] != eski_surum
        assert a.sil("qso", 4)
        assert eski.execute("SELECT * FROM qsl_details").fetchall() == []
        yeni = a.ekle("qso", {"cagri": "TA2ABC", "ortam": "internet", "mod": "FM"})
        assert a.qsl_durumu_al(yeni)["giden"] == "bekliyor"
        assert a.qsl_durumu_al(yeni)["notlar"] == ""
    assert list(tmp_path.glob("defter-qso-oncesi-*.db")) == [yedek]


def test_qso_tablosu_degistikten_sonraki_hata_gecisi_geri_alir(tmp_path, monkeypatch):
    with closing(sqlite3.connect(tmp_path / "defter.db")) as eski:
        _qsl_gecisli_eski_defter(eski)
        onceki = eski.execute("SELECT * FROM qsl_details").fetchall()
        gecis = defter.Defter._qso_gecisi

        def kesilen_gecis(db):
            gecis(db)
            raise sqlite3.OperationalError("sentetik QSO geçiş hatası")

        monkeypatch.setattr(defter.Defter, "_qso_gecisi", staticmethod(kesilen_gecis))
        with pytest.raises(sqlite3.OperationalError, match="sentetik QSO"):
            defter.Defter(tmp_path)
        assert "ortam" not in [s[1] for s in eski.execute("PRAGMA table_info(qso)")]
        assert eski.execute("SELECT * FROM qsl_details").fetchall() == onceki
        assert eski.execute("PRAGMA foreign_key_check").fetchall() == []
        assert len(list(tmp_path.glob("defter-qso-oncesi-*.db"))) == 1


def test_durumlar_bagimsiz_tarihler_not_ve_filtreler(istemci):
    a, b, c = (_qso_ekle(istemci, cagri=f"TA{i}ABC") for i in (1, 2, 3))
    yol = _durum_yolu(a)
    assert istemci.get(yol).headers["Cache-Control"] == "no-store"
    d = _taslak(istemci, yol, giden="gonderildi", gonderim_tarihi="2026-05-01", notlar="  Şubeye bırakıldı\nGelen kart kontrol edilecek.  ")
    assert istemci.put(yol, json=d).is_success
    yeni = _taslak(istemci, yol, gelen="alindi", alim_tarihi="2026-06-05")
    assert yeni["giden"] == "gonderildi" and yeni["gonderim_tarihi"] == "2026-05-01"
    assert yeni["notlar"] == "Şubeye bırakıldı\nGelen kart kontrol edilecek."
    assert istemci.put(yol, json=yeni).is_success
    assert istemci.put(_durum_yolu(b), json=_taslak(istemci, _durum_yolu(b), gelen="alindi")).is_success
    assert istemci.put(_durum_yolu(c), json=_taslak(istemci, _durum_yolu(c), giden="istenmedi", gelen="istenmedi")).is_success

    for parametre, beklenen in (({}, [c, b, a]), ({"gelen": "alindi"}, [b, a]), ({"giden": "bekliyor"}, [b]),
                                 ({"giden": "gonderildi", "gelen": "alindi"}, [a]), ({"giden": "gonderildi", "gelen": "istenmedi"}, [])):
        r = istemci.get("/api/qsl/durumlar", params=parametre)
        assert r.is_success and [k["id"] for k in r.json()] == beklenen
    assert istemci.get("/api/qsl/durumlar?giden=alindi").status_code == 422
    assert istemci.put(yol, json=_taslak(istemci, yol, giden="bekliyor", gonderim_tarihi="")).is_success
    once = istemci.get(yol).json()
    assert (once["giden"], once["gonderim_tarihi"], once["gelen"], once["alim_tarihi"]) == ("bekliyor", "", "alindi", "2026-06-05")
    assert all("qsl_giden" not in k for k in istemci.get("/api/kayit/qso").json())


@pytest.mark.parametrize("degisiklik, kod", [
    ({"giden": "alindi"}, 422), ({"gelen": "gonderildi"}, 422), ({"notlar": "x" * 501}, 422),
    ({"qso_id": 123}, 422), ({"alim_tarihi": "2026-05-01"}, 400),
    ({"giden": "istenmedi", "gonderim_tarihi": "2026-05-01"}, 400),
    ({"giden": "gonderildi", "gonderim_tarihi": "2026-02-29"}, 400),
    ({"giden": "gonderildi", "gonderim_tarihi": "1929-12-31"}, 400),
    ({"giden": "gonderildi", "gonderim_tarihi": "20260501"}, 400),
])
def test_gecersiz_durum_kaydi_bozmaz(istemci, degisiklik, kod):
    yol = _durum_yolu(_qso_ekle(istemci))
    once = _taslak(istemci, yol)
    assert istemci.put(yol, json={**once, **degisiklik}).status_code == kod
    assert _taslak(istemci, yol) == once


def test_silme_kimlik_tekrari_ve_eski_taslak(istemci, tmp_path):
    kimlik = _qso_ekle(istemci)
    yol = _durum_yolu(kimlik)
    taslak = _taslak(istemci, yol, giden="gonderildi", gonderim_tarihi="2026-05-01")
    assert istemci.put(yol, json=taslak).is_success
    taslak = _taslak(istemci, yol, gelen="alindi")
    assert istemci.delete(f"/api/kayit/qso/{kimlik}").is_success
    assert istemci.get(yol).status_code == istemci.put(yol, json=taslak).status_code == 404
    with closing(sqlite3.connect(tmp_path / "defter.db")) as db:
        assert db.execute("SELECT count(*) FROM qsl_details").fetchone() == (0,)
        assert db.execute("PRAGMA foreign_key_check(qsl_details)").fetchall() == []
    assert _qso_ekle(istemci) == kimlik
    assert istemci.put(yol, json=taslak).status_code == 409
    yeni = _taslak(istemci, yol)
    assert yeni["giden"] == yeni["gelen"] == "bekliyor"
    assert yeni["gonderim_tarihi"] == yeni["alim_tarihi"] == yeni["notlar"] == ""
    assert istemci.put(f"/api/kayit/qso/{kimlik}", json={**QSO, "cagri": "TA4ABC"}).is_success
    assert istemci.put(yol, json=yeni).status_code == 409


def test_eszamanli_kayit_bir_onceki_durumu_ezmez(istemci):
    yol = _durum_yolu(_qso_ekle(istemci))
    taslak = _taslak(istemci, yol)
    with ThreadPoolExecutor(max_workers=2) as isler:
        bir = isler.submit(istemci.put, yol, json={**taslak, "giden": "gonderildi"})
        iki = isler.submit(istemci.put, yol, json={**taslak, "gelen": "alindi"})
        assert sorted((bir.result().status_code, iki.result().status_code)) == [200, 409]
    guncel = _taslak(istemci, yol)
    assert (guncel["giden"], guncel["gelen"]) in (("gonderildi", "bekliyor"), ("bekliyor", "alindi"))


def test_adif_yalniz_kayitli_qsl_durumlarini_disa_aktarir(istemci):
    a, b, _ = (_qso_ekle(istemci, cagri=f"TA{i}ABC") for i in (1, 2, 3))
    yol = _durum_yolu(a)
    assert istemci.put(yol, json=_taslak(istemci, yol, giden="gonderildi", gelen="alindi", gonderim_tarihi="2026-05-01",
                                        alim_tarihi="2026-06-05", notlar="Özel takip notu")).is_success
    yol = _durum_yolu(b)
    assert istemci.put(yol, json=_taslak(istemci, yol, giden="istenmedi", gelen="istenmedi")).is_success
    adi = istemci.get("/api/defter.adi")
    assert adi.headers["Content-Disposition"] == "attachment; filename=defter.adi"
    assert "<ADIF_VER:5>3.1.4" in adi.text
    a, b, c = (next(s for s in adi.text.splitlines() if s.startswith(f"<CALL:6>TA{i}ABC")) for i in (1, 2, 3))
    assert "<QSL_SENT:1>Y<QSL_RCVD:1>Y<QSLSDATE:8>20260501<QSLRDATE:8>20260605" in a
    assert "<QSL_SENT:1>N<QSL_RCVD:1>I" in b and "<QSLSDATE" not in b and "<QSLRDATE" not in b
    assert "<QSL" not in c and "Eski gorusme notu" in c
    assert "Ozel takip notu" not in adi.text and "<QSLMSG" not in adi.text


def test_qsl_durumu_yeniden_acilinca_kalir(tmp_path):
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        yol = _durum_yolu(_qso_ekle(c))
        assert c.put(yol, json=_taslak(c, yol, giden="gonderildi", notlar="Yerel not")).is_success
        once = _taslak(c, yol)
    with TestClient(olustur(tmp_path, cevrimici=False)) as c:
        assert _taslak(c, yol) == once
    assert not list(tmp_path.glob("defter-qsl-oncesi-*.db"))
