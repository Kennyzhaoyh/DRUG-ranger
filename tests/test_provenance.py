"""Which code a run records that it ran."""

import subprocess
from pathlib import Path

import pytest

from drug_ranger import __version__
from drug_ranger.provenance import code_version


@pytest.fixture(autouse=True)
def plain_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the user's own git config out, and give commits an author."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


def git(repo: Path, *args: str) -> str:
    """Run git in `repo` and return what it printed."""
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def checkout(repo: Path) -> Path:
    """Make `repo` a git checkout with a committed package folder, and return the folder."""
    package = repo / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    git(repo, "init", "--quiet")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "--message", "first")
    return package


def test_a_clean_checkout_records_its_commit(tmp_path: Path) -> None:
    package = checkout(tmp_path)

    assert code_version(package) == git(tmp_path, "rev-parse", "HEAD")


def test_an_uncommitted_edit_marks_the_commit_dirty(tmp_path: Path) -> None:
    package = checkout(tmp_path)
    (package / "__init__.py").write_text("EDITED = True\n")

    assert code_version(package) == git(tmp_path, "rev-parse", "HEAD") + "-dirty"


def test_an_untracked_copy_in_another_checkout_records_the_installed_version(
    tmp_path: Path,
) -> None:
    # As when the package is installed into an environment inside some other project's repo.
    checkout(tmp_path)
    installed = tmp_path / "env" / "site-packages" / "pkg"
    installed.mkdir(parents=True)
    (installed / "__init__.py").write_text("")

    assert code_version(installed) == __version__
