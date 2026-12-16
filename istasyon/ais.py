"""Gemi verisi (AIS): aisstream.io'nun ücretsiz canlı akışından, konumun çevresindeki gemiler.

Kullanıcı aisstream.io'da kendi ücretsiz hesabını açar, anahtarını Ayarlar'a yazar. Servise yalnız
yuvarlanmış bir alan (yaklaşık 2,5° × 3,5°) gider, tam konum gitmez. Deneme modu internet istemez.
"""
import json
import logging
import math
import threading
import time

ADRES = "wss://stream.aisstream.io/v0/stream"
ESKI_SN = 20 * 60           # bu kadar haber vermeyen gemi listeden düşer

# AIS gemi tipi kodu → (ad, renk)
def tip(kod):
    k = kod or 0
    if k == 30: return "Balıkçı", "#86b897"
    if k in (31, 32, 52): return "Römorkör", "#c9b27f"
    if k == 35: return "Askerî", "#80868e"
    if k == 36: return "Yelkenli", "#c9b27f"
    if k == 37: return "Gezi teknesi", "#c9b27f"
    if 40 <= k <= 49: return "Hızlı tekne", "#a597d0"
    if k == 50: return "Kılavuz", "#c9b27f"
    if k == 51: return "Arama kurtarma", "#e06666"
    if 60 <= k <= 69: return "Yolcu / feribot", "#7fa7c9"
    if 70 <= k <= 79: return "Yük gemisi", "#9aaccf"
    if 80 <= k <= 89: return "Tanker", "#c98d9e"
    return "Gemi", "#9aa0a6"


DURUM = {0: "Seyirde (makineyle)", 1: "Demirde", 2: "Komuta dışı", 3: "Manevra kısıtlı", 5: "Bağlı (rıhtımda)",
         7: "Balık avında", 8: "Seyirde (yelkenle)"}


def alan(konum):
    """Konumun çevresi, 0,5°'ye yuvarlanmış: [[güney, batı], [kuzey, doğu]]"""
    e, b = round(konum[0] * 2) / 2, round(konum[1] * 2) / 2
    return [[e - 1.25, b - 1.75], [e + 1.25, b + 1.75]]


class GemiAlici:
    def __init__(self, konum, anahtar):
        self._konum, self._anahtar = konum, anahtar          # ikisi de çağrılabilir (ayarlardan okunur)
        self._kilit = threading.Lock()
        self.gemiler, self.mod, self.hata, self.bagli, self.mesaj = {}, "kapali", "", False, 0
        self._dur = threading.Event()
        self._is = None

    def sec(self, mod):
        if mod not in ("kapali", "internet", "deneme"):
            raise ValueError("Bilinmeyen gemi modu")
        if mod == "internet" and not self._anahtar():
            raise ValueError("Önce Ayarlar'a aisstream.io anahtarını yaz")
        self.kapat()
        with self._kilit:
            self.mod, self.hata, self.bagli, self.gemiler, self.mesaj = mod, "", False, {}, 0
        if mod == "kapali":
            return
        self._dur = threading.Event()
        self._is = threading.Thread(target=self._akis if mod == "internet" else self._deneme, args=(self._dur,), daemon=True)
        self._is.start()

    def kapat(self):
        self._dur.set()
        with self._kilit:
            self.bagli = False

    # ------------------------------------------------------------ internet
    def _akis(self, dur):
        from websockets.sync.client import connect
        bekle = 5
        while not dur.is_set():
            konum = self._konum()
            if not konum:
                self.hata = "Önce konumunu seç"
                dur.wait(10)
                continue
            try:
                with connect(ADRES, open_timeout=15, close_timeout=2) as ws:
                    ws.send(json.dumps({"APIKey": self._anahtar(), "BoundingBoxes": [alan(konum)],
                                        "FilterMessageTypes": ["PositionReport", "StandardClassBPositionReport", "ShipStaticData"]}))
                    self.hata, bekle = "", 5
                    while not dur.is_set():
                        try:
                            ham = ws.recv(timeout=2)
                        except TimeoutError:
                            continue
                        self.bagli = True
                        self.isle(json.loads(ham))
            except Exception as e:
                metin = str(e)
                self.bagli = False
                self.hata = "Anahtar kabul edilmedi" if "401" in metin or "key" in metin.lower() else "Gemi servisine bağlanılamadı"
                logging.warning("AIS bağlantısı: %s", metin)
                dur.wait(bekle)
                bekle = min(bekle * 2, 120)

    def isle(self, m, an=None):
        an = an or time.time()
        if m.get("error"):
            self.hata = "Anahtar kabul edilmedi" if "key" in str(m["error"]).lower() else str(m["error"])[:100]
            return
        md, tur = m.get("MetaData") or {}, m.get("MessageType")
        mmsi = md.get("MMSI")
        if not mmsi:
            return
        govde = (m.get("Message") or {}).get(tur) or {}
        with self._kilit:
            self.mesaj += 1
            g = self.gemiler.setdefault(mmsi, {"mmsi": mmsi, "iz": []})
            ad = (md.get("ShipName") or "").strip()
            if ad:
                g["ad"] = ad
            if tur in ("PositionReport", "StandardClassBPositionReport"):
                e, b = govde.get("Latitude", md.get("latitude")), govde.get("Longitude", md.get("longitude"))
                if e is None or b is None or abs(e) > 90 or abs(b) > 180:
                    return
                g.update(enlem=round(e, 5), boylam=round(b, 5), t=an)
                sog, cog, bas = govde.get("Sog"), govde.get("Cog"), govde.get("TrueHeading")
                g["hiz_kt"] = sog if sog is not None and sog < 102 else None
                g["yon"] = bas if bas is not None and bas < 360 else (cog if cog is not None and cog < 360 and (sog or 0) > 0.5 else None)
                if "NavigationalStatus" in govde:
                    g["durum"] = DURUM.get(govde["NavigationalStatus"], "")
                if not g["iz"] or g["iz"][-1] != [g["enlem"], g["boylam"]]:
                    g["iz"] = (g["iz"] + [[g["enlem"], g["boylam"]]])[-60:]
            elif tur == "ShipStaticData":
                g["ad"] = (govde.get("Name") or g.get("ad") or "").strip()
                g["tip_kod"] = govde.get("Type")
                g["hedef"] = (govde.get("Destination") or "").strip()
                g["cagri"] = (govde.get("CallSign") or "").strip()
                b = govde.get("Dimension") or {}
                boy = (b.get("A") or 0) + (b.get("B") or 0)
                if boy:
                    g["boy_m"] = boy

    # ------------------------------------------------------------ deneme
    def _deneme(self, dur):
        ornek = [("DENEME FERIBOT", 60, 40.42, 29.0, 315, 14), ("DENEME YUK", 70, 40.62, 28.6, 80, 11), ("DENEME TANKER", 80, 40.7, 28.2, 260, 9),
                 ("DENEME BALIKCI", 30, 40.43, 29.13, 30, 4), ("DENEME YELKEN", 36, 40.38, 28.85, 200, 5), ("DENEME ROMORKOR", 52, 40.43, 29.12, None, 0)]
        self.bagli, bas = True, time.time()
        while not dur.is_set():
            sn = time.time() - bas
            for i, (ad, tk, e, b, yon, hiz) in enumerate(ornek):
                yol = hiz * 1.852 * sn / 3600 / 111 if yon is not None else 0
                y = math.radians(yon or 0)
                self.isle({"MessageType": "PositionReport", "MetaData": {"MMSI": 999000000 + i, "ShipName": ad},
                           "Message": {"PositionReport": {"Latitude": e + yol * math.cos(y), "Longitude": b + yol * math.sin(y) / math.cos(math.radians(e)),
                                                          "Sog": hiz, "Cog": yon or 0, "TrueHeading": yon if yon is not None else 511, "NavigationalStatus": 0 if hiz else 5}}})
                self.isle({"MessageType": "ShipStaticData", "MetaData": {"MMSI": 999000000 + i},
                           "Message": {"ShipStaticData": {"Name": ad, "Type": tk, "Destination": "DENEME", "CallSign": "", "Dimension": {"A": 20 + 10 * i, "B": 10}}}})
            dur.wait(3)

    # ------------------------------------------------------------ durum
    def durum(self):
        from .havalimani import _km
        konum, simdi = self._konum(), time.time()
        with self._kilit:
            for mmsi in [m for m, g in self.gemiler.items() if simdi - g.get("t", simdi) > ESKI_SN]:
                del self.gemiler[mmsi]
            liste = []
            for g in self.gemiler.values():
                if "enlem" not in g:
                    continue
                g = dict(g)
                g["tip"], g["renk"] = tip(g.get("tip_kod"))
                if konum:
                    g["km"] = round(_km(*konum, g["enlem"], g["boylam"]), 1)
                liste.append(g)
            liste.sort(key=lambda g: g.get("km", 0))
            return {"mod": self.mod, "bagli": self.bagli, "hata": self.hata, "mesaj": self.mesaj, "anahtar": bool(self._anahtar()),
                    "gemiler": liste, "kaynak": "aisstream.io"}
