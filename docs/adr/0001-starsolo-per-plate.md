---
search:
  exclude: true
---

# STARsolo per plate, not one FASTQ per well

Read 1 starts with a 10-base well barcode and a 10-base UMI, and read 2 holds the transcript.
STARsolo reads that layout directly, so each plate is aligned and counted in one STARsolo run,
with well barcodes matched to the barcode table allowing one mismatch. We do not split each
plate into one FASTQ per well and align each well on its own. That earlier route writes a
FASTQ for every well and loads the genome index once per well. Per-well statistics come from
STARsolo's own output instead.
