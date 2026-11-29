"""`drug_ranger run` stops before any alignment when the md5 file does not vouch for a FASTQ."""

import gzip
from pathlib import Path

from typer.testing import CliRunner

from drug_ranger.cli import app
from runs import write_run

FASTQS = ["A_R1.fastq.gz", "A_R2.fastq.gz"]


def write_inputs(folder: Path) -> None:
    """A one-plate run's reference, barcode table and FASTQ pair; the reads need never align."""
    (folder / "genome.fa").write_text(">chr1\n" + "ACGT" * 50 + "\n")
    (folder / "genes.gtf").write_text(
        'chr1\tsynthetic\texon\t11\t110\t.\t+\t.\tgene_id "G1"; transcript_id "G1.1";\n'
    )
    (folder / "barcodes.tsv").write_text("W1\tACGTACGTAC\n")
    for name in FASTQS:
        write_fastq(folder / name, "ACGTACGTAC")


def write_fastq(path: Path, read: str) -> None:
    with gzip.open(path, "wt") as fastq:
        fastq.write(f"@{path.name}\n{read}\n+\n{'I' * len(read)}\n")


def run(folder: Path) -> str:
    """Run the config in `folder`, check that it failed before aligning, and return its output."""
    result = CliRunner().invoke(app, ["run", str(folder / "config.yaml")])
    assert result.exit_code != 0, result.output
    assert not (folder / "out" / "work" / "index").exists()
    assert not (folder / "out" / "work" / "plates").exists()
    return result.output


def test_a_changed_md5_sum_stops_the_run_and_names_the_file(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    write_run(tmp_path)
    write_fastq(tmp_path / "A_R1.fastq.gz", "TGCATGCATG")

    output = run(tmp_path)

    assert "md5 sum does not match: A_R1.fastq.gz" in output


def test_a_fastq_missing_from_the_md5_file_stops_the_run_and_names_it(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    write_run(tmp_path, sums=["A_R1.fastq.gz"])

    output = run(tmp_path)

    assert "no entry in the md5 file for: A_R2.fastq.gz" in output
