"""Read the first reads of a read 1 file and match their well barcodes as STARsolo does."""

import gzip
from itertools import islice
from pathlib import Path


def first_reads(path: Path, most: int) -> list[str]:
    """Return the sequences of the first `most` records of a FASTQ file, gzipped or plain."""
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt") as lines:
        return [line.rstrip("\n") for line in islice(lines, 1, 4 * most, 4)]


def n_share(reads: list[str], base: int) -> float:
    """Return the share of `reads` with `N` at `base`, counted from 1."""
    return sum(read[base - 1 : base] == "N" for read in reads) / len(reads)


def match_share(reads: list[str], barcodes: list[str], skip: int) -> float:
    """Return the share of `reads` whose well barcode past `skip` is one base or less from one.

    As STAR's `1MM_multi`: `N` is a mismatch, and a read near two wells counts once.
    """
    length = len(barcodes[0])
    near = set()
    for barcode in barcodes:
        part = barcode[skip:]
        for position in range(len(part)):
            near.update(part[:position] + base + part[position + 1 :] for base in "ACGTN")
    return sum(read[skip:length] in near for read in reads) / len(reads)
