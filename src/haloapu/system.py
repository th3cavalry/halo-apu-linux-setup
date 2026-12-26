"""Distribution family and kernel checks."""

import platform
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

FAMILIES = {
    "arch": "arch", "cachyos": "arch", "endeavouros": "arch", "manjaro": "arch",
    "fedora": "fedora", "nobara": "fedora", "bazzite": "fedora",
    "debian": "debian", "ubuntu": "debian", "linuxmint": "debian", "pop": "debian",
    "opensuse": "suse", "opensuse-tumbleweed": "suse", "opensuse-leap": "suse",
}


# Read-only systems that are not ostree. ostree ones are found by /run/ostree-booted.
IMAGE_BASED = {"steamos", "opensuse-microos", "opensuse-aeon", "opensuse-kalpa",
               "opensuse-leap-micro"}


@dataclass(frozen=True)
class System:
    distro: str
    family: str | None
    kernel: str
    atomic: bool  # image-based system: no direct package installs
    ostree: bool = False  # atomic, managed with rpm-ostree


def detect(root: Path = Path("/"), kernel: str | None = None) -> System:
    info = {}
    try:
        for line in (root / "etc/os-release").read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep:
                info[key] = " ".join(shlex.split(value))
    except OSError:
        pass
    ids = [info.get("ID", "unknown"), *info.get("ID_LIKE", "").split()]
    ostree = (root / "run/ostree-booted").exists()
    return System(
        distro=ids[0],
        family=next((FAMILIES[i] for i in ids if i in FAMILIES), None),
        kernel=kernel or platform.release(),
        atomic=ostree or ids[0] in IMAGE_BASED,
        ostree=ostree,
    )


def kernel_status(system: System) -> tuple[bool, str]:
    """Minimums from AMD's Strix Halo ROCm guide (KFD fixes for gfx1151)."""
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?(?:-(\d+))?", system.kernel)
    if not m:
        return False, "could not parse kernel version"
    major, minor, patch, abi = (int(x or 0) for x in m.groups())
    if (major, minor, patch) >= (6, 18, 4):
        return True, "meets 6.18.4+"
    # Mint and other derivatives use Ubuntu's kernels, which are always X.Y.0-ABI.
    if system.family == "debian" and system.distro != "debian" and patch == 0:
        if (major, minor) == (6, 17) and abi >= 19:
            return True, "Ubuntu HWE kernel with backports"
        if (major, minor) == (6, 14) and system.kernel.endswith("-oem") and abi >= 1018:
            return True, "Ubuntu OEM kernel with backports"
    return False, "older than AMD's minimum for ROCm (6.18.4, or an Ubuntu backport)"
