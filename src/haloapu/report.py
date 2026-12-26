"""`halo-apu doctor`: what the machine has and what looks wrong. Read-only."""

import os
import re
import subprocess
from pathlib import Path

from . import __version__, cleanup, controls, features, firmware, legacy
from . import system as osinfo
from .packages import which

GIB = 1 << 30
MIN_PODMAN = (4, 4)  # first with Quadlet


def _number(path: Path) -> int | None:
    try:
        return int(path.read_text().strip(), 0)
    except (OSError, ValueError):
        return None


def gpu_memory(root: Path = Path("/")) -> str:
    """BIOS-reserved memory, the shared (GTT) size and the TTM limit."""
    parts = []
    for device in sorted((root / "sys/class/drm").glob("card[0-9]*/device")):
        vram, gtt = (_number(device / f"mem_info_{kind}_total") for kind in ("vram", "gtt"))
        if vram is not None and gtt is not None:
            parts.append(f"{vram / GIB:.1f} GiB reserved in BIOS, {gtt / GIB:.0f} GiB shared")
    limit = _number(root / "sys/module/ttm/parameters/pages_limit")
    if limit:
        parts.append(f"limit {limit * 4096 / GIB:.0f} GiB")
    return ", ".join(parts) or "not readable"


def access(path: Path) -> str:
    if not path.exists():
        return "missing"
    return "ok" if os.access(path, os.R_OK | os.W_OK) else "WARNING, you have no access to it"


def options(root: Path = Path("/")) -> str:
    folder = root / "sys/module/amdgpu/parameters"
    found = []
    for name in ("cwsr_enable", "dcdebugmask"):
        value = _number(folder / name)
        if value is not None:
            found.append(f"{name}={value:#x}")
    return ", ".join(found) or "amdgpu not loaded"


def podman() -> str:
    if not which("podman"):
        return "not installed (`ai` installs it)"
    result = subprocess.run(("podman", "--version"), capture_output=True, text=True)
    m = re.search(r"(\d+)\.(\d+)[.\d]*", result.stdout)
    if not m:
        return "version unknown"
    old = (int(m[1]), int(m[2])) < MIN_PODMAN
    return m[0] + (": WARNING, `ai` services need 4.4 or newer" if old else "")


def doctor(machine, system) -> int:
    ok, why = osinfo.kernel_status(system)
    rows = [
        ("halo-apu", __version__),
        ("CPU", machine.cpu),
        ("Platform", f"{machine.generation or 'not a known Halo APU'} ({machine.gfx or '-'})"),
        ("Device", f"{machine.vendor} {machine.product}"),
        ("Memory", f"{machine.ram_gib} GiB visible to the OS"),
        ("GPU memory", gpu_memory()),
        ("Distro", f"{system.distro} (family: {system.family or 'unsupported'}, "
                   f"image-based: {'yes' if system.atomic else 'no'})"),
        ("Kernel", f"{system.kernel}: {'OK' if ok else 'WARNING'}, {why}"),
        ("amdgpu", options()),
        ("MES fw", firmware.status(firmware.mes_version())),
        ("/dev/kfd", access(Path("/dev/kfd"))),
        ("NPU", access(Path("/dev/accel/accel0"))),
        ("Podman", podman()),
        ("Distrobox", "installed" if which("distrobox") else "not installed"),
    ]
    if features.is_z13(machine):
        rows.append(("z13ctl", "installed" if controls.has_z13ctl(machine) else "not installed"))
    rows += [("WARNING", warning) for warning in legacy.warnings()]
    leftovers = _leftovers()
    if leftovers:
        rows.append(("WARNING", leftovers))
    if cleanup.hidden():
        rows.append(("Note", "run with sudo to also check firmware and old sudo rules"))
    for name, value in rows:
        print(f"{name:<11}{value}")
    return 0 if ok and machine.generation and system.family else 1


def _leftovers() -> str:
    found = cleanup.find()
    if not found:
        return ""
    text = f"{len(found)} leftovers from the old installer; see `halo-apu cleanup`."
    if any("sudoers.d" in str(path) for path in found):
        text += " They include passwordless sudo rules."
    return text
