"""Check input files against an md5 file before the run uses them."""

import hashlib
from pathlib import Path


def check(md5_file: Path, files: list[Path]) -> None:
    """Raise `ValueError` naming every file that `md5_file` has no entry for, or a different sum.

    `md5_file` is in `md5sum` output format, and its entries are matched to `files` by file name.
    """
    sums = {}
    for line in md5_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            sums[Path(name.strip().removeprefix("*")).name] = digest.lower()
    missing = [file.name for file in files if file.name not in sums]
    if missing:
        raise ValueError(f"no entry in the md5 file for: {', '.join(missing)}")
    changed = []
    for file in files:
        with file.open("rb") as handle:
            if hashlib.file_digest(handle, "md5").hexdigest() != sums[file.name]:
                changed.append(file.name)
    if changed:
        raise ValueError(f"md5 sum does not match: {', '.join(changed)}")
