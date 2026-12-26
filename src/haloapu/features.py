"""Gaming, virtual machines, GPU memory and opt-in fixes. Nothing runs here."""

from pathlib import Path

from .actions import AtUndo, Run, WriteFile, invoking_user
from .kernelopts import set_option
from .packages import available, install

# Not every release has all of these, so the plan checks first.
GAMING = ("gamemode", "mangohud", "gamescope")
STEAM = {"arch": "steam", "fedora": "steam", "debian": "steam-installer", "suse": "steam"}
STEAM_HINT = {
    "arch": "Enable multilib in /etc/pacman.conf, then upgrade.",
    "fedora": "Enable RPM Fusion nonfree.",
    "debian": "Enable contrib, non-free and i386 (Ubuntu: multiverse), then run apt update.",
    "suse": "Enable the non-OSS repository.",
}
CACHYOS = ("cachyos-gaming-meta", "cachyos-gaming-applications")
VIRT = {
    "arch": ("qemu-full", "virt-manager", "virt-viewer", "dnsmasq", "libguestfs"),
    "fedora": ("@virtualization",),
    "debian": ("qemu-system", "libvirt-daemon-system", "libvirt-clients", "virt-manager"),
    "suse": ("-t", "pattern", "kvm_server", "kvm_tools"),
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
# The detachable keyboard of the ROG Flow Z13 (GZ302) is USB 0b05:1a30.
COPILOT = (Path("/etc/udev/hwdb.d/90-halo-apu-copilot.hwdb"),
           "evdev:input:b0003v0B05p1A30*\n KEYBOARD_KEY_70072=insert\n")
WAKE = (Path("/etc/udev/rules.d/90-halo-apu-keyboard-wake.rules"),
        'ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="0b05", '
        'ATTR{idProduct}=="1a30", ATTR{power/wakeup}="disabled"\n')
HWDB = ("sh", "-c", "systemd-hwdb update && udevadm trigger --subsystem-match=input")
UDEV = ("sh", "-c", "udevadm control --reload && udevadm trigger --action=add --subsystem-match=usb")
Z13_FIXES = {
    "copilot-key": ("make the Copilot key act as Insert (Z13)", COPILOT, HWDB),
    "keyboard-wake": ("keyboard cover wakes the machine from suspend (Z13)", WAKE, UDEV),
}
SYMPTOMS = (
    {name: entry[0] for name, entry in FIXES.items()}
    | {"wifi-drops": "MT7925 WiFi disconnects (disables ASPM and power saving)"}
    | {name: entry[0] for name, entry in Z13_FIXES.items()}
)


def is_z13(machine) -> bool:
    return "GZ302" in machine.product


def gaming(machine, system, steam=False, lutris=False):
    """Returns (steps, packages that this distro release doesn't have)."""
    if system.distro == "bazzite":
        raise RuntimeError("Bazzite already includes these")
    wanted = CACHYOS if system.distro == "cachyos" else GAMING
    if lutris:
        wanted += ("lutris",)
    missing = [name for name in wanted if not available(system, name)]
    chosen = [name for name in wanted if name not in missing]
    if steam:
        package = STEAM[system.family]
        if not available(system, package):
            raise RuntimeError(f"Steam is not in your enabled repositories. {STEAM_HINT[system.family]}")
        chosen.append(package)
    if not chosen:
        raise RuntimeError("your repositories have none of: " + ", ".join(missing))
    return install(system, chosen), missing


def virt(machine, system):
    if system.distro == "bazzite":
        raise RuntimeError("on Bazzite, use: ujust setup-virtualization")
    if system.atomic:
        raise RuntimeError("not supported on image-based systems; use virt-manager from Flathub")
    steps = install(system, VIRT[system.family])
    if system.family in ("arch", "debian"):
        steps.append(Run(("systemctl", "enable", "--now", "libvirtd")))
    elif system.family == "suse":  # newer releases split libvirtd into sockets
        steps.append(Run(("sh", "-c", "systemctl enable --now libvirtd || systemctl enable --now "
                          "virtqemud.socket virtnetworkd.socket virtstoraged.socket")))
    return steps + [Run(("usermod", "-aG", "libvirt", invoking_user().pw_name))]


def memory(machine, system, gpu_gib):
    """Raise the GPU shared-memory (TTM) limit. Pages are 4 KiB."""
    limit = machine.ram_gib - MIN_OS_GIB
    if not 1 <= gpu_gib <= limit:
        raise ValueError(f"--gpu-gib must be between 1 and {limit} on this machine")
    return set_option(system, "ttm", "pages_limit", gpu_gib * 262144, TTM_CONF)


def fix(machine, system, name):
    if name == "wifi-drops":
        return [WriteFile(path, "# Managed by halo-apu\n" + body) for path, body in WIFI_FILES]
    if name in Z13_FIXES:
        if not is_z13(machine):
            raise RuntimeError(f"{name} is only for the ROG Flow Z13 (GZ302)")
        _, (path, body), reload = Z13_FIXES[name]
        return [AtUndo(reload), WriteFile(path, "# Managed by halo-apu\n" + body),
                Run(reload)]
    _, option, value, path = FIXES[name]
    return set_option(system, "amdgpu", option, value, path, f"Managed by halo-apu: {name}")
