"""Port seçimi ve "program zaten açık mı?" denetimi.

Aralık bilerek seçildi: yaygın programların (Flask 5000, Vite 5173, Mission Planner 5760, MAVLink 14550, 8000/8080/8800...)
ve Windows'un geçici portlarının (49152+) dışında. Hepsi doluysa Windows boş bir port verir.
"""
import ctypes
import hashlib
import json
import os
import socket
import time
import urllib.request

ADRES = "127.0.0.1"
PORTLAR = tuple(range(41710, 41720))
BASLIK = "X-Yer-Istasyonu"      # özel başlık: yabancı bir site bu isteği ön kontrolsüz gönderemez


def yuva(portlar=None):
    """Boş bir portu hemen tutar (sor-sonra-aç arasında başkası kapamasın) ve dinleyen soketi döndürür."""
    sabit = os.environ.get("YERIST_PORT")
    for port in portlar or ((int(sabit),) if sabit else (*PORTLAR, 0)):
        s = socket.socket()
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):      # Windows: başka program aynı portu paylaşamasın
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind((ADRES, port))
            s.listen(128)
            return s
        except OSError:
            s.close()
    raise OSError("Boş port bulunamadı")


def tek_ornek(klasor):
    """İlk açılan programsa tutulması gereken bir kilit, değilse None döndürür."""
    ozet = hashlib.sha1(os.path.normcase(os.path.abspath(klasor)).encode()).hexdigest()[:12]
    if os.name == "nt":
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        tutamak = k.CreateMutexW(None, False, f"Local\\YerIstasyonu-{ozet}")
        if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
            k.CloseHandle(ctypes.c_void_p(tutamak))
            return None
        return tutamak or True
    import fcntl
    f = open(os.path.join(klasor, "kilit"), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def port_yaz(klasor, port):
    with open(os.path.join(klasor, "port.txt"), "w") as f:
        f.write(str(port))


def acik_olana(klasor, istek="goster", bekle=8):
    """Açık olan programa istek yollar ("goster" / "kapat"). Cevap gelirse True."""
    son = time.time() + bekle
    while time.time() < son:
        try:
            with open(os.path.join(klasor, "port.txt")) as f:
                port = int(f.read())
            r = urllib.request.Request(f"http://{ADRES}:{port}/api/pencere", data=json.dumps({"is": istek}).encode(), method="POST",
                                       headers={"Content-Type": "application/json", BASLIK: "1"})
            with urllib.request.urlopen(r, timeout=2) as c:
                return json.load(c).get("uygulama") == "yer-istasyonu"
        except (OSError, ValueError):       # henüz açılıyor olabilir
            time.sleep(0.3)
    return False
