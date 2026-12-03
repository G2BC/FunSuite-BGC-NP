#!/usr/bin/env python
"""Run the calibration campaign's commands for ONE genome, in order, and keep a record of every step. A maintainer script, never run by a pipeline.

The campaign runs one profile on a handful of annotated genomes (``docs/benchmarks/calibration_campaign.md`` says which tools the profile runs and why, how long it takes and what to
copy back). This script only strings the pipeline's own commands together: it adds no logic to the pipeline, never reads a result, and decides nothing but the order, the folders, the stop
and which GenBank file antiSMASH is given (the genome's, or a copy of it that antiSMASH accepts: step ``00-derive-input``).

    python tests/benchmark/calibration_campaign.py <genome folder> <output root> <threads> [--tax-id N] [--dry-run] ...

``<genome folder>`` is a folder holding one GenBank file (or one FASTA with its GFF3), as ``funsuite bgc-mining`` takes it; its name is the sample's name. The steps are:

    00-preflight             funsuite setup --check-only --tools <the profile's tools>          (downloads nothing; stops before any hour is spent)
    00-derive-input          tests/benchmark/derive_antismash_input.py, in process               (only a GenBank antiSMASH would refuse: see below)
    01-bgc-mining            funsuite bgc-mining      antiSMASH, FunBGCeX and f-BGM, the consolidation and its MIBiG (KnownClusterBlast) search
    02-bgc-annotate          funsuite bgc-annotate    the profile's annotators
    03-chemical-structure    funsuite chemical-structure, started from the RAIChU environment ($FUNSUITE_RAICHU_ENV/bin/funsuite: RAIChU is imported in process there)
    04-curated-join          funsuite curated-join
    05..07 (species)         a copy of the production tree, bgc-annotate --holdout species on the copy, curated-join on the copy
    08..10 (genus)           the same with --holdout genus
    11..20 (--genome-wide)   a copy of the production tree, funsuite consolidate --every-gene on the copy (no detector runs again), bgc-annotate over every gene with the annotators the virulence
                             measurements read (host context both), then the same annotation again under plant, animal and unknown from its own cache, and after each the three files
                             the measurements read kept under <output root>/readings/<host context>/<sample>/

**An input antiSMASH refuses is given to it as a copy, never as it is and never changed silently.** antiSMASH 8.0.4 stops at the first CDS feature of a GenBank record that shares its location
with another or whose /translation is longer than its location allows, and NCBI's RefSeq files of two genomes of the campaign (*Botrytis cinerea* B05.10, *Penicillium rubens* Wisconsin
54-1255) have both. Step ``00-derive-input`` reads the genome folder's one GenBank file and, only when it has such a feature, writes the copy ``derive_antismash_input.py`` makes
(``<output root>/input/<sample>/``: the GenBank file without those CDS features, ``<file>.dropped.tsv`` naming every one and ``<file>.derivation.json`` with the sha256 of the input and of the copy), and
``01-bgc-mining`` reads that folder; the step's line in the record names the copy and its drop record. A file that needs nothing is read as published (the step is ``skipped``), and a copy that
exists for the same input is kept. The trees of the run are made from the copy, so the published file is never what the pipeline's report names as its input.

The three trees (four with ``--genome-wide``) are kept side by side, each under the same sample name, in ``<output root>/production``, ``<output root>/holdout-species`` and ``<output root>/holdout-genus``
(and ``<output root>/genome-wide``). A hold-out
copy is made after production has ended and its ``bgc-annotate`` answers from the copy's cache for every annotator but ``reference_homology``: that one searches the BGC proteins again at
``--reference-search-depth all`` (every target DIAMOND finds, so that no table is full once the genome's own references are left out and the hold-out is exact; ``--reference-search-depth 25``
re-reads production's tables instead and counts the queries that may be depleted). The search replaces the copy's kept reference tables, never production's.

**The genome-wide tree** (``--genome-wide``, for virulence measurements 4 and 5) is made like a hold-out tree: a copy of the production tree, so no detector runs again. ``funsuite consolidate --every-gene`` writes
the report again on the copy (it reads the detectors' kept outputs; the genes no BGC lists are recorded), ``funsuite bgc-annotate`` then annotates every gene of the genome with the annotators the two measurements read
and what those depend on (:data:`GENOME_WIDE_ANNOTATORS`) under the host context ``both`` (every track's evidence is written), which is the long step (hours to days: InterProScan over 10,000 to 14,000 proteins), and
again under ``plant``, ``animal`` and ``unknown`` in the same tree: the annotators answer from the cache, only PHI-base's partitions are searched again and reconciliation runs again, because a gene's association
depends on the host context. After each, the three files the measurements read are kept under ``<output root>/readings/<host context>/<sample>/`` (they are what a user copies back; the tree itself is left as
the last run made it).

**Re-running is safe.** Every command is run again and answers from the pipeline's own caches where they allow (BGC Mining reuses a completed tool output, BGC Annotate its cache); a
hold-out tree that exists is kept as it is and never copied over. To make a hold-out tree again (after changing the production tree), delete it first. The record is
``<output root>/campaign/<sample>.steps.tsv`` (one line per step, appended on every run: sample, step, status, exit status, minutes, start time in UTC, the command) and each step's output is
``<output root>/campaign/<sample>/<step>.log``. The script stops at the first step that fails, prints the failing command and exits 1.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

PRODUCTION = "production"
HOLDOUT_SPECIES = "holdout-species"
HOLDOUT_GENUS = "holdout-genus"
GENOME_WIDE = "genome-wide"
#: Where the three files the virulence measurements read are kept after each host context of the genome-wide tree: ``<output root>/readings/<host context>/<sample>/``.
READINGS = "readings"
RECORD_DIR = "campaign"
#: Where the copy of a GenBank file antiSMASH refuses is made, under the output root: ``input/<sample>/``.
INPUT_DIR = "input"
RECORD_COLUMNS = ("sample", "step", "status", "exit_status", "minutes", "started_utc", "command")

#: BGC Mining's detectors: the ones the core-extent rule votes over (antiSMASH, FunBGCeX, f-BGM). CASSIS, icsBGC, starfish and CoreFinder are not run.
MINING_TOOLS = ("antismash", "fbgm", "funbgcex")
#: The annotators of BGC Annotate in the profile (``funsuite bgc-annotate --annotators``): ``interproscan_ingest`` because ``catalytic_integrity`` reads its run; ``context_ingest`` and
#: ``reference_homology`` because ``curated_match`` reads their rows; ``kofamscan`` and ``ec_predictor_hitec`` because the EC consensus needs families beside the reference one;
#: ``self_resistance`` because its curated target panel is read from the InterProScan rows of the same run, which makes the documented producer and target pairs (fellutamide's ``inpE`` in
#: *A. nidulans*, lovastatin's HMG-CoA reductase in *A. terreus*) the real-data test of the role ``resistance_immunity``.
ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "reference_homology",
    "catalytic_integrity",
    "curated_match",
    "kofamscan",
    "ec_predictor_hitec",
    "self_resistance",
)
#: The annotators of the genome-wide tree: what virulence measurements 4 and 5 read and what those depend on, no more. ``phibase`` (the PHI-base reference proteins and their phenotypes: measurement 4's
#: population and the evidence of every association), ``virulence_families`` (the curated family rows), ``effector_predict`` (EffectorP, a classifier row under the plant track) and ``funvfpred`` (a classifier
#: row under the animal track) write the rows of the association of measurement 5; ``interproscan_ingest`` (the domain rows ``virulence_families`` reads, the topology of DeepTMHMM2 or
#: Phobius, and the run ``localization`` reads), ``merops`` (the peptidase-family rows of two entries of the families table) and ``localization`` (SignalP 6 for the signal peptide, DeepLoc 2.1 for the GPI-anchor
#: proxy, TargetP when installed) make the secretion class of measurement 4 and of the association's level. ``host_localization`` is left out: its rows inform no association, level or secretion class.
GENOME_WIDE_ANNOTATORS = (
    "interproscan_ingest",
    "merops",
    "localization",
    "phibase",
    "virulence_families",
    "effector_predict",
    "funvfpred",
)
#: The host contexts of the genome-wide tree, in the order they run: ``both`` first (every track's evidence, the long run), then the three that read it from the cache. An association depends on the host
#: context (a classifier row exists only under the track it fits, PHI-base's partitions follow the context), so each is its own reading. **The order is ``animal`` before ``plant``** because an annotator's
#: cache is one manifest: a context that gates an annotator off (``plant`` gates FunVFPred, ``animal`` gates EffectorP, ``unknown`` both) replaces its cached chunks by the gate's, and the next
#: context that runs it searches again. After ``both``, ``animal`` re-reads FunVFPred's kept answers (0 proteins run: checked), ``plant`` runs EffectorP again (minutes for a genome) and ``unknown`` runs nothing
#: but PHI-base's two partitions; ``plant`` before ``animal`` would run FunVFPred, the costly one, a second time.
GENOME_WIDE_HOST_CONTEXTS = ("both", "animal", "plant", "unknown")
#: The time limit (minutes) passed to ``funsuite bgc-annotate`` over every gene of a genome: the limit of a standalone whole-genome InterProScan run (a hang guard, not an estimate). The command refuses the
#: limit of a run over the genes of the BGCs (1,440) for such a scope.
GENOME_WIDE_TIMEOUT_MIN = 10080
#: ``TOOL_TIMEOUTS_MIN["bgc_annotate"]``, the limit of a run over the genes of the BGCs, which ``funsuite bgc-annotate`` refuses for every gene of a genome (a test keeps this copy equal to the table).
PRODUCTION_ANNOTATE_TIMEOUT_MIN = 1440
#: What the genome-wide steps need beyond :data:`PREFLIGHT_TOOLS` (the first step audits both): the annotators' assets and, because measurement 4 cannot be made without them, SignalP 6 and DeepLoc 2.1 (the licensed
#: copies of the host).
GENOME_WIDE_PREFLIGHT_TOOLS = ("merops", "phibase", "effectorp", "funvfpred", "signalp6", "deeploc2")
#: The files of a tree the measurements read, as the paths of a fresh tree (results layout 2) and, when it is not one, of layout 1: the first that exists is kept, at the same place in the folder of the readings.
READING_FILES = (
    ("d_step2_bgc_annotate/exports/fungi_bgc_annotated_genes.tsv", "bgc_annotate/exports/fungi_bgc_annotated_genes.tsv"),
    ("d_step2_bgc_annotate/evidence/phibase.tsv", "bgc_annotate/evidence/phibase.tsv"),
    ("d_step2_bgc_annotate/bgc_annotate.json", "bgc_annotate/bgc_annotate.json"),
)
#: What the first step audits (``funsuite setup --check-only --tools``): the tools of the commands below. The licensed tools are not listed: their choice is the host's, and every command
#: verifies what it needs before it starts anything.
PREFLIGHT_TOOLS = (
    "antismash",
    "kcb_mibig5",
    "mibig_blast",
    "fbgm",
    "funbgcex",
    "refhits",
    "enzyme",
    "taxdump",
    "curated_bgc",
    "interproscan",
    "smips",
    "go",
    "kofamscan",
    "catalytic_integrity",
    "busco_lineages",
    "hitec",
    "stachelhaus_nn",
    "paras",
    "raichu",
)


@dataclass(frozen=True)
class Step:
    """One step: ``run`` (a command line), ``copy`` (``src`` to ``dst``, kept when ``dst`` exists), ``derive`` (the genome folder ``src`` to the folder ``dst``, only when antiSMASH would
    refuse its GenBank file: :func:`derive_input`) or ``keep`` (the files of :data:`READING_FILES` of the tree ``src``, copied to the same places under ``dst`` each time: :func:`keep_files`)."""

    name: str
    argv: tuple[str, ...] = ()
    kind: str = "run"
    src: Path | None = None
    dst: Path | None = None

    def command(self) -> str:
        if self.kind == "copy":
            return f"copy {self.src} {self.dst}"
        if self.kind == "keep":
            return f"keep the gene table, PHI-base's evidence table and the report of {self.src} in {self.dst}"
        if self.kind == "derive":
            return f"derive-input {self.src} -> {self.dst} (only when antiSMASH would refuse its GenBank file; 01-bgc-mining then reads the copy's folder)"
        return shlex.join(self.argv)


@dataclass
class Options:
    """What the command line can change; the defaults are the profile."""

    tax_id: str | None = None
    antismash_profile: str | None = None
    no_deeptmhmm2: bool = False
    holdouts: bool = True
    #: ``funsuite bgc-annotate --reference-search-depth`` of the hold-out steps: ``all`` (exact by construction), a number of at least 25, or ``25`` (production's: a re-read, no flag).
    reference_search_depth: str = "all"
    funsuite: tuple[str, ...] = ("funsuite",)
    #: The command that starts funsuite inside the RAIChU environment, where ``funsuite chemical-structure`` has to run (it imports RAIChU in process).
    structure_funsuite: tuple[str, ...] = ("funsuite",)
    annotators: tuple[str, ...] = ANNOTATORS
    #: The fourth tree, for virulence measurements 4 and 5 (``--genome-wide``): BGC Annotate over every gene of the genome. Off by default: the plan is then exactly the three trees.
    genome_wide: bool = False
    #: DeepTMHMM2 left out of the genome-wide InterProScan run (``--genome-wide-no-deeptmhmm2``): measurement 4 then needs Phobius as its transmembrane source, and the tree's report says which ran.
    genome_wide_no_deeptmhmm2: bool = False
    #: ``funsuite bgc-annotate --timeout-min`` of the genome-wide steps.
    genome_wide_timeout_min: int = GENOME_WIDE_TIMEOUT_MIN


def search_depth(text: str) -> str:
    """``--reference-search-depth``: ``all`` or a whole number of at least 25 (the pipeline refuses anything else, hours into a run if the runner did not say so first)."""
    word = text.strip().lower()
    if word == "all":
        return word
    if word.isascii() and word.isdigit() and int(word) >= 25:
        return str(int(word))
    raise argparse.ArgumentTypeError(f"{text!r} is not a search depth: a whole number of at least 25, or all")


def say(message: str) -> None:
    print(message, flush=True)


def tree_of(root: Path, mode: str, sample: str) -> Path:
    return root / mode / sample


@dataclass
class InputOutcome:
    """What ``00-derive-input`` did: its record status (``ok`` made a copy, ``skipped`` read as published or kept a copy), the sentence the record holds and the folder
    ``01-bgc-mining`` reads in place of the genome folder (``None``: the genome folder, as published)."""

    status: str
    detail: str
    folder: Path | None = None


def load_derive_tool():
    """``derive_antismash_input.py`` beside this file, imported when a step needs it (it reads GenBank with Biopython: the other steps need none)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import derive_antismash_input
    finally:
        sys.path.pop(0)
    return derive_antismash_input


def single_genbank(folder: Path) -> Path | None:
    """The one GenBank file of a genome folder (the extensions ``funsuite bgc-mining`` reads), or ``None`` when it holds none or several."""
    found = sorted(path for path in folder.iterdir() if path.is_file() and path.suffix in (".gbff", ".gbk", ".genbank"))
    return found[0] if len(found) == 1 else None


def derive_input(folder: Path, copy_folder: Path) -> InputOutcome:
    """Give antiSMASH the copy of the folder's GenBank file that ``derive_antismash_input.py`` makes, when the file has a CDS feature antiSMASH refuses, else the file as published.
    A copy made for the same input (the sha256 of the file and of the copy are the record's) is kept. The record names the copy, its drop record and the sha256 of both files."""
    source = single_genbank(folder)
    if source is None:
        return InputOutcome("skipped", f"read as published: {folder} holds no single GenBank file to look at")
    tool = load_derive_tool()
    target = copy_folder / source.name
    derivation = copy_folder / f"{source.name}.derivation.json"
    sentence = lambda record: (  # noqa: E731
        f"{tool.summary_line(record)}; the copy {target}, its drop record {copy_folder / record['dropped_record']['file']} (sha256 {record['dropped_record']['sha256'][:12]}) and {derivation}"
    )
    if target.is_file() and derivation.is_file():
        try:
            earlier = json.loads(derivation.read_text(encoding="utf-8"))
            if earlier["input"]["sha256"] == tool.sha256_of(source) and earlier["output"]["sha256"] == tool.sha256_of(target):
                return InputOutcome("skipped", f"kept the copy made earlier of {source.name}: {sentence(earlier)}", copy_folder)
        except (KeyError, ValueError):
            pass  # a record that cannot be read is made again
    record = tool.derive(source, target)
    if record is None:
        return InputOutcome("skipped", f"read as published: {source.name} has no CDS feature antiSMASH refuses (sha256 {tool.sha256_of(source)[:12]})")
    return InputOutcome("ok", f"derived {source.name}: {sentence(record)}", copy_folder)


def build_plan(genome: Path, root: Path, threads: int, options: Options) -> list[Step]:
    """The steps for one genome, in order. Pure: it reads and writes nothing."""
    sample = genome.name
    funsuite = options.funsuite
    cpus = ("--cpus", str(threads))
    production = tree_of(root, PRODUCTION, sample)
    annotate_flags = ["--annotators", ",".join(options.annotators), *(["--no-deeptmhmm2"] if options.no_deeptmhmm2 else [])]
    mining = [
        *funsuite,
        "bgc-mining",
        str(genome),
        "--tools",
        ",".join(MINING_TOOLS),
        "--output-dir",
        str(root / PRODUCTION),
        *cpus,
        "--skip-bigscape",
        *(["--tax-id", options.tax_id] if options.tax_id else []),
        *(["--antismash-annotation-profile", options.antismash_profile] if options.antismash_profile else []),
    ]
    preflight = (*PREFLIGHT_TOOLS, *(tool for tool in GENOME_WIDE_PREFLIGHT_TOOLS if tool not in PREFLIGHT_TOOLS)) if options.genome_wide else PREFLIGHT_TOOLS
    steps = [
        Step("00-preflight", (*funsuite, "setup", "--check-only", "--tools", ",".join(preflight), "--log-dir", str(root / RECORD_DIR / sample / "preflight-logs"))),
        Step("00-derive-input", kind="derive", src=genome, dst=root / INPUT_DIR / sample),
        Step("01-bgc-mining", tuple(mining)),
        Step("02-bgc-annotate", (*funsuite, "bgc-annotate", str(production), *cpus, *annotate_flags)),
        Step("03-chemical-structure", (*options.structure_funsuite, "chemical-structure", str(production), *cpus, "--skip-bgc-map")),
        Step("04-curated-join", (*funsuite, "curated-join", str(production), "--skip-reassembly")),
    ]
    if options.holdouts:
        steps += holdout_steps(production, root, sample, options, annotate_flags, cpus)
    if options.genome_wide:
        steps += genome_wide_steps(genome, production, root, sample, options, cpus)
    return steps


def holdout_steps(production: Path, root: Path, sample: str, options: Options, annotate_flags: list[str], cpus: tuple[str, str]) -> list[Step]:
    """The two hold-out trees: a copy of the production tree, ``bgc-annotate --holdout`` on the copy and ``curated-join`` on it, for the species and then the genus."""
    funsuite = options.funsuite
    steps: list[Step] = []
    depth = ["--reference-search-depth", options.reference_search_depth] if options.reference_search_depth != "25" else []
    for number, (mode, word) in zip((5, 8), ((HOLDOUT_SPECIES, "species"), (HOLDOUT_GENUS, "genus")), strict=True):
        tree = tree_of(root, mode, sample)
        steps += [
            Step(f"{number:02d}-copy-{word}", kind="copy", src=production, dst=tree),
            Step(f"{number + 1:02d}-bgc-annotate-{word}", (*funsuite, "bgc-annotate", str(tree), *cpus, *annotate_flags, "--holdout", word, *depth)),
            Step(f"{number + 2:02d}-curated-join-{word}", (*funsuite, "curated-join", str(tree), "--skip-reassembly")),
        ]
    return steps


def genome_wide_steps(genome: Path, production: Path, root: Path, sample: str, options: Options, cpus: tuple[str, str]) -> list[Step]:
    """The genome-wide tree for virulence measurements 4 and 5, after the production tree (and the hold-outs, when they are made).

    A copy of the production tree (no detector runs again); ``funsuite consolidate --every-gene`` on the copy reads the detectors' kept outputs and writes the report again with the genes no BGC lists (the same
    assembly, taxon, detectors and ``--skip-bigscape`` as production's ``bgc-mining``); ``funsuite bgc-annotate`` over every gene under the host context ``both``, then under the other three from the cache, each followed
    by the keeping of the three files the measurements read. ``--no-deeptmhmm2`` of the other trees never applies here (measurement 4 needs a transmembrane source): :attr:`Options.genome_wide_no_deeptmhmm2` does."""
    funsuite = options.funsuite
    tree = tree_of(root, GENOME_WIDE, sample)
    annotate = [
        "--annotators",
        ",".join(GENOME_WIDE_ANNOTATORS),
        "--timeout-min",
        str(options.genome_wide_timeout_min),
        *(["--no-deeptmhmm2"] if options.genome_wide_no_deeptmhmm2 else []),
    ]
    steps = [
        Step("11-copy-genome-wide", kind="copy", src=production, dst=tree),
        Step(
            "12-consolidate-genome-wide",
            (
                *funsuite,
                "consolidate",
                str(tree),
                "--assembly",
                str(genome),
                "--every-gene",
                "--skip-bigscape",
                "--asked-tools",
                ",".join(MINING_TOOLS),
                *(["--tax-id", options.tax_id] if options.tax_id else []),
                *cpus,
            ),
        ),
    ]
    for number, context in zip(range(13, 13 + 2 * len(GENOME_WIDE_HOST_CONTEXTS), 2), GENOME_WIDE_HOST_CONTEXTS, strict=True):
        steps += [
            Step(f"{number:02d}-bgc-annotate-genome-wide-{context}", (*funsuite, "bgc-annotate", str(tree), *cpus, *annotate, "--host-context", context)),
            Step(f"{number + 1:02d}-keep-readings-{context}", kind="keep", src=tree, dst=root / READINGS / context / sample),
        ]
    return steps


def record_path(root: Path, sample: str) -> Path:
    return root / RECORD_DIR / f"{sample}.steps.tsv"


def append_record(path: Path, row: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8") as handle:
        if new:
            handle.write("\t".join(RECORD_COLUMNS) + "\n")
        handle.write("\t".join(row[column].replace("\t", " ").replace("\n", " ") for column in RECORD_COLUMNS) + "\n")


def copy_tree(src: Path, dst: Path) -> str:
    """Copy ``src`` to ``dst`` through ``dst.partial`` so that an interrupted copy is never mistaken for a finished one. Returns ``ok`` or ``skipped`` (``dst`` exists)."""
    if dst.exists():
        return "skipped"
    if not src.is_dir():
        raise FileNotFoundError(f"{src} does not exist: the production tree must be finished before a hold-out tree is made from it")
    partial = dst.with_name(dst.name + ".partial")
    if partial.exists():
        shutil.rmtree(partial)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, partial, symlinks=True)
    os.replace(partial, dst)
    return "ok"


def keep_files(src: Path, dst: Path) -> str:
    """Copy the files of :data:`READING_FILES` that the tree ``src`` holds to the same places under ``dst``, each through a temporary name so that a copy is never half written, over what an earlier
    host context left there. The first of the two spellings of a file that exists is kept (a fresh tree is results layout 2). A file the tree does not hold is an error naming it: the step before it did not make it."""
    for spellings in READING_FILES:
        found = next((spelling for spelling in spellings if (src / spelling).is_file()), None)
        if found is None:
            raise FileNotFoundError(f"{src} holds none of {' or '.join(spellings)}: the annotation before this step did not write it")
        target = dst / found
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".partial")
        shutil.copyfile(src / found, partial)
        os.replace(partial, target)
    return "ok"


def run_command(argv: tuple[str, ...], log: Path) -> int:
    """Run ``argv``, show its output and keep it in ``log``; return its exit status."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as handle:
        handle.write(f"$ {shlex.join(argv)}\n")
        try:
            # PYTHONUNBUFFERED: a Python command writes to a pipe in blocks otherwise, and a step of hours would show nothing until it ends
            process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env={**os.environ, "PYTHONUNBUFFERED": "1"})
        except FileNotFoundError as exc:
            handle.write(f"{exc}\n")
            say(f"  {exc}")
            return 127
        assert process.stdout is not None
        try:
            for line in process.stdout:
                handle.write(line)
                sys.stdout.write(line)
                sys.stdout.flush()
            return process.wait()
        except KeyboardInterrupt:
            process.terminate()
            process.wait()
            raise


def run_plan(plan: list[Step], sample: str, root: Path) -> int:
    """Run the steps in order; return 0, or 1 at the first step that fails (its command is printed). A ``derive`` step that made (or kept) a copy of the GenBank file puts the copy's
    folder in the place of the genome folder in the commands after it, and the record names what each command was given."""
    record = record_path(root, sample)
    started_all = time.monotonic()
    published: str | None = None  # the genome folder, as the commands name it, and ``copy_folder``: the folder of the copy that replaces it
    copy_folder: Path | None = None
    for step in plan:
        if copy_folder is not None and published is not None:
            step = replace(step, argv=tuple(str(copy_folder) if argument == published else argument for argument in step.argv))
        started = datetime.datetime.now(datetime.timezone.utc)
        begin = time.monotonic()
        say(f"== {sample} {step.name}: {step.command()}")
        status, exit_status, command = "ok", 0, step.command()
        try:
            if step.kind == "copy":
                assert step.src is not None and step.dst is not None
                status = copy_tree(step.src, step.dst)
            elif step.kind == "keep":
                assert step.src is not None and step.dst is not None
                status = keep_files(step.src, step.dst)
            elif step.kind == "derive":
                assert step.src is not None and step.dst is not None
                outcome = derive_input(step.src, step.dst)
                status, command = outcome.status, f"derive-input {step.src}: {outcome.detail}"
                if outcome.folder is not None:
                    published, copy_folder = str(step.src), outcome.folder
                say(f"  {outcome.detail}")
            else:
                exit_status = run_command(step.argv, root / RECORD_DIR / sample / f"{step.name}.log")
                status = "ok" if exit_status == 0 else "failed"
        except KeyboardInterrupt:
            status, exit_status = "interrupted", 130
        except (OSError, shutil.Error, ValueError, RuntimeError) as exc:
            status, exit_status = "failed", 1
            say(f"  {exc}")
        minutes = (time.monotonic() - begin) / 60
        append_record(
            record,
            {
                "sample": sample,
                "step": step.name,
                "status": status,
                "exit_status": str(exit_status),
                "minutes": f"{minutes:.2f}",
                "started_utc": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "command": command,
            },
        )
        say(f"   {status}, exit {exit_status}, {minutes:.2f} min")
        if status in ("failed", "interrupted"):
            log = root / RECORD_DIR / sample / f"{step.name}.log"
            say(f"FAILED {sample} {step.name} (exit {exit_status}): {command}")
            if step.kind == "run":
                say(f"  its output: {log}")
            say(f"  the record: {record}; run the same command again to continue (finished work is kept)")
            return 1
    say(f"DONE {sample}: {len(plan)} steps, {(time.monotonic() - started_all) / 60:.1f} min; record {record}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("genome_folder", type=Path, help="a folder holding one GenBank file (or one FASTA and its GFF3); its name is the sample's name")
    parser.add_argument("output_root", type=Path, help="where the trees (production, holdout-species, holdout-genus, and genome-wide with --genome-wide) and the record are made")
    parser.add_argument("threads", type=int, help="CPUs given to every command (--cpus)")
    parser.add_argument("--tax-id", help="the genome's NCBI taxon, passed to funsuite bgc-mining (required unless --no-holdout: a hold-out is refused for a genome with no recorded taxon)")
    parser.add_argument("--antismash-profile", choices=("full", "comprehensive", "standard", "minimal"), help="antiSMASH's annotation profile (default: the pipeline's own, full)")
    parser.add_argument("--no-deeptmhmm2", action="store_true", help="leave DeepTMHMM2 out of InterProScan (a protein's transmembrane topology is then not assessed unless Phobius ran)")
    parser.add_argument("--no-holdout", action="store_true", help="run the production steps only")
    parser.add_argument(
        "--genome-wide",
        action="store_true",
        help="also make the genome-wide tree for virulence measurements 4 and 5: BGC Annotate over every gene of the genome (hours to days: InterProScan over 10,000 to 14,000 proteins), under the host "
        "contexts both, plant, animal and unknown, and keep the three files each measurement reads under <output root>/readings/. The other trees are made as without it; run the same command again with it "
        "on a finished campaign and only these steps do work",
    )
    parser.add_argument(
        "--genome-wide-no-deeptmhmm2",
        action="store_true",
        help="leave DeepTMHMM2 out of the genome-wide InterProScan run (the transmembrane source of measurement 4 must then be Phobius, installed on the host: measurement 4 refuses a tree with neither)",
    )
    parser.add_argument(
        "--genome-wide-timeout-min",
        type=int,
        default=GENOME_WIDE_TIMEOUT_MIN,
        metavar="MIN",
        help="funsuite bgc-annotate --timeout-min of the genome-wide steps (default: %(default)s, the limit of a whole-genome InterProScan run; the command refuses 1440, the limit of a run over the genes of the BGCs)",
    )
    parser.add_argument(
        "--reference-search-depth",
        type=search_depth,
        default="all",
        metavar="N|all",
        help="targets DIAMOND keeps per query and database in the hold-out steps (default: all, which makes the hold-out exact); 25 re-reads production's tables and counts the queries that may be depleted",
    )
    parser.add_argument("--funsuite", default="funsuite", help="the command that starts funsuite (default: funsuite)")
    parser.add_argument("--structure-funsuite", help="the command that starts funsuite in the RAIChU environment, where chemical-structure runs (default: $FUNSUITE_RAICHU_ENV/bin/funsuite)")
    parser.add_argument("--dry-run", action="store_true", help="print the steps and run nothing")
    args = parser.parse_args(argv)

    genome = args.genome_folder.expanduser().resolve()
    root = args.output_root.expanduser().resolve()
    if args.threads < 1:
        parser.error("threads must be at least 1")
    if not genome.is_dir():
        parser.error(f"{genome} is not a folder")
    if root == genome or genome in root.parents:
        parser.error("the output root must not be inside the genome folder")
    if not args.no_holdout and not args.tax_id:
        parser.error("the hold-out steps need the genome's NCBI taxon, which would stop them hours into the run if it were not recorded: pass --tax-id N (or --no-holdout)")
    structure = args.structure_funsuite
    if structure is None and os.environ.get("FUNSUITE_RAICHU_ENV"):
        structure = str(Path(os.environ["FUNSUITE_RAICHU_ENV"]) / "bin" / "funsuite")
    if structure is None:
        parser.error("chemical-structure imports RAIChU in process and runs in the funsuite-raichu environment: FUNSUITE_RAICHU_ENV is not set (`funsuite setup` stores it; open a fresh shell with `conda activate funsuite-bgc-np`) and no --structure-funsuite was given")
    if args.genome_wide and args.genome_wide_timeout_min <= PRODUCTION_ANNOTATE_TIMEOUT_MIN:
        parser.error(
            f"--genome-wide-timeout-min {args.genome_wide_timeout_min}: BGC Annotate over every gene of a genome refuses a limit of {PRODUCTION_ANNOTATE_TIMEOUT_MIN} minutes or less "
            "(it would be stopped hours in), and this check is made now so that it does not stop the run after the hours of the steps before it"
        )
    if (args.genome_wide_no_deeptmhmm2 or args.genome_wide_timeout_min != GENOME_WIDE_TIMEOUT_MIN) and not args.genome_wide:
        parser.error("--genome-wide-no-deeptmhmm2 and --genome-wide-timeout-min belong to --genome-wide")
    options = Options(
        tax_id=args.tax_id,
        antismash_profile=args.antismash_profile,
        no_deeptmhmm2=args.no_deeptmhmm2,
        holdouts=not args.no_holdout,
        genome_wide=args.genome_wide,
        genome_wide_no_deeptmhmm2=args.genome_wide_no_deeptmhmm2,
        genome_wide_timeout_min=args.genome_wide_timeout_min,
        reference_search_depth=args.reference_search_depth,
        funsuite=tuple(shlex.split(args.funsuite)),
        structure_funsuite=tuple(shlex.split(structure)),
    )
    plan = build_plan(genome, root, args.threads, options)
    if args.dry_run:
        for step in plan:
            say(f"{step.name}: {step.command()}")
        return 0
    return run_plan(plan, genome.name, root)


if __name__ == "__main__":
    sys.exit(main())
