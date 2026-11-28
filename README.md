# DRUG-ranger

A Python package for building DRUG-seq workflows.

The current package has a sample command for testing the install. Read processing and
counts by well are planned.

## Test the install

Clone the repo and install its development environment with [Pixi](https://pixi.sh).

```bash
pixi install --locked
pixi run --locked drug_ranger greet lab
```

The command prints `Hello, lab!`.

## Check and build the package

```bash
pixi run --locked check
pixi run --locked build
pixi run --locked docs-build
```

The package build writes a wheel and a source archive to `dist/`. The docs build writes
the site to `site/`.
