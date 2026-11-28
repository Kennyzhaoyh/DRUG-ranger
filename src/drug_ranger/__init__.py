"""DRUG-ranger package."""

from importlib.metadata import version

from drug_ranger.core import greet

#: Read from the installed distribution's metadata, which hatch-vcs fills from the newest
#: git tag. No version string is written by hand anywhere in this repo.
__version__ = version("DRUG-ranger")

__all__ = ["__version__", "greet"]
