import httpx
import pytest

from istasyon.roleler import RoleListesi, ayikla, frekans, lokator_coz

SATIR = "<tr><td>BURSA</td><td>Marmara</td><td>{0}</td><td>{1}</td><td>77.0</td><td>TxRx</td><td>ULUDAG &amp; X</td><td>{2}</td><td>KN40ND</td><td>14.03.2024</td></tr>"


def sayfa(n=60):
    return "<table>" + SATIR.format("VHF", "145.650", "Yayinda") * n + "</table>"


@pytest.mark.parametrize("s,f", [("439.200", 439.2), ("145.712.5", 145.7125), ("4.391.625", 439.1625), ("", None), ("28.500", None), ("-", None)])
def test_frekans(s, f):
    assert frekans(s) == f


def test_lokator():
    e, b = lokator_coz("kn40nd")
    assert abs(e - 40.146) < 0.01 and abs(b - 29.125) < 0.01
    for x in ("", "------", "KOXXXX", "AA00AA"):
        assert lokator_coz(x) is None


def test_ayikla():
    r, = ayikla(SATIR.format("VHF", "145.650", "Yayinda"))
    assert r["yer"] == "ULUDAG & X" and r["gonder"] == 145.05 and r["ton"] == "77.0" and r["acik"] and r["tarih"] == "2024-03-14"
    assert ayikla(SATIR.format("UHF", "439.200", "Calismiyor"))[0]["acik"] is False
    assert "gonder" not in ayikla(SATIR.format("APRS", "144.800", ""))[0]
    assert ayikla(SATIR.format("Cross", "145.650", "")) == [] and ayikla("<table><tr><td>x") == []


def test_indir_bozuk_sayfa_eskiyi_silmez(tmp_path):
    r = RoleListesi(str(tmp_path))
    assert r.al() is None
    r.indir(sayfa)
    with pytest.raises(ValueError):
        r.indir(lambda: sayfa(3))

    def kopuk():
        raise httpx.ConnectError("x")
    with pytest.raises(ValueError):
        r.indir(kopuk)
    assert len(r.al()["liste"]) == 60
