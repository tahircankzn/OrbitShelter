# OrbitShelter

> 🇬🇧 A free, local ground-station app for radio amateurs: satellite tracking with Doppler, pass alarms,
> live aircraft, logbook (ADIF), repeater guide, SSTV and APRS. Windows desktop app, preview Ubuntu desktop and browser support (Android app coming to Google Play).
> Interface in Turkish and English. Logbook and precise station location are stored locally; optional online features use approximate locations.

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

## Ubuntu / Linux (deneysel / preview)

Ubuntu 24.04 LTS ve güncel Ubuntu sürümleri hedeflenir. Kurulum kaynak koddan yapılır; aşağıdaki komutları depo klasöründe çalıştırın.
GTK/WebKit2 paketleri sistem Python'u ile kullanılır, bu yüzden sanal ortamı `/usr/bin/python3` ile oluşturun.

Ubuntu 24.04 LTS and newer Ubuntu versions are the target; source installation only for now.

```bash
sudo apt update
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libportaudio2 libnotify-bin
/usr/bin/python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
bash OrbitShelter.sh
```

- **Masaüstü / desktop:** GTK üzerinden açılır. Linux'ta pencere kapatılınca uygulama ve arka plan alarmı kapanır; Windows'taki tepsi davranışı değişmez. Konuşma sesi sistem/tarayıcı desteğine bağlıdır.
- **Tarayıcı / browser:** `bash OrbitShelter.sh --browser` ve terminaldeki adresi açın. GTK paketleri bu mod için gerekmez. `--browser --offline` ağ yenilemesi ve otomatik kayıt olmadan başlatır (yerel test).
- **Uygulama menüsü / app menu:** `bash OrbitShelter.sh --kisayol`. **Kapat / quit:** `bash OrbitShelter.sh --kapat` (masaüstü sürümü).
- Veriler varsayılan olarak `${XDG_DATA_HOME:-~/.local/share}/OrbitShelter` altında. Önceden depoda `veri/` varsa o kullanılır; `YERIST_VERI` ile başka klasör seçilebilir.
- ADS-B için yerel `veri/araclar/` (veya yukarıdaki veri dizininde `araclar/`) içindeki ya da PATH'teki çalıştırılabilir `dump1090` / `readsb` kullanılabilir. Zaten çalışan bir çözücünün 127.0.0.1:30003 akışına bağlanır. RTL-SDR için aygıt izinleri ve sürücüleri ayrıca kurulmalıdır; gerçek aygıtla doğrulama henüz yapılmadı.
- Linux tepsi, otomatik başlangıç ve bağımsız paket (AppImage/.deb) bu ilk aşamada yoktur.

Test / tests: `.venv/bin/python -m pytest`

## QSL Studio

- **Defter → QSL oluştur** ile bir görüşmeyi açın. Çağrı işareti Ayarlar’dan gelir. Defterde operatör çağrısı tutulmadığı için her kartta o görüşmede kullandığınız çağrıyı onaylayın. Eski bir çağrı işaretiyle kart hazırlamak için önce Ayarlar’da o çağrıyı seçin.
- **Kartı önizle** iki yüzü birlikte üretir. Ön ve arka PNG’leri ayrı ayrı veya ön yüz ilk sayfada olacak şekilde iki sayfalı PDF olarak indirebilirsiniz. PDF, PNG ile aynı pikselleri kayıpsız ve kırpmasız içerir. Varsayılan kart 1500 × 960 piksel, baskı ölçeği 300 DPI’dır.
- Her yüz için isteğe bağlı tek kareli PNG veya JPEG seçilebilir. Dosya başına 6 MiB ve 2,5 milyon piksel sınırı vardır. Genişlik 480–2400, yükseklik 300–2400 piksel olmalıdır. İki görsel seçilirse ölçüleri eşleşmelidir. Bir yüz boşsa seçilen görselin ölçülerinde varsayılan tasarım kullanılır.
- **Profili kaydet** ad, locator, QTH, cihaz, anten, güç ve QR adresini çağrı işaretine bağlı olarak yerel ayarlara kaydeder. Profil alanları boş bırakılabilir. Bir QR adresi girildiğinde yerel olarak bir kod oluşturulur. Kart üretimi ve indirme çevrimdışı çalışır. Seçilen görseller bellekte işlenir ve görüşme defterine yazılmaz.

**English.** Open a contact from **Logbook → Create QSL** and confirm the callsign you used. Select **Preview card**, then download either PNG or the two-page PDF. Artwork and operator profile fields are optional. QR codes, previews and exports are generated locally. The same files are available in browser and desktop mode.

## Bölümler

| Dosya | İş |
|---|---|
| `istasyon/yorunge.py` | Geçiş, konum ve Doppler hesabı (Skyfield) |
| `istasyon/uydular.py` | Uydu listesi, CelesTrak'tan yörünge verisi (6 saatte bir) |
| `istasyon/defter.py` | Görüşme defteri, röleler, ADIF ve CSV |
| `istasyon/qsl.py`, `istasyon/qsl_sablon.py` | Çevrimdışı QSL kartı üretimi, PNG ve PDF |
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

Konum, çağrı işareti ve görüşmeler yerel veri klasöründe durur, git'e girmez. Dışarıya yalnız
CelesTrak (yörünge) isteği, istenirse röle listesi (DARD81), ADS-B (adsb.lol), AIS (aisstream.io), tropo (Open-Meteo) ve yer adları açılırsa OpenStreetMap (harita karoları) istekleri gider. ADS-B ve tropo için yuvarlanmış konum, AIS için yaklaşık bir alan gönderilir.

## Kaynaklar

QSL yerleşimi ve kayıpsız PDF yaklaşımı için [QSL Manager](https://github.com/asprien/qsl-manager/tree/aa454c4740adbca22fda600aca7478a5fe9d28db) referans alındı. [MIT bildirimi](arayuz/varlik/qsl/QSL-MANAGER-MIT.txt) ve [DejaVu Sans yazı tipi lisansı](arayuz/varlik/qsl/FONT-LICENSE.txt) paketle birlikte dağıtılır. Varsayılan kart çizimleri OrbitShelter’da yerel olarak üretilir.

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
