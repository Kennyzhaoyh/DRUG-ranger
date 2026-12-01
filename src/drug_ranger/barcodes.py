"""Read and check a barcode table, and estimate how STARsolo would match read 1 to its wells."""

import gzip
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import NamedTuple

#: The positions of read 1, counted from 1, whose `N` share is reported. A skip tested skips at
#: most this many bases.
POSITIONS = (1, 2, 3)


class Read(NamedTuple):
    """One record of a FASTQ file: its sequence and its base qualities."""

    sequence: str
    quality: str


class Well(NamedTuple):
    """One line of a barcode table: the well label, its well barcode and its matched barcode."""

    label: str
    barcode: str
    matched: str


def read_table(path: Path, skip: int) -> list[Well]:
    """Return the wells of a barcode table in table order, with `skip` bases left unmatched.

    The table must have passed `check_table`.
    """
    return [Well(label, barcode, barcode[skip:]) for _, (label, barcode) in table_rows(path)]


def check_table(path: Path, length: int, skip: int) -> tuple[list[str], list[str]]:
    """Return the faults of a barcode table, each naming its line, and its warnings.

    Matched barcodes must differ. There is a warning for each pair one base apart.
    """
    if not path.is_file():
        return [f"barcodes not found: {path}"], []
    if not table_rows(path):
        return [f"barcodes {path} has no wells"], []
    faults = []
    labels, barcodes = set(), set()
    seen: dict[str, str] = {}
    usable = []
    for number, fields in table_rows(path):
        where = f"barcodes {path}, line {number}"
        if len(fields) != 2:
            faults.append(f"{where}: expected 2 columns, found {len(fields)}")
            continue
        label, barcode = fields
        matched = barcode[skip:]
        if label in labels:
            faults.append(f"{where}: duplicate well label {label}")
        if barcode in barcodes:
            faults.append(f"{where}: duplicate well barcode {barcode}")
        elif matched in seen:
            faults.append(
                f"{where}: wells {seen[matched]} and {label} have the same well barcode"
                f" once its first {skip} bases are skipped"
            )
        seen.setdefault(matched, label)
        labels.add(label)
        barcodes.add(barcode)
        only_acgt = set(barcode) <= set("ACGT")
        if not only_acgt:
            faults.append(f"{where}: well barcode {barcode} has a base other than A, C, G or T")
        if len(barcode) != length:
            faults.append(f"{where}: well barcode {barcode} has {len(barcode)} bases, not {length}")
        elif only_acgt:
            usable.append(Well(label, barcode, matched))
    return faults, warn_one_base_apart(usable, skip)


def warn_one_base_apart(wells: list[Well], skip: int) -> list[str]:
    """Return a warning for each pair of wells whose matched barcodes are one base apart.

    One-mismatch matching cannot tell which well a read with one sequencing error came from.
    """
    warnings = []
    once = f" once their first {skip} bases are skipped" if skip else ""
    seen: dict[str, Well] = {}
    for well in wells:
        part = well.matched
        for position, base in enumerate(part):
            for other in "ACGT".replace(base, ""):
                near = seen.get(part[:position] + other + part[position + 1 :])
                if near:
                    warnings.append(
                        f"Warning: wells {near.label} ({near.barcode}) and {well.label}"
                        f" ({well.barcode}) have well barcodes one base apart{once}, so one"
                        " sequencing error turns one into the other and reads can cross between"
                        " the two wells."
                    )
        seen.setdefault(part, well)
    return warnings


def table_rows(path: Path) -> list[tuple[int, list[str]]]:
    """Return each line of a barcode table that is not blank, as its line number and fields."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [(number, line.split()) for number, line in enumerate(lines, start=1) if line.strip()]


def first_reads(path: Path, most: int) -> list[Read]:
    """Return the first `most` records of a FASTQ file, gzipped or plain."""
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt") as lines:
        records = zip(*[islice(lines, 4 * most)] * 4, strict=False)
        return [
            Read(sequence.rstrip("\n"), quality.rstrip("\n")) for _, sequence, _, quality in records
        ]


def n_share(reads: list[Read], position: int) -> float:
    """Return the share of `reads` with `N` at `position`, counted from 1."""
    return sum(read.sequence[position - 1 : position] == "N" for read in reads) / len(reads)


def match_share(reads: list[Read], matched: list[str], length: int, skip: int) -> float:
    """Return the share of `reads` whose bases from `skip` to `length` match a well.

    `matched` holds the wells' matched barcodes. The rules are STAR's default `1MM_multi`, with
    the exact matches in `reads` standing in for those of the whole plate.
    """
    wells = set(matched)
    parts = [(read.sequence[skip:length], read.quality[skip:length]) for read in reads]
    exact = Counter(part for part, _ in parts if part in wells)
    return sum(matches_a_well(*part, wells, exact) for part in parts) / len(reads)


def matches_a_well(part: str, quality: str, wells: set[str], exact: Counter[str]) -> bool:
    """Return whether STAR's `1MM_multi` matches `part`, with base qualities `quality`, to a well.

    A read matches a well it equals. Otherwise it can match a well one base away, but only one
    that some read equals. A read with one `N` matches when exactly one well fits it. A read one
    base from several wells matches the likeliest, each well weighted by the reads that equal it
    and by the error chance of the base that differs, when that weight is at least 0.975 of the
    sum.
    """
    if part in wells:
        return True
    unknown = [position for position, letter in enumerate(part) if letter not in "ACGT"]
    if len(unknown) > 1:
        return False
    if unknown:
        at = unknown[0]
        near = [well for b in "ACGT" if (well := part[:at] + b + part[at + 1 :]) in wells]
        return len(near) == 1 and exact[near[0]] > 0
    # STAR reads qualities as Phred+33 and caps them at 33.
    weights = [
        exact[well] * 10 ** (-min(ord(quality[position]) - 33, 33) / 10)
        for position, letter in enumerate(part)
        for b in "ACGT".replace(letter, "")
        if (well := part[:position] + b + part[position + 1 :]) in wells
    ]
    return sum(weights) > 0 and max(weights) >= 0.975 * sum(weights)


def check_skips(table: Path, length: int) -> dict[int, tuple[list[str], list[str]]]:
    """Return the barcode table's faults and warnings under each skip tested.

    The skips tested run from 0 to the last of `POSITIONS`, and stay below `length`.
    """
    return {
        skip: check_table(table, length, skip) for skip in range(min(len(POSITIONS) + 1, length))
    }


def match_shares(
    reads: list[Read],
    table: Path,
    length: int,
    checks: dict[int, tuple[list[str], list[str]]],
) -> tuple[dict[int, float], int | None]:
    """Return each skip's match share, for the skips in `checks` with no fault, and the mark.

    The marked skip is the number of leading positions of read 1, among `POSITIONS`, with `N`
    in more than half of `reads`. It is None when that skip has no share.
    """
    shares = {
        skip: match_share(reads, [well.matched for well in read_table(table, skip)], length, skip)
        for skip, (faults, _) in checks.items()
        if not faults
    }
    mark = 0
    while mark < len(POSITIONS) and n_share(reads, POSITIONS[mark]) > 0.5:
        mark += 1
    return shares, mark if mark in shares else None
