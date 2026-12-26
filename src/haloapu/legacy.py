"""Warn about harmful leftovers from the old Bash installer. Read-only.

cleanup.py removes them.
"""

from pathlib import Path

HOOK = "usr/lib/systemd/system-sleep/gz302-reset.sh"

# (file, text that identifies the problem, message). See docs/kernel-audit.md.
FILES = [
    # 6.8.1 fixed the hook, so match only the broken check.
    (HOOK, "mount | grep", "old suspend hook can unbind a mounted SD card or eMMC. Remove it."),
    ("etc/modprobe.d/amdgpu.conf", "ppfeaturemask", "old GPU options. Remove, then use `fix` if needed."),
    ("etc/modprobe.d/hid-asus.conf", "enable_touchpad", "touchpad forcing is obsolete. Remove it."),
    ("etc/modprobe.d/i2c-hid-acpi-gz302.conf", "quirks", "obsolete touchpad quirk. Remove it."),
    ("etc/modprobe.d/cs35l41.conf", "softdep", "obsolete audio quirk. Remove it."),
    ("etc/modprobe.d/mt7925.conf", "disable_aspm=1", "old WiFi workaround. Remove unless WiFi drops."),
    ("etc/systemd/system/ollama.service.d/strix-halo.conf", "OLLAMA_HOST=0.0.0.0",
     "Ollama is exposed to your network."),
    ("etc/profile.d/strix-halo-rocm.sh", "HSA_OVERRIDE", "old ROCm override. Remove it."),
]
CMDLINE = {
    "amdgpu.dcdebugmask=": "overrides modprobe.d settings",
    "amdgpu.cwsr_enable=": "overrides modprobe.d settings",
    "amdgpu.gttsize=": "old memory setting; use `memory` instead",
    "amd_pstate=guided": "set by the old installer; the kernel default is usually fine",
}


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def warnings(root: Path = Path("/")) -> list[str]:
    found = [f"/{path}: {message}" for path, marker, message in FILES if marker in _read(root / path)]
    for arg in _read(root / "proc/cmdline").split():
        for prefix, message in CMDLINE.items():
            if arg.startswith(prefix):
                found.append(f"kernel command line has {arg}: {message}.")
    return found
