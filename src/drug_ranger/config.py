"""Read a run config into the form the workflow takes."""

from pathlib import Path
from typing import Any

#: Read-layout lengths, in bases, and their defaults.
LENGTHS = {"barcode_length": 10, "umi_length": 10, "tail_length": 10}


def load(path: Path) -> dict[str, Any]:
    """Return the config at `path`, with every path absolute and every length filled in.

    Relative paths are read against the folder that holds the config.
    """
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    here = path.resolve().parent

    def absolute(value: str) -> str:
        return str(here / value)

    return {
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
