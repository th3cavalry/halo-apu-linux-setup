"""Set aside what the old Bash installer left behind. Undo puts it back."""

import os
import re
from pathlib import Path

from .actions import AtUndo, Run, SetAside, WriteFile, invoking_user
from .kernelopts import rebuild_command

UNITS = Path("etc/systemd/system")
MODPROBE = Path("etc/modprobe.d")

# Names only the old installer used.
OWN = (
    *(f"etc/sudoers.d/strix-halo{suffix}" for suffix in ("", "-pwrcfg", "-rgb", "-command-center")),
    *(f"etc/modprobe.d/{name}.conf" for name in (
        "i2c-hid-acpi-gz302", "gz302", "gz302-wifi", "gz302-suspend", "gz302-rdna",
        "gz302-input", "gz302-gpu", "gz302-audio")),
    *(f"etc/udev/rules.d/99-gz302-{name}.rules" for name in ("rgb", "keyboard", "lightbar")),
    "etc/udev/hwdb.d/90-gz302-remap.hwdb",
    *(f"etc/systemd/system/{name}.service" for name in (
        "gz302-rgb-restore", "gz302-kbd-backlight-save", "gz302-kbd-backlight-restore",
        "gz302-lightbar-reset")),
    "etc/systemd/system/asusd.service.d/gz302-lightbar.conf",
    "etc/systemd/system/ollama.service.d/strix-halo.conf",
    "etc/profile.d/strix-halo-rocm.sh",
    *(f"usr/lib/systemd/system-sleep/{name}" for name in ("gz302-reset.sh", "gz302-kbd-backlight")),
    *(f"usr/local/bin/{name}" for name in (
        "gz302-rgb", "gz302-rgb-bin", "gz302-rgb-wrapper", "gz302-rgb-window", "gz302-rgb-restore",
        "gz302-folio-resume.sh", "strix-halo-setup", "strix-halo-control",
        "strix-halo-control-center")),
    "usr/local/share/strix-halo", "usr/local/share/gz302",
    *(f"etc/xdg/autostart/strix-halo-{name}.desktop" for name in ("control-center", "tray")),
    *(f"usr/share/applications/strix-halo-{name}.desktop" for name in ("control-center", "tray")),
    *(f"usr/share/icons/hicolor/scalable/apps/strix-halo-{name}.svg"
      for name in ("control-center", "power-manager")),
    "etc/strix-halo", "etc/strix-halo-tdp", "etc/strix-halo-refresh", "etc/strix-halo-rgb",
    "var/lib/gz302",
)
# Names other software or the user could have used, so the content must match too.
INSTALLER = r"GZ302|z13ctl|pwrcfg"
SHARED = {
    "etc/modprobe.d/amdgpu.conf": r"for Radeon 8060S \(RDNA 3\.5|ROCm-compatible for AI/ML workloads",
    "etc/modprobe.d/hid-asus.conf": INSTALLER,
    "etc/modprobe.d/mt7925.conf": INSTALLER,
    "etc/modprobe.d/cs35l41.conf": INSTALLER,
    "etc/NetworkManager/conf.d/wifi-powersave.conf": r"Disable WiFi power saving for stability",
    "etc/sudoers.d/pwrcfg": INSTALLER,
    **{f"usr/local/bin/{name}": INSTALLER for name in (
        "pwrcfg", "pwrcfg-monitor", "pwrcfg-restore", "rrcfg", "set-battery-limit.sh")},
    **{f"etc/systemd/system/{name}.service": INSTALLER for name in (
        "pwrcfg-auto", "pwrcfg-monitor", "pwrcfg-resume", "battery-charge-limit",
        "reload-hid_asus", "reload-hid_asus-resume")},
}
USER = (
    ".config/autostart/strix-halo-control-center.desktop",
    ".config/autostart/strix-halo-tray.desktop",
    ".local/share/applications/strix-halo-tray.desktop",
)
AFTER = (
    "The old files are in /var/lib/halo-apu/removed. `sudo halo-apu undo` puts them back.",
    "z13ctl was kept. If the old installer set a battery limit, set it again with `halo-apu battery`.",
    "Kernel command-line options are not touched: `halo-apu doctor` lists any to remove by hand.",
)


def _matches(path: Path, pattern: str) -> bool:
    try:
        return bool(re.search(pattern, path.read_text(errors="replace"), re.I))
    except OSError:
        return False


def hidden(root: Path = Path("/")) -> bool:
    """Whether sudo rules can't be listed without root."""
    folder = root / "etc/sudoers.d"
    return folder.is_dir() and not os.access(folder, os.R_OK | os.X_OK)


def _exists(path: Path) -> bool:
    return os.path.lexists(path)  # False, not an error, inside unreadable folders


def find(root: Path = Path("/")) -> list[Path]:
    """Leftover paths, relative to root."""
    found = [name for name in OWN if _exists(root / name)]
    found += [name for name, pattern in SHARED.items() if _matches(root / name, pattern)]
    return [Path(name) for name in found]


def plan(system, root: Path = Path("/")):
    if hidden(root):
        raise RuntimeError("run this with sudo: the old sudo rules are only visible to root")
    found = find(root)
    home = Path(invoking_user().pw_dir)
    mine = [WriteFile(home / name, None, as_user=True) for name in USER if (home / name).exists()]
    if not found:
        return mine
    has_units = any(path.is_relative_to(UNITS) for path in found)
    steps = []
    if has_units:
        for path in found:
            if path.parent == UNITS:
                steps.append(Run(("systemctl", "disable", "--now", path.name),
                                 undo=("systemctl", "enable", "--now", path.name)))
        steps.append(AtUndo(("systemctl", "daemon-reload")))
    rebuild = None
    if any(path.parent == MODPROBE for path in found) and not system.atomic and system.family:
        rebuild = rebuild_command(system)
        steps.append(AtUndo(rebuild))
    steps += [SetAside(root / path) for path in found]
    if has_units:
        steps.append(Run(("systemctl", "daemon-reload")))
        if any("ollama" in str(path) for path in found):
            steps.append(Run(("systemctl", "try-restart", "ollama.service")))
    if any("udev" in path.parts for path in found):
        steps.append(Run(("sh", "-c", "systemd-hwdb update && udevadm control --reload")))
    if rebuild:
        steps.append(Run(rebuild))
    return steps + mine
