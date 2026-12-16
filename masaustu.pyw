"""Masaüstü uygulaması. Windows’ta pencere kapatılınca tepside çalışır; Linux’ta uygulama kapanır.

    masaustu.pyw             pencereyle aç (zaten açıksa penceresini öne getirir)
    masaustu.pyw --tepsi     pencere açmadan başlat (Windows açılışı için)
    masaustu.pyw --kisayol   Windows masaüstüne / Linux uygulama menüsüne kısayol ekle
    masaustu.pyw --kapat     çalışan programı kapat
"""
import ctypes
import logging
import locale
import os
import sys
import threading
import time

os.chdir(os.path.dirname(os.path.abspath(__file__)))
from istasyon import kisayol  # noqa: E402
from istasyon.ayarlar import VERI  # noqa: E402

WIN = os.name == "nt"
LINUX = sys.platform.startswith("linux")
os.makedirs(VERI, exist_ok=True)
if WIN:     # görev çubuğunda diğer Python programlarıyla karışmasın
    try:
        kisayol.kimlik_yaz()
    except OSError:
        pass
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(kisayol.KIMLIK)
if sys.stdout is None:      # pythonw altında konsol yok
    gunluk = os.path.join(VERI, "gunluk.log")
    try:
        if os.path.getsize(gunluk) > 1_000_000:
            os.replace(gunluk, gunluk + ".eski")
    except OSError:
        pass
    sys.stdout = sys.stderr = open(gunluk, "a", encoding="utf-8", buffering=1)
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

from istasyon import baglanti  # noqa: E402

SIMGE = os.path.abspath("arayuz/simge.ico")
TR = {"ac": "Aç", "yok": "Yaklaşan geçiş yok", "ses": "Sesli alarm", "baslat": "Windows ile başlat", "tarayici": "Tarayıcıda aç", "cik": "Çıkış",
      "ad": "OrbitShelter", "gizli": "Arka planda çalışıyorum, geçişleri haber veririm. Kapatmak için bu simgeye sağ tıkla, Çıkış."}
EN = {"ac": "Open", "yok": "No upcoming pass", "ses": "Sound alarm", "baslat": "Start with Windows", "tarayici": "Open in browser", "cik": "Exit",
      "ad": "OrbitShelter", "gizli": "Still running in the background to announce passes. To exit, right-click this icon."}


def main():
    arg = sys.argv[1:]
    if "--kisayol" in arg:
        return kisayol.linux_masaustu() if LINUX else kisayol.masaustu()
    if "--kapat" in arg:
        return baglanti.acik_olana(VERI, "kapat", 2)
    if LINUX and "--tepsi" in arg:
        raise SystemExit("Linux: --tepsi henüz desteklenmiyor / background tray mode is not supported yet.")
    kilit = baglanti.tek_ornek(VERI)
    if kilit is None:
        if WIN:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        baglanti.acik_olana(VERI)
        return

    import webview

    from istasyon import acilis
    from istasyon.ayarlar import KOK, Ayarlar

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    tepsi_modu = "--tepsi" in arg
    ilk = Ayarlar(VERI).al()
    ilk_dil = ilk["dil"] or sistem_dili()
    zemin = "#0f1215" if ilk.get("tema") == "klasik" else "#0b0d0c"
    if LINUX:
        # GNOME/Wayland'de tepsiye güvenme: pencereyi kapatmak uygulamadan çıkar.
        S = kur(webview, gizli=False, zemin=zemin, tepsili=False)
        try:
            webview.start(gui="gtk")
        finally:
            kapat(S)
        return
    if tepsi_modu:          # Windows açılışında sessizce: açılış penceresi yok, sunucu hemen kurulur
        S = kur(webview, gizli=True, zemin=zemin)
        webview.start(icon=SIMGE)
    else:
        try:
            icerik = acilis.html_uret(acilis.logo_oku(KOK), ilk_dil, ilk.get("tema", ""), ilk.get("cagri", ""))
        except OSError:
            icerik = "<body style='background:#0b0d0c'></body>"
        en, boy = 560, 360
        x, y = ortala(webview, en, boy)
        acilis_p = webview.create_window("OrbitShelter", html=icerik, width=en, height=boy, x=x, y=y, frameless=True, on_top=True,
                                         resizable=False, easy_drag=True, background_color=zemin)
        S = {}
        webview.start(lambda: baslat(webview, acilis_p, acilis.ADIM.get(ilk_dil, acilis.ADIM["tr"]), S, zemin), icon=SIMGE)
    kapat(S)


def sistem_dili():
    if WIN:
        return "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en"
    dil = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or locale.getlocale()[0] or ""
    return "tr" if dil.lower().startswith("tr") else "en"


def ortala(webview, en, boy):
    """Ana ekranın ortası (görev çubuğu hariç çalışma alanı)."""
    if WIN:
        try:
            class R(ctypes.Structure):
                _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
            r = R()
            ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)     # SPI_GETWORKAREA
            olcek = ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100
            return int(r.l / olcek + ((r.r - r.l) / olcek - en) / 2), int(r.t / olcek + ((r.b - r.t) / olcek - boy) / 2)
        except Exception:
            pass
    try:
        e = webview.screens[0]
        return e.x + (e.width - en) // 2, e.y + (e.height - boy) // 2
    except Exception:
        return None, None


def baslat(webview, acilis_p, metin, S, zemin):
    """Açılış penceresi ekrandayken sunucuyu kurar, geçişleri önceden hesaplar, ana pencereyi hazır olunca gösterir."""
    t0 = time.time()

    def adim(anahtar, yuzde):
        try:
            acilis_p.evaluate_js(f"adim({metin[anahtar]!r},{yuzde})")
        except Exception:
            pass
    try:
        adim("sunucu", 12)
        S.update(kur(webview, gizli=True, zemin=zemin, adim=adim))
        adim("arayuz", 82)
        yuklendi = threading.Event()
        S["pencere"].events.loaded += lambda: yuklendi.set()
        yuklendi.wait(15)
        time.sleep(0.5)         # harita karoları ve ilk çizim
        adim("hazir", 100)
        time.sleep(max(0.0, 1.8 - (time.time() - t0)))      # açılış en az ~1,8 sn görünsün, göz kırpmasın
        S["goster"]()
    except Exception:
        logging.exception("Açılış başarısız")
    finally:
        try:
            acilis_p.destroy()
        except Exception:
            pass


def kur(webview, gizli, zemin, adim=lambda *_: None, tepsili=True):
    """Sunucu, ana pencere, tepsi simgesi ve alarm. Ana pencere gizli oluşturulur."""
    import uvicorn
    if tepsili:
        import pystray
        from PIL import Image

    from istasyon import bildirim as yeni_bildirim
    from istasyon.alarm import Alarm
    from istasyon.sunucu import olustur
    from istasyon.uydular import UYDULAR

    try:
        os.remove(os.path.join(VERI, "port.txt"))       # önceki açılıştan kalan
    except FileNotFoundError:
        pass
    app = olustur()
    app.state.masaustu = True
    soket = baglanti.yuva()
    port = soket.getsockname()[1]
    adres = f"http://{baglanti.ADRES}:{port}"
    sunucu = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=2))
    is_parcasi = threading.Thread(target=lambda: sunucu.run(sockets=[soket]), daemon=True)
    is_parcasi.start()
    for _ in range(100):
        if sunucu.started:
            break
        time.sleep(0.1)
    if not sunucu.started:
        sunucu.should_exit = True
        is_parcasi.join(2)
        soket.close()
        raise RuntimeError("Yerel sunucu başlatılamadı")
    adim("yorunge", 35)
    try:        # geçişleri önceden hesapla: arayüz açılınca liste beklemeden gelsin
        adim("gecis", 55)
        app.state.gecisler()
    except Exception:
        logging.warning("Geçişler önceden hesaplanamadı", exc_info=True)

    def dil():
        d = app.state.ayar.al()["dil"]
        return d or sistem_dili()

    def m(k):
        return (TR if dil() == "tr" else EN)[k]

    pencere = webview.create_window("OrbitShelter", adres, width=1400, height=860, min_size=(1000, 640),
                                    background_color=zemin, hidden=gizli)
    cikiyor, soylendi, buyuk = threading.Event(), threading.Event(), threading.Event()

    def goster(*_):
        pencere.show()
        if not buyuk.is_set():      # ilk gösterişte tam ekran (büyütülmüş); sonra kullanıcının seçimine dokunma
            buyuk.set()
            pencere.maximize()
        if WIN:
            h = pencere.native.Handle.ToInt64()
            u = ctypes.windll.user32
            if u.IsIconic(ctypes.c_void_p(h)):
                u.ShowWindow(ctypes.c_void_p(h), 9)     # SW_RESTORE; büyütülmüş pencereye dokunulmaz
            u.SetForegroundWindow(ctypes.c_void_p(h))

    def bildir(metin, sesli=False):
        if LINUX:
            try:
                yeni_bildirim.linux_goster(m("ad"), metin)
            except Exception:
                logging.warning("Linux bildirimi gösterilemedi", exc_info=True)
            if sesli:
                try:
                    yeni_bildirim.linux_ses()
                except Exception:
                    logging.warning("Linux alarm sesi çalınamadı", exc_info=True)
            return
        try:
            try:
                yeni_bildirim.goster(m("ad"), metin, goster)
            except Exception:       # bileşen yoksa tepsinin eski tip balonu
                logging.warning("Windows bildirimi gösterilemedi", exc_info=True)
                eski_bildirim(metin)
        except Exception:
            logging.exception("Bildirim gösterilemedi")
        if sesli and WIN:
            import winsound
            for _ in range(3):
                winsound.Beep(880, 200)
                time.sleep(0.06)

    def eski_bildirim(metin):
        if WIN:     # NIIF_NOSOUND: ses yalnız yukarıdan, ayara göre
            from pystray._util import win32
            tepsi._message(win32.NIM_MODIFY, win32.NIF_INFO, szInfo=metin, szInfoTitle=m("ad"), dwInfoFlags=0x10)
        else:
            tepsi.notify(metin, m("ad"))

    def kapanirken():
        if not tepsili:
            cikiyor.set()
            return True
        # Windows kapanırken engel olma (SM_SHUTTINGDOWN)
        if cikiyor.is_set() or (WIN and ctypes.windll.user32.GetSystemMetrics(0x2000)):
            return True
        pencere.hide()
        if not soylendi.is_set():
            soylendi.set()
            threading.Thread(target=bildir, args=(m("gizli"),), daemon=True).start()
        return False

    def cik(*_):
        cikiyor.set()
        if tepsi is not None:
            tepsi.stop()
        pencere.destroy()

    def ses_degis(*_):
        app.state.ayar.guncelle({"alarm_ses": not app.state.ayar.al()["alarm_ses"]})

    def siradaki(*_):
        g = alarm.siradaki()
        if not g:
            return m("yok")
        bugun = time.localtime(g["bas"])[:3] == time.localtime()[:3]
        return f"{UYDULAR[g['norad']]['ad']}  {time.strftime('%H:%M' if bugun else '%d.%m %H:%M', time.localtime(g['bas']))}  {g['el']:.0f}°"

    def tarayici(*_):
        import webbrowser
        webbrowser.open(adres)

    pencere.events.closing += kapanirken
    app.state.pencere = lambda istek: threading.Thread(target=cik if istek == "kapat" else goster, daemon=True).start()
    alarm = Alarm(app.state.gecisler, app.state.ayar.al, {n: u["ad"] for n, u in UYDULAR.items()}, bildir, dil)
    tepsi = None
    if tepsili:
        oge = pystray.MenuItem
        tepsi = pystray.Icon("YerIstasyonu", Image.open(SIMGE), "OrbitShelter", pystray.Menu(
            oge(lambda _: m("ac"), goster, default=True), oge(siradaki, None, enabled=False), pystray.Menu.SEPARATOR,
            oge(lambda _: m("ses"), ses_degis, checked=lambda _: app.state.ayar.al()["alarm_ses"]),
            oge(lambda _: m("baslat"), lambda *_: kisayol.acilista_yaz(not kisayol.acilista()), checked=lambda _: kisayol.acilista(), visible=WIN),
            oge(lambda _: m("tarayici"), tarayici), pystray.Menu.SEPARATOR, oge(lambda _: m("cik"), cik)))

        def tazele():
            onceki = None
            while not cikiyor.wait(10):
                try:
                    yeni = (siradaki(), dil(), app.state.ayar.al()["alarm_ses"])
                    if yeni != onceki:      # yalnız değişince: açık menü elinden alınmasın
                        onceki = yeni
                        tepsi.title = f"{m('ad')}\n{yeni[0]}"
                        tepsi.update_menu()
                except Exception:
                    logging.exception("Tepsi menüsü yenilenemedi")

        tepsi.run_detached()
        threading.Thread(target=tazele, daemon=True).start()
    baglanti.port_yaz(VERI, port)
    threading.Thread(target=alarm.surekli, args=(cikiyor,), daemon=True).start()

    def ucak_bekci():
        """Yenişehir'e inen ya da oradan kalkan uçakta haber ver: telsizi açmak için zaman kalsın."""
        from istasyon.havalimani import UYARI
        duyuruldu = {}      # hex -> (hareket, zaman)
        while not cikiyor.wait(10):
            try:
                a = app.state.ayar.al()
                if not a["ucak_uyari"] or app.state.alici.mod == "kapali":
                    continue
                an = time.time()
                for u in app.state.alici.durum()["ucaklar"]:
                    h = (u.get("meydan") or {}).get("hareket")
                    eski = duyuruldu.get(u["hex"])
                    if not h or (eski and eski[0] == h and an - eski[1] < 1800):
                        continue
                    duyuruldu[u["hex"]] = (h, an)
                    ad = u.get("cagri") or u["hex"].upper()
                    irt, km = round(u["irtifa_ft"] / 100) * 100, round(u.get("km", 0))
                    fr = ", ".join(f"{f:.3f}" for f, _ in UYARI["frekans"][:2])
                    if dil() == "tr":
                        metin = (f"{ad} Yenişehir'e iniyor: {irt} ft, {km} km. Telsiz: {fr} (AM)" if h == "iniyor"
                                 else f"{ad} Yenişehir'den kalktı: {irt} ft. Telsiz: {fr} (AM)")
                    else:
                        metin = (f"{ad} is landing at Yenişehir: {irt} ft, {km} km. Radio: {fr} (AM)" if h == "iniyor"
                                 else f"{ad} departed Yenişehir: {irt} ft. Radio: {fr} (AM)")
                    saat = time.localtime().tm_hour
                    bildir(metin, sesli=a["alarm_ses"] and not (a["gece_sessiz"] and (saat >= 23 or saat < 8)))
                for k in [k for k, v in duyuruldu.items() if an - v[1] > 3600]:
                    del duyuruldu[k]
            except Exception:
                logging.exception("Uçak uyarısı denetlenemedi")

    threading.Thread(target=ucak_bekci, daemon=True).start()
    return {"pencere": pencere, "goster": goster, "cikiyor": cikiyor, "tepsi": tepsi, "sunucu": sunucu, "is": is_parcasi}


def kapat(S):
    """Arayüz döngüsü bitti: tepsiyi kaldır, sunucuyu düzgün kapat (çalışan uçak çözücüsü de kapansın)."""
    if S.get("cikiyor"):
        S["cikiyor"].set()
    if S.get("tepsi"):
        S["tepsi"].stop()
    if S.get("sunucu"):
        S["sunucu"].should_exit = True
        S["is"].join(8)
    if WIN:
        os._exit(0)
    try:
        os.remove(os.path.join(VERI, "port.txt"))
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Program başlatılamadı")
        raise
