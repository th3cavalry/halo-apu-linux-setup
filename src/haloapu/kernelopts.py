"""Set kernel module options, the way each kind of system needs it."""

import subprocess

from .actions import AtUndo, Run, WriteFile
from .packages import which

# First match wins. Several can be installed; the more specific ones come first.
REBUILD = (
    ("limine-mkinitcpio",),  # CachyOS and others with Limine
    ("reinstall-kernels",),  # EndeavourOS with systemd-boot
    ("dracut-rebuild",),  # EndeavourOS with GRUB
    ("mkinitcpio", "-P"),
    ("update-initramfs", "-u", "-k", "all"),
    ("dracut", "--force", "--regenerate-all"),
)


def rebuild_command(system):
    if system.atomic or not system.family:
        raise RuntimeError(f"changing kernel options is not supported on {system.distro}")
    for command in REBUILD:
        # On Arch, plain dracut's file names don't match what boot loaders expect.
        if command[0] == "dracut" and system.family == "arch":
            break
        if which(command[0]):
            return command
    raise RuntimeError("found no known tool to rebuild the initramfs")


def _pending_kargs():
    result = subprocess.run(("rpm-ostree", "kargs"), capture_output=True, text=True, check=True)
    return result.stdout.split()


def set_option(system, module, option, value, path, note="Managed by halo-apu"):
    """Steps that set one option. An empty list means it is already set."""
    if system.ostree:
        key, wanted = f"{module}.{option}=", f"{module}.{option}={value}"
        current = [arg for arg in _pending_kargs() if arg.startswith(key)]
        if current == [wanted]:
            return []
        old = [arg for arg in current if arg != wanted]
        do = [f"--delete-if-present={arg}" for arg in old] + [f"--append-if-missing={wanted}"]
        back = [f"--append-if-missing={arg}" for arg in old]
        if wanted not in current:
            back.insert(0, f"--delete-if-present={wanted}")
        return [Run(("rpm-ostree", "kargs", *do), undo=("rpm-ostree", "kargs", *back))]
    rebuild = rebuild_command(system)
    return [AtUndo(rebuild), WriteFile(path, f"# {note}\noptions {module} {option}={value}\n"),
            Run(rebuild)]
