"""Linux yolları, ses aygıtı seçimi, bildirim, RTL-SDR ve masaüstü yaşam döngüsü."""
import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from istasyon import adsb, ayarlar, bildirim, kisayol, ses_aygitlari


linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-specific")


@linux
def test_xdg_veri_klasoru(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(ayarlar, "KOK", str(repo))
    monkeypatch.delenv("YERIST_VERI", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert ayarlar.veri_klasoru() == str(tmp_path / "data" / "OrbitShelter")
    (repo / "veri").mkdir()
    assert ayarlar.veri_klasoru() == str(repo / "veri")
    monkeypatch.setenv("YERIST_VERI", str(tmp_path / "custom"))
    assert ayarlar.veri_klasoru() == str(tmp_path / "custom")


def test_ses_girisleri(monkeypatch):
    fake = SimpleNamespace(query_devices=lambda: [
        {"name": "Default", "hostapi": 0, "max_input_channels": 2},
        {"name": "Speaker", "hostapi": 0, "max_input_channels": 0},
        {"name": "USB mic", "hostapi": 0, "max_input_channels": 1},
        {"name": "Radio", "hostapi": 1, "max_input_channels": 1},
    ])
    # Değiştirilen namespace yalnız bu modüle ait; global os.name'a dokunulmaz.
    monkeypatch.setattr(ses_aygitlari, "os", SimpleNamespace(name="posix"))
    assert ses_aygitlari.adlar(fake) == ["Default", "USB mic", "Radio"]
    assert ses_aygitlari.sec(fake, "Radio") == 3
    assert ses_aygitlari.sec(fake, "") is None
    assert ses_aygitlari.sec(fake, "Missing") is None
    monkeypatch.setattr(ses_aygitlari, "os", SimpleNamespace(name="nt"))
    assert ses_aygitlari.adlar(fake) == ["USB mic"]
    assert ses_aygitlari.sec(fake, "Radio") is None


def test_linux_usb(tmp_path):
    assert adsb.usb_linux(tmp_path / "missing") is None
    aygit = tmp_path / "usb1"
    aygit.mkdir()
    (aygit / "idVendor").write_text("1d6b\n")
    (aygit / "idProduct").write_text("0002\n")
    assert adsb.usb_linux(tmp_path) is False
    (aygit / "idVendor").write_text("0bda\n")
    (aygit / "idProduct").write_text("2838\n")
    assert adsb.usb_linux(tmp_path) is True


@linux
def test_linux_cozucu(tmp_path, monkeypatch):
    a = adsb.UcakAlici(str(tmp_path), lambda: None)
    monkeypatch.setattr(adsb.shutil, "which", lambda ad: "/usr/bin/readsb" if ad == "readsb" else None)
    assert a.cozucu() == "/usr/bin/readsb"
    araclar = tmp_path / "araclar"
    araclar.mkdir()
    (araclar / "dump1090.exe").touch()
    yerel = araclar / "dump1090"
    yerel.touch()
    assert a.cozucu() == "/usr/bin/readsb"
    yerel.chmod(0o755)
    assert a.cozucu() == str(yerel)


@linux
def test_linux_kisayol(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(kisayol, "KOK", "/home/Radio User/OrbitShelter")
    p = kisayol.linux_masaustu()
    assert p == tmp_path / "applications/orbitshelter.desktop"
    metin = p.read_text()
    assert '"/home/Radio User/OrbitShelter/masaustu.pyw"' in metin
    assert "Terminal=false" in metin and "Type=Application" in metin


def test_linux_bildirim(monkeypatch):
    import subprocess
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kwargs: calls.append((args, kwargs)))
    bildirim.linux_goster("OrbitShelter", "ISS görünüyor")
    args, kwargs = calls[0]
    assert args[0] == "notify-send" and args[-2:] == ["OrbitShelter", "ISS görünüyor"]
    assert "--hint=boolean:suppress-sound:true" in args
    assert kwargs["timeout"] == 5


@linux
def test_linux_masaustu_sunucu(tmp_path, monkeypatch):
    """Gerçek yerel ASGI sunucusu; yalnız GUI ve dış ağ mock."""
    from istasyon import sunucu
    monkeypatch.setattr(ayarlar, "VERI", str(tmp_path))
    monkeypatch.setenv("YERIST_PORT", "0")
    monkeypatch.chdir(Path(__file__).resolve().parent.parent)
    loader = importlib.machinery.SourceFileLoader("masaustu_linux_test", "masaustu.pyw")
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    olustur = sunucu.olustur
    monkeypatch.setattr(sunucu, "olustur", lambda: olustur(str(tmp_path), cevrimici=False))

    class Event:
        def __iadd__(self, cb):
            self.callback = cb
            return self

    pencere = SimpleNamespace(events=SimpleNamespace(closing=Event()))
    webview = SimpleNamespace(create_window=lambda *args, **kwargs: pencere)
    s = mod.kur(webview, gizli=False, zemin="#000000", tepsili=False)
    try:
        assert s["tepsi"] is None
        port = int((tmp_path / "port.txt").read_text())
        with httpx.Client(trust_env=False, base_url=f"http://127.0.0.1:{port}") as client:
            assert client.get("/").status_code == 200
            assert client.get("/api/durum").json()["masaustu"] is True
            assert client.get("/api/ses/liste").status_code == 200
        assert pencere.events.closing.callback() is True
        assert s["cikiyor"].is_set()
    finally:
        mod.kapat(s)
    assert not s["is"].is_alive() and not (tmp_path / "port.txt").exists()
