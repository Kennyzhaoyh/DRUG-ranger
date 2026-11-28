"""Command-line entry point for DRUG-ranger."""

from typing import Annotated

import typer

from drug_ranger import __version__ as _package_version
from drug_ranger.core import greet as _greet

#: What `[project.scripts]` registers. Typer builds the parser from the signatures below, so
#: a verb is a function and its help is the docstring.
app = typer.Typer(help="DRUG-ranger installation checks.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed package version."""
    typer.echo(_package_version)


@app.command()
def greet(name: Annotated[str, typer.Argument(help="Who to greet.")] = "world") -> None:
    """Print a greeting addressed to NAME."""
    typer.echo(_greet(name))
