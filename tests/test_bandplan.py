import json
import os

import pytest

from istasyon import bandplan, uydular


@pytest.mark.parametrize("mhz,gonder", [
    (145.500, "serbest"), (145.650, "role_cikis"), (145.050, "role_giris"), (144.800, "serbest"),
    (145.800, "uydu"), (437.800, "uydu"), (433.500, "serbest"), (439.150, "role_cikis"), (439.200, "role_cikis"),
    (431.550, "role_giris"), (431.000, "kapali"), (438.500, "kapali"), (434.500, "kapali"),
    (430.025, "tanimsiz"), (144.300, "ozel"), (146.500, "amator_disi"), (124.200, "amator_disi"), (156.800, "amator_disi"),
])
def test_sorgula(mhz, gonder):
    assert bandplan.sorgula(mhz)["gonder"] == gonder


def test_role_kaymasi():
    assert bandplan.sorgula(145.650)["role_gonder"] == 145.05
    assert bandplan.sorgula(439.200)["role_gonder"] == 431.6
    assert bandplan.sorgula(431.600)["role_dinle"] == 439.2


def test_sirali_ve_cakismasiz():
    for liste in (bandplan.VHF, bandplan.UHF):
        for (a1, u1, *_), (a2, *_ ) in zip(liste, liste[1:]):
            assert a1 <= u1 <= a2


def test_uydu_frekanslari_planda():
    for u in uydular.UYDULAR.values():
        for f in u["inis"]:
            mhz = f["hz"] / 1e6
            if 144 <= mhz <= 146 or 430 <= mhz <= 440:
                assert bandplan.sorgula(mhz)["gonder"] == "uydu", (u["ad"], mhz)
            if "cikis" in f:
                assert bandplan.sorgula(float(f["cikis"].split()[0]))["gonder"] == "uydu", (u["ad"], f["cikis"])


def test_role_listesi_gonderme_frekanslari_planda():
    yol = os.path.join(os.path.dirname(__file__), "..", "veri", "roleler.json")
    if not os.path.exists(yol):
        pytest.skip("röle listesi yok")
    for r in json.load(open(yol, encoding="utf-8"))["liste"]:
        if "gonder" in r and not r["dijital"]:
            assert bandplan.sorgula(r["gonder"])["gonder"] == "role_giris", r


def test_uc_nokta(tmp_path):
    from fastapi.testclient import TestClient
    from istasyon.sunucu import olustur
    with TestClient(olustur(str(tmp_path))) as c:
        assert c.get("/api/bandplan", params={"mhz": 145.65}).json()["role_gonder"] == 145.05
        assert len(c.get("/api/bandplan").json()["UHF"]) == len(bandplan.UHF)
