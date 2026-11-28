"""`drug_ranger run` from raw FASTQ to a count matrix, on a synthetic plate with a known answer."""

import gzip
import hashlib
import random
from pathlib import Path

from typer.testing import CliRunner

from drug_ranger.cli import app

COMPLEMENT = str.maketrans("ACGT", "TGCA")

#: Well label and well barcode, as in a barcode table.
WELLS = {"W1": "ACGTACGTAC", "W2": "TGCATGCATG", "W3": "GATCCTAGGA"}

#: Gene, strand and exon, 1-based and inclusive as in a GTF.
GENES = {"G1": ("+", 101, 600), "G2": ("-", 1001, 1500), "G3": ("+", 2001, 2500)}

#: Molecules as (well, gene, UMI, sense, copies). Every copy is one read pair.
DESIGN = [
    ("W1", "G1", "CAGTTGACCA", True, 3),  # duplicates of one molecule count once
    ("W1", "G1", "GTCAAGTTGC", True, 1),
    ("W1", "G2", "CAGTTGACCA", True, 2),  # the UMI above, on another gene: one more molecule
    ("W1", "G2", "TTGCAACGGT", False, 2),  # antisense: not counted
    ("W2", "G1", "ACCGTTAGCA", True, 1),
    ("W2", "G2", "GGTACCATGA", True, 1),
    ("W2", "G2", "CTAGGTCAAC", True, 1),
    ("W2", "G1", "AGTCCGATTG", False, 3),  # antisense: not counted
]

#: Written by hand from the design; W3 has no reads.
EXPECTED = """\
gene_id\tA_W1\tA_W2\tA_W3
G1\t2\t1\t0
G2\t1\t2\t0
G3\t0\t0\t0
"""

TAIL = "GTGTGTGTGT"
INSERT = 60


def write_plate(folder: Path, genome: str) -> None:
    """The genome, GTF, barcode table, FASTQ pair and config of one synthetic plate."""
    (folder / "genome.fa").write_text(
        ">chr1\n" + "\n".join(genome[i : i + 60] for i in range(0, len(genome), 60)) + "\n"
    )
    gtf = []
    for gene, (strand, start, end) in GENES.items():
        attributes = f'gene_id "{gene}"; transcript_id "{gene}.1";'
        gtf.append(f"chr1\tsynthetic\texon\t{start}\t{end}\t.\t{strand}\t.\t{attributes}")
    (folder / "genes.gtf").write_text("\n".join(gtf) + "\n")
    (folder / "barcodes.tsv").write_text("".join(f"{w}\t{b}\n" for w, b in WELLS.items()))

    rng = random.Random(3)
    read1, read2 = [], []
    for well, gene, umi, sense, copies in DESIGN:
        strand, start, end = GENES[gene]
        for _ in range(copies):
            at = rng.randint(start - 1, end - INSERT)
            forward = genome[at : at + INSERT]
            reverse = forward.translate(COMPLEMENT)[::-1]
            transcript = forward if (strand == "+") == sense else reverse
            name = f"@read{len(read1)}"
            read1.append(f"{name}\n{WELLS[well]}{umi}{'T' * 30}\n+\n{'I' * 50}\n")
            read2.append(f"{name}\n{TAIL}{transcript}\n+\n{'I' * (10 + INSERT)}\n")
    for name, reads in [("A_R1.fastq.gz", read1), ("A_R2.fastq.gz", read2)]:
        with gzip.open(folder / name, "wt") as fastq:
            fastq.write("".join(reads))
    (folder / "md5.txt").write_text(
        "".join(
            f"{hashlib.md5((folder / name).read_bytes()).hexdigest()}  {name}\n"
            for name in ["A_R1.fastq.gz", "A_R2.fastq.gz"]
        )
    )

    (folder / "config.yaml").write_text(
        "output: out\n"
        "md5: md5.txt\n"
        "barcodes: barcodes.tsv\n"
        "reference:\n  fasta: genome.fa\n  gtf: genes.gtf\n"
        "plates:\n  - label: A\n    read1: A_R1.fastq.gz\n    read2: A_R2.fastq.gz\n"
    )


def test_one_plate_runs_to_the_expected_count_matrix(tmp_path: Path) -> None:
    genome = "".join(random.Random(1).choices("ACGT", k=3000))
    write_plate(tmp_path, genome)

    result = CliRunner().invoke(app, ["run", str(tmp_path / "config.yaml"), "--cores", "2"])

    assert result.exit_code == 0, result.output
    assert (tmp_path / "out" / "counts.tsv").read_text() == EXPECTED
