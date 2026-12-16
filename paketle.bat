@echo off
chcp 65001 >nul
cd /d "%~dp0"
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --name OrbitShelter --icon arayuz\simge.ico --add-data "arayuz;arayuz" --collect-data skyfield --hidden-import pystray._win32 --collect-all sounddevice --collect-all _sounddevice_data --collect-all winrt masaustu.pyw
