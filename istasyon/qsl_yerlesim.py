"""QSL şablonunun çözünürlükten bağımsız alanları ve doğrulaması."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Oran = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Boyut = Annotated[float, Field(ge=.02, le=1, allow_inf_nan=False)]


class Kutu(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    x: Oran
    y: Oran
    genislik: Boyut
    yukseklik: Boyut
    gorunur: bool = True

    @property
    def sinir(self):
        return self.x, self.y, round(self.x + self.genislik, 10), round(self.y + self.yukseklik, 10)

    @model_validator(mode="after")
    def kart_icinde(self):
        if max(self.sinir[2:]) > 1:
            raise ValueError("QSL alanı kart sınırlarının dışında")
        return self


class MetinAlani(Kutu):
    punto: Annotated[float, Field(ge=.01, le=.35, allow_inf_nan=False)]
    renk: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
    hiza: Literal["sol", "orta", "sag"] = "sol"


ACIK_RENK = "#f8f2e4"
VURGU_RENK = "#ffd080"


def _alan(x, y, genislik, yukseklik, punto, renk=ACIK_RENK):
    return MetinAlani(x=x, y=y, genislik=genislik, yukseklik=yukseklik, punto=punto, renk=renk)


ALANLAR = {
    "on_baslik": ("Kart başlığı", _alan(.08, .105, .44, .08, .035, VURGU_RENK)),
    "on_cagri": ("Operatör çağrısı", _alan(.08, .53, .84, .20, .194)),
    "on_ad": ("Operatör adı", _alan(.08, .74, .84, .07, .048)),
    "on_qth": ("Operatör QTH", _alan(.08, .83, .64, .07, .04)),
    "on_lokator": ("Locator", _alan(.75, .83, .17, .07, .04, VURGU_RENK)),
    "arka_baslik": ("Görüşme onayı", _alan(.08, .10, .84, .08, .037, VURGU_RENK)),
    "arka_cagrilar": ("Görüşme çağrıları", _alan(.08, .18, .84, .14, .083)),
    "arka_utc": ("UTC, frekans ve mod", _alan(.08, .33, .84, .08, .044)),
    **{f"arka_{k}": (etiket, _alan(.08, .44 + sira * .075, .505, .065, .04))
       for sira, (k, etiket) in enumerate((("rst", "RST raporları"), ("ad", "Karşı istasyon adı"),
                                        ("qth", "Karşı istasyon QTH"), ("cihaz", "Telsiz cihazı"),
                                        ("anten", "Anten"), ("guc", "Güç")))},
}
QR = Kutu(x=.61, y=.42, genislik=.31, yukseklik=.47)
KALIN_ALANLAR = {"on_baslik", "on_cagri", "arka_baslik", "arka_cagrilar"}
ARKA_AYRINTILAR = tuple(ALANLAR)[-6:]


class Yerlesim(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    alanlar: dict[str, MetinAlani] = Field(default_factory=dict, max_length=len(ALANLAR))
    qr: Kutu | None = None

    @model_validator(mode="after")
    def alanlar_biliniyor(self):
        if self.alanlar.keys() - ALANLAR.keys():
            raise ValueError("QSL şablon alanı geçersiz")
        return self


def _cakisir(bir, iki):
    ax, ay, bx, by = bir.sinir
    cx, cy, dx, dy = iki.sinir
    return max(ax, cx) < min(bx, dx) and max(ay, cy) < min(by, dy)


def duzeni_ac(yerlesim):
    alanlar = {k: alan for k, (_, alan) in ALANLAR.items()}
    qr = QR
    if yerlesim is not None:
        alanlar.update(yerlesim.alanlar)
        qr = yerlesim.qr or QR
        if qr.gorunur and any(k.startswith("arka_") and a.gorunur and _cakisir(a, qr) for k, a in alanlar.items()):
            raise ValueError("QSL QR alanı bir metin alanıyla çakışıyor")
    return alanlar, qr


def varsayilanlar():
    return {"alanlar": {k: alan.model_dump() for k, (_, alan) in ALANLAR.items()},
            "etiketler": {k: etiket for k, (etiket, _) in ALANLAR.items()}, "qr": QR.model_dump()}
