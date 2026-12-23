"""Package installs for each distribution family."""

import shutil

from .actions import Run

INSTALL = {
    "arch": ("pacman", "-S", "--needed", "--noconfirm"),
    "fedora": ("dnf", "install", "-y"),
    "debian": ("apt-get", "install", "-y"),
    "suse": ("zypper", "--non-interactive", "install"),
}


def install(system, packages):
    return Run(INSTALL[system.family] + tuple(packages))


def ensure(system, commands):
    """Install only the tools that are missing. Image-based systems can't."""
    missing = [name for name in commands if not shutil.which(name)]
    if not missing:
        return []
    if system.atomic or not system.family:
        raise RuntimeError(f"install these first: {', '.join(missing)}")
    return [install(system, missing)]
