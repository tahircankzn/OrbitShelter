"""Görüşme defteri ve röle rehberi (SQLite) + ADIF / CSV."""
import csv
import io
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .ayarlar import CAGRI_RE

MODLAR = ["FM", "SSB", "CW", "FT8", "SSTV", "PKT", "DMR"]
BANTLAR = [("160m", 1.8, 2), ("80m", 3.5, 4), ("60m", 5.06, 5.45), ("40m", 7, 7.3), ("30m", 10.1, 10.15),
           ("20m", 14, 14.35), ("17m", 18.068, 18.168), ("15m", 21, 21.45), ("12m", 24.89, 24.99),
           ("10m", 28, 29.7), ("6m", 50, 54), ("2m", 144, 148), ("70cm", 420, 450), ("23cm", 1240, 1300)]

SEMA = """
CREATE TABLE IF NOT EXISTS qso(id INTEGER PRIMARY KEY, cagri TEXT NOT NULL, utc TEXT NOT NULL, mhz REAL NOT NULL,
  mod TEXT NOT NULL, rst_g TEXT, rst_a TEXT, ad TEXT, yer TEXT, notlar TEXT);
CREATE TABLE IF NOT EXISTS role(id INTEGER PRIMARY KEY, ad TEXT NOT NULL, sehir TEXT, dinle REAL NOT NULL,
  gonder REAL NOT NULL, ton REAL, notlar TEXT);
"""


def bant(mhz):
    return next((ad for ad, a, b in BANTLAR if a <= mhz <= b), "")


def _metin(d, k, n=120):
    return str(d.get(k) or "").strip()[:n]


def _mhz(deger, ad="Frekans"):
    try:
        f = float(str(deger).replace(",", "."))
    except ValueError:
        raise ValueError(f"{ad} sayı olmalı") from None
    if not 0.1 <= f <= 300_000:
        raise ValueError(f"{ad} geçersiz")
    return round(f, 6)


def qso_dogrula(d):
    cagri = _metin(d, "cagri", 20).upper()
    if not CAGRI_RE.match(cagri):
        raise ValueError("Karşı istasyonun çağrı işareti geçersiz")
    utc = _metin(d, "utc", 40)
    if utc:
        t = datetime.fromisoformat(utc.replace("Z", "+00:00"))
        if t.tzinfo is None:
            raise ValueError("Tarihte saat dilimi yok")
    else:
        t = datetime.now(timezone.utc)
    mod = _metin(d, "mod").upper()
    if mod not in MODLAR:
        raise ValueError("Mod geçersiz")
    return {"cagri": cagri, "utc": t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mhz": _mhz(d.get("mhz")), "mod": mod, "rst_g": _metin(d, "rst_g", 10), "rst_a": _metin(d, "rst_a", 10),
            "ad": _metin(d, "ad"), "yer": _metin(d, "yer"), "notlar": _metin(d, "notlar", 500)}


def role_dogrula(d):
    ad = _metin(d, "ad")
    if not ad:
        raise ValueError("Röle adı boş olamaz")
    ton = d.get("ton")
    ton = _mhz(ton, "Ton") if ton not in (None, "") else None
    if ton is not None and not 60 <= ton <= 260:
        raise ValueError("Ton 60 ile 260 Hz arasında olmalı")
    dinle = _mhz(d.get("dinle"), "Dinleme frekansı")
    g = d.get("gonder")
    gonder = _mhz(g, "Gönderme frekansı") if g not in (None, "") else dinle
    if not (144 <= gonder <= 146 or 430 <= gonder <= 440):
        raise ValueError("Gönderme frekansı amatör bant dışında (144-146 veya 430-440 MHz)")
    return {"ad": ad, "sehir": _metin(d, "sehir"), "dinle": dinle, "gonder": gonder, "ton": ton,
            "notlar": _metin(d, "notlar", 500)}


_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def ascii_yap(s):
    """ADIF (.adi) yalnız ASCII kabul eder."""
    return re.sub(r"[^\x20-\x7e]", "?", s.translate(_TR).replace("\r", " ").replace("\n", " "))


def adif(qsolar, cagri=""):
    def alan(ad, v):
        v = ascii_yap(str(v))
        return f"<{ad}:{len(v)}>{v}" if v else ""
    satir = ["OrbitShelter gorusme defteri", alan("ADIF_VER", "3.1.4") + alan("PROGRAMID", "OrbitShelter") + "<EOH>"]
    for q in qsolar:
        t = q["utc"]
        mod, alt = ("DIGITALVOICE", "DMR") if q["mod"] == "DMR" else (q["mod"], "")
        satir.append("".join([
            alan("CALL", q["cagri"]), alan("QSO_DATE", t[:10].replace("-", "")), alan("TIME_ON", t[11:19].replace(":", "")),
            alan("FREQ", f"{q['mhz']:.6f}".rstrip("0").rstrip(".")), alan("BAND", bant(q["mhz"])),
            alan("MODE", mod), alan("SUBMODE", alt), alan("RST_SENT", q["rst_g"]), alan("RST_RCVD", q["rst_a"]),
            alan("NAME", q["ad"]), alan("QTH", q["yer"]), alan("COMMENT", q["notlar"]),
            alan("STATION_CALLSIGN", cagri), "<EOR>"]))
    return "\n".join(satir) + "\n"


class Defter:
    TABLO = {"qso": (qso_dogrula, "utc DESC, id DESC"), "role": (role_dogrula, "sehir, ad")}

    def __init__(self, klasor):
        os.makedirs(klasor, exist_ok=True)
        self.yol = os.path.join(klasor, "defter.db")
        with self._db() as db:
            db.executescript(SEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.yol, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def liste(self, tablo):
        with self._db() as db:
            return [dict(r) for r in db.execute(f"SELECT * FROM {tablo} ORDER BY {self.TABLO[tablo][1]}")]

    def qso_al(self, kimlik):
        with self._db() as db:
            kayit = db.execute("SELECT * FROM qso WHERE id = ?", (kimlik,)).fetchone()
            return dict(kayit) if kayit else None

    def ekle(self, tablo, d):
        return self.ekle_cok(tablo, [d])[0]

    def ekle_cok(self, tablo, kayitlar):
        """Hepsi geçerliyse hepsini ekler; biri bozuksa hiçbirini eklemez."""
        temiz = [self.TABLO[tablo][0](d) for d in kayitlar]
        with self._db() as db:
            return [db.execute(f"INSERT INTO {tablo}({','.join(k)}) VALUES({','.join('?' * len(k))})",
                               list(k.values())).lastrowid for k in temiz]

    def degistir(self, tablo, kimlik, d):
        k = self.TABLO[tablo][0](d)
        with self._db() as db:
            return db.execute(f"UPDATE {tablo} SET {','.join(x + '=?' for x in k)} WHERE id=?",
                              [*k.values(), kimlik]).rowcount > 0

    def sil(self, tablo, kimlik):
        with self._db() as db:
            return db.execute(f"DELETE FROM {tablo} WHERE id=?", [kimlik]).rowcount > 0

    def role_csv(self, metin):
        """Başlıklar: ad,sehir,dinle,gonder,ton,notlar — virgül veya noktalı virgülle ayrılmış."""
        metin = metin.lstrip("﻿")
        ilk = metin.splitlines()[0] if metin.strip() else ""
        okuyucu = csv.DictReader(io.StringIO(metin), delimiter=";" if ";" in ilk else ",")
        if not {"ad", "dinle"} <= set(okuyucu.fieldnames or []):
            raise ValueError("CSV başlıkları eksik: en az ad ve dinle olmalı")
        kayitlar = []
        for i, d in enumerate(okuyucu, 2):
            try:
                kayitlar.append(role_dogrula(d))
            except ValueError as e:
                raise ValueError(f"{i}. satır: {e}") from None
        return len(self.ekle_cok("role", kayitlar))
