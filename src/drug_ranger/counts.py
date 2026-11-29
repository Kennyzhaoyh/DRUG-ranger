"""The workflow's own steps: the STAR index size, the count matrix and the QC tables."""

import math
from pathlib import Path

from drug_ranger import config


def read_barcode_table(path: Path) -> list[tuple[str, str]]:
    """Return (well label, well barcode) pairs in table order."""
    return [(well, barcode) for _, (well, barcode) in config.barcode_rows(path)]


def genome_length(fasta: Path) -> int:
    """Return the number of bases in an uncompressed FASTA file."""
    with fasta.open("rb") as lines:
        return sum(len(line.rstrip()) for line in lines if not line.startswith(b">"))


def sa_index_nbases(genome_length: int) -> int:
    """Return STAR's `--genomeSAindexNbases` for a genome of this many bases.

    STAR's manual sets it to `log2(length) / 2 - 1`, capped at its default of 14.

    Examples
    --------
    >>> sa_index_nbases(3000)
    4
    >>> sa_index_nbases(3_000_000_000)
    14
    """
    return min(14, int(math.log2(genome_length) / 2 - 1))


def write_count_matrix(
    plates: list[tuple[str, Path]], barcode_table: Path, out: Path, skip: int
) -> None:
    """Write one gene-by-well matrix from each plate's STARsolo raw `Gene` folder.

    Columns are `<plate>_<well>`, by plate in the given order and then by barcode-table order.
    A well with no reads is a column of zeros. STARsolo's barcodes lack each well barcode's
    first `skip` bases.
    """
    wells = read_barcode_table(barcode_table)
    genes: list[str] = []
    columns: list[list[int]] = []
    for _, solo in plates:
        genes = [line.split("\t")[0] for line in (solo / "features.tsv").read_text().splitlines()]
        barcodes = (solo / "barcodes.tsv").read_text().split()
        counts = {barcode: [0] * len(genes) for barcode in barcodes}
        entries = [
            line.split()
            for line in (solo / "matrix.mtx").read_text().splitlines()
            if not line.startswith("%")
        ][1:]
        for gene, barcode, count in entries:
            counts[barcodes[int(barcode) - 1]][int(gene) - 1] = int(count)
        columns += [counts.get(barcode[skip:], [0] * len(genes)) for _, barcode in wells]
    header = ["gene_id"] + [f"{label}_{well}" for label, _ in plates for well, _ in wells]
    rows = ["\t".join(header)]
    rows += [
        "\t".join([gene, *(str(column[i]) for column in columns)]) for i, gene in enumerate(genes)
    ]
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")


#: Each per-well QC column and the STARsolo `CellReads.stats` column it comes from.
WELL_QC = {
    "reads": "cbMatch",
    "uniquely_mapped": "genomeU",
    "assigned_to_genes": "countedU",
    "molecules": "nUMIunique",
    "genes_detected": "nGenesUnique",
}


def write_qc(
    plates: list[tuple[str, Path]],
    barcode_table: Path,
    wells_out: Path,
    plates_out: Path,
    skip: int,
) -> None:
    """Write the per-well and per-plate QC tables from each plate's STARsolo `Gene` folder.

    The folder needs `CellReads.stats`, from `--soloCellReadStats Standard`, and `Summary.csv`.
    Wells are ordered as in the count matrix, and a well with no reads is a row of zeros. As in
    the count matrix, STARsolo's barcodes lack each well barcode's first `skip` bases. Raises
    `ValueError` when `CellReads.stats` lacks a column the table needs.
    """
    well_rows = ["\t".join(["plate", "well", "well_barcode", *WELL_QC])]
    plate_rows = ["plate\treads\tvalid_barcode_share"]
    for label, solo in plates:
        stats = solo / "CellReads.stats"
        header, *lines = [line.split("\t") for line in stats.read_text().splitlines()]
        missing = [column for column in WELL_QC.values() if column not in header]
        if missing:
            raise ValueError(f"{stats} has no column {', '.join(missing)}")
        wells = {fields[0]: dict(zip(header, fields, strict=True)) for fields in lines}
        for well, barcode in read_barcode_table(barcode_table):
            found = wells.get(barcode[skip:])
            values = [found[column] if found else "0" for column in WELL_QC.values()]
            well_rows.append("\t".join([label, well, barcode, *values]))
        summary = dict(
            line.split(",", 1) for line in (solo / "Summary.csv").read_text().splitlines()
        )
        reads, valid = summary["Number of Reads"], summary["Reads With Valid Barcodes"]
        plate_rows.append("\t".join([label, reads, valid]))
    wells_out.write_text("\n".join(well_rows) + "\n", encoding="utf-8")
    plates_out.write_text("\n".join(plate_rows) + "\n", encoding="utf-8")
