"""Command-line entry point for DRUG-ranger."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

from drug_ranger import __version__ as _package_version
from drug_ranger import config as _config

#: What `[project.scripts]` registers. Typer builds the parser from the signatures below, so
#: a verb is a function and its help is the docstring.
app = typer.Typer(help="DRUG-seq from raw FASTQ to a count matrix.", no_args_is_help=True)

SNAKEFILE = Path(__file__).parent / "workflow" / "Snakefile"


@app.command()
def version() -> None:
    """Print the installed package version."""
    typer.echo(_package_version)


@app.command()
def run(
    config: Annotated[Path, typer.Argument(help="The run config, a YAML file.")],
    cores: Annotated[int, typer.Option(help="Most CPU cores to use at once.")] = 1,
) -> None:
    """Align and count every plate in CONFIG, and write the count matrix to its output folder."""
    try:
        settings = _config.load(config)
    except _config.ConfigError as error:
        typer.echo(f"Config error in {config}:\n{error}", err=True)
        raise typer.Exit(1) from None
    output = Path(settings["output"])
    (output / "work").mkdir(parents=True, exist_ok=True)
    resolved = output / "work" / "config.json"
    resolved.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    # Under its own folder, so the copy cannot overwrite the config when both share a folder.
    (output / "provenance").mkdir(exist_ok=True)
    shutil.copyfile(config, output / "provenance" / "config.yaml")
    star = subprocess.run(["STAR", "--version"], capture_output=True, text=True, check=True)
    (output / "provenance" / "versions.tsv").write_text(
        f"DRUG-ranger\t{_package_version}\nSTAR\t{star.stdout.strip()}\n", encoding="utf-8"
    )
    command = [sys.executable, "-m", "snakemake", "--snakefile", str(SNAKEFILE)]
    command += ["--configfile", str(resolved), "--directory", str(output), "--cores", str(cores)]
    # Through `typer.echo`, so Snakemake's errors are part of this command's own output.
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    ) as snakemake:
        for line in snakemake.stdout or []:
            typer.echo(line, nl=False)
    raise typer.Exit(snakemake.returncode)
