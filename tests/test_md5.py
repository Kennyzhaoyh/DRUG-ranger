"""`drug_ranger run` stops before any alignment when the md5 file does not vouch for a FASTQ."""

import gzip
import hashlib
from pathlib import Path

from typer.testing import CliRunner

from drug_ranger.cli import app

FASTQS = ["A_R1.fastq.gz", "A_R2.fastq.gz"]


def write_run(folder: Path) -> None:
    """A one-plate run, short of its md5 file; the reads need never align."""
    (folder / "genome.fa").write_text(">chr1\n" + "ACGT" * 50 + "\n")
    (folder / "genes.gtf").write_text(
        'chr1\tsynthetic\texon\t11\t110\t.\t+\t.\tgene_id "G1"; transcript_id "G1.1";\n'
    )
    (folder / "barcodes.tsv").write_text("W1\tACGTACGTAC\n")
    for name in FASTQS:
        with gzip.open(folder / name, "wt") as fastq:
            fastq.write(f"@{name}\nACGTACGTAC\n+\nIIIIIIIIII\n")
    (folder / "config.yaml").write_text(
        "output: out\n"
        "md5: md5.txt\n"
        "barcodes: barcodes.tsv\n"
        "reference:\n  fasta: genome.fa\n  gtf: genes.gtf\n"
        "plates:\n  - label: A\n    read1: A_R1.fastq.gz\n    read2: A_R2.fastq.gz\n"
    )


def md5_line(folder: Path, name: str) -> str:
    """One `md5sum` output line for the file `name` in `folder`."""
    return f"{hashlib.md5((folder / name).read_bytes()).hexdigest()}  {name}\n"


def run(folder: Path) -> str:
    """Run the config in `folder`, check that it failed before aligning, and return its output."""
    result = CliRunner().invoke(app, ["run", str(folder / "config.yaml")])
    assert result.exit_code != 0, result.output
    assert not (folder / "out" / "work" / "index").exists()
    assert not (folder / "out" / "work" / "plates").exists()
    return result.output


def test_a_changed_md5_sum_stops_the_run_and_names_the_file(tmp_path: Path) -> None:
    write_run(tmp_path)
    (tmp_path / "md5.txt").write_text(
        f"{'0' * 32}  A_R1.fastq.gz\n" + md5_line(tmp_path, "A_R2.fastq.gz")
    )

    output = run(tmp_path)

    assert "md5 sum does not match: A_R1.fastq.gz" in output


def test_a_fastq_missing_from_the_md5_file_stops_the_run_and_names_it(tmp_path: Path) -> None:
    write_run(tmp_path)
    (tmp_path / "md5.txt").write_text(md5_line(tmp_path, "A_R1.fastq.gz"))

    output = run(tmp_path)

    assert "no entry in the md5 file for: A_R2.fastq.gz" in output
