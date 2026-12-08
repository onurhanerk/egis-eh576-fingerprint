<p align="center"><img src="data/parmakizi.svg" width="128" alt="Parmak İzi logosu"></p>

# Parmak İzi — EgisTec EH576 sürücü kurucusu + fprintd arayüzü

Linux'ta **EgisTec EH576** (USB `1c7a:0576`) parmak izi okuyucusunu çalıştırmak
ve parmak izlerini yönetmek için masaüstü uygulaması. Bu sensör Lenovo Yoga 6 /
Yoga 7 / IdeaPad Flex 5 gibi dizüstülerde bulunur ve resmi libfprint tarafından
desteklenmez.

```
lsusb | grep 1c7a:0576    # çıktı veriyorsa sürücü senin içindir
```

Arayüz fprintd üzerinden çalıştığı için **fprintd'nin desteklediği her okuyucuyla**
kullanılabilir. Sürücü kurulumu yalnızca EH576 içindir.

## Özellikler

- **Sürücüyü kur:** EH576 bulunup sürücüsü yoksa tek tuşla
  [PHILIPPDEV5396/libfprint-egis0576](https://github.com/PHILIPPDEV5396/libfprint-egis0576)
  projesinin Ubuntu paketini indirir, betiğe sabitlenmiş SHA256 ile doğrular ve
  kurar. Paket sistemin libfprint'ini değiştirmez, yanına bir modül ekler.
- **Parmak kaydı, konum rehberiyle:** sensör yaklaşık 5×4 mm ve parmağın küçük
  bir bölümünü görür. Kayıt penceresi her basışta parmağın nereye konacağını
  söyler (orta, uç, boğum, sol, sağ…). Sıra önemli değil, çeşitlilik önemli.
- **Silme:** tek parmak ya da hepsi.
- **Tanıma testi:** art arda N deneme yapar ve tanıma oranını ölçer.
- **Parmak iziyle giriş:** oturum açma, kilit ekranı ve `sudo` için tek bir
  onay kutusu (`pam-auth-update`, pkexec ile). Şifre her zaman yedek olarak çalışır.

## Kurulum (Ubuntu 24.04 / 26.04 ve türevleri)

[Releases](../../releases) sayfasından `parmakizi_*_all.deb` dosyasını indir:

```sh
sudo apt install ./parmakizi_2.0.0_all.deb
```

Menüden **Parmak İzi**'ni aç ve **Sürücüyü kur**'a bas. Bir terminal açılır,
sudo şifren istenir. Sonra **Yenile** ve parmağını kaydet.

Kaynaktan:

```sh
git clone https://github.com/onurhanerk/egis-eh576-fingerprint.git
cd egis-eh576-fingerprint
sudo apt install python3-pyqt5 fprintd libpam-fprintd libfprint-2-tod1
./install.sh                        # ~/.local altına, sudo gerekmez
./driver/install-driver.sh          # sürücü
./driver/install-driver.sh --uninstall
```

GitHub'a erişemeyen bir ağdaysan sürücü paketini başka yerden indirip
`./driver/install-driver.sh <dosya.deb>` ile kurabilirsin. SHA256 yine
doğrulanır.

## Güvenlik: girişi açmadan önce mutlaka test et

Bu sensördeki tüm Linux sürücüleri topluluk tersine mühendislik projesidir ve
doğrulukları **cihazdan cihaza çok değişiyor**:

- Bu projenin v1.x sürümleri
  [tsteppy/egistec-eh576-libfprint](https://github.com/tsteppy/egistec-eh576-libfprint)
  sürücüsünü kuruyordu. Bir **Yoga 6 13ALC7**'de bu sürücü, hem varsayılan hem
  Gabor eşleştiricisiyle, aynı kişinin **kayıtlı olmayan parmaklarını kabul etti**
  ve girişe izin verdi. Bu yüzden v2.0'da bırakıldı.
- Şimdi kurulan PHILIPPDEV5396 paketi Egis'in kendi eşleştiricisini kullanıyor.
  Projenin kendi ölçümlerinde bu eşleştirici ölçülen hiçbir cihazda yabancı
  parmağı kabul etmedi. Bedeli, bazı cihazlarda doğru parmağı sık reddetmesi
  (%0 – %62). Ölçümler az sayıda cihazda ve hep aynı kişinin diğer
  parmaklarıyla yapıldı; başka bir insanla hiç test edilmedi. 24.04 paketiyle
  gerçek parmak testi proje tarafında henüz bildirilmedi.

Bu yüzden:

1. Parmağını kaydet.
2. **Tanıma testi**'ni **kayıtlı olmayan her parmağınla ayrı ayrı** 5'er kez yap.
   Hiçbiri tanınmamalı.
3. Ancak bundan sonra **Giriş** kutusunu aç. Bir tane bile tanınan olduysa açma.
4. Asıl güvenlik sınırı şifrendir; parmak izi kolaylık içindir.

## Bilinen sorunlar

- **Sensör donabilir.** USB'den düşerse (`lsusb`'da görünmez, çekirdek
  günlüğünde `device descriptor read/64, error -110`) yeniden başlatmak ya da
  kapatıp açmak yetmeyebilir: şarj aletini çıkar, kapat, güç düğmesini 20 sn
  basılı tut, sonra aç.
- Bu sensöre **asla** `usbreset` gibi USB sıfırlama uygulama.
- Ubuntu varsayılanı parmak izine tek deneme hakkı verir (`max-tries=1`).
  Uygulamadaki **Giriş** kutusu bunun yerine 3 deneme / 20 sn veren kendi
  profilini (`fprintd-parmakizi`) kurar.
- KDE Plasma 5.27 kilit ekranında parmak izi ile şifre sırayla sorulur: önce
  parmağını okut ya da 20 sn bekle / boş Enter'a bas, sonra şifre çalışır.

## Teşekkürler ve lisans

Sürücü: [PHILIPPDEV5396/libfprint-egis0576](https://github.com/PHILIPPDEV5396/libfprint-egis0576)
(Ubuntu TOD paketi: [irvingpop](https://github.com/irvingpop)). Önceki çalışmalar:
[tsteppy/egistec-eh576-libfprint](https://github.com/tsteppy/egistec-eh576-libfprint),
[Pengu601/EgisTec-EH576](https://github.com/Pengu601/EgisTec-EH576),
[Animeshz/EgisTec-EH575](https://github.com/Animeshz/EgisTec-EH575).

Bu depo **LGPL-2.1-or-later** lisanslıdır. Sürücü paketi bu depoda bulunmaz,
kurulum sırasında kendi yayın sayfasından indirilir.

---

**English:** GUI (PyQt5, Turkish UI) for fprintd — guided enrolment, delete,
verification test, PAM toggle — plus a one-click installer for the
PHILIPPDEV5396 Ubuntu TOD driver for the EgisTec EH576 (`1c7a:0576`), pinned by
SHA256. v1.x installed the tsteppy driver, which produced false accepts (other
fingers of the same person) on a Yoga 6 13ALC7; **test with every unenrolled
finger before enabling PAM login.**
