"""Gene Prediction's protein alignments with miniprot 0.18 (T558, board decision 65, ``docs/gene_prediction.md`` section 4.9).

miniprot (Li, 2023; Heng Li's ``lh3/miniprot``, MIT) aligns proteins to the one guarded genomic sequence **with splicing, frameshifts and in-frame
stops**, which no other tool of Gene Prediction models: MetaEuk chains stop-to-stop fragments with a minimal intron and never reports a lesion
(``docs/gene_prediction.md`` section 4.5). Its alignments are **evidence**: they give the support classes and the combiners their intact alignments,
they feed the intact-model gate (:mod:`.gate`) its *lesion alignments* (D6 and D7 of T544), and a few of them are candidate models. miniprot is
run as its own process in the ``funsuite-miniprot`` helper environment (never imported); nothing is downloaded at run time.

**The evidence it aligns** (T545 D1, T561 N5): the light set in full (``light_set.faa``: Swiss-Prot Fungi and the MIBiG 5.0rc1 proteins of
Ascomycota, 42,385 proteins) and the OrthoDB v13.0 Pezizomycotina proteins that MetaEuk selected for this sequence
(``evidence/metaeuk_preselection.tsv`` of :mod:`.metaeuk`, so ``funsuite metaeuk`` runs first with the same output directory). The OrthoDB records are
extracted **by id from the installed partition** in one sequential pass (:func:`extract_orthodb_proteins`): the pre-selection lists 1,000 proteins or
so in a 8.27 GB file of 16.5 million, and the pass takes 5 s on the development host. It was measured against the alternative of
``metaeuk createsubdb`` + ``convert2fasta`` over the MetaEuk database (2.5 s to find the keys in the 440 MB lookup, 0.5 s and 0.6 s for the two
modules: 3.6 s, byte-identical sequences) and kept because it reads the partition FASTA that setup pinned by md5, needs no MMseqs2 database internals
and no temporary database, and both cost seconds beside a miniprot run of minutes. The extracted records are kept verbatim in
``evidence/miniprot_orthodb_proteins.faa``.

**The commands** (miniprot 0.18-r281; the manual and the program's own ``--help`` were read at the pinned release)::

    miniprot -t N -T 1 -d work/genome.mpi input/<record id>.fa
    miniprot -t N --gff --outs 0.3 -p 0.3 -N 100 --outn 100 -G 10000 work/genome.mpi light_set.faa evidence/miniprot_orthodb_proteins.faa > raw/miniprot/alignments.gff

* ``--outs 0.3 -p 0.3 -N 100 --outn 100``: the homology pilot of 2026-10-26 (80 intact genes with simulated lesions, own protein as query) kept 29, 36 and
  25 of 80 mutated copies in a shared index with miniprot's defaults (``--outs 0.99 -p 0.7 -N 30``) and 80 of 80 with these values, because a lesion
  makes the best alignment of a copy score lower than the intact one and the defaults then drop it.
* ``-G 10000``: the longest intron miniprot may chain. Its default (200 kb) lets a chain jump across far exons, and 52% of the false frameshifts and 81%
  of the false stops of the pilot lay in reference introns the alignment did not splice. 10,000 nt is MetaEuk's own ``--max-intron``, 2.9 times the
  longest CDS intron of truth set v3 (3,478 nt), and the value ``-I`` (``min(max(3.6 * sqrt(length), 10000), 300000)``) gives for every sequence Gene Prediction
  accepts (at most 1,192,580 bp). It is named explicitly so the record shows it.
* ``-T``: the genetic code of the gate (table 1); ``-j`` (splice model 1, the general ``GT..AG`` model, right for fungi), ``-J``, ``-F``, ``-O``, ``-E``
  and the rest are miniprot's defaults.
* ``-t``: the run's ``--cpus``; the output does not depend on it (checked: byte-identical at 1 and 4 threads on a real Starship).

**What an alignment is** (:class:`MiniprotAlignment`, parsed from the ``##PAF`` line and the ``mRNA``, ``CDS`` and ``stop_codon`` lines of the GFF3, and cross-checked
against each other). Its class is a FunSuite rule (``funsuite-heuristic:miniprot-alignment-class``) on miniprot's own counts:

* ``intact``: no frameshift (``Frameshift``) and no in-frame stop (``StopCodon``), and the alignment covers at least
  ``TOOL_DEFAULTS["gene_prediction"]["miniprot"]["intact_min_query_coverage"]`` (0.8) of the reference protein (T561 N3). These are the evidence for support and
  the combiners, and the EVM protein track;
* ``partial``: clean but covering less: kept in the table, in no track;
* ``lesion_called`` / ``lesion_unconfirmed``: miniprot flagged a frameshift or a stop. A **single** flagged alignment is not a lesion call: on intact
  RefSeq genes 8.7% (identity at least 0.97) to 25.3% (below 0.3) of single alignments carry a false frameshift or stop (T558 evidence), and the real
  Starship of the tests has one in four. **A lesion call needs at least two independent references from different organisms whose flagged sites lie within
  10 nt of one another on the same strand** (``lesion_min_organisms``, ``lesion_window_nt``; ``funsuite-heuristic:miniprot-lesion-call``) **and the
  alignments that flag it must be at least ``lesion_min_fraction`` (0.5, provisional until T441's held-out genomes calibrate it) of the alignments of that
  strand whose span holds it** (T580, the user's decision of 2026-10-30: with hundreds of references two organisms flag the same misalignment by chance, and
  the alignments that span the site without flagging it see no lesion). A group of sites that has the organisms and not the fraction is a *candidate* that stays
  ``lesion_unconfirmed``, with its fraction in ``evidence/miniprot_lesions.tsv`` and in the run record (``status`` ``unconfirmed_low_fraction``); candidates keep
  their ``LC`` number, so a confirmed call's number does not depend on the fraction and the numbers of the calls kept can have gaps. An organism is
  an NCBI taxon id (the light set's ``taxon_id``, OrthoDB's organism id ``<taxid>_<n>`` before the underscore), so two strains of one species count as two
  organisms: a recorded limit of the rule. Sites of any kind (a frameshift of one reference, a stop of another) cluster together. A flagged alignment
  with no confirmed site is ``lesion_unconfirmed`` and is neither evidence of intactness nor a lesion call.

**Where a lesion is** (:func:`alignment_sites`): miniprot reports counts, not positions, so the positions are read from the alignment's own CIGAR (``cg:Z``) and the
sequence. A frameshift is a ``F`` or ``G`` operation (its nucleotides); an in-frame stop is a codon of a ``M`` (match) or ``D`` (deletion) operation, or the
codon split by a phase-1 or phase-2 intron (``U``, ``V``), that translates to a stop under the genetic code. The two counts are checked against miniprot's own ``fs`` and
``st`` tags; any difference stops the run, so a coordinate is never taken on trust. The sites of the confirmed calls become the gate's :class:`~funsuite_bgc_np.gene_prediction.gate.LesionAlignment`
objects (:attr:`MiniprotResult.lesion_alignments`): a kept model that a consensus of them spans and that stops short of a lesion is flagged
``possible_truncation_at_lesion`` (D6), and a lesion locus with no intact model is a deferred lesion locus, "uncalled" (D7). Pseudogenes are not called (D10).

**Candidates.** An ``intact`` alignment that reaches the protein's C-terminus and ends at a stop codon, and starts at a methionine codon (``da`` 0), is a complete open reading
frame; it becomes one :class:`~funsuite_bgc_np.gene_prediction.candidates.GeneCandidate` (CDS including the stop codon, which miniprot's GFF3 already includes in the last ``CDS`` line, as the predictors' models), one per distinct exon structure
(the best-scoring alignment names it; the number of references and organisms that give the same structure are its attributes). The gate decides whether any is kept; ``candidates/miniprot.tsv``.

**Outputs** (under the step's output directory)::

    raw/miniprot/alignments.gff                  miniprot's own GFF3, unchanged (with its ##PAF lines)
    raw/miniprot/console.txt                     the commands and miniprot's log
    evidence/miniprot_orthodb_proteins.faa       the OrthoDB records aligned, verbatim from the partition
    evidence/miniprot_alignments.tsv             every alignment with its class
    evidence/miniprot_lesions.tsv                every flagged site and the call it belongs to
    evidence/miniprot_protein_alignments.gff3    the EVM PROTEIN track (intact alignments only)
    evidence/miniprot.run.json                   the run record (GenePredictorRun, role ``protein_evidence``)
    candidates/miniprot.tsv                      the candidate models

The EVM track follows ``EvmUtils/misc/miniprot_GFF_2_EVM_alignment_GFF3.py`` of EVidenceModeler 2.1.0 (read at the tag): each ``CDS`` line of an alignment becomes a
``nucleotide_to_protein_match`` of evidence type ``miniprot_protAln`` whose score is the exon's identity as a percentage, with miniprot's phase and its ``Target`` (protein name and the
exon's protein coordinates); the exons of one alignment share ``ID``. The ``stop_codon`` line is not part of the track.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio.Data import CodonTable
from Bio.Seq import Seq

from ..consolidation.models import GenePredictorRun, StepStatusReason, heuristic_method, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note
from . import evidence as ev
from .candidates import CandidateSegment, GeneCandidate, write_candidates_tsv
from .evidence_sets import evidence_problems, light_set_path, light_table_path, orthodb_problems, partition_path
from .gate import SIGNAL_FRAMESHIFT, SIGNAL_STOP, LesionAlignment, LesionSite
from .input_guard import GuardResult
from .metaeuk import PRESELECTION_FILE, children_peak_rss_bytes
from .metaeuk import run_record_path as metaeuk_run_record_path
from .runner import PredictorError, candidates_directory, predictor_environment, raw_directory, write_guarded_sequence

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "miniprot"
TOOL_NAME = "miniprot"
METHOD_TOOL = "miniprot"
BINARY = "miniprot"
MINIPROT_ENV_VAR = "FUNSUITE_MINIPROT_ENV"
MINIPROT_ENV_FILE = "workflow/envs/miniprot.yaml"
MINIPROT_ENV_NAME = "funsuite-miniprot"

#: The release ``workflow/envs/miniprot.yaml`` pins, as ``miniprot --version`` prints it (the GitHub tag ``v0.18``, bioconda's ``miniprot`` 0.18).
MINIPROT_VERSION = "0.18-r281"
MINIPROT_RELEASE = "0.18"
MINIPROT_TAG = "v0.18"
MINIPROT_COMMIT = "671db243f964a68bd724af11cd9964d840f29c43"
MINIPROT_REPO_URL = "https://github.com/lh3/miniprot"
MINIPROT_LICENCE = "MIT (LICENSE.txt of the release)"
MINIPROT_PAPER = "Li H. Protein-to-genome alignment with miniprot. Bioinformatics 39(1):btad014 (2023), doi:10.1093/bioinformatics/btad014"

#: The evidence type of miniprot's alignments in EVM's inputs (the name of EVM's own converter for miniprot; the weights file of T559 names it).
EVM_PROTEIN_SOURCE = "miniprot_protAln"

#: Where the run leaves its files, relative to the step's output directory.
EVIDENCE_DIRECTORY = "evidence"
RAW_ALIGNMENTS = "alignments.gff"
ORTHODB_PROTEINS_FILE = "miniprot_orthodb_proteins.faa"
ALIGNMENTS_FILE = "miniprot_alignments.tsv"
LESIONS_FILE = "miniprot_lesions.tsv"
EVM_TRACK_FILE = "miniprot_protein_alignments.gff3"
RUN_RECORD = "miniprot.run.json"
CANDIDATES_FILE = "miniprot.tsv"
WORK_DIRECTORY = "work"
GENOME_INDEX = "genome.mpi"

#: The classes of an alignment (see the module docstring). The words of a lesion site, ``SIGNAL_FRAMESHIFT`` and ``SIGNAL_STOP`` (``LesionLocus.signals``), are the gate's (imported above).
CLASS_INTACT = "intact"
CLASS_PARTIAL = "partial"
CLASS_LESION_CALLED = "lesion_called"
CLASS_LESION_UNCONFIRMED = "lesion_unconfirmed"
ALIGNMENT_CLASSES: tuple[str, ...] = (CLASS_INTACT, CLASS_PARTIAL, CLASS_LESION_CALLED, CLASS_LESION_UNCONFIRMED)
#: The ``status`` of a flagged site in ``evidence/miniprot_lesions.tsv``: in a confirmed call, in a candidate that fewer than ``lesion_min_fraction`` of the
#: covering alignments flag (T580), or in a group of fewer than ``lesion_min_organisms`` organisms.
STATUS_CALLED = "called"
STATUS_LOW_FRACTION = "unconfirmed_low_fraction"
STATUS_FEW_ORGANISMS = "unconfirmed_few_organisms"

CLASS_METHOD = heuristic_method("miniprot-alignment-class")
LESION_METHOD = heuristic_method("miniprot-lesion-call")

#: The columns of ``evidence/miniprot_alignments.tsv`` and of ``evidence/miniprot_lesions.tsv``.
ALIGNMENT_COLUMNS: tuple[str, ...] = (
    "alignment_id",
    "contig",
    "start",
    "end",
    "strand",
    "target_id",
    "set",
    "organism_taxon",
    "rank",
    "identity",
    "positive",
    "query_length",
    "query_start",
    "query_end",
    "query_coverage",
    "frameshifts",
    "stop_codons",
    "start_distance",
    "stop_distance",
    "exons",
    "score",
    "class",
    "lesion_calls",
)
LESION_COLUMNS: tuple[str, ...] = (
    "call",
    "contig",
    "strand",
    "start",
    "end",
    "signal",
    "alignment_id",
    "target_id",
    "set",
    "organism_taxon",
    "call_start",
    "call_end",
    "call_organisms",
    "call_flagging",
    "call_covering",
    "candidate",
    "call_fraction",
    "status",
)

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {MINIPROT_ENV_FILE} (conda env '{MINIPROT_ENV_NAME}') and stores "
    f"{MINIPROT_ENV_VAR} in the funsuite environments; otherwise point {MINIPROT_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)


class MiniprotError(RuntimeError):
    """miniprot could not run, or wrote something FunSuite cannot use."""


def miniprot_method() -> str:
    """``upstream:miniprot@0.18-r281``: the provenance label of every value miniprot gave."""
    return upstream_method(METHOD_TOOL, MINIPROT_VERSION)


def settings() -> dict[str, Any]:
    """``TOOL_DEFAULTS["gene_prediction"]["miniprot"]``: every number of the alignment and of the lesion rule."""
    return TOOL_DEFAULTS["gene_prediction"]["miniprot"]


# ---------------------------------------------------------------------------------------------
# The helper environment and the pre-flight
# ---------------------------------------------------------------------------------------------


def miniprot_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_MINIPROT_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(MINIPROT_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``miniprot`` missing from its ``bin/``."""
    bin_dir = miniprot_env_bin()
    if bin_dir is None:
        return f"The miniprot environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(MINIPROT_ENV_VAR)}"
    binary = bin_dir / BINARY
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        return f"{MINIPROT_ENV_VAR} names {bin_dir}, which lacks '{BINARY}': {HELPER_ENV_HINT}."
    return None


def miniprot_binary() -> Path:
    """The ``miniprot`` of the helper env; :class:`MiniprotError` saying why when it cannot be used."""
    problem = env_problem()
    if problem:
        raise MiniprotError(problem)
    bin_dir = miniprot_env_bin()
    assert bin_dir is not None
    return bin_dir / BINARY


def miniprot_version(limit: TimeLimit) -> str:
    """miniprot's version as ``miniprot --version`` prints it (``0.18-r281``)."""
    bin_dir = miniprot_env_bin()
    result = run_process(
        [str(miniprot_binary()), "--version"],
        limit=limit,
        capture_output=True,
        text=True,
        check=False,
        env=tool_subprocess_env(bin_dir),  # type: ignore[arg-type]
    )
    text = (result.stdout or "").strip()
    if result.returncode != 0 or not text:
        tail = (result.stderr or text).strip()[-400:]
        raise MiniprotError(f"'miniprot --version' failed (exit {result.returncode}): {tail}")
    return text.splitlines()[0].strip()


def check_miniprot_health() -> dict[str, Any]:
    """Health record of the ``miniprot`` tool id (the ``check_tool_health`` shape): the helper env, ``miniprot`` in its ``bin/`` and the pinned
    version. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    try:
        version = miniprot_version(TimeLimit.probe(f"'miniprot --version' of {miniprot_env_bin()}"))
    except (MiniprotError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = version
    if version != MINIPROT_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"miniprot {version} in {miniprot_env_bin()}, but {MINIPROT_VERSION} is pinned. Recreate the environment from "
            f"{MINIPROT_ENV_FILE}; nothing is installed at run time."
        )
    return status


# ---------------------------------------------------------------------------------------------
# The evidence: where each protein comes from
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ProteinOrigin:
    """Where an aligned protein comes from: its set (``light_set`` / ``orthodb``) and its organism, an NCBI taxon id (``""``: the light set
    records none, then ``organism`` is the name), with the organism's name where the table gives one."""

    target_id: str
    set: str
    taxon: str
    organism: str = ""

    @property
    def organism_key(self) -> str:
        """What two references must differ in to be independent: the taxon id, else the organism's name."""
        return self.taxon or f"name:{self.organism}"


def orthodb_taxon(target_id: str) -> str:
    """The NCBI taxon id of an OrthoDB protein: its organism id is ``<taxid>_<n>`` (``330879_0:000157`` -> ``330879``)."""
    return ev.orthodb_organism(target_id).split("_", 1)[0]


def read_light_set_origins(path: Path) -> dict[str, ProteinOrigin]:
    """The light set's proteins with their organism (``light_set.tsv``: ``target_id``, ``taxon_id``, ``organism``)."""
    origins: dict[str, ProteinOrigin] = {}
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        try:
            id_column, taxon_column, organism_column = header.index("target_id"), header.index("taxon_id"), header.index("organism")
        except ValueError as exc:
            raise MiniprotError(f"{path.name} lacks the columns target_id, taxon_id and organism ({exc})") from exc
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if len(fields) <= max(id_column, taxon_column, organism_column):
                continue
            origins[fields[id_column]] = ProteinOrigin(fields[id_column], ev.SOURCE_LIGHT_SET, fields[taxon_column], fields[organism_column])
    return origins


@dataclass(frozen=True)
class ExtractedProteins:
    """The OrthoDB records written to ``evidence/miniprot_orthodb_proteins.faa``: how many, how many residues and the file's sha256."""

    path: Path
    records: int
    residues: int
    sha256: str
    scan_seconds: float


def extract_orthodb_proteins(partition: Path, target_ids: Sequence[str], output: Path) -> ExtractedProteins:
    """Write the records of ``target_ids`` (OrthoDB ids) from the partition FASTA to ``output``, header and sequence lines verbatim, in the order of
    ``target_ids`` (so the file does not depend on where the records lie in the partition).

    The partition is read once, in order, and the scan stops after the record that completes the set. An id the partition does not hold, a header
    whose organism field is not the one the id names, or an id listed twice is a :class:`MiniprotError`: the pre-selection and the partition must
    describe the same evidence.
    """
    if len(set(target_ids)) != len(target_ids):
        raise MiniprotError("the pre-selection lists a protein twice")
    wanted = set(target_ids)
    found: dict[str, list[bytes]] = {}
    current: str | None = None
    started = time.monotonic()
    with open(partition, "rb", buffering=8 * 1024 * 1024) as handle:
        for line in handle:
            if line.startswith(b">"):
                if current is not None and len(found) == len(wanted):
                    break
                current = None
                identifier = line[1:].split(b"\t", 1)[0].decode("ascii", errors="replace").strip()
                if identifier in wanted:
                    fields = line.rstrip(b"\r\n").split(b"\t")
                    organism = fields[1].decode("ascii", errors="replace") if len(fields) > 1 else ""
                    if organism != ev.orthodb_organism(identifier):
                        raise MiniprotError(
                            f"{partition.name}: the header of {identifier} names the organism {organism!r}, not {ev.orthodb_organism(identifier)!r}"
                        )
                    if identifier in found:
                        raise MiniprotError(f"{partition.name} holds the record {identifier} twice")
                    current = identifier
                    found[identifier] = [line if line.endswith(b"\n") else line + b"\n"]
            elif current is not None:
                found[current].append(line if line.endswith(b"\n") else line + b"\n")
    missing = [identifier for identifier in target_ids if identifier not in found]
    if missing:
        raise MiniprotError(
            f"{len(missing)} OrthoDB protein(s) of the pre-selection are not in {partition} (the first {missing[0]}): the pre-selection and the installed partition differ"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    residues = 0
    with open(output, "wb") as out:
        for identifier in target_ids:
            lines = found[identifier]
            for line in lines:
                digest.update(line)
                out.write(line)
            residues += sum(len(line.strip()) for line in lines[1:])
    return ExtractedProteins(output, len(target_ids), residues, digest.hexdigest(), round(time.monotonic() - started, 3))


# ---------------------------------------------------------------------------------------------
# The commands
# ---------------------------------------------------------------------------------------------


def translation_table() -> int:
    """The genetic code of the gate (``TOOL_DEFAULTS["gene_prediction"]["gate"]["transl_table"]``): miniprot's ``-T`` and the stop codons of a lesion."""
    return int(TOOL_DEFAULTS["gene_prediction"]["gate"]["transl_table"])


def stop_codons() -> frozenset[str]:
    """The stop codons of :func:`translation_table`."""
    return frozenset(CodonTable.unambiguous_dna_by_id[translation_table()].stop_codons)


def option_record() -> list[dict[str, str]]:
    """The options FunSuite sets and why (recorded with the run); everything else is miniprot's default."""
    s = settings()
    return [
        {"option": "-T", "value": str(translation_table()), "why": "the genetic code of the intact-model gate (one code for the gate and for the stops a lesion call reads)"},
        {"option": "--outs", "value": str(s["outs"]), "why": "output an alignment scoring at least this fraction of the protein's best: a lesion lowers a copy's score, so the default 0.99 drops it (80 of 80 mutated copies kept at 0.3, 25 to 36 of 80 at the defaults)"},
        {"option": "-p", "value": str(s["secondary_ratio"]), "why": "keep a secondary chain scoring at least this fraction of the best (default 0.7)"},
        {"option": "-N", "value": str(s["max_secondary"]), "why": "consider this many secondary alignments per protein (default 30)"},
        {"option": "--outn", "value": str(s["outn"]), "why": "output up to this many alignments per protein (default 1000, bounded by -N)"},
        {"option": "-G", "value": str(s["max_intron_nt"]), "why": "the longest intron: MetaEuk's --max-intron, 2.9 times the longest CDS intron of truth set v3 (3,478 nt) and what -I gives for every sequence Gene Prediction accepts; the default 200 kb lets a chain cross far exons and puts false lesions in reference introns"},
    ]


def index_command(genome: Path, index: Path, cpus: int) -> list[str]:
    """``miniprot -t N -T <table> -d <index> <genome>``: the index of the one guarded sequence."""
    return [str(miniprot_binary()), "-t", str(cpus), "-T", str(translation_table()), "-d", str(index), str(genome)]


def align_command(index: Path, queries: Sequence[Path], cpus: int) -> list[str]:
    """``miniprot -t N --gff <options> <index> <protein FASTA files>``: the alignments of the evidence proteins (to the standard output)."""
    s = settings()
    return [
        str(miniprot_binary()),
        "-t",
        str(cpus),
        "--gff",
        "--outs",
        str(s["outs"]),
        "-p",
        str(s["secondary_ratio"]),
        "-N",
        str(s["max_secondary"]),
        "--outn",
        str(s["outn"]),
        "-G",
        str(s["max_intron_nt"]),
        str(index),
        *[str(path) for path in queries],
    ]


_FINAL_LINE = re.compile(r"\[M::main\] Real time: ([0-9.]+) sec; CPU: ([0-9.]+) sec; Peak RSS: ([0-9.]+) GB")
_VERSION_LINE = re.compile(r"\[M::main\] Version: (\S+)")


def parse_log(text: str) -> dict[str, Any]:
    """The facts miniprot's log gives: the version it states, and (from its last line) wall seconds, CPU seconds and peak resident size in GB.
    A log with no version line is a :class:`MiniprotError`."""
    version = _VERSION_LINE.findall(text)
    if not version:
        raise MiniprotError("miniprot's log has no '[M::main] Version:' line, so the version that ran is unknown")
    found: dict[str, Any] = {"version": version[-1]}
    finals = _FINAL_LINE.findall(text)
    if finals:
        real, cpu, rss = finals[-1]
        found.update({"real_time_s": float(real), "cpu_time_s": float(cpu), "peak_rss_gb": float(rss)})
    return found


# ---------------------------------------------------------------------------------------------
# Reading miniprot's GFF3
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AlignedExon:
    """One ``CDS`` line of an alignment: 1-based inclusive coordinates, the phase, the exon's identity and score and its protein coordinates (1-based inclusive)."""

    start: int
    end: int
    phase: int
    identity: float
    score: int
    query_start: int
    query_end: int


@dataclass(frozen=True)
class MiniprotAlignment:
    """One protein alignment, from the ``##PAF`` line and the ``mRNA`` / ``CDS`` / ``stop_codon`` lines miniprot wrote for it.

    ``start``-``end`` is the ``mRNA`` span, **stop codon included**; ``exons`` are the CDS lines in ascending order. ``query_start`` / ``query_end`` are
    PAF's 0-based half-open protein coordinates. ``start_distance`` (``da``) is the distance in nt upstream to the nearest in-frame methionine codon (0: the
    alignment starts at one; -1: none before a stop) and ``stop_distance`` (``do``) the distance downstream to the nearest in-frame stop (0: ends at it).
    ``cigar`` (``cg``) is the protein CIGAR, ``paf_start`` / ``paf_end`` the PAF's 0-based half-open span on the original strand (excluding the stop codon).
    """

    alignment_id: str
    target_id: str
    rank: int
    contig: str
    strand: int
    start: int
    end: int
    identity: float
    positive: float
    query_length: int
    query_start: int
    query_end: int
    frameshifts: int
    stops: int
    start_distance: int
    stop_distance: int
    score: int
    cigar: str
    paf_start: int
    paf_end: int
    exons: tuple[AlignedExon, ...]
    stop_codon: tuple[int, int] | None = None

    @property
    def query_coverage(self) -> float:
        return (self.query_end - self.query_start) / self.query_length

    @property
    def lesion_flagged(self) -> bool:
        return self.frameshifts > 0 or self.stops > 0


def _attributes(column: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for piece in column.split(";"):
        key, separator, value = piece.partition("=")
        if separator:
            found[key] = value
    return found


def _tags(fields: Sequence[str]) -> dict[str, str]:
    tags: dict[str, str] = {}
    for field_text in fields:
        parts = field_text.split(":", 2)
        if len(parts) == 3:
            tags[parts[0]] = parts[2]
    return tags


def _build_alignment(paf: list[str], mrna: list[str], cds: list[list[str]], stop: list[str] | None, where: str) -> MiniprotAlignment:
    if len(paf) < 12:
        raise MiniprotError(f"{where}: a ##PAF line has {len(paf)} fields, not at least 12")
    tags = _tags(paf[12:])
    for tag in ("AS", "ms", "fs", "st", "da", "do", "cg"):
        if tag not in tags:
            raise MiniprotError(f"{where}: the ##PAF line of {paf[0]} has no {tag} tag")
    target, query_length, query_start, query_end = paf[0], int(paf[1]), int(paf[2]), int(paf[3])
    strand = 1 if paf[4] == "+" else -1 if paf[4] == "-" else 0
    if strand == 0:
        raise MiniprotError(f"{where}: the strand {paf[4]!r} of {target} is neither + nor -")
    contig, paf_start, paf_end = paf[5], int(paf[7]), int(paf[8])
    attributes = _attributes(mrna[8])
    if mrna[6] != paf[4]:
        raise MiniprotError(f"{where}: the mRNA line of {target} is on strand {mrna[6]} and its ##PAF line on {paf[4]}")
    if mrna[0] != contig:
        raise MiniprotError(f"{where}: the mRNA line of {target} is on {mrna[0]!r} and its ##PAF line on {contig!r}")
    name = attributes.get("Target", "").split(" ")[0]
    if name != target:
        raise MiniprotError(f"{where}: the mRNA line names the protein {name!r} and the ##PAF line {target!r}")
    frameshifts, stops = int(attributes.get("Frameshift", "0")), int(attributes.get("StopCodon", "0"))
    if frameshifts != int(tags["fs"]) or stops != int(tags["st"]):
        raise MiniprotError(
            f"{where}: {target} has Frameshift={frameshifts} StopCodon={stops} on its mRNA line and fs={tags['fs']} st={tags['st']} on its ##PAF line"
        )
    start, end = int(mrna[3]), int(mrna[4])
    stop_span = (int(stop[3]), int(stop[4])) if stop is not None else None
    expected_start = paf_start + 1 - (3 if stop_span and strand == -1 else 0)
    expected_end = paf_end + (3 if stop_span and strand == 1 else 0)
    if (start, end) != (expected_start, expected_end):
        raise MiniprotError(f"{where}: the mRNA of {target} spans {start}-{end}, but its ##PAF line puts it at {expected_start}-{expected_end}")
    exons = []
    for line in cds:
        exon_attributes = _attributes(line[8])
        target_fields = exon_attributes.get("Target", "").split(" ")
        if len(target_fields) != 3:
            raise MiniprotError(f"{where}: a CDS line of {target} has no 'Target=<protein> <start> <end>'")
        exons.append(
            AlignedExon(
                int(line[3]),
                int(line[4]),
                int(line[7]),
                float(exon_attributes.get("Identity", "nan")),
                int(line[5]),
                int(target_fields[1]),
                int(target_fields[2]),
            )
        )
    exons.sort(key=lambda exon: (exon.start, exon.end))
    if not exons:
        raise MiniprotError(f"{where}: the alignment of {target} has no CDS line")
    rank = int(attributes.get("Rank", "1"))
    return MiniprotAlignment(
        alignment_id=f"{target}:{rank}",
        target_id=target,
        rank=rank,
        contig=contig,
        strand=strand,
        start=start,
        end=end,
        identity=float(attributes.get("Identity", "nan")),
        positive=float(attributes.get("Positive", "nan")),
        query_length=query_length,
        query_start=query_start,
        query_end=query_end,
        frameshifts=frameshifts,
        stops=stops,
        start_distance=int(tags["da"]),
        stop_distance=int(tags["do"]),
        score=int(tags["ms"]),
        cigar=tags["cg"],
        paf_start=paf_start,
        paf_end=paf_end,
        exons=tuple(exons),
        stop_codon=stop_span,
    )


def parse_alignments(text: str, *, source: str = RAW_ALIGNMENTS) -> list[MiniprotAlignment]:
    """The alignments of miniprot's ``--gff`` output, in file order. Each starts at a ``##PAF`` line, which miniprot writes before its ``mRNA``, ``CDS`` and
    ``stop_codon`` lines; the two descriptions of an alignment (the PAF's and the GFF3's) must agree on the protein, the strand, the span and the counts of frameshifts and
    stops, or the output is not read (:class:`MiniprotError`). An output with no alignment is the header alone."""
    alignments: list[MiniprotAlignment] = []
    paf: list[str] | None = None
    mrna: list[str] | None = None
    cds: list[list[str]] = []
    stop: list[str] | None = None
    block_line = 0

    def flush() -> None:
        nonlocal paf, mrna, cds, stop
        if paf is None:
            return
        if mrna is None:
            raise MiniprotError(f"{source}:{block_line}: the ##PAF line of {paf[0]} is not followed by an mRNA line")
        alignments.append(_build_alignment(paf, mrna, cds, stop, f"{source}:{block_line}"))
        paf, mrna, cds, stop = None, None, [], None

    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        if line.startswith("##PAF\t"):
            flush()
            paf = line.split("\t")[1:]
            block_line = number
            continue
        if line.startswith("#"):
            continue
        columns = line.split("\t")
        if len(columns) != 9:
            raise MiniprotError(f"{source}:{number}: a GFF3 line with {len(columns)} columns, not 9")
        if paf is None:
            raise MiniprotError(f"{source}:{number}: a {columns[2]} line before any ##PAF line")
        feature = columns[2]
        if feature == "mRNA":
            mrna = columns
        elif feature == "CDS":
            cds.append(columns)
        elif feature == "stop_codon":
            stop = columns
        else:
            raise MiniprotError(f"{source}:{number}: miniprot wrote a {feature!r} line, which FunSuite does not read")
    flush()
    return alignments


# ---------------------------------------------------------------------------------------------
# Where the lesions are
# ---------------------------------------------------------------------------------------------

_CIGAR_OPERATION = re.compile(r"(\d+)([MIDFGNUV])")


@dataclass(frozen=True)
class FlaggedSite:
    """One position a protein alignment flagged: 1-based inclusive coordinates on the sequence and the ``signal`` (:data:`SIGNAL_FRAMESHIFT` or :data:`SIGNAL_STOP`)."""

    start: int
    end: int
    signal: str


def alignment_sites(alignment: MiniprotAlignment, sequence: str, stops: frozenset[str] | None = None) -> list[FlaggedSite]:
    """The frameshifts and in-frame stops of ``alignment``, with their coordinates, read from its CIGAR and ``sequence`` (the guarded, upper-case sequence).

    miniprot reports how many there are (``fs``, ``st``) and not where. The CIGAR is walked along the aligned region in the alignment's own direction (the reverse
    complement for a ``-`` alignment): ``F`` and ``G`` are frameshifts (their nucleotides); a codon of ``M`` or ``D`` that is a stop codon of the genetic code, and the codon
    that a phase-1 (``U``) or phase-2 (``V``) intron splits, are in-frame stops. The number of each kind found must equal miniprot's own, and the walk must consume the
    whole region, or :class:`MiniprotError` is raised: a coordinate is never taken on trust.
    """
    stops = stop_codons() if stops is None else stops
    region = sequence[alignment.paf_start : alignment.paf_end]
    if len(region) != alignment.paf_end - alignment.paf_start:
        raise MiniprotError(f"{alignment.alignment_id}: its span {alignment.paf_start}-{alignment.paf_end} lies outside the sequence")
    if alignment.strand == -1:
        region = str(Seq(region).reverse_complement())
    sites: list[FlaggedSite] = []
    frameshifts = found_stops = 0
    position = 0

    def place(first: int, last: int, signal: str) -> None:
        if alignment.strand == 1:
            sites.append(FlaggedSite(alignment.paf_start + first + 1, alignment.paf_start + last + 1, signal))
        else:
            sites.append(FlaggedSite(alignment.paf_end - last, alignment.paf_end - first, signal))

    operations = _CIGAR_OPERATION.findall(alignment.cigar)
    if "".join(f"{count}{operation}" for count, operation in operations) != alignment.cigar:
        raise MiniprotError(f"{alignment.alignment_id}: its CIGAR {alignment.cigar[:60]!r} holds an operation FunSuite does not read")
    for count_text, operation in operations:
        count = int(count_text)
        if operation in ("M", "D"):
            for _ in range(count):
                if region[position : position + 3] in stops:
                    found_stops += 1
                    place(position, position + 2, SIGNAL_STOP)
                position += 3
        elif operation == "I":
            continue
        elif operation in ("F", "G"):
            frameshifts += 1
            place(position, position + count - 1, SIGNAL_FRAMESHIFT)
            position += count
        elif operation == "N":
            position += count
        else:  # U (phase 1): one base, the intron, two bases; V (phase 2): two bases, the intron, one base
            codon = region[position] + region[position + count - 2 : position + count] if operation == "U" else region[position : position + 2] + region[position + count - 1]
            if codon in stops:
                found_stops += 1
                place(position, position + count - 1, SIGNAL_STOP)
            position += count
    if position != len(region):
        raise MiniprotError(f"{alignment.alignment_id}: its CIGAR consumes {position} nt of the {len(region)} nt it spans")
    if frameshifts != alignment.frameshifts or found_stops != alignment.stops:
        raise MiniprotError(
            f"{alignment.alignment_id}: its CIGAR holds {frameshifts} frameshift(s) and {found_stops} in-frame stop(s), but miniprot counts "
            f"{alignment.frameshifts} and {alignment.stops}: the positions cannot be trusted"
        )
    return sorted(sites, key=lambda site: (site.start, site.end, site.signal))


@dataclass(frozen=True)
class SiteRecord:
    """A flagged site with the alignment and the reference it comes from."""

    alignment_id: str
    target_id: str
    set: str
    organism_key: str
    strand: int
    start: int
    end: int
    signal: str


@dataclass(frozen=True)
class LesionCall:
    """A lesion candidate: flagged sites of at least ``lesion_min_organisms`` organisms within ``lesion_window_nt`` of one another (chained) on one strand.

    It is a *call* once :func:`confirm_calls` finds that at least ``lesion_min_fraction`` of the alignments that cover it flag it (T580)."""

    call_id: str
    strand: int
    start: int
    end: int
    signals: tuple[str, ...]
    organisms: int
    sites: tuple[SiteRecord, ...]


def call_lesions(sites: Iterable[SiteRecord], *, min_organisms: int, window: int) -> tuple[list[LesionCall], list[SiteRecord]]:
    """Group the flagged ``sites`` into lesion candidates and return ``(candidates, sites of the groups with too few organisms)``.

    Sites on one strand whose start lies at most ``window`` nt after the end of the group so far are one group (single linkage, any signal kind). A group with
    sites of at least ``min_organisms`` different organisms (:attr:`ProteinOrigin.organism_key`) is a candidate (:class:`LesionCall`, the card T558's rule); a group
    with fewer is unconfirmed, and so is each of its sites. :func:`confirm_calls` then keeps the candidates that enough of the covering alignments flag (T580).
    Candidates are numbered ``LC001...`` in order of position and strand, so the numbering does not depend on the input's order, and a candidate keeps its number
    whether or not it is confirmed.
    """
    groups: list[list[SiteRecord]] = []
    for strand in (1, -1):
        current: list[SiteRecord] = []
        current_end = 0
        for site in sorted((s for s in sites if s.strand == strand), key=lambda s: (s.start, s.end, s.alignment_id, s.signal)):
            if current and site.start - current_end <= window:
                current.append(site)
                current_end = max(current_end, site.end)
                continue
            if current:
                groups.append(current)
            current, current_end = [site], site.end
        if current:
            groups.append(current)
    groups.sort(key=lambda group: (min(s.start for s in group), -group[0].strand))
    calls: list[LesionCall] = []
    unconfirmed: list[SiteRecord] = []
    for group in groups:
        organisms = {site.organism_key for site in group}
        if len(organisms) >= min_organisms:
            calls.append(
                LesionCall(
                    call_id=f"LC{len(calls) + 1:03d}",
                    strand=group[0].strand,
                    start=min(s.start for s in group),
                    end=max(s.end for s in group),
                    signals=tuple(sorted({s.signal for s in group})),
                    organisms=len(organisms),
                    sites=tuple(group),
                )
            )
        else:
            unconfirmed.extend(group)
    return calls, unconfirmed


def call_support(calls: Sequence[LesionCall], alignments: Sequence[MiniprotAlignment]) -> dict[str, tuple[int, int]]:
    """For each candidate, ``(alignments that flag a site of it, alignments of its strand that could have flagged it)``.

    The second number counts every alignment of the call's strand, of any class, whose span holds the whole call, and the alignments that flag a site of it (a flagging
    alignment that ends inside a long call is one that saw the lesion), so it is never under the first. It is the denominator of the support fraction of T580
    (:func:`support_fraction`), the ratio that tells a lesion all references see from a site that a few of hundreds of alignments flag."""
    support = {}
    for call in calls:
        flagging = {site.alignment_id for site in call.sites}
        covering = {a.alignment_id for a in alignments if a.strand == call.strand and a.start <= call.start and a.end >= call.end} | flagging
        support[call.call_id] = (len(flagging), len(covering))
    return support


def support_fraction(flagging: int, covering: int) -> float:
    """``flagging / covering`` (0.0 when nothing covers the site): the share of the alignments that could have flagged a lesion and did."""
    return flagging / covering if covering else 0.0


def confirm_calls(
    candidates: Sequence[LesionCall], support: Mapping[str, tuple[int, int]], *, min_fraction: float
) -> tuple[list[LesionCall], list[LesionCall]]:
    """Split the ``candidates`` into ``(confirmed calls, candidates under the support fraction)`` (T580, the user's decision of 2026-10-30, option B).

    A candidate is a call when ``flagging / covering >= min_fraction`` (:func:`support_fraction`; 0 confirms every candidate: the rule of the card T558 alone). Both lists keep the
    candidates' order and numbers."""
    confirmed: list[LesionCall] = []
    low: list[LesionCall] = []
    for candidate in candidates:
        flagging, covering = support[candidate.call_id]
        (confirmed if support_fraction(flagging, covering) >= min_fraction else low).append(candidate)
    return confirmed, low


def classify(alignment: MiniprotAlignment, called: bool, *, min_coverage: float) -> str:
    """The class of an alignment (module docstring): a lesion-flagged one is ``lesion_called`` when one of its sites is in a call, else ``lesion_unconfirmed``; a clean one is
    ``intact`` when it covers at least ``min_coverage`` of its protein, else ``partial``."""
    if alignment.lesion_flagged:
        return CLASS_LESION_CALLED if called else CLASS_LESION_UNCONFIRMED
    return CLASS_INTACT if alignment.query_coverage >= min_coverage else CLASS_PARTIAL


def lesion_alignments(alignments: Sequence[MiniprotAlignment], calls: Sequence[LesionCall]) -> list[LesionAlignment]:
    """The gate's input (:class:`~funsuite_bgc_np.gene_prediction.gate.LesionAlignment`): one per alignment that has a site in a confirmed call, with only those sites."""
    by_alignment: dict[str, list[LesionSite]] = {}
    for call in calls:
        for site in call.sites:
            by_alignment.setdefault(site.alignment_id, []).append(LesionSite(site.start, site.end, site.signal, call.call_id))
    found = []
    for alignment in alignments:
        sites = by_alignment.get(alignment.alignment_id)
        if sites:
            found.append(LesionAlignment("miniprot", alignment.start, alignment.end, alignment.strand, tuple(sorted(sites, key=lambda s: (s.start, s.end, s.signal, s.call or "")))))
    return found


# ---------------------------------------------------------------------------------------------
# Candidate models
# ---------------------------------------------------------------------------------------------


def complete_model_segments(alignment: MiniprotAlignment) -> tuple[CandidateSegment, ...] | None:
    """The CDS of an alignment that is a complete open reading frame, stop codon included, or ``None``.

    Complete: the alignment starts at a methionine codon (``da`` 0), reaches the protein's C-terminus and is followed by a stop codon (miniprot writes a ``stop_codon``
    line only then). In miniprot's GFF3 the last ``CDS`` line already **includes** the stop codon (``format.c`` of 0.18: "in GFF3, the last CDS includes stop codon. GTF is
    different"), as the predictors' CDS do, so the exons are the segments as they are; an alignment whose last exon does not end with the ``stop_codon`` feature (a stop split from its
    exon) is not taken as complete. Phases are miniprot's.
    """
    if alignment.stop_codon is None or alignment.start_distance != 0:
        return None
    stop_start, stop_end = alignment.stop_codon
    last = alignment.exons[-1] if alignment.strand == 1 else alignment.exons[0]
    if alignment.strand == 1 and (last.end != stop_end or last.start >= stop_start):
        return None
    if alignment.strand == -1 and (last.start != stop_start or last.end <= stop_end):
        return None
    return tuple(CandidateSegment(exon.start, exon.end, exon.phase) for exon in alignment.exons)


def candidate_models(
    alignments: Sequence[MiniprotAlignment], classes: Mapping[str, str], origins: Mapping[str, ProteinOrigin], *, method: str
) -> tuple[list[GeneCandidate], int]:
    """One candidate per distinct exon structure among the ``intact`` complete alignments; returns ``(candidates, complete alignments)``.

    The best alignment (highest score, then identity, then id) of a structure names the candidate and gives its score; the others that give the same structure are counted in its
    ``references`` and ``organisms`` attributes. Candidates are ordered by position.
    """
    by_structure: dict[tuple[str, int, tuple[tuple[int, int], ...]], list[tuple[MiniprotAlignment, tuple[CandidateSegment, ...]]]] = {}
    complete = 0
    for alignment in alignments:
        if classes[alignment.alignment_id] != CLASS_INTACT:
            continue
        segments = complete_model_segments(alignment)
        if segments is None:
            continue
        complete += 1
        key = (alignment.contig, alignment.strand, tuple((part.start, part.end) for part in segments))
        by_structure.setdefault(key, []).append((alignment, segments))
    candidates: list[GeneCandidate] = []
    for key, members in by_structure.items():
        best, segments = max(members, key=lambda item: (item[0].score, item[0].identity, item[0].alignment_id))
        organisms = {origins[item[0].target_id].organism_key for item in members}
        candidates.append(
            GeneCandidate(
                tool=TOOL,
                method=method,
                candidate_id=best.alignment_id,
                gene_id=best.alignment_id,
                seqid=key[0],
                start=segments[0].start,
                end=segments[-1].end,
                strand=key[1],
                segments=segments,
                score=float(best.score),
                attributes={
                    "target": best.target_id,
                    "identity": f"{best.identity:.4f}",
                    "query_coverage": f"{best.query_coverage:.4f}",
                    "references": str(len(members)),
                    "organisms": str(len(organisms)),
                },
            )
        )
    candidates.sort(key=lambda c: (c.start, c.end, c.strand, c.candidate_id))
    return candidates, complete


# ---------------------------------------------------------------------------------------------
# The tables and the EVM track
# ---------------------------------------------------------------------------------------------


def alignment_rows(
    alignments: Sequence[MiniprotAlignment], classes: Mapping[str, str], origins: Mapping[str, ProteinOrigin], calls_of: Mapping[str, Sequence[str]]
) -> list[dict[str, str]]:
    rows = []
    for a in sorted(alignments, key=lambda a: (a.start, a.end, a.strand, a.alignment_id)):
        origin = origins[a.target_id]
        rows.append(
            {
                "alignment_id": a.alignment_id,
                "contig": a.contig,
                "start": str(a.start),
                "end": str(a.end),
                "strand": "+" if a.strand == 1 else "-",
                "target_id": a.target_id,
                "set": origin.set,
                "organism_taxon": origin.organism_key,
                "rank": str(a.rank),
                "identity": f"{a.identity:.4f}",
                "positive": f"{a.positive:.4f}",
                "query_length": str(a.query_length),
                "query_start": str(a.query_start),
                "query_end": str(a.query_end),
                "query_coverage": f"{a.query_coverage:.4f}",
                "frameshifts": str(a.frameshifts),
                "stop_codons": str(a.stops),
                "start_distance": str(a.start_distance),
                "stop_distance": str(a.stop_distance),
                "exons": str(len(a.exons)),
                "score": str(a.score),
                "class": classes[a.alignment_id],
                "lesion_calls": ",".join(calls_of.get(a.alignment_id, ())),
            }
        )
    return rows


def lesion_rows(
    alignments: Mapping[str, MiniprotAlignment],
    called: Sequence[LesionCall],
    low_fraction: Sequence[LesionCall],
    few_organisms: Sequence[SiteRecord],
    origins: Mapping[str, ProteinOrigin],
    support: Mapping[str, tuple[int, int]],
) -> list[dict[str, str]]:
    """One row per flagged site. ``candidate`` is the number of the group the site is in when the group has enough organisms (a call or a candidate under the support
    fraction), with its span, organisms and ``call_flagging`` / ``call_covering`` / ``call_fraction``; ``call`` is the number only of a confirmed call; ``status`` says
    which of the three each site is in (:data:`STATUS_CALLED`, :data:`STATUS_LOW_FRACTION`, :data:`STATUS_FEW_ORGANISMS`)."""
    rows = []
    entries: list[tuple[SiteRecord, LesionCall | None, str]] = [(site, call, STATUS_CALLED) for call in called for site in call.sites]
    entries += [(site, candidate, STATUS_LOW_FRACTION) for candidate in low_fraction for site in candidate.sites]
    entries += [(site, None, STATUS_FEW_ORGANISMS) for site in few_organisms]
    for site, group, status in sorted(entries, key=lambda item: (item[0].start, item[0].end, item[0].strand, item[0].alignment_id, item[0].signal)):
        origin = origins[site.target_id]
        flagging, covering = support[group.call_id] if group else (0, 0)
        rows.append(
            {
                "call": group.call_id if group and status == STATUS_CALLED else "",
                "contig": alignments[site.alignment_id].contig,
                "strand": "+" if site.strand == 1 else "-",
                "start": str(site.start),
                "end": str(site.end),
                "signal": site.signal,
                "alignment_id": site.alignment_id,
                "target_id": site.target_id,
                "set": origin.set,
                "organism_taxon": origin.organism_key,
                "call_start": str(group.start) if group else "",
                "call_end": str(group.end) if group else "",
                "call_organisms": str(group.organisms) if group else "",
                "call_flagging": str(flagging) if group else "",
                "call_covering": str(covering) if group else "",
                "candidate": group.call_id if group else "",
                "call_fraction": f"{support_fraction(flagging, covering):.4f}" if group else "",
                "status": status,
            }
        )
    return rows


def _call_record(call: LesionCall, support: Mapping[str, tuple[int, int]]) -> dict[str, Any]:
    """The run record's entry for a call or a candidate: its span, strand, signals, organisms, sites and the alignments that flag and cover it with their ratio."""
    flagging, covering = support[call.call_id]
    return {
        "id": call.call_id,
        "start": call.start,
        "end": call.end,
        "strand": call.strand,
        "signals": list(call.signals),
        "organisms": call.organisms,
        "sites": len(call.sites),
        "alignments_flagging": flagging,
        "alignments_covering": covering,
        "fraction": round(support_fraction(flagging, covering), 4),
    }


def evm_track_text(alignments: Sequence[MiniprotAlignment], classes: Mapping[str, str]) -> str:
    """The text of ``evidence/miniprot_protein_alignments.gff3``: the ``intact`` alignments as EVM's spliced protein alignments (module docstring). A run with none is the header alone."""
    lines = ["##gff-version 3"]
    for a in sorted((a for a in alignments if classes[a.alignment_id] == CLASS_INTACT), key=lambda a: (a.contig, a.start, a.end, a.strand, a.alignment_id)):
        identifier = ev.attribute_value(a.alignment_id)
        target = ev.attribute_value(a.target_id)
        for exon in a.exons:
            lines.append(
                "\t".join(
                    (
                        a.contig,
                        EVM_PROTEIN_SOURCE,
                        ev.EVM_PROTEIN_FEATURE,
                        str(exon.start),
                        str(exon.end),
                        f"{exon.identity * 100:.2f}",
                        "+" if a.strand == 1 else "-",
                        str(exon.phase),
                        f"ID={identifier};Rank={a.rank};Identity={exon.identity:.4f};Target={target} {exon.query_start} {exon.query_end}",
                    )
                )
            )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MiniprotResult:
    """What one miniprot run left: its run record (role ``protein_evidence``), what it found and the files it wrote.

    ``alignments`` is empty for a run that failed; ``classes`` maps an alignment id to its class; ``lesion_calls`` are the confirmed calls and ``lesion_alignments`` the gate's input
    made from them; ``candidates`` the complete intact models; ``files`` maps a role to a path (empty when the run failed before it wrote any).
    """

    run: GenePredictorRun
    alignments: tuple[MiniprotAlignment, ...] = ()
    classes: Mapping[str, str] = field(default_factory=dict)
    lesion_calls: tuple[LesionCall, ...] = ()
    lesion_alignments: tuple[LesionAlignment, ...] = ()
    candidates: tuple[GeneCandidate, ...] = ()
    files: Mapping[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)


def evidence_directory(output_dir: Path) -> Path:
    return output_dir / EVIDENCE_DIRECTORY


def run_record_path(output_dir: Path) -> Path:
    return evidence_directory(output_dir) / RUN_RECORD


def clear_previous_run(output_dir: Path) -> None:
    """Remove what an earlier run left (``raw/miniprot/``, ``evidence/miniprot*`` and ``candidates/miniprot.*``), so a rerun holds only its own files."""
    shutil.rmtree(raw_directory(output_dir, TOOL), ignore_errors=True)
    for directory, pattern in ((evidence_directory(output_dir), "miniprot*"), (candidates_directory(output_dir), "miniprot.*")):
        for stale in directory.glob(pattern):
            stale.unlink()


def read_preselection(output_dir: Path, guard: GuardResult) -> list[str]:
    """The OrthoDB proteins MetaEuk selected for this sequence (``evidence/metaeuk_preselection.tsv``), after checking that MetaEuk's run record is of this sequence.

    ``funsuite metaeuk`` must have run with the same output directory: no record, a record of another contig or length, or no pre-selection is a :class:`MiniprotError` saying so.
    """
    record = metaeuk_run_record_path(output_dir)
    preselection = evidence_directory(output_dir) / PRESELECTION_FILE
    if not record.is_file() or not preselection.is_file():
        raise MiniprotError(
            f"{preselection} (and MetaEuk's run record {record.name}) is missing: miniprot aligns the OrthoDB proteins MetaEuk selected, so run "
            f"'funsuite metaeuk' on this sequence with --output-dir {output_dir} first"
        )
    try:
        metaeuk_run = json.loads(record.read_text(encoding="utf-8"))["run"]
        parameters, state = metaeuk_run["parameters"], metaeuk_run["state"]
    except (OSError, ValueError, KeyError) as exc:
        raise MiniprotError(f"MetaEuk's run record {record} cannot be read ({exc!r})") from exc
    if state != "answered":
        raise MiniprotError(f"MetaEuk's run in {output_dir} did not answer, so there is no pre-selection to align")
    if parameters.get("contig") != guard.record_id or parameters.get("input_length_bp") != guard.length:
        raise MiniprotError(
            f"MetaEuk's run in {output_dir} searched {parameters.get('contig')!r} ({parameters.get('input_length_bp')} bp), not this sequence "
            f"{guard.record_id!r} ({guard.length} bp): run 'funsuite metaeuk' on it first"
        )
    try:
        return ev.read_preselection_ids(preselection)
    except ev.EvidenceError as exc:
        raise MiniprotError(str(exc)) from exc


def _tsv_text(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ev.format_table(columns, rows), encoding="utf-8")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_to_file(command: Sequence[str], *, limit: TimeLimit, env: Mapping[str, str], cwd: Path, stdout: Path | None, console: Path) -> float:
    """Run ``command`` as its own process under ``limit``: the standard output to ``stdout`` (``None``: the console), the standard error to ``console`` (appended, with the command)."""
    started = time.monotonic()
    console.parent.mkdir(parents=True, exist_ok=True)
    with open(console, "ab") as log:
        log.write(f"\n$ {' '.join(str(part) for part in command)}\n".encode())
        log.flush()
        try:
            if stdout is None:
                result = run_process(command, limit=limit, stdout=log, stderr=log, cwd=cwd, env=dict(env))
            else:
                with open(stdout, "wb") as out:
                    result = run_process(command, limit=limit, stdout=out, stderr=log, cwd=cwd, env=dict(env))
        except ToolTimeoutError as exc:
            raise PredictorError(str(exc)) from exc
        except OSError as exc:
            raise PredictorError(f"{command[0]} could not be started: {exc}") from exc
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        tail = "\n".join(console.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-12:])
        raise PredictorError(f"{Path(str(command[0])).name} exited with status {result.returncode}. Its last lines:\n{tail}")
    return elapsed


def run_miniprot(guard: GuardResult, output_dir: Path, *, cpus: int, limit: TimeLimit, required: bool = True) -> MiniprotResult:
    """Align the light set and the OrthoDB proteins MetaEuk selected to the guard's sequence with miniprot and leave the layout of the module docstring in ``output_dir``.

    ``cpus`` is miniprot's ``-t``; ``limit`` bounds the indexing and the alignment together. A failure the tool or its output explains is a ``failed`` run record, never an
    exception (a programming error still propagates).
    """
    s = settings()
    method = miniprot_method()
    raw = raw_directory(output_dir, TOOL)
    work = raw / WORK_DIRECTORY
    parameters: dict[str, Any] = {"threads": cpus, "options": option_record(), "translation_table": translation_table()}
    commands: dict[str, list[str]] = {}
    started = time.monotonic()
    try:
        problem = env_problem()
        if problem:
            raise PredictorError(problem)
        problems = [*orthodb_problems(), *evidence_problems()]
        if problems:
            raise PredictorError("The protein evidence is not usable: " + " ".join(problems))
        if cpus < 1:
            raise PredictorError(f"-t must be at least 1, not {cpus}")
        record_id = guard.record_id or ""
        target_ids = read_preselection(output_dir, guard)

        clear_previous_run(output_dir)
        sequence_file = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        work.mkdir(parents=True, exist_ok=True)
        partition = partition_path()
        light_fasta = light_set_path()
        extracted = extract_orthodb_proteins(partition, target_ids, evidence_directory(output_dir) / ORTHODB_PROTEINS_FILE)
        origins = read_light_set_origins(light_table_path())
        if set(origins) & set(target_ids):
            raise PredictorError("a protein of the pre-selection is also in the light set: the two sets must not share an identifier")
        for identifier in target_ids:
            origins[identifier] = ProteinOrigin(identifier, ev.SOURCE_ORTHODB, orthodb_taxon(identifier), ev.orthodb_organism(identifier))

        index = work / GENOME_INDEX
        commands = {
            "index": index_command(sequence_file, index, cpus),
            "align": align_command(index, [light_fasta, extracted.path], cpus),
        }
        parameters["commands"] = commands
        parameters["input_length_bp"] = guard.length
        parameters["contig"] = record_id
        console = raw / "console.txt"
        console.write_text("", encoding="utf-8")
        env = predictor_environment(miniprot_env_bin(), cpus)  # type: ignore[arg-type]
        rss_before = children_peak_rss_bytes()
        index_seconds = _run_to_file(commands["index"], limit=limit, env=env, cwd=raw, stdout=None, console=console)
        align_seconds = _run_to_file(commands["align"], limit=limit, env=env, cwd=raw, stdout=raw / RAW_ALIGNMENTS, console=console)
        rss_after = children_peak_rss_bytes()
        shutil.rmtree(work, ignore_errors=True)

        log = parse_log(console.read_text(encoding="utf-8", errors="replace"))
        if log["version"] != MINIPROT_VERSION:
            raise PredictorError(f"miniprot {log['version']} ran, but {MINIPROT_VERSION} is pinned: {HELPER_ENV_HINT}.")
        parameters["miniprot_log"] = log
        parameters["wall_time_s"] = {"index": round(index_seconds, 3), "align": round(align_seconds, 3)}
        parameters["peak_rss_bytes"] = rss_after if rss_after is not None and (rss_before is None or rss_after > rss_before) else None

        alignments = parse_alignments((raw / RAW_ALIGNMENTS).read_text(encoding="utf-8"))
        known = set(origins)
        unknown = sorted({a.target_id for a in alignments} - known)
        if unknown:
            raise PredictorError(f"miniprot aligned {len(unknown)} protein(s) that are in neither evidence set, the first {unknown[0]}")
        wrong = sorted({a.contig for a in alignments} - {record_id})
        if wrong:
            raise PredictorError(f"miniprot aligned to {wrong[0]!r}, not to the input sequence {record_id!r}")

        stops = stop_codons()
        by_id = {a.alignment_id: a for a in alignments}
        if len(by_id) != len(alignments):
            raise PredictorError("miniprot wrote the same alignment (protein and rank) twice")
        sites: list[SiteRecord] = []
        for a in alignments:
            if a.lesion_flagged:
                origin = origins[a.target_id]
                sites.extend(SiteRecord(a.alignment_id, a.target_id, origin.set, origin.organism_key, a.strand, site.start, site.end, site.signal) for site in alignment_sites(a, guard.sequence or "", stops))
        candidate_calls, few_organisms = call_lesions(sites, min_organisms=int(s["lesion_min_organisms"]), window=int(s["lesion_window_nt"]))
        support = call_support(candidate_calls, alignments)
        calls, low_fraction = confirm_calls(candidate_calls, support, min_fraction=float(s["lesion_min_fraction"]))
        unconfirmed_sites = len(few_organisms) + sum(len(candidate.sites) for candidate in low_fraction)
        calls_of: dict[str, list[str]] = {}
        for call in calls:
            for site in call.sites:
                if site.alignment_id not in calls_of or call.call_id not in calls_of[site.alignment_id]:
                    calls_of.setdefault(site.alignment_id, []).append(call.call_id)
        classes = {a.alignment_id: classify(a, a.alignment_id in calls_of, min_coverage=float(s["intact_min_query_coverage"])) for a in alignments}
        gate_input = lesion_alignments(alignments, calls)
        candidates, complete = candidate_models(alignments, classes, origins, method=method)

        evidence_dir = evidence_directory(output_dir)
        alignments_path = _tsv_text(evidence_dir / ALIGNMENTS_FILE, ALIGNMENT_COLUMNS, alignment_rows(alignments, classes, origins, calls_of))
        lesions_path = _tsv_text(evidence_dir / LESIONS_FILE, LESION_COLUMNS, lesion_rows(by_id, calls, low_fraction, few_organisms, origins, support))
        track_path = evidence_dir / EVM_TRACK_FILE
        track_path.write_text(evm_track_text(alignments, classes), encoding="utf-8")
        candidates_path = write_candidates_tsv(candidates, candidates_directory(output_dir) / CANDIDATES_FILE)

        by_class = Counter(classes.values())
        by_set = Counter(origins[a.target_id].set for a in alignments)
        parameters.update(
            {
                "evidence": {
                    "light_set_proteins": sum(1 for o in origins.values() if o.set == ev.SOURCE_LIGHT_SET),
                    "light_set_sha256": _sha256(light_fasta),
                    "orthodb_proteins": extracted.records,
                    "orthodb_residues": extracted.residues,
                    "orthodb_file_sha256": extracted.sha256,
                    "orthodb_extraction_s": extracted.scan_seconds,
                    "partition_bytes": partition.stat().st_size,
                },
                "alignments": len(alignments),
                "proteins_aligned": len({a.target_id for a in alignments}),
                "alignments_by_class": {name: by_class.get(name, 0) for name in ALIGNMENT_CLASSES},
                "alignments_by_set": dict(sorted(by_set.items())),
                "intact_min_query_coverage": float(s["intact_min_query_coverage"]),
                "classification_method": CLASS_METHOD,
                "lesions": {
                    "method": LESION_METHOD,
                    "min_organisms": int(s["lesion_min_organisms"]),
                    "window_nt": int(s["lesion_window_nt"]),
                    "min_fraction": float(s["lesion_min_fraction"]),
                    "flagged_alignments": sum(1 for a in alignments if a.lesion_flagged),
                    "sites": len(sites),
                    "sites_in_calls": sum(len(call.sites) for call in calls),
                    "sites_unconfirmed": unconfirmed_sites,
                    "sites_low_fraction": sum(len(candidate.sites) for candidate in low_fraction),
                    "candidate_calls": len(candidate_calls),
                    "calls": [_call_record(call, support) for call in calls],
                    "calls_under_fraction": [_call_record(candidate, support) for candidate in low_fraction],
                    "lesion_alignments": len(gate_input),
                },
                "complete_intact_alignments": complete,
                "candidates": len(candidates),
                "evm_source": EVM_PROTEIN_SOURCE,
            }
        )
        elapsed = time.monotonic() - started
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="protein_evidence",
            state="answered",
            required=required,
            method=method,
            version=MINIPROT_VERSION,
            commit=MINIPROT_COMMIT,
            argv=commands["align"],
            parameters=parameters,
            genes_called=None,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=(
                f"{len(alignments)} alignment(s) of {parameters['proteins_aligned']} protein(s) from {parameters['evidence']['light_set_proteins']} light-set and "
                f"{extracted.records} OrthoDB protein(s): {by_class.get(CLASS_INTACT, 0)} intact, {by_class.get(CLASS_PARTIAL, 0)} partial, "
                f"{by_class.get(CLASS_LESION_CALLED, 0)} in {len(calls)} lesion call(s), {by_class.get(CLASS_LESION_UNCONFIRMED, 0)} lesion-flagged but unconfirmed "
                f"({len(low_fraction)} candidate call(s) under the support fraction {float(s['lesion_min_fraction']):g}); "
                f"{len(candidates)} candidate model(s); evidence only: no miniprot alignment is a gene"
            ),
        )
        run_path = run_record_path(output_dir)
        run_path.write_text(
            json.dumps({"run": run.model_dump(mode="json"), "alignments": len(alignments), "candidates": len(candidates)}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        files = {
            "sequence": sequence_file,
            "console": console,
            "raw_alignments": raw / RAW_ALIGNMENTS,
            "orthodb_proteins": extracted.path,
            "alignments_tsv": alignments_path,
            "lesions_tsv": lesions_path,
            "evm_track_gff3": track_path,
            "candidates_tsv": candidates_path,
            "run_json": run_path,
        }
        return MiniprotResult(
            run=run,
            alignments=tuple(alignments),
            classes=classes,
            lesion_calls=tuple(calls),
            lesion_alignments=tuple(gate_input),
            candidates=tuple(candidates),
            files={k: v for k, v in files.items() if v.is_file()},
        )
    except (PredictorError, MiniprotError, ev.EvidenceError) as exc:
        shutil.rmtree(work, ignore_errors=True)
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="protein_evidence",
            state="failed",
            required=required,
            reasons=[StepStatusReason(reason=str(exc), count=1)],
            method=method,
            version=MINIPROT_VERSION,
            commit=MINIPROT_COMMIT,
            argv=commands.get("align", []),
            parameters=parameters,
            wall_time_s=round(time.monotonic() - started, 3),
            raw_dir=f"raw/{TOOL}" if raw.exists() else None,
        )
        return MiniprotResult(run=run)

