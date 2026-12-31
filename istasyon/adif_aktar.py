"""Yerel ADI önizleme ve seçmeli, işlemsel defter içe aktarımı."""
import logging
import re
import sqlite3
from base64 import b64decode
from binascii import Error as Base64Hatasi
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, time
from hashlib import sha256

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from .defter import ADIF_ALTMODLAR, INTERNET_YAYILIMLARI, QSO_EK_ALANLARI, bant, qso_dogrula

DOSYA_BAYT = 5 * 1024 * 1024
DOSYA_BASE64 = (DOSYA_BAYT + 2) // 3 * 4
KAYIT_SINIRI = 10_000
ETIKET = re.compile(r"<([A-Z][A-Z0-9_]{0,63})(?::([0-9]+)(?::[A-Z])?)?>", re.IGNORECASE | re.ASCII)
KONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
FREKANS = re.compile(r"\+?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
OZEL_ALANLAR = {"CALL", "QSO_DATE", "TIME_ON", "FREQ", "FREQ_RX", "BAND", "BAND_RX", "MODE", "SUBMODE", "QSO_COMPLETE",
                "GRIDSQUARE", "GRIDSQUARE_EXT", "PROP_MODE", "SAT_NAME", "QSL_SENT", "QSL_RCVD", "QSLSDATE", "QSLRDATE"}
METIN_ALANLARI = {"RST_SENT": ("rst_g", 10), "RST_RCVD": ("rst_a", 10), "NAME": ("ad", 120),
                  "QTH": ("yer", 120), "COMMENT": ("notlar", 500)}
QSO_ANAHTARLARI = ("cagri", "utc", "mhz", "mod", "rst_g", "rst_a", "ad", "yer", "notlar", *QSO_EK_ALANLARI)
QSL_ANAHTARLARI = ("qsl_giden", "qsl_gelen", "gonderim_tarihi", "alim_tarihi")
GIDEN = {"Y": "gonderildi", "N": "istenmedi", "I": "istenmedi", "R": "bekliyor", "Q": "bekliyor", "": "bekliyor"}
GELEN = {"Y": "alindi", "V": "alindi", "I": "istenmedi", "N": "bekliyor", "R": "bekliyor", "": "bekliyor"}


class OnizlemeIstegi(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    dosya: str = Field(min_length=1)


class AktarimIstegi(OnizlemeIstegi):
    parmak_izi: str = Field(pattern=r"^[0-9a-f]{64}$")
    secimler: list[int] = Field(min_length=1, max_length=KAYIT_SINIRI)


@dataclass
class Satir:
    no: int
    cagri: str
    durum: str = "gecerli"
    neden: str = ""
    qso: dict | None = None
    qsl: dict = field(default_factory=dict)
    atlanan: list[str] = field(default_factory=list)


def _tarih(deger, hata):
    try:
        if not re.fullmatch(r"[0-9]{8}", deger):
            raise ValueError
        gun = date.fromisoformat(deger)
        if gun.year < 1930:
            raise ValueError
    except ValueError:
        raise ValueError(hata) from None
    return gun.isoformat()


def _utc(alanlar):
    gun = _tarih(alanlar.get("QSO_DATE", ""), "QSO_DATE eksik veya geçersiz.")
    saat = alanlar.get("TIME_ON", "")
    try:
        if not re.fullmatch(r"[0-9]{4}(?:[0-9]{2})?", saat):
            raise ValueError
        saat = time(int(saat[:2]), int(saat[2:4]), int(saat[4:] or "0"))
    except ValueError:
        raise ValueError("TIME_ON eksik veya geçersiz.") from None
    return f"{gun}T{saat.isoformat()}Z"


def _qsl(alanlar, atlanan):
    giden, gelen = (alanlar.get(k, "").upper() for k in ("QSL_SENT", "QSL_RCVD"))
    if giden not in GIDEN or gelen not in GELEN:
        raise ValueError("ADIF QSL durumu geçersiz.")
    if giden in {"I", "Q", "R"}:
        atlanan.add("QSL_SENT")
    if gelen in {"R", "V"}:
        atlanan.add("QSL_RCVD")

    sonuc = {"qsl_giden": GIDEN[giden], "qsl_gelen": GELEN[gelen]}
    for alan, anahtar, tamam in (("QSLSDATE", "gonderim_tarihi", giden == "Y"),
                                 ("QSLRDATE", "alim_tarihi", gelen in {"Y", "V"})):
        deger = alanlar.get(alan, "")
        sonuc[anahtar] = ""
        if deger:
            if tamam:
                sonuc[anahtar] = _tarih(deger, "ADIF QSL tarihi geçersiz.")
            else:
                atlanan.add(alan)
    return sonuc


def _qso_ayrintilari(alanlar, atlanan):
    gonder, alis = (alanlar.get(k, "") for k in ("FREQ", "FREQ_RX"))
    if any(f and not FREKANS.fullmatch(f) for f in (gonder, alis)):
        raise ValueError("FREQ veya FREQ_RX değeri geçersiz.")
    grid, uzanti = (alanlar.get(k, "") for k in ("GRIDSQUARE", "GRIDSQUARE_EXT"))
    if uzanti and (len(grid) != 8 or len(uzanti) < 2):
        raise ValueError("Maidenhead karesi geçersiz")
    if len(uzanti) > 4:
        atlanan.add("GRIDSQUARE_EXT")
    yayilim = alanlar.get("PROP_MODE", "").upper()
    if yayilim and yayilim not in INTERNET_YAYILIMLARI | {"SAT"}:
        atlanan.add("PROP_MODE")
        yayilim = ""
    return {"mhz": gonder, "alis_mhz": alis, "grid": grid + uzanti[:4], "yayilim": yayilim,
            "ortam": "internet" if yayilim in INTERNET_YAYILIMLARI else "rf",
            "uydu_adi": alanlar.get("SAT_NAME", "")}


def _satir(no, alanlar, hata):
    satir = Satir(no, alanlar.get("CALL", "")[:20])
    try:
        if hata:
            raise ValueError(hata)
        if alanlar.get("QSO_COMPLETE", "").upper() not in ("", "Y"):
            raise ValueError("Görüşme tamamlanmış olarak işaretlenmemiş.")
        if len(alanlar.get("CALL", "")) > 20:
            raise ValueError("Karşı istasyonun çağrı işareti geçersiz")
        atlanan = {ad for ad, deger in alanlar.items() if deger and ad not in OZEL_ALANLAR and ad not in METIN_ALANLARI}
        mod, alt = (alanlar.get(k, "").upper() for k in ("MODE", "SUBMODE"))
        if ADIF_ALTMODLAR.get(alt) == (mod, alt):
            mod, alt = alt, ""
        if mod == "SSB" and alt in {"USB", "LSB"}:
            atlanan.add("SUBMODE")
            alt = ""
        if alt:
            raise ValueError("Mod veya alt mod defterde desteklenmiyor.")
        metinler = {}
        for alan, (anahtar, sinir) in METIN_ALANLARI.items():
            deger = alanlar.get(alan, "")
            if len(deger) > sinir:
                raise ValueError("Bir metin alanı defterin uzunluk sınırını aşıyor.")
            metinler[anahtar] = deger
        qso = qso_dogrula({"cagri": satir.cagri, "utc": _utc(alanlar), "mod": mod, **metinler,
                           **_qso_ayrintilari(alanlar, atlanan)})
        for alan, anahtar in (("BAND", "mhz"), ("BAND_RX", "alis_mhz")):
            if alanlar.get(alan) and alanlar[alan].lower() != bant(qso[anahtar]):
                atlanan.add(alan)
        qsl = _qsl(alanlar, atlanan)
    except ValueError as exc:
        satir.durum, satir.neden = "gecersiz", str(exc)
        return satir

    satir.cagri, satir.qso, satir.qsl = qso["cagri"], qso, qsl
    satir.atlanan = sorted(atlanan)
    return satir


def _utf16_alan_bitisi(metin, bas, uzunluk):
    """Qt, alan boyunu Unicode kod noktaları yerine UTF-16 birimleriyle yazar."""
    while uzunluk > 0 and bas < len(metin):
        uzunluk -= 2 if ord(metin[bas]) > 0xFFFF else 1
        bas += 1
    return bas if uzunluk == 0 else None


def oku(metin, *, utf16_uzunluk=False):
    """Alan içindeki ayraçları uzunlukla atla, kayıt sınırlarını EOR ile izle."""
    satirlar, alanlar = [], {}
    konum, hata, baslik_bitti = 0, "", False

    def kaydi_bitir():
        if len(satirlar) >= KAYIT_SINIRI:
            raise ValueError("Bir ADIF dosyasında en fazla 10.000 kayıt olabilir.")
        satirlar.append(_satir(len(satirlar) + 1, alanlar, hata))
        alanlar.clear()

    metin = metin.removeprefix("\ufeff")
    utf16_uzunluk = utf16_uzunluk and not metin.isascii()
    if KONTROL.search(metin) or metin.lstrip().upper().startswith(("<?XML", "<ADX>")):
        raise ValueError("Bir ADI (.adi veya .adif) dosyası seçin.")
    while (bas := metin.find("<", konum)) != -1:
        eslesme = ETIKET.match(metin, bas)
        if not eslesme:
            hata = "ADIF etiketi veya alan uzunluğu geçersiz."
            konum = bas + 1
            continue
        ad, uzunluk = eslesme.groups()
        ad = ad.upper()
        konum = eslesme.end()
        if uzunluk is None:
            if ad == "EOR":
                kaydi_bitir()
                hata, baslik_bitti = "", True
            elif ad == "EOH" and not baslik_bitti and not (OZEL_ALANLAR & alanlar.keys()):
                alanlar.clear()
                hata, baslik_bitti = "", True
            else:
                hata = "ADIF etiketi veya alan uzunluğu geçersiz."
            continue
        basamak = uzunluk.lstrip("0") or "0"
        if len(basamak) > len(str(DOSYA_BAYT)):
            hata = "ADIF alan verisi dosya sonunda kesilmiş."
            break
        uzunluk = int(basamak)
        bitis = _utf16_alan_bitisi(metin, konum, uzunluk) if utf16_uzunluk else konum + uzunluk
        if bitis is None or bitis > len(metin):
            hata = "ADIF alan verisi dosya sonunda kesilmiş."
            break
        if ad in alanlar or ad in {"EOH", "EOR"}:
            hata = "ADIF kaydında yinelenen veya geçersiz etiket var."
        else:
            alanlar[ad] = metin[konum:bitis].strip()
        konum = bitis
    if alanlar or hata:
        hata = hata or "ADIF kaydında EOR bitiş etiketi eksik."
        kaydi_bitir()
    if not satirlar and not baslik_bitti:
        raise ValueError("Bir ADI (.adi veya .adif) dosyası seçin.")
    return satirlar


def _anahtar(qso):
    # Birçok dışa aktarım TIME_ON alanına saniye yazmaz. Aynı dakika içinde farklı veriyi çakışma say.
    return qso["cagri"].upper(), qso["utc"][:16]


def kayit_imzasi(qso, qsl):
    return tuple(qso[k] if qso[k] is not None else "" for k in QSO_ANAHTARLARI) + tuple(qsl[k] or "" for k in QSL_ANAHTARLARI)


def siniflandir(db, defter, satirlar):
    adaylar, mevcut = defaultdict(set), defaultdict(set)
    for s in satirlar:
        if s.qso is not None:
            adaylar[_anahtar(s.qso)].add(kayit_imzasi(s.qso, s.qsl))
    if not adaylar:
        return
    for q in defter._qsl_kayitlari(db):
        anahtar = _anahtar(q)
        if anahtar in adaylar:
            mevcut[anahtar].add(kayit_imzasi(q, q))

    gorulen = set()
    for s in satirlar:
        if s.qso is None:
            continue
        anahtar, imza = _anahtar(s.qso), kayit_imzasi(s.qso, s.qsl)
        if imza in mevcut[anahtar]:
            s.durum, s.neden = "yinelenen", "Aynı kayıt defterde var."
        elif mevcut[anahtar]:
            s.durum, s.neden = "cakisma", "Defterde aynı çağrı ve UTC dakikasında farklı bir kayıt var."
        elif len(adaylar[anahtar]) > 1:
            s.durum, s.neden = "cakisma", "Dosyada aynı çağrı ve UTC dakikasında farklı kayıtlar var."
        elif imza in gorulen:
            s.durum, s.neden = "yinelenen", "Aynı kayıt dosyada daha önce görünüyor."
        gorulen.add(imza)


def _dosya_oku(istek):
    if len(istek.dosya) > DOSYA_BASE64:
        raise HTTPException(413, "ADIF dosyası 5 MiB sınırını aşıyor.")
    try:
        ham = b64decode(istek.dosya, validate=True)
        if len(ham) > DOSYA_BAYT:
            raise HTTPException(413, "ADIF dosyası 5 MiB sınırını aşıyor.")
        return ham.decode("utf-8-sig"), sha256(ham).hexdigest()
    except (Base64Hatasi, UnicodeError):
        raise ValueError("ADIF dosyası ASCII veya UTF-8 olmalı.") from None


def _onizle(defter, istek):
    metin, parmak_izi = _dosya_oku(istek)
    satirlar = oku(metin)
    with defter._db() as db:
        siniflandir(db, defter, satirlar)
    return {"parmak_izi": parmak_izi, "sayilar": Counter(s.durum for s in satirlar), "satirlar": [asdict(s) for s in satirlar]}


def kaydi_ekle(db, defter, satir):
    """Doğrulanmış ADIF kaydını ve QSL durumunu aynı işlem içinde ekle."""
    kimlik = defter._ekle(db, "qso", satir.qso)
    db.execute("""
        UPDATE qsl_details SET giden = :qsl_giden, gelen = :qsl_gelen,
            gonderim_tarihi = :gonderim_tarihi, alim_tarihi = :alim_tarihi
        WHERE qso_id = :kimlik
    """, {**satir.qsl, "kimlik": kimlik})
    return kimlik


def _kaydet(defter, istek):
    metin, parmak_izi = _dosya_oku(istek)
    if parmak_izi != istek.parmak_izi:
        raise HTTPException(409, "Dosya değişti. ADIF önizlemesini yenileyin.")
    satirlar = oku(metin)
    secimler = set(istek.secimler)
    if min(secimler) < 1 or max(secimler) > len(satirlar):
        raise ValueError("ADIF kayıt seçimi geçersiz.")
    secilenler = [s for s in satirlar if s.no in secimler]
    if any(s.durum == "gecersiz" for s in secilenler):
        raise ValueError("Geçersiz ADIF kayıtları içe aktarılamaz.")

    with defter._db() as db:
        db.execute("BEGIN IMMEDIATE")
        siniflandir(db, defter, satirlar)
        if any(s.durum == "cakisma" for s in secilenler):
            raise HTTPException(409, "Seçilen ADIF kayıtları çakışıyor. Önizlemeyi yenileyin.")
        yeniler = [s for s in secilenler if s.durum == "gecerli"]
        yedek = None
        if yeniler:
            try:
                yedek = defter._yedekle("adif-oncesi")
            except (OSError, RuntimeError, sqlite3.Error) as exc:
                logging.exception("ADIF öncesi defter yedeği alınamadı")
                raise HTTPException(500, "Defter yedeği alınamadı. ADIF aktarılmadı.") from exc
        for s in yeniler:
            kaydi_ekle(db, defter, s)
    return {"eklenen": len(yeniler), "yinelenen": len(secilenler) - len(yeniler), "yedek": yedek}


def yonlendirici(defter):
    r = APIRouter(prefix="/api/defter/adif")

    async def istek_oku(istek, model):
        if istek.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "ADIF isteği JSON olmalı.")
        ham = bytearray()
        async for parca in istek.stream():
            if len(ham) + len(parca) > DOSYA_BASE64 + 100_000:
                raise HTTPException(413, "ADIF dosyası 5 MiB sınırını aşıyor.")
            ham.extend(parca)
        try:
            return model.model_validate_json(ham)
        except ValidationError:
            raise ValueError("ADIF isteği geçersiz.") from None

    @r.post("/onizle")
    async def onizle(istek: Request):
        veri = await istek_oku(istek, OnizlemeIstegi)
        sonuc = await run_in_threadpool(_onizle, defter, veri)
        return JSONResponse(sonuc, headers={"Cache-Control": "no-store"})

    @r.post("/aktar")
    async def aktar(istek: Request):
        veri = await istek_oku(istek, AktarimIstegi)
        try:
            sonuc = await run_in_threadpool(_kaydet, defter, veri)
        except sqlite3.Error as exc:
            logging.exception("ADIF deftere kaydedilemedi")
            raise HTTPException(500, "ADIF deftere kaydedilemedi.") from exc
        return JSONResponse(sonuc, headers={"Cache-Control": "no-store"})

    return r
