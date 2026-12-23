"""Check the GPU scheduler (MES) firmware. Read-only; debugfs needs root."""

import re
from pathlib import Path

BAD = {0x83: "known to cause GPU hangs and page faults under ROCm; update linux-firmware"}
MINIMUM = 0x7F  # needed for the kernel's long-running-compute workaround


def mes_version(root: Path = Path("/")) -> int | None:
    for info in sorted((root / "sys/kernel/debug/dri").glob("*/amdgpu_firmware_info")):
        try:
            text = info.read_text()
        except OSError:
            continue
        m = re.search(r"^MES feature version:.*firmware version:\s*0x([0-9a-fA-F]+)", text, re.M)
        if m:
            return int(m.group(1), 16)
    return None


def status(version: int | None) -> str:
    if version is None:
        return "not readable (run doctor with sudo on a Halo machine)"
    if version in BAD:
        return f"{version:#x}: WARNING, {BAD[version]}"
    if version < MINIMUM:
        return f"{version:#x}: WARNING, older than {MINIMUM:#x}; update linux-firmware"
    return f"{version:#x}: no known problem"
