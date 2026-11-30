"""Read a run config into the form the workflow takes."""

import re
from pathlib import Path
from typing import Any

from drug_ranger import barcodes

#: Read-layout lengths, in bases, and their defaults. `barcode_skip` is the bases at the start
#: of each well barcode that are not matched.
LENGTHS = {"barcode_length": 10, "umi_length": 10, "tail_length": 10, "barcode_skip": 0}

#: The least each length may be. A read 2 with no adaptase tail has a tail length of 0.
LEAST = {"barcode_length": 1, "umi_length": 1, "tail_length": 0, "barcode_skip": 0}

REQUIRED = ("output", "barcodes", "reference", "plates")
PLATE_KEYS = ("label", "read1", "read2")

GENE_ID = re.compile(r'gene_id "?([^";\s]+)')


class ConfigError(ValueError):
    """The config has faults, one per line of the message, each naming its entry.

    `warnings` holds the config's warnings found before it stopped.
    """

    def __init__(self, message: str, warnings: list[str] | None = None) -> None:
        super().__init__(message)
        self.warnings = warnings or []


def load(path: Path) -> tuple[dict[str, Any], list[str]]:
    """Return the config at `path`, filled in and with absolute paths, and its warnings.

    Relative paths are read against the folder that holds the config. Every length is filled
    in. There is a warning for each pair of well barcodes one base apart. Raises `ConfigError`
    when the config fails a check.
    """
    import yaml

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ConfigError(f"the config is not valid YAML: {error}") from None
    faults = check_keys(raw)
    if faults:
        raise ConfigError("\n".join(faults))
    here = path.resolve().parent

    def absolute(value: str) -> str:
        return str(here / value)

    lengths = {key: raw.get(key, default) for key, default in LENGTHS.items()}
    settings = {
        **lengths,
        "output": absolute(raw["output"]),
        "md5": absolute(raw["md5"]) if "md5" in raw else None,
        "barcodes": absolute(raw["barcodes"]),
        "reference": {key: absolute(value) for key, value in raw["reference"].items()},
        "plates": [
            {
                "label": plate["label"],
                "read1": absolute(plate["read1"]),
                "read2": absolute(plate["read2"]),
                "tail_length": plate.get("tail_length", lengths["tail_length"]),
            }
            for plate in raw["plates"]
        ],
    }
    faults, warnings = check(settings)
    if faults:
        raise ConfigError("\n".join(faults), warnings)
    return settings, warnings


def check_keys(raw: object) -> list[str]:
    """Return one message per fault in the keys and lengths of a config as read from YAML."""
    if raw is None:
        return ["the config is empty"]
    if not isinstance(raw, dict):
        return ["the config is not a mapping of keys to values"]
    faults = [f"{key} is missing" for key in REQUIRED if key not in raw]
    faults += [f"unknown key: {key}" for key in raw if key not in (*REQUIRED, "md5", *LENGTHS)]
    if "md5" in raw and raw["md5"] is None:
        faults.append("md5 is empty: give the md5 file, or leave out md5")
    for key in LENGTHS:
        faults += check_length(key, raw.get(key, LENGTHS[key]))
    skip, length = (raw.get(key, LENGTHS[key]) for key in ("barcode_skip", "barcode_length"))
    whole = not check_length("barcode_skip", skip) and not check_length("barcode_length", length)
    if whole and skip >= length:
        faults.append(f"barcode_skip must be less than barcode_length, {length}, not {skip}")
    for number, plate in enumerate(raw.get("plates") or [], start=1):
        faults += [f"plate {number}: {key} is missing" for key in PLATE_KEYS if key not in plate]
        name = plate.get("label", number)
        known = (*PLATE_KEYS, "tail_length")
        faults += [f"plate {name}: unknown key: {key}" for key in plate if key not in known]
    return faults


def check(settings: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return one message per fault in a loaded config, and one per warning."""
    faults = []
    labels = set()
    for plate in settings["plates"]:
        if plate["label"] in labels:
            faults.append(f"duplicate plate label: {plate['label']}")
        labels.add(plate["label"])
        faults += [
            f"plate {plate['label']}: {fault}"
            for fault in check_length("tail_length", plate["tail_length"])
        ]
        for read in ("read1", "read2"):
            if not Path(plate[read]).is_file():
                faults.append(f"plate {plate['label']}: {read} not found: {plate[read]}")
        if plate["read1"].endswith(".gz") != plate["read2"].endswith(".gz"):
            faults.append(
                f"plate {plate['label']}: read1 and read2 must both be gzipped or both plain"
            )
    if settings["md5"] and not Path(settings["md5"]).is_file():
        faults.append(f"md5 not found: {settings['md5']}")
    faults += check_reference(settings["reference"])
    barcode_faults, warnings = barcodes.check_table(
        Path(settings["barcodes"]), settings["barcode_length"], settings["barcode_skip"]
    )
    return faults + barcode_faults, warnings


def check_length(key: str, value: object) -> list[str]:
    """Return a fault when `value` is not a whole number of at least `LEAST[key]`."""
    if type(value) is int and value >= LEAST[key]:
        return []
    return [f"{key} must be a whole number of {LEAST[key]} or more, not {value}"]


def check_reference(reference: dict[str, str]) -> list[str]:
    """Return the faults of a reference block: a `gtf`, and either a `fasta` or an `index`."""
    faults = []
    if "gtf" not in reference:
        faults.append("reference: gtf is missing")
    sources = [key for key in ("fasta", "index") if key in reference]
    if not sources:
        faults.append("reference: give fasta or index; neither is given")
    elif len(sources) > 1:
        faults.append("reference: give fasta or index, not both")
    for key, value in reference.items():
        if not Path(value).exists():
            faults.append(f"reference {key} not found: {value}")
    if not faults and "index" in reference:
        faults += check_annotation(Path(reference["gtf"]), Path(reference["index"]))
    return faults


def check_annotation(gtf: Path, index: Path) -> list[str]:
    """Return a fault when the GTF's genes are not the ones the STAR index was built with.

    STAR keeps those in `geneInfo.tab`, and leaves out genes on chromosomes the index lacks.
    """
    info = index / "geneInfo.tab"
    if not info.is_file():
        return [f"STAR index {index} has no genes: build it with --sjdbGTFfile"]
    indexed = {line.split("\t")[0] for line in info.read_text().splitlines()[1:]}
    chromosomes = set((index / "chrName.txt").read_text().split())
    genes = set()
    with gtf.open(encoding="utf-8") as lines:
        for line in lines:
            fields = line.split("\t", 8)
            if len(fields) == 9 and fields[2] == "exon" and fields[0] in chromosomes:
                gene = GENE_ID.search(fields[8])
                if gene:
                    genes.add(gene[1])
    if genes != indexed:
        return [f"reference: gtf {gtf} has other genes than STAR index {index}"]
    return []
