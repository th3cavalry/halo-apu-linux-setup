"""Every change is an action that can be printed first and journaled after."""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

JOURNAL = Path("/var/lib/halo-apu/journal.json")


@dataclass(frozen=True)
class Run:
    argv: tuple[str, ...]
    as_user: bool = False  # run as the sudo caller, not root

    def command(self) -> list[str]:
        if not self.as_user:
            return list(self.argv)
        user = os.environ.get("SUDO_USER")
        if not user or user == "root":
            raise RuntimeError("run with sudo from your normal user account")
        return ["sudo", "-u", user, "-H", *self.argv]

    def describe(self) -> str:
        return ("(as you) " if self.as_user else "") + " ".join(self.argv)


@dataclass(frozen=True)
class WriteFile:
    path: Path
    content: str

    def describe(self) -> str:
        return f"write {self.path}:\n      " + self.content.strip().replace("\n", "\n      ")


def _load(journal: Path) -> list[dict]:
    return json.loads(journal.read_text()) if journal.exists() else []


def _save(journal: Path, entries: list[dict]) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    tmp = journal.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=2))
    tmp.replace(journal)


def apply(actions: list, journal: Path = JOURNAL) -> None:
    for action in actions:
        if isinstance(action, Run):
            subprocess.run(action.command(), check=True)
            continue
        old = action.path.read_text() if action.path.exists() else None
        if old == action.content:
            continue
        # Journal before writing, so an interrupted run can still be undone.
        _save(journal, _load(journal) + [{"path": str(action.path), "old": old}])
        action.path.parent.mkdir(parents=True, exist_ok=True)
        action.path.write_text(action.content)


def undo(journal: Path = JOURNAL) -> list[str]:
    """Restore changed files, newest first. Packages stay installed."""
    entries, done = _load(journal), []
    while entries:
        entry = entries.pop()
        path = Path(entry["path"])
        if entry["old"] is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(entry["old"])
        done.append(str(path))
        _save(journal, entries)
    return done
