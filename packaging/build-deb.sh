#!/usr/bin/env bash
# dist/parmakizi_<sürüm>_all.deb paketini üretir (uygulama /usr altına kurulur).
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$ROOT/app/parmakizi.py")
PKG="$ROOT/dist/pkg"; rm -rf "$PKG"
SHARE="$PKG/usr/share/parmakizi"
install -d "$SHARE/driver" "$PKG/usr/bin" "$PKG/usr/share/applications" \
           "$PKG/usr/share/icons/hicolor/scalable/apps" "$PKG/usr/share/doc/parmakizi" "$PKG/DEBIAN"
install -m755 "$ROOT/app/parmakizi.py" "$SHARE/parmakizi.py"
install -m644 "$ROOT/data/parmakizi.svg" "$SHARE/parmakizi.svg"
install -m644 "$ROOT/data/fprintd-parmakizi.pam-config" "$SHARE/fprintd-parmakizi.pam-config"
install -m755 "$ROOT/driver/install-driver.sh" "$SHARE/driver/install-driver.sh"
ln -s ../share/parmakizi/parmakizi.py "$PKG/usr/bin/parmakizi"
install -m644 "$ROOT/data/parmakizi.desktop" "$PKG/usr/share/applications/"
install -m644 "$ROOT/data/parmakizi.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/"
install -m644 "$ROOT/README.md" "$PKG/usr/share/doc/parmakizi/"
install -m644 "$ROOT/LICENSE" "$PKG/usr/share/doc/parmakizi/copyright"
cat > "$PKG/DEBIAN/control" <<CTL
Package: parmakizi
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-pyqt5, fprintd, libpam-fprintd, libfprint-2-tod1, curl, pkexec | policykit-1
Recommends: usbutils
Maintainer: Onurhan Erkoç <40168137+onurhanerk@users.noreply.github.com>
Homepage: https://github.com/onurhanerk/egis-eh576-fingerprint
Description: Fingerprint manager GUI for fprintd (with EgisTec EH576 driver installer)
 Enrol (with position guidance), delete and test fingerprints, and enable
 fingerprint login through PAM. Works with any fprintd-supported reader and
 can install the community TOD driver for EgisTec EH576 (1c7a:0576).
CTL
mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/parmakizi_${VERSION}_all.deb"
rm -rf "$PKG"
