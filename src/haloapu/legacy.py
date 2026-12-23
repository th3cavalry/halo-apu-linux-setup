"""Warn about leftovers from the old Bash installer. Read-only."""

from pathlib import Path

HOOK = "usr/lib/systemd/system-sleep/gz302-reset.sh"


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def warnings(root: Path = Path("/")) -> list[str]:
    found = []
    # 6.8.1 fixed the hook, so match only the broken check.
    if "mount | grep" in _read(root / HOOK):
        found.append(f"/{HOOK}: old suspend hook can unbind a mounted SD card or eMMC. Remove it.")
    if (root / "etc/modprobe.d/amdgpu.conf").exists():
        found.append("/etc/modprobe.d/amdgpu.conf exists (the old installer wrote one). Review it.")
    if "OLLAMA_HOST=0.0.0.0" in _read(root / "etc/systemd/system/ollama.service.d/strix-halo.conf"):
        found.append("old Ollama override may expose Ollama to your network (OLLAMA_HOST=0.0.0.0).")
    if (root / "etc/profile.d/strix-halo-rocm.sh").exists():
        found.append("/etc/profile.d/strix-halo-rocm.sh: old ROCm variables. Remove it.")
    try:
        cmdline = (root / "proc/cmdline").read_text().split()
    except OSError:
        cmdline = []
    for arg in cmdline:
        if arg.startswith(("amdgpu.dcdebugmask=", "amdgpu.cwsr_enable=")):
            found.append(f"kernel command line has {arg}, which overrides modprobe.d settings.")
    return found
