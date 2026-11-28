"""`drug_ranger run` stops on a config error before any step starts, and names the entry."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from drug_ranger.cli import app

BARCODES = "W1\tACGTACGTAC\nW2\tTGCATGCATG\n"
REFERENCE = "  fasta: genome.fa\n  gtf: genes.gtf\n"


def write_run(
    folder: Path, plates: str = "A", barcodes: str = BARCODES, reference: str = REFERENCE
) -> Path:
    """A valid config, one empty FASTQ pair per plate label, and return the config path."""
    (folder / "barcodes.tsv").write_text(barcodes)
    (folder / "genome.fa").write_text("")
    (folder / "genes.gtf").write_text("")
    (folder / "index").mkdir()
    entries = []
    for label in plates:
        for read in ("R1", "R2"):
            (folder / f"{label}_{read}.fastq.gz").write_text("")
        entries.append(
            f"  - label: {label}\n    read1: {label}_R1.fastq.gz\n    read2: {label}_R2.fastq.gz\n"
        )
    config = folder / "config.yaml"
    config.write_text(
        "output: out\n"
        "barcodes: barcodes.tsv\n"
        "reference:\n" + reference + "plates:\n" + "".join(entries)
    )
    return config


def run(config: Path) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["run", str(config)])
    return result.exit_code, result.output


def test_a_missing_fastq_fails_naming_the_file(tmp_path: Path) -> None:
    config = write_run(tmp_path)
    (tmp_path / "A_R2.fastq.gz").unlink()

    code, output = run(config)

    assert code != 0
    assert "A_R2.fastq.gz" in output
    assert not (tmp_path / "out").exists()


def test_a_duplicate_plate_label_fails_naming_the_label(tmp_path: Path) -> None:
    config = write_run(tmp_path, plates="BAB")

    code, output = run(config)

    assert code != 0
    assert "duplicate plate label: B" in output
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("barcodes", "reference", "message"),
    [
        ("W1\tACGTACGTAC\tX\n", REFERENCE, "line 1: expected 2 columns, found 3"),
        (BARCODES + "W1\tGATCCTAGGA\n", REFERENCE, "line 3: duplicate well label W1"),
        (BARCODES + "W3\tACGTACGTAC\n", REFERENCE, "line 3: duplicate well barcode ACGTACGTAC"),
        ("W1\tACGTNCGTAC\n", REFERENCE, "line 1: well barcode ACGTNCGTAC has a base"),
        ("W1\tACGTACG\n", REFERENCE, "line 1: well barcode ACGTACG has 7 bases"),
        (BARCODES, "  gtf: genes.gtf\n", "reference: give fasta or index; neither is given"),
        (BARCODES, REFERENCE + "  index: index\n", "reference: give fasta or index, not both"),
        (BARCODES, "  index: index\n", "reference: gtf is missing"),
        (BARCODES, "  index: nowhere\n  gtf: genes.gtf\n", "reference index not found"),
    ],
    ids=[
        "column count",
        "duplicate well label",
        "duplicate barcode",
        "non-ACGT base",
        "wrong length",
        "no fasta or index",
        "fasta and index",
        "no gtf",
        "missing index",
    ],
)
def test_a_config_fault_fails_naming_the_entry(
    tmp_path: Path, barcodes: str, reference: str, message: str
) -> None:
    config = write_run(tmp_path, barcodes=barcodes, reference=reference)

    code, output = run(config)

    assert code != 0
    assert message in output
    assert not (tmp_path / "out").exists()
