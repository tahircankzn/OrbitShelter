"""APRS çözücü: telsizin sesinden (144.800 MHz, AFSK 1200 baud) paketleri çözer, istasyonları konumlarıyla tutar.

Zincir: ses → işaret/boşluk (1200/2200 Hz) ilinti → bit saati (DPLL) → NRZI → HDLC (bayrak, bit doldurma, FCS) → AX.25 → APRS.
Yalnız dinler; hiçbir şey göndermez.
"""
import queue
import threading
import time
import wave

import numpy as np

ORNEK = 22050
BAUD = 1200
ISARET, BOSLUK = 1200.0, 2200.0


# ---------------------------------------------------------------- demodülatör
class Afsk1200:
    def __init__(self, fs=ORNEK, bosluk_kazanc=1.0):
        self.fs, self.kazanc = fs, bosluk_kazanc
        self.n = max(4, round(fs / BAUD))           # bir bit boyu ilinti penceresi
        t = np.arange(self.n) / fs
        self._m = np.exp(-2j * np.pi * ISARET * t)[::-1]
        self._b = np.exp(-2j * np.pi * BOSLUK * t)[::-1]
        # 800-2600 Hz bant geçiren (pencereli sinc): bant dışı gürültüyü atar
        k = np.arange(-48, 49)
        bp = (2 * 2600 / fs * np.sinc(2 * 2600 / fs * k) - 2 * 800 / fs * np.sinc(2 * 800 / fs * k)) * np.hamming(len(k))
        self._bp = bp.astype(np.float32)
        self._gecmis = np.zeros(self.n - 1 + len(k) - 1, dtype=np.float32)
        self._dgecmis = np.zeros(self.n // 2, dtype=np.float32)
        self.adim = BAUD / fs                       # bit saati her örnekte bu kadar ilerler
        self.faz, self.onceki_d, self.onceki_sembol = 0.0, 0.0, 0
        self.yazmac, self.birler, self.bitler, self.cerceve_ici = 0, 0, [], False

    def isle(self, ornekler):
        """float örnekler (−1..1) → FCS'i doğrulanmış AX.25 çerçeveleri."""
        x = np.concatenate([self._gecmis, np.asarray(ornekler, dtype=np.float32)])
        self._gecmis = x[-(len(self._gecmis)):]
        x = np.convolve(x, self._bp, mode="valid")
        m = np.convolve(x, self._m, mode="valid")
        b = np.convolve(x, self._b, mode="valid")
        d = np.concatenate([self._dgecmis, (np.abs(m) - self.kazanc * np.abs(b)).astype(np.float32)])
        self._dgecmis = d[-len(self._dgecmis):]
        d = np.convolve(d, np.ones(len(self._dgecmis) + 1, dtype=np.float32) / (len(self._dgecmis) + 1), mode="valid")   # yarım bit yumuşatma
        cikan = []
        faz, adim, onceki = self.faz, self.adim, self.onceki_d
        for v in d.tolist():
            if (v > 0) != (onceki > 0):             # sembol geçişi: saati bit ortasına çek
                faz -= (faz - 0.5) * 0.3      # geçiş iki örnekleme arasının ortasında (0,5) olmalı
            onceki = v
            faz += adim
            if faz >= 1.0:
                faz -= 1.0
                sembol = 1 if v > 0 else 0
                bit = 1 if sembol == self.onceki_sembol else 0     # NRZI: değişmezse 1
                self.onceki_sembol = sembol
                c = self._hdlc(bit)
                if c is not None:
                    cikan.append(c)
        self.faz, self.onceki_d = faz, onceki
        return cikan

    def _hdlc(self, bit):
        self.yazmac = ((self.yazmac >> 1) | (bit << 7)) & 0xFF
        if self.yazmac == 0x7E:                     # bayrak
            cerceve = None
            if self.cerceve_ici and len(self.bitler) >= 8 * 18:
                cerceve = _bitten_bayta(self.bitler[:-7])
            self.bitler, self.birler, self.cerceve_ici = [], 0, True
            return cerceve if cerceve and fcs_dogru(cerceve) else None
        if not self.cerceve_ici:
            return None
        if bit:
            self.birler += 1
            if self.birler > 6:                     # iptal
                self.cerceve_ici, self.bitler = False, []
                return None
            self.bitler.append(1)
        else:
            if self.birler != 5:                    # beş birden sonraki 0 doldurmadır, atılır
                self.bitler.append(0)
            self.birler = 0
        if len(self.bitler) > 8 * 400:
            self.cerceve_ici, self.bitler = False, []
        return None


class CokluAfsk:
    """Telsizin ses çıkışı yüksek tonu (2200 Hz) bastırır; farklı ton dengeleriyle birkaç çözücü birlikte çalışır,
    aynı paket bir kez sayılır."""

    def __init__(self, fs=ORNEK, kazanclar=(1.0, 1.7, 2.8)):
        self.cozuculer = [Afsk1200(fs, k) for k in kazanclar]
        self._son = {}

    def isle(self, ornekler, an=None):
        an = time.time() if an is None else an
        self._son = {c: t for c, t in self._son.items() if an - t < 3}
        cikan = []
        for d in self.cozuculer:
            for c in d.isle(ornekler):
                if c not in self._son:
                    self._son[c] = an
                    cikan.append(c)
        return cikan


def _bitten_bayta(bitler):
    n = len(bitler) // 8
    return bytes(sum(bitler[i * 8 + j] << j for j in range(8)) for i in range(n))


def crc16(veri):
    crc = 0xFFFF
    for b in veri:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def fcs_dogru(c):
    return len(c) > 2 and crc16(c[:-2]) == (c[-2] | c[-1] << 8)


# ---------------------------------------------------------------- AX.25
def _adres(b):
    ad = bytes(x >> 1 for x in b[:6]).decode("ascii", "replace").strip()
    ssid = (b[6] >> 1) & 0x0F
    return f"{ad}-{ssid}" if ssid else ad, bool(b[6] & 0x80), bool(b[6] & 0x01)


def ax25(c):
    """FCS'li çerçeve → {hedef, kaynak, yol, bilgi} ya da None"""
    c = c[:-2]
    if len(c) < 16:
        return None
    hedef, _, son = _adres(c[0:7])
    kaynak, _, son = _adres(c[7:14])
    yol, i = [], 14
    while not son and i + 7 <= len(c):
        a, h, son = _adres(c[i:i + 7])
        yol.append(a + ("*" if h else ""))
        i += 7
    if i + 2 > len(c) or c[i] != 0x03 or c[i + 1] != 0xF0:
        return None
    return {"hedef": hedef, "kaynak": kaynak, "yol": yol, "bilgi": c[i + 2:].decode("latin-1")}


# ---------------------------------------------------------------- APRS
def _konum_duz(s):
    """'4012.34N/02904.56E>' → (enlem, boylam, tablo, simge, kalan)"""
    try:
        e = int(s[0:2]) + float(s[2:7].replace(" ", "0")) / 60
        b = int(s[9:12]) + float(s[12:17].replace(" ", "0")) / 60
    except ValueError:
        return None
    if s[7] not in "NS" or s[17] not in "EW":
        return None
    return (-e if s[7] == "S" else e), (-b if s[17] == "W" else b), s[8], s[18], s[19:]


def _konum_sikisik(s):
    if len(s) < 13:
        return None
    try:
        y = sum((ord(ch) - 33) * 91 ** (3 - i) for i, ch in enumerate(s[1:5]))
        x = sum((ord(ch) - 33) * 91 ** (3 - i) for i, ch in enumerate(s[5:9]))
    except TypeError:
        return None
    return 90 - y / 380926, -180 + x / 190463, s[0], s[9], s[13:]


def _mic_e(hedef, bilgi):
    h = hedef.split("-")[0]
    if len(h) != 6 or len(bilgi) < 9:
        return None
    rakam = ""
    for ch in h:
        if ch.isdigit():
            rakam += ch
        elif "A" <= ch <= "J":
            rakam += str(ord(ch) - 65)
        elif "P" <= ch <= "Y":
            rakam += str(ord(ch) - 80)
        elif ch in "KLZ":
            rakam += "0"
        else:
            return None
    enlem = int(rakam[0:2]) + (int(rakam[2:4]) + int(rakam[4:6]) / 100) / 60
    if not ("P" <= h[3] <= "Z"):
        enlem = -enlem
    boy_ek = 100 if "P" <= h[4] <= "Z" else 0
    bati = "P" <= h[5] <= "Z"
    d = ord(bilgi[1]) - 28 + boy_ek
    if 180 <= d <= 189:
        d -= 80
    elif 190 <= d <= 199:
        d -= 190
    m = ord(bilgi[2]) - 28
    if m >= 60:
        m -= 60
    hm = ord(bilgi[3]) - 28
    boylam = d + (m + hm / 100) / 60
    if bati:
        boylam = -boylam
    sp, dc, se = ord(bilgi[4]) - 28, ord(bilgi[5]) - 28, ord(bilgi[6]) - 28
    hiz = (sp * 10 + dc // 10) % 800
    yon = ((dc % 10) * 100 + se) % 400
    return enlem, boylam, bilgi[8], bilgi[7], bilgi[9:], hiz * 1.852, yon


def cozumle(p):
    """AX.25 paketi → APRS istasyon bilgisi (konum varsa enlem/boylam)."""
    b = p["bilgi"]
    if not b:
        return None
    r = {"cagri": p["kaynak"], "yol": p["yol"], "ham": b[:200]}
    tur = b[0]
    k = None
    if tur in "!=/@":
        g = b[1:] if tur in "!=" else b[8:]
        k = _konum_sikisik(g) if g and not g[0].isdigit() else _konum_duz(g) if len(g) >= 19 else None
        r["tur"] = "konum"
    elif tur in "`'\x1c\x1d":
        mk = _mic_e(p["hedef"], b)
        if mk:
            k = mk[:5]
            r["hiz_kmh"], r["yon"] = round(mk[5]), mk[6]
        r["tur"] = "konum"
    elif tur == ";" and len(b) > 18:                # nesne
        r["cagri"], g = b[1:10].strip(), b[18:]
        k = _konum_sikisik(g) if g and not g[0].isdigit() else _konum_duz(g) if len(g) >= 19 else None
        r["tur"] = "nesne"
    elif tur == ">":
        r["tur"], r["yorum"] = "durum", b[1:].strip()[:120]
    elif tur == ":":
        r["tur"], r["yorum"] = "mesaj", b[11:].strip()[:120]
    elif tur == "T":
        r["tur"] = "telemetri"
    else:
        r["tur"] = "diger"
    if k:
        enlem, boylam, tablo, simge, kalan = k
        if -90 <= enlem <= 90 and -180 <= boylam <= 180:
            r.update(enlem=round(enlem, 5), boylam=round(boylam, 5), simge=tablo + simge)
            yorum = kalan.strip()
            if len(yorum) >= 7 and yorum[3] == "/" and yorum[:3].isdigit() and yorum[4:7].isdigit():   # yön/hız
                r["yon"], r["hiz_kmh"] = int(yorum[:3]), round(int(yorum[4:7]) * 1.852)
                yorum = yorum[7:]
            r["yorum"] = "".join(ch for ch in yorum if ch.isprintable())[:120]
    return r


# simgeler: birincil tablodaki yaygın olanlar
SIMGE = {">": "Araç", "-": "Ev", "[": "Yaya", "k": "Kamyon", "u": "Kamyon", "_": "Hava istasyonu", "#": "Digipeater",
         "&": "Ağ geçidi", "r": "Röle", "b": "Bisiklet", "<": "Motosiklet", "j": "Cip", "v": "Minibüs", "Y": "Yat",
         "s": "Tekne", "'": "Uçak", "^": "Uçak", "O": "Balon", "y": "Ev (Yagi)", "a": "Ambulans", "f": "İtfaiye", "U": "Otobüs"}


# ---------------------------------------------------------------- canlı alıcı
class AprsAlici:
    """Mikrofondan (telsizin ses çıkışı) sürekli dinler, istasyonları tutar."""

    def __init__(self, akis=None):
        self._akis_ac = akis or self._mikrofon
        self._kilit = threading.Lock()
        self._akis, self._kuyruk, self._is = None, queue.Queue(maxsize=200), None
        self.istasyonlar, self.paketler = {}, []
        self.acik, self.hata, self.seviye, self.paket_say, self.bas = False, "", 0.0, 0, 0.0

    @staticmethod
    def _mikrofon(aygit, geri):
        import sounddevice as sd
        no = None
        if aygit:
            no = next((i for i, d in enumerate(sd.query_devices()) if d["hostapi"] == 0 and d["max_input_channels"] and d["name"] == aygit), None)
        return sd.RawInputStream(samplerate=ORNEK, channels=1, dtype="int16", device=no, blocksize=2048,
                                 callback=lambda veri, *_: geri(bytes(veri)))

    def basla(self, aygit=""):
        with self._kilit:
            if self.acik:
                return
            self.hata, self.bas = "", time.time()
            self._kuyruk = queue.Queue(maxsize=200)
            try:
                self._akis = self._akis_ac(aygit, self._gelen)
                self._akis.start()
            except Exception as e:
                self._akis = None
                self.hata = "Ses girişi açılamadı"
                raise ValueError(self.hata) from e
            self.acik = True
            self._is = threading.Thread(target=self._cozucu, daemon=True)
            self._is.start()

    def dur(self):
        with self._kilit:
            a, self._akis, self.acik = self._akis, None, False
            self._kuyruk.put(None)
            if a:
                try:
                    a.stop()
                    a.close()
                except Exception:
                    pass
            self.seviye = 0.0

    def _gelen(self, veri):
        try:
            self._kuyruk.put_nowait(veri)
        except queue.Full:
            pass

    def _cozucu(self):
        dm = CokluAfsk(ORNEK)
        k = self._kuyruk
        while True:
            veri = k.get()
            if veri is None:
                return
            x = np.frombuffer(veri, dtype=np.int16).astype(np.float32) / 32768
            self.seviye = max(float(np.abs(x).max()) if len(x) else 0.0, self.seviye * 0.8)
            for c in dm.isle(x):
                self.paket(c)

    def paket(self, cerceve, an=None):
        p = ax25(cerceve)
        if not p:
            return None
        r = cozumle(p)
        if not r:
            return None
        self.ekle(r, an)
        return r

    def ekle(self, r, an=None, deneme=False):
        an = an or time.time()
        with self._kilit:
            self.paket_say += 1
            self.paketler = ([{"t": an, "kaynak": r["cagri"], "yol": r["yol"], "bilgi": r["ham"]}] + self.paketler)[:100]
            eski = self.istasyonlar.get(r["cagri"], {})
            yeni = {**eski, **{k: v for k, v in r.items() if k != "ham"}, "t": an, "say": eski.get("say", 0) + 1, "deneme": deneme}
            if "enlem" in r:
                yeni["iz"] = (eski.get("iz", []) + [[r["enlem"], r["boylam"]]])[-50:]
            self.istasyonlar[r["cagri"]] = yeni

    def deneme(self, konum):
        """Telsiz bağlı değilken ekranı görmek için uydurma istasyonlar (DENEME diye işaretli)."""
        e, b = konum or (40.19, 29.06)
        ornek = [("TA7DEN-9", 0.08, 0.12, "/>", "Mobil, Mudanya yolu", 220, 54), ("TA7DEN", -0.03, -0.05, "/-", "Ev istasyonu", None, None),
                 ("TB7DEN-7", 0.02, 0.09, "/[", "Yürüyüşte, Uludağ", 140, 4), ("DENEME-10", 0.25, -0.3, "/#", "Digipeater", None, None),
                 ("TA7DEN-1", -0.18, 0.31, "/_", "Hava: 12°C, rüzgâr 9 km/s", None, None)]
        with self._kilit:
            for k in [k for k, v in self.istasyonlar.items() if v.get("deneme")]:
                del self.istasyonlar[k]
        for cagri, de, db, simge, yorum, yon, hiz in ornek:
            r = {"cagri": cagri, "yol": ["WIDE1-1"], "ham": "DENEME", "tur": "konum", "enlem": round(e + de, 4), "boylam": round(b + db, 4),
                 "simge": simge, "yorum": yorum}
            if yon is not None:
                r.update(yon=yon, hiz_kmh=hiz)
            self.ekle(r, deneme=True)

    def durum(self, konum=None):
        from .havalimani import _km
        with self._kilit:
            ist = []
            for s in sorted(self.istasyonlar.values(), key=lambda s: -s["t"]):
                s = dict(s)
                if konum and "enlem" in s:
                    s["km"] = round(_km(*konum, s["enlem"], s["boylam"]), 1)
                s["simge_ad"] = SIMGE.get(s.get("simge", "  ")[1:], "")
                ist.append(s)
            return {"acik": self.acik, "hata": self.hata, "seviye": round(self.seviye, 3), "paket_say": self.paket_say,
                    "bas": self.bas if self.acik else None, "istasyonlar": ist, "paketler": self.paketler[:30]}


def dosya_coz(yol):
    """Bir WAV kaydındaki APRS paketleri (kayıtlar sayfasından)."""
    with wave.open(yol, "rb") as w:
        fs, n, ks = w.getframerate(), w.getnframes(), w.getnchannels()
        dm, cikan, sn = CokluAfsk(fs), [], 0.0
        while True:
            ham = w.readframes(fs * 5)
            if not ham:
                break
            x = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768
            if ks > 1:
                x = x.reshape(-1, ks).mean(axis=1)
            cikan += dm.isle(x, sn)
            sn += len(x) / fs
    return [r for r in (cozumle(p) for p in (ax25(c) for c in cikan) if p) if r]


# ---------------------------------------------------------------- testler için kodlayıcı
def kodla_cerceve(kaynak, hedef, bilgi, yol=()):
    def adres(a, son):
        ad, _, ssid = a.partition("-")
        return bytes(ord(ch) << 1 for ch in ad.ljust(6)[:6]) + bytes([0x60 | (int(ssid or 0) << 1) | (1 if son else 0)])
    adresler = [hedef, kaynak, *yol]
    c = b"".join(adres(a, i == len(adresler) - 1) for i, a in enumerate(adresler)) + b"\x03\xf0" + bilgi.encode("latin-1")
    f = crc16(c)
    return c + bytes([f & 0xFF, f >> 8])


def kodla_ses(cerceve, fs=ORNEK, bayrak=30):
    bitler = []
    for _ in range(bayrak):
        bitler += [(0x7E >> i) & 1 for i in range(8)]
    birler = 0
    for b in cerceve:
        for i in range(8):
            bit = (b >> i) & 1
            bitler.append(bit)
            birler = birler + 1 if bit else 0
            if birler == 5:
                bitler.append(0)
                birler = 0
    for _ in range(3):
        bitler += [(0x7E >> i) & 1 for i in range(8)]
    sembol, frek = 0, []
    for bit in bitler:
        if bit == 0:
            sembol ^= 1
        frek.append(ISARET if sembol else BOSLUK)
    adet = np.diff(np.round(np.arange(len(frek) + 1) * fs / BAUD).astype(int))
    f = np.repeat(frek, adet)
    return (0.5 * np.sin(2 * np.pi * np.cumsum(f) / fs)).astype(np.float32)


def kaydet_wav(yol, x, fs=ORNEK):
    with wave.open(yol, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())

