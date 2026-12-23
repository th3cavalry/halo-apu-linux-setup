"""Each feature turns (machine, system) into a list of actions. Nothing runs here."""

from pathlib import Path

from .actions import Run, WriteFile

INSTALL = {
    "arch": ("pacman", "-S", "--needed", "--noconfirm"),
    "fedora": ("dnf", "install", "-y"),
    "debian": ("apt-get", "install", "-y"),
    "suse": ("zypper", "--non-interactive", "install"),
}
# Steam is separate: it needs multilib / RPM Fusion / i386 enabled first.
GAMING = ("gamemode", "mangohud", "gamescope")
STEAM = {"arch": "steam", "fedora": "steam", "debian": "steam-installer", "suse": "steam"}
CONTAINERS = ("podman", "distrobox")
TOOLBOX_IMAGE = "docker.io/kyuz0/amd-strix-halo-toolboxes:rocm-10.0"
INITRAMFS = {
    "arch": ("mkinitcpio", "-P"),
    "fedora": ("dracut", "--force", "--regenerate-all"),
    "debian": ("update-initramfs", "-u", "-k", "all"),
    "suse": ("dracut", "--force", "--regenerate-all"),
}
TTM_CONF = Path("/etc/modprobe.d/halo-apu-ttm.conf")
MIN_OS_GIB = 8

# Opt-in only, for people who have the symptom. Never applied by default.
# name: (symptom, amdgpu module option, value, file)
# Both display fixes share a file, so choosing one replaces the other.
FIXES = {
    "compute-hang": ("GPU hangs during ROCm compute", "cwsr_enable", "0",
                     Path("/etc/modprobe.d/halo-apu-compute.conf")),
    "display-artifacts": ("artifacts on the built-in panel (disables PSR-SU, Panel Replay)",
                          "dcdebugmask", "0x600", Path("/etc/modprobe.d/halo-apu-display.conf")),
    "display-freeze": ("display freezes or black screen (disables all PSR, Panel Replay)",
                       "dcdebugmask", "0x410", Path("/etc/modprobe.d/halo-apu-display.conf")),
}
# WiFi needs no initramfs rebuild: the driver loads from the root filesystem.
WIFI_FILES = (
    (Path("/etc/modprobe.d/halo-apu-wifi.conf"), "options mt7925e disable_aspm=1\n"),
    (Path("/etc/NetworkManager/conf.d/halo-apu-wifi.conf"), "[connection]\nwifi.powersave = 2\n"),
)
SYMPTOMS = {name: entry[0] for name, entry in FIXES.items()} | {
    "wifi-drops": "MT7925 WiFi disconnects (disables ASPM and power saving)",
}


def _install(system, packages):
    return Run(INSTALL[system.family] + tuple(packages))


def gaming(machine, system, steam=False):
    packages = GAMING + ((STEAM[system.family],) if steam else ())
    return [_install(system, packages)]


def ai(machine, system):
    return [
        _install(system, CONTAINERS),
        Run(("distrobox", "create", "--yes", "--name", "halo-ai", "--image", TOOLBOX_IMAGE), as_user=True),
    ]


def memory(machine, system, gpu_gib):
    """Raise the GPU shared-memory (TTM) limit. Pages are 4 KiB."""
    limit = machine.ram_gib - MIN_OS_GIB
    if not 1 <= gpu_gib <= limit:
        raise ValueError(f"--gpu-gib must be between 1 and {limit} on this machine")
    content = f"# Managed by halo-apu\noptions ttm pages_limit={gpu_gib * 262144}\n"
    return [WriteFile(TTM_CONF, content), Run(INITRAMFS[system.family])]


def fix(machine, system, name):
    if name == "wifi-drops":
        return [WriteFile(path, "# Managed by halo-apu\n" + body) for path, body in WIFI_FILES]
    _, option, value, path = FIXES[name]
    content = f"# Managed by halo-apu: {name}\noptions amdgpu {option}={value}\n"
    return [WriteFile(path, content), Run(INITRAMFS[system.family])]
