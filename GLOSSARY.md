# Glossary

DRUG-ranger turns the paired-end FASTQ files of one DRUG-seq run into a single count matrix of
genes by wells.

## Glossary

**Plate**:
One plate of wells, sequenced under its own Illumina index, so it arrives as its own read 1 and
read 2 FASTQ pair. Each plate has a label, such as `A`.
_Avoid_: index, library, sample

**Well**:
One position on a plate, named by the plate label and the well label, such as `A_G12`. A well is
one column of the count matrix.
_Avoid_: sample, cell

**Well barcode**:
The 10 bases at the start of read 1 that say which well a read came from. Every plate uses the
same set of well barcodes. When the sequencer gives no base at the first positions of read 1,
the run can skip that many bases at the start of every well barcode and match on the rest.
_Avoid_: index, cell barcode

**Matched barcode**:
The part of a well barcode left once the run skips its first bases. Reads are matched to wells
on this part, and STARsolo names each well by it. With no bases skipped, it is the whole well
barcode.
_Avoid_: trimmed barcode, cell barcode, CB

**Barcode table**:
The two-column file that maps each well label to its well barcode.
_Avoid_: whitelist, sample sheet

**Barcode set**:
The well barcodes a plate was made with, such as the old 96-well set or the new 384-well set.
A barcode table writes one barcode set down.
_Avoid_: barcode version, barcode kit

**UMI**:
The 10 random bases after the well barcode on read 1. Reads with the same well, gene and UMI
come from one molecule.
_Avoid_: molecular barcode

**Read 1**:
The read that carries the well barcode, the UMI, then poly(T) and 3′ transcript sequence. It is
never part of a well name.
_Avoid_: `R1` as a well-name suffix

**Read 2**:
The read from the other end of the same 3′ fragment, which holds the transcript sequence that is
aligned.

**Adaptase tail**:
The bases that the adaptase adds to the start of read 2 during library preparation. They are not
transcript sequence. Some library methods add none, and then its length is 0.
_Avoid_: low-complexity prefix

**Library method**:
The protocol a plate's library was built with. It sets whether read 2 starts with an adaptase
tail. An old library method adds none; a current one does. It is separate from the barcode set.
_Avoid_: old DRUG-seq, protocol version

**Count matrix**:
The table of molecule counts, after UMI deduplication, with genes as rows and wells as columns.
_Avoid_: expression matrix

**STAR index**:
The folder of genome files that the STAR aligner reads, built from a genome FASTA and a GTF. It
holds the genes the count matrix has rows for. It has nothing to do with the Illumina index
that sets the plates apart, which this glossary calls a plate.
_Avoid_: index, genome index, reference
