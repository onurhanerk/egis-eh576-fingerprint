#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
#
# EgisTec EH576 (USB 1c7a:0576) libfprint sürücüsünü derler ve /usr/local'a kurar.
#
#   install-driver.sh              derle + kur
#   install-driver.sh --uninstall  kaldır (dağıtımın libfprint'i geri gelir)
#
# /usr/local/lib/x86_64-linux-gnu, linker aramasında /usr/lib'den önce gelir;
# böylece hiçbir paket dosyasının üzerine yazmadan dağıtımın libfprint'inin
# önüne geçer. Ortam değişkenleri:
#   EGIS0576_FRONTEND=gabor   alternatif (Gabor) eşleştirici. UYARI: Yoga 6
#                             13ALC7de kayıtsız parmakları kabul etti; önerilmez
#   EGIS0576_STAGES=<n>       kayıtta alınacak basış sayısı (varsayılan 20;
#                             asıl projede 8. Fazlası daha geniş parmak alanı
#                             kaplar ve reddedilmeyi azaltır)
#   LIBFPRINT_REF=<commit>    farklı bir libfprint sürümü kullan
set -euo pipefail

PREFIX=/usr/local
LIBDIR=lib/x86_64-linux-gnu
SRC="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)/src"
WORK="${XDG_CACHE_HOME:-$HOME/.cache}/egis-eh576-build"
# Bu sürücüyle test edilmiş libfprint commit'i (2026-12-08 master)
LIBFPRINT_REF="${LIBFPRINT_REF:-e7d5dff00aec813df43ed8d13dcd5b5e6ee1ca9b}"
STAGES="${EGIS0576_STAGES:-20}"
[[ "$STAGES" =~ ^[0-9]+$ ]] && [ "$STAGES" -ge 4 ] && [ "$STAGES" -le 40 ] || { echo "EGIS0576_STAGES 4-40 arası olmalı"; exit 1; }
LIBFPRINT_URL="https://gitlab.freedesktop.org/libfprint/libfprint/-/archive/$LIBFPRINT_REF/libfprint-$LIBFPRINT_REF.tar.gz"
DEPS=(meson ninja-build gcc pkg-config libglib2.0-dev libgusb-dev
      libnss3-dev libgudev-1.0-dev curl fprintd libpam-fprintd)

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
bold()  { printf '\n\033[1m== %s ==\033[0m\n' "$*"; }
die()   { red "hata: $*"; exit 1; }

if [ "${1:-}" = "--uninstall" ]; then
  bold "Kaldırılıyor"
  sudo rm -f "$PREFIX/$LIBDIR"/libfprint-2.so* "$PREFIX/$LIBDIR/pkgconfig/libfprint-2.pc"
  sudo rm -rf "$PREFIX/include/libfprint-2"
  sudo ldconfig
  sudo systemctl stop fprintd 2>/dev/null || true
  green "Kaldırıldı. Dağıtımın libfprint'i yeniden etkin."
  exit 0
fi

bold "Sensör"
if lsusb -d 1c7a:0576 >/dev/null 2>&1; then
  green "bulundu: $(lsusb -d 1c7a:0576)"
else
  red "1c7a:0576 bulunamadı; bu sürücü yalnızca EgisTec EH576 içindir."
  read -rp "Yine de devam edilsin mi? [e/H] " a; [ "$a" = e ] || exit 1
fi
command -v apt-get >/dev/null || die "şimdilik yalnızca Debian/Ubuntu ailesi destekleniyor"

bold "Bağımlılıklar"
missing=()
for p in "${DEPS[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
if [ ${#missing[@]} -eq 0 ]; then
  green "hepsi kurulu"
else
  echo "eksik: ${missing[*]}"
  if ! sudo apt-get install -y "${missing[@]}"; then
    # apt bazı depolara ulaşamıyorsa: paketleri curl ile tek tek indir,
    # apt'ın imzalı listesindeki SHA256 ile doğrula ve dpkg ile kur.
    red "apt-get başarısız; paketler doğrudan indirilecek"
    debs="$WORK/debs"; rm -rf "$debs"; mkdir -p "$debs"
    apt-get install --print-uris -qq "${missing[@]}" | grep -oE "^'[^']+'" | tr -d "'" |
    while read -r u; do
      f="$debs/$(basename "$u")"
      curl -fsS -m 300 -o "$f" "$u" ||
        curl -fsS -m 300 -o "$f" "${u/security.ubuntu.com/archive.ubuntu.com}" ||
        die "indirilemedi: $u"
      p=$(dpkg-deb -f "$f" Package); v=$(dpkg-deb -f "$f" Version); ar=$(dpkg-deb -f "$f" Architecture)
      exp=$(apt-cache show "$p:$ar=$v" | awk '/^SHA256:/{print $2; exit}')
      [ -n "$exp" ] && [ "$(sha256sum "$f" | cut -d' ' -f1)" = "$exp" ] || die "SHA256 uyuşmadı: $f"
    done
    sudo dpkg -i "$debs"/*.deb
  fi
fi

bold "libfprint kaynağı (${LIBFPRINT_REF:0:12})"
mkdir -p "$WORK"
LF="$WORK/libfprint-$LIBFPRINT_REF"
if [ ! -f "$LF/meson.build" ]; then
  curl -fL --retry 3 -o "$WORK/libfprint.tar.gz" "$LIBFPRINT_URL"
  tar xzf "$WORK/libfprint.tar.gz" -C "$WORK"
fi

bold "Sürücü ekleniyor"
cp "$SRC"/egis0576.c "$SRC"/egis0576.h "$SRC"/egis_match.h "$LF/libfprint/drivers/"
sed -i "s/^#define EGIS0576_ENROLL_STAGES [0-9]*/#define EGIS0576_ENROLL_STAGES $STAGES/" "$LF/libfprint/drivers/egis0576.c"
grep -q "^#define EGIS0576_ENROLL_STAGES $STAGES" "$LF/libfprint/drivers/egis0576.c" || die "basış sayısı ayarlanamadı"
green "kayıt basış sayısı: $STAGES"
case "${EGIS0576_FRONTEND:-default}" in
  default) cp "$SRC/egis_match.c" "$LF/libfprint/drivers/egis_match.c" ;;
  gabor)   cp "$SRC/egis_match_gabor.c" "$LF/libfprint/drivers/egis_match.c"
           red "UYARI: gabor bazı cihazlarda kayıtsız parmakları kabul ediyor (yanlış kabul)." ;;
  *)       die "EGIS0576_FRONTEND 'default' ya da 'gabor' olmalı" ;;
esac
grep -q "'egis0576'" "$LF/meson.build" ||
  sed -i "s/^\( *\)'egis0570': {},/\1'egis0570': {},\n\1'egis0576': {},/" "$LF/meson.build"
grep -q "egis0576.c" "$LF/libfprint/meson.build" ||
  sed -i "s|^\( *\)'egis0570' : files('drivers/egis0570.c'),|\1'egis0570' : files('drivers/egis0570.c'),\n\1'egis0576' : files(\n\1    'drivers/egis0576.c',\n\1    'drivers/egis_match.c',\n\1),|" \
      "$LF/libfprint/meson.build"
grep -q "'egis0576'" "$LF/meson.build" || die "sürücü meson.build'e eklenemedi"

bold "Derleniyor"
rm -rf "$LF/build"
meson setup "$LF/build" "$LF" --prefix="$PREFIX" --libdir="$LIBDIR" \
  -Ddrivers=egis0576 -Ddoc=false -Dintrospection=false -Dgtk-examples=false
ninja -C "$LF/build"

bold "Kuruluyor (sudo)"
sudo meson install -C "$LF/build"
sudo ldconfig
RESOLVED=$(ldconfig -p | awk '/libfprint-2\.so\.2 / && !f {print $NF; f=1}')
case "$RESOLVED" in
  "$PREFIX"/*) green "libfprint-2.so.2 -> $RESOLVED" ;;
  *) die "dağıtımın kütüphanesi hâlâ önde: $RESOLVED" ;;
esac
sudo systemctl stop fprintd 2>/dev/null || true   # bir sonraki kullanımda yeni sürücüyle açılır

bold "Bitti"
green "Sürücü kuruldu. Parmak İzi uygulamasında “Yenile”ye basıp parmak kaydedebilirsin."
