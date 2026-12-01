"""`drug_ranger run` from raw FASTQ to a count matrix, on synthetic plates with a known answer."""

import gzip
import random
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from drug_ranger.cli import app
from runs import CONFIG, write_run

COMPLEMENT = str.maketrans("ACGT", "TGCA")

#: Well label and well barcode, as in a barcode table.
WELLS = {"W1": "ACGTACGTAC", "W2": "TGCATGCATG", "W3": "GATCCTAGGA"}

#: The barcodes on read 1: each well's own, one a mismatch from W2, one two from W1.
READ_BARCODES = {**WELLS, "W2 mismatched": "TGCATGAATG", "none": "ACGTACGTGG"}

#: Gene, strand and exon, 1-based and inclusive as in a GTF.
GENES = {"G1": ("+", 101, 600), "G2": ("-", 1001, 1500), "G3": ("+", 2001, 2500)}

#: Plate labels in config order, which is not alphabetical.
PLATES = ["B", "A"]

#: Molecules as (plate, read barcode, gene, UMI, sense, copies), and the start of read 2 from
#: the exon start when it is fixed. Every copy is one read pair.
DESIGN = [
    ("A", "W1", "G1", "CAGTTGACCA", True, 3),  # duplicates of one molecule count once
    ("A", "W1", "G1", "GTCAAGTTGC", True, 1),
    ("A", "W1", "G2", "CAGTTGACCA", True, 2),  # the UMI above, on another gene: one more molecule
    ("A", "W1", "G2", "TTGCAACGGT", False, 2),  # antisense: not counted
    ("A", "W2", "G1", "CAGTTGACCA", True, 1),  # the UMI above, in another well: one more molecule
    ("A", "W2", "G1", "ACCGTTAGCA", True, 1),
    ("A", "W2", "G2", "GGTACCATGA", True, 1),
    ("A", "W2", "G2", "CTAGGTCAAC", True, 1),
    ("A", "W2", "G1", "AGTCCGATTG", False, 3),  # antisense: not counted
    ("A", "W2 mismatched", "G2", "TCAGGACTTA", True, 1),  # one mismatch: counted in W2
    ("A", "W1", "G1", "TGCAGTCAGT", True, 1, -5),  # starts before the exon: counted only if clipped
    ("B", "W2", "G2", "GCTAGCTTAC", True, 2),
    ("B", "W3", "G1", "CAGTTGACCA", True, 1),
    ("B", "W3", "G2", "TGACCTAGGA", True, 1),
    ("B", "none", "G1", "GATTACAGCA", True, 1),  # two mismatches: dropped
]

#: Written by hand from the design; A_W3, B_W1 and G3 have no reads.
EXPECTED = """\
gene_id\tB_W1\tB_W2\tB_W3\tA_W1\tA_W2\tA_W3
G1\t0\t0\t1\t2\t2\t0
G2\t0\t1\t1\t1\t3\t0
G3\t0\t0\t0\t0\t0\t0
"""

#: Written by hand from the design; antisense reads, and the read past the exon, map but are
#: not assigned to a gene.
EXPECTED_WELLS = """\
plate\twell\twell_barcode\treads\tuniquely_mapped\tassigned_to_genes\tmolecules\tgenes_detected
B\tW1\tACGTACGTAC\t0\t0\t0\t0\t0
B\tW2\tTGCATGCATG\t2\t2\t2\t1\t1
B\tW3\tGATCCTAGGA\t2\t2\t2\t2\t2
A\tW1\tACGTACGTAC\t9\t9\t6\t3\t2
A\tW2\tTGCATGCATG\t8\t8\t5\t5\t2
A\tW3\tGATCCTAGGA\t0\t0\t0\t0\t0
"""

#: Plate B's dropped read is one of its five.
EXPECTED_PLATES = """\
plate\treads\tvalid_barcode_share
B\t5\t0.8
A\t17\t1
"""

#: The adaptase tail on read 2, by plate: plate A has none, as in older libraries.
TAILS = {"A": "", "B": "GTGTGTGTGT"}
INSERT = 60


def write_inputs(folder: Path, skip: int = 0) -> None:
    """The genome, GTF, barcode table and FASTQ pairs of a synthetic run.

    The first `skip` bases of each read 1 are `N`, as when the sequencer gave no base there.
    """
    genome = "".join(random.Random(1).choices("ACGT", k=3000))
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
    read1: dict[str, list[str]] = {plate: [] for plate in PLATES}
    read2: dict[str, list[str]] = {plate: [] for plate in PLATES}
    for plate, barcode, gene, umi, sense, copies, *offset in DESIGN:
        strand, start, end = GENES[gene]
        for _ in range(copies):
            at = start - 1 + offset[0] if offset else rng.randint(start - 1, end - INSERT)
            forward = genome[at : at + INSERT]
            reverse = forward.translate(COMPLEMENT)[::-1]
            transcript = forward if (strand == "+") == sense else reverse
            name = f"@read{len(read1[plate])}"
            read_barcode = "N" * skip + READ_BARCODES[barcode][skip:]
            read1[plate].append(f"{name}\n{read_barcode}{umi}{'T' * 30}\n+\n{'I' * 50}\n")
            read2[plate].append(
                f"{name}\n{TAILS[plate]}{transcript}\n+\n{'I' * len(TAILS[plate] + transcript)}\n"
            )
    for plate in PLATES:
        for read, reads in [("read1", read1), ("read2", read2)]:
            with gzip.open(folder / f"{plate}_{read}.fastq.gz", "wt") as fastq:
                fastq.write("".join(reads[plate]))


def write_config(folder: Path, reference: dict[str, str], skip: int = 0) -> Path:
    """The synthetic run's config, with this reference and barcode skip, and its md5 file."""
    plates: list[dict[str, Any]] = [
        {"label": plate, "read1": f"{plate}_read1.fastq.gz", "read2": f"{plate}_read2.fastq.gz"}
        for plate in PLATES
    ]
    plates[PLATES.index("A")]["tail_length"] = 0
    sums = [plate[read] for plate in plates for read in ("read1", "read2")]
    config = {**CONFIG, "reference": reference, "plates": plates}
    if skip:
        config["barcode_skip"] = skip
    return write_run(folder, config, sums)


def run(config: Path) -> None:
    result = CliRunner().invoke(app, ["run", str(config), "--cores", "2"])
    assert result.exit_code == 0, result.output


def test_two_plates_run_to_the_expected_count_matrix(tmp_path: Path) -> None:
    # A space in every path the config gives.
    folder = tmp_path / "with space"
    folder.mkdir()
    write_inputs(folder, skip=2)

    run(write_config(folder, {"fasta": "genome.fa", "gtf": "genes.gtf"}, skip=2))

    assert (folder / "out" / "counts.tsv").read_text() == EXPECTED
    assert (folder / "out" / "qc_wells.tsv").read_text() == EXPECTED_WELLS
    assert (folder / "out" / "qc_plates.tsv").read_text() == EXPECTED_PLATES


def test_an_existing_index_is_reused_and_recorded(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    index = tmp_path / "index"
    index.mkdir()
    # `--genomeSAindexNbases 4` fits the synthetic genome's length.
    star = f"STAR --runMode genomeGenerate --genomeDir {index} --genomeFastaFiles genome.fa"
    star += " --sjdbGTFfile genes.gtf --genomeSAindexNbases 4 --outFileNamePrefix star."
    subprocess.run(star.split(), cwd=tmp_path, check=True, capture_output=True)
    before = {path: path.stat().st_mtime_ns for path in index.rglob("*")}
    config = write_config(tmp_path, {"index": "index", "gtf": "genes.gtf"})

    run(config)

    # No FASTA was given, so no index could be built, and the given one is untouched.
    assert {path: path.stat().st_mtime_ns for path in index.rglob("*")} == before
    out = tmp_path / "out"
    assert (out / "counts.tsv").read_text() == EXPECTED
    assert (out / "provenance" / "config.yaml").read_text() == config.read_text()
    versions = (out / "provenance" / "versions.tsv").read_text()
    # The commit of this checkout, which is the code that ran, whatever was installed.
    git = ["git", "rev-parse", "HEAD"]
    tests = Path(__file__).parent
    head = subprocess.run(git, cwd=tests, capture_output=True, text=True, check=True).stdout.strip()
    assert re.search(rf"^DRUG-ranger\t(\S+-g)?{head}(-dirty)?$", versions, re.MULTILINE), versions
    assert re.search(r"^STAR\t\d+\.\d+\.\w+$", versions, re.MULTILINE), versions


@pytest.mark.slow
def test_a_changed_barcode_skip_reruns_the_alignment(tmp_path: Path) -> None:
    write_inputs(tmp_path, skip=2)
    reference = {"fasta": "genome.fa", "gtf": "genes.gtf"}
    run(write_config(tmp_path, reference))
    counts = tmp_path / "out" / "counts.tsv"
    assert all(
        cell == "0" for row in counts.read_text().splitlines()[1:] for cell in row.split()[1:]
    )

    run(write_config(tmp_path, reference, skip=2))

    assert counts.read_text() == EXPECTED


@pytest.mark.slow
def test_a_changed_umi_length_reruns_the_alignment(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    config = write_config(tmp_path, {"fasta": "genome.fa", "gtf": "genes.gtf"})
    run(config)
    settings = yaml.safe_load(config.read_text())
    config.write_text(yaml.safe_dump({**settings, "umi_length": 8}, sort_keys=False))

    run(config)

    assert "--soloUMIlen 8" in (tmp_path / "out" / "work" / "plates" / "A" / "Log.out").read_text()
