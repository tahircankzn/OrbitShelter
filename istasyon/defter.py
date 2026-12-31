"""Görüşme defteri ve röle rehberi (SQLite) + ADIF / CSV."""
import csv
import io
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from .ayarlar import CAGRI_RE

MODLAR = ["FM", "SSB", "CW", "FT8", "SSTV", "PKT", "DMR"]
BANTLAR = [("160m", 1.8, 2), ("80m", 3.5, 4), ("60m", 5.06, 5.45), ("40m", 7, 7.3), ("30m", 10.1, 10.15),
           ("20m", 14, 14.35), ("17m", 18.068, 18.168), ("15m", 21, 21.45), ("12m", 24.89, 24.99),
           ("10m", 28, 29.7), ("6m", 50, 54), ("2m", 144, 148), ("70cm", 420, 450), ("23cm", 1240, 1300)]

SEMA = (
    """CREATE TABLE IF NOT EXISTS qso(id INTEGER PRIMARY KEY, cagri TEXT NOT NULL, utc TEXT NOT NULL, mhz REAL NOT NULL,
       mod TEXT NOT NULL, rst_g TEXT, rst_a TEXT, ad TEXT, yer TEXT, notlar TEXT)""",
    """CREATE TABLE IF NOT EXISTS role(id INTEGER PRIMARY KEY, ad TEXT NOT NULL, sehir TEXT, dinle REAL NOT NULL,
       gonder REAL NOT NULL, ton REAL, notlar TEXT)""",
)

QSL_SEMA = (
    """CREATE TABLE qsl_details(
       qso_id INTEGER PRIMARY KEY REFERENCES qso(id) ON DELETE CASCADE,
       giden TEXT NOT NULL DEFAULT 'bekliyor' CHECK(giden IN ('bekliyor', 'gonderildi', 'istenmedi')),
       gelen TEXT NOT NULL DEFAULT 'bekliyor' CHECK(gelen IN ('bekliyor', 'alindi', 'istenmedi')),
       gonderim_tarihi TEXT NOT NULL DEFAULT '' CHECK(gonderim_tarihi = '' OR giden = 'gonderildi'),
       alim_tarihi TEXT NOT NULL DEFAULT '' CHECK(alim_tarihi = '' OR gelen = 'alindi'),
       notlar TEXT NOT NULL DEFAULT '' CHECK(length(notlar) <= 500),
       surum TEXT NOT NULL DEFAULT (lower(hex(randomblob(16))))
    )""",
    "INSERT INTO qsl_details(qso_id) SELECT id FROM qso",
    """CREATE TRIGGER qsl_qso_ekle AFTER INSERT ON qso BEGIN
         INSERT INTO qsl_details(qso_id) VALUES(NEW.id);
       END""",
    """CREATE TRIGGER qsl_qso_duzenle AFTER UPDATE ON qso BEGIN
         UPDATE qsl_details SET surum = lower(hex(randomblob(16))) WHERE qso_id = NEW.id;
       END""",
)


class QslDurumDegisti(ValueError):
    pass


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
        # Beklemek, ADIF'te kart istendiği veya gönderim kuyruğuna alındığı anlamına gelmez.
        giden = {"gonderildi": "Y", "istenmedi": "N"}.get(q.get("qsl_giden"), "")
        gelen = {"alindi": "Y", "istenmedi": "I"}.get(q.get("qsl_gelen"), "")
        gonderim = q.get("gonderim_tarihi") or ""
        alim = q.get("alim_tarihi") or ""
        satir.append("".join([
            alan("CALL", q["cagri"]), alan("QSO_DATE", t[:10].replace("-", "")), alan("TIME_ON", t[11:19].replace(":", "")),
            alan("FREQ", f"{q['mhz']:.6f}".rstrip("0").rstrip(".")), alan("BAND", bant(q["mhz"])),
            alan("MODE", mod), alan("SUBMODE", alt), alan("RST_SENT", q["rst_g"]), alan("RST_RCVD", q["rst_a"]),
            alan("NAME", q["ad"]), alan("QTH", q["yer"]), alan("COMMENT", q["notlar"]),
            alan("STATION_CALLSIGN", cagri), alan("QSL_SENT", giden), alan("QSL_RCVD", gelen),
            alan("QSLSDATE", gonderim.replace("-", "") if giden == "Y" else ""),
            alan("QSLRDATE", alim.replace("-", "") if gelen == "Y" else ""), "<EOR>"]))
    return "\n".join(satir) + "\n"


class Defter:
    TABLO = {"qso": (qso_dogrula, "utc DESC, id DESC"), "role": (role_dogrula, "sehir, ad")}

    def __init__(self, klasor):
        os.makedirs(klasor, exist_ok=True)
        self.yol = os.path.join(klasor, "defter.db")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            tablolar = {s[0] for s in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            qsl_gecisi = "qsl_details" not in tablolar
            if qsl_gecisi and tablolar:
                self._yedekle("qsl-oncesi")
            for sorgu in SEMA:
                db.execute(sorgu)
            if qsl_gecisi:
                for sorgu in QSL_SEMA:
                    db.execute(sorgu)

    def _yedekle(self, neden):
        """Yazma kilidi tutulurken ayrı bir bağlantıyla son kaydedilmiş defteri kopyala."""
        damga = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        with NamedTemporaryFile(dir=Path(self.yol).parent, prefix=f".defter-{neden}-{damga}-",
                                suffix=".tmp", delete=False) as dosya:
            gecici = Path(dosya.name)
        yedek_yolu = gecici.with_name(gecici.stem[1:] + ".db")
        try:
            with self._db() as kaynak, closing(sqlite3.connect(gecici)) as yedek:
                kaynak.backup(yedek)
                yedek.execute("PRAGMA journal_mode=DELETE")
                if yedek.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError("Defter yedeği doğrulanamadı")
            os.replace(gecici, yedek_yolu)
            return yedek_yolu.name
        finally:
            gecici.unlink(missing_ok=True)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.yol, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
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

    def qsl_listesi(self, giden=None, gelen=None):
        with self._db() as db:
            return [dict(k) for k in self._qsl_kayitlari(db, giden, gelen)]

    @staticmethod
    def _qsl_kayitlari(db, giden=None, gelen=None):
        return db.execute("""
            SELECT q.*, COALESCE(d.giden, 'bekliyor') AS qsl_giden, COALESCE(d.gelen, 'bekliyor') AS qsl_gelen,
                   d.gonderim_tarihi, d.alim_tarihi
            FROM qso AS q LEFT JOIN qsl_details AS d ON d.qso_id = q.id
            WHERE (:giden IS NULL OR COALESCE(d.giden, 'bekliyor') = :giden)
              AND (:gelen IS NULL OR COALESCE(d.gelen, 'bekliyor') = :gelen)
            ORDER BY q.utc DESC, q.id DESC
        """, {"giden": giden, "gelen": gelen})

    def qsl_durumu_al(self, kimlik):
        with self._db() as db:
            kayit = db.execute("""
                SELECT q.cagri, q.utc, q.mhz, q.mod, d.giden, d.gelen, d.gonderim_tarihi, d.alim_tarihi, d.notlar, d.surum
                FROM qso AS q JOIN qsl_details AS d ON d.qso_id = q.id WHERE q.id = ?
            """, (kimlik,)).fetchone()
            return dict(kayit) if kayit else None

    def qsl_durumu_yaz(self, kimlik, veri):
        with self._db() as db:
            kayit = db.execute("""
                UPDATE qsl_details SET giden = :giden, gelen = :gelen, gonderim_tarihi = :gonderim_tarihi,
                    alim_tarihi = :alim_tarihi, notlar = :notlar, surum = lower(hex(randomblob(16)))
                WHERE qso_id = :kimlik AND surum = :surum RETURNING surum
            """, {**veri, "kimlik": kimlik}).fetchone()
            if kayit:
                return kayit["surum"]
            if db.execute("SELECT 1 FROM qso WHERE id = ?", (kimlik,)).fetchone():
                raise QslDurumDegisti("QSL kaydı değişti. Durum ekranını yeniden açın.")
            return None

    def ekle(self, tablo, d):
        return self.ekle_cok(tablo, [d])[0]

    def ekle_cok(self, tablo, kayitlar):
        """Hepsi geçerliyse hepsini ekler; biri bozuksa hiçbirini eklemez."""
        temiz = [self.TABLO[tablo][0](d) for d in kayitlar]
        with self._db() as db:
            return [self._ekle(db, tablo, k) for k in temiz]

    @staticmethod
    def _ekle(db, tablo, kayit):
        return db.execute(f"INSERT INTO {tablo}({','.join(kayit)}) VALUES({','.join('?' * len(kayit))})",
                          list(kayit.values())).lastrowid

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
