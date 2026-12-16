"""SSTV çözücü: ses kaydındaki (WAV) SSTV resimlerini bulur ve PNG olarak kaydeder.

ISS resim yayınlarında genelde PD120 (bazen PD180) kullanılır. Desteklenen modlar: PD50/90/120/160/180/240/290,
Robot 36, Martin 1, Scottie 1. Zincir: anlık frekans (analitik sinyal) → VIS kodu → senkron darbeleri (eğim düzeltmeli)
→ piksel örnekleme → renk dönüşümü.
"""
import os
import re
import wave

import numpy as np

SIYAH, BEYAZ, SENKRON = 1500.0, 2300.0, 1200.0


def _pd(ad, piksel_ms, gen, sat):
    s = piksel_ms * gen
    return {"ad": ad, "tur": "pd", "gen": gen, "sat": sat, "sync": 20.0, "ilk": 0.0,
            "T": 20.0 + 2.08 + 4 * s, "parca": [(22.08 + i * s, s) for i in range(4)]}


MODLAR = {
    93: _pd("PD50", 0.286, 320, 256), 99: _pd("PD90", 0.532, 320, 256), 95: _pd("PD120", 0.190, 640, 496),
    98: _pd("PD160", 0.382, 512, 400), 96: _pd("PD180", 0.286, 640, 496), 97: _pd("PD240", 0.382, 640, 496),
    94: _pd("PD290", 0.286, 800, 616),
    8: {"ad": "Robot 36", "tur": "robot36", "gen": 320, "sat": 240, "sync": 9.0, "ilk": 0.0, "T": 150.0,
        "parca": [(12.0, 88.0), (106.0, 44.0)]},
    44: {"ad": "Martin 1", "tur": "gbr", "gen": 320, "sat": 256, "sync": 4.862, "ilk": 0.0, "T": 446.446,
         "parca": [(5.434, 146.432), (152.438, 146.432), (299.442, 146.432)]},
    60: {"ad": "Scottie 1", "tur": "gbr", "gen": 320, "sat": 256, "sync": 9.0, "ilk": 9.0 + 279.48, "T": 428.22,
         "parca": [(-277.98, 138.24), (-138.24, 138.24), (10.5, 138.24)]},
}
AD = re.compile(r"[A-Za-z0-9_.-]{1,80}\.png")


# ---------------------------------------------------------------- anlık frekans
def anlik_frekans(x, fs):
    """Gerçek sinyal → örnek başına frekans (Hz). Uzun kayıtlar örtüşen bloklarla işlenir."""
    n, blok, pay = len(x), 1 << 19, 4096
    f = np.empty(n, dtype=np.float32)
    bas = 0
    while bas < n:
        a, b = max(0, bas - pay), min(n, bas + blok + pay)
        X = np.fft.rfft(x[a:b])
        X[: int(900 * (b - a) / fs)] = 0                       # 900 Hz altı ve 2600 Hz üstü atılır
        X[int(2600 * (b - a) / fs):] = 0
        z = np.fft.irfft(X, b - a)
        H = np.fft.fft(z)
        H[1:(b - a + 1) // 2] *= 2
        H[(b - a) // 2 + 1:] = 0
        za = np.fft.ifft(H)
        fr = np.angle(za[1:] * np.conj(za[:-1])) * fs / (2 * np.pi)
        fr = np.concatenate([fr, fr[-1:]])
        son = min(n, bas + blok)
        f[bas:son] = fr[bas - a: son - a]
        bas = son
    k = max(1, int(fs * 0.00025))                               # ~0,25 ms yumuşatma
    return np.convolve(f, np.ones(k, dtype=np.float32) / k, mode="same")


def _ortalama(f, fs, ms):
    k = max(1, int(fs * ms / 1000))
    c = np.concatenate([[0.0], np.cumsum(f, dtype=np.float64)])
    return ((c[k:] - c[:-k]) / k).astype(np.float32), k


# ---------------------------------------------------------------- VIS
def vis_bul(f, fs):
    """[(resmin başladığı örnek, vis kodu)]"""
    m, k = _ortalama(f, fs, 10)                                 # m[i] = f[i:i+k] ortalaması
    ms = fs / 1000
    yakin = lambda i, hz, tol=70: 0 <= i < len(m) and abs(m[i] - hz) < tol
    bulunan, i = [], int(200 * ms)
    while i < len(m) - int(300 * ms):
        # başlangıç biti: önünde ~1900 Hz öncü ses, kendisi 1200 Hz
        if yakin(i, 1200) and yakin(i - int(40 * ms), 1900, 90) and yakin(i - int(150 * ms), 1900, 90):
            j = i
            while j > i - int(15 * ms) and yakin(j - 1, 1200, 150):   # biti başına hizala
                j -= 1
            bit_bas = j - int(ms * 2)                                # 10 ms pencerenin gecikmesi kadar geri
            merkez = lambda n: bit_bas + int((30 * n + 10) * ms)
            if not yakin(merkez(0), 1200, 80):
                i += int(5 * ms)
                continue
            bitler = []
            for n in range(1, 9):
                v = m[merkez(n)] if merkez(n) < len(m) else 0
                if abs(v - 1100) < 70:
                    bitler.append(1)
                elif abs(v - 1300) < 70:
                    bitler.append(0)
                else:
                    break
            if len(bitler) == 8 and sum(bitler) % 2 == 0:
                kod = sum(b << n for n, b in enumerate(bitler[:7]))
                if kod in MODLAR:
                    bas = bit_bas + int(300 * ms)
                    bulunan.append((bas, kod))
                    i = bas + int(MODLAR[kod]["T"] * ms * 2)
                    continue
            i += int(30 * ms)
        else:
            i += int(2 * ms)
    return bulunan


# ---------------------------------------------------------------- resim
def _senkronlar(f, fs, bas, mod, satir_say):
    """Her satırın senkron darbesinin başlangıcı (örnek), kayma/eğim doğrusal uydurmayla düzeltilir."""
    ms, T = fs / 1000, mod["T"] * fs / 1000
    dusuk = (f < 1350).astype(np.float32)
    s, k = _ortalama(dusuk, fs, mod["sync"])                    # s[i]: i'den başlayan senkron boyunda 1200 Hz oranı
    ilk = bas + mod["ilk"] * ms
    olculen, T_tah, kacan = [], T, 0
    pencere = int(min(T * 0.05, 12 * ms))
    for n in range(satir_say):
        if olculen:                                             # son bulunandan, öğrenilen satır süresiyle tahmin
            n0, j0 = olculen[-1]
            beklenen = int(j0 + (n - n0) * T_tah)
        else:
            beklenen = int(ilk + n * T)
        p = pencere * (1 + min(kacan, 4))
        a, b = max(0, beklenen - p), min(len(s), beklenen + p)
        if a >= b:
            break
        j = a + int(np.argmax(s[a:b]))
        if s[j] > 0.55:
            olculen.append((n, j))
            kacan = 0
            if len(olculen) >= 6:
                son = np.array(olculen[-40:], dtype=np.float64)
                e = np.polyfit(son[:, 0], son[:, 1], 1)[0]
                if 0.99 * T < e < 1.01 * T:
                    T_tah = e
        else:
            kacan += 1
            if kacan > 25:                                      # yayın bitti
                break
    if len(olculen) >= 4:
        n, j = np.array(olculen, dtype=np.float64).T
        for _ in range(3):                                      # aykırıları atarak doğru uydur
            A = np.vstack([n, np.ones_like(n)]).T
            (egim, kes), *_ = np.linalg.lstsq(A, j, rcond=None)
            fark = np.abs(j - (egim * n + kes))
            iyi = fark < max(2 * np.median(fark), 0.3 * ms)
            if iyi.all() or iyi.sum() < 4:
                break
            n, j = n[iyi], j[iyi]
        if 0.98 * T < egim < 1.02 * T:
            son = int(olculen[-1][0]) + 1
            return [kes + egim * i for i in range(satir_say)], son
    return [ilk + i * T for i in range(satir_say)], len(olculen) and olculen[-1][0] + 1


def _orneklle(f, fs, merkezler, yari):
    c = np.concatenate([[0.0], np.cumsum(f, dtype=np.float64)])
    a = np.clip((merkezler - yari).astype(np.int64), 0, len(f) - 1)
    b = np.clip((merkezler + yari).astype(np.int64) + 1, 1, len(f))
    v = (c[b] - c[a]) / np.maximum(b - a, 1)
    return np.clip((v - SIYAH) / (BEYAZ - SIYAH) * 255, 0, 255)


def _ycc(Y, Cr, Cb):
    r = Y + 1.402 * (Cr - 128)
    g = Y - 0.344136 * (Cb - 128) - 0.714136 * (Cr - 128)
    b = Y + 1.772 * (Cb - 128)
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255)


def resim_coz(f, fs, bas, kod):
    mod = MODLAR[kod]
    ms, W = fs / 1000, mod["gen"]
    satir_say = mod["sat"] // 2 if mod["tur"] == "pd" else mod["sat"]
    sync, gecerli = _senkronlar(f, fs, bas, mod, satir_say)
    kanallar = []
    for o, L in mod["parca"]:
        merkez = np.array(sync)[:, None] + (o + (np.arange(W) + 0.5) * L / W) * ms
        kanallar.append(_orneklle(f, fs, merkez.ravel(), max(1.0, L / W * ms * 0.45)).reshape(len(sync), W))
    if mod["tur"] == "pd":
        Y0, Cr, Cb, Y1 = kanallar
        rgb = np.empty((satir_say * 2, W, 3))
        rgb[0::2], rgb[1::2] = _ycc(Y0, Cr, Cb), _ycc(Y1, Cr, Cb)
        gecerli *= 2
    elif mod["tur"] == "robot36":
        Y, C = kanallar
        Cr = np.repeat(C[0::2], 2, axis=0)[:len(Y)]
        Cb = np.repeat(C[1::2], 2, axis=0)[:len(Y)]
        if len(Cb) < len(Y):
            Cb = np.vstack([Cb, Cb[-1:]])
        rgb = _ycc(Y, Cr, Cb)
    else:
        G, B, R = kanallar
        rgb = np.stack([R, G, B], axis=-1)
    return rgb.astype(np.uint8), mod["ad"], int(gecerli)


def wav_oku(yol):
    with wave.open(yol, "rb") as w:
        fs, ks, gen = w.getframerate(), w.getnchannels(), w.getsampwidth()
        ham = w.readframes(w.getnframes())
    if gen != 2:
        raise ValueError("Yalnız 16 bit WAV okunur")
    x = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768
    if ks > 1:
        x = x.reshape(-1, ks).mean(axis=1)
    return x, fs


def coz(yol, klasor):
    """WAV'daki bütün SSTV resimlerini klasor'e PNG olarak yazar; [{ad, mod, satir}]"""
    from PIL import Image
    x, fs = wav_oku(yol)
    if len(x) < fs:
        return []
    f = anlik_frekans(x, fs)
    os.makedirs(klasor, exist_ok=True)
    kok = re.sub(r"[^A-Za-z0-9_-]", "", os.path.splitext(os.path.basename(yol))[0])[:50] or "kayit"
    cikan = []
    for i, (bas, kod) in enumerate(vis_bul(f, fs)):
        rgb, mod_ad, satir = resim_coz(f, fs, bas, kod)
        if satir < 8:
            continue
        ad = f"{kok}_{i + 1}_{mod_ad.replace(' ', '')}.png"
        Image.fromarray(rgb).save(os.path.join(klasor, ad))
        cikan.append({"ad": ad, "mod": mod_ad, "satir": satir, "tam": satir >= rgb.shape[0] * 0.95})
    return cikan


def liste(klasor):
    try:
        adlar = [a for a in os.listdir(klasor) if AD.fullmatch(a)]
    except FileNotFoundError:
        return []
    return [{"ad": a, "t": os.path.getmtime(os.path.join(klasor, a))} for a in sorted(adlar, key=lambda a: -os.path.getmtime(os.path.join(klasor, a)))]


# ---------------------------------------------------------------- testler ve deneme için kodlayıcı
def kodla(rgb, kod, fs=22050, oran=1.0):
    """RGB resmi (sat×gen×3) SSTV sesine çevirir. oran: ses kartı saat hatası benzetimi."""
    mod = MODLAR[kod]
    W = mod["gen"]
    rgb = np.asarray(rgb, dtype=np.float64)
    parcalar = []

    def ton(hz, ms):
        parcalar.append((np.full(1, hz), ms))

    def tarama(v, ms):
        parcalar.append((SIYAH + np.asarray(v) / 255 * (BEYAZ - SIYAH), ms))

    ton(1900, 300); ton(1200, 10); ton(1900, 300); ton(1200, 30)
    bitler = [(kod >> n) & 1 for n in range(7)]
    for b in bitler + [sum(bitler) % 2]:
        ton(1100 if b else 1300, 30)
    ton(1200, 30)
    R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    Y = 0.299 * R + 0.587 * G + 0.114 * B
    Cr, Cb = 128 + (R - Y) * 0.713, 128 + (B - Y) * 0.564
    if mod["tur"] == "pd":
        for s in range(0, mod["sat"], 2):
            ton(1200, 20); ton(1500, 2.08)
            L = mod["parca"][0][1]
            tarama(Y[s], L); tarama((Cr[s] + Cr[s + 1]) / 2, L); tarama((Cb[s] + Cb[s + 1]) / 2, L); tarama(Y[s + 1], L)
    elif mod["tur"] == "robot36":
        for s in range(mod["sat"]):
            ton(1200, 9); ton(1500, 3); tarama(Y[s], 88)
            ton(1500 if s % 2 == 0 else 2300, 4.5); ton(1900, 1.5)
            tarama((Cr if s % 2 == 0 else Cb)[s][::2].repeat(2)[:W], 44)
    elif kod == 44:
        for s in range(mod["sat"]):
            ton(1200, 4.862); ton(1500, 0.572)
            for c in (G, B, R):
                tarama(c[s], 146.432); ton(1500, 0.572)
    else:
        ton(1200, 9)
        for s in range(mod["sat"]):
            ton(1500, 1.5); tarama(G[s], 138.24); ton(1500, 1.5); tarama(B[s], 138.24)
            ton(1200, 9); ton(1500, 1.5); tarama(R[s], 138.24)
    fs_g = fs * oran                                            # gönderici saati
    frek, toplam = [], 0.0
    for v, ms in parcalar:
        bas, toplam = toplam, toplam + ms * fs_g / 1000
        n = int(round(toplam)) - int(round(bas))
        if n <= 0:
            continue
        frek.append(np.full(n, v[0]) if len(v) == 1 else v[np.minimum((np.arange(n) * len(v) / n).astype(int), len(v) - 1)])
    f = np.concatenate(frek)
    return (0.5 * np.sin(2 * np.pi * np.cumsum(f) / fs)).astype(np.float32)

