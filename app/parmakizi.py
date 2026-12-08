#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parmak İzi — fprintd için basit bir yönetim arayüzü.

Parmak kaydetme (konum rehberli), silme, tanıma testi ve parmak iziyle
giriş (PAM) ayarı. Tüm işlemler fprintd'nin D-Bus API'si üzerinden yapılır,
bu yüzden fprintd'nin desteklediği her okuyucuyla çalışır. EgisTec EH576
(1c7a:0576) için sürücü kurulumunu da başlatabilir.
"""

import os
import shutil
import subprocess
import sys

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
from PyQt5.QtGui import QFont, QIcon
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

APP_NAME = "Parmak İzi"
APP_ID = "parmakizi"
VERSION = "2.1.0"

FPRINT = "net.reactivated.Fprint"
MANAGER_PATH = "/net/reactivated/Fprint/Manager"
MANAGER_IFACE = "net.reactivated.Fprint.Manager"
DEVICE_IFACE = "net.reactivated.Fprint.Device"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

EH576_USB_ID = "1c7a:0576"
PAM_PROFILE_NAME = "fprintd-parmakizi.pam-config"

HERE = os.path.dirname(os.path.realpath(__file__))
DRIVER_SCRIPT_CANDIDATES = [
    os.path.join(HERE, "driver", "install-driver.sh"),          # kurulu düzen
    os.path.join(HERE, "..", "driver", "install-driver.sh"),    # depodan çalıştırma
]

# (fprintd adı, görünen ad) — el başına başparmaktan serçe parmağa
FINGERS = {
    "left": [
        ("left-thumb", "Başparmak"),
        ("left-index-finger", "İşaret"),
        ("left-middle-finger", "Orta"),
        ("left-ring-finger", "Yüzük"),
        ("left-little-finger", "Serçe"),
    ],
    "right": [
        ("right-thumb", "Başparmak"),
        ("right-index-finger", "İşaret"),
        ("right-middle-finger", "Orta"),
        ("right-ring-finger", "Yüzük"),
        ("right-little-finger", "Serçe"),
    ],
}
FINGER_LABEL = {
    key: f"{'Sol' if hand == 'left' else 'Sağ'} {name.lower()}"
    for hand, items in FINGERS.items() for key, name in items
}

# Küçük sensörlerde (EH576 ~5x4 mm) her basış parmağın farklı bir bölgesini
# görmeli; aynı yere basılan kayıt çok daha sık reddedilir.
POSITIONS = [
    ("Tam orta", "Parmağını sensörün ortasına düz bas."),
    ("Parmak ucu", "Sadece parmak ucunla bas (parmağı biraz geri çek)."),
    ("Boğuma yakın", "Parmağı biraz ileri it, boğuma yakın kısımla bas."),
    ("Sol yan", "Parmağı sola kaydır, sol yanıyla bas."),
    ("Sağ yan", "Parmağı sağa kaydır, sağ yanıyla bas."),
    ("Sola yatık", "Parmağı sola doğru yuvarlayarak bas."),
    ("Sağa yatık", "Parmağı sağa doğru yuvarlayarak bas."),
    ("Sol üst çapraz", "Ucu sola bakacak şekilde çapraz bas."),
    ("Sağ üst çapraz", "Ucu sağa bakacak şekilde çapraz bas."),
    ("Tam orta", "Son olarak yine ortadan düz bas."),
]

ENROLL_MSGS = {
    "enroll-stage-passed": ("ok", "Alındı. Parmağını kaldır."),
    "enroll-retry-scan": ("warn", "Okunamadı, aynı konumda tekrar bas."),
    "enroll-swipe-too-short": ("warn", "Çok kısa oldu, tekrar bas."),
    "enroll-finger-not-centered": ("warn", "Parmak ortalanmadı, tekrar bas."),
    "enroll-remove-and-retry": ("warn", "Parmağını kaldır ve tekrar bas."),
    "enroll-completed": ("ok", "Kayıt tamamlandı!"),
    "enroll-failed": ("err", "Kayıt başarısız oldu."),
    "enroll-data-full": ("err", "Cihazda yer kalmadı."),
    "enroll-duplicate": ("err", "Bu parmak zaten başka bir yuvaya kayıtlı. "
                         "Aynı parmak iki kez kaydedilemez; önce eski "
                         "kaydını sil ya da başka bir parmak kullan."),
    "enroll-disconnected": ("err", "Cihazla bağlantı koptu."),
    "enroll-unknown-error": ("err", "Bilinmeyen hata."),
}
VERIFY_MSGS = {
    "verify-match": ("ok", "Tanındı"),
    "verify-no-match": ("err", "Tanınmadı"),
    "verify-retry-scan": ("warn", "Okunamadı, tekrar bas."),
    "verify-swipe-too-short": ("warn", "Çok kısa oldu, tekrar bas."),
    "verify-finger-not-centered": ("warn", "Parmak ortalanmadı, tekrar bas."),
    "verify-remove-and-retry": ("warn", "Parmağını kaldır ve tekrar bas."),
    "verify-disconnected": ("err", "Cihazla bağlantı koptu."),
    "verify-unknown-error": ("err", "Bilinmeyen hata."),
}
COLORS = {"ok": "#2e9d4f", "warn": "#c98a00", "err": "#d0393e", "info": None}


class FprintError(Exception):
    def __init__(self, name, text):
        super().__init__(text)
        self.name = name

    def friendly(self):
        n = self.name or ""
        if n.endswith("AlreadyInUse"):
            return ("Okuyucu şu anda başka bir uygulama tarafından kullanılıyor "
                    "(örneğin kilit ekranı veya açık bir terminal komutu).")
        if "already open" in str(self):
            return ("Okuyucu servisi (fprintd) takılı kalmış: okuyucuyu açık "
                    "sanıyor. Terminalde şunu çalıştır, sonra Yenile'ye bas:\n"
                    "sudo systemctl restart fprintd")
        if n.endswith("PermissionDenied"):
            return "Bu işlem için yetki verilmedi."
        if n.endswith("NoEnrolledPrints"):
            return "Kayıtlı parmak izi yok."
        if n.endswith("NoSuchDevice"):
            return "Parmak izi okuyucu bulunamadı."
        return f"{self} ({n})"


def _unwrap(v):
    return v.variant() if hasattr(v, "variant") else v


class Fprint(QObject):
    """fprintd D-Bus API'sinin ince bir sarmalayıcısı."""

    enrollStatus = pyqtSignal(str, bool)
    verifyStatus = pyqtSignal(str, bool)

    def __init__(self):
        super().__init__()
        self.bus = QDBusConnection.systemBus()
        self.path = None
        self.dev = None

    def _check(self, msg):
        if msg.type() == QDBusMessage.ErrorMessage:
            raise FprintError(msg.errorName(), msg.errorMessage())
        return msg.arguments()

    def find_device(self):
        """Varsayılan okuyucuyu bulur; yoksa None döner."""
        mgr = QDBusInterface(FPRINT, MANAGER_PATH, MANAGER_IFACE, self.bus)
        if not mgr.isValid():
            raise FprintError("NoService", "fprintd servisine ulaşılamadı. "
                              "'fprintd' paketi kurulu mu?")
        mgr.setTimeout(15000)
        try:
            args = self._check(mgr.call("GetDefaultDevice"))
        except FprintError as e:
            if e.name.endswith("NoSuchDevice"):
                return None
            raise
        path = args[0]
        path = path.path() if hasattr(path, "path") else str(path)
        if path != self.path:
            if self.path:
                for sig in ("EnrollStatus", "VerifyStatus"):
                    self.bus.disconnect(FPRINT, self.path, DEVICE_IFACE, sig,
                                        self._on_signal)
            self.path = path
            self.dev = QDBusInterface(FPRINT, path, DEVICE_IFACE, self.bus)
            self.dev.setTimeout(30000)
            for sig in ("EnrollStatus", "VerifyStatus"):
                self.bus.connect(FPRINT, path, DEVICE_IFACE, sig,
                                 self._on_signal)
        return path

    @pyqtSlot(QDBusMessage)
    def _on_signal(self, msg):
        result, done = msg.arguments()
        if msg.member() == "EnrollStatus":
            self.enrollStatus.emit(result, bool(done))
        else:
            self.verifyStatus.emit(result, bool(done))

    def prop(self, name):
        props = QDBusInterface(FPRINT, self.path, PROPS_IFACE, self.bus)
        return _unwrap(self._check(props.call("Get", DEVICE_IFACE, name))[0])

    def call(self, method, *args):
        return self._check(self.dev.call(method, *args))

    def list_fingers(self):
        try:
            return list(self.call("ListEnrolledFingers", "")[0])
        except FprintError as e:
            if e.name.endswith("NoEnrolledPrints"):
                return []
            raise

    def claim(self):
        self.call("Claim", "")

    def release(self):
        try:
            self.call("Release")
        except FprintError:
            pass


def pam_enabled():
    try:
        with open("/etc/pam.d/common-auth") as f:
            return "pam_fprintd.so" in f.read()
    except OSError:
        return False


def eh576_present():
    try:
        out = subprocess.run(["lsusb", "-d", EH576_USB_ID],
                             capture_output=True, text=True, timeout=5)
        return out.returncode == 0 and EH576_USB_ID in out.stdout
    except (OSError, subprocess.SubprocessError):
        return False


PAM_PROFILE_SRC = next(
    (os.path.realpath(p) for p in (os.path.join(HERE, PAM_PROFILE_NAME),
                                   os.path.join(HERE, "..", "data", PAM_PROFILE_NAME))
     if os.path.isfile(p)), "")


def driver_script():
    for p in DRIVER_SCRIPT_CANDIDATES:
        if os.path.isfile(p):
            return os.path.realpath(p)
    return None


def run_in_terminal(cmd):
    """Komutu kullanıcının görebileceği bir terminalde çalıştırır."""
    wrapped = cmd + ["; echo; read -rp 'Kapatmak için Enter...' _"]
    shell = ["bash", "-c", " ".join(wrapped)]
    for term, prefix in (("konsole", ["konsole", "-e"]),
                         ("gnome-terminal", ["gnome-terminal", "--"]),
                         ("xfce4-terminal", ["xfce4-terminal", "-x"]),
                         ("x-terminal-emulator", ["x-terminal-emulator", "-e"]),
                         ("xterm", ["xterm", "-e"])):
        if shutil.which(term):
            subprocess.Popen(prefix + shell)
            return True
    return False


def app_icon():
    """Önce temadaki simge, yoksa uygulamanın yanındaki SVG."""
    icon = QIcon.fromTheme(APP_ID)
    if icon.isNull():
        for p in (os.path.join(HERE, "parmakizi.svg"),
                  os.path.join(HERE, "..", "data", "parmakizi.svg")):
            if os.path.isfile(p):
                return QIcon(p)
    return icon


def status_label(text, kind="info"):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    if COLORS.get(kind):
        lbl.setStyleSheet(f"color: {COLORS[kind]};")
    return lbl


def set_status(lbl, text, kind="info"):
    lbl.setText(text)
    c = COLORS.get(kind)
    lbl.setStyleSheet(f"color: {c}; font-weight: bold;" if c else "")


class EnrollDialog(QDialog):
    def __init__(self, fp, finger, parent=None):
        super().__init__(parent)
        self.fp = fp
        self.finger = finger
        self.stage = 0
        self.active = False
        self.finished_ok = False
        try:
            self.stages = int(fp.prop("num-enroll-stages"))
        except (FprintError, TypeError, ValueError):
            self.stages = 8

        self.setWindowTitle(f"Kayıt — {FINGER_LABEL.get(finger, finger)}")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)

        intro = QLabel(
            f"<b>{FINGER_LABEL.get(finger, finger)}</b> parmağını "
            f"<b>{self.stages}</b> kez okutacaksın. Her basışta parmağını "
            "aşağıda yazan konuma getir, yaklaşık 1 saniye tut ve tamamen kaldır.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        box = QFrame()
        box.setFrameShape(QFrame.StyledPanel)
        bl = QVBoxLayout(box)
        self.step_lbl = QLabel()
        f = QFont()
        f.setPointSize(f.pointSize() + 2)
        self.step_lbl.setFont(f)
        self.pos_lbl = QLabel()
        f2 = QFont()
        f2.setPointSize(f2.pointSize() + 6)
        f2.setBold(True)
        self.pos_lbl.setFont(f2)
        self.pos_lbl.setAlignment(Qt.AlignCenter)
        self.hint_lbl = QLabel()
        self.hint_lbl.setAlignment(Qt.AlignCenter)
        self.hint_lbl.setWordWrap(True)
        bl.addWidget(self.step_lbl)
        bl.addWidget(self.pos_lbl)
        bl.addWidget(self.hint_lbl)
        lay.addWidget(box)

        self.bar = QProgressBar()
        self.bar.setRange(0, self.stages)
        lay.addWidget(self.bar)

        self.msg = status_label("")
        lay.addWidget(self.msg)

        btns = QHBoxLayout()
        btns.addStretch()
        self.close_btn = QPushButton("İptal")
        self.close_btn.clicked.connect(self.reject)
        btns.addWidget(self.close_btn)
        lay.addLayout(btns)

        fp.enrollStatus.connect(self.on_status)
        self.show_step()
        QTimer.singleShot(100, self.start)

    def show_step(self):
        n = min(self.stage, self.stages - 1)
        title, hint = POSITIONS[n % len(POSITIONS)]
        if n == self.stages - 1:
            title, hint = POSITIONS[-1]
        rounds = -(-self.stages // len(POSITIONS))
        tur = f"   ({n // len(POSITIONS) + 1}. tur / {rounds})" if rounds > 1 else ""
        self.step_lbl.setText(f"Basış {n + 1} / {self.stages}{tur}")
        self.pos_lbl.setText(title)
        self.hint_lbl.setText(hint)
        self.bar.setValue(self.stage)

    def start(self):
        try:
            self.fp.claim()
            self.fp.call("EnrollStart", self.finger)
        except FprintError as e:
            self.fp.release()
            set_status(self.msg, e.friendly(), "err")
            self.close_btn.setText("Kapat")
            return
        self.active = True
        set_status(self.msg, "Okuyucu hazır — parmağını koy.", "info")

    def stop(self):
        if self.active:
            self.active = False
            try:
                self.fp.call("EnrollStop")
            except FprintError:
                pass
            self.fp.release()

    @pyqtSlot(str, bool)
    def on_status(self, result, done):
        if not self.active:
            return
        kind, text = ENROLL_MSGS.get(result, ("warn", result))
        if result == "enroll-stage-passed":
            self.stage += 1
            self.show_step()
            if self.stage < self.stages:
                text += " Sıradaki konuma geç."
        set_status(self.msg, text, kind)
        if done:
            self.stop()
            if result == "enroll-completed":
                self.finished_ok = True
                self.bar.setValue(self.stages)
                self.step_lbl.setText("Bitti")
                self.pos_lbl.setText("✓ Kaydedildi")
                self.hint_lbl.setText(
                    "Şimdi ana penceredeki “Tanıma testi” ile ne kadar iyi "
                    "tanındığını kontrol et.")
            self.close_btn.setText("Kapat")

    def done(self, r):
        self.stop()
        try:
            self.fp.enrollStatus.disconnect(self.on_status)
        except TypeError:
            pass
        super().done(r)


class VerifyDialog(QDialog):
    def __init__(self, fp, parent=None):
        super().__init__(parent)
        self.fp = fp
        self.active = False
        self.total = 0
        self.attempt = 0
        self.matches = 0

        self.setWindowTitle("Tanıma testi")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        info = QLabel(
            "Kayıtlı parmağınla art arda basarak tanıma oranını ölç. Her "
            "denemede parmağının konumunu biraz değiştir. Ayrıca birkaç kez "
            "<b>kayıtlı olmayan</b> bir parmakla dene: onlar hep reddedilmeli.")
        info.setWordWrap(True)
        lay.addWidget(info)

        row = QHBoxLayout()
        row.addWidget(QLabel("Deneme sayısı:"))
        self.count = QSpinBox()
        self.count.setRange(1, 50)
        self.count.setValue(10)
        row.addWidget(self.count)
        row.addStretch()
        self.start_btn = QPushButton("Başlat")
        self.start_btn.clicked.connect(self.start)
        row.addWidget(self.start_btn)
        lay.addLayout(row)

        self.prompt = QLabel(" ")
        f = QFont()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        self.prompt.setFont(f)
        self.prompt.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.prompt)

        self.list = QListWidget()
        lay.addWidget(self.list)
        self.summary = status_label("")
        lay.addWidget(self.summary)

        btns = QHBoxLayout()
        btns.addStretch()
        self.close_btn = QPushButton("Kapat")
        self.close_btn.clicked.connect(self.reject)
        btns.addWidget(self.close_btn)
        lay.addLayout(btns)
        fp.verifyStatus.connect(self.on_status)

    def start(self):
        self.total = self.count.value()
        self.attempt = 0
        self.matches = 0
        self.list.clear()
        self.summary.setText("")
        try:
            self.fp.claim()
        except FprintError as e:
            set_status(self.summary, e.friendly(), "err")
            return
        self.active = True
        self.start_btn.setEnabled(False)
        self.count.setEnabled(False)
        self.next_attempt()

    def next_attempt(self):
        if self.attempt >= self.total:
            self.finish()
            return
        self.attempt += 1
        self.prompt.setText(f"Deneme {self.attempt}/{self.total}: bas")
        try:
            self.fp.call("VerifyStart", "any")
        except FprintError as e:
            set_status(self.summary, e.friendly(), "err")
            self.finish()

    @pyqtSlot(str, bool)
    def on_status(self, result, done):
        if not self.active:
            return
        kind, text = VERIFY_MSGS.get(result, ("warn", result))
        if not done:
            self.prompt.setText(f"Deneme {self.attempt}/{self.total}: {text}")
            return
        try:
            self.fp.call("VerifyStop")
        except FprintError:
            pass
        if result in ("verify-match", "verify-no-match"):
            if result == "verify-match":
                self.matches += 1
            item = QListWidgetItem(
                f"{'✓' if result == 'verify-match' else '✗'}  "
                f"Deneme {self.attempt}: {text}")
            item.setForeground(Qt.darkGreen if result == "verify-match"
                               else Qt.red)
            self.list.addItem(item)
            self.list.scrollToBottom()
            QTimer.singleShot(700, self.next_attempt)
        else:
            set_status(self.summary, text, "err")
            self.finish()

    def finish(self):
        if self.active:
            self.active = False
            self.fp.release()
        self.start_btn.setEnabled(True)
        self.count.setEnabled(True)
        n = self.list.count()
        if not n:
            self.prompt.setText(" ")
            return
        self.prompt.setText(f"Sonuç: {self.matches} / {n} tanındı")
        rate = self.matches / n
        if rate >= 0.8:
            set_status(self.summary, "İyi. Kayıtlı parmakla yaptıysan parmak "
                       "iziyle girişi açabilirsin.", "ok")
        elif rate >= 0.5:
            set_status(self.summary, "Orta. Parmağı “Tekrar” ile yeniden "
                       "kaydet; basışlarda parmağın uç, orta, kenar ve yatık "
                       "hallerini, cihazı gerçekte nasıl tuttuğunu da katarak "
                       "çeşitlendir.", "warn")
        else:
            set_status(self.summary, "Düşük. Parmağı silip konumları daha "
                       "belirgin değiştirerek yeniden kaydet.", "err")

    def done(self, r):
        if self.active:
            try:
                self.fp.call("VerifyStop")
            except FprintError:
                pass
        self.active = False
        self.fp.release()
        try:
            self.fp.verifyStatus.disconnect(self.on_status)
        except TypeError:
            pass
        super().done(r)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.fp = Fprint()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(560)

        central = QWidget()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)

        # --- Cihaz durumu
        dev_box = QGroupBox("Okuyucu")
        dl = QHBoxLayout(dev_box)
        self.dev_lbl = QLabel("…")
        self.dev_lbl.setWordWrap(True)
        dl.addWidget(self.dev_lbl, 1)
        self.driver_btn = QPushButton("Sürücüyü kur")
        self.driver_btn.clicked.connect(self.install_driver)
        dl.addWidget(self.driver_btn)
        refresh = QPushButton(QIcon.fromTheme("view-refresh"), "Yenile")
        refresh.clicked.connect(self.refresh)
        dl.addWidget(refresh)
        lay.addWidget(dev_box)

        # --- Parmaklar
        self.fing_box = QGroupBox("Parmaklar")
        fb = QVBoxLayout(self.fing_box)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setColumnMinimumWidth(4, 0)
        fb.addLayout(grid)
        self.rows = {}
        for col, hand in enumerate(("left", "right")):
            head = QLabel(f"<b>{'Sol el' if hand == 'left' else 'Sağ el'}</b>")
            grid.addWidget(head, 0, col * 4, 1, 4)
            for r, (key, name) in enumerate(FINGERS[hand], start=1):
                name_lbl = QLabel(name)
                state = QLabel()
                add = QPushButton()
                add.clicked.connect(lambda _=False, k=key: self.enroll(k))
                rm = QPushButton(QIcon.fromTheme("edit-delete"), "Sil")
                rm.clicked.connect(lambda _=False, k=key: self.delete(k))
                grid.addWidget(name_lbl, r, col * 4)
                grid.addWidget(state, r, col * 4 + 1)
                grid.addWidget(add, r, col * 4 + 2)
                grid.addWidget(rm, r, col * 4 + 3)
                self.rows[key] = (state, add, rm)
        tip = QLabel(
            "<small>İpucu: basış sırasının önemi yok; önemli olan parmağın "
            "farklı bölgelerini (uç, orta, kenarlar, yatık) kapsamak. Aynı "
            "parmak ikinci bir yuvaya kaydedilemez: fprintd kayıtlı olduğunu "
            "fark edip reddeder.</small>")
        tip.setWordWrap(True)
        fb.addWidget(tip)
        lay.addWidget(self.fing_box)

        actions = QHBoxLayout()
        self.test_btn = QPushButton(QIcon.fromTheme("dialog-ok-apply"), "Tanıma testi")
        self.test_btn.clicked.connect(self.verify)
        actions.addWidget(self.test_btn)
        actions.addStretch()
        self.del_all_btn = QPushButton(QIcon.fromTheme("edit-clear-all"), "Tümünü sil")
        self.del_all_btn.clicked.connect(self.delete_all)
        actions.addWidget(self.del_all_btn)
        lay.addLayout(actions)

        # --- Giriş ayarları
        pam_box = QGroupBox("Giriş")
        pl = QVBoxLayout(pam_box)
        self.pam_cb = QCheckBox("Oturum açma, kilit ekranı ve sudo için parmak izi kullan")
        self.pam_cb.clicked.connect(self.toggle_pam)
        pl.addWidget(self.pam_cb)
        pl.addWidget(QLabel("<small>Şifren her zaman yedek olarak çalışmaya "
                            "devam eder. Açmadan önce tanıma testini yap.</small>"))
        lay.addWidget(pam_box)

        foot = QLabel(f"<small>{APP_NAME} {VERSION}</small>")
        foot.setAlignment(Qt.AlignRight)
        lay.addWidget(foot)

        QTimer.singleShot(0, self.refresh)

    # ---------------------------------------------------------------
    def refresh(self):
        enrolled = []
        have_dev = False
        try:
            path = self.fp.find_device()
            if path:
                have_dev = True
                name = self.fp.prop("name")
                self.dev_lbl.setText(f"✓ <b>{name}</b>")
                enrolled = self.fp.list_fingers()
            else:
                if eh576_present():
                    self.dev_lbl.setText(
                        "EgisTec EH576 sensörü bulundu ama sürücüsü kurulu "
                        "değil. <b>Sürücüyü kur</b> ile kurabilirsin.")
                else:
                    self.dev_lbl.setText("Parmak izi okuyucu bulunamadı.")
        except FprintError as e:
            self.dev_lbl.setText(e.friendly())

        self.driver_btn.setVisible(not have_dev and eh576_present()
                                   and driver_script() is not None)
        self.fing_box.setEnabled(have_dev)
        self.test_btn.setEnabled(have_dev and bool(enrolled))
        self.del_all_btn.setEnabled(have_dev and bool(enrolled))
        for key, (state, add, rm) in self.rows.items():
            on = key in enrolled
            state.setText("✓ Kayıtlı" if on else "—")
            state.setStyleSheet(f"color: {COLORS['ok']};" if on else "color: gray;")
            add.setText("Tekrar" if on else "Kaydet")
            add.setToolTip("Silip yeniden kaydet" if on else "Bu parmağı kaydet")
            rm.setEnabled(on)
        self.pam_cb.setChecked(pam_enabled())
        self.pam_cb.setEnabled(have_dev and (bool(enrolled) or pam_enabled()))

    def enroll(self, finger):
        if self.rows[finger][0].text().startswith("✓"):
            if QMessageBox.question(
                    self, APP_NAME,
                    f"{FINGER_LABEL[finger]} zaten kayıtlı. Silip yeniden "
                    "kaydedilsin mi?") != QMessageBox.Yes:
                return
            if not self._delete_one(finger):
                return
        EnrollDialog(self.fp, finger, self).exec_()
        self.refresh()

    def _delete_one(self, finger):
        try:
            self.fp.claim()
            try:
                self.fp.call("DeleteEnrolledFinger", finger)
            finally:
                self.fp.release()
            return True
        except FprintError as e:
            QMessageBox.warning(self, APP_NAME, e.friendly())
            return False

    def delete(self, finger):
        if QMessageBox.question(
                self, APP_NAME, f"{FINGER_LABEL[finger]} silinsin mi?") != QMessageBox.Yes:
            return
        self._delete_one(finger)
        self.refresh()

    def delete_all(self):
        if QMessageBox.question(
                self, APP_NAME, "Tüm kayıtlı parmak izleri silinsin mi?") != QMessageBox.Yes:
            return
        try:
            self.fp.claim()
            try:
                self.fp.call("DeleteEnrolledFingers2")
            finally:
                self.fp.release()
        except FprintError as e:
            QMessageBox.warning(self, APP_NAME, e.friendly())
        self.refresh()

    def verify(self):
        VerifyDialog(self.fp, self).exec_()

    def toggle_pam(self, checked):
        if checked and QMessageBox.question(
                self, APP_NAME,
                "Oturum açma, kilit ekranı ve sudo'da parmak izi istenecek; "
                "şifre yedek olarak çalışmaya devam edecek.\n\n"
                "Önce Tanıma testini KAYITLI OLMAYAN her parmağınla ayrı ayrı "
                "yaptın mı? Hiçbiri tanınmamalı. Tanınan olduysa açma: başka "
                "biri de girebilir.\n\nAçılsın mı?"
        ) != QMessageBox.Yes:
            self.pam_cb.setChecked(False)
            return
        # Ubuntu'nun varsayılanı tek deneme (max-tries=1): ilk basış tutmazsa
        # kilit ekranı şifreye geçer. Kendi profilimiz 3 deneme / 20 sn verir.
        prof = PAM_PROFILE_SRC if os.path.isfile(PAM_PROFILE_SRC) else None
        if checked and prof:
            script = ('install -m644 "$1" /usr/share/pam-configs/fprintd-parmakizi && '
                      'pam-auth-update --disable fprintd && '
                      'pam-auth-update --enable fprintd-parmakizi')
        elif checked:
            script = 'pam-auth-update --enable fprintd'
        else:
            script = ('pam-auth-update --disable fprintd; '
                      '[ ! -e /usr/share/pam-configs/fprintd-parmakizi ] || '
                      'pam-auth-update --disable fprintd-parmakizi')
        try:
            r = subprocess.run(
                ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive",
                 "sh", "-c", script, "sh", prof or ""],
                capture_output=True, text=True, timeout=120)
            if r.returncode not in (0,):
                if r.returncode not in (126, 127):  # 126: iptal edildi
                    QMessageBox.warning(self, APP_NAME,
                                        "pam-auth-update başarısız:\n" + r.stderr)
        except (OSError, subprocess.SubprocessError) as e:
            QMessageBox.warning(self, APP_NAME, str(e))
        self.refresh()

    def install_driver(self):
        script = driver_script()
        if not script:
            QMessageBox.warning(self, APP_NAME, "Sürücü kurulum betiği bulunamadı.")
            return
        if not run_in_terminal(["bash", f"'{script}'"]):
            QMessageBox.warning(self, APP_NAME,
                                f"Terminal bulunamadı. Elle çalıştır:\n{script}")
            return
        QMessageBox.information(
            self, APP_NAME,
            "Sürücü kurulumu bir terminal penceresinde başladı (sudo şifren "
            "istenecek). Eski parmak izi kayıtları silinir. Bitince burada "
            "“Yenile”ye bas ve parmağını yeniden kaydet.")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(app_icon())
    if not QDBusConnection.systemBus().isConnected():
        QMessageBox.critical(None, APP_NAME, "Sistem D-Bus'ına bağlanılamadı.")
        return 1
    w = MainWindow()
    w.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
