"""Power, battery and lighting. z13ctl on the ROG Flow Z13, system tools elsewhere."""

import shutil
from pathlib import Path

from .actions import Run, WriteFile
from .features import is_z13

PROFILES = {"quiet": "power-saver", "balanced": "balanced", "performance": "performance"}
TDP_RANGE = (10, 90)
PPD_SERVICE = Path("/usr/share/dbus-1/system-services/net.hadess.PowerProfiles.service")
PPD_SET = ("busctl", "--system", "set-property", "net.hadess.PowerProfiles",
           "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles", "ActiveProfile", "s")
BATTERY_CONF = Path("/etc/tmpfiles.d/halo-apu-battery.conf")
Z13CTL_HELP = (
    "z13ctl is not installed. Arch: AUR package z13ctl-bin. Others: a .deb, .rpm or "
    "tarball from https://github.com/dahui/z13ctl/releases. Then run: sudo z13ctl setup"
)


def has_z13ctl(machine) -> bool:
    return is_z13(machine) and shutil.which("z13ctl") is not None


def _z13ctl(machine, *args):
    if not is_z13(machine):
        raise RuntimeError("this control is only for the ROG Flow Z13 (GZ302)")
    if not shutil.which("z13ctl"):
        raise RuntimeError(Z13CTL_HELP)
    return Run(("z13ctl", *args), as_user=True)


def power(machine, profile=None, tdp=None):
    if profile is None and tdp is None:
        raise ValueError("give a profile, --tdp, or both")
    steps = []
    if profile:
        if has_z13ctl(machine):
            steps.append(_z13ctl(machine, "profile", "--set", profile))
        elif not shutil.which("powerprofilesctl") and PPD_SERVICE.exists():
            # Fedora's tuned-ppd offers the same D-Bus API without the command.
            steps.append(Run(PPD_SET + (PROFILES[profile],), as_user=True))
        elif shutil.which("powerprofilesctl"):
            steps.append(Run(("powerprofilesctl", "set", PROFILES[profile]), as_user=True))
        else:
            raise RuntimeError("needs power-profiles-daemon or tuned-ppd (or z13ctl on a Z13)")
    if tdp is not None:
        low, high = TDP_RANGE
        if not low <= tdp <= high:
            raise ValueError(f"--tdp must be between {low} and {high} watts")
        steps.append(_z13ctl(machine, "tdp", "--set", str(tdp)))
    return steps


def battery(machine, limit, root: Path = Path("/")):
    if not 40 <= limit <= 100:
        raise ValueError("the charge limit must be between 40 and 100")
    if has_z13ctl(machine):
        return [_z13ctl(machine, "batterylimit", "--set", str(limit))]
    files = sorted((root / "sys/class/power_supply").glob("BAT*/charge_control_end_threshold"))
    if not files:
        raise RuntimeError("this machine does not expose a battery charge limit")
    path = "/" + str(files[0].relative_to(root))
    content = f"# Managed by halo-apu\nw {path} - - - - {limit}\n"
    return [WriteFile(BATTERY_CONF, content), Run(("systemd-tmpfiles", "--create", str(BATTERY_CONF)))]


def rgb(machine, color=None, brightness=None, off=False):
    if off:
        return [_z13ctl(machine, "off")]
    if not color:
        raise ValueError("give --color or --off")
    args = ["apply", "--color", color]
    if brightness:
        args += ["--brightness", brightness]
    return [_z13ctl(machine, *args)]
