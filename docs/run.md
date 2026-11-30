# Get a count matrix from raw FASTQ

This page takes one DRUG-seq run from the sequencer's FASTQ files to a count matrix of genes by
wells. Every config key and every output file is listed in the
[config and output reference](reference.md).

## Install DRUG-ranger

DRUG-ranger runs on macOS with Apple silicon and on 64-bit Linux. You need
[Pixi](https://pixi.sh), which installs Python, Snakemake and STAR for you.

1. Clone the repo:

    ```bash
    git clone https://github.com/Kennyzhaoyh/DRUG-ranger.git
    cd DRUG-ranger
    ```

2. Install the environment from the lock file:

    ```bash
    pixi install --locked
    ```

3. Check that the command works:

    ```bash
    pixi run drug_ranger version
    ```

    The command prints the installed version.

Run every `drug_ranger` command below from the clone, through `pixi run`.

## Write the barcode table

The barcode table maps each well label to its well barcode. It has two columns split by tabs or
spaces, and no header line:

```text
A1  ACGTACGTAC
A2  TGCATGCATG
A3  GATCCTAGGA
```

Every plate in the run uses the same barcode table. Each well label and each well barcode must
appear only once. A well barcode has only the bases `A`, `C`, `G` and `T`, and it is 10 bases
long unless you set `barcode_length` in the config.

## Write the config

The config is a YAML file. This one names two plates, a barcode table, a genome to build the
STAR index from, and the md5 file from the sequencing provider:

```yaml
output: results
barcodes: barcodes.tsv
md5: md5.txt
reference:
  fasta: genome.fa
  gtf: genes.gtf
plates:
  - label: A
    read1: fastq/A_R1.fastq.gz
    read2: fastq/A_R2.fastq.gz
  - label: B
    read1: fastq/B_R1.fastq.gz
    read2: fastq/B_R2.fastq.gz
```

DRUG-ranger reads a relative path from the folder that holds the config, not from the folder
you run the command in.

If you already have a STAR index, give `index` in place of `fasta`. The index must be one built
with the GTF you give, because the count matrix takes its genes from the index. The run checks
this, and stops if the two have different genes:

```yaml
reference:
  index: star_index
  gtf: genes.gtf
```

If your files came without an md5 file, leave out `md5`. The run then logs a warning and checks
no file.

Read 2 starts with an adaptase tail of 10 bases, which the run clips before it aligns read 2.
Older library methods add no adaptase tail; for those, set `tail_length: 0`. To mix older and
current plates in one run, set `tail_length` on each plate that differs from the rest:

```yaml
plates:
  - label: A
    read1: fastq/A_R1.fastq.gz
    read2: fastq/A_R2.fastq.gz
    tail_length: 0
  - label: B
    read1: fastq/B_R1.fastq.gz
    read2: fastq/B_R2.fastq.gz
```

Here plate A has no tail, and plate B takes the default of 10 bases.

Sometimes the sequencer gives no base at the first positions of read 1, so every read 1 starts
with `N` there. Then no read matches a well, and the plate QC table shows a valid barcode share
of 0. To check before you run, give the config to `check-barcodes`:

```bash
pixi run drug_ranger check-barcodes run1/config.yaml
```

It reads the first 100,000 reads of read 1 for each plate. It prints the share of reads with
`N` at bases 1, 2 and 3. Then, for each `barcode_skip` from 0 to 3, it prints the share of reads
that would match a well. It marks the skip that skips the bases that are `N` in more than half
the reads, counted from base 1. When no read starts with `N`, it marks skip 0. It also lists any
well barcodes that each skip brings within one base of each other, or makes the same. It only
reports: it writes no file and does not change the config.

The match shares almost always rise as the skip grows. So a slightly higher share at a larger
skip is no reason to skip more bases. Set `barcode_skip` to the marked skip, here for `NN` at
bases 1 and 2:

```yaml
barcode_skip: 2
```

The barcode table still holds whole barcodes. The run skips their first bases and matches wells
on the rest.

## Run it

Give the config and the number of CPU cores to use:

```bash
pixi run drug_ranger run run1/config.yaml --cores 8
```

The command first reads the config and checks it. If anything is wrong, it lists every fault,
one per line, and stops before it writes anything. Next it checks the md5 sums, so a damaged
download stops the run before any alignment. After that it aligns and counts each plate.

When the run finishes, the count matrix is in `counts.tsv` in the output folder. The QC tables
and a record of how the matrix was made are next to it.

## Resume a stopped run

To resume a run that stopped, run the same command again. Snakemake, the workflow engine that
DRUG-ranger starts, reuses every step that finished and runs only the rest. This works even if
the run was killed, for example by a cluster time limit. A step that was cut off part way runs
again from its start.

Only one run at a time can use an output folder. If you start a second run while the first is
still going, the second stops at once and says that another run is using the folder.

A run that built its own STAR index keeps it in `work/index` under the output folder. To use
that index in a later run, give its path as `index` in the later run's config.

## Run it on a cluster

The whole run is one process, so you submit it as one ordinary batch job. DRUG-ranger needs no
cluster setup of its own.

1. Clone the repo and run `pixi install --locked` on a machine that has internet access and the
   same file system as the compute nodes. Compute nodes often have no internet access.

2. Write a job script. This one is for Slurm. Other schedulers take the same three requests:
   CPU cores, memory and time.

    ```bash
    #!/bin/bash
    #SBATCH --job-name=drug-ranger
    #SBATCH --cpus-per-task=16
    #SBATCH --mem=64G
    #SBATCH --time=24:00:00

    pixi run drug_ranger run run1/config.yaml --cores "$SLURM_CPUS_PER_TASK"
    ```

    Set the three requests to fit your run. STAR loads the whole genome index into memory, so
    ask for more memory than the index takes on disk.

3. Submit the script from the clone:

    ```bash
    sbatch run1.sbatch
    ```

If a step fails, fix the cause and submit the same script again. The new job resumes the run.
