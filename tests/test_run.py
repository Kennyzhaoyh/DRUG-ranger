"""`drug_ranger run` from raw FASTQ to a count matrix, on synthetic plates with a known answer."""

import gzip
import hashlib
import random
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from drug_ranger import __version__
from drug_ranger.cli import app

COMPLEMENT = str.maketrans("ACGT", "TGCA")

#: Well label and well barcode, as in a barcode table.
WELLS = {"W1": "ACGTACGTAC", "W2": "TGCATGCATG", "W3": "GATCCTAGGA"}

#: The barcodes on read 1: each well's own, one a mismatch from W2, one two from W1.
READ_BARCODES = {**WELLS, "W2 mismatched": "TGCATGAATG", "none": "ACGTACGTGG"}

#: Gene, strand and exon, 1-based and inclusive as in a GTF.
GENES = {"G1": ("+", 101, 600), "G2": ("-", 1001, 1500), "G3": ("+", 2001, 2500)}

#: Plate labels in config order, which is not alphabetical.
PLATES = ["B", "A"]

#: Molecules as (plate, read barcode, gene, UMI, sense, copies). Every copy is one read pair.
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

#: Written by hand from the design; antisense reads map but are not assigned to a gene.
EXPECTED_WELLS = """\
plate\twell\twell_barcode\treads\tuniquely_mapped\tassigned_to_genes\tmolecules\tgenes_detected
B\tW1\tACGTACGTAC\t0\t0\t0\t0\t0
B\tW2\tTGCATGCATG\t2\t2\t2\t1\t1
B\tW3\tGATCCTAGGA\t2\t2\t2\t2\t2
A\tW1\tACGTACGTAC\t8\t8\t6\t3\t2
A\tW2\tTGCATGCATG\t8\t8\t5\t5\t2
A\tW3\tGATCCTAGGA\t0\t0\t0\t0\t0
"""

#: Plate B's dropped read is one of its five.
EXPECTED_PLATES = """\
plate\treads\tvalid_barcode_share
B\t5\t0.8
A\t16\t1
"""

TAIL = "GTGTGTGTGT"
INSERT = 60


def write_run(folder: Path, genome: str) -> None:
    """The genome, GTF, barcode table, FASTQ pairs and config of a synthetic run."""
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
    for plate, barcode, gene, umi, sense, copies in DESIGN:
        strand, start, end = GENES[gene]
        for _ in range(copies):
            at = rng.randint(start - 1, end - INSERT)
            forward = genome[at : at + INSERT]
            reverse = forward.translate(COMPLEMENT)[::-1]
            transcript = forward if (strand == "+") == sense else reverse
            name = f"@read{len(read1[plate])}"
            read1[plate].append(f"{name}\n{READ_BARCODES[barcode]}{umi}{'T' * 30}\n+\n{'I' * 50}\n")
            read2[plate].append(f"{name}\n{TAIL}{transcript}\n+\n{'I' * (10 + INSERT)}\n")
    config = "output: out\nmd5: md5.txt\nbarcodes: barcodes.tsv\n"
    config += "reference:\n  fasta: genome.fa\n  gtf: genes.gtf\nplates:\n"
    sums = ""
    for plate in PLATES:
        config += f"  - label: {plate}\n"
        for read, reads in [("read1", read1), ("read2", read2)]:
            name = f"{plate}_{read}.fastq.gz"
            with gzip.open(folder / name, "wt") as fastq:
                fastq.write("".join(reads[plate]))
            config += f"    {read}: {name}\n"
            sums += f"{hashlib.md5((folder / name).read_bytes()).hexdigest()}  {name}\n"
    (folder / "config.yaml").write_text(config)
    (folder / "md5.txt").write_text(sums)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A synthetic run, run once from its FASTA and GTF, so its run builds the index."""
    folder = tmp_path_factory.mktemp("built")
    genome = "".join(random.Random(1).choices("ACGT", k=3000))
    write_run(folder, genome)
    result = CliRunner().invoke(app, ["run", str(folder / "config.yaml"), "--cores", "2"])
    assert result.exit_code == 0, result.output
    return folder


def test_two_plates_run_to_the_expected_count_matrix(built: Path) -> None:
    assert (built / "out" / "counts.tsv").read_text() == EXPECTED
    assert (built / "out" / "qc_wells.tsv").read_text() == EXPECTED_WELLS
    assert (built / "out" / "qc_plates.tsv").read_text() == EXPECTED_PLATES


def test_an_existing_index_is_reused_and_recorded(built: Path, tmp_path: Path) -> None:
    index = built / "out" / "work" / "index"
    before = {path: path.stat().st_mtime_ns for path in index.rglob("*")}
    config = f"output: out\nmd5: {built / 'md5.txt'}\nbarcodes: {built / 'barcodes.tsv'}\n"
    config += f"reference:\n  gtf: {built / 'genes.gtf'}\n  index: {index}\nplates:\n"
    for plate in PLATES:
        config += f"  - label: {plate}\n"
        for read in ("read1", "read2"):
            config += f"    {read}: {built / f'{plate}_{read}.fastq.gz'}\n"
    (tmp_path / "config.yaml").write_text(config)

    result = CliRunner().invoke(app, ["run", str(tmp_path / "config.yaml"), "--cores", "2"])

    assert result.exit_code == 0, result.output
    # No FASTA was given, so no index could be built, and the given one is untouched.
    assert {path: path.stat().st_mtime_ns for path in index.rglob("*")} == before
    out = tmp_path / "out"
    assert (out / "counts.tsv").read_text() == (built / "out" / "counts.tsv").read_text()
    assert (out / "provenance" / "config.yaml").read_text() == config
    versions = (out / "provenance" / "versions.tsv").read_text()
    assert f"DRUG-ranger\t{__version__}\n" in versions
    assert re.search(r"^STAR\t2\.\d+\.\w+$", versions, re.MULTILINE), versions
