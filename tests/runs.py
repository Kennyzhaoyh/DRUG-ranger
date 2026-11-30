"""Write a run's inputs, config and md5 file, the one way every test does."""

import hashlib
from pathlib import Path

import yaml

#: A one-plate config, with every path relative to the folder that holds it.
CONFIG = {
    "output": "out",
    "md5": "md5.txt",
    "barcodes": "barcodes.tsv",
    "reference": {"fasta": "genome.fa", "gtf": "genes.gtf"},
    "plates": [{"label": "A", "read1": "A_R1.fastq.gz", "read2": "A_R2.fastq.gz"}],
}


def write_run(folder: Path, config: object = CONFIG, sums: list[str] | None = None) -> Path:
    """Write `config` to `folder/config.yaml` as YAML, or as it is if a string; return its path.

    Also write `folder/md5.txt` in `md5sum` format, with a line for each file in `folder` named
    in `sums`; by default, the FASTQ pair of plate A.
    """
    sums = ["A_R1.fastq.gz", "A_R2.fastq.gz"] if sums is None else sums
    lines = [f"{hashlib.md5((folder / name).read_bytes()).hexdigest()}  {name}\n" for name in sums]
    (folder / "md5.txt").write_text("".join(lines))
    path = folder / "config.yaml"
    path.write_text(config if isinstance(config, str) else yaml.safe_dump(config, sort_keys=False))
    return path


BARCODES = "W1\tACGTACGTAC\nW2\tTGCATGCATG\n"


def write_inputs(folder: Path, barcodes: str = BARCODES) -> None:
    """The barcode table, a GTF of genes G1 and G2, a STAR index of G1 alone, an empty FASTA,
    and an empty FASTQ pair for plates A and B."""
    (folder / "barcodes.tsv").write_text(barcodes)
    (folder / "genome.fa").write_text("")
    (folder / "genes.gtf").write_text(
        'chr1\tsynthetic\texon\t11\t110\t.\t+\t.\tgene_id "G1"; transcript_id "G1.1";\n'
        'chr1\tsynthetic\texon\t211\t310\t.\t+\t.\tgene_id "G2"; transcript_id "G2.1";\n'
    )
    (folder / "index").mkdir()
    (folder / "index" / "chrName.txt").write_text("chr1\n")
    (folder / "index" / "geneInfo.tab").write_text("1\nG1\tG1\tMissingGeneType\n")
    for name in ("A_R1.fastq.gz", "A_R2.fastq.gz", "A_R2.fastq", "B_R1.fastq.gz", "B_R2.fastq.gz"):
        (folder / name).write_text("")
