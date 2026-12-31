"""WSJT-X Logged ADIF olayları için pasif, yerel inceleme kuyruğu."""
import logging
import socket
import sqlite3
from collections import OrderedDict
from dataclasses import dataclass, replace
from struct import Struct
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import JSONResponse

from .adif_aktar import Satir, kaydi_ekle, kayit_imzasi, oku, siniflandir

ADRES = "127.0.0.1"
SIHIRLI_SAYI = 0xADBCCBDA
LOGGED_ADIF = 12
PAKET_SINIRI = 8192
KUYRUK_SINIRI = 100
GECMIS_SINIRI = 512
_BASLIK = Struct(">4I")
_UZUNLUK = Struct(">I")
_ONBELLEK_YOK = {"Cache-Control": "no-store"}


def paket_oku(paket):
    """Yalnız tek bir Logged ADIF kaydı içeren Qt şema 2/3 paketini çöz."""
    if not _BASLIK.size + _UZUNLUK.size < len(paket) <= PAKET_SINIRI:
        return None
    sihirli_sayi, sema, tur, kimlik_bayti = _BASLIK.unpack_from(paket)
    if sihirli_sayi != SIHIRLI_SAYI or sema not in (2, 3) or tur != LOGGED_ADIF:
        return None
    adif_bas = _BASLIK.size + kimlik_bayti
    veri_bas = adif_bas + _UZUNLUK.size
    if not 0 < kimlik_bayti <= 256 or veri_bas >= len(paket):
        return None
    (adif_bayti,) = _UZUNLUK.unpack_from(paket, adif_bas)
    if adif_bayti != len(paket) - veri_bas:
        return None
    try:
        istemci = paket[_BASLIK.size:adif_bas].decode("utf-8")
        if not istemci.isprintable():
            return None
        satirlar = oku(paket[veri_bas:].decode("utf-8"), utf16_uzunluk=True)
    except ValueError:
        return None
    return (istemci, satirlar[0]) if len(satirlar) == 1 else None


@dataclass(frozen=True)
class _Taslak:
    istemci: str
    satir: Satir
    imza: tuple


class WsjtX:
    def __init__(self, ayar, defter):
        self._ayar = ayar
        self._defter = defter
        self._yonetim = Lock()
        self._kuyruk = Lock()
        self._dinleme = None
        self._hata = ""
        self._bekleyen = {}
        self._gecmis = OrderedDict()
        self._dolu = 0
        self._uyumsuz = 0
        self._son_neden = ""

    def baslat(self):
        with self._yonetim:
            self._ayarla(self._ayar.al()["wsjtx"])

    def ayar_yaz(self, d):
        with self._yonetim:
            ayar = self._ayar.guncelle(d)
            self._ayarla(ayar["wsjtx"])
            return ayar

    def _ayarla(self, ayar):
        port = ayar["port"]
        if ayar["etkin"] and self._dinleme:
            onceki_port, _, is_ = self._dinleme
            if onceki_port == port and is_.is_alive():
                return
        self._dinlemeyi_durdur()
        self._hata = ""
        if not ayar["etkin"]:
            return

        soket = None
        try:
            soket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                soket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            soket.bind((ADRES, port))
            soket.settimeout(0.2)
            dur = Event()
            is_ = Thread(target=self._dinle, args=(soket, dur), name="wsjtx-udp", daemon=True)
            is_.start()
        except (OSError, RuntimeError):
            if soket is not None:
                soket.close()
            self._hata = "WSJT-X UDP portu açılamadı. Portu kontrol edin."
            logging.warning("WSJT-X loopback portu %s açılamadı", port, exc_info=True)
            return
        self._dinleme = (port, dur, is_)

    def _dinlemeyi_durdur(self):
        if self._dinleme:
            _, dur, is_ = self._dinleme
            dur.set()
            is_.join()
            self._dinleme = None

    def kapat(self):
        with self._yonetim:
            self._dinlemeyi_durdur()
            with self._kuyruk:
                self._bekleyen.clear()
                self._gecmis.clear()
                self._dolu = self._uyumsuz = 0
                self._son_neden = ""

    def _dinle(self, soket, dur):
        with soket:
            while not dur.is_set():
                try:
                    paket, (kaynak, _) = soket.recvfrom(65535)
                except socket.timeout:
                    continue
                except OSError:
                    logging.warning("WSJT-X dinleyicisi durdu", exc_info=True)
                    break
                if kaynak == ADRES and not dur.is_set():
                    self._al(paket)

    def _al(self, paket):
        sonuc = paket_oku(paket)
        if sonuc is None:
            return
        istemci, satir = sonuc
        with self._kuyruk:
            if satir.qso is None:
                self._uyumsuz += 1
                self._son_neden = satir.neden
                return
            imza = kayit_imzasi(satir.qso, satir.qsl)
            if imza in self._gecmis or any(t.imza == imza for t in self._bekleyen.values()):
                return
            if len(self._bekleyen) >= KUYRUK_SINIRI:
                self._dolu += 1
                return
            self._bekleyen[uuid4().hex] = _Taslak(istemci, satir, imza)

    def durum(self):
        with self._yonetim, self._kuyruk:
            ayar = self._ayar.al()["wsjtx"]
            dinliyor = self._dinleme is not None and self._dinleme[2].is_alive()
            hata = self._hata or ("WSJT-X dinleyicisi durdu." if ayar["etkin"] and not dinliyor else "")
            return {**ayar, "adres": ADRES, "dinliyor": dinliyor, "hata": hata, "dolu": self._dolu,
                    "uyumsuz": self._uyumsuz, "son_neden": self._son_neden, "sinir": KUYRUK_SINIRI,
                    "kayitlar": [{"id": kimlik, "istemci": t.istemci, "qso": t.satir.qso,
                                 "qsl": t.satir.qsl, "atlanan": t.satir.atlanan}
                                for kimlik, t in self._bekleyen.items()]}

    def incele(self, kimlik, onay):
        with self._yonetim:
            with self._kuyruk:
                taslak = self._bekleyen.get(kimlik)
            if taslak is None:
                raise HTTPException(404, "Bekleyen WSJT-X kaydı bulunamadı.")
            sonuc = self._kaydet(taslak.satir) if onay else {"sonuc": "atlandi"}
            with self._kuyruk:
                del self._bekleyen[kimlik]
                self._gecmis[taslak.imza] = None
                if len(self._gecmis) > GECMIS_SINIRI:
                    self._gecmis.popitem(last=False)
            return sonuc

    def _kaydet(self, satir):
        kopya = replace(satir)
        try:
            with self._defter._db() as db:
                db.execute("BEGIN IMMEDIATE")
                siniflandir(db, self._defter, [kopya])
                if kopya.durum == "cakisma":
                    raise HTTPException(409, kopya.neden)
                if kopya.durum == "yinelenen":
                    return {"sonuc": "yinelenen"}
                return {"sonuc": "eklendi", "id": kaydi_ekle(db, self._defter, kopya)}
        except sqlite3.Error as exc:
            logging.exception("WSJT-X kaydı deftere yazılamadı")
            raise HTTPException(500, "WSJT-X kaydı deftere yazılamadı.") from exc


def yonlendirici(alici):
    r = APIRouter(prefix="/api/wsjtx")

    @r.get("")
    def durum():
        return JSONResponse(alici.durum(), headers=_ONBELLEK_YOK)

    @r.put("/kayitlar/{kimlik}")
    def ekle(kimlik: str = Path(pattern=r"^[0-9a-f]{32}$")):
        return JSONResponse(alici.incele(kimlik, onay=True), headers=_ONBELLEK_YOK)

    @r.delete("/kayitlar/{kimlik}")
    def atla(kimlik: str = Path(pattern=r"^[0-9a-f]{32}$")):
        return JSONResponse(alici.incele(kimlik, onay=False), headers=_ONBELLEK_YOK)

    return r
