---
name: drug-ranger
description: Use DRUG-ranger to turn DRUG-seq FASTQ files into a gene-by-well count matrix. Use when the user has DRUG-seq plates to count, needs to write the barcode table or config, set barcode_skip, run locally or on Slurm, read the outputs, resume a run, or fix a DRUG-ranger error.
---

# Use DRUG-ranger

DRUG-ranger runs STARsolo on each plate of one DRUG-seq run and merges the plates into
`counts.tsv`. Run every command from the clone, through `pixi run`. The docs site is the source
of truth for keys, outputs and errors:
[guide](https://kennyzhaoyh.github.io/DRUG-ranger/run/),
[reference](https://kennyzhaoyh.github.io/DRUG-ranger/reference/).

Ask the user for what only they know: the FASTQ pairs per plate, the barcode table, the genome
(FASTA and GTF, or a STAR index built with that GTF), the md5 file, and the library method of
each plate.

## Steps

1. **Install.** Clone <https://github.com/Kennyzhaoyh/DRUG-ranger>, then `pixi install --locked`
   in the clone. Done when `pixi run drug_ranger version` prints a version. Use pixi only.

2. **Write the barcode table.** Two columns, well label then well barcode, no header. See
   [barcode table](https://kennyzhaoyh.github.io/DRUG-ranger/reference/#barcode-table).

3. **Write the config.** A YAML file; a relative path is read from the config's folder, not the
   shell's. Keys: [config keys](https://kennyzhaoyh.github.io/DRUG-ranger/reference/#config-keys).
   Set `tail_length: 0` for each plate of an older library method; ask the user which plates.
   Done when the config has `output`, `barcodes`, `reference` and `plates`.

4. **Set `barcode_skip`.** Run
   `pixi run drug_ranger check-barcodes CONFIG`. It only reports and writes nothing. To read the
   report and choose `barcode_skip`, follow the guide's
   [barcode_skip section](https://kennyzhaoyh.github.io/DRUG-ranger/run/#write-the-config); the
   report's fields are in the
   [reference](https://kennyzhaoyh.github.io/DRUG-ranger/reference/#check-the-well-barcodes).
   Show the user the report and the skip you would set, then write it into the config. Done when
   the config holds the `barcode_skip` the user agreed.

5. **Run it.**
   - Locally: `pixi run drug_ranger run CONFIG --cores N`.
   - On a cluster the run is one process, so submit one batch job whose script holds that same
     command, with `--cores "$SLURM_CPUS_PER_TASK"`. Compute nodes often have no internet: finish
     `pixi install --locked` first, on a machine with internet and the same file system. Size
     CPU, memory and time to the run; memory must exceed the STAR index size. The job script
     example is in the
     [guide](https://kennyzhaoyh.github.io/DRUG-ranger/run/#run-it-on-a-cluster). Submit only
     with the user's yes.

   A config fault is listed in full and stops the run before it writes anything. The md5 check
   comes first, and no alignment starts until it passes.

6. **Read the outputs.** Under the `output` folder: `counts.tsv`, `qc_wells.tsv`,
   `qc_plates.tsv`, `provenance/`. Columns and meanings are in the
   [output files](https://kennyzhaoyh.github.io/DRUG-ranger/reference/#output-files)
   reference. First check `valid_barcode_share` in `qc_plates.tsv` for each plate. Report the
   numbers you read, and keep interpretation separate.

7. **Resume a stopped run.** Run the same command again, or submit the same job script. Finished
   steps are reused, and a step cut off part way restarts.

## Common faults

| Symptom | Cause and fix |
| --- | --- |
| `valid_barcode_share` is 0 | `N` at the start of read 1: redo step 4. |
| Config error list, exit 1 | Fix every line named, then rerun. Messages are in [errors](https://kennyzhaoyh.github.io/DRUG-ranger/reference/#errors). |
| "another run is using the folder" | A live run holds the folder. Wait for it, or use another `output`. |
| GTF has other genes than the index | Rebuild the index with that GTF, or give `fasta` and let the run build it. |
| md5 mismatch or missing entry | A download is damaged or the md5 file lacks a FASTQ file. Fetch the file again. |
| A plate comes from an older library method | Read 2 has no adaptase tail: set `tail_length: 0` for that plate. |
| Job killed by a time limit | Resubmit the same script (step 7). |
