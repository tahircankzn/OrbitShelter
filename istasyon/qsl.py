"""Görüşme defterinden yerel, geçici QSL kartı üretimi için API."""
from base64 import b64decode, b64encode
from datetime import date
from hashlib import sha256
from json import dumps
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ayarlar import qsl_profil_dogrula
from .defter import QSO_EK_ALANLARI, QslDurumDegisti
from .qsl_sablon import gorsel_ac, kart_boyutu, kartlar, pdf, png
from .qsl_sakla import ISTEK_BAYT, Gorsel, Sablon, SablonDegisti, SablonDeposu, Surum
from .qsl_yerlesim import Yerlesim, duzeni_ac, varsayilanlar

ONBELLEK_YOK = {"Cache-Control": "no-store"}
SABLON_BICIMI = "orbit-qsl-template-1"
SABLON_DOSYA_HATASI = "QSL şablon dosyası geçersiz veya biçim sürümü desteklenmiyor"
Giden = Literal["bekliyor", "gonderildi", "istenmedi"]
Gelen = Literal["bekliyor", "alindi", "istenmedi"]


class KartIstegi(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    kayit: str = Field(pattern=r"^[0-9a-f]{64}$")
    onayli_cagri: str = Field(min_length=1, max_length=20)
    dil: Literal["tr", "en"]
    profil: dict[str, str] | None = None
    on: Gorsel = ""
    arka: Gorsel = ""
    yerlesim: Yerlesim | None = None
    onizleme_yuzu: Literal["on", "arka"] | None = None


class SablonIstegi(KartIstegi):
    yerlesim: Yerlesim
    sablon_surum: Surum | None


class SablonDosyasi(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    bicim: Literal["orbit-qsl-template-1"]
    sablon: Sablon


class DurumIstegi(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    surum: Surum
    giden: Giden
    gelen: Gelen
    gonderim_tarihi: str = Field(default="", max_length=10)
    alim_tarihi: str = Field(default="", max_length=10)
    notlar: str = Field(default="", max_length=500)

    def dogrula(self):
        for tarih, tamamlandi in ((self.gonderim_tarihi, self.giden == "gonderildi"),
                                   (self.alim_tarihi, self.gelen == "alindi")):
            if not tarih:
                continue
            if not tamamlandi:
                raise ValueError("QSL tarihi yalnız gönderilen veya alınan karta eklenebilir")
            try:
                gun = date.fromisoformat(tarih)
            except ValueError:
                raise ValueError("QSL tarihi geçersiz") from None
            if gun.isoformat() != tarih or gun.year < 1930:
                raise ValueError("QSL tarihi geçersiz")
        return {**self.model_dump(), "notlar": self.notlar.strip()}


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


def _json_dogrula(model, ham, mesaj):
    try:
        return model.model_validate_json(ham)
    except ValidationError as exc:
        if any("yerlesim" in hata["loc"] for hata in exc.errors(include_input=False, include_context=False)):
            mesaj = "QSL şablon alanları geçersiz veya kart sınırlarının dışında"
        raise HTTPException(400, mesaj) from None


def _tasinabilir_dogrula(sablon):
    duzeni_ac(sablon.yerlesim)
    kart_boyutu(_gorsel(sablon.on), _gorsel(sablon.arka))


def yonlendirici(ayar, defter, klasor):
    r = APIRouter(prefix="/api/qsl")
    depo = SablonDeposu(klasor)

    def kaynak(kimlik):
        qso = defter.qso_al(kimlik)
        if qso is None:
            raise HTTPException(404, "Kayıt yok")
        a = ayar.al()
        cagri = a["cagri"]
        profil = a["qsl_profil"]
        return qso, cagri, profil if profil.get("cagri") == cagri else {}

    @r.get("/durumlar")
    def durum_listesi(giden: Giden | None = None, gelen: Gelen | None = None):
        return JSONResponse(defter.qsl_listesi(giden, gelen), headers=ONBELLEK_YOK)

    @r.get("/{kimlik}/durum")
    def durum_al(kimlik: int = Path(ge=1, le=2**63 - 1)):
        durum = defter.qsl_durumu_al(kimlik)
        if durum is None:
            raise HTTPException(404, "Kayıt yok")
        return JSONResponse(durum, headers=ONBELLEK_YOK)

    @r.put("/{kimlik}/durum")
    def durum_yaz(d: DurumIstegi, kimlik: int = Path(ge=1, le=2**63 - 1)):
        try:
            surum = defter.qsl_durumu_yaz(kimlik, d.dogrula())
        except QslDurumDegisti as exc:
            raise HTTPException(409, str(exc)) from None
        if surum is None:
            raise HTTPException(404, "Kayıt yok")
        return JSONResponse({"surum": surum}, headers=ONBELLEK_YOK)

    @r.get("/sablon")
    def sablon_al():
        kayit = depo.al()
        return JSONResponse({"surum": kayit.surum if kayit else None,
                             "sablon": kayit.sablon.model_dump() if kayit else None,
                             "varsayilan": varsayilanlar(), "dosya_siniri": ISTEK_BAYT}, headers=ONBELLEK_YOK)

    @r.get("/{kimlik}")
    def hazirla(kimlik: int = Path(ge=1, le=2**63 - 1)):
        qso, cagri, profil = kaynak(kimlik)
        # Notlar ve diğer ayarlar kart oluşturma ekranına gerekmez.
        bilgi = {k: qso[k] for k in ("cagri", "utc", "mhz", "mod", "rst_g", "rst_a", "ad", "yer")}
        bilgi.update({k: qso[k] for k in QSO_EK_ALANLARI if qso[k] not in (None, "") and (k != "ortam" or qso[k] != "rf")})
        return JSONResponse({"qso": bilgi, "kayit": _parmak_izi(qso), "cagri": cagri, "profil": profil},
                            headers=ONBELLEK_YOK)

    def dogrula_ve_uret(kimlik, ham, model):
        d = _json_dogrula(model, ham, "QSL kart isteği geçersiz")
        qso, cagri, profil = kaynak(kimlik)
        if d.kayit != _parmak_izi(qso):
            raise HTTPException(409, "Görüşme kaydı değişti. QSL Studio’yu yeniden açın.")
        if cagri != d.onayli_cagri:
            raise HTTPException(409, "Operatör çağrısı değişti. QSL Studio’yu yeniden açın.")
        if d.profil is not None:
            profil = qsl_profil_dogrula({**d.profil, "cagri": cagri})
        resimler = kartlar(qso, cagri, profil, d.dil, _gorsel(d.on), _gorsel(d.arka), d.yerlesim)
        return d, resimler

    async def govde(istek, json_hatasi="QSL kart isteği JSON olmalı", boyut_hatasi="QSL kart isteği çok büyük"):
        if istek.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, json_hatasi)
        ham = bytearray()
        async for parca in istek.stream():
            if len(ham) + len(parca) > ISTEK_BAYT:
                raise HTTPException(413, boyut_hatasi)
            ham.extend(parca)
        return ham

    async def sablon_govdesi(istek):
        return await govde(istek, "QSL şablon dosyası JSON olmalı", "QSL şablon dosyası çok büyük")

    def ice_aktar(ham):
        dosya = _json_dogrula(SablonDosyasi, ham, SABLON_DOSYA_HATASI)
        _tasinabilir_dogrula(dosya.sablon)
        return JSONResponse(dosya.sablon.model_dump(), headers=ONBELLEK_YOK)

    def disa_aktar(ham):
        sablon = _json_dogrula(Sablon, ham, SABLON_DOSYA_HATASI)
        _tasinabilir_dogrula(sablon)
        dosya = SablonDosyasi(bicim=SABLON_BICIMI, sablon=sablon)
        return JSONResponse(dosya.model_dump(), headers=ONBELLEK_YOK)

    @r.post("/sablon/ice-aktar")
    async def sablon_ice_aktar(istek: Request):
        return await run_in_threadpool(ice_aktar, await sablon_govdesi(istek))

    @r.post("/sablon/disa-aktar")
    async def sablon_disa_aktar(istek: Request):
        return await run_in_threadpool(disa_aktar, await sablon_govdesi(istek))

    def cikti(kimlik, ham):
        d, (on, arka) = dogrula_ve_uret(kimlik, ham, KartIstegi)
        yuzler = {"on": on, "arka": arka}
        if d.onizleme_yuzu:
            yuz = d.onizleme_yuzu
            return JSONResponse({yuz: b64encode(png(yuzler[yuz])).decode("ascii")}, headers=ONBELLEK_YOK)
        dosyalar = {k: b64encode(png(resim)).decode("ascii") for k, resim in yuzler.items()}
        dosyalar["pdf"] = b64encode(pdf((on, arka))).decode("ascii")
        return JSONResponse(dosyalar, headers=ONBELLEK_YOK)

    def sablon_yaz(kimlik, ham):
        d, _ = dogrula_ve_uret(kimlik, ham, SablonIstegi)
        try:
            surum = depo.kaydet(d.sablon_surum, Sablon(yerlesim=d.yerlesim, on=d.on, arka=d.arka))
        except SablonDegisti as exc:
            raise HTTPException(409, str(exc)) from None
        return JSONResponse({"surum": surum}, headers=ONBELLEK_YOK)

    @r.post("/{kimlik}")
    async def olustur(istek: Request, kimlik: int = Path(ge=1, le=2**63 - 1)):
        return await run_in_threadpool(cikti, kimlik, await govde(istek))

    @r.put("/{kimlik}/sablon")
    async def sablon_kaydet(istek: Request, kimlik: int = Path(ge=1, le=2**63 - 1)):
        return await run_in_threadpool(sablon_yaz, kimlik, await govde(istek))

    return r
