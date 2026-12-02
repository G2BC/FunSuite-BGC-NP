#!/usr/bin/env python
"""Run the calibration campaign's commands for ONE genome, in order, and keep a record of every step. A maintainer script, never run by a pipeline.

The campaign runs one profile on a handful of annotated genomes (``docs/benchmarks/calibration_campaign.md`` says which tools the profile runs and why, how long it takes and what to
copy back). This script only strings the pipeline's own commands together: it adds no logic to the pipeline, never reads a result, and decides nothing but the order, the folders and
the stop.

    python tests/benchmark/calibration_campaign.py <genome folder> <output root> <threads> [--tax-id N] [--dry-run] ...

``<genome folder>`` is a folder holding one GenBank file (or one FASTA with its GFF3), as ``funsuite bgc-mining`` takes it; its name is the sample's name. The steps are:

    00-preflight             funsuite setup --check-only --tools <the profile's tools>          (downloads nothing; stops before any hour is spent)
    01-bgc-mining            funsuite bgc-mining      antiSMASH, FunBGCeX and f-BGM, the consolidation and its MIBiG (KnownClusterBlast) search
    02-bgc-annotate          funsuite bgc-annotate    the profile's annotators
    03-chemical-structure    funsuite chemical-structure, started from the RAIChU environment ($FUNSUITE_RAICHU_ENV/bin/funsuite: RAIChU is imported in process there)
    04-curated-join          funsuite curated-join
    05..07 (species)         a copy of the production tree, bgc-annotate --holdout species on the copy, curated-join on the copy
    08..10 (genus)           the same with --holdout genus

The three trees are kept side by side, each under the same sample name, in ``<output root>/production``, ``<output root>/holdout-species`` and ``<output root>/holdout-genus``. A hold-out
copy is made after production has ended and its ``bgc-annotate`` answers from the copy's cache for every annotator but ``reference_homology``: that one searches the BGC proteins again at
``--reference-search-depth all`` (every target DIAMOND finds, so that no table is full once the genome's own references are left out and the hold-out is exact; ``--reference-search-depth 25``
re-reads production's tables instead and counts the queries that may be depleted). The search replaces the copy's kept reference tables, never production's.

**Re-running is safe.** Every command is run again and answers from the pipeline's own caches where they allow (BGC Mining reuses a completed tool output, BGC Annotate its cache); a
hold-out tree that exists is kept as it is and never copied over. To make a hold-out tree again (after changing the production tree), delete it first. The record is
``<output root>/campaign/<sample>.steps.tsv`` (one line per step, appended on every run: sample, step, status, exit status, minutes, start time in UTC, the command) and each step's output is
``<output root>/campaign/<sample>/<step>.log``. The script stops at the first step that fails, prints the failing command and exits 1.
"""

from __future__ import annotations

import argparse
import datetime
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

PRODUCTION = "production"
HOLDOUT_SPECIES = "holdout-species"
HOLDOUT_GENUS = "holdout-genus"
RECORD_DIR = "campaign"
RECORD_COLUMNS = ("sample", "step", "status", "exit_status", "minutes", "started_utc", "command")

#: BGC Mining's detectors: the ones the core-extent rule votes over (antiSMASH, FunBGCeX, f-BGM). CASSIS, icsBGC, starfish and CoreFinder are not run.
MINING_TOOLS = ("antismash", "fbgm", "funbgcex")
#: The annotators of BGC Annotate in the profile (``funsuite bgc-annotate --annotators``): ``interproscan_ingest`` because ``catalytic_integrity`` reads its run; ``context_ingest`` and
#: ``reference_homology`` because ``curated_match`` reads their rows; ``kofamscan`` and ``ec_predictor_hitec`` because the EC consensus needs families beside the reference one.
ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "reference_homology",
    "catalytic_integrity",
    "curated_match",
    "kofamscan",
    "ec_predictor_hitec",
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
    "hitec",
    "stachelhaus_nn",
    "paras",
    "raichu",
)


@dataclass(frozen=True)
class Step:
    """One step: ``run`` (a command line) or ``copy`` (``src`` to ``dst``, kept when ``dst`` exists)."""

    name: str
    argv: tuple[str, ...] = ()
    kind: str = "run"
    src: Path | None = None
    dst: Path | None = None

    def command(self) -> str:
        if self.kind == "copy":
            return f"copy {self.src} {self.dst}"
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
    steps = [
        Step("00-preflight", (*funsuite, "setup", "--check-only", "--tools", ",".join(PREFLIGHT_TOOLS), "--log-dir", str(root / RECORD_DIR / sample / "preflight-logs"))),
        Step("01-bgc-mining", tuple(mining)),
        Step("02-bgc-annotate", (*funsuite, "bgc-annotate", str(production), *cpus, *annotate_flags)),
        Step("03-chemical-structure", (*options.structure_funsuite, "chemical-structure", str(production), *cpus, "--skip-bgc-map")),
        Step("04-curated-join", (*funsuite, "curated-join", str(production), "--skip-reassembly")),
    ]
    if not options.holdouts:
        return steps
    depth = ["--reference-search-depth", options.reference_search_depth] if options.reference_search_depth != "25" else []
    for number, (mode, word) in zip((5, 8), ((HOLDOUT_SPECIES, "species"), (HOLDOUT_GENUS, "genus")), strict=True):
        tree = tree_of(root, mode, sample)
        steps += [
            Step(f"{number:02d}-copy-{word}", kind="copy", src=production, dst=tree),
            Step(f"{number + 1:02d}-bgc-annotate-{word}", (*funsuite, "bgc-annotate", str(tree), *cpus, *annotate_flags, "--holdout", word, *depth)),
            Step(f"{number + 2:02d}-curated-join-{word}", (*funsuite, "curated-join", str(tree), "--skip-reassembly")),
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
    """Run the steps in order; return 0, or 1 at the first step that fails (its command is printed)."""
    record = record_path(root, sample)
    started_all = time.monotonic()
    for step in plan:
        started = datetime.datetime.now(datetime.UTC)
        begin = time.monotonic()
        say(f"== {sample} {step.name}: {step.command()}")
        status, exit_status = "ok", 0
        try:
            if step.kind == "copy":
                assert step.src is not None and step.dst is not None
                status = copy_tree(step.src, step.dst)
            else:
                exit_status = run_command(step.argv, root / RECORD_DIR / sample / f"{step.name}.log")
                status = "ok" if exit_status == 0 else "failed"
        except KeyboardInterrupt:
            status, exit_status = "interrupted", 130
        except (OSError, shutil.Error) as exc:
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
                "command": step.command(),
            },
        )
        say(f"   {status}, exit {exit_status}, {minutes:.2f} min")
        if status in ("failed", "interrupted"):
            log = root / RECORD_DIR / sample / f"{step.name}.log"
            say(f"FAILED {sample} {step.name} (exit {exit_status}): {step.command()}")
            if step.kind == "run":
                say(f"  its output: {log}")
            say(f"  the record: {record}; run the same command again to continue (finished work is kept)")
            return 1
    say(f"DONE {sample}: {len(plan)} steps, {(time.monotonic() - started_all) / 60:.1f} min; record {record}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("genome_folder", type=Path, help="a folder holding one GenBank file (or one FASTA and its GFF3); its name is the sample's name")
    parser.add_argument("output_root", type=Path, help="where the three trees (production, holdout-species, holdout-genus) and the record are made")
    parser.add_argument("threads", type=int, help="CPUs given to every command (--cpus)")
    parser.add_argument("--tax-id", help="the genome's NCBI taxon, passed to funsuite bgc-mining (required unless --no-holdout: a hold-out is refused for a genome with no recorded taxon)")
    parser.add_argument("--antismash-profile", choices=("full", "comprehensive", "standard", "minimal"), help="antiSMASH's annotation profile (default: the pipeline's own, full)")
    parser.add_argument("--no-deeptmhmm2", action="store_true", help="leave DeepTMHMM2 out of InterProScan (a protein's transmembrane topology is then not assessed unless Phobius ran)")
    parser.add_argument("--no-holdout", action="store_true", help="run the production steps only")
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
    options = Options(
        tax_id=args.tax_id,
        antismash_profile=args.antismash_profile,
        no_deeptmhmm2=args.no_deeptmhmm2,
        holdouts=not args.no_holdout,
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
