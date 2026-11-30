"""`drug_ranger check-barcodes` reports, per plate, the `N` share and each skip's match share."""

import gzip
from pathlib import Path

from typer.testing import CliRunner

from drug_ranger.cli import app
from runs import CONFIG, write_run
from test_config_errors import BARCODES, write_inputs

#: W1 and W2 of `BARCODES`, with a 10-base UMI after each.
UMI = "GGGGGCCCCC"


def fastq(*sequences: str) -> str:
    """Read 1 records with these sequences."""
    return "".join(f"@r{n}\n{seq}\n+\n{'I' * len(seq)}\n" for n, seq in enumerate(sequences))


def check(config: Path, *options: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["check-barcodes", str(config), *options])
    return result.exit_code, result.output


def test_shares_match_a_hand_count_and_skip_2_is_highest(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    reads = fastq(
        "NN" + "GTACGTAC" + UMI,  # W1 past base 2
        "NN" + "CATCCATG" + UMI,  # W2, one base off at base 6
        "NN" + "GTAGGTCC" + UMI,  # W1, two bases off
        "NN" + "CATNCAAG" + UMI,  # W2, an N and one base off
        "NC" + "GTACGTAC" + UMI,  # W1 with N at base 1 alone
    )
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(reads.encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "Plate A, first 5 reads of read 1" in output
    assert "N at base 1: 100.0%" in output
    assert "N at base 2: 80.0%" in output
    assert "N at base 3: 0.0%" in output
    assert "barcode_skip 0: 20.0% of reads match a well\n" in output
    assert "barcode_skip 1: 40.0% of reads match a well\n" in output
    assert "barcode_skip 2: 60.0% of reads match a well (highest)\n" in output
    assert "barcode_skip 3: 60.0% of reads match a well\n" in output


def test_reads_sets_how_many_records_are_read(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    plain = {**CONFIG["plates"][0], "read1": "A_R1.fastq", "read2": "A_R2.fastq"}
    (tmp_path / "A_R1.fastq").write_text(fastq("N" * 20, "N" * 20, "A" * 20))
    config = write_run(tmp_path, {**CONFIG, "plates": [plain]}, sums=[])

    code, output = check(config, "--reads", "2")

    assert code == 0
    assert "Plate A, first 2 reads of read 1" in output
    assert "N at base 1: 100.0%" in output


def test_a_config_fault_fails_before_reading_any_fastq(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    # Not gzip, so reading it would raise.
    (tmp_path / "A_R1.fastq.gz").write_text("not gzip")
    config = write_run(tmp_path, {**CONFIG, "md5": "nowhere.txt"})

    result = CliRunner().invoke(app, ["check-barcodes", str(config)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "md5 not found: " in result.output
    assert "Plate A" not in result.output


def under_each_skip(output: str) -> dict[int, list[str]]:
    """The lines printed under each skip's barcode table heading."""
    heading = "Barcode table with barcode_skip "
    sections: dict[int, list[str]] = {}
    lines: list[str] = []
    for line in output.splitlines():
        if line.startswith(heading):
            lines = sections[int(line.removeprefix(heading).rstrip(":"))] = []
        else:
            lines.append(line)
    return sections


def test_barcodes_one_base_apart_past_a_skip_warn_under_that_skip_alone(tmp_path: Path) -> None:
    # W1 is ACGTACGTAC: two bases apart, at bases 2 and 3, so one apart past skip 2.
    write_inputs(tmp_path, BARCODES + "W3\tAGCTACGTAC\n")
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    warnings = {
        skip: [line for line in lines if "Warning:" in line]
        for skip, lines in under_each_skip(output).items()
    }
    assert [skip for skip, lines in warnings.items() if lines] == [2]
    assert len(warnings[2]) == 1
    assert "Warning: wells W1 (ACGTACGTAC) and W3 (AGCTACGTAC)" in warnings[2][0]


def test_barcodes_the_same_past_a_skip_are_reported_for_that_skip(tmp_path: Path) -> None:
    # W1 is ACGTACGTAC: the same past base 2.
    write_inputs(tmp_path, BARCODES + "W3\tTTGTACGTAC\n")
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(fastq("ACGTACGTAC" + UMI).encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "barcode_skip 1: 100.0% of reads match a well\n" in output
    assert "barcode_skip 2: two wells have the same well barcode\n" in output
    same = "wells W1 and W3 have the same well barcode once its first 2 bases are skipped"
    assert any(same in line for line in under_each_skip(output)[2])
