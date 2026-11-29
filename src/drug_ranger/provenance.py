"""Which code a run records that it ran."""

import subprocess
from pathlib import Path

from drug_ranger import __version__


def code_version(package: Path) -> str:
    """Return the git commit of the code in `package`, or else its installed version.

    The commit comes from `git describe`, and ends in `-dirty` when a tracked file has
    uncommitted changes. It is used only when `package` is tracked in its checkout. A copy
    installed inside some other project's checkout is not, and its installed version is the
    code that ran.
    """
    try:
        git(package, "ls-files", "--error-unmatch", "__init__.py")
        return git(package, "describe", "--tags", "--long", "--always", "--dirty", "--abbrev=40")
    except (OSError, subprocess.CalledProcessError):
        return __version__


def git(folder: Path, *args: str) -> str:
    """Run git in `folder` and return what it printed."""
    command = ["git", *args]
    return subprocess.run(
        command, cwd=folder, capture_output=True, text=True, check=True
    ).stdout.strip()
