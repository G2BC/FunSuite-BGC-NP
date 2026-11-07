"""MetaEuk in its helper environment: the installation, the pre-flight, the target database of Gene Prediction's protein evidence (T562) and the search
runner (T563, below: "The search").

MetaEuk (Levy Karin, Mirdita and Soeding, "MetaEuk - sensitive, high-throughput gene discovery, and annotation for large-scale eukaryotic
metagenomics", *Microbiome* 2020, doi:10.1186/s40168-020-00808-x; https://github.com/soedinglab/metaeuk, GPL-3.0) is the protein search of
Gene Prediction (board decision 65, T561 N5): it searches the light set and the OrthoDB Pezizomycotina partition per sequence, and its hits choose the
OrthoDB proteins that miniprot aligns. The release is ``7-bba0d80`` (2024-05-30, commit ``bba0d801c0959d70de6735f0d6b8fff6dd4cab0a``), the
newest on 2026-10-29 (the user's rule U28: the latest MetaEuk); ``metaeuk version`` prints ``7.bba0d80``. bioconda's ``metaeuk`` 7.bba0d80
(``workflow/envs/metaeuk.yaml``) is installed in the helper environment ``funsuite-metaeuk``, which carries no funsuite package and no
database: ``funsuite setup --tools metaeuk`` creates it and stores ``FUNSUITE_METAEUK_ENV``.

**The target database** (:func:`create_database`) is ``metaeuk createdb <light set> <partition> <prefix> --dbtype 1`` (read in
``metaeuk createdb -h`` and the README of the pinned release: MetaEuk's modules take MMseqs2-formatted databases, and ``createdb`` is the
MMseqs2 command of MetaEuk). The options that were checked on 2026-10-29:

* ``--dbtype 1`` (amino acid) is named, not left to the auto-detection of the first records;
* ``--shuffle`` stays at MMseqs2's default (1): the shuffle is seeded, the database is byte-identical between two builds of the same
  FASTA (tested on 84,045 records), and the shuffled order balances the splits of a large search;
* ``createdb`` has no thread option (it is a single-thread step: ``metaeuk createdb -h`` lists none), and it stores the sequences exactly as
  the FASTA gives them: B, J, Z, X, U and O stay in the database (``metaeuk convert2fasta`` returns the input bytes);
* the ``.lookup`` file keeps the internal id, the FASTA id and the **number of the input FASTA** (0 = the light set, 1 = the partition),
  which tells a hit's source without a second table.

**Residues.** MMseqs2's ``SubstitutionMatrix::setupLetterMapping`` (``lib/mmseqs/src/commons/SubstitutionMatrix.cpp`` of the release) reads
a B as D, a J as L, a Z as E, and U, O, X and any other letter as the unknown X, whatever a record holds, so no record fails or is dropped; a
test target with 9 B, 8 Z, 6 J, 3 X, 14 U and 18 O among 300 residues was still found (bit score 541 against 688 for the clean protein).
miniprot 0.18-r281 (``nasw-tab.c``) maps every letter that is not one of ``ARNDCQEGHILKMFPSTWYV*`` to the ambiguous X, which also breaks its
seed k-mers; the same target aligned over its whole length at identity 0.81. Neither tool needs a rule: the partition's records with
X (40,929), B (238), J (156) and Z (85) are searched and aligned as they are, and the census is in the manifest.

**Pre-flight.** :func:`check_metaeuk_health` checks the helper environment, ``metaeuk`` in its ``bin/`` and the pinned version. Nothing is
installed at run time.

**The search** (:func:`run_metaeuk_search`, T563) is the workflow ``metaeuk easy-predict`` is made of (the script ``data/easypredict.sh`` of the release:
``predictexons``, ``reduceredundancy``, ``unitesetstofasta``), written out as its modules so that the intermediate calls and their groups can be read:

1. ``metaeuk createdb <input/<record id>.fa> contigsDB --dbtype 2`` (the guard's one sequence);
2. ``metaeuk predictexons contigsDB <targetDB> calls tmp --threads N --split-memory-limit L`` at MetaEuk's own defaults (the script of ``easy-predict``
   sets the same values: ``--min-length 15``, ``-e 100``, ``--alignment-mode 2``, ``--orf-start-mode 1``; ``--min-intron 15``, ``--max-intron 10000``,
   ``--metaeuk-eval 0.001``, ``--metaeuk-tcov 0.5``, read from the options table MetaEuk prints and recorded with the run);
3. ``metaeuk reduceredundancy calls preds groups --overlap 1`` (the predictions: one representative per group of calls that share an exon; ``--overlap 1`` keeps every
   representative, T578, board decision of 2026-10-30. Without it a representative that overlaps a better-E-value one on the same strand is left out of the predictions
   and stays in the groups: a *suppressed representative*, which a run with ``metaeuk_allow_same_strand_overlaps`` off accepts and records, and a run with it on refuses,
   since ``--overlap 1`` writes every representative);
4. ``metaeuk unitesetstofasta contigsDB targetDB preds predictions`` (the FASTA, codon FASTA, ``headersMap.tsv`` and GFF of the predictions) and the same
   for ``calls`` (only its ``headersMap.tsv`` is kept: the headers of every call, with their bit scores);
5. ``metaeuk groupstoacc contigsDB targetDB groups groups.tsv`` (each prediction and the calls it represents).

**What a run is allowed to change.** ``--threads`` (the run's ``--cpus``) and ``--split-memory-limit`` (``TOOL_DEFAULTS["gene_prediction"]
["metaeuk_split_memory_limit"]``; the default of the search is all the memory of the host). Nothing else, and **never ``--min-intron 1``**: the homology pilot
of 2026-10-26 found that with it a lesion became a fake intron of 14 nt or less in 90% of the RIP-type stops and 16-36% of the frameshifts, so MetaEuk
could not be left to mark where a lesion is. The runner accepts a ``min_intron`` argument only to refuse it below ``metaeuk_min_intron_floor`` (15, MetaEuk's
own default), and checks the value MetaEuk printed for the run against the same floor. A MetaEuk model is evidence for the combiners, never a gene and
never a lesion call (T561 N5): the search leaves nothing in ``candidates/`` and its run record has the role ``protein_evidence``.

**Outputs** (under the step's output directory; ``evidence.py`` has the formats): ``raw/metaeuk/`` (``console.txt``, ``predictions.fas`` /
``.codon.fas`` / ``.headersMap.tsv`` / ``.gff``, ``calls.headersMap.tsv``, ``groups.tsv``), ``evidence/metaeuk_hits.tsv`` (every call, with the
set it came from), ``evidence/metaeuk_preselection.tsv`` (the OrthoDB proteins miniprot aligns), ``evidence/metaeuk_protein_alignments.gff3`` (the EVM
track) and ``evidence/metaeuk.run.json``. MetaEuk's working databases and its temporary directory are removed after the run.

**Memory.** The run's peak resident size is read from the operating system (``getrusage`` of the children of the process) and recorded; a peak above
``metaeuk_peak_rss_limit_bytes`` (16 GB, the step's memory) fails the run, saying so.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.models import GenePredictorRun, StepStatusReason, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note
from . import evidence as ev
from .evidence_sets import (
    LIGHT_SET_FASTA,
    evidence_problems,
    light_table_path,
    metaeuk_database_prefix,
    read_evidence_manifest,
)
from .input_guard import GuardResult
from .runner import (
    CONSOLE_FILE,
    PredictorError,
    predictor_environment,
    raw_directory,
    run_predictor_process,
    write_guarded_sequence,
)

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "metaeuk"
#: The tool name records carry and the name in the provenance label (``upstream:metaeuk@7.bba0d80``).
TOOL_NAME = "MetaEuk"
METHOD_TOOL = "metaeuk"
BINARY = "metaeuk"
METAEUK_ENV_VAR = "FUNSUITE_METAEUK_ENV"
METAEUK_ENV_FILE = "workflow/envs/metaeuk.yaml"
METAEUK_ENV_NAME = "funsuite-metaeuk"

#: The release ``workflow/envs/metaeuk.yaml`` pins, as ``metaeuk version`` prints it (the GitHub tag ``7-bba0d80``).
METAEUK_VERSION = "7.bba0d80"
METAEUK_TAG = "7-bba0d80"
METAEUK_COMMIT = "bba0d801c0959d70de6735f0d6b8fff6dd4cab0a"
METAEUK_REPO_URL = "https://github.com/soedinglab/metaeuk"
METAEUK_LICENCE = "GPL-3.0 (LICENCE.md of the release; run only as its own process)"
METAEUK_PAPER_DOI = "10.1186/s40168-020-00808-x"

#: The options of ``metaeuk createdb`` that FunSuite names (the rest is MMseqs2's default; see the module docstring).
CREATEDB_OPTIONS: tuple[str, ...] = ("--dbtype", "1", "-v", "2")
#: The files ``createdb`` writes for a protein database, as suffixes of the prefix (verified with 7.bba0d80, 2026-10-29).
DATABASE_SUFFIXES: tuple[str, ...] = ("", ".dbtype", ".index", ".lookup", ".source", "_h", "_h.dbtype", "_h.index")

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {METAEUK_ENV_FILE} (conda env '{METAEUK_ENV_NAME}') and stores "
    f"{METAEUK_ENV_VAR} in the funsuite environments; otherwise point {METAEUK_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)


class MetaeukError(RuntimeError):
    """MetaEuk could not run, or wrote something FunSuite cannot use."""


def metaeuk_method() -> str:
    """``upstream:metaeuk@7.bba0d80``: the provenance label of every value MetaEuk gave."""
    return upstream_method(METHOD_TOOL, METAEUK_VERSION)


def metaeuk_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_METAEUK_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(METAEUK_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``metaeuk`` missing from its ``bin/``."""
    bin_dir = metaeuk_env_bin()
    if bin_dir is None:
        return f"The MetaEuk environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(METAEUK_ENV_VAR)}"
    binary = bin_dir / BINARY
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        return f"{METAEUK_ENV_VAR} names {bin_dir}, which lacks '{BINARY}': {HELPER_ENV_HINT}."
    return None


def metaeuk_binary() -> Path:
    """The ``metaeuk`` of the helper env; :class:`MetaeukError` saying why when it cannot be used."""
    problem = env_problem()
    if problem:
        raise MetaeukError(problem)
    bin_dir = metaeuk_env_bin()
    assert bin_dir is not None
    return bin_dir / BINARY


def _run(command: Sequence[Any], limit: TimeLimit, what: str) -> Any:
    bin_dir = metaeuk_env_bin()
    assert bin_dir is not None
    result = run_process(
        [str(part) for part in command],
        limit=limit,
        capture_output=True,
        text=True,
        check=False,
        env=tool_subprocess_env(bin_dir),
    )
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip()[-800:]
        raise MetaeukError(f"{what} failed (exit {result.returncode}): {tail}")
    return result


def metaeuk_version(limit: TimeLimit) -> str:
    """MetaEuk's version as ``metaeuk version`` prints it (``7.bba0d80``)."""
    result = _run([metaeuk_binary(), "version"], limit, "'metaeuk version'")
    text = (result.stdout or "").strip()
    version = text.splitlines()[0].strip() if text else ""
    if not version:
        raise MetaeukError("'metaeuk version' printed no version")
    return version


def check_metaeuk_health() -> dict[str, Any]:
    """Health record of the ``metaeuk`` tool id (the ``check_tool_health`` shape): the helper env, ``metaeuk`` in its ``bin/`` and the
    pinned version. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    try:
        version = metaeuk_version(TimeLimit.probe(f"'metaeuk version' of {metaeuk_env_bin()}"))
    except (MetaeukError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = version
    if version != METAEUK_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"MetaEuk {version} in {metaeuk_env_bin()}, but {METAEUK_VERSION} is pinned. Recreate the environment from "
            f"{METAEUK_ENV_FILE}; nothing is installed at run time."
        )
    return status


def database_files(prefix: Path) -> list[Path]:
    """The files of the MMseqs2 database ``prefix`` (the paths, whether they exist or not)."""
    return [prefix.with_name(prefix.name + suffix) for suffix in DATABASE_SUFFIXES]


def createdb_command(inputs: Sequence[Path], prefix: Path) -> list[str]:
    """The ``metaeuk createdb`` command over ``inputs`` (FASTA files, in this order: the lookup numbers them 0, 1, ...)."""
    return [str(metaeuk_binary()), "createdb", *[str(path) for path in inputs], str(prefix), *CREATEDB_OPTIONS]


def create_database(inputs: Sequence[Path], prefix: Path, *, seconds: float) -> dict[str, Any]:
    """Build the MetaEuk target database ``prefix`` from the FASTA ``inputs`` and return what the build records.

    The database is written under a temporary prefix beside ``prefix`` and renamed file by file only when ``createdb`` succeeded and
    every expected file exists, so a failed build leaves nothing at ``prefix``. ``seconds`` is the time limit (installation commands
    have a fixed one). The record has the argv, the version, the wall time and the byte size of each file.
    """
    for path in inputs:
        if not path.is_file():
            raise MetaeukError(f"The FASTA {path} for the MetaEuk database does not exist.")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    temporary = prefix.with_name(prefix.name + ".building")
    for stale in database_files(temporary):
        stale.unlink(missing_ok=True)
    command = createdb_command(inputs, temporary)
    started = time.monotonic()
    try:
        _run(command, TimeLimit.fixed("metaeuk createdb", seconds, "the fixed installation limit (INSTALL_TIMEOUT_S in defaults.py)"), "'metaeuk createdb'")
        missing = [path.name for path in database_files(temporary) if not path.is_file()]
        if missing:
            raise MetaeukError(f"'metaeuk createdb' did not write {', '.join(missing)}")
        for built, final in zip(database_files(temporary), database_files(prefix), strict=True):
            os.replace(built, final)
    except BaseException:
        for leftover in database_files(temporary):
            leftover.unlink(missing_ok=True)
        raise
    elapsed = time.monotonic() - started
    sizes = {path.name: path.stat().st_size for path in database_files(prefix)}
    return {
        "metaeuk_version": METAEUK_VERSION,
        "method": metaeuk_method(),
        "argv": [BINARY, "createdb", *[path.name for path in inputs], prefix.name, *CREATEDB_OPTIONS],
        "build_seconds": round(elapsed, 1),
        "files": sizes,
        "bytes": sum(sizes.values()),
    }


# ---------------------------------------------------------------------------------------------
# The search (T563)
# ---------------------------------------------------------------------------------------------

#: The modules of the search, in order; the names of the entries of ``parameters["module_wall_time_s"]``.
MODULES: tuple[str, ...] = ("createdb", "predictexons", "reduceredundancy", "unitesetstofasta_predictions", "unitesetstofasta_calls", "groupstoacc")
#: Verbosity of the modules but ``predictexons``, which prints the table of the options it ran with at MetaEuk's default verbosity (3): the
#: run record is read from it.
QUIET = ("-v", "2")

#: Where the search leaves its files, relative to the step's output directory.
EVIDENCE_DIRECTORY = "evidence"
RUN_RECORD = "metaeuk.run.json"
HITS_FILE = "metaeuk_hits.tsv"
PRESELECTION_FILE = "metaeuk_preselection.tsv"
EVM_TRACK_FILE = "metaeuk_protein_alignments.gff3"
#: The names of the files MetaEuk's modules write under ``raw/metaeuk/`` (``unitesetstofasta`` writes the four ``predictions.*`` itself).
RAW_PREDICTIONS = "predictions"
RAW_PREDICTIONS_FASTA = f"{RAW_PREDICTIONS}.fas"
RAW_PREDICTIONS_CODON = f"{RAW_PREDICTIONS}.codon.fas"
RAW_PREDICTIONS_MAP = f"{RAW_PREDICTIONS}.headersMap.tsv"
RAW_PREDICTIONS_GFF = f"{RAW_PREDICTIONS}.gff"
RAW_CALLS = "calls"
RAW_CALLS_MAP = f"{RAW_CALLS}.headersMap.tsv"
RAW_GROUPS = "groups.tsv"
#: What ``unitesetstofasta`` writes for the calls and the search does not keep (the proteins and codons of every call, and a GFF of them).
UNKEPT_CALLS_OUTPUTS = (f"{RAW_CALLS}.fas", f"{RAW_CALLS}.codon.fas", f"{RAW_CALLS}.gff")
WORK_DIRECTORY = "work"

#: The labels of MetaEuk's options table (printed by ``predictexons`` at verbosity 3) the run record keeps, by the name FunSuite gives them.
EFFECTIVE_OPTION_LABELS: dict[str, str] = {
    "Minimal intron length": "min_intron",
    "Maximal intron length": "max_intron",
    "Minimal exon length aa": "min_exon_aa",
    "Maximal overlap of exons": "max_exon_overlap_aa",
    "Maximal number of exon sets": "max_exon_sets",
    "maximal combined evalue of an optimal set": "metaeuk_eval",
    "minimal length ratio between combined optimal set and target": "metaeuk_tcov",
    "E-value threshold": "evalue",
    "Sensitivity": "sensitivity",
    "Max results per query": "max_seqs",
    "Min codons in orf": "min_codons_in_orf",
    "Gap open penalty": "set_gap_open",
    "Gap extend penalty": "set_gap_extend",
    "Translation table": "translation_table",
    "Threads": "threads",
    "Split memory limit": "split_memory_limit",
}


def metaeuk_split_memory_limit() -> str:
    return str(TOOL_DEFAULTS["gene_prediction"]["metaeuk_split_memory_limit"])


def min_intron_floor() -> int:
    return int(TOOL_DEFAULTS["gene_prediction"]["metaeuk_min_intron_floor"])


def check_min_intron(value: int | None) -> int | None:
    """``value`` (the ``--min-intron`` a caller asks for; ``None``: MetaEuk's own default) when it is at least the floor, else a
    :class:`MetaeukError`. This is what makes ``--min-intron 1`` impossible: with it MetaEuk hid 90% of the RIP-type stops of the homology pilot
    as fake introns, and a lesion is a call miniprot makes (T558), never MetaEuk."""
    if value is None:
        return None
    floor = min_intron_floor()
    if isinstance(value, bool) or not isinstance(value, int) or value < floor:
        raise MetaeukError(
            f"--min-intron {value!r} is refused: the smallest value allowed is {floor}, MetaEuk's own default "
            f"(TOOL_DEFAULTS['gene_prediction']['metaeuk_min_intron_floor']). A smaller one turns a frameshift or an in-frame stop into a fake intron "
            "and hides the lesion; lesions are miniprot's to call, never MetaEuk's (T561 N5)."
        )
    return value


def predictexons_options(cpus: int, *, split_memory_limit: str | None = None, min_intron: int | None = None) -> list[str]:
    """The options FunSuite gives ``metaeuk predictexons``: the thread count, the memory limit of a split and, only when asked and at or above the
    floor, ``--min-intron``. Everything else is MetaEuk's default (T561 N5)."""
    if cpus < 1:
        raise MetaeukError(f"--threads must be at least 1, not {cpus}")
    options = ["--threads", str(cpus), "--split-memory-limit", split_memory_limit or metaeuk_split_memory_limit()]
    if check_min_intron(min_intron) is not None:
        options += ["--min-intron", str(min_intron)]
    return options


def evidence_directory(output_dir: Path) -> Path:
    return output_dir / EVIDENCE_DIRECTORY


def run_record_path(output_dir: Path) -> Path:
    return evidence_directory(output_dir) / RUN_RECORD


def same_strand_overlaps_allowed() -> bool:
    return bool(TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"])


def search_commands(
    sequence: Path, work: Path, raw: Path, database: Path, options: Sequence[str], *, allow_overlaps: bool = False
) -> dict[str, list[str]]:
    """The six commands of the search, by module name (:data:`MODULES`), as they are started. ``allow_overlaps`` adds ``--overlap 1`` to
    ``reduceredundancy`` (predictions may overlap on one strand); the default is MetaEuk's (``--overlap 0``)."""
    binary = str(metaeuk_binary())
    contigs, calls, predictions, groups = (str(work / name) for name in ("contigsDB", "calls", "preds", "groups"))
    target = str(database)
    return {
        "createdb": [binary, "createdb", str(sequence), contigs, "--dbtype", "2", *QUIET],
        "predictexons": [binary, "predictexons", contigs, target, calls, str(work / "tmp"), *options],
        "reduceredundancy": [binary, "reduceredundancy", calls, predictions, groups, *(["--overlap", "1"] if allow_overlaps else []), *QUIET],
        "unitesetstofasta_predictions": [binary, "unitesetstofasta", contigs, target, predictions, str(raw / RAW_PREDICTIONS), *QUIET],
        "unitesetstofasta_calls": [binary, "unitesetstofasta", contigs, target, calls, str(raw / RAW_CALLS), *QUIET],
        "groupstoacc": [binary, "groupstoacc", contigs, target, groups, str(raw / RAW_GROUPS), *QUIET],
    }


def children_peak_rss_bytes() -> int | None:
    """The largest resident set of any child process this process has waited for, in bytes (``getrusage``; macOS reports bytes and Linux
    kilobytes), or ``None`` where the platform has no ``resource`` module."""
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows
        return None
    value = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return value if sys.platform == "darwin" else value * 1024


def parse_effective_options(console: str) -> dict[str, str]:
    """The options table MetaEuk prints before ``predictexons`` starts (``<label>\\t<value>`` lines after ``MMseqs Version:``), reduced to the options
    in :data:`EFFECTIVE_OPTION_LABELS`, by FunSuite's names. A table that lacks the intron option is a :class:`MetaeukError`: the run cannot
    be checked against the floor without it."""
    lines = console.splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if line.startswith("MMseqs Version:"))
    except StopIteration:
        raise MetaeukError("MetaEuk's predictexons printed no options table (no 'MMseqs Version:' line), so the options it ran with are unknown") from None
    found: dict[str, str] = {"version": lines[start].split("\t", 1)[-1].strip() if "\t" in lines[start] else lines[start].split(":", 1)[1].strip()}
    for line in lines[start + 1 :]:
        if not line.strip():
            break
        label, _, value = line.partition("\t")
        label = label.strip()
        if label in EFFECTIVE_OPTION_LABELS:
            found[EFFECTIVE_OPTION_LABELS[label]] = value.strip()
    if "min_intron" not in found:
        raise MetaeukError("MetaEuk's options table lists no 'Minimal intron length', so the run cannot be checked against the floor")
    return found


_SPLIT_STEP = re.compile(r"Process prefiltering step (\d+) of (\d+)")


def prefilter_splits(console: str) -> int:
    """How many splits of the target database the search made (the largest ``of N`` in ``Process prefiltering step i of N``; 1 when it made none)."""
    totals = [int(match.group(2)) for match in _SPLIT_STEP.finditer(console)]
    return max(totals) if totals else 1


def database_provenance() -> dict[str, Any]:
    """What identifies the database a search read, from the installed manifest (``funsuite_gene_evidence_manifest.json``): the build command, the
    version, the checksums of the sequence and lookup files, the light set's and the partition's own identities. :class:`MetaeukError` if it is
    missing or lacks them (the pre-flight has said so before)."""
    manifest = read_evidence_manifest()
    try:
        database = manifest["metaeuk_database"]  # type: ignore[index]
        light = manifest["light_set"]  # type: ignore[index]
        partition = manifest["orthodb_partition"]  # type: ignore[index]
        return {
            "prefix": database["prefix"],
            "metaeuk_version": database["metaeuk_version"],
            "build_argv": database["argv"],
            "inputs": database["inputs"],
            "build_seconds": database["build_seconds"],
            "bytes": database["bytes"],
            "target_db_sha256": database["files"]["targetDB"]["sha256"],
            "lookup_sha256": database["files"]["targetDB.lookup"]["sha256"],
            "light_set_sha256": light["fasta"]["sha256"],
            "light_set_records": light["records"],
            "partition_release": partition["release"],
            "partition_md5": partition["md5"],
            "partition_records": partition["records"],
            "organism_list_sha256": partition["organism_list_sha256"],
            "evidence_policy_version": manifest.get("policy_version"),  # type: ignore[union-attr]
        }
    except (TypeError, KeyError) as exc:
        raise MetaeukError(f"The evidence manifest does not record the MetaEuk database it describes ({exc!r}): run 'funsuite setup --tools gene_evidence'.") from exc


def check_database_order() -> None:
    """The ``.lookup`` file numbers the input FASTA files in the order ``createdb`` was given them; the search reads that number to tell the light set
    from OrthoDB, so the manifest must say the light set was first and the partition second (T562 built it so). :class:`MetaeukError` otherwise."""
    inputs = database_provenance()["inputs"]
    if (
        len(inputs) != 2
        or Path(inputs[ev.LOOKUP_FILE_LIGHT_SET]).name != LIGHT_SET_FASTA
        or not Path(inputs[ev.LOOKUP_FILE_ORTHODB]).name.startswith("Pezizomycotina_odb13")
    ):
        raise MetaeukError(
            f"The MetaEuk database was built over {inputs}, not (the light set, the OrthoDB partition) in that order, so the lookup's file numbers "
            "cannot tell the sets apart. Rebuild it: 'funsuite setup --tools gene_evidence'."
        )


def read_light_set_rows(path: Path, wanted: set[str]) -> dict[str, dict[str, str]]:
    """The rows of ``light_set.tsv`` for the ids in ``wanted`` (the proteins of the light set that have a hit)."""
    rows: dict[str, dict[str, str]] = {}
    if not wanted:
        return rows
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if fields and fields[0] in wanted:
                rows[fields[0]] = dict(zip(header, fields, strict=False))
    return rows


@dataclass(frozen=True)
class SearchResult:
    """What one MetaEuk search left: its run record (role ``protein_evidence``), what it found and the files it wrote.

    ``hits`` is ``None`` for a run that failed; ``preselected`` the OrthoDB proteins miniprot aligns; ``sources`` the set of every target
    (``light_set`` / ``orthodb``); ``files`` maps a role to a path (empty when the run failed before it wrote any).
    """

    run: GenePredictorRun
    hits: ev.MetaeukHits | None = None
    preselected: tuple[ev.PreselectedProtein, ...] = ()
    sources: Mapping[str, str] = field(default_factory=dict)
    files: Mapping[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)


def clear_previous_search(output_dir: Path) -> None:
    """Remove what an earlier search left (``raw/metaeuk/`` and the ``evidence/metaeuk*`` files), so a rerun holds only its own files and a stale
    table is never read as the answer of a run that failed."""
    shutil.rmtree(raw_directory(output_dir, TOOL), ignore_errors=True)
    for stale in evidence_directory(output_dir).glob("metaeuk*"):
        stale.unlink()


def _append_console(console: Path, name: str, argv: Sequence[str], text: str) -> None:
    with open(console, "a", encoding="utf-8") as handle:
        handle.write(f"\n$ [{name}] {' '.join(argv)}\n{text}")


def _run_module(name: str, argv: Sequence[str], *, limit: TimeLimit, env: Mapping[str, str], cwd: Path, console: Path, work: Path) -> tuple[float, str]:
    """Run one module under the search's shared limit; its output is kept in ``console`` (with the command that produced it) whether it
    succeeded or not. Returns the wall time and the module's own console text."""
    module_console = work / f"{name}.console"
    work.mkdir(parents=True, exist_ok=True)
    try:
        elapsed = run_predictor_process(argv, limit=limit, env=env, cwd=cwd, console=module_console)
    finally:
        text = module_console.read_text(encoding="utf-8", errors="replace") if module_console.is_file() else ""
        _append_console(console, name, argv, text)
    return elapsed, text


def _tsv_text(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ev.format_table(columns, rows), encoding="utf-8")
    return path


def run_metaeuk_search(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
    min_intron: int | None = None,
    split_memory_limit: str | None = None,
    allow_overlaps: bool | None = None,
) -> SearchResult:
    """Search the guard's sequence against the evidence database with MetaEuk and leave the layout of the module docstring in ``output_dir``.

    ``cpus`` is MetaEuk's ``--threads``; ``limit`` bounds all six modules together; ``required`` marks the run as one the strategy cannot do
    without. ``min_intron`` (``None``: MetaEuk's default) is refused below the floor; ``split_memory_limit`` defaults to the policy's;
    ``allow_overlaps`` (``None``: the policy's, on since T578) is ``reduceredundancy --overlap 1``.
    A failure the tool or its output explains is a ``failed`` run record, never an exception (a programming error still propagates); an
    option below the floor is raised, since no caller may ask for it.
    """
    check_min_intron(min_intron)
    options = predictexons_options(cpus, split_memory_limit=split_memory_limit, min_intron=min_intron)
    overlaps = same_strand_overlaps_allowed() if allow_overlaps is None else bool(allow_overlaps)
    method = metaeuk_method()
    raw = raw_directory(output_dir, TOOL)
    work = raw / WORK_DIRECTORY
    commands: dict[str, list[str]] = {}
    times: dict[str, float] = {}
    parameters: dict[str, Any] = {
        "threads": cpus,
        "split_memory_limit": split_memory_limit or metaeuk_split_memory_limit(),
        "same_strand_overlaps_allowed": overlaps,
    }
    elapsed_total: float | None = None
    started = time.monotonic()
    try:
        problem = env_problem()
        if problem:
            raise PredictorError(problem)
        problems = evidence_problems()
        if problems:
            raise PredictorError("The protein evidence is not usable: " + " ".join(problems))
        record_id = guard.record_id or ""
        if "|" in record_id or any(char.isspace() for char in record_id):
            raise PredictorError(
                f"The record id {record_id!r} holds a '|' or a space, which MetaEuk's headers (fields separated by '|') cannot carry; "
                "rename the record and run again."
            )
        check_database_order()
        provenance = database_provenance()
        parameters["database"] = provenance
        database = metaeuk_database_prefix()
        light_table = light_table_path()
        lookup = database.with_name(database.name + ".lookup")

        clear_previous_search(output_dir)
        sequence = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        commands = search_commands(sequence, work, raw, database, options, allow_overlaps=overlaps)
        parameters["commands"] = commands
        parameters["input_length_bp"] = guard.length
        parameters["contig"] = record_id
        parameters["min_intron_floor"] = min_intron_floor()
        console = raw / CONSOLE_FILE
        console.write_text("", encoding="utf-8")
        env = predictor_environment(metaeuk_env_bin(), cpus)  # type: ignore[arg-type]
        rss_before = children_peak_rss_bytes()
        console_text: dict[str, str] = {}
        for name in MODULES:
            times[name], console_text[name] = _run_module(name, commands[name], limit=limit, env=env, cwd=raw, console=console, work=work)
        rss_after = children_peak_rss_bytes()
        parameters["module_wall_time_s"] = {name: round(seconds, 3) for name, seconds in times.items()}
        shutil.rmtree(work, ignore_errors=True)
        for name in UNKEPT_CALLS_OUTPUTS:
            (raw / name).unlink(missing_ok=True)

        effective = parse_effective_options(console_text["predictexons"])
        parameters["effective_options"] = effective
        parameters["prefilter_splits"] = prefilter_splits(console_text["predictexons"])
        if int(effective["min_intron"]) < min_intron_floor():
            raise PredictorError(f"MetaEuk ran with a minimal intron length of {effective['min_intron']}, below the floor {min_intron_floor()}")
        if min_intron is not None and int(effective["min_intron"]) != min_intron:
            raise PredictorError(f"MetaEuk ran with a minimal intron length of {effective['min_intron']}, not the {min_intron} asked for")
        if effective.get("version") != METAEUK_VERSION:
            raise PredictorError(f"MetaEuk {effective.get('version')} ran, but {METAEUK_VERSION} is pinned: {HELPER_ENV_HINT}.")
        limit_bytes = int(TOOL_DEFAULTS["gene_prediction"]["metaeuk_peak_rss_limit_bytes"])
        parameters["peak_rss_limit_bytes"] = limit_bytes
        if rss_after is not None and (rss_before is None or rss_after > rss_before):
            parameters["peak_rss_bytes"] = rss_after
        else:
            parameters["peak_rss_bytes"] = None
            parameters["peak_rss_note"] = "not above the resident size of an earlier child process of this run, so MetaEuk's own is not known"
        if parameters["peak_rss_bytes"] is not None and parameters["peak_rss_bytes"] > limit_bytes:
            raise PredictorError(
                f"MetaEuk's peak resident size, {parameters['peak_rss_bytes'] / 1024**3:.1f} GB, is above the step's {limit_bytes / 1024**3:.0f} GB. "
                "The evidence was not lowered to fit; lower metaeuk_split_memory_limit (TOOL_DEFAULTS['gene_prediction']) or give the step more memory."
            )

        hits = ev.assemble_hits(
            ev.read_headers_map(raw / RAW_CALLS_MAP),
            ev.read_headers_map(raw / RAW_PREDICTIONS_MAP),
            ev.read_groups(raw / RAW_GROUPS),
            ev.read_cds_rows(raw / RAW_PREDICTIONS_GFF),
            allow_overlaps=overlaps,
        )
        keys = {hits.target_keys[call.key] for call in hits.calls}
        sources = ev.resolve_sources(hits, ev.read_lookup(lookup, keys))
        light_ids = {target for target, source in sources.items() if source == ev.SOURCE_LIGHT_SET}
        rows = ev.hit_rows(hits, sources, read_light_set_rows(light_table, light_ids))
        preselected = ev.preselect(hits, sources)

        evidence_dir = evidence_directory(output_dir)
        hits_path = _tsv_text(evidence_dir / HITS_FILE, ev.HITS_COLUMNS, rows)
        preselection_path = evidence_dir / PRESELECTION_FILE
        preselection_path.write_text(ev.format_preselection(preselected), encoding="utf-8")
        track_path = evidence_dir / EVM_TRACK_FILE
        track_path.write_text(ev.format_evm_track(hits.predictions), encoding="utf-8")

        by_set: dict[str, int] = {}
        for row in rows:
            by_set[row["set"]] = by_set.get(row["set"], 0) + 1
        orthodb_calls = by_set.get(ev.SOURCE_ORTHODB, 0)
        light_calls = len(rows) - orthodb_calls
        targets = {source: sum(1 for value in sources.values() if value == source) for source in (ev.SOURCE_LIGHT_SET, ev.SOURCE_ORTHODB)}
        parameters.update(
            {
                "calls": len(hits.calls),
                "predictions": len(hits.predictions),
                "suppressed_representatives": len(hits.suppressed),
                "suppressed": [
                    {
                        "key": call.key,
                        "bitscore": call.bitscore,
                        "evalue": call.evalue,
                        "exons": len(call.exons),
                        "calls_in_group": len(hits.groups[call.key]),
                        "overlapped_by": hits.suppressed_by[call.key],
                    }
                    for call in hits.suppressed
                ],
                "calls_by_set": dict(sorted(by_set.items())),
                "calls_light_set": light_calls,
                "calls_orthodb": orthodb_calls,
                "targets_light_set": targets[ev.SOURCE_LIGHT_SET],
                "targets_orthodb": targets[ev.SOURCE_ORTHODB],
                "preselected_orthodb_proteins": len(preselected),
                "light_set_aligned_in_full": True,
                "evm_source": ev.EVM_PROTEIN_SOURCE,
            }
        )
        elapsed_total = time.monotonic() - started
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="protein_evidence",
            state="answered",
            required=required,
            method=metaeuk_method(),
            version=METAEUK_VERSION,
            commit=METAEUK_COMMIT,
            argv=commands["predictexons"],
            parameters=parameters,
            genes_called=None,
            wall_time_s=round(elapsed_total, 3),
            raw_dir=f"raw/{TOOL}",
            note=(
                f"{len(hits.calls)} call(s) in {len(hits.predictions)} prediction(s) from {targets[ev.SOURCE_LIGHT_SET]} light-set and "
                f"{targets[ev.SOURCE_ORTHODB]} OrthoDB protein(s); {len(preselected)} OrthoDB protein(s) pre-selected for miniprot; "
                + (f"{len(hits.suppressed)} representative(s) left out of the predictions by MetaEuk's same-strand overlap rule; " if hits.suppressed else "")
                + ("--overlap 1: every representative is in the predictions, overlapping ones included; " if overlaps else "")
                + "evidence only: no MetaEuk model is a gene"
            ),
        )
        run_path = run_record_path(output_dir)
        run_path.write_text(
            json.dumps({"run": run.model_dump(mode="json"), "calls": len(hits.calls), "predictions": len(hits.predictions)}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        files = {
            "sequence": sequence,
            "console": console,
            "raw_predictions_fasta": raw / RAW_PREDICTIONS_FASTA,
            "raw_predictions_codon": raw / RAW_PREDICTIONS_CODON,
            "raw_predictions_headers_map": raw / RAW_PREDICTIONS_MAP,
            "raw_predictions_gff": raw / RAW_PREDICTIONS_GFF,
            "raw_calls_headers_map": raw / RAW_CALLS_MAP,
            "raw_groups": raw / RAW_GROUPS,
            "hits_tsv": hits_path,
            "preselection_tsv": preselection_path,
            "evm_track_gff3": track_path,
            "run_json": run_path,
        }
        return SearchResult(run=run, hits=hits, preselected=tuple(preselected), sources=sources, files={k: v for k, v in files.items() if v.is_file()})
    except (PredictorError, MetaeukError, ev.EvidenceError) as exc:
        shutil.rmtree(work, ignore_errors=True)
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="protein_evidence",
            state="failed",
            required=required,
            reasons=[StepStatusReason(reason=str(exc), count=1)],
            method=method,
            version=METAEUK_VERSION,
            commit=METAEUK_COMMIT,
            argv=commands.get("predictexons", []),
            parameters=parameters,
            wall_time_s=round(time.monotonic() - started if elapsed_total is None else elapsed_total, 3),
            raw_dir=f"raw/{TOOL}" if raw.exists() else None,
        )
        return SearchResult(run=run)
