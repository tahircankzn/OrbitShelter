"""Tek etkin QSL şablonunu yerel veri klasörüne atomik olarak kaydet."""
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .qsl_sablon import GORSEL_BAYT
from .qsl_yerlesim import Yerlesim

GORSEL_BASE64 = 4 * ((GORSEL_BAYT + 2) // 3)
ISTEK_BAYT = 2 * GORSEL_BASE64 + 32 * 1024
Gorsel = Annotated[str, Field(max_length=GORSEL_BASE64)]
Surum = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
OKUMA_HATASI = "QSL şablon dosyası güvenle açılamadı"
YAZMA_HATASI = "QSL şablonu kaydedilemedi"


class Sablon(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    yerlesim: Yerlesim
    on: Gorsel = ""
    arka: Gorsel = ""


class SaklananSablon(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    bicim: Literal["orbit-qsl-1"]
    surum: Surum
    sablon: Sablon


class SablonDegisti(ValueError):
    pass


def _duz_dosya(bilgi):
    return (stat.S_ISREG(bilgi.st_mode) and bilgi.st_nlink == 1
            and not getattr(bilgi, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _guvenli_ac(yol, kip, bayrak):
    once = yol.lstat()
    if not _duz_dosya(once):
        raise ValueError(OKUMA_HATASI)
    fd = os.open(yol, bayrak | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    dosya = os.fdopen(fd, kip)
    try:
        sonra = os.fstat(fd)
        if not _duz_dosya(sonra) or not os.path.samestat(once, sonra):
            raise ValueError(OKUMA_HATASI)
    except (OSError, ValueError):
        dosya.close()
        raise
    return dosya


@contextmanager
def _kilitle(yol):
    """Tarayıcı ve masaüstü ayrı süreçlerde de okuma–değiştirme–yazmayı sıraya alır."""
    try:
        fd = os.open(yol, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    except FileExistsError:
        dosya = _guvenli_ac(yol, "r+b", os.O_RDWR)
    else:
        dosya = os.fdopen(fd, "r+b")
    with dosya:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(dosya.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(dosya, fcntl.LOCK_EX)
        yield


class SablonDeposu:
    def __init__(self, klasor):
        self.yol = Path(klasor) / "qsl-sablon.json"
        self.kilit = self.yol.with_suffix(".lock")

    def al(self):
        try:
            with _guvenli_ac(self.yol, "rb", os.O_RDONLY) as dosya:
                ham = dosya.read(ISTEK_BAYT + 1)
            if len(ham) > ISTEK_BAYT:
                raise ValueError(OKUMA_HATASI)
            return SaklananSablon.model_validate_json(ham)
        except FileNotFoundError:
            return None
        except (OSError, ValidationError):
            raise ValueError(OKUMA_HATASI) from None

    def kaydet(self, surum, sablon):
        kayit = SaklananSablon(bicim="orbit-qsl-1", surum=uuid4().hex, sablon=sablon)
        gecici = None
        try:
            with _kilitle(self.kilit):
                onceki = self.al()
                if surum != (onceki.surum if onceki else None):
                    raise SablonDegisti("QSL şablonu değişti. QSL Studio’yu yeniden açın.")
                with NamedTemporaryFile(dir=self.yol.parent, prefix=".qsl-", delete=False) as dosya:
                    gecici = Path(dosya.name)
                    dosya.write(kayit.model_dump_json().encode("utf-8"))
                    dosya.flush()
                    os.fsync(dosya.fileno())
                os.replace(gecici, self.yol)
        except OSError:
            raise ValueError(YAZMA_HATASI) from None
        finally:
            if gecici is not None:
                gecici.unlink(missing_ok=True)
        return kayit.surum
