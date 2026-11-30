"""Estimate, from the first reads of a read 1 file, how STARsolo would match their well barcodes."""

import gzip
from collections import Counter
from itertools import islice
from pathlib import Path

from drug_ranger import config

#: The positions of read 1, counted from 1, whose `N` share is reported. A skip tested skips at
#: most this many bases.
POSITIONS = (1, 2, 3)


def first_reads(path: Path, most: int) -> list[str]:
    """Return the sequences of the first `most` records of a FASTQ file, gzipped or plain."""
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt") as lines:
        return [line.rstrip("\n") for line in islice(lines, 1, 4 * most, 4)]


def n_share(reads: list[str], position: int) -> float:
    """Return the share of `reads` with `N` at `position`, counted from 1."""
    return sum(read[position - 1 : position] == "N" for read in reads) / len(reads)


def match_share(reads: list[str], barcodes: list[str], length: int, skip: int) -> float:
    """Return the share of `reads` whose well barcode past `skip` matches a well.

    As STAR's default `1MM_multi`: a well counts only when a read matches it exactly. A read
    then matches when it is at most one base from such a well, but not when it holds an `N`
    and is one base from two.
    """
    parts = [read[skip:length] for read in reads]
    exact = {barcode[skip:] for barcode in barcodes} & set(parts)
    near: Counter[str] = Counter()
    for part in exact:
        for position, letter in enumerate(part):
            others = "ACGTN".replace(letter, "")
            near.update(part[:position] + other + part[position + 1 :] for other in others)
    matched = [
        part in exact or near[part] == 1 or (near[part] > 1 and "N" not in part) for part in parts
    ]
    return sum(matched) / len(reads)


def check_table(table: Path, length: int) -> dict[int, tuple[list[str], list[str]]]:
    """Return the barcode table's faults and warnings under each skip tested.

    The skips tested run from 0 to the last of `POSITIONS`, and stay below `length`.
    """
    return {
        skip: config.check_barcode_table(table, length, skip)
        for skip in range(min(len(POSITIONS) + 1, length))
    }


def match_shares(
    reads: list[str],
    barcodes: list[str],
    length: int,
    checks: dict[int, tuple[list[str], list[str]]],
) -> tuple[dict[int, float], int | None]:
    """Return each skip's match share, for the skips in `checks` with no fault, and the mark.

    The marked skip is the number of leading positions of read 1, among `POSITIONS`, with `N`
    in more than half of `reads`. It is None when that skip has no share.
    """
    shares = {
        skip: match_share(reads, barcodes, length, skip)
        for skip, (faults, _) in checks.items()
        if not faults
    }
    mark = 0
    while mark < len(POSITIONS) and n_share(reads, POSITIONS[mark]) > 0.5:
        mark += 1
    return shares, mark if mark in shares else None
