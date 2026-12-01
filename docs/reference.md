# Config and output reference

`drug_ranger run CONFIG --cores N` reads one YAML config and writes one output folder. This page
lists every config key, the input file formats, every output file and the errors the command
reports. [Get a count matrix from raw FASTQ](run.md) shows the steps in order.

## The command

```bash
drug_ranger run CONFIG [--cores N]
```

| Argument | Meaning | Default |
| --- | --- | --- |
| `CONFIG` | The path to the run config, a YAML file. | none |
| `--cores` | The most CPU cores to use at once. | `1` |

The exit code is `0` when the run finishes, `1` on a config error or when another run is using
the output folder, and Snakemake's exit code when a step fails.

## Check the well barcodes

```bash
drug_ranger check-barcodes CONFIG [--reads N]
```

| Argument | Meaning | Default |
| --- | --- | --- |
| `CONFIG` | The path to the run config, the same file that `run` takes. | none |
| `--reads` | The most reads to read from the start of each plate's read 1. | `100000` |

The command checks the config as `run` does, and on a fault it exits with code `1` before it
reads any FASTQ file. It works when the config has no `barcode_skip`. For each plate, in config
order, it prints:

- the share of reads with `N` at bases 1, 2 and 3 of read 1;
- for each `barcode_skip` from 0 to 3 that is less than `barcode_length`, the share of reads
  that match a well.

A skip is marked `(skips the N bases)`. It is the number of bases at the start of read 1 that
are `N` in more than half the reads, counted from base 1 and only within bases 1 to 3. So no
leading `N` base marks skip 0, and `N` at bases 1 and 2 but not 3 marks skip 2. When that skip
is not tested, or makes two well barcodes the same, no skip is marked.

A well counts only if at least one read matches its barcode, past the skipped bases, exactly.
A read matches a well when its well barcode, past the skipped bases, is that of such a well, or
has one base that differs from it. An `N` counts as a base that differs. A read with an `N` that
fits two wells in the barcode table does not match. A read one base from two or more such wells
matches the likeliest one, but only when it holds at least 97.5% of the total weight. Each
well's weight is the number of reads that match it exactly, times the chance that the differing
base is a sequencing error, from its base quality. The share follows STAR's default rule for
matching well barcodes, as an estimate from the reads that were read.

The match shares almost always rise as the skip grows, because fewer bases are left to
differ. So a slightly higher share at a larger skip is no reason to skip more bases.

Then, under each skip, it lists the well barcodes that would be one base apart, and any that
would be the same. A skip that makes two well barcodes the same gets no match share. The command
writes no file, and its exit code is `0`.

## Config keys

A relative path in the config is read from the folder that holds the config.

| Key | Required | Meaning |
| --- | --- | --- |
| `output` | yes | The output folder. The command makes it if it does not exist. |
| `barcodes` | yes | The barcode table. |
| `reference` | yes | The genome, as `gtf` and either `fasta` or `index`. |
| `plates` | yes | The list of plates, in the order their wells appear in the count matrix. |
| `md5` | no | The md5 file. Without it, the run logs a warning and checks no file. |
| `barcode_length` | no | The length of the well barcode, in bases. The default is `10`. |
| `umi_length` | no | The length of the UMI, in bases. The default is `10`. |
| `tail_length` | no | The length of the adaptase tail, in bases. Use `0` when read 2 has no adaptase tail. A plate can set its own. The default is `10`. |
| `barcode_skip` | no | The bases at the start of each well barcode that the run skips, in read 1 and in the barcode table. Set it when read 1 has `N` at its first bases. The default is `0`. |

### `reference`

| Key | Meaning |
| --- | --- |
| `gtf` | The gene annotation, a GTF file. Always required. |
| `fasta` | The genome, an uncompressed FASTA file. The run builds a STAR index from it and the GTF. |
| `index` | An existing STAR index folder, built with the same GTF. The run checks that the two have the same genes, then uses the index as it is. |

Give exactly one of `fasta` and `index`.

### `plates`

Each entry in `plates` has three required keys and one optional key:

| Key | Meaning |
| --- | --- |
| `label` | The plate label, such as `A`. It is the first part of each well name. Each label must be unique. |
| `read1` | The read 1 FASTQ file of the plate. |
| `read2` | The read 2 FASTQ file of the plate. |
| `tail_length` | The length of the adaptase tail on this plate, in bases. It overrides the run's `tail_length` for this plate only. |

A FASTQ file may be gzipped. The two files of one plate must either both end in `.gz` or both
be plain.

## Read layout

DRUG-ranger supports one read layout:

- Read 1 starts with the well barcode, then the UMI. The bases after the UMI are not used.
- When the sequencer gave no base at the first positions of read 1, `barcode_skip` skips that
  many bases of each well barcode, and the run matches wells on the rest. The UMI still starts
  right after the whole barcode.
- Read 2 starts with the adaptase tail. The run clips the tail and aligns the rest. A tail
  length of `0` means read 2 has no adaptase tail, as in older libraries, and nothing is
  clipped.

STAR assigns a read to a well when its well barcode matches a barcode in the table with at most
one mismatch. A read whose barcode matches no well is dropped. A read counts toward a gene only
when read 2 lies in an exon of the gene, on the gene's strand. Reads with the same well, gene and UMI count as one
molecule.

## Input file formats

### Barcode table

Two columns split by tabs or spaces: the well label, then the well barcode. There is no header
line, and blank lines are skipped. Every plate uses the same table.

- Each well label is unique.
- Each well barcode is unique.
- A well barcode has only the bases `A`, `C`, `G` and `T`.
- A well barcode is `barcode_length` bases long.
- With `barcode_skip`, the well barcodes are still unique once their first bases are skipped.

When two well barcodes differ at only one base, past any skipped bases, the run prints a warning that names both wells
and their barcodes, then carries on. A read from one of these wells with a sequencing error at
that base matches the other well's barcode exactly. So reads can cross between the two wells,
and no later step can tell. Their counts may each hold some reads from the other. Barcodes two
or more bases apart get no warning.

### md5 file

The output format of `md5sum`: one line per file, with the md5 sum, then the file name. The run
matches each FASTQ file to a line by its file name and ignores the folder part. A line for a
file that is not in the config is ignored.

## Output files

All paths are under the `output` folder.

| Path | What it holds |
| --- | --- |
| `counts.tsv` | The count matrix. |
| `qc_wells.tsv` | The QC table with one row per well. |
| `qc_plates.tsv` | The QC table with one row per plate. |
| `provenance/config.yaml` | A copy of the config, as given. |
| `provenance/versions.tsv` | The versions of DRUG-ranger and STAR. |
| `work/` | The files between steps, such as the STAR output of each plate. |
| `work/index/` | The STAR index, when the run built one from `fasta`. |
| `work/logs/` | The log of each STAR step. |
| `work/run.lock` | The lock that keeps a second run out of the folder while a run is live. |
| `.snakemake/` | Snakemake's own records of the run. |

All tables are tab-separated, with a header line.

### `counts.tsv`

The first column, `gene_id`, holds one gene ID per row for every gene in the annotation. Then
comes one column per well, named `<plate>_<well>`, such as `A_G12`. The columns are in plate
order from the config, then in barcode-table order. Each value is a number of molecules. A well
with no reads is a column of zeros.

### `qc_wells.tsv`

One row per well, in the same order as the count matrix columns. A well with no reads is a row
of zeros.

| Column | Meaning |
| --- | --- |
| `plate` | The plate label. |
| `well` | The well label. |
| `well_barcode` | The well barcode. |
| `reads` | The reads assigned to the well by their well barcode. |
| `uniquely_mapped` | The reads of the well that map to one place in the genome. |
| `assigned_to_genes` | The uniquely mapped reads that count toward a gene. |
| `molecules` | The molecules of the well, which is the sum of its count matrix column. |
| `genes_detected` | The genes with at least one molecule in the well. |

### `qc_plates.tsv`

One row per plate, in config order.

| Column | Meaning |
| --- | --- |
| `plate` | The plate label. |
| `reads` | All read pairs of the plate. |
| `valid_barcode_share` | The share of those reads with a valid well barcode, from 0 to 1. |

### `provenance/versions.tsv`

Two rows with no header: `DRUG-ranger` and its version, then `STAR` and its version.

When DRUG-ranger runs from a git clone, its version is the commit that ran, so it stays right
after a `git pull`. It reads as `git describe` prints it: the full commit, after the newest tag
once there is one, and `-dirty` at the end when a file of the clone was edited but not
committed. Otherwise it is the installed version.

## Errors

The command checks the config before any step starts. On a fault it prints every fault, one per
line, writes nothing and exits with code `1`. Each message names the entry that is wrong:

| Fault | Message |
| --- | --- |
| Two plates share a label | `duplicate plate label: B` |
| A FASTQ file is missing | `plate A: read2 not found: <path>` |
| `gtf` is missing | `reference: gtf is missing` |
| Neither `fasta` nor `index` | `reference: give fasta or index; neither is given` |
| Both `fasta` and `index` | `reference: give fasta or index, not both` |
| A reference file is missing | `reference fasta not found: <path>` |
| The barcode table is missing | `barcodes not found: <path>` |
| The barcode table has no wells | `barcodes <path> has no wells` |
| A line has the wrong column count | `barcodes <path>, line 1: expected 2 columns, found 3` |
| A well label appears twice | `barcodes <path>, line 3: duplicate well label W1` |
| A well barcode appears twice | `barcodes <path>, line 3: duplicate well barcode ACGTACGTAC` |
| Two well barcodes are the same past the skipped bases | `barcodes <path>, line 3: wells W1 and W3 have the same well barcode once its first 2 bases are skipped` |
| A barcode has another base | `barcodes <path>, line 1: well barcode ACGTNCGTAC has a base other than A, C, G or T` |
| A barcode has the wrong length | `barcodes <path>, line 1: well barcode ACGTACG has 7 bases, not 10` |
| The config is empty | `the config is empty` |
| The config is a list or a single value | `the config is not a mapping of keys to values` |
| The config is not valid YAML | `the config is not valid YAML: <details>` |
| A required key is missing | `barcodes is missing` |
| A plate entry has no `label`, `read1` or `read2` | `plate 1: read2 is missing` |
| A key is not one listed on this page | `unknown key: umi_lenght` |
| `md5` is given with no value | `md5 is empty: give the md5 file, or leave out md5` |
| A length is not a whole number above 0 | `umi_length must be a whole number above 0, not 0` |
| `barcode_skip` is not less than `barcode_length` | `barcode_skip must be less than barcode_length, 10, not 10` |
| A tail length is not a whole number of 0 or more | `plate A: tail_length must be a whole number of 0 or more, not -1` |
| The md5 file is missing | `md5 not found: <path>` |
| Only one FASTQ file of a plate is gzipped | `plate A: read1 and read2 must both be gzipped or both plain` |
| The GTF has other genes than the index | `reference: gtf <path> has other genes than STAR index <path>` |
| The index was built without a GTF | `STAR index <path> has no genes: build it with --sjdbGTFfile` |

The md5 check is the first step, and no alignment starts until it passes. It fails, names the
files and stops the run in two cases:

| Fault | Message |
| --- | --- |
| A FASTQ file has no line in the md5 file | `no entry in the md5 file for: A_R2.fastq.gz` |
| A FASTQ file has a different md5 sum | `md5 sum does not match: A_R1.fastq.gz` |
