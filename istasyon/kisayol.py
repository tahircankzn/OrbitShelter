"""Windows: masaüstü kısayolu ve bilgisayar açılınca başlama."""
import os
import subprocess
import sys

from .ayarlar import KOK

AD = "OrbitShelter"
KIMLIK = "YerIstasyonu.Masaustu"     # Windows'un görev çubuğu ve bildirimlerde programı tanıdığı ad
RUN, RUN_AD = r"Software\Microsoft\Windows\CurrentVersion\Run", "YerIstasyonu"


def komut():
    """(program, parametreler): paketlenmiş programda kendisi, kaynakta pythonw + masaustu.pyw"""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    pw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return (pw if os.path.exists(pw) else sys.executable), f'"{os.path.join(KOK, "masaustu.pyw")}"'


def kimlik_yaz():
    """Bildirimlerin üstünde "Python" yerine programın adı ve simgesi çıksın."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{KIMLIK}") as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, AD)
        winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, os.path.join(KOK, "arayuz", "simge.ico"))


def masaustu():
    prog, par = komut()
    ps = ("$ErrorActionPreference='Stop';$d=[Environment]::GetFolderPath('Desktop');$y=Join-Path $d ($env:YI_AD+'.lnk');"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($y);$s.TargetPath=$env:YI_PROG;$s.Arguments=$env:YI_PAR;"
          "$s.WorkingDirectory=$env:YI_KLASOR;$s.IconLocation=$env:YI_SIMGE;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                   env={**os.environ, "YI_AD": AD, "YI_PROG": prog, "YI_PAR": par, "YI_KLASOR": KOK,
                        "YI_SIMGE": os.path.join(KOK, "arayuz", "simge.ico") + ",0"})


def acilista():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return bool(winreg.QueryValueEx(k, RUN_AD)[0])
    except OSError:
        return False


def acilista_yaz(ac):
    import winreg
    prog, par = komut()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if ac:
            winreg.SetValueEx(k, RUN_AD, 0, winreg.REG_SZ, f'"{prog}" {par} --tepsi'.replace("  ", " "))
        else:
            try:
                winreg.DeleteValue(k, RUN_AD)
            except FileNotFoundError:
                pass
