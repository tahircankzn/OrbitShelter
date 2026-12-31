"""Ayarlar: veri/ayarlar.json. Kişisel bilgi içerir, git'e girmez."""
import json
import math
import os
import re
import sys
import threading
from copy import deepcopy
from urllib.parse import urlsplit

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def veri_klasoru():
    """Windows verilerini koru; Linux'ta XDG veri dizinini kullan."""
    if os.environ.get("YERIST_VERI"):
        return os.environ["YERIST_VERI"]
    eski = os.path.join(KOK, "veri")
    if sys.platform.startswith("linux"):
        if os.path.isdir(eski):  # önceki kaynak sürümünü kullananların verisi taşınmasın
            return eski
        xdg = os.environ.get("XDG_DATA_HOME", "")
        if not os.path.isabs(xdg):
            xdg = os.path.expanduser("~/.local/share")
        return os.path.join(xdg, "OrbitShelter")
    if getattr(sys, "frozen", False):
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "YerIstasyonu")
    return eski


VERI = veri_klasoru()

VARSAYILAN = {
    "dil": "",              # tr, en; boşsa bilgisayarın dili
    "tema": "",             # "" canlı (amber), "klasik" sade ve resmi
    "cagri": "",            # boş gelir: herkes kendi çağrı işaretini yazar
    "sehir": "",
    "enlem": None,
    "boylam": None,
    "rakim": 0,
    "min_yukseklik": 10,    # bu açının altında kalan geçişler listelenmez
    "alarm_dk": 5,
    "alarm_ses": True,
    "alarm_uydular": [25544, 27607, 61781],    # el telsiziyle dinlenebilenler
    "gece_sessiz": True,    # 23-08 arası ses çalmaz
    "sesli_anons": True,    # geçişte konuşarak haber verir
    "kule_oto": True,       # uydu doğarken Kule ekranı açılır
    "oto_kayit": False,     # mikrofon kendiliğinden ancak kullanıcı açarsa çalışır
    "mikrofon": "",         # boşsa sistemin varsayılanı
    "yer_adlari": False,    # haritada ülke ve şehir adları (OpenStreetMap)
    "takip": 25544,         # ISS
    "ucak_mod": "kapali",   # program açılınca uçak verisi bu modda başlar
    "ucak_uyari": True,     # yakındaki havalimanına inen/kalkan uçakta haber ver
    "gemi_mod": "kapali",   # kapali | internet: program açılınca gemi verisi
    "ais_anahtar": "",      # aisstream.io ücretsiz API anahtarı (kullanıcının kendi hesabı)
    "qsl_profil": {},       # isteğe bağlı ve çağrı işaretine bağlı kart bilgileri
    "wsjtx": {"etkin": False, "port": 2237},
}

CAGRI_RE = re.compile(r"^[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,4}[A-Z](/[A-Z0-9]{1,4})?$")

QSL_PROFIL_ALANLARI = {"ad": 120, "lokator": 8, "qth": 120, "cihaz": 120, "anten": 120,
                     "guc": 32, "qr_url": 240}


def qsl_profil_dogrula(profil):
    if not isinstance(profil, dict) or set(profil) - (QSL_PROFIL_ALANLARI.keys() | {"cagri"}):
        raise ValueError("QSL profili geçersiz")
    if not profil:
        return {}
    sonuc = {}
    for alan, sinir in {**QSL_PROFIL_ALANLARI, "cagri": 20}.items():
        deger = profil.get(alan, "")
        if not isinstance(deger, str) or len(deger) > sinir or not all(c.isprintable() for c in deger):
            raise ValueError("QSL profili geçersiz")
        sonuc[alan] = deger.strip()
    if not CAGRI_RE.fullmatch(sonuc["cagri"]):
        raise ValueError("QSL profili geçersiz")
    lokator = sonuc["lokator"].upper()
    if lokator and not re.fullmatch(r"[A-R]{2}[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)?", lokator):
        raise ValueError("QSL locator geçersiz (örnek: KN91ua)")
    sonuc["lokator"] = lokator
    url = sonuc["qr_url"]
    if url:
        try:
            parca = urlsplit(url)
            gecerli = (parca.scheme in {"http", "https"} and parca.hostname and parca.username is None
                       and parca.port != 0
                       and not any(c.isspace() or c == "\\" for c in url) and len(url.encode("utf-8")) <= 240)
        except ValueError:
            gecerli = False
        if not gecerli:
            raise ValueError("QSL QR adresi geçerli bir HTTP(S) URL olmalı")
    return sonuc


def _sayi(ad, d, alt, ust):
    if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(d) or not alt <= d <= ust:
        raise ValueError(f"{ad} {alt} ile {ust} arasında olmalı")
    return d


def _wsjtx_dogrula(d):
    if not isinstance(d, dict) or set(d) - {"etkin", "port"}:
        raise ValueError("WSJT-X ayarı geçersiz.")
    ayar = {**VARSAYILAN["wsjtx"], **d}
    if type(ayar["etkin"]) is not bool:
        raise ValueError("WSJT-X ayarı geçersiz.")
    if type(ayar["port"]) is not int or not 1 <= ayar["port"] <= 65535:
        raise ValueError("WSJT-X UDP portu 1 ile 65535 arasında bir tam sayı olmalı.")
    return ayar


def dogrula(a):
    a["cagri"] = str(a["cagri"]).strip().upper()
    if a["cagri"] and not CAGRI_RE.match(a["cagri"]):
        raise ValueError("Çağrı işareti geçersiz (örnek: TA1ABC)")
    if a["dil"] not in ("", "tr", "en"):
        raise ValueError("Dil geçersiz")
    if a["tema"] not in ("", "klasik"):
        raise ValueError("Tema geçersiz")
    a["sehir"] = str(a["sehir"]).strip()[:60]
    if (a["enlem"] is None) != (a["boylam"] is None):
        raise ValueError("Enlem ve boylam birlikte girilmeli")
    if a["enlem"] is not None:
        _sayi("Enlem", a["enlem"], -90, 90)
        _sayi("Boylam", a["boylam"], -180, 180)
    _sayi("Rakım", a["rakim"], -450, 9000)
    _sayi("En az yükseklik", a["min_yukseklik"], 0, 80)
    _sayi("Alarm süresi", a["alarm_dk"], 1, 60)
    a["alarm_ses"] = bool(a["alarm_ses"])
    a["gece_sessiz"] = bool(a["gece_sessiz"])
    if a["ucak_mod"] not in ("kapali", "internet", "alici"):
        a["ucak_mod"] = "kapali"
    for k in ("yer_adlari", "sesli_anons", "kule_oto", "oto_kayit", "ucak_uyari"):
        a[k] = bool(a[k])
    a["mikrofon"] = str(a["mikrofon"])[:120]
    if a["gemi_mod"] not in ("kapali", "internet"):
        a["gemi_mod"] = "kapali"
    a["ais_anahtar"] = re.sub(r"[^A-Za-z0-9_-]", "", str(a["ais_anahtar"]))[:100]
    if not isinstance(a["alarm_uydular"], list):
        raise ValueError("Alarm uyduları liste olmalı")
    a["alarm_uydular"] = [int(n) for n in a["alarm_uydular"]]
    a["takip"] = int(a["takip"])
    a["qsl_profil"] = qsl_profil_dogrula(a["qsl_profil"])
    a["wsjtx"] = _wsjtx_dogrula(a["wsjtx"])
    return a


class Ayarlar:
    def __init__(self, klasor=VERI):
        self.yol = os.path.join(klasor, "ayarlar.json")
        self._kilit = threading.Lock()
        os.makedirs(klasor, exist_ok=True)
        self._d = deepcopy(VARSAYILAN)
        if os.path.exists(self.yol):
            with open(self.yol, encoding="utf-8") as f:
                kayit = json.load(f)
            self._d = dogrula({**VARSAYILAN, **{k: v for k, v in kayit.items() if k in VARSAYILAN}})

    def al(self):
        with self._kilit:
            return deepcopy(self._d)

    def guncelle(self, yeni):
        bilinmeyen = set(yeni) - set(VARSAYILAN)
        if bilinmeyen:
            raise ValueError("Bilinmeyen ayar: " + ", ".join(sorted(bilinmeyen)))
        with self._kilit:
            d = dogrula({**self._d, **yeni})
            if "qsl_profil" in yeni and d["qsl_profil"] and d["qsl_profil"]["cagri"] != d["cagri"]:
                raise ValueError("Operatör çağrısı değişti. QSL Studio’yu yeniden açın.")
            gecici = self.yol + ".tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
            os.replace(gecici, self.yol)
            self._d = d
            return deepcopy(d)
