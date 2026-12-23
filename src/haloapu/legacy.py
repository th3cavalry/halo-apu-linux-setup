"""Warn about leftovers from the old Bash installer. Read-only."""

from pathlib import Path

HOOK = "usr/lib/systemd/system-sleep/gz302-reset.sh"


def warnings(root: Path = Path("/")) -> list[str]:
    found = []
    if (root / HOOK).exists():
        found.append(f"/{HOOK}: old suspend hook can unbind a mounted SD card or eMMC. Remove it.")
    if (root / "etc/modprobe.d/amdgpu.conf").exists():
        found.append("/etc/modprobe.d/amdgpu.conf exists (the old installer wrote one). Review it.")
    if (root / "etc/systemd/system/ollama.service.d/strix-halo.conf").exists():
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
