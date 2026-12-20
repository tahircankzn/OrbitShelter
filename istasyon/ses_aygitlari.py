"""Platforma uygun PortAudio giriş aygıtları; APRS ve WAV aynı seçimi kullanır."""
import os


def girisler(sd):
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] and (os.name != "nt" or d["hostapi"] == 0)]


def sec(sd, ad):
    # Kayıtlı aygıt çıkarılmışsa sistemin varsayılan girişine dön.
    return next((i for i, isim in girisler(sd) if isim == ad), None) if ad else None


def adlar(sd):
    liste = girisler(sd)
    if os.name == "nt":
        liste = liste[1:]   # MME'nin varsayılan giriş eşleyicisi
    return list(dict.fromkeys(ad for _, ad in liste))
