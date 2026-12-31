"""Yerel web sunucusu. Yalnız bu bilgisayardan erişilir (127.0.0.1)."""
import logging
import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from serial.tools import list_ports
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import adif_aktar, adsb, ais, aprs, bandplan, canlisstv, havalimani, otokanal, qsl, qsl_servis, sstv, telsiz, tropo, wsjtx, yorunge
from .ayarlar import KOK, VERI, Ayarlar
from .baglanti import BASLIK
from .defter import MODLAR, Defter, adif
from .duzeltme import Duzeltme
from .ilerleme import Ilerleme, hesapla
from .roleler import RoleListesi
from .ses import SesKayit
from .uydular import UYDULAR, TleDeposu

from .surum import SURUM  # noqa: E402


def olustur(klasor=VERI, cevrimici=True):
    ayar, defter, tle = Ayarlar(klasor), Defter(klasor), TleDeposu(klasor)
    wsjtx_alici = wsjtx.WsjtX(ayar, defter)

    def konum():
        a = ayar.al()
        return None if a["enlem"] is None else (a["enlem"], a["boylam"])

    alici = adsb.UcakAlici(klasor, konum)
    roleler = RoleListesi(klasor)
    aprs_alici = aprs.AprsAlici()
    radyo = telsiz.Telsiz()
    tropo_tahmin = tropo.Tropo()
    gemi = ais.GemiAlici(konum, lambda: ayar.al()["ais_anahtar"])
    duzeltme, ses, ilerleme = Duzeltme(klasor), SesKayit(klasor), Ilerleme(klasor)
    kapaniyor = threading.Event()
    onbellek = {"uydu": (None, {}), "gecis": (None, []), "hafta": (None, [])}

    sstv_klasor = os.path.join(klasor, "sstv")
    canli_sstv = canlisstv.CanliSstv(sstv_klasor)

    def sstv_ara(ad):
        """Biten otomatik kayıtta SSTV resmi var mı (ISS etkinliklerinde kendiliğinden çıkar)."""
        try:
            y = ses.yol(ad)
            if y:
                for r in sstv.coz(y, sstv_klasor):
                    logging.info("SSTV resmi çözüldü: %s", r["ad"])
        except Exception:
            logging.exception("SSTV çözülemedi")

    def oto_kayit():
        onceki = None
        while not kapaniyor.wait(2):
            try:
                a = ayar.al()
                if a["oto_kayit"] or ses.ad:
                    oto = ses.oto
                    ses.bak(gecisler() if a["oto_kayit"] else [], a, {n: u["ad"] for n, u in UYDULAR.items()})
                    if oto and not ses.ad:
                        threading.Thread(target=sstv_ara, args=(onceki,), daemon=True).start()
                onceki = ses.ad or onceki
            except Exception:
                logging.exception("Otomatik kayıt denetimi başarısız")

    @asynccontextmanager
    async def yasam(_):
        if cevrimici:
            tle.surekli_yenile()
            threading.Thread(target=oto_kayit, daemon=True).start()
            if ayar.al()["ucak_mod"] != "kapali":     # son seçilen uçak modu
                try:
                    alici.sec(ayar.al()["ucak_mod"])
                except ValueError:
                    logging.warning("Uçak modu geri yüklenemedi", exc_info=True)
            if ayar.al()["gemi_mod"] == "internet":
                try:
                    gemi.sec("internet")
                except ValueError:
                    logging.warning("Gemi modu geri yüklenemedi", exc_info=True)
        await run_in_threadpool(wsjtx_alici.baslat)
        try:
            yield
        finally:
            await run_in_threadpool(wsjtx_alici.kapat)
            canli_sstv.dur()
            kapaniyor.set()
            ses.dur()
            aprs_alici.dur()
            radyo.dur()
            gemi.kapat()
            alici.kapat()

    app = FastAPI(title="Yer istasyonu", version=SURUM, lifespan=yasam, docs_url=None, redoc_url=None)
    # başka bir sitenin DNS hilesiyle yerel sunucuya ulaşmasını engeller
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def onbellek_yok(istek, sonraki):
        """Arayüz dosyaları her açılışta doğrulansın: güncellemeden sonra eski JS/CSS kalmasın."""
        cevap = await sonraki(istek)
        if not istek.url.path.startswith("/api/"):
            cevap.headers["Cache-Control"] = "no-cache"
        return cevap

    @app.exception_handler(ValueError)
    async def deger_hatasi(_, e):
        return JSONResponse({"detail": str(e)}, status_code=400)

    def uydular():
        surum = (tle.surum, duzeltme.surum)
        if onbellek["uydu"][0] != surum:
            kayit = tle.al()
            onbellek["uydu"] = (surum, {n: yorunge.uydu(duzeltme.uygula(n, k["l1"]), k["l2"], UYDULAR[n]["ad"])
                                        for n, k in kayit.items() if n in UYDULAR})
        return onbellek["uydu"][1]

    def yer(a):
        return None if a["enlem"] is None else yorunge.gozlemci(a)

    @app.get("/api/durum")
    def durum():
        a, kayit = ayar.al(), tle.al()
        return {"surum": SURUM, "ayar": a, "modlar": MODLAR, "masaustu": app.state.masaustu,
                "lokator": None if a["enlem"] is None else yorunge.lokator(a["enlem"], a["boylam"]),
                "uydular": {n: {**u, "tle_t": kayit.get(n, {}).get("t"),
                            "duzeltme": duzeltme.fark(n, kayit[n]["l1"]) if n in kayit else 0} for n, u in UYDULAR.items()},
                "tle_hata": {str(k): v for k, v in tle.hatalar.items()}}

    @app.put("/api/ayar")
    def ayar_yaz(d: dict):
        if "takip" in d and d["takip"] not in UYDULAR:
            raise ValueError("Bilinmeyen uydu")
        if any(n not in UYDULAR for n in d.get("alarm_uydular") or []):
            raise ValueError("Bilinmeyen uydu")
        if "wsjtx" in d:
            return wsjtx_alici.ayar_yaz(d)
        return ayar.guncelle(d)

    @app.get("/api/canli")
    def canli():
        y = yer(ayar.al())
        sonuc = {}
        for n, s in uydular().items():
            d = yorunge.anlik(s, y)
            if "hiz" in d:
                d["doppler"] = [round(yorunge.doppler(f["hz"], d["hiz"])) for f in UYDULAR[n]["inis"]]
            sonuc[n] = d
        return {"t": time.time(), "uydular": sonuc}

    @app.get("/api/iz/{norad}")
    def iz(norad: int):
        s = uydular().get(norad)
        if s is None:
            raise HTTPException(404, "Uydunun yörünge verisi yok")
        return {"once": yorunge.yer_izi(s, dk_once=45, dk_sonra=0), "sonra": yorunge.yer_izi(s)}

    @app.get("/api/gecisler")
    def gecisler():
        a = ayar.al()
        y = yer(a)
        if y is None:
            return []
        anahtar = (tle.surum, duzeltme.surum, a["enlem"], a["boylam"], a["rakim"], a["min_yukseklik"], int(time.time() // 300))
        if onbellek["gecis"][0] != anahtar:
            hepsi = [{"norad": n, **g} for n, s in uydular().items()
                     for g in yorunge.gecisler(s, y, min_el=a["min_yukseklik"])]
            onbellek["gecis"] = (anahtar, sorted(hepsi, key=lambda g: g["bas"]))
        simdi = time.time()
        return [g for g in onbellek["gecis"][1] if g["son"] > simdi]

    def izlenen_gecisler():
        a = ayar.al()
        return [g for g in gecisler() if g["norad"] in a["alarm_uydular"] or g["norad"] == a["takip"]]

    def duyulan(norad, hz):
        s, y = uydular().get(norad), yer(ayar.al())
        return None if s is None or y is None else yorunge.doppler(hz, yorunge.anlik(s, y)["hiz"])

    oto = otokanal.OtoKanal(radyo, UYDULAR, izlenen_gecisler, duyulan)

    # masaüstü programının kullandıkları
    app.state.ayar, app.state.gecisler, app.state.alici = ayar, gecisler, alici
    app.state.masaustu, app.state.pencere = False, None

    @app.post("/api/pencere")
    def pencere(istek: Request, d: dict):
        if BASLIK not in istek.headers or app.state.pencere is None:
            raise HTTPException(403)
        app.state.pencere(d.get("is"))
        return {"uygulama": "yer-istasyonu"}

    @app.get("/api/adsb")
    def adsb_durum():
        return alici.durum()

    @app.post("/api/adsb")
    def adsb_sec(d: dict):
        mod = d.get("mod")
        alici.sec(mod)
        ayar.guncelle({"ucak_mod": mod if mod in ("internet", "alici") else "kapali"})
        return alici.durum()

    @app.get("/api/gemiler")
    def gemi_durum():
        return gemi.durum()

    @app.post("/api/gemiler")
    def gemi_sec(d: dict):
        mod = d.get("mod")
        gemi.sec(mod)
        ayar.guncelle({"gemi_mod": "internet" if mod == "internet" else "kapali"})
        return gemi.durum()

    @app.get("/api/aprs")
    def aprs_durum():
        return aprs_alici.durum(konum())

    @app.post("/api/aprs")
    def aprs_yonet(d: dict):
        if d.get("is") == "basla":
            aprs_alici.basla(ayar.al()["mikrofon"])
        elif d.get("is") == "deneme":
            aprs_alici.deneme(konum())
        else:
            aprs_alici.dur()
        return aprs_alici.durum(konum())

    @app.post("/api/aprs/kayit")
    def aprs_kayit(d: dict):
        """Bir ses kaydındaki APRS paketlerini çözer, istasyon listesine ekler."""
        bulunan = aprs.dosya_coz(ses_yolu(str(d.get("ad") or "")))
        for r in bulunan:
            aprs_alici.ekle(r)
        return {"bulunan": len(bulunan)}

    @app.get("/api/tropo")
    def tropo_al():
        return tropo_tahmin.al(konum())

    @app.get("/api/bandplan")
    def bant_plani(mhz: float | None = None):
        return bandplan.sorgula(mhz) if mhz is not None else bandplan.tablo()

    @app.get("/api/havalimanlari")
    def havalimanlari():
        y = konum()
        liste = [{**h, "km": round(havalimani._km(*y, h["enlem"], h["boylam"])) if y else None} for h in havalimani.HAVALIMANLARI]
        return sorted(liste, key=lambda h: h["km"] if h["km"] is not None else 0)

    @app.get("/api/adsb/usb")
    def adsb_usb():
        return {"takili": adsb.usb_alici()}

    @app.get("/api/hafta")
    def hafta():
        """Cep kartı için 7 günlük geçişler."""
        a = ayar.al()
        y = yer(a)
        if y is None:
            return []
        anahtar = (tle.surum, duzeltme.surum, a["enlem"], a["boylam"], a["rakim"], a["min_yukseklik"], tuple(a["alarm_uydular"]),
                   int(time.time() // 3600))
        if onbellek["hafta"][0] != anahtar:     # 7 günlük hesap ~0,6 sn sürer; saatte bir yeter
            hepsi = [{"norad": n, **g} for n, s in uydular().items() if n in a["alarm_uydular"]
                     for g in yorunge.gecisler(s, y, saat=168, min_el=max(20, a["min_yukseklik"]))]
            onbellek["hafta"] = (anahtar, sorted(hepsi, key=lambda g: g["bas"]))
        simdi = time.time()
        return [g for g in onbellek["hafta"][1] if g["son"] > simdi]

    @app.post("/api/duzelt")
    def duzelt(d: dict):
        """Kullanıcı geçişin ortasını işaretledi: {norad, t}"""
        n, t = int(d["norad"]), float(d.get("t") or time.time())
        g = min((g for g in gecisler() if g["norad"] == n), key=lambda g: abs(g["tepe"] - t), default=None)
        k = tle.al().get(n)
        if g is None or k is None:
            raise ValueError("Bu uydunun yakın geçişi yok")
        onceki = duzeltme.fark(n, k["l1"])
        fark = duzeltme.ogren(n, k["l1"], t - g["tepe"])
        ilerleme.duzeltildi()
        return {"fark": fark, "onceki": onceki}

    @app.delete("/api/duzelt/{norad}")
    def duzelt_sil(norad: int):
        duzeltme.sil(norad)
        return {"tamam": True}

    @app.get("/api/ses")
    def ses_durum():
        return ses.durum()

    @app.get("/api/ses/liste")
    def ses_liste():
        return {"kayitlar": ses.liste(), "mikrofonlar": ses.aygitlar()}

    @app.post("/api/ses")
    def ses_yonet(d: dict):
        if d.get("is") == "basla":
            ses.basla(str(d.get("uydu") or ""), ayar.al()["mikrofon"])
        else:
            ses.dur()
        return ses.durum()

    def ses_yolu(ad):
        y = ses.yol(ad)
        if y is None:
            raise HTTPException(404, "Kayıt yok")
        return y

    @app.get("/api/ses/dosya/{ad}")
    def ses_dosya(ad: str):
        return FileResponse(ses_yolu(ad), media_type="audio/wav")

    @app.delete("/api/ses/dosya/{ad}")
    def ses_sil(ad: str):
        os.remove(ses_yolu(ad))
        return {"tamam": True}

    @app.get("/api/sstv/canli")
    def sstv_canli():
        return canli_sstv.durum()

    @app.post("/api/sstv/canli")
    def sstv_canli_yonet(d: dict):
        if d.get("is") in ("basla", "deneme"):
            canli_sstv.basla(ayar.al()["mikrofon"], deneme=d["is"] == "deneme")
        elif d.get("is") == "dur":
            canli_sstv.dur()
        else:
            raise ValueError("Bilinmeyen istek")
        return canli_sstv.durum()

    @app.get("/api/sstv/canli/resim")
    def sstv_canli_resim():
        b = canli_sstv.png()
        return Response(b, media_type="image/png", headers={"Cache-Control": "no-store"}) if b else Response(status_code=404)

    @app.post("/api/sstv/coz")
    def sstv_coz(d: dict):
        return {"resimler": sstv.coz(ses_yolu(str(d.get("ad") or "")), sstv_klasor)}

    @app.get("/api/sstv")
    def sstv_liste():
        return sstv.liste(sstv_klasor)

    def sstv_yolu(ad):
        y = os.path.join(sstv_klasor, ad)
        if not sstv.AD.fullmatch(ad) or not os.path.isfile(y):
            raise HTTPException(404, "Resim yok")
        return y

    @app.get("/api/sstv/dosya/{ad}")
    def sstv_dosya(ad: str):
        return FileResponse(sstv_yolu(ad), media_type="image/png")

    @app.delete("/api/sstv/dosya/{ad}")
    def sstv_sil(ad: str):
        os.remove(sstv_yolu(ad))
        return {"tamam": True}

    @app.get("/api/rozetler")
    def rozetler():
        return hesapla(ayar.al(), defter.liste("qso"), defter.liste("role"), ses.liste(), ilerleme.al())

    @app.post("/api/rozetler")
    def rozet_bak(d: dict):
        """Süren bir geçiş izlendiyse {norad} gönderilir; yeni kazanılan rozetler döner."""
        an = time.time()
        g = next((g for g in gecisler() if g["norad"] == d.get("norad") and g["bas"] <= an <= g["son"]), None)
        if g:
            ilerleme.izlendi(g, time.localtime(an).tm_hour < 5)
        return {"yeni": ilerleme.yeni_rozet(rozetler()["rozetler"])}

    @app.get("/api/roleler")
    def role_listesi():
        return roleler.al()

    @app.post("/api/roleler")
    def role_indir(d: dict):
        return roleler.indir()

    @app.get("/api/portlar")
    def portlar():
        return [{"port": p.device, "ad": p.description, "vid": p.vid, "pid": p.pid} for p in list_ports.comports()]

    @app.get("/api/telsiz")
    def telsiz_durum(kare: int = -1, kayit: int = -1):
        return {**radyo.durum(kare, kayit), "oto": oto.durum()}

    @app.get("/api/telsiz/kanallar")
    def telsiz_kanallar():
        """Son okunan liste; hiç okunmadıysa null."""
        return {"kanallar": radyo.kanallar}

    @app.post("/api/telsiz/kanallar")
    def telsiz_kanal_oku():
        return {"kanallar": radyo.kanal_oku()}

    @app.post("/api/telsiz")
    def telsiz_yonet(d: dict):
        if d.get("is") == "baglan":
            radyo.basla()
        elif d.get("is") == "tus":
            radyo.tus(str(d.get("tus")), d.get("uzun") is True)
        elif d.get("is") == "kanal":
            no = d.get("no")
            if not isinstance(no, int) or isinstance(no, bool):
                raise ValueError("Kanal numarası geçersiz")
            radyo.kanala_git(no)
        elif d.get("is") == "kilit_ac":
            radyo.kilidi_ac()
        elif d.get("is") == "kes":
            oto.kapat()
            radyo.dur()
        elif d.get("is") == "oto":
            if d.get("acik") is True:
                if konum() is None:
                    raise ValueError("Önce Ayarlar'dan konumunu gir")
                oto.ac()
            else:
                oto.kapat()
        else:
            raise ValueError("Bilinmeyen istek")
        return {**radyo.durum(), "oto": oto.durum()}

    @app.get("/api/defter.adi")
    def adif_indir():
        return Response(adif(defter.qsl_listesi(), ayar.al()["cagri"]), media_type="text/plain",
                        headers={"Content-Disposition": "attachment; filename=defter.adi"})

    app.include_router(adif_aktar.yonlendirici(defter))
    app.include_router(wsjtx.yonlendirici(wsjtx_alici))
    app.include_router(qsl_servis.yonlendirici(defter, ayar, cevrimici))

    @app.post("/api/role-csv")
    async def role_csv(istek: Request):
        # text/csv tarayıcıda ön kontrol gerektirir: yabancı bir site buraya sessizce veri gönderemez
        if not istek.headers.get("content-type", "").startswith("text/csv"):
            raise HTTPException(415, "text/csv bekleniyor")
        ham = await istek.body()
        if len(ham) > 1_000_000:
            raise ValueError("Dosya çok büyük")
        try:
            metin = ham.decode("utf-8")
        except UnicodeDecodeError:
            metin = ham.decode("cp1254")     # Excel'in Türkçe CSV'si
        return {"eklenen": defter.role_csv(metin)}

    def tablo(ad):
        if ad not in Defter.TABLO:
            raise HTTPException(404)
        return ad

    @app.get("/api/kayit/{ad}")
    def liste(ad: str):
        return defter.liste(tablo(ad))

    @app.post("/api/kayit/{ad}")
    def ekle(ad: str, d: dict):
        return {"id": defter.ekle(tablo(ad), d)}

    @app.put("/api/kayit/{ad}/{kimlik}")
    def degistir(ad: str, kimlik: int, d: dict):
        if not defter.degistir(tablo(ad), kimlik, d):
            raise HTTPException(404, "Kayıt yok")
        return {"tamam": True}

    @app.delete("/api/kayit/{ad}/{kimlik}")
    def sil(ad: str, kimlik: int):
        if not defter.sil(tablo(ad), kimlik):
            raise HTTPException(404, "Kayıt yok")
        return {"tamam": True}

    app.include_router(qsl.yonlendirici(ayar, defter, klasor))
    app.mount("/", StaticFiles(directory=os.path.join(KOK, "arayuz"), html=True))
    return app
