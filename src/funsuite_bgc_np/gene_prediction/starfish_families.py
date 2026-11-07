"""starfish's six gene families in Gene Prediction, and the captain calls on Gene Prediction's own genes (T569, board decision 65, U23/U25/U28/U31, T568 S1-S7).

starfish (Gluck-Thaler & Vogan 2024, *Nucleic Acids Research* 52(10):5496-5513; AGPL-3.0) stays in BGC Mining. Every Gene Prediction run
does it (since T628, board decision 72, D1: ``funsuite gene-prediction --starfish`` is accepted and does nothing; it was opt-in under T569): Gene Prediction runs starfish's gene finder on its one sequence, **as a member of the strategy** (role
``family_finder``, never a predictor), and BGC Mining then **skips** starfish and reads this result (:mod:`.hand_off`,
``consolidation.etl.extract_predictions``). Two phases, because the second needs the genes the first helps to choose:

**Phase 1, the family loci (:func:`run_starfish_families`),** before the strategy's genes exist. One upstream ``starfish annotate`` for each of
starfish's six gene families on the guarded sequence, without ``-g`` (there are no gene models yet): MetaEuk against the family's reference proteins
(``YRsuperfamRefs.faa`` for the YR/captain family ``tyr``; ``duf3723``, ``fre``, ``myb``, ``nlr`` and ``plp`` with their own ``db/`` files), then the
family's profile HMM confirms each model (``hmmsearch --max -E 0.001``). A confirmed model is a **family locus**: coordinates, strand, the profile that
confirmed it with its E-value and score, and its protein. **Nothing here is a gene:** starfish's MetaEuk models are never written to the GenBank (3.2% of
them pass the intact-model gate, T568), ``starfish consolidate`` is never run (it replaces every Gene Prediction model a MetaEuk model overlaps), and no gene is ever
made from a domain hit (S4). The loci are evidence for the family-domain choice of T570 and for the captain calls below. The upstream gotcha that decides the
layout: ``annotate`` reads ``<outdir>/metaeukData/<genome id>.fas`` as "MetaEuk already ran" (``main/annotate:101``), so two families run into one ``-o`` directory
silently re-use the first family's MetaEuk output (measured 2026-10-30: the other four families found nothing on *A. fumigatus*, which has eight DUF3723
genes). Each family therefore has its own directory: ``geneFinder/`` for ``tyr`` (the layout of a BGC Mining run, so BGC Mining's own parser reads it) and
``families/<family>/`` for the five others.

**Phase 2, the captain calls (:func:`call_starfish_captains`),** once the strategy's genes are final and tagged. Captains are named **as BGC Mining names them**
(the user, 2026-10-29: "step 1 run starfish for this task and step 0 should do the same"), with BGC Mining's own pieces and none of Gene Prediction's:

* the YR loci (family ``tyr``) are the candidate captains. A YR locus that a kept Gene Prediction model overlaps on its strand is that model (:func:`link_loci_to_models`:
  the largest overlap, then the lowest start, then the lowest locus tag; ``gene_origin`` ``existing``, coordinates and name Gene Prediction's own); a YR locus no kept model
  overlaps is starfish's own YR protein there (``predicted``, starfish's coordinates; it stays a gene-less locus);
* ``starfish sketch`` (upstream, ``-m`` the same ``STARFISH_DEFAULT_SKETCH_MERGE_BP`` as BGC Mining) groups them into neighbourhoods on a GFF of Gene Prediction's final models (read
  from Gene Prediction's GenBank by ``starfish.build_starfish_inputs``, the code that reads BGC Mining's input) plus the starfish YR models of the empty loci, appended
  verbatim;
* the family search is ``hmmsearch`` with ``starfish.STARFISH_FAMILY_HMMSEARCH_OPTIONS`` of the captain proteins (Gene Prediction's translations, or starfish's own
  at an empty locus) against the 14 profiles of ``YRsuperfams.p1-512.hmm``, parsed by ``consolidation.parsers.starfish.select_family_hits``: the profile with the lowest
  full-sequence E-value, none above 0.001 (``captain_family`` null);
* the captains are read back by ``StarfishParser.parse_candidate_captains``, the parser BGC Mining uses on its own run, from a run directory that has BGC Mining's
  layout (``funsuite_starfish_run.json``, ``input/``, ``geneFinder/``). The only files FunSuite writes where starfish would is ``<genome>_tyr.filt_intersect.ids``
  and ``.filt_intersect.new2overlap.ids`` (what ``annotate -g`` writes when a YR model overlaps an input gene): Gene Prediction knows its genes only now, so the overlap is
  ``funsuite-heuristic:starfish-locus-overlap`` and the manifest says so.

``report.starfish_captains`` is that parser's output as :class:`~funsuite_bgc_np.consolidation.models.StarfishCaptain`, the model BGC Mining's report holds.
BGC Mining reads the same directory (``consolidate_sample(starfish_dir=...)``), so Gene Prediction and BGC Mining give the same ``captain_family`` for the same captain
protein by construction: one search, one parser.

**The hook for the combined strategy (T559, T570).** :func:`run_starfish_families` is the call that goes before the combination (it needs only the guard); its result is
passed to :func:`~funsuite_bgc_np.gene_prediction.step.finish_step` (``starfish=``), which runs phase 2 on the genes it keeps. The family loci are
:attr:`StarfishFamiliesResult.loci`; :func:`link_loci_to_models` is the overlap rule T570 reuses for "a locus no kept model overlaps on its strand is empty".
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..consolidation.models import (
    STARFISH_FAMILY_KEYS,
    STARFISH_LOCUS_LINK_METHOD,
    GenePredictionMember,
    GenePredictorRun,
    StarfishCaptain,
    StarfishFamilyLocus,
    StarfishStepRecord,
    StepStatusReason,
    upstream_method,
)
from ..consolidation.parsers.starfish import STARFISH_CAPTAIN_TAG, STARFISH_MANIFEST, STARFISH_SCOPE, StarfishParser, select_family_hits
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError
from ..starfish import (
    STARFISH_CITATION,
    STARFISH_DEFAULT_SKETCH_MERGE_BP,
    STARFISH_ELEMENT_FINDER_NOTE,
    STARFISH_ENV_VAR,
    STARFISH_FAMILY_HMMSEARCH_OPTIONS,
    STARFISH_GENE_FINDER_DIR,
    STARFISH_INPUT_DIR,
    STARFISH_NEIGHBOURHOOD_TAG,
    STARFISH_SEPARATOR,
    STARFISH_YR_HMM,
    STARFISH_YR_REFS,
    StarfishGenome,
    StarfishNoYrGeneError,
    StarfishPreconditionError,
    build_starfish_inputs,
    chain_environment,
    clear_previous_run,
    get_starfish_db_dir,
    require_shell_safe,
    run_chain_step,
    starfish_feature_id,
    starfish_genome_id,
    starfish_toolkit_bin,
    starfish_tool_versions,
    verify_starfish_dependencies,
    write_table,
)
from .gate import GateModel
from .input_guard import GuardResult
from ..results_layout import remove_dangling_latest_links, stash_step0_starfish_copies
from .runner import write_guarded_sequence

#: The strategy member / run record id and the name the report gives starfish.
TOOL = "starfish"
LABEL = "starfish (gene families)"
#: What `funsuite gene-prediction --starfish` says (T628, board decision 72, D1): the option is accepted for older scripts and changes nothing.
STARFISH_ALWAYS_ON_NOTE = (
    "note: --starfish does nothing: Gene Prediction always runs starfish's six gene families (T628, board decision 72), as CoreFinder always runs with Gene Prediction; no option turns it off. "
    "BGC Mining then skips starfish and reads Gene Prediction's run"
)
#: Where phase 1 and phase 2 write, relative to the step's output directory: a single-genome starfish run directory with the layout of BGC Mining's.
RUN_DIR = "starfish"
#: The five families' run directories (``annotate -o``), relative to :data:`RUN_DIR`; the YR family stays in ``geneFinder/``.
FAMILIES_DIR = "families"
#: The evidence table of the family loci, relative to the step's output directory (spec §6; T570's ``family_loci.tsv`` is the one that adds the choice).
LOCI_TSV = "evidence/starfish_family_loci.tsv"
LOCI_COLUMNS = (
    "family",
    "starfish_gene",
    "contig",
    "start",
    "end",
    "strand",
    "metaeuk_bitscore",
    "profile",
    "evalue",
    "bitscore",
    "link",
    "models",
)
#: ``starfish annotate``'s tag for the YR family: the ids of BGC Mining's captain files.
YR_FAMILY = STARFISH_CAPTAIN_TAG
#: The captain files phase 2 writes where BGC Mining's ``annotate -g`` would (module docstring).
INTERSECT_SET = "filt_intersect"


@dataclass(frozen=True)
class StarfishFamily:
    """One of starfish's gene families: the ``annotate -i`` tag, a name, and the ``db/`` files of its profile HMM (``-p``) and reference proteins (``-P``)."""

    key: str
    label: str
    profile_file: str
    protein_file: str
    captain: bool = False


#: The six families of starfish 1.1.0's ``db/`` (clone ``37a0544``), in the order they run. PLP is the sixth database; the user named five (T568 S5 chose all six).
STARFISH_FAMILIES: tuple[StarfishFamily, ...] = (
    StarfishFamily(YR_FAMILY, "tyrosine recombinase (YR, Starship captain)", STARFISH_YR_HMM, STARFISH_YR_REFS, captain=True),
    StarfishFamily("duf3723", "DUF3723", "duf3723.hmm", "duf3723.mycoDB.faa"),
    StarfishFamily("fre", "ferric reductase (FRE)", "fre.hmm", "fre.mycoDB.faa"),
    StarfishFamily("myb", "Myb DNA-binding", "myb.hmm", "myb.SRG.fa"),
    StarfishFamily("nlr", "NLR (NACHT, HET)", "nlr.hmm", "nlr.mycoDB.faa"),
    StarfishFamily("plp", "patatin-like phospholipase (PLP)", "plp.hmm", "plp.mycoDB.faa"),
)
FAMILY_BY_KEY: dict[str, StarfishFamily] = {family.key: family for family in STARFISH_FAMILIES}
assert tuple(FAMILY_BY_KEY) == STARFISH_FAMILY_KEYS  # the models' list and this one are the same six words


def member(*, run: bool, installed: bool = True) -> GenePredictionMember:
    """The strategy member of starfish: a ``family_finder``, which never counts as the step having made a gene model."""
    return GenePredictionMember(tool=TOOL, label=LABEL, role="family_finder", installed=installed, run=run)


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FamilyLocusRaw:
    """A family locus as phase 1 read it from ``annotate``'s files (1-based inclusive coordinates on the guarded sequence, ``strand`` 1 or -1).

    ``protein`` is starfish's MetaEuk translation of the model (evidence: it is what the YR captain search reads at an empty locus). ``profile``,
    ``evalue`` and ``bitscore`` are the best row of ``annotate``'s own ``hmmsearch --tblout`` for the model, chosen by BGC Mining's ``select_family_hits``.
    """

    family: str
    starfish_gene: str
    contig: str
    start: int
    end: int
    strand: int
    metaeuk_bitscore: float | None
    profile: str | None
    evalue: float | None
    bitscore: float | None
    protein: str


@dataclass(frozen=True)
class KeptModel:
    """A kept Gene Prediction model as the captain calls see it: its locus tag, span, strand and protein."""

    tag: str
    start: int
    end: int
    strand: int
    protein: str

    @classmethod
    def of(cls, tag: str, model: GateModel) -> KeptModel:
        return cls(tag=tag, start=model.start, end=model.end, strand=model.strand, protein=model.protein)


@dataclass(frozen=True)
class LocusLink:
    """The kept Gene Prediction models that overlap a family locus on its strand, the one that is its gene first (:func:`link_loci_to_models`)."""

    locus: FamilyLocusRaw
    models: tuple[str, ...]
    overlaps: tuple[int, ...]

    @property
    def model(self) -> str | None:
        """The locus' gene: the kept model with the largest overlap (``None``: an empty locus, no kept model overlaps it on its strand)."""
        return self.models[0] if self.models else None


@dataclass
class StarfishFamiliesResult:
    """What phase 1 made: the run record (``answered`` or ``failed`` with the reason), the member, the family loci and the files by role.

    ``states`` is, for each family, ``found`` (loci), ``none`` (``annotate`` ran and MetaEuk or the profile found nothing: a valid answer) or ``not_run``.
    ``commands`` and ``skipped`` become the run manifest's ``commands`` and ``skipped`` (BGC Mining's keys). Phase 2 needs ``genome_id``, ``starfish_dir`` and the toolkit
    facts, so the result carries them.
    """

    run: GenePredictorRun
    member: GenePredictionMember
    loci: tuple[FamilyLocusRaw, ...] = ()
    states: dict[str, str] = field(default_factory=dict)
    genome_id: str = ""
    starfish_dir: Path | None = None
    files: dict[str, Path] = field(default_factory=dict)
    versions: dict[str, Any] = field(default_factory=dict)
    toolkit: dict[str, Any] = field(default_factory=dict)
    commands: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    log: Path | None = None
    cpus: int = 1
    contig_names: dict[str, str] = field(default_factory=dict)
    limit: TimeLimit | None = None

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)

    def loci_of(self, family: str) -> tuple[FamilyLocusRaw, ...]:
        return tuple(locus for locus in self.loci if locus.family == family)


@dataclass
class StarfishCaptainCalls:
    """What phase 2 made: the report block, the captains (BGC Mining's records), the files by role and the closed run record.

    ``ok`` False means ``sketch`` or the family search failed: ``run`` is then a failed record with the reason and nothing else is set.
    """

    run: GenePredictorRun
    record: StarfishStepRecord | None = None
    captains: list[StarfishCaptain] = field(default_factory=list)
    files: dict[str, Path] = field(default_factory=dict)
    links: tuple[LocusLink, ...] = ()

    @property
    def ok(self) -> bool:
        return self.record is not None


# ---------------------------------------------------------------------------------------------
# Failures
# ---------------------------------------------------------------------------------------------


def _failed(
    reason: str,
    *,
    required: bool,
    families: Sequence[StarfishFamily],
    argv: Sequence[str] = (),
    wall_time_s: float | None = None,
    versions: Mapping[str, Any] | None = None,
) -> GenePredictorRun:
    version = (versions or {}).get("starfish")
    return GenePredictorRun(
        tool=TOOL,
        label=LABEL,
        role="family_finder",
        state="failed",
        required=required,
        reasons=[StepStatusReason(reason=reason, count=1)],
        method=upstream_method(TOOL, str(version)) if version else None,
        version=str(version) if version else None,
        argv=[str(part) for part in argv],
        parameters={"families": [family.key for family in families]},
        wall_time_s=None if wall_time_s is None else round(wall_time_s, 3),
        raw_dir=RUN_DIR,
    )


def _explained_failure(exc: BaseException, log: Path | None) -> str:
    """A reason a person can read for a starfish step that failed: the command's own message, and the last lines of the log it wrote."""
    text = str(exc).strip() or type(exc).__name__
    return text if len(text) < 2000 else text[:2000] + " ..."


# ---------------------------------------------------------------------------------------------
# Phase 1: the family loci
# ---------------------------------------------------------------------------------------------

_NAME = re.compile(r"(?:^|;)Name=([^;]+)")


def _abbreviated(header: str) -> str:
    """``annotate``'s abbreviation of a MetaEuk ``.fas`` header (``Parse_hmm_hits``): fields 1-3 and 7-8 of the ``|``-separated header, the key of ``old2new.ids``."""
    fields = header.split("|")
    return "|".join(fields[i] for i in (0, 1, 2, 6, 7)) if len(fields) > 7 else header


def _read_fasta(path: Path) -> dict[str, str]:
    records: dict[str, list[str]] = {}
    name: str | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0] if line[1:].split() else ""
            records[name] = []
        elif name is not None and line.strip():
            records[name].append(line.strip())
    return {key: "".join(parts) for key, parts in records.items()}


def _read_contig_map(path: Path) -> dict[str, str]:
    """``{starfish contig: the input's contig}`` of ``input/contig_map.tsv``."""
    mapping: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        fields = line.split("\t")
        if number == 0 or len(fields) < 2:
            continue
        mapping[fields[0]] = fields[1]
    return mapping


def parse_family_loci(family: StarfishFamily, gene_finder: Path, prefix: str, contigs: Mapping[str, str]) -> list[FamilyLocusRaw]:
    """The loci of one family from the files ``annotate`` wrote under ``gene_finder`` (``<prefix>.filt.gff`` with the MetaEuk models that the profile confirmed,
    ``.filt.fas`` with their proteins, ``.filt.old2new.ids`` and ``.hmmout``, the profile search's ``--tblout``).

    The profile of a locus is the best row of ``.hmmout`` for it, by BGC Mining's :func:`select_family_hits` (one rule for a family hit); ``annotate`` keeps a
    model only when some profile hit it, so a model without a row would be a malformed output, which raises ``ValueError``.
    """
    gff = gene_finder / f"{prefix}.filt.gff"
    if not gff.is_file() or gff.stat().st_size == 0:
        return []
    old2new = {}
    for line in (gene_finder / f"{prefix}.filt.old2new.ids").read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) == 2:
            old2new[fields[1]] = fields[0]  # starfish name -> abbreviated MetaEuk id
    with open(gene_finder / f"{prefix}.hmmout", encoding="utf-8") as handle:
        by_target = select_family_hits(handle)
    best_by_id = {_abbreviated(target): hit for target, hit in by_target.items()}
    proteins = _read_fasta(gene_finder / f"{prefix}.filt.fas")
    loci: list[FamilyLocusRaw] = []
    for line in gff.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 9 or fields[2] != "mRNA":
            continue
        name = _NAME.search(fields[8])
        if name is None:
            raise ValueError(f"{gff}: an mRNA row without a Name: {line!r}")
        gene = name.group(1)
        if fields[6] not in ("+", "-"):
            raise ValueError(f"{gff}: {gene} has strand {fields[6]!r}, not '+' or '-'")
        hit = best_by_id.get(old2new.get(gene, ""))
        try:
            score = float(fields[5])
        except ValueError:
            score = None
        loci.append(
            FamilyLocusRaw(
                family=family.key,
                starfish_gene=gene,
                contig=contigs.get(fields[0], fields[0]),
                start=int(fields[3]),
                end=int(fields[4]),
                strand=1 if fields[6] == "+" else -1,
                metaeuk_bitscore=score,
                profile=hit.profile if hit else None,
                evalue=hit.evalue if hit else None,
                bitscore=hit.bitscore if hit else None,
                protein=proteins.get(gene, ""),
            )
        )
    return sorted(loci, key=lambda locus: (locus.contig, locus.start, locus.end, locus.strand, locus.starfish_gene))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_starfish_families(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = False,
    families: Sequence[StarfishFamily] = STARFISH_FAMILIES,
) -> StarfishFamiliesResult:
    """Phase 1 (module docstring): ``starfish annotate`` for each family on the guarded sequence, the loci read back, ``evidence/starfish_family_loci.tsv`` written.

    It runs the upstream chain as its own processes under ``limit`` and, as every runner (``runner.py``), does not raise for a failure the tool or its output
    explains: the result then holds a ``failed`` run record with the reason (the toolkit or an asset missing, a command that failed or timed out, an input path
    ``bin/starfish`` cannot take). A family in which MetaEuk or the profile finds nothing is a valid answer (``states[family] == "none"``), as in BGC Mining. The files
    of an earlier run are removed first. ``required`` is the strategy's (a failed required tool fails the step).
    """
    if not guard.accepted or guard.sequence is None or guard.record_id is None:
        raise ValueError("only an input the guard accepted is given to starfish")
    started = time.monotonic()
    starfish_dir = output_dir / RUN_DIR
    result = StarfishFamiliesResult(
        run=_failed("not run", required=required, families=families),
        member=member(run=True),
        starfish_dir=starfish_dir,
        cpus=cpus,
        limit=limit,
    )
    try:
        verify_starfish_dependencies(families=True)
    except RuntimeError as exc:
        result.run = _failed(_explained_failure(exc, None), required=required, families=families)
        return result

    clear_previous_run(starfish_dir)
    shutil.rmtree(starfish_dir / FAMILIES_DIR, ignore_errors=True)
    (output_dir / LOCI_TSV).unlink(missing_ok=True)
    genome_id = starfish_genome_id(guard.record_id)
    db_dir = get_starfish_db_dir()
    toolkit = starfish_toolkit_bin()
    env = chain_environment(toolkit)
    log = starfish_dir / "starfish.log"
    try:
        require_shell_safe(starfish_dir, "starfish output directory")
        require_shell_safe(db_dir, "starfish database directory")
        fasta = write_guarded_sequence(guard, output_dir)
        build_starfish_inputs(StarfishGenome(fasta=fasta), starfish_dir / STARFISH_INPUT_DIR, genome_id)
    except (StarfishPreconditionError, OSError) as exc:
        result.run = _failed(_explained_failure(exc, None), required=required, families=families)
        return result
    versions = starfish_tool_versions(env)
    result.versions = versions
    result.toolkit = {
        "source": STARFISH_ENV_VAR if toolkit is not None else "PATH",
        "bin": str(toolkit or Path(str(versions["executables"]["starfish"])).parent),
    }
    result.genome_id = genome_id
    result.log = log
    contigs = _read_contig_map(starfish_dir / STARFISH_INPUT_DIR / "contig_map.tsv")
    result.contig_names = contigs
    version = str(versions.get("starfish_package") or versions.get("starfish") or "unknown")
    first_argv: list[str] = []
    for family in families:
        gene_finder = starfish_dir / (STARFISH_GENE_FINDER_DIR if family.captain else f"{FAMILIES_DIR}/{family.key}")
        gene_finder.mkdir(parents=True, exist_ok=True)  # annotate -o must exist
        prefix = f"{genome_id}_{family.key}"
        relative = gene_finder.relative_to(starfish_dir)
        command = ["starfish", "annotate", "-T", str(cpus), "-x", prefix, "-a", f"{STARFISH_INPUT_DIR}/ome2assembly.txt"]
        command += ["-p", str(db_dir / family.profile_file), "-P", str(db_dir / family.protein_file)]
        command += ["-i", family.key, "-o", f"{relative}/"]
        first_argv = first_argv or command
        try:
            run_chain_step("annotate", command, starfish_dir, log, result.commands, env=env, limit=limit)
        except StarfishNoYrGeneError:
            # MetaEuk predicted nothing for this family's references: annotate stops at its hmmsearch on the empty FASTA (bin/starfish exits 0 anyway).
            result.states[family.key] = "none"
            result.skipped.append({"step": f"annotate:{family.key}", "reason": "MetaEuk predicted no gene of this family on the sequence"})
            continue
        except ToolTimeoutError as exc:
            result.run = _failed(_explained_failure(exc, log), required=required, families=families, argv=first_argv, versions=versions, wall_time_s=time.monotonic() - started)
            return result
        except (RuntimeError, subprocess.CalledProcessError, StarfishPreconditionError) as exc:
            result.run = _failed(
                f"starfish annotate failed for the {family.label} family: {_explained_failure(exc, log)}",
                required=required,
                families=families,
                argv=command,
                versions=versions,
                wall_time_s=time.monotonic() - started,
            )
            return result
        try:
            found = parse_family_loci(family, gene_finder, prefix, contigs)
        except (ValueError, OSError) as exc:
            result.run = _failed(
                f"starfish annotate wrote files for the {family.label} family that cannot be read: {_explained_failure(exc, log)}",
                required=required,
                families=families,
                argv=command,
                versions=versions,
                wall_time_s=time.monotonic() - started,
            )
            return result
        result.states[family.key] = "found" if found else "none"
        result.loci = (*result.loci, *found)
    result.loci = tuple(sorted(result.loci, key=lambda locus: (locus.contig, locus.start, locus.end, locus.strand, locus.family)))
    counts = {family.key: len(result.loci_of(family.key)) for family in families}
    # Each run directory's ``metaeukData/`` is MetaEuk's input, which ``annotate`` also copies to ``<ome>_<family>.fas`` / ``.gff``: working data, moved to ``z_work/`` in a
    # layout-2 tree and recorded below (T627); nothing in phase 2 reads it, and the next run clears the directories first.
    working_data = stash_step0_starfish_copies(starfish_dir)
    # MetaEuk's tmp folder of each run directory left a relative ``latest`` link to the folder it deleted (T627): removed, only when it points to nothing
    removed_links = remove_dangling_latest_links(starfish_dir)
    elapsed = time.monotonic() - started
    result.run = GenePredictorRun(
        tool=TOOL,
        label=LABEL,
        role="family_finder",
        state="answered",
        required=required,
        note=(
            f"{len(result.loci)} family locus/loci ("
            + ", ".join(f"{key} {count}" for key, count in counts.items())
            + "); no starfish model is written as a gene and starfish consolidate is not run"
        ),
        method=upstream_method(TOOL, version),
        version=version,
        argv=first_argv,
        parameters={
            "families": [family.key for family in families],
            "loci": counts,
            "annotate": "each family's own starfish annotate, at starfish's defaults (MetaEuk -s 7.5 -e 0.0001 --max-intron 2000 --metaeuk-tcov 0.25, hmmsearch --max -E 0.001), without -g",
            "consolidate": "never run in Gene Prediction",
            "toolkit": result.toolkit,
            "tool_version": {name: versions.get(name) for name in ("starfish", "metaeuk", "hmmer", "bedtools")},
            "db_dir": str(db_dir),
            "threads": cpus,
            "working_data": working_data,
            "removed_dangling_links": removed_links,
        },
        wall_time_s=round(elapsed, 3),
        raw_dir=RUN_DIR,
    )
    result.files = {"loci_tsv": write_loci_tsv(output_dir / LOCI_TSV, [LocusLink(locus, (), ()) for locus in result.loci])}
    return result


# ---------------------------------------------------------------------------------------------
# The link between a family locus and the kept models
# ---------------------------------------------------------------------------------------------


def _overlap(start: int, end: int, other_start: int, other_end: int) -> int:
    """Overlap length of two 1-based inclusive intervals (``min(ends) - max(starts) + 1``, 0 when they do not overlap)."""
    return max(0, min(end, other_end) - max(start, other_start) + 1)


def link_loci_to_models(
    loci: Iterable[FamilyLocusRaw],
    kept: Sequence[KeptModel],
    *,
    min_overlap_bp: int | None = None,
) -> tuple[LocusLink, ...]:
    """For each family locus, the kept models that overlap it **on its strand** by at least ``min_overlap_bp`` (default
    ``TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"]``), the largest overlap first, then the lowest start, then the lowest locus tag.

    The first is the locus' gene; an empty list is an empty locus. A rule of FunSuite's (``funsuite-heuristic:starfish-locus-overlap``), and the one rule of "a
    locus no kept gene model overlaps on its strand is empty" (T568 S7, T570). Pure.
    """
    floor = TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"] if min_overlap_bp is None else min_overlap_bp
    links = []
    for locus in loci:
        scored = []
        for model in kept:
            if model.strand != locus.strand:
                continue
            size = _overlap(locus.start, locus.end, model.start, model.end)
            if size >= max(1, floor):
                scored.append((-size, model.start, model.tag, size))
        scored.sort()
        links.append(LocusLink(locus, tuple(item[2] for item in scored), tuple(item[3] for item in scored)))
    return tuple(links)


def write_loci_tsv(path: Path, links: Sequence[LocusLink]) -> Path:
    """Write ``evidence/starfish_family_loci.tsv``: one row per family locus (:data:`LOCI_COLUMNS`), the kept models that overlap it in the last column."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def cell(value: object) -> str:
        return "" if value is None else str(value)

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\t".join(LOCI_COLUMNS) + "\n")
        for link in links:
            locus = link.locus
            row = [
                locus.family,
                locus.starfish_gene,
                locus.contig,
                locus.start,
                locus.end,
                "+" if locus.strand == 1 else "-",
                locus.metaeuk_bitscore,
                locus.profile,
                locus.evalue,
                locus.bitscore,
                "kept_model" if link.models else "no_kept_model",
                ",".join(link.models),
            ]
            handle.write("\t".join(cell(value) for value in row) + "\n")
    return path


# ---------------------------------------------------------------------------------------------
# Phase 2: the captain calls
# ---------------------------------------------------------------------------------------------


def _starfish_gff_line(genome_contig: str, locus: FamilyLocusRaw) -> str:
    """The MetaEuk ``mRNA`` row of ``annotate``'s ``.filt.gff`` for an empty-locus YR model, as starfish wrote it (the sketch GFF takes it verbatim)."""
    score = "." if locus.metaeuk_bitscore is None else f"{locus.metaeuk_bitscore:g}"
    return "\t".join(
        [genome_contig, "MetaEuk", "mRNA", str(locus.start), str(locus.end), score, "+" if locus.strand == 1 else "-", ".", f"Name={locus.starfish_gene}"]
    )


def _fasta(records: Iterable[tuple[str, str]]) -> str:
    return "".join(f">{name}\n{sequence}\n" for name, sequence in records)


def call_starfish_captains(
    families: StarfishFamiliesResult,
    guard: GuardResult,
    genbank: Path,
    kept: Sequence[KeptModel],
    output_dir: Path,
    *,
    sample_id: str,
    limit: TimeLimit,
) -> StarfishCaptainCalls:
    """Phase 2 (module docstring): the captain calls on the genes the step kept, with BGC Mining's own search and parser.

    ``genbank`` is Gene Prediction's finished GenBank (``<sample>.gbk``; the genes are read from it as BGC Mining reads any input). The run directory ``<output_dir>/starfish/``
    gets ``geneFinder/<genome>_tyr.filt_intersect.{ids,new2overlap.ids,fas}``, ``geneFinder/<genome>.{bed,mat}`` (``starfish sketch``),
    ``geneFinder/<genome>_tyr_vs_YRsuperfams.out`` (``hmmsearch``) and ``funsuite_starfish_run.json``; the captains are read back by ``StarfishParser``. A failure of
    ``sketch`` or the family search returns ``ok`` False with a failed run record. Phase 1 must have answered.
    """
    if not families.answered or families.starfish_dir is None:
        raise ValueError("the captain calls need a phase 1 that answered")
    started = time.monotonic()
    starfish_dir = families.starfish_dir
    genome_id = families.genome_id
    env = chain_environment(starfish_toolkit_bin())
    db_dir = get_starfish_db_dir()
    log = starfish_dir / "starfish.log"
    prefix = f"{genome_id}_{YR_FAMILY}"
    gene_finder = starfish_dir / STARFISH_GENE_FINDER_DIR
    input_dir = starfish_dir / STARFISH_INPUT_DIR
    versions = families.versions
    version = str(versions.get("starfish_package") or versions.get("starfish") or "unknown")
    links = link_loci_to_models(families.loci, kept)
    yr_links = [link for link in links if link.locus.family == YR_FAMILY]
    runs = families.commands
    skipped = list(families.skipped)

    def fail(reason: str) -> StarfishCaptainCalls:
        failed = _failed(
            reason,
            required=families.run.required,
            families=[FAMILY_BY_KEY[key] for key in families.run.parameters.get("families", [])],
            argv=families.run.argv,
            versions=versions,
            wall_time_s=families.run.wall_time_s,
        )
        return StarfishCaptainCalls(run=failed)

    captains_by_gene: dict[str, LocusLink] = {}
    kept_by_tag = {model.tag: model for model in kept}
    new2overlap: list[tuple[str, str]] = []
    proteins: dict[str, str] = {}
    empty_models: list[FamilyLocusRaw] = []
    for link in yr_links:
        locus = link.locus
        if link.model is not None:
            gene = starfish_feature_id(genome_id, link.model)
            if gene not in captains_by_gene:
                captains_by_gene[gene] = link
                proteins[gene] = kept_by_tag[link.model].protein
            new2overlap.append((locus.starfish_gene, gene))
        else:
            captains_by_gene[locus.starfish_gene] = link
            proteins[locus.starfish_gene] = locus.protein
            empty_models.append(locus)
    captain_ids = sorted(captains_by_gene)

    try:
        # Gene Prediction's final models, read from its GenBank the way BGC Mining reads any input, plus starfish's own YR models of the empty loci (verbatim rows).
        inputs = build_starfish_inputs(StarfishGenome(genbank=genbank), input_dir, genome_id)
        contig = next(iter(families.contig_names), f"{genome_id}{STARFISH_SEPARATOR}{guard.record_id}")
        sketch_gff = input_dir / "ome2step0GFF.txt"
        gff_path = input_dir / f"{genome_id}.gff3"
        lines = [line for line in (gff_path.read_text(encoding="utf-8").splitlines() if inputs.gff else ["##gff-version 3"]) if line]
        lines.extend(_starfish_gff_line(contig, locus) for locus in empty_models)
        header = [line for line in lines if line.startswith("#")]
        body = sorted((line for line in lines if not line.startswith("#")), key=lambda line: (line.split("\t")[0], int(line.split("\t")[3]), int(line.split("\t")[4])))
        gff_path.write_text("\n".join([*header, *body]) + "\n", encoding="utf-8")
        write_table(sketch_gff, None, [(genome_id, gff_path.resolve())])
        (input_dir / "ome2gff.txt").unlink(missing_ok=True)
        write_table(input_dir / "ome2gff.txt", None, [(genome_id, gff_path.resolve())])

        candidates = len(captain_ids)
        bed = mat = tblout = None
        ids_file = f"{STARFISH_GENE_FINDER_DIR}/{prefix}.{INTERSECT_SET}.ids"
        # what `annotate -g` writes when a YR model overlaps an input gene (module docstring): FunSuite writes it, the rule is funsuite-heuristic:starfish-locus-overlap
        write_table(gene_finder / f"{prefix}.{INTERSECT_SET}.ids", None, [(gene, YR_FAMILY) for gene in captain_ids])
        write_table(gene_finder / f"{prefix}.{INTERSECT_SET}.new2overlap.ids", None, new2overlap)
        (gene_finder / f"{prefix}.{INTERSECT_SET}.fas").write_text(_fasta((gene, proteins[gene]) for gene in captain_ids), encoding="utf-8")
        if candidates == 0:
            reason = "0 candidate captains: no YR gene was confirmed on the sequence"
            skipped += [{"step": "sketch", "reason": reason}, {"step": "hmmsearch", "reason": reason}]
        else:
            bed = f"{STARFISH_GENE_FINDER_DIR}/{genome_id}.bed"
            mat = f"{STARFISH_GENE_FINDER_DIR}/{genome_id}.mat"
            merge = STARFISH_DEFAULT_SKETCH_MERGE_BP
            sketch = ["starfish", "sketch", "-m", str(merge), "-q", ids_file, "-g", f"{STARFISH_INPUT_DIR}/{sketch_gff.name}"]
            sketch += ["-i", STARFISH_NEIGHBOURHOOD_TAG, "-x", genome_id, "-o", f"{STARFISH_GENE_FINDER_DIR}/"]
            run_chain_step("sketch", sketch, starfish_dir, log, runs, expect=(bed, mat), env=env, limit=limit)
            tblout = f"{STARFISH_GENE_FINDER_DIR}/{prefix}_vs_YRsuperfams.out"
            family = ["hmmsearch", *STARFISH_FAMILY_HMMSEARCH_OPTIONS, "--cpu", str(families.cpus)]
            family += ["--tblout", tblout, str(db_dir / STARFISH_YR_HMM), f"{STARFISH_GENE_FINDER_DIR}/{prefix}.{INTERSECT_SET}.fas"]
            run_chain_step("hmmsearch", family, starfish_dir, log, runs, expect=(tblout,), env=env, limit=limit)
        manifest = {
            "tool": TOOL,
            "method": upstream_method(TOOL, version),
            "citation": STARFISH_CITATION,
            "scope": STARFISH_SCOPE,
            "element_finder": STARFISH_ELEMENT_FINDER_NOTE,
            "sample": sample_id,
            "genome_id": genome_id,
            "separator": STARFISH_SEPARATOR,
            "step": "gene_prediction",
            "input": {"genbank": str(genbank), "fasta": None, "gff": None, "ignored": []},
            "annotation": {
                "gene_models": inputs.has_gene_models,
                "contigs": inputs.contigs,
                "genes": inputs.genes,
                "notes": [
                    *inputs.notes,
                    "Gene Prediction run: the genes are Gene Prediction's final models; the YR loci were found by `starfish annotate` without -g before they existed",
                    f"the .{INTERSECT_SET}.ids and .{INTERSECT_SET}.new2overlap.ids files were written by FunSuite ({STARFISH_LOCUS_LINK_METHOD}): "
                    "a YR model that a kept Gene Prediction model overlaps on its strand is that model; consolidate was not run",
                ],
            },
            "files": {
                "assembly": f"{STARFISH_INPUT_DIR}/{inputs.assembly.name}",
                "gff": f"{STARFISH_INPUT_DIR}/{gff_path.name}",
                "ome2assembly": f"{STARFISH_INPUT_DIR}/{inputs.ome2assembly.name}",
                "ome2gff": f"{STARFISH_INPUT_DIR}/ome2gff.txt",
                "sketch_gff_table": f"{STARFISH_INPUT_DIR}/{sketch_gff.name}",
                "contig_map": f"{STARFISH_INPUT_DIR}/{inputs.contig_map.name}",
                "gene_map": f"{STARFISH_INPUT_DIR}/{inputs.gene_map.name}",
            },
            "parameters": {"sketch_merge_bp": STARFISH_DEFAULT_SKETCH_MERGE_BP},
            "threads": families.cpus,
            "db_dir": str(db_dir),
            "toolkit": families.toolkit,
            "tool_version": versions,
            "commands": runs,
            "skipped": skipped,
            "outputs": {
                "annotate_set": INTERSECT_SET if candidates else None,
                "gff": None,
                "fas": f"{STARFISH_GENE_FINDER_DIR}/{prefix}.{INTERSECT_SET}.fas" if candidates else None,
                "ids": ids_file if candidates else None,
                "consolidated_gff": None,
                "sketch_bed": bed,
                "sketch_mat": mat,
                "family_tblout": tblout,
            },
            "candidate_captains": candidates,
            "captain_linking": {"method": STARFISH_LOCUS_LINK_METHOD, "rule": "same strand, the largest overlap, then the lowest start, then the lowest locus tag"},
            "families": {key: len(families.loci_of(key)) for key in STARFISH_FAMILY_KEYS},
            "warnings": [],
            "log": str(log),
            "finished": datetime.now(timezone.utc).isoformat(),
        }
        (starfish_dir / STARFISH_MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        captains = read_captains(starfish_dir, sample_id, {guard.record_id or ""})
    except ToolTimeoutError as exc:
        return fail(_explained_failure(exc, log))
    except (RuntimeError, subprocess.CalledProcessError, StarfishPreconditionError, ValueError, OSError) as exc:
        return fail(f"the captain calls failed: {_explained_failure(exc, log)}")

    locus_models = {link.locus.starfish_gene: link.models for link in links}
    loci = [
        StarfishFamilyLocus(
            family=link.locus.family,  # type: ignore[arg-type]
            starfish_gene=link.locus.starfish_gene,
            contig=link.locus.contig,
            start=link.locus.start,
            end=link.locus.end,
            strand=link.locus.strand,  # type: ignore[arg-type]
            metaeuk_bitscore=link.locus.metaeuk_bitscore,
            profile=link.locus.profile,
            evalue=link.locus.evalue,
            bitscore=link.locus.bitscore,
            models=list(locus_models[link.locus.starfish_gene]),
            link="kept_model" if link.models else "no_kept_model",
            method=upstream_method(TOOL, version),
        )
        for link in links
    ]
    tsv = write_loci_tsv(output_dir / LOCI_TSV, links)
    record = StarfishStepRecord(
        genome_id=genome_id,
        run_dir=RUN_DIR,
        manifest_sha256=_sha256(starfish_dir / STARFISH_MANIFEST),
        input_file_sha256=guard.file_sha256 or "",
        input_sequence_sha256=guard.sequence_sha256 or "",
        families={key: len(families.loci_of(key)) for key in STARFISH_FAMILY_KEYS},
        loci=loci,
        captains=len(captains),
        sketch_merge_bp=STARFISH_DEFAULT_SKETCH_MERGE_BP,
        family_hmmsearch_options=list(STARFISH_FAMILY_HMMSEARCH_OPTIONS),
        tool_version={name: (str(versions[name]) if versions.get(name) else None) for name in ("starfish", "metaeuk", "hmmer", "bedtools")},
        method=upstream_method(TOOL, version),
        notes=[
            "no starfish model is written as a gene and starfish consolidate is never run in Gene Prediction",
            "a YR locus a kept Gene Prediction model overlaps on its strand is that model (gene_origin existing); an empty YR locus is starfish's own protein (predicted), never a gene",
        ],
    )
    run = families.run.model_copy(
        update={
            "note": (
                f"{len(families.loci)} family locus/loci; {len(captains)} candidate captain(s) on {sum(1 for c in captains if c.gene_origin == 'existing')} Gene Prediction gene(s) "
                f"and {sum(1 for c in captains if c.gene_origin == 'predicted')} empty locus/loci; no starfish model is written as a gene"
            ),
            "wall_time_s": round((families.run.wall_time_s or 0) + (time.monotonic() - started), 3),
        }
    )
    return StarfishCaptainCalls(
        run=run,
        record=record,
        captains=captains,
        files={"starfish_loci": tsv, "starfish_manifest": starfish_dir / STARFISH_MANIFEST},
        links=links,
    )


def read_captains(starfish_dir: Path, sample_name: str, known_scaffolds: set[str] | None = None) -> list[StarfishCaptain]:
    """The candidate captains of a single-genome starfish run directory, read by BGC Mining's own parser (``StarfishParser.parse_candidate_captains``) into the
    report model: the one reading, whether BGC Mining ran starfish or Gene Prediction did."""
    parsed = StarfishParser().parse_candidate_captains(starfish_dir, sample_name, known_scaffolds=known_scaffolds)
    return [StarfishCaptain.model_validate(captain.model_dump()) for captain in parsed]
