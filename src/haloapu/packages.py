"""Package installs for each distribution family."""

import os
import shutil
import subprocess

from .actions import Run

INSTALL = {
    "arch": ("pacman", "-S", "--needed", "--noconfirm"),
    "fedora": ("dnf", "install", "-y"),
    "debian": ("apt-get", "install", "-y"),
    "suse": ("zypper", "--non-interactive", "install"),
}
OSTREE_INSTALL = ("rpm-ostree", "install", "--idempotent")
QUERY = {
    "arch": ("pacman", "-Si"),
    "fedora": ("dnf", "-q", "repoquery"),
    "debian": ("apt-cache", "show", "--no-all-versions"),
    "suse": ("zypper", "--non-interactive", "search", "--match-exact"),
}
# A normal user's PATH often lacks sbin, but the plan is made before sudo.
PATH = os.environ.get("PATH", "") + ":/usr/local/sbin:/usr/sbin:/sbin"


def which(command):
    return shutil.which(command, path=PATH)


def available(system, package) -> bool:
    """Whether the enabled repositories have a package. Unknown counts as yes."""
    query = QUERY[system.family]
    if system.atomic or not which(query[0]):
        return True
    try:
        result = subprocess.run((*query, package), capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return True
    # dnf succeeds with no output when nothing matches.
    return result.returncode == 0 and bool(result.stdout.strip())


def install(system, packages):
    """Steps to install packages."""
    if system.ostree:
        return [Run(OSTREE_INSTALL + tuple(packages))]
    if system.atomic:
        raise RuntimeError(f"can't install packages on {system.distro}: {', '.join(packages)}")
    # apt fails on stale lists. pacman must not refresh without a full upgrade.
    refresh = [Run(("apt-get", "update"))] if system.family == "debian" else []
    return refresh + [Run(INSTALL[system.family] + tuple(packages))]


def ensure(system, commands):
    """Install only the tools that are missing."""
    missing = [name for name in commands if not which(name)]
    if not missing:
        return []
    if system.ostree:
        layer = " ".join((*OSTREE_INSTALL, *missing))
        raise RuntimeError(f"run `sudo {layer}`, reboot, then try again")
    if system.atomic or not system.family:
        raise RuntimeError(f"install these first: {', '.join(missing)}")
    return install(system, missing)
