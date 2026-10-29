"""Stand-ins for the Step 0 predictor runners' unit tests (T549, T550): the one process they replace is the predictor's own.

**The tools' outputs here are written by hand, in the formats the real tools write** (read from real runs of geneML 1.3.2 and Tiberius v2.0.9 on
2026-10-29): a fake ``geneml`` or ``tiberius`` command in a fake helper environment writes the files a test prepared, so the unit tier exercises
FunSuite's side of the contract (the command line, the environment, the time limit, the log facts, the normalised copy, the candidates) without a
model. The real tools run only in the integration tier.

:func:`make_sequence` builds an input with known genes (a plus-strand and a minus-strand gene with one intron each) so a test can check that the
candidates translate to the proteins the stand-in reports.
"""

from __future__ import annotations

import json
import random
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from Bio.Seq import Seq

#: The fake command: it reads ``$FAKE_PREDICTOR_SCENARIO`` (a JSON file the test wrote) and writes what it says to the paths of its arguments.
FAKE_COMMAND = '''#!{python}
import json, os, sys, time
scenario = json.loads(open(os.environ["FAKE_PREDICTOR_SCENARIO"]).read())
tool = scenario["tool"]
calls = scenario.get("calls")
if calls:
    with open(calls, "a") as handle:
        handle.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "env": {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k in ("PATH", "PYTHONPATH", "PYTHONHOME", "TMPDIR")}}}}) + "\\n")
if scenario.get("sleep"):
    time.sleep(scenario["sleep"])
sys.stdout.write(scenario.get("console", ""))
sys.stderr.write(scenario.get("stderr", ""))
argv = sys.argv[1:]
def option(name):
    return argv[argv.index(name) + 1] if name in argv else None
for key, flag in (("gff3", "-o"), ("faa", "-p"), ("fna", "-g")):
    path = option(flag)
    if scenario.get(key) is not None and path:
        with open(path, "w") as handle:
            handle.write(scenario[key])
if scenario.get("log") is not None and option("-o"):
    with open(os.path.splitext(option("-o"))[0] + ".log", "w") as handle:
        handle.write(scenario["log"])
sys.exit(scenario.get("exit", 0))
'''


def fake_geneml_environment(root: Path) -> Path:
    """A helper environment holding a fake ``geneml`` command (and an empty ``python`` file the runner looks beside). Returns the prefix."""
    bin_dir = root / "env-geneml" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "python").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "python").chmod((bin_dir / "python").stat().st_mode | stat.S_IXUSR)
    command = bin_dir / "geneml"
    command.write_text(FAKE_COMMAND.format(python=sys.executable))
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return root / "env-geneml"


def write_scenario(path: Path, **scenario: object) -> Path:
    path.write_text(json.dumps(scenario), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------------------
# An input with known genes
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KnownGene:
    """A gene built into :func:`make_sequence`: its strand, CDS parts (1-based inclusive, ascending) and protein."""

    name: str
    strand: int
    segments: tuple[tuple[int, int], ...]
    protein: str


def _random_dna(rng: random.Random, length: int) -> str:
    return "".join(rng.choice("ACGT") for _ in range(length))


def _coding(rng: random.Random, codons: int) -> str:
    """``codons`` sense codons, none a stop codon."""
    stops = {"TAA", "TAG", "TGA"}
    out = []
    while len(out) < codons:
        codon = _random_dna(rng, 3)
        if codon not in stops:
            out.append(codon)
    return "".join(out)


def make_sequence(seed: int = 7, length: int = 3000) -> tuple[str, list[KnownGene]]:
    """A ``length`` bp sequence with two genes of two exons each, one on each strand, and the facts of both.

    The plus-strand gene is ``ATG`` + 60 codons, a GT..AG intron, 50 codons and a TAA; the minus-strand gene is built the same way with other
    lengths and placed as its reverse complement. The first exon of the plus gene has a length that is not a multiple of three, so the second
    segment's phase is not 0 (GFF3 phase: bases to skip at the start of the segment to reach a codon boundary).
    """
    rng = random.Random(seed)
    sequence = list(_random_dna(rng, length))

    def gene(first_codons: int, second_codons: int, shift: int) -> tuple[str, int, str]:
        first = "ATG" + _coding(rng, first_codons) + _random_dna(rng, shift)  # shift (1 or 2) extra bases before the intron
        intron = "GTAAGT" + _random_dna(rng, 40) + "TTTCAG"
        rest = _coding(rng, second_codons)
        second = _random_dna(rng, 3 - shift) + rest + "TAA"
        cds = first + second
        protein = str(Seq(cds).translate(table=1))[:-1]
        assert str(Seq(cds).translate(table=1)).endswith("*") and "*" not in protein
        return first + intron + second, len(first), protein

    plus, plus_first, plus_protein = gene(60, 50, 1)
    plus_start = 301
    sequence[plus_start - 1 : plus_start - 1 + len(plus)] = list(plus)
    # the intron is 6 + 40 + 6 = 52 bases: the second exon starts after it
    plus_segments = (
        (plus_start, plus_start + plus_first - 1),
        (plus_start + plus_first + 52, plus_start + len(plus) - 1),
    )

    minus, minus_first, minus_protein = gene(40, 30, 2)
    minus_start = 1801
    block = str(Seq(minus).reverse_complement())
    sequence[minus_start - 1 : minus_start - 1 + len(block)] = list(block)
    # on the minus strand the transcript's first exon is at the high coordinates
    end = minus_start + len(block) - 1
    minus_segments = (
        (minus_start, end - minus_first - 52),
        (end - minus_first + 1, end),
    )
    joined = "".join(sequence)
    return joined, [
        KnownGene("plus", 1, plus_segments, plus_protein),
        KnownGene("minus", -1, minus_segments, minus_protein),
    ]


def translate_segments(sequence: str, strand: int, segments: list[tuple[int, int]]) -> str:
    """The protein of a CDS given as 1-based inclusive ``segments`` on ``sequence`` (standard code, stop removed), derived here and not by the
    code under test."""
    parts = [sequence[start - 1 : end] for start, end in sorted(segments)]
    cds = "".join(parts)
    if strand == -1:
        cds = str(Seq(cds).reverse_complement())
    protein = str(Seq(cds).translate(table=1))
    return protein[:-1] if protein.endswith("*") else protein


# ---------------------------------------------------------------------------------------------
# geneML's files, in the format of the real tool (geneML 1.3.2, read on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The parameter block geneML logs at the start of a run (verbatim from a real run on a 60 kb fragment, two cores).
PARAMETER_BLOCK = """[paths]
  inpath = {inpath}
  outpath = geneml.gff3
  basepath = geneml
  contigs_filter = None

[model]
  model_path = None
  context_length = 800

[gene_calling]
  strand = both
  max_transcripts = 5
  allow_opposite_strand_overlaps = True
  gene_candidates = 5000
  mask_repeats = False
  mask_repeats_min_len = None

[thresholds]
  dynamic_scoring = True
  min_gene_score = 0.5
  min_exon_size = 1
  max_exon_size = 30000
  min_intron_size = 10
  max_intron_size = 400
  intron_penalty = 0.0
  cds_start_min_score = 0.01
  cds_end_min_score = 0.01
  exon_start_min_score = 0.01
  exon_end_min_score = 0.01

[outputs]
  output_segs = False
  output_genes = geneml.fna
  output_proteins = geneml.faa
  gene_id_prefix = None

[runtime]
  num_cores = {cores}

[logging]
  debug = False
  verbose = False

[internal_limits]
  single_recurse_max_num_ops = 100000
  recurse_region_max_num_ops = 200000
"""

SMALL_INPUT_WARNING = (
    "Input sequence is too small ({length} bp) for dynamic scoring. Using fixed threshold of 0.50 instead. "
    "Consider specifying a custom threshold with --min-gene-score."
)
DYNAMIC_LINE = "Dynamic threshold calculated: {value} (based on {loci} gene loci)"
FEW_LOCI_LINE = "Insufficient gene loci ({loci}) for dynamic scoring, using fallback threshold of 0.5"
NO_PEAKS_LINE = "No clear multimodal distribution found (peaks: 1, valleys: 0), using fallback threshold of 0.5"
NO_VALLEY_LINE = (
    "No local minimum found between the two most prominent peaks in range [0.20, 0.80], using fallback threshold of 0.5"
)


def geneml_log(
    *,
    threshold_lines: tuple[tuple[str, str], ...] = (),
    transcripts: int | None = 0,
    genes: int | None = 0,
    version: str | None = "1.3.2",
    finished: bool = True,
    cores: int = 1,
    inpath: str = "input.fa",
) -> str:
    """geneML's log: ``(level, message)`` threshold lines in the format of the real tool, the totals and the closing line."""
    stamp = "29/10 21:24:48"

    def line(level: str, message: str) -> str:
        return f"{level:<8} {stamp}   {message}\n"

    out = ""
    if version is not None:
        out += line("INFO", f"Running geneML version {version}")
    out += line("INFO", f"Command line: {inpath} -o geneml.gff3 -p geneml.faa -g geneml.fna -c {cores}")
    out += line("INFO", "Parameters:\n" + PARAMETER_BLOCK.format(inpath=inpath, cores=cores))
    for level, message in threshold_lines:
        out += line(level, message)
    out += line("INFO", "Finished processing all contigs")
    if transcripts is not None:
        out += line("INFO", f"Total predicted transcripts: {transcripts}")
    if genes is not None:
        out += line("INFO", f"Total predicted genes: {genes} (1.00 transcripts per gene)")
    out += line("INFO", "Average gene score: 0.600")
    if finished:
        out += line("INFO", f"Finished processing {inpath}, 0.0MB, in 0.25 minutes")
    return out


def geneml_gff3(seqid: str, length: int, genes: list[KnownGene], *, variants: tuple[str, ...] = ("PRIMARY",)) -> str:
    """geneML's GFF3 for ``genes`` in the format of the real tool: the reserved ``TranscriptVariant`` attribute and a distinct ``ID`` on every CDS
    line, minus-strand lines in transcript order. The first variant of each gene covers all its segments; a further variant (if any) drops the
    last segment."""
    rows = ["##gff-version 3.1.26", "##geneml-mean-gene-score 0.600", f"##sequence-region {seqid} 1 {length}"]
    for index, gene in enumerate(genes, start=1):
        gene_id = f"GML{index:06d}"
        strand = "+" if gene.strand == 1 else "-"
        start, end = gene.segments[0][0], gene.segments[-1][1]
        rows.append("\t".join([seqid, "geneML", "gene", str(start), str(end), "0.700", strand, ".", f"ID={gene_id}"]))
        for number, variant in enumerate(variants, start=1):
            segments = list(gene.segments) if number == 1 else list(gene.segments)[:-1]
            transcript = f"{gene_id}_mRNA{number}"
            low, high = segments[0][0], segments[-1][1]
            rows.append(
                "\t".join(
                    [seqid, "geneML", "mRNA", str(low), str(high), f"{0.65 - 0.1 * (number - 1):.3f}", strand, ".",
                     f"ID={transcript};Parent={gene_id};TranscriptVariant={variant}"]
                )
            )
            ordered = segments if gene.strand == 1 else list(reversed(segments))
            consumed = 0
            for part, (low_s, high_s) in enumerate(ordered, start=1):
                phase = (3 - consumed % 3) % 3
                consumed += high_s - low_s + 1
                rows.append("\t".join([seqid, "geneML", "exon", str(low_s), str(high_s), "0.800", strand, ".", f"ID={transcript}_exon{part};Parent={transcript}"]))
                rows.append("\t".join([seqid, "geneML", "CDS", str(low_s), str(high_s), "0.800", strand, str(phase), f"ID={transcript}_CDS{part};Parent={transcript}"]))
    return "\n".join(rows) + "\n"


def protein_fasta(items: dict[str, str]) -> str:
    return "".join(f">{name}\n{protein}\n" for name, protein in items.items())
