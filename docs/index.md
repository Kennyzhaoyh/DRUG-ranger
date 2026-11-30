# DRUG-ranger

From raw DRUG-seq FASTQ to a gene-by-well count matrix, with STARsolo

DRUG-seq measures gene activity in every well of a plate of cells with one sequencing run. A
FASTQ file is the text file the sequencer writes for that run, with one read per record.
DRUG-ranger gives each read to its well, finds where it lies in the genome, and counts the
molecules per gene in each well. STARsolo is the part of the aligner STAR that does the counting.

```text
 you bring                                   you get

 FASTQ pair for each plate  --+
 barcode table                +--> drug_ranger run --+--> counts.tsv
 reference: genome and GTF  --+                      +--> qc_wells.tsv
                                                     +--> qc_plates.tsv
```

The GTF file lists where each gene sits in the genome. The barcode table says which well
barcode belongs to which well. QC means quality control.

## Install DRUG-ranger

You need [Pixi](https://pixi.sh), which installs Python, Snakemake and STAR for you. DRUG-ranger
runs on macOS with Apple silicon and on 64-bit Linux.

```bash
git clone https://github.com/Kennyzhaoyh/DRUG-ranger.git
cd DRUG-ranger
pixi install --locked
pixi run drug_ranger version
```

The last command prints the installed version. Run every `drug_ranger` command from the clone,
through `pixi run`.

## Count your first run

1. Write the barcode table and a config. The config names the output folder, the barcode table,
   the reference and each plate's FASTQ pair:

    ```yaml
    output: results
    barcodes: barcodes.tsv
    reference:
      fasta: genome.fa
      gtf: genes.gtf
    plates:
      - label: A
        read1: A_R1.fastq.gz
        read2: A_R2.fastq.gz
    ```

    The guide shows [the barcode table](run.md#write-the-barcode-table) and
    [every config option](run.md#write-the-config).

2. Check the well barcodes before you run:

    ```bash
    pixi run drug_ranger check-barcodes config.yaml
    ```

    The command reads the first reads of each plate and prints what each `barcode_skip` would
    give. It changes nothing. To read its report and set `barcode_skip`, follow the
    [guide's config section](run.md#write-the-config).

3. Run it. Set `--cores` to the number of CPU cores to use:

    ```bash
    pixi run drug_ranger run config.yaml --cores 8
    ```

    If the run stops, run the same command again. It reuses the steps that finished.

## Read the output

All files are in the `output` folder of the config. Every table is tab-separated.

| File | What it holds |
| --- | --- |
| `counts.tsv` | The count matrix: one row per gene, one column per well, in molecules. |
| `qc_wells.tsv` | One row per well, with its reads, molecules and genes detected. |
| `qc_plates.tsv` | One row per plate, with its reads and the share with a valid well barcode. |
| `provenance/` | A copy of the config and the versions of DRUG-ranger and STAR. |

The reference lists [every column of every output file](reference.md#output-files).

## Run it on a cluster

The whole run is one process, so you submit it as one ordinary batch job. The guide has a job
script for Slurm and says what to request:
[Run it on a cluster](run.md#run-it-on-a-cluster).

## Let a coding agent run it

The repo holds a `drug-ranger` skill, which teaches a coding agent to run DRUG-ranger for you.
To install it for your own agent in all your projects, run this from the clone:

```bash
pixi run python skills/install.py --target claude --user
```

To install it in another project, give that project's folder as `--root`:

```bash
pixi run python skills/install.py --target claude --root /path/to/your/project
```

`--target` also takes `agents`, `codex`, `gemini` and `all`. Add `--dry-run` to see what the
command would do first. The install makes links to the clone, so keep the clone where it is.

## Read more

- [Get a count matrix from raw FASTQ](run.md) takes one run from start to end.
- The [config and output reference](reference.md) lists every config key, output column and
  error message.
- The [API reference](api.md) documents each command, built from the code.
