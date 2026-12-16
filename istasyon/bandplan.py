"""Türkiye amatör band planı, 2 m ve 70 cm (el telsizinin bantları).

Kaynak: AKRAD band planları (akrad.org.tr/band-planlari), kendi kaynakları BTK ve IARU 1. Bölge; Aralık 2026'da okundu.
Frekanslar kHz. "gonder": o aralıkta gönderme yapılabilir mi ve nasıl.
"""

# (alt, üst, gonder, ad)   gonder: serbest | role_giris | role_cikis | uydu | kapali | ozel
VHF = [
    (144000, 144025, "uydu", "Uydu inişi (yalnız dinleme)"),
    (144025, 144100, "ozel", "CW, meteor yansıtma (144.050 CW çağrı)"),
    (144100, 144150, "ozel", "EME (Dünya-Ay-Dünya)"),
    (144150, 144400, "ozel", "Uzak mesafe SSB/CW (144.300 SSB çağrı)"),
    (144400, 144490, "ozel", "Beacon"),
    (144490, 144500, "ozel", "WSPR, deneysel dijital"),
    (144500, 144795, "ozel", "Tüm modlar: SSTV 144.500, data 144.600, ATV"),
    (144795, 144812.5, "serbest", "Dijital modlar, APRS 144.800"),
    (144812.5, 144975, "serbest", "EchoLink"),
    (145000, 145187.5, "role_giris", "Röle girişi (dinlediğin rölenin 0,6 MHz altı)"),
    (145200, 145200, "uydu", "Uydu çıkışı (uplink)"),
    (145206, 145562.5, "serbest", "Simpleks (145.500 genel çağrı, 145.375 dijital çağrı)"),
    (145600, 145787.5, "role_cikis", "Röle çıkışı (dinleme)"),
    (145800, 146000, "uydu", "Uydu"),        # AKRAD 145.806 yazar; IARU 1. Bölge 145.800 (ISS) dahil
]
UHF = [
    (430200, 430700, "role_giris", "Röle girişi"),
    (430700, 431550, "kapali", "Türkiye'de kapalı"),
    (431550, 431825, "role_giris", "Röle girişi (dinlediğin rölenin 7,6 MHz altı)"),
    (432000, 432025, "ozel", "EME CW"),
    (432025, 432100, "ozel", "Meteor yansıtma, EME"),
    (432100, 432400, "ozel", "Uzak mesafe SSB/CW (432.200 SSB çağrı)"),
    (432400, 432490, "ozel", "Beacon"),
    (432500, 432975, "serbest", "Tüm modlar: APRS 432.500, RTTY 432.600"),
    (433000, 433395, "kapali", "Türkiye'de kapalı"),
    (433400, 433575, "serbest", "Simpleks (433.500 FM genel çağrı)"),
    (433600, 434000, "ozel", "Dijital link kanalları"),
    (434000, 435000, "kapali", "Türkiye'de kapalı"),
    (435000, 438000, "uydu", "Uydu"),
    (438000, 439150, "kapali", "Türkiye'de kapalı"),
    (439150, 439425, "role_cikis", "Röle çıkışı (dinleme)"),
]
KAYMA = {"VHF": -600, "UHF": -7600}         # röle: gönderme = dinleme + kayma (kHz)
DIGER = [                                     # amatör dışı, yalnız dinleme
    (108000, 137000, "Hava bandı (AM). Gönderme yasak."),
    (137000, 138000, "Hava durumu uyduları. Gönderme yasak."),
    (156000, 162050, "Deniz bandı. Gönderme yasak."),
    (446000, 446200, "PMR446 (lisanssız telsizler). Amatör telsizle gönderme yapılmaz."),
]
EL_TELSIZI_W = 5        # el cihazlarında lisans sınıfı fark etmeksizin üst sınır


def sorgula(mhz):
    """Bir frekans hakkında: bant, bölüm, gönderme durumu, röle ise karşı frekans."""
    khz = round(float(mhz) * 1000, 1)
    for bant, liste, alt, ust in (("VHF", VHF, 144000, 146000), ("UHF", UHF, 430000, 440000)):
        if alt <= khz <= ust:
            # aralıklar alttan kapalı üstten açık; sınırdaki frekans üstteki bölüme düşer (439.150 röle çıkışıdır)
            uyan = [s for s in liste if s[0] <= khz < s[1] or s[0] == khz] or [s for s in liste if s[0] <= khz <= s[1]]
            for a, u, gonder, ad in uyan[:1]:
                    sonuc = {"mhz": khz / 1000, "bant": f"{bant} ({'2 m' if bant == 'VHF' else '70 cm'})", "gonder": gonder, "ad": ad}
                    if gonder == "role_cikis":
                        sonuc["role_gonder"] = round((khz + KAYMA[bant]) / 1000, 4)
                    if gonder == "role_giris":
                        sonuc["role_dinle"] = round((khz - KAYMA[bant]) / 1000, 4)
                    return sonuc
            return {"mhz": khz / 1000, "bant": bant, "gonder": "tanimsiz", "ad": "Planda tanımlı değil. Gönderme yapma."}
    for a, u, ad in DIGER:
        if a <= khz <= u:
            return {"mhz": khz / 1000, "bant": None, "gonder": "amator_disi", "ad": ad}
    return {"mhz": khz / 1000, "bant": None, "gonder": "amator_disi", "ad": "Amatör bandı değil (el telsizinin bantları 144-146 ve 430-440 MHz). Gönderme yasak."}


def tablo():
    return {"VHF": [dict(zip(("alt", "ust", "gonder", "ad"), s)) for s in VHF],
            "UHF": [dict(zip(("alt", "ust", "gonder", "ad"), s)) for s in UHF],
            "kayma": KAYMA, "el_w": EL_TELSIZI_W, "kaynak": "AKRAD band planları (BTK, IARU 1. Bölge)"}
