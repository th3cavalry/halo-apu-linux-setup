"""Small system tray menu. Needs PyQt6: pip install 'halo-apu-linux-setup[tray]'."""

import subprocess
import sys

from . import actions, controls, hardware

LIMITS = (60, 80, 100)


def entries(machine):
    """(menu, label, plan factory). Only things that work without root."""
    items = [("Power", name.title(), lambda name=name: controls.power(machine, name))
             for name in controls.PROFILES]
    if controls.has_z13ctl(machine):
        items += [("Battery limit", f"{limit}%", lambda limit=limit: controls.battery(machine, limit))
                  for limit in LIMITS]
        items.append(("Lighting", "Off", lambda: controls.rgb(machine, off=True)))
    return items


def run() -> int:
    try:
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QStyle, QSystemTrayIcon
    except ImportError:
        print("error: the tray needs PyQt6 (install the [tray] extra)", file=sys.stderr)
        return 1
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("error: no system tray in this desktop session", file=sys.stderr)
        return 1
    icon = QIcon.fromTheme("cpu", app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
    tray, menu, menus = QSystemTrayIcon(icon, app), QMenu(), {}

    def do(factory):
        try:
            actions.apply(factory())
        except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as e:
            tray.showMessage("halo-apu", str(e))

    def report():
        result = subprocess.run([sys.executable, "-m", "haloapu", "doctor"],
                                capture_output=True, text=True)
        QMessageBox.information(None, "halo-apu doctor", result.stdout or result.stderr)

    for group, label, factory in entries(hardware.detect()):
        if group not in menus:
            menus[group] = menu.addMenu(group)
        menus[group].addAction(label).triggered.connect(lambda _=False, f=factory: do(f))
    menu.addAction("Doctor").triggered.connect(report)
    menu.addAction("Quit").triggered.connect(app.quit)
    tray.setContextMenu(menu)
    tray.setToolTip("halo-apu")
    tray.show()
    return app.exec()
