"""Read-only hardware detection. `root` lets tests supply a fake filesystem."""

import re
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


@dataclass(frozen=True)
class Machine:
    cpu: str
    vendor: str
    product: str
    generation: str | None  # None means not a known Halo APU
    gfx: str | None
    ram_gib: int


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def generations() -> list[dict]:
    text = resources.files("haloapu").joinpath("data/platforms.toml").read_text()
    return tomllib.loads(text)["generation"]


def detect(root: Path = Path("/")) -> Machine:
    cpuinfo = _read(root / "proc/cpuinfo")
    m = re.search(r"^model name\s*:\s*(.+)$", cpuinfo, re.M)
    cpu = m.group(1) if m else "unknown"
    mem = re.search(r"^MemTotal:\s*(\d+) kB", _read(root / "proc/meminfo"), re.M)
    gen = next((g for g in generations() if re.search(g["cpu_pattern"], cpu, re.I)), None)
    dmi = root / "sys/class/dmi/id"
    return Machine(
        cpu=cpu,
        vendor=_read(dmi / "sys_vendor") or "unknown",
        product=_read(dmi / "product_name") or "unknown",
        generation=gen["name"] if gen else None,
        gfx=gen["gfx"] if gen else None,
        ram_gib=round(int(mem.group(1)) / 1048576) if mem else 0,
    )
