"""Görüşme defterinden yerel, geçici QSL kartı üretimi için API."""
from base64 import b64decode, b64encode
from hashlib import sha256
from json import dumps
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ayarlar import qsl_profil_dogrula
from .qsl_sablon import GORSEL_BAYT, gorsel_ac, kartlar, pdf, png

GORSEL_BASE64 = 4 * ((GORSEL_BAYT + 2) // 3)
ISTEK_BAYT = 2 * GORSEL_BASE64 + 4096
ONBELLEK_YOK = {"Cache-Control": "no-store"}


class KartIstegi(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    kayit: str = Field(pattern=r"^[0-9a-f]{64}$")
    onayli_cagri: str = Field(min_length=1, max_length=20)
    dil: Literal["tr", "en"]
    profil: dict[str, str] | None = None
    on: str = Field(default="", max_length=GORSEL_BASE64)
    arka: str = Field(default="", max_length=GORSEL_BASE64)


def _parmak_izi(qso):
    return sha256(dumps(qso, sort_keys=True).encode("utf-8")).hexdigest()


def _gorsel(kodlu):
    if not kodlu:
        return None
    try:
        ham = b64decode(kodlu, validate=True)
    except ValueError:
        raise ValueError("QSL görseli tek kareli PNG veya JPEG olmalı") from None
    return gorsel_ac(ham)


def _dosyalar(qso, cagri, profil, d):
    on, arka = kartlar(qso, cagri, profil, d.dil, _gorsel(d.on), _gorsel(d.arka))
    # Çıktıları tek seferde ver: önizleme ile indirilen PNG birebir aynı baytlardır.
    return JSONResponse({"on": b64encode(png(on)).decode("ascii"),
                         "arka": b64encode(png(arka)).decode("ascii"),
                         "pdf": b64encode(pdf((on, arka))).decode("ascii")}, headers=ONBELLEK_YOK)


def yonlendirici(ayar, defter):
    r = APIRouter(prefix="/api/qsl")

    def kaynak(kimlik):
        qso = defter.qso_al(kimlik)
        if qso is None:
            raise HTTPException(404, "Kayıt yok")
        a = ayar.al()
        cagri = a["cagri"]
        profil = a["qsl_profil"]
        return qso, cagri, profil if profil.get("cagri") == cagri else {}

    @r.get("/{kimlik}")
    def hazirla(kimlik: int = Path(ge=1, le=2**63 - 1)):
        qso, cagri, profil = kaynak(kimlik)
        # Notlar ve diğer ayarlar kart oluşturma ekranına gerekmez.
        bilgi = {k: qso[k] for k in ("cagri", "utc", "mhz", "mod", "rst_g", "rst_a", "ad", "yer")}
        return JSONResponse({"qso": bilgi, "kayit": _parmak_izi(qso), "cagri": cagri, "profil": profil},
                            headers=ONBELLEK_YOK)

    def uret(kimlik, ham):
        try:
            d = KartIstegi.model_validate_json(ham)
        except ValidationError:
            raise HTTPException(400, "QSL kart isteği geçersiz") from None
        qso, cagri, profil = kaynak(kimlik)
        if d.kayit != _parmak_izi(qso):
            raise HTTPException(409, "Görüşme kaydı değişti. QSL Studio’yu yeniden açın.")
        if cagri != d.onayli_cagri:
            raise HTTPException(409, "Operatör çağrısı değişti. QSL Studio’yu yeniden açın.")
        if d.profil is not None:
            profil = qsl_profil_dogrula({**d.profil, "cagri": cagri})
        return _dosyalar(qso, cagri, profil, d)

    @r.post("/{kimlik}")
    async def olustur(istek: Request, kimlik: int = Path(ge=1, le=2**63 - 1)):
        if istek.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "QSL kart isteği JSON olmalı")
        ham = bytearray()
        async for parca in istek.stream():
            if len(ham) + len(parca) > ISTEK_BAYT:
                raise HTTPException(413, "QSL kart isteği çok büyük")
            ham.extend(parca)
        return await run_in_threadpool(uret, kimlik, ham)

    return r
