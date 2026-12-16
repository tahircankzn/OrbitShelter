"""Yalnız sunucu, tarayıcıdan kullanmak için: python main.py"""
import uvicorn

from istasyon.baglanti import ADRES, yuva
from istasyon.sunucu import olustur

if __name__ == "__main__":
    soket = yuva()
    print(f"http://{ADRES}:{soket.getsockname()[1]}", flush=True)
    uvicorn.Server(uvicorn.Config(olustur(), log_level="warning")).run(sockets=[soket])
