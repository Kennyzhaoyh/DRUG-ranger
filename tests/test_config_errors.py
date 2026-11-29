"""`drug_ranger run` stops on a config error before any step starts, and names the entry."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from drug_ranger.cli import app
from runs import CONFIG, write_run

BARCODES = "W1\tACGTACGTAC\nW2\tTGCATGCATG\n"
PLATE = CONFIG["plates"][0]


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


def run(config: Path) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["run", str(config)])
    return result.exit_code, result.output


def test_a_missing_fastq_fails_naming_the_file(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    config = write_run(tmp_path)
    (tmp_path / "A_R2.fastq.gz").unlink()

    code, output = run(config)

    assert code != 0
    assert "A_R2.fastq.gz" in output
    assert not (tmp_path / "out").exists()


def test_a_duplicate_plate_label_fails_naming_the_label(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    plates = [{"label": x, "read1": f"{x}_R1.fastq.gz", "read2": f"{x}_R2.fastq.gz"} for x in "BAB"]
    config = write_run(tmp_path, {**CONFIG, "plates": plates})

    code, output = run(config)

    assert code != 0
    assert "duplicate plate label: B" in output
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("w3", "skip"), [("ACGTACGTAA", {}), ("TTGTACGTAA", {"barcode_skip": 2})], ids=["whole", "skip"]
)
def test_two_barcodes_one_base_apart_warn_naming_both_wells(
    tmp_path: Path, w3: str, skip: dict[str, int]
) -> None:
    write_inputs(tmp_path, BARCODES + f"W3\t{w3}\n")
    config = write_run(tmp_path, {**CONFIG, "md5": "nowhere.txt", **skip})

    code, output = run(config)

    assert code != 0
    warnings = [line for line in output.splitlines() if line.startswith("Warning:")]
    assert len(warnings) == 1
    assert "W1 (ACGTACGTAC)" in warnings[0]
    assert f"W3 ({w3})" in warnings[0]


def reference(**files: str) -> dict[str, object]:
    return {**CONFIG, "reference": files}


@pytest.mark.parametrize(
    ("barcodes", "config", "message"),
    [
        ("W1\tACGTACGTAC\tX\n", CONFIG, "line 1: expected 2 columns, found 3"),
        (BARCODES + "W1\tGATCCTAGGA\n", CONFIG, "line 3: duplicate well label W1"),
        (BARCODES + "W3\tACGTACGTAC\n", CONFIG, "line 3: duplicate well barcode ACGTACGTAC"),
        ("W1\tACGTNCGTAC\n", CONFIG, "line 1: well barcode ACGTNCGTAC has a base"),
        ("W1\tACGTACG\n", CONFIG, "line 1: well barcode ACGTACG has 7 bases"),
        (BARCODES, reference(gtf="genes.gtf"), "reference: give fasta or index; neither is given"),
        (
            BARCODES,
            reference(fasta="genome.fa", gtf="genes.gtf", index="index"),
            "reference: give fasta or index, not both",
        ),
        (BARCODES, reference(index="index"), "reference: gtf is missing"),
        (BARCODES, reference(index="nowhere", gtf="genes.gtf"), "reference index not found"),
        (BARCODES, None, "the config is empty"),
        (BARCODES, ["output"], "the config is not a mapping of keys to values"),
        (BARCODES, "output: [out", "the config is not valid YAML"),
        (
            BARCODES,
            {key: value for key, value in CONFIG.items() if key != "barcodes"},
            "barcodes is missing",
        ),
        (
            BARCODES,
            {**CONFIG, "plates": [{"label": "A", "read1": "A_R1.fastq.gz"}]},
            "plate 1: read2 is missing",
        ),
        (BARCODES, {**CONFIG, "md5": None}, "md5 is empty: give the md5 file, or leave out md5"),
        (BARCODES, {**CONFIG, "umi_lenght": 12}, "unknown key: umi_lenght"),
        (
            BARCODES,
            {**CONFIG, "plates": [{**PLATE, "tail_lenght": 0}]},
            "plate A: unknown key: tail_lenght",
        ),
        (
            BARCODES,
            {**CONFIG, "umi_length": 0},
            "umi_length must be a whole number of 1 or more, not 0",
        ),
        (
            BARCODES,
            {**CONFIG, "tail_length": "ten"},
            "tail_length must be a whole number of 0 or more, not ten",
        ),
        (
            BARCODES,
            {**CONFIG, "plates": [{**PLATE, "tail_length": -1}]},
            "plate A: tail_length must be a whole number of 0 or more, not -1",
        ),
        (
            BARCODES,
            {**CONFIG, "barcode_skip": -1},
            "barcode_skip must be a whole number of 0 or more, not -1",
        ),
        (
            BARCODES,
            {**CONFIG, "barcode_skip": 10},
            "barcode_skip must be less than barcode_length, 10, not 10",
        ),
        (
            BARCODES + "W3\tTTGTACGTAC\n",
            {**CONFIG, "barcode_skip": 2},
            "line 3: wells W1 and W3 have the same well barcode once its first 2 bases are skipped",
        ),
        (BARCODES, {**CONFIG, "md5": "nowhere.txt"}, "md5 not found: "),
        (
            BARCODES,
            {**CONFIG, "plates": [{**PLATE, "read2": "A_R2.fastq"}]},
            "plate A: read1 and read2 must both be gzipped or both plain",
        ),
        (
            BARCODES,
            reference(index="index", gtf="genes.gtf"),
            "genes.gtf has other genes than STAR index ",
        ),
    ],
    ids=[
        "column count",
        "duplicate well label",
        "duplicate barcode",
        "non-ACGT base",
        "wrong length",
        "no fasta or index",
        "fasta and index",
        "no gtf",
        "missing index",
        "empty config",
        "not a mapping",
        "not YAML",
        "missing key",
        "missing plate key",
        "md5 null",
        "unknown key",
        "unknown plate key",
        "zero length",
        "length not a number",
        "negative plate tail length",
        "negative barcode skip",
        "barcode skip not less than length",
        "duplicate barcode once skipped",
        "missing md5 file",
        "one read gzipped",
        "gtf not the index's",
    ],
)
def test_a_config_fault_fails_naming_the_entry(
    tmp_path: Path, barcodes: str, config: object, message: str
) -> None:
    write_inputs(tmp_path, barcodes)
    path = write_run(tmp_path, config)

    code, output = run(path)

    assert code != 0
    assert message in output
    assert not (tmp_path / "out").exists()
