"""Write a run's config and md5 file, the one way every test does."""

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
