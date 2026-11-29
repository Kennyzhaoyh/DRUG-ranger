# DRUG-ranger

A Python package for building DRUG-seq workflows.

`drug_ranger run` takes each plate's FASTQ pair to one count matrix of genes by wells.

## Test the install

Clone the repo and install its development environment with [Pixi](https://pixi.sh).

```bash
pixi install --locked
pixi run --locked drug_ranger version
```

The command prints the installed version.

## Run it

Write a config that names the output folder, the barcode table, the reference and each
plate's FASTQ pair:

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

Then run it:

```bash
pixi run --locked drug_ranger run config.yaml --cores 8
```

The count matrix is in `results/counts.tsv`. The guide
[Get a count matrix from raw FASTQ](docs/run.md) covers the config, the outputs and running
on a cluster.

## Check and build the package

```bash
pixi run --locked check
pixi run --locked build
pixi run --locked docs-build
```

The package build writes a wheel and a source archive to `dist/`. The docs build writes
the site to `site/`.
