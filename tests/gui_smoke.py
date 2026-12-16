"""Ubuntu GTK/WebKit smoke test, for xvfb-run; no RF hardware or Internet needed."""
import os
import runpy
import tempfile
import time
from unittest.mock import patch

import webview
from istasyon import ayarlar, sunucu


def main():
    with tempfile.TemporaryDirectory() as data:
        with patch.object(ayarlar, "VERI", data), patch.dict(os.environ, {"YERIST_PORT": "0"}):
            app = runpy.run_path("masaustu.pyw")
            olustur = sunucu.olustur
            with patch.object(sunucu, "olustur", lambda: olustur(data, cevrimici=False)):
                state = app["kur"](webview, gizli=False, zemin="#0b0d0c", tepsili=False)
            window = state["pencere"]
            sonuc = []

            def check():
                try:
                    assert window.events.loaded.wait(25), "WebKit page did not load"
                    son = time.monotonic() + 25
                    while time.monotonic() < son:
                        loaded = window.evaluate_js("document.title === 'OrbitShelter' && document.getElementById('h-sunucu').classList.contains('iyi')")
                        if loaded:
                            sonuc.append(True)
                            break
                        time.sleep(0.5)
                finally:
                    window.destroy()

            try:
                webview.start(check, gui="gtk")
            finally:
                app["kapat"](state)
            assert sonuc, "OrbitShelter frontend did not initialize"
            assert not state["is"].is_alive()
            print("PASS GTK/WebKit window, frontend initialization, and server shutdown")


if __name__ == "__main__":
    main()
