"""Every change is an action that can be printed first and journaled after."""

import json
import os
import pwd
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

SYSTEM_JOURNAL = Path("/var/lib/halo-apu/journal.json")


def invoking_user() -> pwd.struct_passwd:
    """The person running the tool, even under sudo."""
    if os.geteuid() != 0:
        return pwd.getpwuid(os.geteuid())
    name = os.environ.get("SUDO_USER")
    if not name or name == "root":
        raise RuntimeError("run this from your normal user account (with sudo if asked)")
    return pwd.getpwnam(name)


def journal_path() -> Path:
    if os.geteuid() == 0:
        return SYSTEM_JOURNAL
    return Path.home() / ".local/state/halo-apu/journal.json"


def _as(user: str | None, argv: tuple[str, ...]) -> list[str]:
    """Drop from root to `user`. A no-op when we are not root."""
    if not user or os.geteuid() != 0:
        return list(argv)
    uid = pwd.getpwnam(user).pw_uid
    return ["sudo", "-u", user, "-H", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}", *argv]


@dataclass(frozen=True)
class Run:
    argv: tuple[str, ...]
    as_user: bool = False  # run as the person, not root
    undo: tuple[str, ...] | None = None  # command that `halo-apu undo` runs

    def describe(self) -> str:
        return ("(as you) " if self.as_user else "") + shlex.join(self.argv)


@dataclass(frozen=True)
class AtUndo:
    """Does nothing now. Undo runs it after reversing the steps that follow."""
    argv: tuple[str, ...]
    as_user: bool = False

    def describe(self) -> str:
        return "on undo, finish with: " + " ".join(self.argv)


@dataclass(frozen=True)
class WriteFile:
    path: Path
    content: str | None  # None removes the file
    as_user: bool = False

    def describe(self) -> str:
        if self.content is None:
            return f"remove {self.path}"
        return f"write {self.path}:\n      " + self.content.strip().replace("\n", "\n      ")


@dataclass(frozen=True)
class SetAside:
    """Move a file or folder into the backup folder. Undo moves it back."""
    path: Path
    as_user: bool = False

    def describe(self) -> str:
        return f"set aside {self.path}"


def needs_root(plan: list) -> bool:
    return any(not action.as_user for action in plan)


# Files in a home directory are touched as that user, so a symlink there
# can't make root read or overwrite something else.
def _read(path: Path, user: str | None) -> str | None:
    if user and os.geteuid() == 0:
        if subprocess.run(_as(user, ("test", "-e", str(path)))).returncode:
            return None
        return subprocess.run(_as(user, ("cat", str(path))), check=True,
                              capture_output=True, text=True).stdout
    return path.read_text() if path.exists() else None


def _write(path: Path, content: str | None, user: str | None) -> None:
    """Write a file, or remove it when content is None."""
    if user and os.geteuid() == 0:
        if content is None:
            subprocess.run(_as(user, ("rm", "-f", str(path))), check=True)
        else:
            script = 'mkdir -p "$(dirname "$1")" && cat > "$1"'
            subprocess.run(_as(user, ("sh", "-c", script, "sh", str(path))),
                           input=content, text=True, check=True)
    elif content is None:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def _backup_path(folder: Path, path: Path) -> Path:
    base = target = folder / str(path).lstrip("/")
    n = 1
    while target.exists() or target.is_symlink():
        target = base.with_name(f"{base.name}.{n}")
        n += 1
    return target


def _move(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(source, target)


def _load(journal: Path) -> list[dict]:
    return json.loads(journal.read_text()) if journal.exists() else []


def _save(journal: Path, entries: list[dict]) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    tmp = journal.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=2))
    tmp.replace(journal)


def apply(plan: list, journal: Path | None = None, label: str = "") -> None:
    """Run the steps. `label` names them as one group for undo."""
    journal = journal or journal_path()
    group: list[dict] = []

    def record(entry):
        if entry in group:
            return
        start = [] if group else [{"mark": label}]
        _save(journal, _load(journal) + start + [entry])
        group.append(entry)

    for action in plan:
        user = invoking_user().pw_name if action.as_user else None
        # Journal before acting, so an interrupted run can still be undone.
        if isinstance(action, (Run, AtUndo)):
            command = action.argv if isinstance(action, AtUndo) else action.undo
            if command:
                record({"run": list(command), "user": user})
            if isinstance(action, Run):
                subprocess.run(_as(user, action.argv), check=True)
            continue
        if isinstance(action, SetAside):
            if not (action.path.exists() or action.path.is_symlink()):
                continue
            backup = _backup_path(journal.parent / "removed", action.path)
            record({"moved": str(action.path), "to": str(backup)})
            _move(action.path, backup)
            continue
        old = _read(action.path, user)
        if old == action.content:
            continue
        record({"path": str(action.path), "old": old, "user": user})
        _write(action.path, action.content, user)


def undo(journal: Path | None = None, everything: bool = False) -> list[str]:
    """Reverse the latest command, or all of them. Packages and containers stay."""
    journal = journal or journal_path()
    entries, done = _load(journal), []
    while entries:
        entry = entries.pop()
        if "mark" in entry:
            _save(journal, entries)
            if entry["mark"]:
                done.append(f"undid: halo-apu {entry['mark']}")
            if not everything:
                break
            continue
        if "run" in entry:
            # Best effort: the thing being stopped may already be gone.
            failed = subprocess.run(_as(entry["user"], tuple(entry["run"])), check=False).returncode
            done.append(" ".join(entry["run"]) + (" (failed)" if failed else ""))
        elif "moved" in entry:
            original, backup = Path(entry["moved"]), Path(entry["to"])
            if not (backup.exists() or backup.is_symlink()):
                done.append(f"{original} (no backup found)")
            elif original.exists() or original.is_symlink():
                done.append(f"{original} (exists again; the old one stays at {backup})")
            else:
                _move(backup, original)
                done.append(str(original))
        else:
            _write(Path(entry["path"]), entry["old"], entry.get("user"))
            done.append(entry["path"])
        _save(journal, entries)
    return done
