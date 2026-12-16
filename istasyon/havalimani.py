"""Bursa'dan duyulabilecek havalimanları ve yaklaşan/kalkan uçak tespiti.

Frekanslar ve konumlar DHMİ AIP Türkiye, AD 2.2 (ARP) ve AD 2.18 (ATS iletişim) bölümlerinden alındı
(Aralık 2026). Yeşilköy APP (İstanbul yaklaşma) frekansları AD bölümünde yok, bu yüzden eklenmedi.
"""
import math

HAVALIMANLARI = [
    {"icao": "LTBR", "ad": "Bursa Yenişehir", "enlem": 40.2561, "boylam": 29.5619, "uyari": True,
     "frekans": [(124.200, "Kule / Yaklaşma"), (127.750, "Kule / Yaklaşma, ikinci"), (121.700, "Yer (taksi)"), (124.575, "ATIS, hava durumu yayını")]},
    {"icao": "LTFJ", "ad": "İstanbul Sabiha Gökçen", "enlem": 40.8983, "boylam": 29.3092,
     "frekans": [(118.800, "Kule"), (120.925, "Kule, ikinci"), (121.750, "Yer"), (128.550, "ATIS, 24 saat")]},
    {"icao": "LTFM", "ad": "İstanbul Havalimanı", "enlem": 41.2753, "boylam": 28.7519,
     "frekans": [(131.100, "Kule 1"), (131.025, "Kule 2"), (120.050, "Kule 3"), (118.075, "Kule 4"), (119.025, "Kule 5")]},
    {"icao": "LTBY", "ad": "Eskişehir Hasan Polatkan", "enlem": 39.8125, "boylam": 30.5206,
     "frekans": [(123.750, "Kule"), (122.100, "Eskişehir Yaklaşma"), (121.900, "Yer")]},
    {"icao": "LTBU", "ad": "Tekirdağ Çorlu", "enlem": 41.1294, "boylam": 27.9064, "frekans": [(120.375, "Kule")]},
    {"icao": "LTBZ", "ad": "Kütahya Zafer", "enlem": 39.1114, "boylam": 30.1303, "frekans": [(119.400, "Kule"), (120.900, "Yaklaşma")]},
    {"icao": "LTFD", "ad": "Balıkesir Koca Seyit (Edremit)", "enlem": 39.5525, "boylam": 27.0103, "frekans": [(119.700, "Kule")]},
]
UYARI = next(h for h in HAVALIMANLARI if h.get("uyari"))
YAKIN_KM = 55           # bu yarıçap içinde
ALCAK_FT = 11000        # ve bu irtifanın altında olan uçak havalimanını kullanıyor sayılır


def _km(e1, b1, e2, b2):
    p1, p2, db = math.radians(e1), math.radians(e2), math.radians(b2 - b1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(db / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, a)))


def _kerteriz(e1, b1, e2, b2):
    p1, p2, db = math.radians(e1), math.radians(e2), math.radians(b2 - b1)
    y = math.sin(db) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(db)
    return math.degrees(math.atan2(y, x)) % 360


def _zarf_ft(km):
    """Meydanı kullanan uçağın bu uzaklıkta olabileceği en yüksek irtifa: kalkışta ~120 m/km tırmanma,
    inişte 3° süzülüş (~170 ft/km) ve öncesindeki yatay uçuş payı."""
    return 2500 + 450 * km


def hareket(u, h=UYARI, meydanlar=HAVALIMANLARI):
    """Uçak bu havalimanına iniyor mu, oradan mı kalktı? "iniyor" | "kalkti" | None

    Uçak en yakın meydana atanır: Sabiha Gökçen'den kalkıp Yenişehir'e 50 km'ye gelen uçak Yenişehir'in sayılmaz.
    İrtifa uzaklığa göre makul olmalı (yüksekten geçen alçalan uçak yaklaşmıyor demektir)."""
    if u.get("yerde") or u.get("enlem") is None or u.get("irtifa_ft") is None:
        return None
    km = _km(h["enlem"], h["boylam"], u["enlem"], u["boylam"])
    if km > YAKIN_KM or u["irtifa_ft"] > ALCAK_FT or u["irtifa_ft"] > _zarf_ft(km):
        return None
    if any(m is not h and _km(m["enlem"], m["boylam"], u["enlem"], u["boylam"]) < km for m in meydanlar):
        return None
    dikey, yon = u.get("dikey") or 0, u.get("yon")
    yonelim = None      # uçağın burnu havalimanına ne kadar dönük (0 = tam üstüne)
    if yon is not None and km > 1:
        yonelim = abs((_kerteriz(u["enlem"], u["boylam"], h["enlem"], h["boylam"]) - yon + 180) % 360 - 180)
    iz = u.get("iz") or []
    yaklasiyor = None   # iz varsa: ilk noktadan bu yana meydana yaklaştı mı
    if len(iz) >= 2:
        fark = km - _km(h["enlem"], h["boylam"], *iz[0])
        if abs(fark) > 0.3:
            yaklasiyor = fark < 0
    if dikey < -300 and (yonelim is None or yonelim < 75) and yaklasiyor is not False:
        return "iniyor"
    if dikey > 300 and (yonelim is None or yonelim > 105) and yaklasiyor is not True and km < 40:
        return "kalkti"
    if u["irtifa_ft"] < 5000 and km < 20:       # pist çevresinde alçakta: tur atıyor ya da son yaklaşmada
        return "iniyor" if (yonelim is None or yonelim < 90) else "kalkti"
    return None
