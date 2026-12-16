"""Yörünge hesapları: anlık konum, yer izi, geçişler, Doppler."""
import math
from datetime import datetime, timedelta, timezone

from skyfield.api import EarthSatellite, load, wgs84

C = 299_792.458     # km/s
R_DUNYA = 6371.0
ts = load.timescale(builtin=True)


def uydu(l1, l2, ad=""):
    return EarthSatellite(l1, l2, ad, ts)


def gozlemci(a):
    return wgs84.latlon(a["enlem"], a["boylam"], elevation_m=a["rakim"])


def doppler(hz, hiz_kms):
    """Uydudan gelen sinyalin duyulacağı frekans. hiz_kms: uzaklaşma hızı (+ uzaklaşıyor)."""
    return hz * (1 - hiz_kms / C)


def kaplama_km(irtifa_km):
    """Uydunun ufuk üstünde görüldüğü dairenin yer yüzeyindeki yarıçapı."""
    return R_DUNYA * math.acos(R_DUNYA / (R_DUNYA + max(irtifa_km, 0)))


def bakis(s, yer, t):
    alt, az, mesafe, _, _, hiz = (s - yer).at(t).frame_latlon_and_rates(yer)
    return alt.degrees, az.degrees, mesafe.km, hiz.km_per_s


def anlik(s, yer, an=None):
    t = ts.from_datetime(an or datetime.now(timezone.utc))
    p = wgs84.geographic_position_of(s.at(t))
    irtifa = p.elevation.km
    d = {"enlem": p.latitude.degrees, "boylam": p.longitude.degrees, "irtifa": irtifa, "kaplama": kaplama_km(irtifa)}
    if yer is not None:
        el, az, km, hiz = bakis(s, yer, t)
        d.update(el=el, az=az, km=km, hiz=hiz)
    return d


def yer_izi(s, an=None, dk_once=0, dk_sonra=100):
    an = an or datetime.now(timezone.utc)
    t = ts.from_datetimes([an + timedelta(minutes=m) for m in range(-dk_once, dk_sonra + 1)])
    p = wgs84.geographic_position_of(s.at(t))
    return [[float(a), float(b)] for a, b in zip(p.latitude.degrees, p.longitude.degrees)]


def gecisler(s, yer, saat=48, min_el=10, an=None):
    """Önümüzdeki geçişler. Şu an sürmekte olan geçiş de listelenir."""
    an = an or datetime.now(timezone.utc)
    t0 = ts.from_datetime(an - timedelta(minutes=30))
    t1 = ts.from_datetime(an + timedelta(hours=saat))
    sonuc, bas, tepe = [], None, None
    for t, olay in zip(*s.find_events(yer, t0, t1, altitude_degrees=0.0)):
        if olay == 0:
            bas, tepe = t, None
        elif olay == 1 and bas is not None:
            el = bakis(s, yer, t)[0]
            if tepe is None or el > tepe[1]:
                tepe = (t, el)
        elif olay == 2:
            if bas is not None and tepe is not None and tepe[1] >= min_el and t.utc_datetime() > an:
                sonuc.append(_gecis(s, yer, bas, tepe, t))
            bas = tepe = None
    return sonuc


def _gecis(s, yer, bas, tepe, son):
    b, e = bas.utc_datetime(), son.utc_datetime()
    n = 24
    yol = []
    for i in range(n + 1):
        el, az, _, _ = bakis(s, yer, ts.from_datetime(b + (e - b) * i / n))
        yol.append([round(az, 1), round(max(el, 0), 1)])
    return {"bas": b.timestamp(), "tepe": tepe[0].utc_datetime().timestamp(), "son": e.timestamp(),
            "el": round(tepe[1], 1), "az_bas": yol[0][0], "az_tepe": round(bakis(s, yer, tepe[0])[1], 1),
            "az_son": yol[-1][0], "yol": yol}


def lokator(enlem, boylam):
    """Maidenhead QTH lokatörü (6 hane)."""
    x, y = min(boylam + 180, 359.999999), min(enlem + 90, 179.999999)
    return (chr(65 + int(x // 20)) + chr(65 + int(y // 10)) + str(int(x % 20 // 2)) + str(int(y % 10)) +
            chr(97 + int(x % 2 * 12)) + chr(97 + int(y % 1 * 24)))
