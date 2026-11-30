"""Read a run config into the form the workflow takes."""

import re
from pathlib import Path
from typing import Any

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
    barcode_faults, warnings = check_barcode_table(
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


def check_barcode_table(path: Path, length: int, skip: int) -> tuple[list[str], list[str]]:
    """Return the faults of a barcode table, each naming its line, and its warnings.

    Barcodes must differ in the part that is matched, past their first `skip` bases.
    """
    if not path.is_file():
        return [f"barcodes not found: {path}"], []
    if not barcode_rows(path):
        return [f"barcodes {path} has no wells"], []
    faults = []
    wells, barcodes = set(), set()
    matched: dict[str, str] = {}
    usable = []
    for number, fields in barcode_rows(path):
        where = f"barcodes {path}, line {number}"
        if len(fields) != 2:
            faults.append(f"{where}: expected 2 columns, found {len(fields)}")
            continue
        well, barcode = fields
        if well in wells:
            faults.append(f"{where}: duplicate well label {well}")
        if barcode in barcodes:
            faults.append(f"{where}: duplicate well barcode {barcode}")
        elif barcode[skip:] in matched:
            faults.append(
                f"{where}: wells {matched[barcode[skip:]]} and {well} have the same well barcode"
                f" once its first {skip} bases are skipped"
            )
        matched.setdefault(barcode[skip:], well)
        wells.add(well)
        barcodes.add(barcode)
        only_acgt = set(barcode) <= set("ACGT")
        if not only_acgt:
            faults.append(f"{where}: well barcode {barcode} has a base other than A, C, G or T")
        if len(barcode) != length:
            faults.append(f"{where}: well barcode {barcode} has {len(barcode)} bases, not {length}")
        elif only_acgt:
            usable.append((well, barcode))
    return faults, warn_one_base_apart(usable, skip)


def warn_one_base_apart(wells: list[tuple[str, str]], skip: int) -> list[str]:
    """Return a warning for each pair of wells whose barcodes are one base apart past `skip`.

    One-mismatch matching cannot tell which well a read with one sequencing error came from.
    """
    warnings = []
    once = f" once their first {skip} bases are skipped" if skip else ""
    seen: dict[str, tuple[str, str]] = {}
    for well, barcode in wells:
        part = barcode[skip:]
        for position, base in enumerate(part):
            for other in "ACGT".replace(base, ""):
                near = part[:position] + other + part[position + 1 :]
                if near in seen:
                    near_well, near_barcode = seen[near]
                    warnings.append(
                        f"Warning: wells {near_well} ({near_barcode}) and {well} ({barcode}) have"
                        f" well barcodes one base apart{once}, so one sequencing error turns one"
                        " into the other and reads can cross between the two wells."
                    )
        seen.setdefault(part, (well, barcode))
    return warnings


def barcode_rows(path: Path) -> list[tuple[int, list[str]]]:
    """Return each line of a barcode table that is not blank, as its line number and fields."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [(number, line.split()) for number, line in enumerate(lines, start=1) if line.strip()]
