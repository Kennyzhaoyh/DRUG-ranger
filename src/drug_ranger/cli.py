"""Command-line entry point for DRUG-ranger."""

import fcntl
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

import typer

from drug_ranger import __version__ as _package_version
from drug_ranger import barcodes as _barcodes
from drug_ranger import config as _config
from drug_ranger.provenance import code_version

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
    settings = load(config)
    output = Path(settings["output"])
    (output / "work").mkdir(parents=True, exist_ok=True)
    with (output / "work" / "run.lock").open("w") as lock:
        # The system drops this lock when the process ends, however it ends, so a killed run
        # leaves none behind. Holding it, no other run is live here, and Snakemake's own lock,
        # which a kill does leave behind, is not needed.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            typer.echo(f"Another run is using the output folder {output}.", err=True)
            raise typer.Exit(1) from None
        code = start(config, settings, output, cores)
    raise typer.Exit(code)


@app.command("check-barcodes")
def check_barcodes(
    config: Annotated[Path, typer.Argument(help="The run config, a YAML file.")],
    reads: Annotated[int, typer.Option(help="Most reads of read 1 to read per plate.")] = 100_000,
) -> None:
    """Print what each barcode_skip would give, from the first reads of each plate's read 1.

    Per plate: the share of N at bases 1-3, and for each barcode_skip from 0 to 3 the share of
    reads that match a well. Then the barcode table's faults and warnings under each skip. It
    writes nothing.
    """
    settings = load(config)
    length = settings["barcode_length"]
    table = Path(settings["barcodes"])
    wells = [barcode for _, (_, barcode) in _config.barcode_rows(table)]
    # The table passed the config's check, so under another skip its only faults are wells
    # that become the same.
    checks = {
        skip: _config.check_barcode_table(table, length, skip) for skip in range(min(4, length))
    }
    usable = [skip for skip, (faults, _) in checks.items() if not faults]
    for plate in settings["plates"]:
        sample = _barcodes.first_reads(Path(plate["read1"]), reads)
        typer.echo(f"Plate {plate['label']}, first {len(sample)} reads of read 1")
        if not sample:
            continue
        for base in (1, 2, 3):
            typer.echo(f"  N at base {base}: {_barcodes.n_share(sample, base):.1%}")
        shares = {skip: _barcodes.match_share(sample, wells, skip) for skip in usable}
        # The fewest bases skipped among ties keeps the most barcode to tell wells apart.
        best = max(shares, key=lambda skip: (shares[skip], -skip))
        for skip in checks:
            if skip not in shares:
                typer.echo(f"  barcode_skip {skip}: two wells have the same well barcode")
                continue
            mark = " (highest)" if skip == best else ""
            typer.echo(f"  barcode_skip {skip}: {shares[skip]:.1%} of reads match a well{mark}")
    for skip, (faults, warnings) in checks.items():
        if faults or warnings:
            typer.echo(f"Barcode table with barcode_skip {skip}:")
            for line in faults + warnings:
                typer.echo(f"  {line}")


def load(config: Path) -> dict[str, Any]:
    """Return the config at `config`, after printing its warnings; exit 1 on a fault."""
    try:
        settings, warnings = _config.load(config)
    except _config.ConfigError as error:
        for warning in error.warnings:
            typer.echo(warning, err=True)
        typer.echo(f"Config error in {config}:\n{error}", err=True)
        raise typer.Exit(1) from None
    for warning in warnings:
        typer.echo(warning, err=True)
    return settings


def start(config: Path, settings: dict[str, object], output: Path, cores: int) -> int:
    """Record the run's provenance, run Snakemake in `output`, and return its exit code."""
    resolved = output / "work" / "config.json"
    resolved.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    # Under its own folder, so the copy cannot overwrite the config when both share a folder.
    (output / "provenance").mkdir(exist_ok=True)
    shutil.copyfile(config, output / "provenance" / "config.yaml")
    star = subprocess.run(["STAR", "--version"], capture_output=True, text=True, check=True)
    versions = f"DRUG-ranger\t{code_version(Path(__file__).parent)}\n"
    versions += f"STAR\t{star.stdout.strip()}\n"
    (output / "provenance" / "versions.tsv").write_text(versions, encoding="utf-8")
    command = [sys.executable, "-m", "snakemake", "--snakefile", str(SNAKEFILE)]
    command += ["--configfile", str(resolved), "--directory", str(output), "--cores", str(cores)]
    command += ["--rerun-incomplete", "--nolock"]
    # Through `typer.echo`, so Snakemake's errors are part of this command's own output.
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    ) as snakemake:
        for line in snakemake.stdout or []:
            typer.echo(line, nl=False)
    return snakemake.returncode
