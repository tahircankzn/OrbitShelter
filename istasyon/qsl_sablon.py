"""Önizleme ve dışa aktarma için aynı RGB kartları üretir."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from unicodedata import normalize

from PIL import Image, ImageDraw, ImageFont
from qrcode import QRCode
from qrcode.exceptions import DataOverflowError
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from .ayarlar import KOK
from .defter import mhz_metin
from .qsl_yerlesim import ACIK_RENK, ARKA_AYRINTILAR, KALIN_ALANLAR, QR, VURGU_RENK, duzeni_ac

BOYUT = (1500, 960)
DPI = 300
GORSEL_BAYT = 6 * 1024 * 1024
GORSEL_PIKSEL = 2_500_000
GORSEL_BICIMLERI = ("PNG", "JPEG")
FONT_KLASORU = Path(KOK) / "arayuz" / "varlik" / "qsl"
KART_RENK = "#13242e"


def gorsel_ac(ham):
    """Yalnız istek baytlarını aç; görüntü çözümlemeden önce boyutları denetle."""
    if len(ham) > GORSEL_BAYT:
        raise ValueError("QSL görseli 6 MiB sınırını aşıyor")
    try:
        with Image.open(BytesIO(ham), formats=GORSEL_BICIMLERI) as resim:
            en, boy = resim.size
            if not (480 <= en <= 2400 and 300 <= boy <= 2400) or en * boy > GORSEL_PIKSEL:
                raise ValueError("QSL görsel boyutları sınır dışında")
            if getattr(resim, "n_frames", 1) != 1:
                raise ValueError("QSL görseli tek kareli PNG veya JPEG olmalı")
            if "A" in resim.getbands() or "transparency" in resim.info:
                rgba = resim.convert("RGBA")
                zemin = Image.new("RGB", resim.size, "white")
                zemin.paste(rgba, mask=rgba.getchannel("A"))
                return zemin
            # Yeni görüntüye yalnız pikselleri kopyala. Kaynağın EXIF/ICC/XMP verisi taşınmaz.
            zemin = Image.new("RGB", resim.size)
            zemin.paste(resim.convert("RGB"))
            return zemin
    except Image.DecompressionBombError:
        raise ValueError("QSL görsel boyutları sınır dışında") from None
    except (OSError, SyntaxError):
        raise ValueError("QSL görseli tek kareli PNG veya JPEG olmalı") from None


@lru_cache(maxsize=2)
def _font_verisi(kalin):
    return (FONT_KLASORU / ("DejaVuSans-Bold.ttf" if kalin else "DejaVuSans.ttf")).read_bytes()


def _kutu(boyut, oranlar):
    en, boy = boyut
    x1, y1, x2, y2 = oranlar
    return round(x1 * en), round(y1 * boy), round(x2 * en), round(y2 * boy)


def _metin(ciz, boyut, metin, oranlar, olcek, *, kalin=False, renk=ACIK_RENK, hiza="sol"):
    if not metin:
        return
    # Eski defterdeki sekme ve satır sonları kartta normal boşlukla gösterilir.
    metin = normalize("NFC", " ".join(metin.split()))
    x1, y1, x2, y2 = _kutu(boyut, oranlar)
    mevcut = min(boyut)
    en_cok = max(10, int(mevcut * olcek))
    en_az = min(en_cok, max(10, int(mevcut * .012)))
    bulunan = None
    while en_az <= en_cok:
        punto = (en_az + en_cok) // 2
        # TR/EN yerleşiminde ölçüleri masaüstünün HarfBuzz/RAQM yükleme sırasından bağımsız tut.
        font = ImageFont.truetype(BytesIO(_font_verisi(kalin)), punto, layout_engine=ImageFont.Layout.BASIC)
        sol, ust, sag, alt = ciz.textbbox((0, 0), metin, font=font)
        if sag - sol <= x2 - x1 and alt - ust <= y2 - y1:
            bulunan = (font, sol, ust, sag, alt)
            en_az = punto + 1
        else:
            en_cok = punto - 1
    if bulunan is None:
        raise ValueError("QSL metni karta sığmıyor. Metni kısaltın veya daha geniş bir görsel seçin.")
    font, sol, ust, sag, alt = bulunan
    bosluk = x2 - x1 - (sag - sol)
    x = x1 + {"sol": 0, "orta": bosluk // 2, "sag": bosluk}[hiza]
    ciz.text((x - sol, y1 + (y2 - y1 - (alt - ust)) // 2 - ust), metin, font=font, fill=renk)


def _zemin(boyut, on):
    resim = Image.new("RGB", boyut, "#1e3945" if on else "#e6dcca")
    ciz = ImageDraw.Draw(resim)
    en, boy = boyut
    if on:
        # OrbitShelter için özgün, çözünürlükten bağımsız yörünge çizgileri.
        for i in range(5):
            ofset = i * .061
            ciz.arc(_kutu(boyut, (.28 + ofset, -.63 + ofset, 1.22 - ofset, .84 - ofset)),
                    18, 199, fill="#59818b", width=max(1, int(boy * .003)))
        x, y = round(en * .76), round(boy * .29)
        r = round(min(boyut) * .029)
        ciz.ellipse((x - r, y - r, x + r, y + r), fill=VURGU_RENK)
    ciz.rectangle(_kutu(boyut, (.025, .04, .975, .96)), outline="#82969b", width=max(1, boy // 300))
    return resim


def _qr_yerles(resim, url, alan=QR):
    qr = QRCode(border=4, box_size=1)
    qr.add_data(url)
    try:
        qr.make(fit=True)
    except DataOverflowError:
        raise ValueError("QSL QR adresi karta sığmıyor") from None
    x1, y1, x2, y2 = _kutu(resim.size, alan.sinir)
    moduller = len(qr.get_matrix())
    hucre = min(x2 - x1, y2 - y1) // moduller
    if hucre < 2:
        raise ValueError("QSL QR adresi karta sığmıyor")
    qr.box_size = hucre
    kod = qr.make_image(fill_color="black", back_color="white").get_image()
    resim.paste(kod, (x2 - kod.width, y2 - kod.height))


def _alan_metinleri(qso, cagri, profil, dil):
    tr = dil == "tr"
    utc = qso["utc"].replace("T", " ").removesuffix("Z")
    tx, rx = (mhz_metin(qso.get(k)) for k in ("mhz", "alis_mhz"))
    uydu = qso.get("yayilim") == "SAT"
    gonderim = ("TX " if uydu or rx else "") + f"{tx} MHz" if tx else ""
    alis = f"RX {rx} MHz" if rx else ""
    kanal = ""
    if qso.get("ortam") == "internet":
        kanal = {"ECH": "EchoLink", "IRL": "IRLP"}.get(qso.get("yayilim"), "İnternet" if tr else "Internet")
    elif uydu:
        kanal = qso.get("uydu_adi") or ("Uydu" if tr else "Satellite")
    ayrinti = "  /  ".join(yazi for yazi in (f"{utc} UTC", kanal, gonderim, alis, qso["mod"]) if yazi)
    qth = f"QTH  {qso['yer']}" if qso["yer"] else ""
    grid = f"{'Kare' if tr else 'Grid'}  {qso['grid']}" if qso.get("grid") else ""
    rst = "    ".join(f"{etiket} {qso[k]}" for k, etiket in (("rst_g", "RST TX"), ("rst_a", "RST RX")) if qso[k])
    metinler = {"on_baslik": "QSL KARTI" if tr else "QSL CARD", "on_cagri": cagri, "on_ad": profil.get("ad"),
               "on_qth": profil.get("qth"), "on_lokator": profil.get("lokator"),
               "arka_baslik": "GÖRÜŞME ONAYI" if tr else "CONTACT CONFIRMATION",
               "arka_cagrilar": f"{cagri}  →  {qso['cagri']}", "arka_utc": ayrinti, "arka_rst": rst,
               "arka_ad": qso["ad"], "arka_qth": "  /  ".join(filter(None, (qth, grid)))}
    for anahtar, etiket in (("cihaz", "Cihaz" if tr else "Rig"), ("anten", "Anten" if tr else "Antenna"),
                            ("guc", "Güç" if tr else "Power")):
        deger = profil.get(anahtar)
        metinler[f"arka_{anahtar}"] = f"{etiket}  {deger}" if deger else ""
    return metinler


def kart_boyutu(on, arka):
    if on is not None and arka is not None and on.size != arka.size:
        raise ValueError("QSL ön ve arka görsellerinin boyutları eşit olmalı")
    return on.size if on is not None else arka.size if arka is not None else BOYUT


def kartlar(qso, cagri, profil, dil, on=None, arka=None, yerlesim=None):
    boyut = kart_boyutu(on, arka)
    on = on if on is not None else _zemin(boyut, True)
    arka = arka if arka is not None else _zemin(boyut, False)
    cizimler = {"on": ImageDraw.Draw(on), "arka": ImageDraw.Draw(arka)}
    cizimler["on"].rectangle(_kutu(boyut, (.055, .082, .54, .21)), fill=KART_RENK)
    cizimler["on"].rectangle(_kutu(boyut, (.055, .51, .945, .925)), fill=KART_RENK)
    cizimler["arka"].rectangle(_kutu(boyut, (.055, .07, .945, .925)), fill=KART_RENK)
    alanlar, qr = duzeni_ac(yerlesim)
    metinler = _alan_metinleri(qso, cagri, profil, dil)
    url = profil.get("qr_url")
    if yerlesim is None:
        # Düzenleyici kullanılmadan oluşturulan kartlarda ilk sürümün sıkışık dizilimini koru.
        if not metinler["on_lokator"]:
            alanlar["on_qth"] = alanlar["on_qth"].model_copy(update={"genislik": .84})
        for sira, k in enumerate(k for k in ARKA_AYRINTILAR if metinler[k]):
            alanlar[k] = alanlar[k].model_copy(update={"y": .44 + sira * .075, "genislik": .505 if url else .84})
    for k, alan in alanlar.items():
        if alan.gorunur:
            _metin(cizimler[k.split("_", 1)[0]], boyut, metinler[k], alan.sinir, alan.punto,
                   kalin=k in KALIN_ALANLAR, renk=alan.renk, hiza=alan.hiza)
    if url and qr.gorunur:
        _qr_yerles(arka, url, qr)
    return on, arka


def png(resim):
    veri = BytesIO()
    resim.save(veri, format="PNG", dpi=(DPI, DPI))
    return veri.getvalue()


def pdf(resimler):
    veri = BytesIO()
    en, boy = resimler[0].size
    sayfa = (en * 72 / DPI, boy * 72 / DPI)
    belge = Canvas(veri, pagesize=sayfa, pageCompression=1)
    belge.setTitle("OrbitShelter QSL")
    for resim in resimler:
        # RGB pikselleri kayıpsız göm; her yüzün tek sayfayı doldurmasını sağla.
        belge.drawImage(ImageReader(resim), 0, 0, width=sayfa[0], height=sayfa[1])
        belge.showPage()
    belge.save()
    return veri.getvalue()
