"""Türkiye röle listesi: DARD81'in (Düzce derneği) herkese açık sayfasından, yalnız kullanıcı isteyince indirilir.

Liste programla dağıtılmaz; indirilen kopya veri/roleler.json'da kalır. Bilgiler eskimiş olabilir, kayıt tarihi saklanır.
"""
import html.parser
import json
import os
import re
import threading
import time

import httpx

KAYNAK, URL = "DARD81", "https://dard81.org.tr/turkiye-ta-roele-listes/"
TURLER = {"VHF": "VHF", "UHF": "UHF", "APRS": "APRS", "ECHO": "ECHO", "ECHOLİNK": "ECHO", "ECHOLINK": "ECHO"}


class _Tablo(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.satirlar, self._satir, self._hucre = [], None, None

    def handle_starttag(self, ad, _):
        if ad == "tr":
            self._satir = []
        elif ad in ("td", "th") and self._satir is not None:
            self._hucre = ""

    def handle_data(self, veri):
        if self._hucre is not None:
            self._hucre += veri

    def handle_endtag(self, ad):
        if ad in ("td", "th") and self._hucre is not None:
            self._satir.append(" ".join(self._hucre.split())[:80])
            self._hucre = None
        elif ad == "tr" and self._satir is not None:
            self.satirlar.append(self._satir)
            self._satir = None


def frekans(s):
    """"439.200", "145.712.5", "4.391.625" → MHz"""
    r = re.sub(r"\D", "", s)
    f = float(r[:3] + "." + r[3:]) if len(r) >= 5 else 0
    return f if 144 <= f <= 146 or 430 <= f <= 440 else None


def lokator_coz(s):
    """6 haneli lokatör karesinin ortası; Türkiye çevresi dışındaysa None."""
    m = re.fullmatch(r"([A-R])([A-R])(\d)(\d)([A-X])([A-X])", s.strip().upper())
    if not m:
        return None
    a, b, c, d, e, f = m.groups()
    n = lambda x: ord(x) - 65  # noqa: E731
    boylam = n(a) * 20 - 180 + int(c) * 2 + (n(e) + 0.5) / 12
    enlem = n(b) * 10 - 90 + int(d) + (n(f) + 0.5) / 24
    return (round(enlem, 4), round(boylam, 4)) if 35 <= enlem <= 43 and 25 <= boylam <= 46 else None


def ayikla(metin):
    t = _Tablo()
    t.feed(metin)
    cikan = []
    for s in t.satirlar:
        if len(s) != 10:
            continue
        il, _, bant, frek, ton, _, yer, durum, lok, tarih = s
        f, tur = frekans(frek), TURLER.get(bant.upper())
        if f is None or tur is None:
            continue
        g = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", tarih)
        r = {"il": il, "yer": yer, "tur": tur, "mhz": f, "ton": ton if re.search(r"\d", ton) else "",
             "dijital": bool(re.search(r"DIGITAL|DİJİTAL|DIJITAL|DMR|C4FM", yer.upper())),
             "acik": not durum or durum[:3].upper() in ("YAY", "AKT"),
             "tarih": f"{g[3]}-{int(g[2]):02}-{int(g[1]):02}" if g else ""}
        # rölede gönderme, bandın yerleşik kaymasıyla hesaplanır; kaynakta yazmaz
        if tur == "VHF" and f >= 145.6:
            r["gonder"] = round(f - 0.6, 4)
        elif tur == "UHF" and f >= 438.6:
            r["gonder"] = round(f - 7.6, 4)
        k = lokator_coz(lok)
        if k:
            r["enlem"], r["boylam"] = k
        cikan.append(r)
    return cikan


class RoleListesi:
    def __init__(self, klasor):
        self.yol = os.path.join(klasor, "roleler.json")
        self._kilit = threading.Lock()

    def al(self):
        try:
            with open(self.yol, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def indir(self, getir=None):
        with self._kilit:
            try:
                metin = getir() if getir else httpx.get(URL, timeout=30, follow_redirects=True).raise_for_status().text
            except httpx.HTTPError:
                raise ValueError("Röle listesi indirilemedi. İnternet bağlantısını kontrol et.") from None
            liste = ayikla(metin)
            if len(liste) < 50:     # sayfa değişmişse eldeki liste bozulmasın
                raise ValueError("Röle listesinin sayfası değişmiş, okunamadı.")
            d = {"t": time.time(), "kaynak": KAYNAK, "adres": URL, "liste": liste}
            with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(self.yol + ".tmp", self.yol)
            return d
