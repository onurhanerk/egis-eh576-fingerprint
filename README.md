<p align="center"><img src="data/parmakizi.svg" width="128" alt="Parmak İzi logosu"></p>

# Parmak İzi — EgisTec EH576 sürücüsü + fprintd arayüzü

Linux'ta **EgisTec EH576** (USB `1c7a:0576`) parmak izi okuyucusunu çalıştırmak
ve parmak izlerini yönetmek için masaüstü uygulaması. Bu sensör Lenovo Yoga 6 / Yoga 7
gibi dizüstülerde bulunur ve resmi libfprint tarafından desteklenmez.

```
lsusb | grep 1c7a:0576    # çıktı veriyorsa sürücü senin içindir
```

Arayüz fprintd üzerinden çalıştığı için **fprintd'nin desteklediği her okuyucuyla**
da kullanılabilir. Sürücü kurulumu yalnızca EH576 içindir.

## Özellikler

- **Sürücüyü kur:** EH576 bulunup sürücüsü kurulu değilse tek tuşla libfprint'i
  sürücüyle birlikte derler ve `/usr/local`'a kurar. Hiçbir paket dosyasının
  üzerine yazmaz, istenirse tamamen geri alınabilir.
- **Parmak kaydı, konum rehberiyle (20 basış):** sensör yaklaşık 5×4 mm ve parmağın
  sadece küçük bir bölümünü görür. Kayıt penceresi her basışta parmağın nereye
  konacağını söyler (orta, uç, boğum, sol, sağ…). Aynı yere basılarak yapılan
  kayıtlar çok daha sık reddedilir.
- **Silme:** tek parmak ya da hepsi.
- **Tanıma testi:** art arda N deneme yapar, tanıma oranını ölçer ve sonucu yorumlar.
- **Parmak iziyle giriş:** oturum açma, kilit ekranı ve `sudo` için tek bir
  onay kutusu (`pam-auth-update`, pkexec ile). Şifre her zaman yedek olarak çalışır.

## Kurulum

### .deb paketi (önerilen)

[Releases](../../releases) sayfasından `parmakizi_*_all.deb` dosyasını indir:

```sh
sudo apt install ./parmakizi_1.0.0_all.deb
```

Sonra uygulama menüsünden **Parmak İzi**'ni aç. Okuyucu bulunmazsa
**Sürücüyü kur** düğmesine bas. Bir terminal açılır ve sudo şifren istenir.

### Kaynaktan

```sh
git clone https://github.com/onurhanerk/egis-eh576-fingerprint.git
cd egis-eh576-fingerprint
sudo apt install python3-pyqt5 fprintd libpam-fprintd
./install.sh                    # ~/.local altına, sudo gerekmez
# veya: sudo ./install.sh --system
```

Sadece sürücü (arayüzsüz):

```sh
./driver/install-driver.sh              # kur
./driver/install-driver.sh --uninstall  # kaldır
EGIS0576_STAGES=12 ./driver/install-driver.sh   # kayıt basış sayısını değiştir (varsayılan 20)
```

Sürücü betiği derleme bağımlılıklarını `apt` ile kurar. `apt` bazı depolara
ulaşamazsa paketleri doğrudan indirir, apt'ın imzalı paket listesindeki SHA256
ile doğrular ve `dpkg` ile kurar. libfprint, freedesktop GitLab'dan test edilmiş
bir commit'e sabitlenmiş olarak indirilir.

`.deb` paketini kendin üretmek için: `packaging/build-deb.sh` (çıktı `dist/` altına).

## İyi bir kayıt için

1. Bir parmağı kaydederken her basışta pencerenin söylediği konumu uygula.
2. **Tanıma testi** ile 10 deneme yap. 8 ve üstü iyidir.
3. Oran düşükse parmağı daha çeşitli basışlarla yeniden kaydet. Aynı
   parmağı ikinci bir yuvaya kaydetmek işe yaramaz: fprintd kayıtlı olduğunu
   fark edip `enroll-duplicate` ile reddeder.
4. **Tanıma testini kayıtlı olmayan parmaklarınla da yap.** Bunlardan biri
   bile tanınıyorsa parmak iziyle girişi açma.
5. Ancak bundan sonra **Giriş** bölümünden parmak iziyle girişi aç.

## Uyarılar

- **Gabor eşleştiricisini (`EGIS0576_FRONTEND=gabor`) kullanma.** Bir Yoga 6
  13ALC7'de kayıtlı olmayan parmakları da tanıdı (yanlış kabul). Eşiği sürücü
  yazarının cihazına göre ayarlanmış; başka cihazlarda güvenli değil.

- Sürücü resmi değil, bir topluluk tersine mühendislik projesidir. Kolaylık
  için kullan; asıl güvenlik sınırı şifrendir.
- Bu sensöre **asla USB sıfırlama** (`usbreset` vb.) uygulama. Donar ve ancak
  tam kapatıp açmayla geri gelir.
- KDE Plasma 5.27 kilit ekranında parmak izinin devreye girmesi için önce boş
  Enter'a basmak gerekebilir.

## Teşekkürler ve lisans

`driver/src/` altındaki sürücü kodu
[tsteppy/egistec-eh576-libfprint](https://github.com/tsteppy/egistec-eh576-libfprint)
projesindendir (ayrıntılar `driver/src/DRIVER-README.md` içinde). O proje de
[Pengu601/EgisTec-EH576](https://github.com/Pengu601/EgisTec-EH576) ve
[Animeshz/EgisTec-EH575](https://github.com/Animeshz/EgisTec-EH575)
çalışmalarına dayanır.

Tüm depo, sürücüyle ve libfprint'le uyumlu olarak **LGPL-2.1-or-later** lisanslıdır.

---

**English:** GUI (PyQt5, Turkish UI) for fprintd: guided enrolment, delete,
verification test and PAM toggle, plus a one-click installer for the community
libfprint driver for the EgisTec EH576 (`1c7a:0576`) sensor, which upstream
libfprint does not support. Install the `.deb` from Releases, or run `./install.sh`.
