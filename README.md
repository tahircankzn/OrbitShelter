# OrbitShelter

> 🇬🇧 A free, local ground-station app for radio amateurs: satellite tracking with Doppler, pass alarms,
> live aircraft, logbook (ADIF), repeater guide, SSTV and APRS. Windows desktop app (Android app coming to Google Play).
> Interface in Turkish and English. Your location and logbook never leave your computer.

_(Eski adı: Yer İstasyonu)_

Amatör telsizciler için yerel yer istasyonu: uydu takibi, geçiş alarmı, uçak takibi (ADS-B), görüşme defteri, röle rehberi.
Yazılım yalnız dinlemeye yardım eder, **telsizi yayına geçirmez**: PTT'ye basmaz. Telsize kurulu yayın yapan uygulamalar (Beacon, APRS TX, SSTV gibi) uzaktan tuşla da başlatılabilir.

## Kurulum ve çalıştırma (Windows)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

`OrbitShelter.bat` dosyasına çift tıklayın. Tarayıcıdan kullanmak için: `.venv\Scripts\python main.py`, ekranda yazan adresi açın.

Pencere kapatılınca program saatin yanındaki simgede çalışmaya devam eder. Port 41710-41719 arasından
seçilir, doluysa kendiliğinden değişir

## Bölümler

| Dosya | İş |
|---|---|
| `istasyon/yorunge.py` | Geçiş, konum ve Doppler hesabı (Skyfield) |
| `istasyon/uydular.py` | Uydu listesi, CelesTrak'tan yörünge verisi (6 saatte bir) |
| `istasyon/defter.py` | Görüşme defteri, röleler, ADIF ve CSV |
| `istasyon/adsb.py` | USB alıcıdan (RTL-SDR + dump1090/readsb, SBS 30003) uçak takibi |
| `istasyon/alarm.py` | Geçiş alarmı (pencere kapalıyken de) |
| `istasyon/baglanti.py` | Port seçimi, tek pencere |
| `istasyon/ses.py` | Geçişi mikrofondan kaydetme (varsayılan kapalı) |
| `istasyon/duzeltme.py` | İnternetsizken yörüngeyi gözlemle düzeltme |
| `istasyon/ilerleme.py` | Rozetler ve rütbe |
| `istasyon/roleler.py` | Türkiye röle listesi (DARD81 sayfasından, istenince) |
| `istasyon/sunucu.py` | Yerel web sunucusu (yalnız 127.0.0.1) |
| `istasyon/aprs.py`, `istasyon/sstv.py` | APRS ve SSTV çözme |
| `arayuz/` | Arayüz (Leaflet) |

Testler: `.venv\Scripts\python -m pytest`

## Kurulumsuz program

`.venv\Scripts\pip install -r requirements-gelistirme.txt`, sonra `paketle.bat`. Sonuç `dist/OrbitShelter/` klasörüdür,
Python gerektirmez. Bu sürüm verileri `%LOCALAPPDATA%\YerIstasyonu` altında tutar (eski adla; ayarlar ve defter kaybolmasın diye).

## Gizlilik

Konum, çağrı işareti ve görüşmeler `veri/` klasöründe durur, git'e girmez. Dışarıya yalnız
CelesTrak (yörünge) isteği, istenirse röle listesi (DARD81), yer adları açılırsa bir de OpenStreetMap (harita karoları) isteği gider.

## Kaynaklar

Yörünge verisi [CelesTrak](https://celestrak.org), ülke sınırları [Natural Earth](https://www.naturalearthdata.com)
([world-atlas](https://github.com/topojson/world-atlas) üzerinden), yer adlı harita © [OpenStreetMap](https://www.openstreetmap.org/copyright) katkıcıları,
[Leaflet](https://leafletjs.com) (BSD-2), [Skyfield](https://rhodesmill.org/skyfield/) (MIT).

## Android uygulaması

Android sürümü hazırlanıyor, Google Play'de yayımlanacak.

## Katkı

Hata bildirimi ve öneriler için **Issues**, değişiklikler için **Pull request** açın. Göndermeden önce testleri çalıştırın.

## Lisans

[GPL-3.0](LICENSE). Kullanabilir, değiştirebilir, dağıtabilirsiniz; değiştirilmiş sürümü dağıtırsanız kaynak kodunu da açmanız gerekir.

73 de TA7TCK
