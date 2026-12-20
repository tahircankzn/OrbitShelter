"""Ubuntu GTK/WebKit smoke test, for xvfb-run; no RF hardware or Internet needed."""
import os
import runpy
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import webview
from webview.platforms.gtk import BrowserView

from istasyon import ayarlar, qsl_sablon, sunucu
from istasyon.defter import Defter


def bekle(kosul, hata, sure=25):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        if kosul():
            return
        time.sleep(.25)
    raise AssertionError(hata() if callable(hata) else hata)


def main():
    with tempfile.TemporaryDirectory() as data:
        ayarlar.Ayarlar(data).guncelle({"cagri": "TA2ABC", "dil": "en", "tema": "klasik"})
        defter = Defter(data)
        with patch.object(ayarlar, "VERI", data), patch.dict(os.environ, {"YERIST_PORT": "0"}):
            app = runpy.run_path("masaustu.pyw")
            olustur = sunucu.olustur
            with patch.object(sunucu, "olustur", lambda: olustur(data, cevrimici=False)):
                state = app["kur"](webview, gizli=False, zemin="#0b0d0c", tepsili=False)
            window = state["pencere"]
            sonuc = []
            indirilenler = Path(data) / "downloads"
            indirilenler.mkdir()

            def dosya_sec(self, _tur, _dizin, _coklu, ad, _uzantilar):
                # GTK/WebKit indirmesini kullan; yalnız etkileşimli Kaydet penceresini atla.
                return (str(indirilenler / ad),)

            def js(kod):
                return window.evaluate_js(kod)

            metin = qsl_sablon._metin

            def metni_denetle(ciz, boyut, yazi, kutu, olcek, **kwargs):
                try:
                    return metin(ciz, boyut, yazi, kutu, olcek, **kwargs)
                except ValueError:
                    print(f"Could not fit synthetic QSL text {yazi!r} in {kutu} at {boyut}", flush=True)
                    raise

            def check():
                try:
                    assert window.events.loaded.wait(25), "WebKit page did not load"
                    bekle(lambda: js("document.title === 'OrbitShelter' && document.getElementById('h-sunucu').classList.contains('iyi') && !!document.querySelector('[data-p=defter] form')"),
                          "OrbitShelter frontend did not initialize")
                    js("document.querySelector('[data-s=defter]').click()")
                    bekle(lambda: js("!!document.querySelector('[data-p=defter] .bos') && !document.querySelector('.qsl-ac')"),
                          "Empty logbook should not offer QSL creation")
                    defter.ekle("qso", {"cagri": "TA1ABC", "utc": "2026-04-12T14:12:45Z", "mhz": 145.5125,
                                       "mod": "FM", "ad": "Çağrı Şen", "yer": "Iğdır"})
                    js("document.querySelector('[data-s=defter]').click()")
                    bekle(lambda: js("document.querySelector('.qsl-ac')?.textContent === 'Create QSL'"),
                          "English QSL action did not appear in the logbook")
                    js("document.querySelector('.qsl-ac').click()")
                    bekle(lambda: js("!!document.querySelector('#qsl-onay')"), "QSL Studio did not load the contact")
                    assert js("document.querySelector('#qsl-onay').click(); document.querySelector('#qsl-onay').checked"), "Callsign confirmation was not selected"
                    js("document.querySelector('#qsl-studio form').requestSubmit()")
                    bekle(lambda: js("[...document.querySelectorAll('.qsl-cikti img')].filter(img => img.naturalWidth === 1500).length === 2"),
                          lambda: "QSL previews did not render: " + str(js("document.querySelector('#qsl-studio [role=status]').textContent")))
                    for uzanti, baslik in (("-front.png", b"\x89PNG\r\n\x1a\n"), ("-back.png", b"\x89PNG\r\n\x1a\n"), (".pdf", b"%PDF-")):
                        indirilen = indirilenler / f"QSL-TA1ABC-2026-04-12{uzanti}"
                        js(f"document.querySelector('.qsl-cikti a[download$=\"{uzanti}\"]').click()")
                        bekle(lambda: indirilen.exists() and indirilen.read_bytes().startswith(baslik),
                              f"GTK/WebKit did not download {uzanti}")
                    sonuc.append("PASS GTK/WebKit window, logbook, QSL previews, PNG/PDF downloads, and server shutdown")
                except Exception as exc:
                    sonuc.append(exc)
                finally:
                    window.destroy()

            try:
                webview.settings["ALLOW_DOWNLOADS"] = True
                with patch.object(BrowserView, "create_file_dialog", dosya_sec), patch.object(qsl_sablon, "_metin", metni_denetle):
                    webview.start(check, gui="gtk")
            finally:
                app["kapat"](state)
            assert sonuc, "GTK smoke test did not complete"
            if isinstance(sonuc[0], Exception):
                raise sonuc[0]
            assert not state["is"].is_alive()
            print(sonuc[0])


if __name__ == "__main__":
    main()
