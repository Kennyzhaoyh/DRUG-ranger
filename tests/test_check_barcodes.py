"""`drug_ranger check-barcodes` reports, per plate, the `N` share and each skip's match share."""

import gzip
from pathlib import Path

from typer.testing import CliRunner

from drug_ranger.cli import app
from runs import BARCODES, CONFIG, write_inputs, write_run

#: A 10-base UMI, for after the well barcode of each read 1.
UMI = "GGGGGCCCCC"


def fastq(*sequences: str) -> str:
    """Read 1 records with these sequences."""
    return "".join(f"@r{n}\n{seq}\n+\n{'I' * len(seq)}\n" for n, seq in enumerate(sequences))


def check(config: Path, *options: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["check-barcodes", str(config), *options])
    return result.exit_code, result.output


def test_shares_match_a_hand_count_and_skip_2_is_marked(tmp_path: Path) -> None:
    # W3 is one base from W2 past base 2. No read matches W4 exactly.
    write_inputs(tmp_path, BARCODES + "W3\tAACATGCATC\nW4\tCCTTGGAACC\n")
    reads = fastq(
        "NN" + "GTACGTAC" + UMI,  # W1 past base 2
        "NN" + "CATGCATG" + UMI,  # W2 past base 2
        "NN" + "CATGCATC" + UMI,  # W3 past base 2
        "NN" + "CATGCATN" + UMI,  # an N, one base off both W2 and W3
        "NN" + "CATCCATG" + UMI,  # W2, one base off at base 6
        "NN" + "TTGGAACA" + UMI,  # W4, one base off at base 10
        "NN" + "GTAGGTCC" + UMI,  # W1, two bases off
        "NA" + "GTACGTAC" + UMI,  # W1 past base 2, one base off at base 2
    )
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(reads.encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "Plate A, first 8 reads of read 1" in output
    assert "N at base 1: 100.0%" in output
    assert "N at base 2: 87.5%" in output
    assert "N at base 3: 0.0%" in output
    # No read matches a well exactly past base 1, so none matches at all.
    assert "barcode_skip 0: 0.0% of reads match a well\n" in output
    assert "barcode_skip 1: 0.0% of reads match a well\n" in output
    assert "barcode_skip 2: 62.5% of reads match a well (skips the N bases)\n" in output
    assert "barcode_skip 3: 62.5% of reads match a well\n" in output


def test_reads_with_no_leading_n_mark_skip_0_over_a_higher_share(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    reads = fastq(
        "ACGTACGTAC" + UMI,  # W1
        "GGGTACGTAC" + UMI,  # W1, two bases off, but one base off past base 1
    )
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(reads.encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "barcode_skip 0: 50.0% of reads match a well (skips the N bases)\n" in output
    assert "barcode_skip 1: 100.0% of reads match a well\n" in output


def test_a_read_with_an_n_one_base_from_two_wells_does_not_match(tmp_path: Path) -> None:
    # W3 is one base from W1, and no read matches it exactly.
    write_inputs(tmp_path, BARCODES + "W3\tACGTACGTAA\n")
    reads = fastq(
        "ACGTACGTAC" + UMI,  # W1
        "ACGTACGTAN" + UMI,  # an N, one base off both W1 and W3
    )
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(reads.encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "barcode_skip 0: 50.0% of reads match a well (skips the N bases)\n" in output


def test_a_read_one_base_from_two_wells_matches_only_when_its_qualities_pick_one(
    tmp_path: Path,
) -> None:
    # W4 is two bases from W1, at bases 9 and 10.
    write_inputs(tmp_path, BARCODES + "W4\tACGTACGTGG\n")
    high, low = "I", "#"  # base qualities 40 and 2
    records = [
        ("ACGTACGTAC", high * 10),  # W1
        ("ACGTACGTGG", high * 10),  # W4
        ("ACGTACGTGC", high * 8 + low + high),  # one base off both, likely an error at base 9: W1
        ("ACGTACGTGC", high * 10),  # one base off both, either base as likely an error: none
    ]
    reads = "".join(
        f"@r{n}\n{barcode}{UMI}\n+\n{quality}{high * len(UMI)}\n"
        for n, (barcode, quality) in enumerate(records)
    )
    (tmp_path / "A_R1.fastq.gz").write_bytes(gzip.compress(reads.encode()))
    config = write_run(tmp_path)

    code, output = check(config)

    assert code == 0
    assert "barcode_skip 0: 75.0% of reads match a well (skips the N bases)\n" in output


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
