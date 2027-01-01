"""Ubuntu GTK/WebKit smoke test, for xvfb-run; no RF hardware or Internet needed."""
import json
import os
import runpy
import socket
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from struct import pack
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
                    js("document.querySelector('#ray [data-s=telsiz]').click(); document.querySelector('.sekmeler [data-s=defter]').click()")
                    bekle(lambda: js("!!document.querySelector('[data-p=defter] .bos') && !document.querySelector('.qsl-ac')"),
                          "Empty logbook should not offer QSL creation")
                    defter.ekle("qso", {"cagri": "TA1ABC", "utc": "2026-04-12T14:12:45Z", "mhz": 145.5125,
                                       "mod": "FM", "ad": "Çağrı Şen", "yer": "Iğdır"})
                    js("document.querySelector('.sekmeler [data-s=defter]').click()")
                    bekle(lambda: js("document.querySelector('.qsl-ac')?.textContent === 'Create QSL'"),
                          "English QSL action did not appear in the logbook")
                    js("document.querySelector('.qsl-servis-ac').click()")
                    bekle(lambda: js("document.querySelector('#qsl-servis input[name=cagri]')?.value === 'TA2ABC'"),
                          "QSL service preview did not load the station callsign")
                    js("""
                        const form = document.querySelector('#qsl-servis form');
                        form.elements.servis.value = 'lotw';
                        form.elements.servis.dispatchEvent(new Event('input', { bubbles: true }));
                        form.requestSubmit();
                    """)
                    bekle(lambda: js("document.querySelector('#qsl-servis pre')?.textContent.includes('<STATION_CALLSIGN:6>TA2ABC')"),
                          "LoTW preview is missing the station callsign")
                    assert js("document.querySelector('#qsl-servis section form').hidden")
                    assert js("document.querySelector('#qsl-servis section p').textContent === 'Offline mode is active. Submissions are disabled.'")
                    js("document.querySelector('#qsl-servis a[download]').click()")
                    lotw_adi = indirilenler / "orbitshelter-lotw.adi"
                    bekle(lambda: lotw_adi.exists() and b'<CALL:6>TA1ABC' in lotw_adi.read_bytes(),
                          "GTK/WebKit did not download the selected LoTW ADIF")
                    assert b"<NAME" not in lotw_adi.read_bytes()
                    js("document.querySelector('#qsl-servis header button').click()")
                    js("document.querySelector('.qsl-ac').click()")
                    bekle(lambda: js("!!document.querySelector('#qsl-onay')"), "QSL Studio did not load the contact")
                    assert js("document.querySelector('#qsl-onay').click(); document.querySelector('#qsl-onay').checked"), "Callsign confirmation was not selected"
                    js("document.querySelector('.qsl-duzenle').click()")
                    sayilar = ".qsl-editor-ayar input[type=number]"
                    kaydet = ".qsl-editor button.ana"
                    sahne = ".qsl-sahne img"
                    bekle(lambda: js(f"document.querySelector('{sahne}')?.naturalWidth === 1500"),
                          lambda: "Template editor did not render: " + str(js("document.querySelector('.qsl-editor-durum')?.textContent")))
                    js(f"const a = document.querySelector('{sayilar}'); a.value = '12'; a.dispatchEvent(new Event('change'));")
                    bekle(lambda: js(f"document.querySelector('{kaydet}')?.disabled === false"), "Edited template is invalid")
                    js("document.querySelector('.qsl-sablon-disa').click()")
                    sablon_dosyasi = indirilenler / "OrbitShelter-QSL-Sablonu.json"
                    bekle(lambda: sablon_dosyasi.exists() and sablon_dosyasi.read_bytes().endswith(b"}"),
                          "GTK/WebKit did not download the template JSON")
                    disari = sablon_dosyasi.read_text(encoding="utf-8")
                    sablon = json.loads(disari)
                    assert sablon["bicim"] == "orbit-qsl-template-1" and sablon["sablon"]["yerlesim"]["alanlar"]["on_cagri"]["x"] == .12
                    js("document.querySelector('.qsl-editor footer button:last-child').click()")
                    bekle(lambda: js("!document.querySelector('.qsl-sablon-ice').disabled"), "Default template preview is not ready")

                    def sablon_yukle(icerik):
                        js(f"""
                            const secim = new DataTransfer();
                            secim.items.add(new File([{json.dumps(icerik)}], 'test-template.json', {{ type: 'application/json' }}));
                            const girdi = document.querySelector('.qsl-editor input[type=file]');
                            girdi.files = secim.files;
                            girdi.dispatchEvent(new Event('change'));
                        """)

                    sablon_yukle('{"bicim":"invalid"}')
                    bekle(lambda: js("document.querySelector('.qsl-editor-durum')?.classList.contains('uyar')"),
                          "Invalid template did not show an error")
                    assert js(f"document.querySelector('{sayilar}').value === '8'"), "Invalid import replaced the draft"
                    sablon_yukle(disari)
                    bekle(lambda: js("document.querySelector('.qsl-editor-durum')?.textContent.startsWith('Template loaded into the draft')"),
                          "Imported layout did not render")
                    assert js(f"document.querySelector('{sayilar}').value === '12'"), "Imported position differs from exported draft"
                    assert not (Path(data) / "qsl-sablon.json").exists(), "Import saved the active template before confirmation"
                    js(f"fetch(document.querySelector('{sahne}').src).then(r => r.arrayBuffer()).then(b => crypto.subtle.digest('SHA-256', b)).then(h => window.qslHash = [...new Uint8Array(h)].map(n => n.toString(16).padStart(2, '0')).join('')); void 0;")
                    bekle(lambda: js("!!window.qslHash"), "Could not read QSL preview bytes")
                    onizleme_hash = js("window.qslHash")
                    js(f"document.querySelector('{kaydet}').click()")
                    bekle(lambda: js("document.querySelector('#qsl-studio > [role=status]').textContent === 'QSL template saved'"),
                          "Template save failed")
                    js("document.querySelector('#qsl-studio header button').click()")
                    bekle(lambda: js("!document.querySelector('#qsl-studio')"), "QSL Studio did not close")
                    js("document.querySelector('.qsl-ac').click()")
                    bekle(lambda: js("!!document.querySelector('#qsl-onay')"), "QSL Studio did not reopen")
                    js("document.querySelector('#qsl-onay').click(); document.querySelector('.qsl-duzenle').click()")
                    bekle(lambda: js(f"document.querySelector('{sayilar}')?.value === '12'"), "Saved template position was not restored")
                    js("document.querySelector('.qsl-editor footer button:last-child').click()")
                    assert js(f"document.querySelector('{sayilar}').value === '8'"), "Default position was not restored in the draft"
                    js("document.querySelector('.qsl-editor footer button:nth-child(2)').click()")
                    js("document.querySelector('#qsl-studio form').requestSubmit()")
                    bekle(lambda: js("[...document.querySelectorAll('.qsl-cikti img')].filter(img => img.naturalWidth === 1500).length === 2"),
                          lambda: "QSL previews did not render: " + str(js("document.querySelector('#qsl-studio [role=status]').textContent")))
                    for uzanti, baslik in (("-front.png", b"\x89PNG\r\n\x1a\n"), ("-back.png", b"\x89PNG\r\n\x1a\n"), (".pdf", b"%PDF-")):
                        indirilen = indirilenler / f"QSL-TA1ABC-2026-04-12{uzanti}"
                        js(f"document.querySelector('.qsl-cikti a[download$=\"{uzanti}\"]').click()")
                        bekle(lambda: indirilen.exists() and indirilen.read_bytes().startswith(baslik),
                              f"GTK/WebKit did not download {uzanti}")
                        if uzanti == "-front.png":
                            assert sha256(indirilen.read_bytes()).hexdigest() == onizleme_hash, "Download differs from the template preview"
                    js("document.querySelector('#qsl-studio header button').click()")
                    bekle(lambda: js("!document.querySelector('#qsl-studio')"), "QSL Studio did not close after download")
                    js("document.querySelector('.qsl-durum-ac').click()")
                    bekle(lambda: js("document.querySelector('#qsl-durum select[name=giden]')?.value === 'bekliyor'"),
                          "Downloading cards must leave the outgoing status pending")
                    js("document.querySelector('#qsl-durum summary').click()")
                    assert js("document.querySelector('#qsl-durum details textarea').value.startsWith('Subject: QSL')"), "English draft is missing"
                    js("const dil = document.querySelector('#qsl-durum details select'); dil.value = 'tr'; dil.dispatchEvent(new Event('change'));")
                    assert js("document.querySelector('#qsl-durum details textarea').value.startsWith('Konu: QSL')"), "Turkish draft is missing"
                    js("const giden = document.querySelector('#qsl-durum select[name=giden]'); giden.value = 'gonderildi'; giden.dispatchEvent(new Event('change'));")
                    js("document.querySelector('#qsl-durum input[name=gonderim_tarihi]').value = '2026-05-02'; document.querySelector('#qsl-durum form').requestSubmit()")
                    bekle(lambda: js("document.querySelector('.qsl-durum-ac')?.textContent === 'Outgoing: SentIncoming: Pending'"),
                          "Outgoing status did not update independently")
                    js("const filtre = document.querySelector('.qsl-filtreler select[name=gelen]'); filtre.value = 'alindi'; filtre.dispatchEvent(new Event('change'));")
                    bekle(lambda: js("document.querySelector('[data-p=defter] .bos')?.textContent === 'No contacts match the selected QSL statuses.'"),
                          "Incoming status filter did not exclude the pending contact")
                    assert defter.qsl_durumu_al(1)["gonderim_tarihi"] == "2026-05-02"

                    js("const filtre = document.querySelector('.qsl-filtreler select[name=gelen]'); filtre.value = ''; filtre.dispatchEvent(new Event('change'));")
                    js("document.querySelector('.adif-ac').click()")
                    js("""
                        const adi = '<CALL:6>TA3ABC<QSO_DATE:8>20260412<TIME_ON:4>1500<FREQ:5>145.5<MODE:2>FM<EOR>';
                        const dosyalar = new DataTransfer();
                        dosyalar.items.add(new File([adi + adi + '<CALL:6>TA4ABC<EOR>'], 'test.adi'));
                        const dosya = document.querySelector('#adif-aktar input[type=file]');
                        dosya.files = dosyalar.files;
                        dosya.dispatchEvent(new Event('change'));
                    """)
                    bekle(lambda: js("document.querySelectorAll('#adif-aktar tbody tr').length === 3"),
                          "ADIF preview did not show all three records")
                    assert js("document.querySelector('#adif-aktar footer .ana').disabled"), "ADIF import should require a selection"
                    assert len(defter.liste("qso")) == 1, "ADIF preview modified the logbook"
                    js("document.querySelector('#adif-aktar tbody input[type=checkbox]').click()")
                    js("document.querySelector('#adif-aktar footer .ana').click()")
                    bekle(lambda: js("document.querySelector('#adif-aktar [role=status]')?.textContent.startsWith('1 added')"),
                          lambda: "ADIF import did not finish: " + str(js("document.querySelector('#adif-aktar [role=status]')?.textContent")))
                    assert {q["cagri"] for q in defter.liste("qso")} == {"TA1ABC", "TA3ABC"}
                    assert len(list(Path(data).glob("defter-adif-oncesi-*.db"))) == 1
                    js("document.querySelector('#adif-aktar header button').click()")
                    bekle(lambda: js("!document.querySelector('#adif-aktar') && document.querySelector('[data-p=defter] tbody')?.textContent.includes('TA3ABC')"),
                          "Imported contact did not appear in the logbook")
                    assert js("document.querySelector('[data-p=defter] form').elements.mhz.value === ''"), "The logbook must not prefill a frequency"
                    js("""
                        const form = document.querySelector('[data-p=defter] form');
                        form.elements.cagri.value = 'TA4ABC';
                        form.elements.yayilim.value = 'ECH';
                        form.elements.grid.value = 'kn91ua';
                        form.requestSubmit();
                    """)
                    bekle(lambda: js("document.querySelector('[data-p=defter] tbody')?.textContent.includes('EchoLink')"),
                          "A frequency-free internet contact did not appear in the logbook")
                    js("""
                        const form = document.querySelector('[data-p=defter] form');
                        form.elements.cagri.value = 'TA5ABC';
                        form.elements.yayilim.value = 'SAT';
                        form.elements.yayilim.dispatchEvent(new Event('change', { bubbles: true }));
                        form.elements.uydu_adi.value = 'ISS';
                        form.elements.alis_mhz.value = '145.8';
                        form.elements.mod.value = 'FT4';
                        form.requestSubmit();
                    """)
                    bekle(lambda: js("document.querySelector('[data-p=defter] tbody')?.textContent.includes('RX 145.8 MHz')"),
                          "A receive-only satellite contact did not appear in the logbook")
                    kayitlar = {q["cagri"]: q for q in defter.liste("qso")}
                    assert kayitlar["TA4ABC"]["mhz"] is None and kayitlar["TA4ABC"]["grid"] == "KN91UA"
                    uydu = kayitlar["TA5ABC"]
                    assert uydu["mhz"] is None and uydu["alis_mhz"] == 145.8 and uydu["mod"] == "FT4"
                    assert (uydu["uydu_adi"], uydu["yayilim"]) == ("ISS", "SAT"), uydu

                    js("document.querySelector('.wsjtx-ac').click()")
                    bekle(lambda: js("document.querySelector('#wsjtx fieldset')?.disabled === false"),
                          "WSJT-X settings did not load")
                    assert not js("document.querySelector('#wsjtx input[name=etkin]').checked")
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soket:
                        soket.bind(("127.0.0.1", 0))
                        port = soket.getsockname()[1]
                    js(f"""
                        const form = document.querySelector('#wsjtx form');
                        form.elements.etkin.checked = true;
                        form.elements.port.value = '{port}';
                        form.requestSubmit();
                    """)
                    bekle(lambda: js(f"document.querySelector('#wsjtx [role=status]')?.textContent.includes('127.0.0.1:{port}')"),
                          lambda: "WSJT-X listener did not start: " + str(js("document.querySelector('#wsjtx [role=status]')?.textContent")))
                    adi = b"<CALL:6>TA6ABC<QSO_DATE:8>20260412<TIME_ON:4>1500<FREQ:6>14.074<MODE:3>FT8<EOR>"
                    istemci = b"WSJT-X GTK test"
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as gonderen:
                        for tur in (2, 12):
                            paket = pack(">4I", 0xADBCCBDA, 2, tur, len(istemci)) + istemci + pack(">I", len(adi)) + adi
                            gonderen.sendto(paket, ("127.0.0.1", port))
                    bekle(lambda: js("document.querySelector('#wsjtx .wsjtx-kayitlar li')?.textContent.includes('TA6ABC')"),
                          "WSJT-X logged UDP contact did not appear in review")
                    assert js("document.querySelectorAll('#wsjtx .wsjtx-kayitlar li').length") == 1
                    assert len(defter.liste("qso")) == 4, "WSJT-X wrote a contact before approval"
                    js("document.querySelector('#wsjtx .wsjtx-kayitlar .ana').click()")
                    bekle(lambda: js("document.querySelector('#wsjtx .wsjtx-mesaj')?.textContent === 'TA6ABC logged'"),
                          "Approved WSJT-X contact did not report success")
                    assert any(q["cagri"] == "TA6ABC" and q["mod"] == "FT8" for q in defter.liste("qso"))
                    js("document.querySelector('#wsjtx header button').click()")
                    bekle(lambda: js("!document.querySelector('#wsjtx')"), "WSJT-X dialog did not close")
                    sonuc.append("PASS GTK/WebKit QSL cards, template transfers and services, ADIF import, QSO forms, WSJT-X review, and shutdown")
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
