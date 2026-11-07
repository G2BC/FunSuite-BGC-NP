"""TSEBRA as the consensus of Gene Prediction's strategy ``combined`` (T559, T561 N7, ``docs/gene_prediction.md`` §4.11).

TSEBRA v1.1.2.5 (Gabriel, Hoff, Brůna, Borodovsky and Stanke, *BMC Bioinformatics* 22:566, 2021, doi:10.1186/s12859-021-04482-0; ``Gaius-Augustus/TSEBRA``, tag ``v1.1.2.5``
= commit ``c87ba3a82df40953d2a9bc19f770b676ad389949``; Artistic License 2.0: ``bin/LICENSE.txt`` of the release and the README's *Licence* section, and bioconda's package
metadata) selects transcripts from several gene sets by how well intron and start/stop-codon hints support them. It runs as its own process in the ``funsuite-tsebra``
helper environment (``workflow/envs/tsebra.yaml``: bioconda's noarch ``tsebra`` 1.1.2.5); it is never imported and nothing is downloaded at run time.

**What FunSuite gives it** (the formats are the README's, read at the tag):

* **Gene sets**: one GTF per predictor that answered (``raw/tsebra/gene_sets/<tool>.gtf``), made from the models that passed the intact-model gate (:mod:`.gate`) so the
  consensus chooses among intact models and never leaves a locus to a model the gate would reject: ``gene``, ``transcript``, ``CDS`` (with the phase the model implies, the
  stop codon included, as AUGUSTUS' GTF has it and as TSEBRA's own start/stop derivation assumes), ``exon``, ``start_codon`` and ``stop_codon`` lines. The start and stop
  lines are written explicitly: TSEBRA 1.1.2.5 does **not** derive them when they are missing (``Transcript.find_start_stop_codon`` creates the empty lists first and then tests
  for their absence, so its fallback never adds a line: read in ``bin/genome_anno.py`` and shown by the unit test of this module), and a model with no start or stop line
  could never be supported at its ends. A model cut by the sequence's end has no line for the end that is cut.
* **Hints** (``raw/tsebra/hints.gff``): ``intron``, ``start`` and ``stop`` hints from the **intact** miniprot alignments (T558; ``src=P``, ``mult`` the number of alignments
  that give the same hint), as TSEBRA's README specifies; ``method`` ``funsuite-heuristic:miniprot-hints``. The upstream converter ``tomasbruna/miniprothint`` was not used:
  it reads the output of ``miniprot --aln`` scored by a second program (``miniprot_boundary_scorer``, built from source) and applies BRAKER's thresholds, where Gene Prediction already
  has the alignments it classified, intact or lesion-flagged, in one run; the hints say the same thing in the same file format. The start hint is written for an alignment that begins at the
  protein's first residue on a methionine codon (miniprot's ``da`` 0), the stop hint for one that is followed by a stop codon (miniprot's ``stop_codon`` line); the intron hints are
  the gaps between the exons of the alignment. Alignments that flag a lesion give no hint.
* **The configuration** (``raw/tsebra/tsebra.cfg``): TSEBRA's own ``config/default.cfg`` of the tag (``TOOL_DEFAULTS["gene_prediction"]["combined"]["tsebra"]``): the card sets no
  value. With it a multi-exon transcript needs every one of its introns supported by a hint (``intron_support`` 1.0; ``stasto_support`` 2 can never be reached), a
  transcript without introns is always kept, and between two overlapping supported transcripts the one with the better scores wins (``e_1`` to ``e_4``). **A locus where
  no transcript has hint support is left empty**: that is what the rescue (:mod:`.rescue`) is for.

**What it gives back**: ``tsebra.gtf`` (the selected transcripts, ids ``anno<k>.<id>`` where ``<k>`` is the position of the gene set in the ``-g`` list) and, with ``-s``,
``scores.tab`` (each transcript's two support fractions and two scores). Transcripts that overlap in the same reading frame and survive together are one TSEBRA *gene*
(isoforms); Gene Prediction keeps one model per locus, so the strategy chooses among them with the rule of :mod:`.rescue`.

Coordinates are 1-based inclusive, strand ``1`` / ``-1``; TSEBRA's GTF is 1-based inclusive with ``+`` / ``-``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..consolidation.models import GenePredictorRun, StepStatusReason, heuristic_method, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, env_prefix, tool_subprocess_env, unset_variable_note
from .gate import GateModel, implied_phases
from .runner import CONSOLE_FILE, PredictorError, predictor_environment, raw_directory, run_predictor_process

if TYPE_CHECKING:
    from .miniprot import MiniprotAlignment

#: The ``funsuite setup`` tool, the tool id of the run record and the name in ``method``.
TOOL = "tsebra"
TOOL_NAME = "TSEBRA"
BINARY = "tsebra.py"
TSEBRA_ENV_VAR = "FUNSUITE_TSEBRA_ENV"
TSEBRA_ENV_FILE = "workflow/envs/tsebra.yaml"
TSEBRA_ENV_NAME = "funsuite-tsebra"

TSEBRA_VERSION = "1.1.2.5"
TSEBRA_TAG = "v1.1.2.5"
TSEBRA_COMMIT = "c87ba3a82df40953d2a9bc19f770b676ad389949"
TSEBRA_REPO_URL = "https://github.com/Gaius-Augustus/TSEBRA"
TSEBRA_LICENCE = "Artistic License 2.0 (bin/LICENSE.txt of the release, the README's Licence section, bioconda's package metadata)"
TSEBRA_PAPER = "Gabriel L, Hoff KJ, Brůna T, Borodovsky M, Stanke M. TSEBRA: transcript selector for BRAKER. BMC Bioinformatics 22:566 (2021), doi:10.1186/s12859-021-04482-0"
#: The sha256 of ``config/default.cfg`` of the tag, which :func:`config_text` reproduces value for value (a test compares the values).
TSEBRA_DEFAULT_CFG_SHA256 = "3ff8d0daa66e1f5562bee346808d550b4901b2b3587a2f74b551e9458c68221d"

HINTS_METHOD = heuristic_method("miniprot-hints")

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {TSEBRA_ENV_FILE} (conda env '{TSEBRA_ENV_NAME}') and stores {TSEBRA_ENV_VAR} in the funsuite environments; "
    f"otherwise point {TSEBRA_ENV_VAR} at that environment's prefix or bin/ directory; nothing is installed at run time"
)

#: The files of a run, under ``raw/tsebra/``.
GENE_SETS_DIRECTORY = "gene_sets"
HINTS_FILE = "hints.gff"
CONFIG_FILE = "tsebra.cfg"
OUTPUT_FILE = "tsebra.gtf"
SCORES_FILE = "scores.tab"
TRANSCRIPTS_FILE = "transcripts.tsv"
GTF_SOURCE_COLUMN = "funsuite"


class TsebraError(RuntimeError):
    """TSEBRA could not run, or wrote something FunSuite cannot use."""


def tsebra_method() -> str:
    """``upstream:tsebra@1.1.2.5``: the provenance label of every value TSEBRA gave."""
    return upstream_method(TOOL, TSEBRA_VERSION)


def settings() -> dict[str, Any]:
    """``TOOL_DEFAULTS["gene_prediction"]["combined"]["tsebra"]``."""
    return TOOL_DEFAULTS["gene_prediction"]["combined"]["tsebra"]


# ---------------------------------------------------------------------------------------------
# The helper environment and the pre-flight
# ---------------------------------------------------------------------------------------------


def tsebra_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_TSEBRA_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(TSEBRA_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``tsebra.py`` missing from its ``bin/``."""
    bin_dir = tsebra_env_bin()
    if bin_dir is None:
        return f"The TSEBRA environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(TSEBRA_ENV_VAR)}"
    binary = bin_dir / BINARY
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        return f"{TSEBRA_ENV_VAR} names {bin_dir}, which lacks '{BINARY}': {HELPER_ENV_HINT}."
    return None


def tsebra_binary() -> Path:
    problem = env_problem()
    if problem:
        raise TsebraError(problem)
    bin_dir = tsebra_env_bin()
    assert bin_dir is not None
    return bin_dir / BINARY


def installed_version() -> str | None:
    """The version of the ``tsebra`` conda package installed in the helper env, read from its ``conda-meta`` record (``None``: no such record).

    TSEBRA has no ``--version`` option; the package record is what ``conda`` installed from the release, so it is the version the environment holds."""
    prefix = env_prefix(TSEBRA_ENV_VAR)
    if prefix is None:
        return None
    for record in sorted((prefix / "conda-meta").glob("tsebra-*.json")):
        try:
            data = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("name") == "tsebra":
            return str(data.get("version"))
    return None


def check_tsebra_health() -> dict[str, Any]:
    """Health record of the ``tsebra`` tool id (the ``check_tool_health`` shape): the helper env, ``tsebra.py`` in its ``bin/``, the pinned version of the installed
    package and an answer to ``tsebra.py --help`` (which imports TSEBRA's modules and numpy). Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    version = installed_version()
    status["version"] = version
    if version != TSEBRA_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"{TSEBRA_ENV_VAR} holds tsebra {version or 'with no conda-meta record'}, but {TSEBRA_VERSION} is pinned. Recreate the environment from {TSEBRA_ENV_FILE}; nothing is installed at run time."
        )
        return status
    bin_dir = tsebra_env_bin()
    assert bin_dir is not None
    try:
        result = run_process(
            [str(tsebra_binary()), "--help"],
            limit=TimeLimit.probe(f"'tsebra.py --help' of {bin_dir}"),
            capture_output=True,
            text=True,
            check=False,
            env=tool_subprocess_env(bin_dir),
        )
    except (OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(f"'tsebra.py --help' could not run: {exc}")
        return status
    if result.returncode != 0 or "TSEBRA" not in (result.stdout or ""):
        status["ready"] = False
        tail = ((result.stderr or "") + (result.stdout or "")).strip()[-400:]
        status["errors"].append(f"'tsebra.py --help' failed (exit {result.returncode}): {tail}")
    return status


# ---------------------------------------------------------------------------------------------
# The gene sets
# ---------------------------------------------------------------------------------------------


def _codon_lines(model: GateModel) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    """``(start codon, stop codon)`` as ``(first base, last base)`` of the codon on the sequence, or ``None`` where the end is cut by the sequence or the end exon is shorter than a codon."""
    first_start, first_end = model.segments[0]
    last_start, last_end = model.segments[-1]
    if model.strand == 1:
        start = (first_start, first_start + 2) if not model.partial_5 and first_end - first_start + 1 >= 3 else None
        stop = (last_end - 2, last_end) if not model.partial_3 and last_end - last_start + 1 >= 3 else None
    else:
        start = (last_end - 2, last_end) if not model.partial_5 and last_end - last_start + 1 >= 3 else None
        stop = (first_start, first_start + 2) if not model.partial_3 and first_end - first_start + 1 >= 3 else None
    return start, stop


def gtf_lines(model: GateModel, seqid: str, transcript_id: str, gene_id: str) -> list[str]:
    """The GTF lines of one model, in the order TSEBRA expects (module docstring): ``gene``, ``transcript``, then for each part its ``CDS`` and ``exon``, then the start and stop codons."""
    strand = "+" if model.strand == 1 else "-"
    source = GTF_SOURCE_COLUMN
    attributes = f'transcript_id "{transcript_id}"; gene_id "{gene_id}";'
    transcript_order = list(model.segments) if model.strand == 1 else list(reversed(model.segments))
    phases = dict(zip(transcript_order, implied_phases([end - start + 1 for start, end in transcript_order], model.codon_start - 1), strict=True))

    def row(feature: str, start: int, end: int, phase: str, tail: str, score: str = ".") -> str:
        return "\t".join([seqid, source, feature, str(start), str(end), score, strand, phase, tail])

    lines = [
        row("gene", model.start, model.end, ".", gene_id),
        row("transcript", model.start, model.end, ".", transcript_id),
    ]
    for start, end in model.segments:
        lines.append(row("CDS", start, end, str(phases[(start, end)]), attributes))
        lines.append(row("exon", start, end, ".", attributes))
    start_codon, stop_codon = _codon_lines(model)
    if start_codon is not None:
        lines.append(row("start_codon", start_codon[0], start_codon[1], "0", attributes))
    if stop_codon is not None:
        lines.append(row("stop_codon", stop_codon[0], stop_codon[1], "0", attributes))
    return lines


@dataclass(frozen=True)
class GeneSet:
    """One predictor's gene set as written for TSEBRA: its tool id, the position in the ``-g`` list (``anno<index>``), the file and the models (tool id, candidate id,
    TSEBRA transcript id) in file order."""

    tool: str
    index: int
    path: Path
    members: tuple[tuple[str, str, str], ...]


def write_gene_sets(models_by_tool: Mapping[str, Sequence[GateModel]], seqid: str, directory: Path) -> list[GeneSet]:
    """Write ``<directory>/<tool>.gtf`` for each tool with at least one model, in the order of ``models_by_tool``. Transcript ids are ``<tool>.<n>`` (``n`` from 1 in file order)."""
    directory.mkdir(parents=True, exist_ok=True)
    sets: list[GeneSet] = []
    for tool, models in models_by_tool.items():
        if not models:
            continue
        ordered = sorted(models, key=lambda m: (m.start, m.end, m.strand, m.candidate.candidate_id))
        members: list[tuple[str, str, str]] = []
        lines: list[str] = []
        for number, model in enumerate(ordered, start=1):
            transcript_id = f"{tool}.{number}"
            lines.extend(gtf_lines(model, seqid, transcript_id, f"g.{tool}.{number}"))
            members.append((tool, model.candidate.candidate_id, transcript_id))
        path = directory / f"{tool}.gtf"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        sets.append(GeneSet(tool=tool, index=len(sets) + 1, path=path, members=tuple(members)))
    return sets


# ---------------------------------------------------------------------------------------------
# The hints
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HintRecord:
    """One hint in TSEBRA's file: type (``intron``, ``start`` or ``stop``), 1-based inclusive span, strand and ``mult`` (how many alignments give it)."""

    seqid: str
    type: str
    start: int
    end: int
    strand: int
    mult: int


def hints_from_alignments(alignments: Sequence[MiniprotAlignment], classes: Mapping[str, str], *, intact: str = "intact") -> list[HintRecord]:
    """The intron, start and stop hints of the **intact** alignments (module docstring), each counted by the alignments that give it, ascending by start.

    * an ``intron`` hint for every gap between two consecutive exons of the alignment (the intron's first and last base);
    * a ``start`` hint (the codon's three bases) for an alignment that begins at the protein's first residue on a methionine codon (``query_start`` 0, ``start_distance`` 0);
    * a ``stop`` hint (the three bases of miniprot's ``stop_codon`` line) for an alignment that is followed by a stop codon, when that codon lies in one piece.
    """
    counts: Counter[tuple[str, str, int, int, int]] = Counter()
    for alignment in alignments:
        if classes.get(alignment.alignment_id) != intact:
            continue
        exons = sorted(alignment.exons, key=lambda exon: exon.start)
        for before, after in zip(exons, exons[1:], strict=False):
            counts[(alignment.contig, "intron", before.end + 1, after.start - 1, alignment.strand)] += 1
        if alignment.query_start == 0 and alignment.start_distance == 0:
            first, last = exons[0], exons[-1]
            if alignment.strand == 1 and first.end - first.start + 1 >= 3:
                counts[(alignment.contig, "start", first.start, first.start + 2, 1)] += 1
            elif alignment.strand == -1 and last.end - last.start + 1 >= 3:
                counts[(alignment.contig, "start", last.end - 2, last.end, -1)] += 1
        if alignment.stop_codon is not None and alignment.stop_codon[1] - alignment.stop_codon[0] == 2:
            counts[(alignment.contig, "stop", alignment.stop_codon[0], alignment.stop_codon[1], alignment.strand)] += 1
    return [
        HintRecord(seqid=seqid, type=kind, start=start, end=end, strand=strand, mult=mult)
        for (seqid, kind, start, end, strand), mult in sorted(counts.items(), key=lambda item: (item[0][2], item[0][3], item[0][1], item[0][4]))
    ]


def hints_text(hints: Sequence[HintRecord], *, source: str, program: str = "miniprot") -> str:
    """TSEBRA's hint file (``src=`` mandatory, ``mult=`` the count; README, *Hint Files*): GFF with nine columns, score ``0`` and phase ``.`` (``0`` for start and stop)."""
    rows = []
    for hint in hints:
        phase = "." if hint.type == "intron" else "0"
        rows.append("\t".join([hint.seqid, program, hint.type, str(hint.start), str(hint.end), "0", "+" if hint.strand == 1 else "-", phase, f"src={source};mult={hint.mult};"]))
    return "".join(row + "\n" for row in rows)


# ---------------------------------------------------------------------------------------------
# The configuration
# ---------------------------------------------------------------------------------------------


def _number(value: float | int) -> str:
    return str(int(value)) if float(value).is_integer() and not isinstance(value, float) else repr(float(value))


def config_text(values: Mapping[str, Any] | None = None) -> str:
    """TSEBRA's configuration file (README, *Configuration File*): the weights of the hint sources, the two support fractions and ``e_1`` to ``e_4``, as upstream's
    ``config/default.cfg`` states them (comments included in the same words), from ``TOOL_DEFAULTS``."""
    values = values or settings()
    weights = values["weights"]
    lines = [
        "# Weight for each hint source",
        "# Values have to be >= 0",
        *(f"{name} {_number(weights[name])}" for name in ("P", "E", "C", "M")),
        "# Required fraction of supported introns or supported start/stop-codons for a transcript",
        "# Values have to be in [0,1]",
        f"intron_support {_number(values['intron_support'])}",
        f"stasto_support {_number(values['stasto_support'])}",
        "# Allowed difference for each feature ",
        "# Values have to be in [0,1]",
        *(f"e_{n} {_number(values[f'e_{n}'])}" for n in (1, 2, 3)),
        f"e_4 {_number(values['e_4'])}",
    ]
    return "\n".join(lines) + "\n"


def parse_config(text: str) -> dict[str, float]:
    """The ``name value`` pairs of a TSEBRA configuration (comment lines skipped), as TSEBRA's ``set_parameter`` reads them."""
    found: dict[str, float] = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, value = line.split(" ", 1)
        found[name] = float(value)
    return found


# ---------------------------------------------------------------------------------------------
# What TSEBRA wrote
# ---------------------------------------------------------------------------------------------

_TRANSCRIPT_ID = re.compile(r"^anno(\d+)\.(.+)$")


@dataclass(frozen=True)
class SelectedTranscript:
    """A transcript of TSEBRA's output: the model it is (tool and candidate id), TSEBRA's gene (the isoforms that overlap in one frame share it) and its scores."""

    tool: str
    candidate_id: str
    transcript_id: str
    gene: str


def parse_output(gtf: Path, sets: Sequence[GeneSet]) -> list[SelectedTranscript]:
    """The transcripts of ``tsebra.gtf``, mapped back to the models they were made from. A transcript that no gene set holds is a :class:`TsebraError`."""
    members = {(item.index, member[2]): member for item in sets for member in item.members}
    genes: dict[str, str] = {}
    transcripts: list[str] = []
    with open(gtf, encoding="utf-8") as handle:
        for line in handle:
            columns = line.rstrip("\n").split("\t")
            if len(columns) < 9:
                continue
            if columns[2] == "transcript":
                transcripts.append(columns[8].strip())
            elif columns[2] == "CDS":
                match = re.search(r'transcript_id "([^"]+)"; gene_id "([^"]+)"', columns[8])
                if match:
                    genes[match.group(1)] = match.group(2)
    selected: list[SelectedTranscript] = []
    for name in transcripts:
        found = _TRANSCRIPT_ID.match(name)
        member = members.get((int(found.group(1)), found.group(2))) if found else None
        if member is None:
            raise TsebraError(f"{gtf} holds the transcript {name!r}, which is in none of the gene sets given to TSEBRA")
        selected.append(SelectedTranscript(tool=member[0], candidate_id=member[1], transcript_id=member[2], gene=genes.get(name, "")))
    return selected


SCORE_NAMES = ("intron_support", "stasto_support", "intron_score", "stasto_score")


def parse_scores(path: Path, sets: Sequence[GeneSet]) -> dict[tuple[str, str], dict[str, float]]:
    """TSEBRA's ``--score_tab`` by model ``(tool, candidate id)``: ``intron_support`` and ``stasto_support`` (fractions of the transcript's introns and of its start and stop
    codons the hints support) and the two standardised scores of the summed hint multiplicities, ``intron_score`` and ``stasto_score``. TSEBRA 1.1.2.5's header names six
    columns (``s1`` to ``s4``) but each row holds the four values of ``features.py`` (``feature_vector``): the table is read by what the rows hold."""
    members = {(item.index, member[2]): member for item in sets for member in item.members}
    scores: dict[tuple[str, str], dict[str, float]] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            found = re.match(r"^anno(\d+);(.+)$", fields[0])
            member = members.get((int(found.group(1)), found.group(2))) if found else None
            if member is None or len(fields) < 1 + len(SCORE_NAMES):
                continue
            scores[(member[0], member[1])] = {name: float(value) for name, value in zip(SCORE_NAMES, fields[1 : 1 + len(SCORE_NAMES)], strict=True)}
    return scores


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TsebraResult:
    """What one TSEBRA run left: its run record (role ``consensus``), the selected transcripts and the support scores, and the files."""

    run: GenePredictorRun
    selected: tuple[SelectedTranscript, ...] = ()
    scores: Mapping[tuple[str, str], Mapping[str, float]] = field(default_factory=dict)
    sets: tuple[GeneSet, ...] = ()
    hints: tuple[HintRecord, ...] = ()
    files: Mapping[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)


def tsebra_command(binary: Path, sets: Sequence[GeneSet], hints: Path | None, config: Path, output: Path, scores: Path) -> list[str]:
    """TSEBRA's command line (README, *Usage*): ``-g`` the gene sets, ``-e`` the hint file, ``-c`` the configuration, ``-o`` the output and ``-s`` the transcript scores."""
    command = [str(binary), "-g", ",".join(str(item.path) for item in sets)]
    if hints is not None:
        command += ["-e", str(hints)]
    command += ["-c", str(config), "-o", str(output), "-s", str(scores)]
    if settings()["filter_single_exon_genes"]:
        command.append("--filter_single_exon_genes")
    if settings()["ignore_tx_phase"]:
        command.append("--ignore_tx_phase")
    return command


def run_tsebra(
    models_by_tool: Mapping[str, Sequence[GateModel]],
    hints: Sequence[HintRecord],
    *,
    seqid: str,
    output_dir: Path,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> TsebraResult:
    """Run TSEBRA on the predictors' gate-kept models with the hints (module docstring) and leave its files in ``raw/tsebra/`` of ``output_dir``.

    A failure the tool or its output explains is a ``failed`` run record, never an exception (a programming error still propagates).
    """
    method = tsebra_method()
    directory = raw_directory(output_dir, TOOL)
    parameters: dict[str, Any] = {
        "config": {key: value for key, value in settings().items() if key not in ("version", "commit")},
        "config_defaults_of": f"{TSEBRA_REPO_URL}/blob/{TSEBRA_TAG}/config/default.cfg (sha256 {TSEBRA_DEFAULT_CFG_SHA256})",
        "hints": {"method": HINTS_METHOD, "source": settings()["hint_source"], "converter": "funsuite-heuristic:miniprot-hints (not tomasbruna/miniprothint: see the module docstring)"},
        "pythonhashseed": "0",
    }
    argv: list[str] = []
    started = time.monotonic()
    try:
        problem = env_problem()
        if problem:
            raise PredictorError(problem)
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir(parents=True, exist_ok=True)
        sets = write_gene_sets(models_by_tool, seqid, directory / GENE_SETS_DIRECTORY)
        if not sets:
            raise PredictorError("no predictor gave a gate-kept model: there is nothing for TSEBRA to select from")
        hints_path: Path | None = None
        if hints:
            hints_path = directory / HINTS_FILE
            hints_path.write_text(hints_text(hints, source=str(settings()["hint_source"])), encoding="utf-8")
        config_path = directory / CONFIG_FILE
        config_path.write_text(config_text(), encoding="utf-8")
        transcripts_path = directory / TRANSCRIPTS_FILE
        transcripts_path.write_text(
            "set\ttool\tcandidate_id\ttranscript_id\n" + "".join(f"anno{item.index}\t{tool}\t{candidate}\t{transcript}\n" for item in sets for tool, candidate, transcript in item.members),
            encoding="utf-8",
        )
        output_path, scores_path = directory / OUTPUT_FILE, directory / SCORES_FILE
        argv = tsebra_command(tsebra_binary(), sets, hints_path, config_path, output_path, scores_path)
        parameters["gene_sets"] = {item.tool: len(item.members) for item in sets}
        parameters["hints"].update(
            {"count": len(hints), "by_type": dict(Counter(hint.type for hint in hints)), "alignments_counted": sum(hint.mult for hint in hints)}
        )
        env = predictor_environment(tsebra_env_bin(), cpus, {"PYTHONHASHSEED": "0"})  # type: ignore[arg-type]
        seconds = run_predictor_process(argv, limit=limit, env=env, cwd=directory, console=directory / CONSOLE_FILE)
        for needed in (output_path, scores_path):
            if not needed.is_file():
                raise PredictorError(f"TSEBRA exited 0 but wrote no {needed.name}")
        selected = parse_output(output_path, sets)
        scores = parse_scores(scores_path, sets)
        parameters["transcripts_in"] = sum(len(item.members) for item in sets)
        parameters["transcripts_selected"] = len(selected)
        parameters["genes_selected"] = len({item.gene for item in selected})
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="consensus",
            state="answered",
            required=required,
            method=method,
            version=TSEBRA_VERSION,
            commit=TSEBRA_COMMIT,
            argv=argv,
            parameters=parameters,
            genes_called=len(selected),
            wall_time_s=round(seconds, 3),
            raw_dir=f"raw/{TOOL}",
            note=(
                f"{len(selected)} of {parameters['transcripts_in']} transcript(s) of {len(sets)} gene set(s) selected with {len(hints)} hint(s) "
                f"({parameters['hints']['alignments_counted']} intact-alignment hint count(s)); a locus without hint support is left to the rescue"
            ),
        )
        files = {
            "gene_sets": directory / GENE_SETS_DIRECTORY,
            "config": config_path,
            "transcripts": transcripts_path,
            "gtf": output_path,
            "scores": scores_path,
            "console": directory / CONSOLE_FILE,
            **({"hints": hints_path} if hints_path is not None else {}),
        }
        return TsebraResult(run=run, selected=tuple(selected), scores=scores, sets=tuple(sets), hints=tuple(hints), files={k: v for k, v in files.items() if v.exists()})
    except (PredictorError, TsebraError) as exc:
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="consensus",
            state="failed",
            required=required,
            reasons=[StepStatusReason(reason=str(exc), count=1)],
            method=method,
            version=TSEBRA_VERSION,
            commit=TSEBRA_COMMIT,
            argv=argv,
            parameters=parameters,
            wall_time_s=round(time.monotonic() - started, 3),
            raw_dir=f"raw/{TOOL}" if directory.exists() else None,
        )
        return TsebraResult(run=run)
