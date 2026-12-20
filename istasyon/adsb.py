"""Uçak takibi (ADS-B).

USB alıcıyı (RTL-SDR) dump1090 / readsb gibi bir çözücü okur; biz onun 30003 portundaki SBS ("BaseStation")
akışını dinleriz. Çözücü veri/araclar klasörüne konursa buradan başlatılıp durdurulur.
Alıcı yoksa "internet" modu, gönüllülerin ortak havuzundan (adsb.lol, açık veri ODbL) çevredeki uçakları çeker;
servise yalnız 0,1 dereceye yuvarlanmış konum gider.
"""
import glob
import math
import os
import shutil
import sys
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx

from . import havalimani

SBS = ("127.0.0.1", 30003)
OMUR = 60           # bu kadar saniye haber alınmayan uçak listeden düşer
IZ_UZUNLUK = 90
MODLAR = ("kapali", "internet", "alici", "deneme")
INTERNET = "https://api.adsb.lol/v2/point/{e:.1f}/{b:.1f}/{nm}"
INTERNET_NM = 135       # ~250 km yarıçap
INTERNET_SN = 10        # sorgu aralığı; ortak servisi yormamak için (sık sorguya 429 ile cevap veriyor)
KAYNAK = "adsb.lol (ODbL)"


def mesafe_km(a1, b1, a2, b2):
    r = math.radians
    x = math.sin(r(a2 - a1) / 2) ** 2 + math.cos(r(a1)) * math.cos(r(a2)) * math.sin(r(b2 - b1) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(x)))


def sbs_coz(satir):
    """Bir SBS satırını {alan: değer} yapar; ilgisiz ya da bozuk satırda None."""
    p = satir.strip().split(",")
    if len(p) < 17 or p[0] != "MSG" or len(p[4]) != 6:
        return None
    d = {"hex": p[4].upper()}
    if p[10].strip():
        d["cagri"] = p[10].strip()[:10]
    for alan, i in (("irtifa_ft", 11), ("hiz_kt", 12), ("yon", 13), ("enlem", 14), ("boylam", 15), ("dikey", 16)):
        if i < len(p) and p[i].strip():
            try:
                v = float(p[i])
            except ValueError:
                return None
            if not math.isfinite(v):
                return None
            d[alan] = v
    if not (-90 <= d.get("enlem", 0) <= 90 and -180 <= d.get("boylam", 0) <= 180):
        return None
    if ("enlem" in d) != ("boylam" in d):
        return None
    return d


def ac_coz(a):
    """adsb.lol / readsb JSON uçak kaydını sbs_coz biçimine çevirir; işe yaramazsa None."""
    if not isinstance(a, dict):
        return None
    hx = str(a.get("hex", "")).lstrip("~").upper()
    if len(hx) != 6 or any(c not in "0123456789ABCDEF" for c in hx):
        return None
    d = {"hex": hx}
    for alan, k in (("cagri", "flight"), ("tip", "t"), ("tescil", "r"), ("squawk", "squawk")):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            d[alan] = v.strip()[:10]
    if a.get("alt_baro") == "ground":
        d["irtifa_ft"], d["yerde"] = 0.0, True
    acil = a.get("emergency")
    if isinstance(acil, str) and acil.strip() and acil != "none":
        d["acil"] = acil.strip()[:16]
    for alan, k in (("irtifa_ft", "alt_baro"), ("hiz_kt", "gs"), ("yon", "track"), ("enlem", "lat"), ("boylam", "lon"), ("dikey", "baro_rate"),
                    ("hedef_ft", "nav_altitude_mcp"), ("ruzgar_yon", "wd"), ("ruzgar_kt", "ws"), ("sicaklik", "oat"), ("mach", "mach")):
        v = a.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            d[alan] = float(v)
    if ("enlem" in d) != ("boylam" in d) or not (-90 <= d.get("enlem", 0) <= 90 and -180 <= d.get("boylam", 0) <= 180):
        return None
    if "enlem" in d and float(a.get("seen_pos") or 0) > OMUR:      # konumu bayat
        return None
    return d


def ufuk_km(irtifa_ft, anten_m=2):
    """Uçağın telsizle duyulabileceği en uzak mesafe (radyo ufku, km)."""
    return 4.12 * (math.sqrt(max(irtifa_ft, 0) * 0.3048) + math.sqrt(anten_m))


class UcakAlici:
    def __init__(self, klasor, konum, adres=SBS):
        self.araclar = os.path.join(klasor, "araclar")
        self.konum = konum          # () -> (enlem, boylam) | None
        self.adres = adres
        self._kilit = threading.Lock()
        self._surec = None
        self._dur = threading.Event()
        self._is = None
        self.mod = "kapali"
        self.bagli = False
        self.hata = ""
        self._sifirla()

    def _sifirla(self):
        self.ucaklar = {}
        self.sayac = 0
        self._pencere = []          # son saniyelerdeki (zaman, sayaç)
        self.en_uzak = 0.0

    # ------------------------------------------------------------ yönetim
    def cozucu(self):
        adlar = ("dump1090.exe", "readsb.exe", "dump1090", "readsb") if os.name == "nt" else ("dump1090", "readsb")
        for ad in adlar:
            for yol in glob.glob(os.path.join(glob.escape(self.araclar), "**", ad), recursive=True):
                if os.path.isfile(yol) and (os.name == "nt" or os.access(yol, os.X_OK)):
                    return yol
        if sys.platform.startswith("linux"):
            return next((yol for ad in adlar if (yol := shutil.which(ad))), None)
        return None

    def sec(self, mod):
        if mod not in MODLAR:
            raise ValueError("Geçersiz alıcı modu")
        self.kapat()
        self._sifirla()
        self._dur = dur = threading.Event()
        if mod == "kapali":
            return
        if mod == "alici":
            self._cozucu_baslat()
        self.mod = mod
        hedef = {"alici": self._dinle, "internet": self._internet, "deneme": self._deneme}[mod]
        self._is = threading.Thread(target=hedef, args=(dur,), daemon=True)
        self._is.start()

    def kapat(self):
        self._dur.set()
        if self._is:
            self._is.join(3)
            self._is = None
        s, self._surec = self._surec, None
        if s and s.poll() is None:
            s.terminate()
            try:
                s.wait(3)
            except subprocess.TimeoutExpired:
                s.kill()
        self.mod, self.bagli, self.hata = "kapali", False, ""

    def _cozucu_baslat(self):
        yol = self.cozucu()
        if not yol or self._port_acik():        # zaten çalışan bir çözücü varsa onu kullan
            return
        try:
            self._surec = subprocess.Popen([yol, "--net"], cwd=os.path.dirname(yol), stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise ValueError(f"Çözücü başlatılamadı: {e}") from None

    def _port_acik(self):
        with socket.socket() as s:
            s.settimeout(0.3)
            return s.connect_ex(self.adres) == 0

    # ------------------------------------------------------------ veri
    def _dinle(self, dur):
        while not dur.is_set():
            try:
                with socket.create_connection(self.adres, timeout=2) as s:
                    self.bagli, self.hata = True, ""
                    s.settimeout(1)
                    artik = b""
                    while not dur.is_set():
                        try:
                            parca = s.recv(65536)
                        except TimeoutError:
                            continue
                        if not parca:
                            break
                        *satirlar, artik = (artik + parca).split(b"\n")
                        artik = artik[-4096:]
                        for x in satirlar:
                            d = sbs_coz(x.decode("ascii", "replace"))
                            if d:
                                self.isle(d)
            except OSError:
                pass
            self.bagli = False
            if not dur.is_set():
                kapandi = self._surec and self._surec.poll() is not None
                self.hata = "Çözücü kapandı. USB alıcı takılı mı, sürücüsü kurulu mu?" if kapandi else "Çözücüye bağlanılamıyor"
            dur.wait(2)

    def _internet(self, dur):
        basarisiz = 0           # tek tük "çok sık istek" (429) cevapları hata sayılmasın
        with httpx.Client(timeout=10, headers={"User-Agent": "OrbitShelter"}) as c:
            while not dur.is_set():
                yer = self.konum()
                if not yer:
                    self.bagli, self.hata = False, "Önce Ayarlar'dan konumunu gir"
                else:
                    try:
                        r = c.get(INTERNET.format(e=yer[0], b=yer[1], nm=INTERNET_NM))
                        if r.status_code == 429:        # ortak servis "biraz bekle" diyor: söylediği kadar bekle, hata sayma
                            try:
                                bekle = min(max(float(r.headers.get("retry-after", INTERNET_SN)), 1), 60)
                            except ValueError:
                                bekle = INTERNET_SN
                            dur.wait(bekle)
                            continue
                        r.raise_for_status()
                        liste = r.json().get("ac") or []
                        an = time.time()
                        for a in liste[:500]:
                            d = ac_coz(a)
                            if d:
                                self.isle(d, an)
                        self.bagli, self.hata, basarisiz = True, "", 0
                    except (httpx.HTTPError, ValueError, AttributeError):
                        basarisiz += 1
                        if basarisiz >= 3:
                            self.bagli, self.hata = False, "İnternetten uçak verisi alınamadı"
                dur.wait(INTERNET_SN)

    def _deneme(self, dur):
        """Alıcı olmadan ekranı görmek için uydurma uçaklar (arayüzde açıkça belirtilir)."""
        m = self.konum() or (39.0, 35.0)
        filo = [{"hex": f"DEN{i:03d}", "cagri": f"DEMO{i + 1}", "e": m[0] + 1.3 * math.sin(i * 2.1), "b": m[1] + 1.6 * math.cos(i * 1.7),
                 "yon": (i * 67) % 360, "hiz": 260 + i * 25, "irt": 4000 + i * 4200} for i in range(8)]
        self.bagli = True
        while not dur.is_set():
            for u in filo:
                km = u["hiz"] * 1.852 / 3600
                u["yon"] = (u["yon"] + 0.4) % 360
                u["e"] += km / 111.2 * math.cos(math.radians(u["yon"]))
                u["b"] += km / 111.2 * math.sin(math.radians(u["yon"])) / math.cos(math.radians(u["e"]))
                self.isle({"hex": u["hex"], "cagri": u["cagri"], "enlem": u["e"], "boylam": u["b"], "irtifa_ft": float(u["irt"]),
                           "hiz_kt": float(u["hiz"]), "yon": u["yon"], "dikey": 0.0})
            dur.wait(1)

    def isle(self, d, an=None):
        an = an or time.time()
        with self._kilit:
            self.sayac += 1
            u = self.ucaklar.setdefault(d["hex"], {"iz": []})
            u.update(d, t=an)
            if "enlem" in d:
                u["iz"].append([round(d["enlem"], 5), round(d["boylam"], 5)])
                del u["iz"][:-IZ_UZUNLUK]
                yer = self.konum()
                if yer:
                    u["km"] = mesafe_km(*yer, d["enlem"], d["boylam"])
                    self.en_uzak = max(self.en_uzak, u["km"])

    def durum(self, an=None):
        an = an or time.time()
        with self._kilit:
            self.ucaklar = {k: u for k, u in self.ucaklar.items() if an - u["t"] < OMUR}
            self._pencere = [x for x in self._pencere if an - x[0] < 6] + [(an, self.sayac)]
            t0, s0 = self._pencere[0]
            liste = [{**{k: v for k, v in u.items() if k != "t"}, "iz": list(u["iz"]), "once": round(an - u["t"])}
                     for u in self.ucaklar.values()]
        for u in liste:
            if "km" in u and "irtifa_ft" in u:
                u["duyulur"] = not u.get("yerde") and u["km"] <= ufuk_km(u["irtifa_ft"])
            h = havalimani.hareket(u)
            if h:
                u["meydan"] = {"icao": havalimani.UYARI["icao"], "hareket": h}
        return {"mod": self.mod, "bagli": self.bagli, "hata": self.hata, "cozucu": self.cozucu() is not None,
                "kaynak": KAYNAK if self.mod == "internet" else "",
                "araclar": self.araclar, "mesaj_sn": round((self.sayac - s0) / (an - t0), 1) if an > t0 else 0,
                "en_uzak": round(self.en_uzak), "ucaklar": sorted(liste, key=lambda u: u.get("km", 1e9))}


def usb_alici():
    """Takılı RTL-SDR var mı? Tespit yapılamazsa None (bilinmiyor)."""
    if sys.platform.startswith("linux"):
        return usb_linux()
    if os.name != "nt":
        return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-PnpDevice -PresentOnly -InstanceId 'USB\\VID_0BDA&PID_283*' -ErrorAction SilentlyContinue).InstanceId"],
                           capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return any(f"PID_{p}" in r.stdout.upper() for p in ("2832", "2838"))


def usb_linux(kok="/sys/bus/usb/devices"):
    """Linux sysfs: RTL2832U/RTL2838 USB aygıtı, ek komut veya root gerektirmez."""
    try:
        aygitlar = list(Path(kok).iterdir())
    except OSError:
        return None
    okundu = False
    for aygit in aygitlar:
        try:
            vid = (aygit / "idVendor").read_text().strip().lower()
            pid = (aygit / "idProduct").read_text().strip().lower()
            okundu = True
        except OSError:
            continue
        if (vid, pid) in {("0bda", "2832"), ("0bda", "2838")}:
            return True
    return False if okundu else None
