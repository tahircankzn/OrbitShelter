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

MODLAR = ["FM", "SSB", "CW", "FT8", "FT4", "SSTV", "PKT", "DMR", "JT4", "JT9", "JT65", "MSK144", "Q65", "FST4"]
ADIF_ALTMODLAR = {"DMR": ("DIGITALVOICE", "DMR"), "FT4": ("MFSK", "FT4"), "Q65": ("MFSK", "Q65"), "FST4": ("MFSK", "FST4")}
INTERNET_YAYILIMLARI = {"INTERNET", "ECH", "IRL"}
QSO_EK_ALANLARI = ("ortam", "yayilim", "grid", "uydu_adi", "alis_mhz")
QSO_ESKI_ALANLARI = "id,cagri,utc,mhz,mod,rst_g,rst_a,ad,yer,notlar"
BANTLAR = [("160m", 1.8, 2), ("80m", 3.5, 4), ("60m", 5.06, 5.45), ("40m", 7, 7.3), ("30m", 10.1, 10.15),
           ("20m", 14, 14.35), ("17m", 18.068, 18.168), ("15m", 21, 21.45), ("12m", 24.89, 24.99),
           ("10m", 28, 29.7), ("6m", 50, 54), ("2m", 144, 148), ("70cm", 420, 450), ("23cm", 1240, 1300)]

QSO_SEMA = """CREATE TABLE {tablo}(
    id INTEGER PRIMARY KEY, cagri TEXT NOT NULL, utc TEXT NOT NULL, mhz REAL,
    mod TEXT NOT NULL, rst_g TEXT, rst_a TEXT, ad TEXT, yer TEXT, notlar TEXT,
    ortam TEXT NOT NULL DEFAULT 'rf', yayilim TEXT NOT NULL DEFAULT '',
    grid TEXT NOT NULL DEFAULT '', uydu_adi TEXT NOT NULL DEFAULT '', alis_mhz REAL,
    CHECK ((ortam = 'rf' AND yayilim IN ('', 'SAT'))
           OR (ortam = 'internet' AND yayilim IN ('INTERNET', 'ECH', 'IRL'))),
    CHECK (uydu_adi = '' OR yayilim = 'SAT')
)"""

SEMA = (
    QSO_SEMA.format(tablo="IF NOT EXISTS qso"),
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
    if mhz is None:
        return ""
    return next((ad for ad, a, b in BANTLAR if a <= mhz <= b), "")


def mhz_metin(mhz):
    return "" if mhz is None else f"{mhz:.6f}".rstrip("0").rstrip(".")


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


def _istege_bagli_mhz(deger, ad):
    return None if deger is None or (isinstance(deger, str) and not deger.strip()) else _mhz(deger, ad)


def _qso_ayrintilari(d):
    ortam = d.get("ortam", "rf")
    yayilim = _metin(d, "yayilim").upper()
    grid = str(d.get("grid") or "").strip()
    ciftler = ("[A-R]{2}", "[0-9]{2}", "[A-X]{2}", "[0-9]{2}", "[A-X]{2}", "[0-9]{2}")
    if grid and (not grid.isascii() or len(grid) not in range(2, 13, 2)
                 or any(not re.fullmatch(kalip, grid[i:i + 2], re.IGNORECASE)
                        for i, kalip in zip(range(0, len(grid), 2), ciftler))):
        raise ValueError("Maidenhead karesi geçersiz")
    uydu_adi = str(d.get("uydu_adi") or "").strip()
    if uydu_adi and not re.fullmatch(r"[ -~]{1,48}", uydu_adi):
        raise ValueError("Uydu adı en fazla 48 ASCII karakter olmalı")
    if ortam == "internet":
        yayilim = yayilim or "INTERNET"
        if yayilim not in INTERNET_YAYILIMLARI or uydu_adi:
            raise ValueError("İnternet görüşmesinde RF uydu bilgisi kullanılamaz")
    elif ortam == "rf":
        if yayilim not in ("", "SAT"):
            raise ValueError("RF görüşmesinde internet yayılımı kullanılamaz")
        if uydu_adi:
            yayilim = "SAT"
    else:
        raise ValueError("Görüşme bağlantısı geçersiz")
    return {"ortam": ortam, "yayilim": yayilim, "grid": grid.upper(), "uydu_adi": uydu_adi,
            "alis_mhz": _istege_bagli_mhz(d.get("alis_mhz"), "Alış frekansı")}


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
            "mhz": _istege_bagli_mhz(d.get("mhz"), "Frekans"), "mod": mod, "rst_g": _metin(d, "rst_g", 10),
            "rst_a": _metin(d, "rst_a", 10), "ad": _metin(d, "ad"), "yer": _metin(d, "yer"),
            "notlar": _metin(d, "notlar", 500), **_qso_ayrintilari(d)}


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


def adif_alanlari(q, cagri):
    t = q["utc"]
    mod, alt = ADIF_ALTMODLAR.get(q["mod"], (q["mod"], ""))
    gonderilen_mhz, alinan_mhz = q.get("mhz"), q.get("alis_mhz")
    grid = q.get("grid") or ""
    # Beklemek, ADIF'te kart istendiği veya gönderim kuyruğuna alındığı anlamına gelmez.
    giden = {"gonderildi": "Y", "istenmedi": "N"}.get(q.get("qsl_giden"), "")
    gelen = {"alindi": "Y", "istenmedi": "I"}.get(q.get("qsl_gelen"), "")
    return {
        "CALL": q["cagri"], "QSO_DATE": t[:10].replace("-", ""), "TIME_ON": t[11:19].replace(":", ""),
        "FREQ": mhz_metin(gonderilen_mhz), "BAND": bant(gonderilen_mhz),
        "FREQ_RX": mhz_metin(alinan_mhz), "BAND_RX": bant(alinan_mhz),
        "MODE": mod, "SUBMODE": alt, "RST_SENT": q["rst_g"], "RST_RCVD": q["rst_a"],
        "NAME": q["ad"], "QTH": q["yer"], "COMMENT": q["notlar"],
        "GRIDSQUARE": grid[:8], "GRIDSQUARE_EXT": grid[8:],
        "PROP_MODE": q.get("yayilim"), "SAT_NAME": q.get("uydu_adi"),
        "STATION_CALLSIGN": cagri, "QSL_SENT": giden, "QSL_RCVD": gelen,
        "QSLSDATE": (q.get("gonderim_tarihi") or "").replace("-", "") if giden == "Y" else "",
        "QSLRDATE": (q.get("alim_tarihi") or "").replace("-", "") if gelen == "Y" else "",
    }


def adif_satiri(alanlar):
    parcalar = []
    for ad, deger in alanlar.items():
        v = "" if deger is None else ascii_yap(str(deger))
        if v:
            parcalar.append(f"<{ad}:{len(v)}>{v}")
    return "".join(parcalar)


def adif_belgesi(satirlar):
    baslik = adif_satiri({"ADIF_VER": "3.1.4", "PROGRAMID": "OrbitShelter"})
    return "OrbitShelter gorusme defteri\n" + baslik + "<EOH>\n" + "".join(satir + "\n" for satir in satirlar)


def adif(qsolar, cagri=""):
    return adif_belgesi(adif_satiri(adif_alanlari(q, cagri)) + "<EOR>" for q in qsolar)


class Defter:
    TABLO = {"qso": (qso_dogrula, "utc DESC, id DESC"), "role": (role_dogrula, "sehir, ad")}

    def __init__(self, klasor):
        os.makedirs(klasor, exist_ok=True)
        self.yol = os.path.join(klasor, "defter.db")
        # QSO tablosunu değiştirirken QSL satırlarına ON DELETE CASCADE uygulanmamalı.
        with self._db(yabanci_anahtar=False) as db:
            db.execute("BEGIN IMMEDIATE")
            tablolar = {s[0] for s in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            qsl_gecisi = "qsl_details" not in tablolar
            qso_gecisi = "qso" in tablolar and not any(s["name"] == "ortam" for s in db.execute("PRAGMA table_info(qso)"))
            if qsl_gecisi and tablolar:
                self._yedekle("qsl-oncesi")
            elif qso_gecisi:
                self._yedekle("qso-oncesi")
            if qso_gecisi:
                self._qso_gecisi(db)
            for sorgu in SEMA:
                db.execute(sorgu)
            if qsl_gecisi:
                for sorgu in QSL_SEMA:
                    db.execute(sorgu)
            if (qso_gecisi or qsl_gecisi) and db.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Defter geçişinde geçersiz ilişki bulundu")

    @staticmethod
    def _qso_gecisi(db):
        bagli_nesneler = db.execute("""
            SELECT sql FROM sqlite_master WHERE tbl_name = 'qso' AND type IN ('index', 'trigger') AND sql IS NOT NULL
        """).fetchall()
        db.execute(QSO_SEMA.format(tablo="qso_yeni"))
        db.execute(f"INSERT INTO qso_yeni({QSO_ESKI_ALANLARI}) SELECT {QSO_ESKI_ALANLARI} FROM qso")
        db.execute("DROP TABLE qso")
        db.execute("ALTER TABLE qso_yeni RENAME TO qso")
        for nesne in bagli_nesneler:
            db.execute(nesne["sql"])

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
    def _db(self, *, yabanci_anahtar=True):
        db = sqlite3.connect(self.yol, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON" if yabanci_anahtar else "PRAGMA foreign_keys = OFF")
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
                SELECT q.cagri, q.utc, q.mhz, q.mod, q.ortam, q.yayilim, q.grid, q.uydu_adi, q.alis_mhz,
                       d.giden, d.gelen, d.gonderim_tarihi, d.alim_tarihi, d.notlar, d.surum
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
        with self._db() as db:
            if tablo == "qso" and not all(a in d for a in QSO_EK_ALANLARI):
                db.execute("BEGIN IMMEDIATE")
                onceki = db.execute("SELECT * FROM qso WHERE id = ?", (kimlik,)).fetchone()
                if onceki:
                    d = {**{a: onceki[a] for a in QSO_EK_ALANLARI}, **d}
            k = self.TABLO[tablo][0](d)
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
