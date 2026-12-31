"""Kullanıcının tek tek onayladığı QRZ Logbook, eQSL ve LoTW gönderimleri."""
import json
import os
import re
import secrets
import subprocess
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs

import httpx
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .ayarlar import CAGRI_RE
from .baglanti import BASLIK
from .defter import adif_alanlari, adif_belgesi, adif_satiri
from .surum import SURUM

SERVISLER = ("qrz", "eqsl", "lotw")
QRZ_URL = "https://logbook.qrz.com/api"
EQSL_URL = "https://www.eqsl.cc/qslcard/ImportADIF.cfm"
ORTAK_ALANLAR = ("CALL", "STATION_CALLSIGN", "QSO_DATE", "TIME_ON", "BAND", "FREQ", "BAND_RX", "FREQ_RX",
                 "MODE", "SUBMODE", "PROP_MODE", "SAT_NAME")
ESKI_ONIZLEME = "Göndermek için yeni bir önizleme oluşturun."


def servis_adif(qso, servis, cagri, eqsl_qth):
    if qso["mhz"] is None:
        raise ValueError("Gönderim için kayıtlı bir TX frekansı gerekli.")
    if qso["yayilim"] == "SAT" and not qso["uydu_adi"]:
        raise ValueError("Uydu görüşmesini göndermek için uydu adı gerekli.")
    if servis == "lotw" and qso["ortam"] != "rf":
        raise ValueError("LoTW gönderimi için bir RF görüşmesi seçin.")
    if servis == "eqsl" and (len(qso["cagri"]) > 13 or len(qso["uydu_adi"]) > 15):
        raise ValueError("eQSL çağrı işareti veya uydu adı sınırı aşıldı.")

    alanlar = adif_alanlari(qso, cagri)
    secilen = {ad: alanlar[ad] for ad in ORTAK_ALANLAR}
    if servis in ("qrz", "eqsl"):
        for ad in ("RST_SENT", "RST_RCVD"):
            rapor = alanlar[ad]
            if rapor and (servis != "eqsl" or len(rapor) <= 8):
                secilen[ad] = rapor
    if eqsl_qth:
        secilen["APP_EQSL_QTH_NICKNAME"] = eqsl_qth
    satir = adif_satiri(secilen) + "<EOR>"
    return satir if servis == "qrz" else adif_belgesi([satir])


def _qrz_yaniti(kod, metin):
    alanlar = parse_qs(metin, max_num_fields=64)
    sonuc = alanlar.get("RESULT", [])
    if kod in (401, 403) or sonuc == ["AUTH"]:
        return "yetki"
    if kod != 200:
        return "belirsiz"
    if sonuc == ["OK"] and alanlar.get("COUNT") == ["1"]:
        return "kabul"
    if sonuc == ["FAIL"]:
        neden = " ".join(alanlar.get("REASON", [])).lower()
        return "yinelenen" if "duplicate" in neden else "reddedildi"
    return "belirsiz"


def _eqsl_yaniti(kod, metin):
    if kod != 200 or not re.search(r"<!--\s*Reply form? eQSL\.cc ADIF Real-time Interface\s*-->", metin, re.I):
        return "belirsiz"
    # HTML'den gelen sağlayıcı mesajları ekrana taşınmaz; yalnız bilinen sonuçlar eşlenir.
    satirlar = unescape(re.sub(r"<[^>]*>", "\n", metin))
    if re.search(r"^\s*Error:\s*(No match|Multiple accounts match) on eQSL_User/eQSL_Pswd\b",
                 satirlar, re.I | re.M):
        return "hesap"
    if re.search(r"^\s*Error:", satirlar, re.I | re.M):
        return "reddedildi"
    sayilar = re.findall(r"^\s*Result:\s*([01]) out of 1 records added\b", satirlar, re.I | re.M)
    if sayilar == ["1"]:
        return "kabul"
    if sayilar == ["0"]:
        return "yinelenen" if re.search(r"^\s*Warning:[^\n]*Bad record:\s*Duplicate\b", satirlar, re.I | re.M) else "reddedildi"
    return "belirsiz"


def _http_gonder(servis, adi, cagri, parola):
    if servis == "qrz":
        url, veri, dosyalar, yanit = QRZ_URL, {"KEY": parola, "ACTION": "INSERT", "ADIF": adi}, None, _qrz_yaniti
    else:
        url, veri, yanit = EQSL_URL, {"EQSL_USER": cagri, "EQSL_PSWD": parola}, _eqsl_yaniti
        dosyalar = {"Filename": ("orbitshelter.adi", adi.encode("ascii"), "text/plain")}
    try:
        with httpx.Client(timeout=12, follow_redirects=False, trust_env=False,
                          headers={"User-Agent": f"OrbitShelter/{SURUM}"}) as istemci:
            with istemci.stream("POST", url, data=veri, files=dosyalar) as cevap:
                ham = bytearray()
                # Normal yanıt tek kayıtta birkaç KB olur. Hata ve yönlendirmeye otomatik tekrar yapılmaz.
                for parca in cevap.iter_bytes(chunk_size=8192):
                    ham.extend(parca)
                    if len(ham) > 64 * 1024:
                        return "belirsiz"
                return yanit(cevap.status_code, ham.decode("utf-8", errors="replace").strip())
    except (httpx.HTTPError, ValueError):
        return "belirsiz"


def _tqsl_yolu():
    ad = "tqsl.exe" if os.name == "nt" else "tqsl"
    dizinler = []
    if os.name == "nt":
        for degisken in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            if dizin := os.environ.get(degisken):
                dizinler.append(Path(dizin) / "TrustedQSL")
    dizinler.extend(Path(dizin) for dizin in os.get_exec_path() if dizin)
    return next((str(yol) for dizin in dizinler if dizin.is_absolute()
                 and (yol := dizin / ad).is_file() and os.access(yol, os.X_OK)), None)


def _lotw_gonder(adi, konum, calistirilabilir):
    try:
        with TemporaryDirectory(prefix="orbitshelter-lotw-") as gecici:
            dosya = Path(gecici) / "orbitshelter.adi"
            dosya.write_bytes(adi.encode("ascii"))
            islem = subprocess.run([calistirilabilir, "-x", "-d", "-a", "compliant", "-f", "report",
                                    "-l", konum, "-u", str(dosya)],
                                   cwd=gecici, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, timeout=90, check=False)
    except subprocess.TimeoutExpired:
        return "belirsiz"
    except OSError:
        return "tqsl_hata"
    # TQSL'in hem işlem kodunu hem de belgelenen sonuç satırını doğrula.
    sonuclar = re.findall(rb"Final Status:[^\r\n]*\((\d+)\)\s*$", islem.stderr, re.M)
    kod = islem.returncode
    if not sonuclar or int(sonuclar[-1]) != kod:
        return "belirsiz" if kod == 0 else "tqsl_hata"
    return {0: "kabul", 1: "iptal", 2: "reddedildi", 3: "belirsiz", 8: "atlandi", 9: "belirsiz",
            11: "belirsiz", 14: "yinelenen"}.get(kod, "tqsl_hata")


@dataclass(frozen=True)
class Onizleme:
    kimlik: int
    servis: str
    cagri: str
    eqsl_qth: str
    adi: str
    bitis: float


def _kisa_metin(d, ad, sinir):
    deger = d.get(ad, "")
    if not isinstance(deger, str) or len(deger) > sinir or (deger and not deger.isprintable()):
        raise ValueError("Gönderim bilgileri geçersiz.")
    return deger


def yonlendirici(defter, ayar, cevrimici):
    router = APIRouter(prefix="/api/qsl-servis")
    kilit = Lock()
    gonderim = Lock()
    onizlemeler = {}

    @router.get("")
    def durum():
        return {"cagri": ayar.al()["cagri"], "cevrimici": cevrimici, "tqsl": bool(_tqsl_yolu())}

    @router.post("/onizleme/{kimlik}")
    def onizle(kimlik: int, d: dict):
        servis = d.get("servis")
        if servis not in SERVISLER:
            raise ValueError("Bilinmeyen QSL servisi.")
        cagri = _kisa_metin(d, "cagri", 20).strip().upper()
        if not CAGRI_RE.fullmatch(cagri):
            raise ValueError("Görüşmede kullandığınız çağrı işaretini girin.")
        eqsl_qth = _kisa_metin(d, "eqsl_qth", 80).strip() if servis == "eqsl" else ""
        if not eqsl_qth.isascii() or any(c in eqsl_qth for c in "<>"):
            raise ValueError("eQSL QTH takma adı yazdırılabilir ASCII olmalı ve < > içermemeli.")
        qso = defter.qso_al(kimlik)
        if qso is None:
            raise HTTPException(404, "Görüşme bulunamadı.")
        adi = servis_adif(qso, servis, cagri, eqsl_qth)
        simdi = monotonic()
        belirtec = secrets.token_urlsafe(24)
        with kilit:
            for eski in [k for k, v in onizlemeler.items() if v.bitis <= simdi]:
                del onizlemeler[eski]
            if len(onizlemeler) >= 64:
                del onizlemeler[next(iter(onizlemeler))]
            onizlemeler[belirtec] = Onizleme(kimlik, servis, cagri, eqsl_qth, adi, simdi + 600)
        ozet = {alan: qso[alan] for alan in ("cagri", "utc", "ortam", "yayilim", "uydu_adi", "mhz", "alis_mhz", "mod")}
        return {"belirtec": belirtec, "adif": adi, "qso": ozet}

    def onayli_gonder(d):
        belirtec = _kisa_metin(d, "belirtec", 64)
        with kilit:
            kayit = onizlemeler.get(belirtec)
            if kayit is None or kayit.bitis <= monotonic():
                raise HTTPException(409, ESKI_ONIZLEME)
            qso = defter.qso_al(kayit.kimlik)
            try:
                guncel = servis_adif(qso, kayit.servis, kayit.cagri, kayit.eqsl_qth) if qso else None
            except ValueError:
                guncel = None
            if guncel != kayit.adi:
                del onizlemeler[belirtec]
                raise HTTPException(409, "Görüşme değişti. Göndermek için yeni bir önizleme oluşturun.")

            if kayit.servis == "lotw":
                konum = _kisa_metin(d, "konum", 120).strip()
                if not konum or konum.startswith(("-", "/")):
                    raise ValueError("Geçerli bir TQSL istasyon konumu girin.")
                tqsl = _tqsl_yolu()
                if not tqsl:
                    raise HTTPException(409, "TQSL bulunamadı. ADIF dosyasını indirip TQSL’de açın.")
            else:
                parola = _kisa_metin(d, "parola", 512)
                if kayit.servis == "qrz":
                    ham = parola.strip().replace("-", "")
                    if not re.fullmatch("[A-Za-z0-9]{16}", ham):
                        raise ValueError("Geçerli bir QRZ Logbook API anahtarı girin.")
                    parola = "-".join(ham[i:i + 4] for i in range(0, 16, 4))
                elif not parola:
                    raise ValueError("eQSL parolasını girin.")

            if not gonderim.acquire(blocking=False):
                raise HTTPException(409, "Başka bir gönderim sürüyor.")
            del onizlemeler[belirtec]

        try:
            if kayit.servis == "lotw":
                sonuc = _lotw_gonder(kayit.adi, konum, tqsl)
            else:
                sonuc = _http_gonder(kayit.servis, kayit.adi, kayit.cagri, parola)
            return {"sonuc": sonuc}
        finally:
            gonderim.release()

    @router.post("/gonder")
    async def gonder(istek: Request):
        if not cevrimici:
            raise HTTPException(403, "Çevrimdışı modda QSL servisine gönderilemez.")
        if istek.headers.get(BASLIK) != "1" or istek.headers.get("sec-fetch-site") not in (None, "same-origin"):
            raise HTTPException(403)
        if istek.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415)
        ham = bytearray()
        async for parca in istek.stream():
            if len(ham) + len(parca) > 4096:
                raise HTTPException(413, "Gönderim bilgileri geçersiz.")
            ham.extend(parca)
        try:
            d = json.loads(ham)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Gönderim bilgileri geçersiz.") from None
        if not isinstance(d, dict) or d.get("onay") is not True:
            raise HTTPException(400, "Gönderim için açık onay gerekli.")
        return await run_in_threadpool(onayli_gonder, d)

    return router
