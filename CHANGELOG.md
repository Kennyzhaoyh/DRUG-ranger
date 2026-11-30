# Changelog

Every change worth knowing about, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Version numbers are CalVer tags
of the form `vYYYY.M.PATCH`, and the tag is where the version comes from — nothing here
sets one.

## [Unreleased]

### Added

- The `check-barcodes` command, which shows how many reads match a well at each `barcode_skip`.
- A skill for coding agents that run DRUG-ranger for their users.

### Changed

- The README is rewritten as the front page for people who use DRUG-ranger.
- The home page of the docs site is rewritten for people who use DRUG-ranger, and the README
  links to the site.
- The command that installs the skill now runs through `pixi run`, because many machines have no
  `python` command.
- The repo description in `AGENTS.md` and the package description now say what DRUG-ranger does.

## [v2026.11.0] - 2026-11-29

The first release.

### Added

- The `drug_ranger run` command, which takes the raw FASTQ files of a run to one count matrix of
  genes by wells. One STARsolo run aligns and counts each plate.
- Counts are molecules after UMI deduplication. A well barcode with one error still matches its well.
- A check of the md5 sums before any alignment, and a check of the config that lists every fault
  before any step starts.
- A STAR index built from a FASTA and a GTF, or an existing index checked against the GTF.
- A QC table per well and per plate, and a record of the config and versions of each run.
- A run that stopped resumes when the same command runs again. A second run on the same output
  folder is refused.
- A tail length per plate, with 0 for older library methods that add no adaptase tail.
- A warning when two well barcodes are one base apart.
- `barcode_skip`, which skips the first bases of every well barcode when read 1 starts with `N`.
- A guide to the install, config and cluster use, and a reference of every key and output file.

[Unreleased]: https://github.com/Kennyzhaoyh/DRUG-ranger/compare/v2026.11.0...HEAD
[v2026.11.0]: https://github.com/Kennyzhaoyh/DRUG-ranger/releases/tag/v2026.11.0
