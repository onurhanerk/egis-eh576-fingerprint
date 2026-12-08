#!/usr/bin/env bash
# Parmak İzi uygulamasını kurar.
#   ./install.sh               sadece bu kullanıcı için (~/.local, sudo gerekmez)
#   sudo ./install.sh --system  tüm sistem için (/usr/local)
#   ./install.sh --uninstall   (veya sudo ... --system --uninstall) kaldırır
# EH576 sürücüsü ayrıca kurulur: uygulamadaki "Sürücüyü kur" düğmesi ya da
#   ./driver/install-driver.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

PREFIX="$HOME/.local"; UNINSTALL=0
for a in "$@"; do
  case "$a" in
    --system) PREFIX=/usr/local ;;
    --uninstall) UNINSTALL=1 ;;
    *) echo "bilinmeyen seçenek: $a"; exit 1 ;;
  esac
done
SHARE="$PREFIX/share/parmakizi"

if [ $UNINSTALL = 1 ]; then
  rm -rf "$SHARE" "$PREFIX/bin/parmakizi" "$PREFIX/share/applications/parmakizi.desktop" \
         "$PREFIX/share/icons/hicolor/scalable/apps/parmakizi.svg"
  echo "Parmak İzi kaldırıldı ($PREFIX)."
  exit 0
fi

python3 -c 'import PyQt5.QtWidgets, PyQt5.QtDBus' 2>/dev/null || {
  echo "PyQt5 gerekli:  sudo apt install python3-pyqt5"; exit 1; }
command -v fprintd >/dev/null || [ -x /usr/libexec/fprintd ] || {
  echo "Uyarı: fprintd kurulu değil:  sudo apt install fprintd libpam-fprintd"; }

install -d "$SHARE/driver" "$PREFIX/bin" "$PREFIX/share/applications" \
           "$PREFIX/share/icons/hicolor/scalable/apps"
install -m755 app/parmakizi.py "$SHARE/parmakizi.py"
install -m644 data/parmakizi.svg "$SHARE/parmakizi.svg"
install -m644 data/fprintd-parmakizi.pam-config "$SHARE/fprintd-parmakizi.pam-config"
install -m755 driver/install-driver.sh "$SHARE/driver/install-driver.sh"
ln -sf "$SHARE/parmakizi.py" "$PREFIX/bin/parmakizi"
# ~/.local/bin masaüstü oturumunun PATH'inde olmayabilir: tam yol yaz
sed "s|^Exec=parmakizi|Exec=$PREFIX/bin/parmakizi|" data/parmakizi.desktop > "$PREFIX/share/applications/parmakizi.desktop"
chmod 644 "$PREFIX/share/applications/parmakizi.desktop"
install -m644 data/parmakizi.svg "$PREFIX/share/icons/hicolor/scalable/apps/parmakizi.svg"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$PREFIX/share/applications" 2>/dev/null || true
command -v kbuildsycoca5 >/dev/null && kbuildsycoca5 >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$PREFIX/share/icons/hicolor" 2>/dev/null || true

echo "Kuruldu: $PREFIX/bin/parmakizi  (uygulama menüsünde: Parmak İzi)"
