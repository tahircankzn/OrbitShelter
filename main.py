"""Yalnız sunucu, tarayıcıdan kullanmak için: python main.py"""
import argparse
import uvicorn

from istasyon.baglanti import ADRES, yuva
from istasyon.sunucu import olustur

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OrbitShelter local web server")
    parser.add_argument("--offline", action="store_true", help="disable background network refresh and automatic recording")
    args = parser.parse_args()
    soket = yuva()
    print(f"http://{ADRES}:{soket.getsockname()[1]}", flush=True)
    uvicorn.Server(uvicorn.Config(olustur(cevrimici=not args.offline), log_level="warning")).run(sockets=[soket])
