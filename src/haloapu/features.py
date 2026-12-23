"""Gaming, virtual machines, GPU memory and opt-in fixes. Nothing runs here."""

from pathlib import Path

from .actions import Run, WriteFile, invoking_user
from .packages import INSTALL, install

# Steam and Lutris are separate: Steam needs multilib / RPM Fusion / i386 first.
GAMING = ("gamemode", "mangohud", "gamescope")
STEAM = {"arch": "steam", "fedora": "steam", "debian": "steam-installer", "suse": "steam"}
CACHYOS = ("cachyos-gaming-meta", "cachyos-gaming-applications")
VIRT = {
    "arch": ("qemu-full", "virt-manager", "virt-viewer", "dnsmasq", "libguestfs"),
    "fedora": ("@virtualization",),
    "debian": ("qemu-system", "libvirt-daemon-system", "libvirt-clients", "virt-manager"),
    "suse": ("-t", "pattern", "kvm_server", "kvm_tools"),
}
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
    extra = ((STEAM[system.family],) if steam else ()) + (("lutris",) if lutris else ())
    if system.distro == "cachyos":
        return [install(system, CACHYOS + extra)]
    # Gamescope is missing from some Debian and Ubuntu releases (24.04 has none).
    packages = tuple(p for p in GAMING if system.family != "debian" or p != "gamescope")
    return [install(system, packages + extra)]


def virt(machine, system):
    user = invoking_user().pw_name
    steps = [install(system, VIRT[system.family])]
    if system.family != "fedora":  # Fedora's group enables its own sockets
        steps.append(Run(("systemctl", "enable", "--now", "libvirtd")))
    return steps + [Run(("usermod", "-aG", "libvirt", user))]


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
    if name in Z13_FIXES:
        if not is_z13(machine):
            raise RuntimeError(f"{name} is only for the ROG Flow Z13 (GZ302)")
        _, (path, body), reload = Z13_FIXES[name]
        # The first run only registers the reload for undo, to run after removal.
        return [Run(reload, undo=reload), WriteFile(path, "# Managed by halo-apu\n" + body),
                Run(reload)]
    if system.atomic or not system.family:
        raise RuntimeError(f"{name} needs an initramfs rebuild, which isn't supported here yet")
    _, option, value, path = FIXES[name]
    content = f"# Managed by halo-apu: {name}\noptions amdgpu {option}={value}\n"
    return [WriteFile(path, content), Run(INITRAMFS[system.family])]
