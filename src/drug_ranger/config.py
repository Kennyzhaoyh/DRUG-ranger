"""Read a run config into the form the workflow takes."""

from pathlib import Path
from typing import Any

#: Read-layout lengths, in bases, and their defaults.
LENGTHS = {"barcode_length": 10, "umi_length": 10, "tail_length": 10}


class ConfigError(ValueError):
    """The config has faults, one per line of the message, each naming its entry."""


def load(path: Path) -> dict[str, Any]:
    """Return the config at `path`, with every path absolute and every length filled in.

    Relative paths are read against the folder that holds the config. Raises `ConfigError`
    when the config fails a check.
    """
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    here = path.resolve().parent

    def absolute(value: str) -> str:
        return str(here / value)

    settings = {
        **LENGTHS,
        **{key: raw[key] for key in LENGTHS if key in raw},
        "output": absolute(raw["output"]),
        "md5": absolute(raw["md5"]) if "md5" in raw else None,
        "barcodes": absolute(raw["barcodes"]),
        "reference": {key: absolute(value) for key, value in raw["reference"].items()},
        "plates": [
            {
                "label": plate["label"],
                "read1": absolute(plate["read1"]),
                "read2": absolute(plate["read2"]),
            }
            for plate in raw["plates"]
        ],
    }
    faults = check(settings)
    if faults:
        raise ConfigError("\n".join(faults))
    return settings


def check(settings: dict[str, Any]) -> list[str]:
    """Return one message per fault in a loaded config."""
    faults = []
    labels = set()
    for plate in settings["plates"]:
        if plate["label"] in labels:
            faults.append(f"duplicate plate label: {plate['label']}")
        labels.add(plate["label"])
        for read in ("read1", "read2"):
            if not Path(plate[read]).is_file():
                faults.append(f"plate {plate['label']}: {read} not found: {plate[read]}")
    faults += check_reference(settings["reference"])
    faults += check_barcode_table(Path(settings["barcodes"]), settings["barcode_length"])
    return faults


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
    return faults


def check_barcode_table(path: Path, length: int) -> list[str]:
    """Return the faults of a barcode table, each naming its line."""
    if not path.is_file():
        return [f"barcodes not found: {path}"]
    faults = []
    wells, barcodes = set(), set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        fields = line.split()
        if not fields:
            continue
        where = f"barcodes {path}, line {number}"
        if len(fields) != 2:
            faults.append(f"{where}: expected 2 columns, found {len(fields)}")
            continue
        well, barcode = fields
        if well in wells:
            faults.append(f"{where}: duplicate well label {well}")
        if barcode in barcodes:
            faults.append(f"{where}: duplicate well barcode {barcode}")
        wells.add(well)
        barcodes.add(barcode)
        if set(barcode) - set("ACGT"):
            faults.append(f"{where}: well barcode {barcode} has a base other than A, C, G or T")
        if len(barcode) != length:
            faults.append(f"{where}: well barcode {barcode} has {len(barcode)} bases, not {length}")
    return faults
