#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
#
# EgisTec EH576 (USB 1c7a:0576) sürücüsünü kurar: PHILIPPDEV5396/libfprint-egis0576
# projesinin Ubuntu TOD paketi (Egis'in kendi eşleştiricisi). Sistemin libfprint'ini
# değiştirmez; libfprint-2-tod1'in yüklediği bir modül ekler.
#
#   install-driver.sh                 indir, SHA256 doğrula, kur
#   install-driver.sh <dosya.deb>     elle indirilmiş paketi kur (GitHub'a erişim yoksa)
#   install-driver.sh --uninstall     kaldır
#
# Bu projenin eski sürümleri (v1.x) tsteppy/egistec-eh576-libfprint tabanlı bir
# libfprint'i /usr/local'a derliyordu. O sürücü bir Yoga 6 13ALC7'de kayıtsız
# parmakları kabul etti; bu betik onu bulursa kaldırır.
set -euo pipefail

VER=0.5.1
BASE="https://github.com/PHILIPPDEV5396/libfprint-egis0576/releases/download/v$VER"
# SHA256SUMS dosyasından (v0.5.1), betiğe sabitlenmiş:
declare -A DEBS=(
  [noble]="ubuntu-noble-libfprint-2-tod1-egis0576_${VER}.24.04_amd64.deb"
  [resolute]="ubuntu-resolute-libfprint-2-tod1-egis0576_${VER}.26.04_amd64.deb"
)
declare -A SUMS=(
  [noble]=dc9160480b39ca7f5b064afd5c47d6c44d0710c95e0bf8aede8d312e7fc74726
  [resolute]=fea9901d2d3f04af0a610afe49d13e8a69b65bba63b7789eca2a2f694a02a6b2
)
OLD_LIB=/usr/local/lib/x86_64-linux-gnu

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
bold()  { printf '\n\033[1m== %s ==\033[0m\n' "$*"; }
die()   { red "hata: $*"; exit 1; }

remove_old_build() {
  if ls "$OLD_LIB"/libfprint-2.so* >/dev/null 2>&1; then
    bold "Eski /usr/local libfprint (v1.x) kaldırılıyor"
    sudo rm -f "$OLD_LIB"/libfprint-2.so* "$OLD_LIB/pkgconfig/libfprint-2.pc"
    sudo rm -rf /usr/local/include/libfprint-2
    sudo ldconfig
    sudo rm -f /etc/egis0576.conf
  fi
}

if [ "${1:-}" = "--uninstall" ]; then
  bold "Kaldırılıyor"
  remove_old_build
  sudo apt-get remove -y libfprint-2-tod1-egis0576 2>/dev/null || sudo dpkg -r libfprint-2-tod1-egis0576 || true
  sudo systemctl restart fprintd 2>/dev/null || true
  green "Kaldırıldı."
  exit 0
fi

bold "Sistem"
command -v dpkg >/dev/null || die "yalnızca Ubuntu destekleniyor (Debian/Fedora/Arch için projenin kendi paketlerine bak)"
. /etc/os-release
CODE="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
[ -n "${DEBS[$CODE]:-}" ] || die "Ubuntu sürümü desteklenmiyor: '$CODE' (24.04 noble ya da 26.04 resolute gerekli)"
green "Ubuntu $CODE"
dpkg -s libfprint-2-tod1 >/dev/null 2>&1 || die "libfprint-2-tod1 kurulu değil:  sudo apt install libfprint-2-tod1 fprintd libpam-fprintd"
if lsusb -d 1c7a:0576 >/dev/null 2>&1; then
  green "sensör: $(lsusb -d 1c7a:0576)"
else
  red "1c7a:0576 bulunamadı. Bu sürücü yalnızca EgisTec EH576 içindir."
  red "Sensör az önce çalışıyorduysa donmuş olabilir: şarjı çıkar, kapat, güç düğmesini 20 sn basılı tut."
  read -rp "Yine de devam edilsin mi? [e/H] " a; [ "$a" = e ] || exit 1
fi

DEB="${DEBS[$CODE]}"; SUM="${SUMS[$CODE]}"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
if [ -n "${1:-}" ]; then
  [ -f "$1" ] || die "dosya yok: $1"
  cp "$1" "$WORK/$DEB"
else
  bold "İndiriliyor ($DEB)"
  curl -fL --retry 3 -o "$WORK/$DEB" "$BASE/$DEB" || die "indirilemedi. GitHub'a erişemiyorsan dosyayı başka yerden indirip:  $0 <dosya.deb>"
fi
echo "$SUM  $WORK/$DEB" | sha256sum -c --quiet - || die "SHA256 uyuşmadı; paket değiştirilmiş ya da yanlış dosya"
green "SHA256 doğrulandı"

remove_old_build

bold "Eski parmak izi kayıtları"
echo "Yeni sürücü önceki sürücülerin kayıtlarını kabul etmez; silinmeleri gerekir."
fprintd-delete "$USER" >/dev/null 2>&1 && green "silindi" || echo "(silinecek kayıt yok ya da silinemedi)"

bold "Kuruluyor (sudo)"
sudo apt-get install -y --no-download "$WORK/$DEB" || sudo dpkg -i "$WORK/$DEB"
sudo systemctl restart fprintd
sleep 2
if fprintd-list "$USER" 2>&1 | grep -q 'EH576'; then
  green "Sürücü kuruldu: $(fprintd-list "$USER" 2>&1 | grep -o 'on .*EH576' | head -1 | sed 's/^on //')"
else
  red "fprintd sensörü görmüyor. Bilgisayarı yeniden başlatmayı dene."
fi
cat <<'MSG'

Şimdi Parmak İzi uygulamasında parmağını kaydet. Parmak iziyle girişi açmadan
önce Tanıma testini KAYITLI OLMAYAN her parmağınla ayrı ayrı yap: hiçbiri
tanınmamalı.
MSG
