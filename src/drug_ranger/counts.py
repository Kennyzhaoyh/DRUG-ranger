"""The workflow's own steps: the STAR index size and the count matrix."""

import math
from pathlib import Path


def read_barcode_table(path: Path) -> list[tuple[str, str]]:
    """Return (well label, well barcode) pairs in table order."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [(well, barcode) for well, barcode in (line.split() for line in lines if line.strip())]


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


def write_count_matrix(plates: list[tuple[str, Path]], barcode_table: Path, out: Path) -> None:
    """Write one gene-by-well matrix from each plate's STARsolo raw `Gene` folder.

    Columns are `<plate>_<well>`, by plate in the given order and then by barcode-table order.
    A well with no reads is a column of zeros.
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
        columns += [counts.get(barcode, [0] * len(genes)) for _, barcode in wells]
    header = ["gene_id"] + [f"{label}_{well}" for label, _ in plates for well, _ in wells]
    rows = ["\t".join(header)]
    rows += [
        "\t".join([gene, *(str(column[i]) for column in columns)]) for i, gene in enumerate(genes)
    ]
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
