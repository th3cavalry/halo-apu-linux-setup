"""Every change is an action that can be printed first and journaled after."""

import json
import os
import pwd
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
        return ("(as you) " if self.as_user else "") + " ".join(self.argv)


@dataclass(frozen=True)
class WriteFile:
    path: Path
    content: str
    as_user: bool = False

    def describe(self) -> str:
        return f"write {self.path}:\n      " + self.content.strip().replace("\n", "\n      ")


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


def _load(journal: Path) -> list[dict]:
    return json.loads(journal.read_text()) if journal.exists() else []


def _save(journal: Path, entries: list[dict]) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    tmp = journal.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=2))
    tmp.replace(journal)


def apply(plan: list, journal: Path | None = None) -> None:
    journal = journal or journal_path()
    for action in plan:
        user = invoking_user().pw_name if action.as_user else None
        # Journal before acting, so an interrupted run can still be undone.
        if isinstance(action, Run):
            if action.undo:
                entry = {"run": list(action.undo), "user": user}
                entries = _load(journal)
                if entry not in entries:
                    _save(journal, entries + [entry])
            subprocess.run(_as(user, action.argv), check=True)
            continue
        old = _read(action.path, user)
        if old == action.content:
            continue
        _save(journal, _load(journal) + [{"path": str(action.path), "old": old, "user": user}])
        _write(action.path, action.content, user)


def undo(journal: Path | None = None) -> list[str]:
    """Restore changed files, newest first. Packages and containers stay."""
    journal = journal or journal_path()
    entries, done = _load(journal), []
    while entries:
        entry = entries.pop()
        if "run" in entry:
            # Best effort: the thing being stopped may already be gone.
            subprocess.run(_as(entry["user"], tuple(entry["run"])), check=False)
            done.append(" ".join(entry["run"]))
        else:
            _write(Path(entry["path"]), entry["old"], entry.get("user"))
            done.append(entry["path"])
        _save(journal, entries)
    return done
