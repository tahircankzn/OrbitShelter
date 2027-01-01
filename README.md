# OrbitShelter

> 🇬🇧 A free, local ground-station app for radio amateurs: satellite tracking with Doppler, pass alarms,
> live aircraft, logbook (ADIF), repeater guide, SSTV and APRS. Over USB it shows and controls a Quansheng UV-K5 V3 / UV-K1
> running the [F4HWN firmware](https://github.com/armel/uv-k1-k5v3-firmware-custom), and switches its channel with Doppler during satellite passes. Windows desktop app, preview Ubuntu desktop and browser support (Android app coming to Google Play).
> Interface in Turkish and English. Logbook and precise station location are stored locally; optional online features use approximate locations.

_(Eski adı: Yer İstasyonu)_

Amatör telsizciler için yerel yer istasyonu: uydu takibi, geçiş alarmı, uçak takibi (ADS-B), görüşme defteri, röle rehberi,
QSL kartı ve USB kabloyla telsiz kontrolü.
Yazılım yalnız dinlemeye yardım eder, **telsizi yayına geçirmez**: PTT'ye basmaz. Telsize kurulu yayın yapan uygulamalar (Beacon, APRS TX, SSTV gibi) uzaktan tuşla da başlatılabilir.

| Takip | Kule |
|---|---|
| ![Harita üzerinde uydu, kapsama alanı ve sıradaki geçişler](docs/ekran/takip.png) | ![Kule: geçiş sırasında anten yönü, Doppler'li frekans ve adımlar](docs/ekran/kule.png) |
| **Telsiz** | **Uçaklar** |
| ![Telsizin canlı ekranı, tuşları, uydu kartı ve kanal listesi](docs/ekran/telsiz.png) | ![Yakındaki uçaklar ve dinlenecek kule frekansları (deneme verisi)](docs/ekran/ucaklar.png) |

_Görüntüler deneme verisiyle alındı._

Yan menüde dört grup var: **Uydular** (Takip, Kule, Rozetler), **Trafik** (Uçaklar, APRS, Gemiler),
**İstasyon** (Telsiz, Röleler, Defter, Kayıtlar) ve **Ayarlar**. Grubun sayfaları üstte sekme olarak açılır.

**Kule** geçişi tek ekrandan yönetir: gökyüzü, anten yönü, telsizin canlı ekranı, otomatik kanal, SSTV ve hızlı
defter yan yana durur. Çağrı işaretini yazıp Enter'a basınca uydu, saat ve frekans deftere kendiliğinden yazılır.
Klavyede `1`-`4` menü gruplarını, `K` Kule'yi açar.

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

## Telsiz bağlantısı (Quansheng UV-K5 V3 / UV-K1, F4HWN)

[F4HWN](https://github.com/armel/uv-k1-k5v3-firmware-custom) yazılımı yüklü Quansheng UV-K5 V3 / UV-K1, USB-C kabloyla
bağlanınca **İstasyon → Telsiz** sayfasında kullanılır. F4HWN v7 (Fusion) ile denendi.

- **Canlı ekran ve tuşlar:** telsizin ekranı sayfada görünür; tuşlara fareyle ya da klavyeyle basılır (uzun basma da var).
- **Kanal listesi:** telsizdeki kanallar okunur, telsize bir şey yazılmaz. Listeden bir kanala tıklayınca telsiz o kanala geçer.
- **Uydu kartı:** sıradaki geçiş, küçük bir gökyüzü dairesi, dinleme/gönderme frekansı ve telsizdeki uygun kanal.
- **Geçişte otomatik kanal:** açılırsa uydu doğmadan az önce rölenin ilk kanalına, geçerken Doppler'e göre sıradaki kanala geçer,
  bitince eski kanala döner. Telsizde rölenin +, = ve − kanalları kayıtlı olmalıdır (örneğin ISS için 437.810 / 437.800 / 437.790, gönderme 145.990, ton 67.0).
  Telsiz ana ekranda ve kanal modunda kalmalı; tuş kilidi varsa program F'ye uzun basıp açar.
- **Güvenlik:** program PTT'ye basmaz ve sen konuşurken tuş göndermez (tuşlar yayına DTMF olarak gider) ya da bellek okumaz.
  Ama telsize kurulu yayın yapan uygulamalar (Beacon, APRS TX, SSTV, CW) ve PTT/1750 Hz atanmış yan tuşlar uzaktan tuşla başlatılabilir.
- Bağlıyken CHIRP ve UV Studio telsizi göremez; önce **Bağlantıyı kes**.

Telsizi programlamak için: yazılım [F4HWN sürümleri](https://github.com/armel/uv-k1-k5v3-firmware-custom/releases),
yükleme, açılış logosu ve ek uygulamalar [UV Studio](https://armel.github.io/uvstudio/), kanallar [CHIRP](https://chirpmyradio.com)
(F4HWN'nin CHIRP modülüyle). Program, telsizle F4HWN'nin USB ekran protokolü (K5Viewer) ve CHIRP'ün bellek okuma komutlarıyla konuşur.

**English.** With the F4HWN firmware, a UV-K5 V3 / UV-K1 connected by USB-C shows its live screen and keypad on **Station → Radio**.
Channels are read (never written); click one to switch to it. With *automatic channel* on, the radio steps through the satellite's
+ / = / − repeater channels following Doppler and returns to your channel after the pass. The app never presses PTT and sends no keys while you transmit.

## Canlı SSTV

**İstasyon → Telsiz → SSTV** sekmesinde **Dinlemeye başla**'ya basın: telsizin sesi mikrofondan ya da ses kablosundan alınır (USB kablosu ses taşımaz),
resim gelirken satır satır oluşur ve bitince Kayıtlar sayfasına kaydedilir. PD50–PD290, Robot 36, Martin 1 ve Scottie 1 çözülür. **Deneme** düğmesi telsiz olmadan örnek bir resim çözer.

**English.** On **Station → Radio → SSTV**, press **Start listening**; images appear line by line from the microphone or an audio cable and are saved when complete. **Demo** decodes a sample without a radio.

## QSL Studio

- **Defter → QSL oluştur** ile bir görüşmeyi açın. Çağrı işareti Ayarlar’dan gelir. Defterde operatör çağrısı tutulmadığı için her kartta o görüşmede kullandığınız çağrıyı onaylayın. Eski bir çağrı işaretiyle kart hazırlamak için önce Ayarlar’da o çağrıyı seçin.
- **Kartı önizle** iki yüzü birlikte üretir. Ön ve arka PNG’leri ayrı ayrı veya ön yüz ilk sayfada olacak şekilde iki sayfalı PDF olarak indirebilirsiniz. PDF, PNG ile aynı pikselleri kayıpsız ve kırpmasız içerir. Varsayılan kart 1500 × 960 piksel, baskı ölçeği 300 DPI’dır.
- Her yüz için isteğe bağlı tek kareli PNG veya JPEG seçilebilir. Dosya başına 6 MiB ve 2,5 milyon piksel sınırı vardır. Genişlik 480–2400, yükseklik 300–2400 piksel olmalıdır. İki görsel seçilirse ölçüleri eşleşmelidir. Bir yüz boşsa seçilen görselin ölçülerinde varsayılan tasarım kullanılır.
- **Profili kaydet** ad, locator, QTH, cihaz, anten, güç ve QR adresini çağrı işaretine bağlı olarak yerel ayarlara kaydeder. Profil alanları boş bırakılabilir. Bir QR adresi girildiğinde yerel olarak bir kod oluşturulur. Kart üretimi ve indirme çevrimdışı çalışır. Seçilen görseller bellekte işlenir ve görüşme defterine yazılmaz.
- **Şablonu düzenle** ile ön ve arka yüz arasında geçin. Kutuları sürükleyin veya ok tuşlarıyla hareket ettirin. Alan ayarlarından konumu, boyutu, yazı rengini, hizalamayı ve görünürlüğü değiştirin. Arka yüzdeki QR alanı sessiz kenar boşluğuyla birlikte metin alanlarından ayrı durmalıdır.
- **Şablonu kaydet**, yerleşimi ve seçilen görselleri yerel veri klasöründeki tek etkin şablonda saklar. Studio yeniden açıldığında bu şablon yüklenir. **Varsayılan şablon** taslağı ilk yerleşim ve görsellere döndürür. **İptal** taslak değişikliklerini geri alır. Operatör bilgilerini saklamak için **Profili kaydet** kullanılır.
- Düzenleyicide **Şablonu dışa aktar**, geçerli taslağın yerleşimini ve seçili ön/arka görsellerin özgün kopyalarını sürümlü bir JSON dosyası olarak indirir. Dosyada görüşme veya operatör profili alanları bulunmaz. **Şablonu içe aktar** ile bu dosyayı çevrimdışı açıp iki yüzü inceleyin. Etkin şablonu değiştirmek için **Şablonu kaydet**’i seçin.

**English.** Open a contact from **Logbook → Create QSL** and confirm the callsign you used. Select **Edit template** to arrange both sides and save the layout and artwork locally. Use **Export template** to download the current layout and artwork as JSON, and **Import template** to preview that file before saving. Select **Preview card** to download either PNG or the two-page PDF. Previews, exports, and QR codes are generated locally in browser and desktop mode.

### QSL durum takibi

- **Defter** tablosundaki QSL hücresinden giden ve gelen durumları ayrı ayrı düzenleyin. Gönderilen veya alınan karta isteğe bağlı UTC tarihi ve yerel takip notu ekleyebilirsiniz. Defterin üstündeki iki filtre birlikte çalışır. **ADIF indir** tüm defteri dışa aktarır.
- **E-posta taslağı** bölümünde Türkçe veya İngilizce bir metin hazırlayıp panoya kopyalayabilirsiniz. Kart üretimi, dosya indirme ve taslak kopyalama sırasında durum takibi salt okunurdur.
- Önceki bir defter ilk kez açıldığında geçişten önce yerel veri klasöründe `defter-qsl-oncesi-*.db` yedeği oluşturulur ve SQLite `integrity_check` ile doğrulanır. Giden ve gelen durumlar başlangıçta **Bekliyor** olarak görünür.
- ADIF 3.1.4 dışa aktarımı gönderilen ve alınan kartlar için `Y`, istenmeyen giden kart için `N`, istenmeyen gelen kart için `I` kullanır. Bekleyen durumlar, girilmemiş tarihler ve yerel takip notu dosyaya eklenmez. [ADIF 3.1.4 gelen durumları](https://adif.org/314/ADIF_314.htm#Enumeration_QSL_Rcvd), [giden durumları](https://adif.org/314/ADIF_314.htm#Enumeration_QSL_Sent).

**English.** Open **QSL status** in the contact row to update outgoing and incoming states, enter dates or notes, and copy a draft email. Use the two QSL filters to narrow the logbook. **Download ADIF** exports the full logbook.

### ADIF içe aktarma

- **Defter → ADIF içe aktar** ile ASCII veya UTF-8 kodlu bir `.adi` / `.adif` dosyası açın. Dosya başına sınır 5 MiB ve 10.000 kayıttır. Önizleme geçerli, geçersiz, yinelenen ve çakışan kayıtları nedenleriyle gösterir. Geçerli kayıtları tek tek veya topluca seçip **Aktar** ile kaydedin.
- Defter ve dosya içinde aynı çağrı ile UTC dakikasındaki kayıtlar karşılaştırılır. Aktarılabilen alanları aynı olan kayıt yinelenen sayılır. Alanlar farklıysa çakışma gösterilir. Aktarım mevcut kayıtları düzenlemez ve aynı dosya yeniden aktarıldığında eklenen kayıtlar çoğalmaz.
- Her yeni aktarım öncesinde veri klasörüne bir `defter-adif-oncesi-*.db` yedeği alınır ve doğrulanır. Seçilen yeni kayıtlar tek işlemde eklenir. Yedek ve ekleme çevrimdışı çalışır.
- İçeri aktarmak için `CALL`, `QSO_DATE`, `TIME_ON` ve desteklenen bir `MODE` gerekir. `TIME_ON` yalnız saat ve dakika içeriyorsa saniye `00` olarak kaydedilir. RST, ad, QTH, açıklama ve uyumlu QSL durumları/tarihleri alınır. Frekans, kare ve uydu bilgileri varsa ayrıca kaydedilir. Tam aktarılamayan alanlar önizlemede listelenir. [ADI dosya biçimi](https://adif.org/314/ADIF_314.htm#ADI_File_Format)

**English.** In **Logbook → Import ADIF**, choose an ADI file and review the valid, invalid, duplicate and conflicting entries. Select the valid entries you want to add. The offline import verifies a local SQLite backup before adding records.

### Görüşme bağlantısı ve frekanslar

- **Defter** formunda RF, uydu, internet, EchoLink veya IRLP bağlantısını seçin. Gönderim ve alış frekanslarını MHz olarak ayrı ayrı girin. Bilinmeyen frekanslar boş kalabilir. Uydu görüşmelerinde uydu adı isteğe bağlıdır. Karşı istasyonun Maidenhead karesi QTH'den ayrı kaydedilir.
- ADIF, bilinen frekansları `FREQ` ve `FREQ_RX`, bağlantı bilgisini `PROP_MODE` ve uydu adını `SAT_NAME` ile taşır. Yalnız bant adı varsa frekans bilinmiyor olarak kalır. Maidenhead karesi `GRIDSQUARE` ve gerektiğinde `GRIDSQUARE_EXT` ile taşınır. FT4, ADIF içinde `MODE=MFSK` ve `SUBMODE=FT4` olarak yazılır. [ADIF 3.1.4](https://adif.org/314/ADIF_314.htm)
- Eski defter ilk açılışta doğrulanmış bir SQLite yedeğiyle taşınır. Yedek veri klasöründe `defter-qso-oncesi-*.db` adıyla saklanır. QSL geçişi de gerekiyorsa aynı işlem öncesi yedeğin adı `defter-qsl-oncesi-*.db` olur. Görüşme kimlikleri, eski frekanslar, notlar, QSL durumları ve röleler korunur.
- İnternet görüşmeleri genel görüşme sayısına katılır. RF rozetlerinde çift bant için bilinen gönderim frekansı kullanılır. Açıkça uydu olarak kaydedilen bir RF görüşmesi uydu rozetine katılır. Eski defterler için frekansa dayalı uydu tanıma da korunur.

**English.** The logbook separates RF and internet contacts and records optional transmit and receive frequencies, the contacted station's grid and the satellite name. FT4 is exported as `MFSK/FT4`.

### WSJT-X kayıtlarını inceleme

1. OrbitShelter'da **Defter → WSJT-X kayıtları** bölümünü açın. **WSJT-X kayıtlarını dinle** seçeneğini işaretleyip bağlantı ayarlarını kaydedin. Varsayılan UDP portu **2237**.
2. WSJT-X'te **Settings → Reporting → UDP Server** bölümüne **127.0.0.1** ve aynı UDP portunu yazın. **Accept UDP requests** seçeneği kapalı kalabilir. Aynı port başka bir yazılım tarafından kullanılıyorsa iki uygulamada da boş bir port seçin. [WSJT-X kılavuzu](https://wsjt.sourceforge.io/wsjtx-doc/wsjtx-main-2.7.0.html#REPORTING)
3. Bir görüşmeyi WSJT-X defterine kaydedin. OrbitShelter'da ayrıntılarını inceleyip **Deftere ekle** veya **Atla** seçeneğini kullanın. Aynı çağrı ve UTC dakikasında farklı bir kayıt varsa OrbitShelter çakışmayı gösterir.

Dinleyici varsayılan olarak kapalıdır ve yalnızca `127.0.0.1` üzerinde çalışır. WSJT-X'in **Logged ADIF** olayı inceleme kuyruğuna alınır. Decode, heartbeat ve diğer mesajlar yok sayılır. OrbitShelter UDP yanıtı veya telsiz komutu göndermez. En fazla 100 bekleyen kayıt bu oturumda bellekte tutulur. Kapanıştan sonra önceki görüşmelere WSJT-X'in ADIF dosyasından erişilebilir. [WSJT-X UDP protokolü](https://github.com/WSJTX/wsjtx/blob/master/Network/NetworkMessage.hpp)

**English.** Under **Logbook → WSJT-X review**, enable listening and set WSJT-X to the same port on **127.0.0.1**. OrbitShelter queues **Logged ADIF** events for review. Use **Add to logbook** to save a contact or **Skip** to dismiss it. Pending contacts last for the current session.

### QRZ Logbook, eQSL ve LoTW

Defterde paylaşacağınız görüşmenin yanındaki **QSL servisleri** düğmesini kullanın. Servisi ve görüşmede kullandığınız kendi çağrı işaretinizi seçin. Gerçek TX frekansı ve uydu görüşmelerinde uydu adı gerekir. **Gönderimi önizle** ile gidecek ADIF alanlarını görün. Her gönderim için **… servisine gönder** düğmesini ayrıca kullanın. Çevrimdışı modda önizleme ve LoTW ADIF indirmesi çalışır.

- **QRZ Logbook** için ilgili defterin API anahtarı ve QRZ’nin gerekli gördüğü abonelik yetkisi gerekir. Her gönderim tek kayıt ekler ve yinelenen kayıtları korur. [QRZ Logbook API](https://www.qrz.com/docs/logbook/QRZLogbookAPI.html)
- **eQSL** için önizlemedeki istasyon çağrı işareti hesap adı olarak kullanılır. Parolayı gönderim sırasında girin. Aynı çağrı işaretine bağlı birden fazla konumunuz varsa eQSL profilinizdeki **QTH Nickname** değerini belirtin. [eQSL yükleme arayüzü](https://www.eqsl.cc/qslcard/ImportADIF.txt)
- **LoTW** için TrustedQSL (TQSL) kurulu olmalı ve TQSL’de ilgili çağrı işareti sertifikası ile istasyon konumu tanımlanmış olmalı. Konum adını TQSL’deki biçimiyle girin. TQSL imzalama ve gönderimi yapar. Alternatif olarak **LoTW için ADIF indir** ile dosyayı TQSL’de elle imzalayıp yükleyebilirsiniz. OrbitShelter Linux’ta TQSL’yi PATH üzerinde, Windows’ta ayrıca standart TrustedQSL kurulum dizininde arar. [ARRL’nin TQSL kılavuzu](https://lotw.arrl.org/lotw-help/cmdline/?lang=en)

QRZ anahtarı ve eQSL parolası yalnız gönderim sırasında HTTPS istek gövdesinde kullanılır. Kişisel notlar, ad, QTH, grid ve yerel QSL durumları paylaşım dosyasının dışında kalır. Servisin kabul yanıtı yükleme sonucudur. Görüşmenin karşı istasyonla eşleşmesi serviste görüntülenir. Sonuç belirsizse tekrar göndermeden önce servisteki kaydı kontrol edin.

**English.** In the logbook, open **QSL services** for one contact. Choose QRZ Logbook, eQSL or LoTW, enter the callsign you used and preview the ADIF before sending. Enter the QRZ Logbook key or eQSL password for each submission. LoTW uses your installed TQSL certificate and station location. Its ADIF download also works offline for manual signing.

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
| `istasyon/canlisstv.py` | Canlı SSTV: resim gelirken satır satır çözme |
| `istasyon/telsiz.py` | F4HWN telsizle USB bağlantısı: ekran, tuşlar, kanal ve durum okuma |
| `istasyon/otokanal.py` | Uydu geçişinde Doppler'e göre otomatik kanal |
| `arayuz/` | Arayüz (Leaflet) |

Testler: `.venv\Scripts\python -m pytest`

## Kurulumsuz program

`.venv\Scripts\pip install -r requirements-gelistirme.txt`, sonra `paketle.bat`. Sonuç `dist/OrbitShelter/` klasörüdür,
Python gerektirmez. Bu sürüm verileri `%LOCALAPPDATA%\YerIstasyonu` altında tutar (eski adla; ayarlar ve defter kaybolmasın diye).

## Gizlilik

Konum, çağrı işareti ve görüşmeler yerel veri klasöründe durur, git'e girmez. Dışarıya yalnız
CelesTrak (yörünge) isteği, istenirse röle listesi (DARD81), ADS-B (adsb.lol), AIS (aisstream.io), tropo (Open-Meteo) ve yer adları açılırsa OpenStreetMap (harita karoları) istekleri gider. ADS-B ve tropo için yuvarlanmış konum, AIS için yaklaşık bir alan gönderilir. Telsiz bağlantısı yalnız USB kablodan yapılır, internete bir şey gitmez.

## Kaynaklar

QSL yerleşimi ve kayıpsız PDF yaklaşımı için [QSL Manager](https://github.com/asprien/qsl-manager/tree/aa454c4740adbca22fda600aca7478a5fe9d28db) referans alındı. [MIT bildirimi](arayuz/varlik/qsl/QSL-MANAGER-MIT.txt) ve [DejaVu Sans yazı tipi lisansı](arayuz/varlik/qsl/FONT-LICENSE.txt) paketle birlikte dağıtılır. Varsayılan kart çizimleri OrbitShelter’da yerel olarak üretilir.

Telsiz tarafı [F4HWN](https://github.com/armel/uv-k1-k5v3-firmware-custom) (Armel Fauveau, F4HWN ve muzkr; Apache-2.0) yazılımı içindir;
bağlantı protokolü onun kaynak kodundan ve [CHIRP](https://chirpmyradio.com) sürücüsünden öğrenildi, programa kod kopyalanmadı.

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
