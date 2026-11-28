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

## Check and build the package

```bash
pixi run --locked check
pixi run --locked build
pixi run --locked docs-build
```

The package build writes a wheel and a source archive to `dist/`. The docs build writes
the site to `site/`.
