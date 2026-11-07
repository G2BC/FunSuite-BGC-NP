"""Stand-ins for the Gene Prediction predictor runners' unit tests (T549, T550): the one process they replace is the predictor's own.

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

from funsuite_bgc_np.defaults import TOOL_DEFAULTS


def policy_at_least(*version: int) -> bool:
    """The Gene Prediction policy version is moved by every card that changes a number or a rule: a test reads it as 'at least' (T551's pattern), never as an exact pin."""
    return tuple(int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split(".")) >= version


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


# ---------------------------------------------------------------------------------------------
# Tiberius, in the format of the real tool (Tiberius v2.0.9, read on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The fake ``python`` of a fake Tiberius environment: it is started as ``python -I -m tiberius.main --genome ... --out a.gff3 b.gtf --protseq ...
#: --codingseq ...``, records what it was given (the genome's name, size, sha256 and, for a gzip file, what it decompresses to) and writes what the scenario says.
FAKE_TIBERIUS = '''#!{python}
import gzip, hashlib, json, os, sys
scenario = json.loads(open(os.environ["FAKE_PREDICTOR_SCENARIO"]).read())
argv = sys.argv[1:]
def values(flag):
    out = []
    if flag in argv:
        for item in argv[argv.index(flag) + 1:]:
            if item.startswith("--"):
                break
            out.append(item)
    return out
genome = (values("--genome") or [None])[0]
info = {{}}
if genome:
    data = open(genome, "rb").read()
    info = {{"genome": genome, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "gzip": genome.endswith(".gz")}}
    if info["gzip"]:
        info["text"] = gzip.decompress(data).decode()
calls = scenario.get("calls")
if calls:
    env = {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k.startswith("TF_NUM") or k in ("PATH", "PYTHONPATH", "PYTHONHOME", "TMPDIR")}}
    with open(calls, "a") as handle:
        handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": env, "genome": info}}) + "\\n")
if scenario.get("sleep"):
    import time
    time.sleep(scenario["sleep"])
tmpdir = os.environ.get("TMPDIR")
if scenario.get("tmp_leftover") and tmpdir:
    open(os.path.join(tmpdir, "leftover.tmp"), "w").write("x")
sys.stdout.write(scenario.get("console", ""))
sys.stderr.write(scenario.get("stderr", ""))
outs = values("--out")
for key, suffix in (("gff3", ".gff3"), ("gtf", ".gtf")):
    path = next((o for o in outs if o.endswith(suffix)), None)
    if scenario.get(key) is not None and path:
        open(path, "w").write(scenario[key])
for key, flag in (("faa", "--protseq"), ("fna", "--codingseq")):
    path = (values(flag) or [None])[0]
    if path:
        open(path, "w").write(scenario.get(key) or "")
if scenario.get("log") is not None and outs:
    open(os.path.splitext(outs[0])[0] + ".log", "w").write(scenario["log"])
sys.exit(scenario.get("exit", 0))
'''


def fake_tiberius_environment(root: Path) -> Path:
    """A helper environment whose ``python`` is a fake Tiberius (see :data:`FAKE_TIBERIUS`). Returns the prefix."""
    bin_dir = root / "env-tiberius" / "bin"
    bin_dir.mkdir(parents=True)
    command = bin_dir / "python"
    command.write_text(FAKE_TIBERIUS.format(python=sys.executable))
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return root / "env-tiberius"


def _phases(strand: int, segments: tuple[tuple[int, int], ...]) -> list[int]:
    """The GFF3 phase of each segment (ascending order), counting the bases of the segments before it in transcript order."""
    ordered = list(segments) if strand == 1 else list(reversed(segments))
    consumed, by_segment = 0, {}
    for low, high in ordered:
        by_segment[(low, high)] = (3 - consumed % 3) % 3
        consumed += high - low + 1
    return [by_segment[segment] for segment in segments]


def tiberius_gff3(seqid: str, genes: list[KnownGene], source: str = "Tiberius") -> str:
    """Tiberius' GFF3 for ``genes``: one transcript per gene (``g1``, ``g1_t1``), a distinct ``ID`` on every ``CDS`` and ``exon`` line, no score, ascending lines.
    Vipsania writes the same format (bricks2marble's ``to_gff3``) with ``Vipsania`` as the source."""
    rows = ["##gff-version 3"]
    for index, gene in enumerate(genes, start=1):
        strand = "+" if gene.strand == 1 else "-"
        start, end = gene.segments[0][0], gene.segments[-1][1]
        rows.append("\t".join([seqid, source, "gene", str(start), str(end), ".", strand, ".", f"ID=g{index};Name=g{index}"]))
        rows.append("\t".join([seqid, source, "mRNA", str(start), str(end), ".", strand, ".", f"ID=g{index}_t1;Name=g{index}_t1;Parent=g{index}"]))
        for number, ((low, high), phase) in enumerate(zip(gene.segments, _phases(gene.strand, gene.segments), strict=True), start=1):
            rows.append("\t".join([seqid, source, "CDS", str(low), str(high), ".", strand, str(phase), f"ID=g{index}_t1.CDS.{number};Parent=g{index}_t1"]))
            rows.append("\t".join([seqid, source, "exon", str(low), str(high), ".", strand, str(phase), f"ID=g{index}_t1.exon.{number};Parent=g{index}_t1"]))
    return "\n".join(rows) + "\n"


def tiberius_proteins(seqid: str, genes: list[KnownGene]) -> str:
    """Tiberius' protein file: ``>g1|g1_t1|<seqid>:<start-1>-<end>(<strand>)``."""
    out = ""
    for index, gene in enumerate(genes, start=1):
        strand = "+" if gene.strand == 1 else "-"
        out += f">g{index}|g{index}_t1|{seqid}:{gene.segments[0][0] - 1}-{gene.segments[-1][1]}({strand})\n{gene.protein}\n"
    return out


def tiberius_log(
    *,
    genes: int = 0,
    after: int | None = None,
    sequences: int = 1,
    nucleotides: int = 3000,
    maximal_chunk: int = 100080,
    chunk: int = 100080,
    clamped: int | None = None,
    batch: int = 16,
    group_chunk: int | None = 100080,
    finished: bool = True,
    seqid: str = "SYN000001.1",
) -> str:
    """Tiberius' own log (``<first output>.log``) in the format of the real tool: the settings, the group block, the ``Finished`` banner and the counts."""
    rule = "-" * 99
    out = f"{rule}\n|{'Tiberius genome annotation':^97}|\n{rule}\n\n"
    out += "> target genome file: /run/input.fa.gz\n> output annotation file: /run/raw/tiberius.gff3\n"
    out += f"> maximal chunk length: {maximal_chunk}\n> forced divisors of the chunk length: [2, 9, 278]\n> minimal sequence size: 1000\n"
    out += "> group size limit: 100000000\n> reprediction factor: 0.5\n> repredict exons near boundaries: None\n> postprocessing: True\n"
    out += f"> Model path: /assets/tiberius/fungi\n> chunk length: {chunk}\n> batch size: {batch}\n> minimum sequence length: 1000\n> Softmasking: False\n"
    if clamped is not None:
        out += f"> chunk length (clamped to longest contig): {clamped}\n"
    out += "> HMM parallel factor: 278\n\n"
    if sequences:
        out += "Given file is an archive and has to be extracted.\n> using temporary file location:\n\t/run/raw/tiberius/tmp/tmpabcd1234\n"
        out += f"Split {sequences} sequence into 1 group.\n\n{'=' * 14}Group 1{'=' * 14}\n> sequences: {sequences}\n             {seqid}\n"
        out += f"> chunk length: {group_chunk}\n\n[0.0101s] Start initial prediction of 1 chunks.\n[7.0073s] Searching for errors.\n"
        out += f"[7.0086s] Predicted {genes} genes. Calling postprocessing function.\n[7.0128s] Done.\n\n"
    else:
        out += "Split 0 sequences into 0 groups.\n\n"
    if finished:
        out += f"{rule}\n|{'Finished':^97}|\n{rule}\n"
        out += f"> genes predicted by Tiberius: {genes}\n> genes after postprocessing: {genes if after is None else after}\n"
        out += f"> annotated sequences: {sequences} ({nucleotides:,} nt)\n> time: 7s\n> peak memory: 1.24 GiB\n{rule}\n"
    return out


CLAMP_CONSOLE = (
    "2026-10-29 22:48:44,368 - nvidia-smi not found. Cannot auto-detect GPU memory.\nBatch size is set to the default value of 16.\n"
    "2026-10-29 22:48:44,374 - Longest contig ({length} nt) is shorter than seq_len (100080); clamping seq_len to {clamped} to avoid "
    "over-padding short contigs (issue #115).\n"
)


# ---------------------------------------------------------------------------------------------
# Vipsania, in the format of the real tool (Vipsania 1.1.0, read on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The fake ``python`` of a fake Vipsania environment: it is started as ``python -I -m vipsania annotate <model> <fasta> -o <gff3> --model_dir <dir> -T n -B n
#: --protein <faa> --coding <fna>``, records what it was given (the sequence's name, size, sha256 and text) and writes what the scenario says; the log goes beside ``-o``.
FAKE_VIPSANIA = '''#!{python}
import hashlib, json, os, sys
scenario = json.loads(open(os.environ["FAKE_PREDICTOR_SCENARIO"]).read())
argv = sys.argv[1:]
def value(flag):
    return argv[argv.index(flag) + 1] if flag in argv else None
# started as `python -I -m vipsania annotate <model> <fasta> ...`: the fake is a script, so the interpreter's own flags arrive as its arguments
sequence = argv[argv.index("annotate") + 2] if "annotate" in argv else None
info = {{}}
if sequence and os.path.isfile(sequence):
    data = open(sequence, "rb").read()
    info = {{"sequence": sequence, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode()}}
calls = scenario.get("calls")
if calls:
    env = {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k.startswith("TF_NUM") or k in ("PATH", "PYTHONPATH", "PYTHONHOME", "TMPDIR", "WANDB_MODE", "XDG_CACHE_HOME", "VIPSANIA_CACHE", "HOME")}}
    with open(calls, "a") as handle:
        handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": env, "sequence": info}}) + "\\n")
if scenario.get("sleep"):
    import time
    time.sleep(scenario["sleep"])
tmpdir = os.environ.get("TMPDIR")
if scenario.get("tmp_leftover") and tmpdir:
    open(os.path.join(tmpdir, "leftover.tmp"), "w").write("x")
sys.stdout.write(scenario.get("console", ""))
sys.stderr.write(scenario.get("stderr", ""))
out = value("-o")
if scenario.get("gff3") is not None and out:
    if os.path.exists(out):
        sys.stderr.write("FileExistsError: " + out + "\\n")
        sys.exit(1)
    open(out, "w").write(scenario["gff3"])
for key, flag in (("faa", "--protein"), ("fna", "--coding")):
    path = value(flag)
    if path and scenario.get(key) is not None:
        open(path, "w").write(scenario[key])
if scenario.get("log") is not None and out:
    open(os.path.splitext(out)[0] + ".log", "w").write(scenario["log"])
sys.exit(scenario.get("exit", 0))
'''


def fake_vipsania_environment(root: Path) -> Path:
    """A helper environment whose ``python`` is a fake Vipsania (see :data:`FAKE_VIPSANIA`). Returns the prefix."""
    bin_dir = root / "env-vipsania" / "bin"
    bin_dir.mkdir(parents=True)
    command = bin_dir / "python"
    command.write_text(FAKE_VIPSANIA.format(python=sys.executable))
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return root / "env-vipsania"


def vipsania_log(
    *,
    genes: int = 0,
    after: int | None = None,
    sequences: int = 1,
    nucleotides: int = 3000,
    maximal_chunk: int = 200000,
    group_chunk: int | None = 200000,
    batch: int = 1,
    finished: bool = True,
    seqid: str = "SYN000001.1",
) -> str:
    """Vipsania's own log (``<output stem>.log``) in the format of the real tool: the settings, the group block, the ``Finished`` banner and the counts."""
    rule = "-" * 99
    out = f"{rule}\n|{'Vipsania genome annotation':^97}|\n{rule}\n\n"
    out += "> target genome file: /run/input/SYN000001.1.fa\n> output annotation file: /run/raw/vipsania/vipsania.gff3\n"
    out += f"> maximal chunk length: {maximal_chunk}\n> forced divisors of the chunk length: [400]\n> minimal sequence size: 1000\n"
    out += "> group size limit: 1000000000\n> reprediction factor: 0.5\n> repredict exons near boundaries: None\n> postprocessing: True\n"
    out += f"> Vipsania total parameters: 25047166\n> batch size for maximal chunk length: {batch}\n\n"
    if sequences:
        out += f"Split {sequences} sequence into 1 group.\n\n{'=' * 14}Group 1{'=' * 14}\n> sequences: {sequences}\n             {seqid}\n"
        out += f"> chunk length: {group_chunk}\n\n[0.0047s] Start initial prediction of 1 chunks.\n[90.0s] Searching for errors.\n"
        out += f"[90.0s] Forming transcripts.\n[90.1s] Creating annotation.\n[90.1s] Predicted {genes} genes. Calling postprocessing function.\n"
        out += f"[90.1s] Removed 0 genes by postprocessing. Writing annotation containing {genes} genes to file.\n[90.1s] Done.\n\n"
    else:
        out += "Split 0 sequences into 0 groups.\n\n"
    if finished:
        out += f"{rule}\n|{'Finished':^97}|\n{rule}\n"
        out += f"> genes predicted by Vipsania: {genes}\n> genes after postprocessing: {genes if after is None else after}\n"
        out += f"> annotated sequences: {sequences} ({nucleotides:,} nt)\n> time: 1m 30s\n> peak memory: 3.39 GiB\n{rule}\n"
    return out


# ---------------------------------------------------------------------------------------------
# Helixer, in the format of the real tool (Helixer v0.3.7 with HelixerPost v0.3.0, read on 2026-10-30)
# ---------------------------------------------------------------------------------------------

#: The fake ``Helixer.py`` of a fake Helixer environment: it is started as ``python -I <env>/bin/Helixer.py --model-filepath ... --gff-output-path ...``, prints the configuration
#: block the real script prints (from its own arguments), records what it was given and writes the GFF3 and the console lines the scenario says. Like the real script it exits 0 when
#: HelixerPost fails: ``post_fails`` prints the error line and writes no GFF3.
FAKE_HELIXER = '''import hashlib, json, os, sys
scenario = json.loads(open(os.environ["FAKE_PREDICTOR_SCENARIO"]).read())
argv = sys.argv[1:]
def value(flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default
sequence = value("--fasta-path")
info = {{}}
if sequence and os.path.isfile(sequence):
    data = open(sequence, "rb").read()
    info = {{"sequence": sequence, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode()}}
calls = scenario.get("calls")
if calls:
    env = {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k.startswith("TF_NUM") or k in ("PATH", "PYTHONPATH", "PYTHONHOME", "TMPDIR")}}
    with open(calls, "a") as handle:
        handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": env, "sequence": info}}) + "\\n")
if scenario.get("sleep"):
    import time
    time.sleep(scenario["sleep"])
config = dict(scenario.get("config", {{}}))
numbers = {{"batch_size": int(value("--batch-size", 32)), "subsequence_length": int(value("--subsequence-length", 0)), "window_size": int(value("--window-size", 100)),
            "edge_threshold": float(value("--edge-threshold", 0.1)), "peak_threshold": float(value("--peak-threshold", 0.8)),
            "min_coding_length": int(value("--min-coding-length", 60)), "overlap": True, "overlap_offset": int(value("--subsequence-length", 0)) // 2,
            "overlap_core_length": int(int(value("--subsequence-length", 0)) * 3 / 4), "no_multiprocess": "--no-multiprocess" in argv, "species": value("--species", "")}}
numbers.update(config)
sys.stdout.write("Helixer.py config:\\n")
items = sorted(numbers.items())
for index, (key, item) in enumerate(items):
    shown = repr(item)
    sys.stdout.write(("{{" if index == 0 else " ") + repr(key) + ": " + shown + ("}}" if index == len(items) - 1 else ",") + "\\n")
sys.stdout.write("\\n" + scenario.get("console", ""))
sys.stderr.write(scenario.get("stderr", ""))
out = value("--gff-output-path")
if scenario.get("post_fails"):
    sys.stderr.write("An error occurred during post processing. Exiting.\\n")
else:
    if scenario.get("gff3") is not None and out:
        open(out, "w").write(scenario["gff3"])
    if scenario.get("success", True):
        sys.stdout.write("Helixer successfully finished the annotation of " + str(sequence) + " in 0.12 minutes. GFF file written to " + str(out) + ".\\n")
sys.exit(scenario.get("exit", 0))
'''


def fake_helixer_environment(root: Path) -> Path:
    """A helper environment holding a fake ``Helixer.py`` (run by a ``python`` that is this interpreter) and the files the pre-flight looks for. Returns the prefix."""
    bin_dir = root / "env-helixer" / "bin"
    bin_dir.mkdir(parents=True)
    python = bin_dir / "python"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(python.stat().st_mode | stat.S_IXUSR)
    (bin_dir / "Helixer.py").write_text(FAKE_HELIXER.format())
    for name in ("helixer_post_bin", "md5sum", "git"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / name).chmod((bin_dir / name).stat().st_mode | stat.S_IXUSR)
    return root / "env-helixer"


def helixer_gff3(seqid: str, length: int, genes: list[KnownGene], species: str = "unknown", utr: bool = True) -> str:
    """Helixer's GFF3 for ``genes``: the header with the model's md5 and the sequence region, one ``gene`` / ``mRNA`` per gene, ``exon`` and ``CDS`` lines with their own ``ID`` each
    (``<species>_<seqid>_000001.1.CDS.1``), and a five prime and a three prime UTR on each strand's ends."""
    rows = ["##gff-version 3.2.1", f"##species {species}", "# c62d9615e722c2f927a0de3f4fcf5b70  /assets/helixer/fungi/fungi_v0.3_a_0100.h5", f"##sequence-region {seqid} 1 {length}"]
    for index, gene in enumerate(genes, start=1):
        strand = "+" if gene.strand == 1 else "-"
        gene_id = f"{species}_{seqid}_{index:06d}"
        transcript = f"{gene_id}.1"
        start, end = gene.segments[0][0], gene.segments[-1][1]
        rows.append("\t".join([seqid, "Helixer", "gene", str(start), str(end), ".", strand, ".", f"ID={gene_id}"]))
        rows.append("\t".join([seqid, "Helixer", "mRNA", str(start), str(end), ".", strand, ".", f"ID={transcript};Parent={gene_id}"]))
        ordered = list(gene.segments) if gene.strand == 1 else list(reversed(gene.segments))
        phases = _phases(gene.strand, gene.segments)
        by_segment = dict(zip(gene.segments, phases, strict=True))
        for number, (low, high) in enumerate(ordered, start=1):
            rows.append("\t".join([seqid, "Helixer", "exon", str(low), str(high), ".", strand, ".", f"ID={transcript}.exon.{number};Parent={transcript}"]))
            rows.append("\t".join([seqid, "Helixer", "CDS", str(low), str(high), ".", strand, str(by_segment[(low, high)]), f"ID={transcript}.CDS.{number};Parent={transcript}"]))
        if utr:
            rows.append("\t".join([seqid, "Helixer", "three_prime_UTR" if gene.strand == 1 else "five_prime_UTR", str(end + 1), str(end + 5), ".", strand, ".", f"ID={transcript}.utr.1;Parent={transcript}"]))
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------------------------------------
# ANNEVO, in the format of the real tool (ANNEVO v2.3.2 = commit 37bdd9a, read on 2026-10-30)
# ---------------------------------------------------------------------------------------------

#: The fake ``annotation.py`` of a fake ANNEVO asset root: it is started as ``python -I annotation.py -g <fa> -m <model> -l Fungi -o <gff3> -t n --num_workers n --tmp_path <dir> ...``,
#: records what it was given (the sequence, the arguments, the environment) and writes the GFF3 and the console lines the scenario says. Like the real script it makes a ``tmp_*`` directory
#: in ``--tmp_path`` and removes it at the end.
FAKE_ANNEVO = '''import hashlib, json, os, shutil, sys, tempfile
scenario = json.loads(open(os.environ["FAKE_PREDICTOR_SCENARIO"]).read())
argv = sys.argv[1:]
def value(flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default
sequence = value("-g")
info = {{}}
if sequence and os.path.isfile(sequence):
    data = open(sequence, "rb").read()
    info = {{"sequence": sequence, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode()}}
calls = scenario.get("calls")
if calls:
    env = {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k in ("PATH", "PYTHONPATH", "PYTHONHOME", "TMPDIR")}}
    with open(calls, "a") as handle:
        handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": env, "sequence": info}}) + "\\n")
if scenario.get("sleep"):
    import time
    time.sleep(scenario["sleep"])
tmp_path = value("--tmp_path")
work = tempfile.mkdtemp(prefix="tmp_", dir=tmp_path) if tmp_path else None
if work and scenario.get("tmp_leftover"):
    open(os.path.join(work, "model_prediction.h5"), "w").write("x")
elif work:
    shutil.rmtree(work)
sys.stdout.write(scenario.get("console", ""))
sys.stderr.write(scenario.get("stderr", ""))
out = value("-o")
if scenario.get("gff3") is not None and out:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(scenario["gff3"])
sys.exit(scenario.get("exit", 0))
'''


def fake_annevo_environment(root: Path) -> tuple[Path, Path]:
    """A helper environment (a ``python`` that is this interpreter) and an asset root holding the fake ``annotation.py``. Returns ``(prefix, asset root)``."""
    bin_dir = root / "env-annevo" / "bin"
    bin_dir.mkdir(parents=True)
    python = bin_dir / "python"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(python.stat().st_mode | stat.S_IXUSR)
    assets = root / "annevo-root"
    (assets / "saved_model").mkdir(parents=True)
    (assets / "annotation.py").write_text(FAKE_ANNEVO.format())
    (assets / "saved_model" / "ANNEVO_Fungi.pt").write_bytes(b"stand-in model")
    return root / "env-annevo", assets


def annevo_gff3(seqid: str, length: int, genes: list[KnownGene], version: str | None = "2.3.1", score: float = 0.9, header: bool = True) -> str:
    """ANNEVO's GFF3 for ``genes``: ``#`` comment lines first and **no** ``##gff-version`` line, one ``# Start gene`` block per gene with the gene line's score (column 6), an ``mRNA`` with ``.``,
    ``exon`` and ``CDS`` lines with their own ``ID`` each (``<seqid>-g1.t1.CDS.1``) and a ``###`` after the block."""
    rows = []
    if header:
        if version is not None:
            rows.append(f"# This output was generated with ANNEVO (v{version}).")
        rows += ["# ANNEVO is an ab initio gene annotation tool written by YeLab.", "# Citation: Zhang, P., Xu, T., Wang, S. et al. Highly accurate ab initio gene annotation with ANNEVO.", "#",
                 f"# ----- prediction on sequence number 1 (length = {length}, name = {seqid}) -----", "#", "# Predicted genes for sequence number 1 on forward strands"]  # fmt: skip
    for index, gene in enumerate(genes, start=1):
        strand = "+" if gene.strand == 1 else "-"
        gene_id, transcript = f"{seqid}-g{index}", f"{seqid}-g{index}.t1"
        start, end = gene.segments[0][0], gene.segments[-1][1]
        rows.append(f"# Start gene g{index}")
        rows.append("\t".join([seqid, "ANNEVO", "gene", str(start), str(end), f"{score:.2f}", strand, ".", f"ID={gene_id}"]))
        rows.append("\t".join([seqid, "ANNEVO", "mRNA", str(start), str(end), ".", strand, ".", f"ID={transcript};Parent={gene_id}"]))
        ordered = list(gene.segments) if gene.strand == 1 else list(reversed(gene.segments))
        phases = dict(zip(gene.segments, _phases(gene.strand, gene.segments), strict=True))
        for number, (low, high) in enumerate(ordered, start=1):
            rows.append("\t".join([seqid, "ANNEVO", "exon", str(low), str(high), ".", strand, ".", f"ID={transcript}.exon.{number};Parent={transcript}"]))
        for number, (low, high) in enumerate(ordered, start=1):
            rows.append("\t".join([seqid, "ANNEVO", "CDS", str(low), str(high), f"{score - 0.1:.2f}", strand, str(phases[(low, high)]), f"ID={transcript}.CDS.{number};Parent={transcript}"]))
        rows.append(f"# End gene g{index}")
        rows.append("###")
    return "\n".join(rows) + "\n"
