"""BGC Annotate: virulence-phenotype homology transfer, DIAMOND against PHI-base 4.19 (T679, board decision 79;
spec ``docs/bgc_annotate.md`` §32, the setup asset ``docs/phibase.md`` / :mod:`funsuite_bgc_np.phibase_db`).

The annotator ``phibase`` searches every protein of the scope against the host-track partitions of the PHI-base database
``funsuite setup --tools phibase`` installs: ``phibase_plant`` (proteins with an interaction on a plant host) and
``phibase_animal`` (an animal host, humans included). A hit is **a virulence phenotype, never a function**: PHI-base says that a
pathogen gene was deleted or mutated and that the mutant's virulence was lost, reduced, increased or unchanged on a stated host, which
is a phenotype of a mutant. It is therefore its own feature type, ``phi_hit``, written by its own annotator and kept apart from
``reference_homology``'s ``ref_hit`` (T270): no ``phi_hit`` row feeds P1, a protein class, a reaction class, an EC number or a product
name, and the type is in the policies' ``never_informs_level`` (decision 79, T677 D1), so a gene's role and level are what they were
without it. T686 reads the rows for the gene's ``virulence`` block.

**Which partition.** The host context of the run (:mod:`funsuite_bgc_np.host_context`, T677 D2: ``AnnotatorContext.options["host_context"]``)
chooses: ``plant`` searches the plant-host partition only, ``animal`` the animal-host partition only, ``both`` and ``unknown`` (the
default) both, and a partition that is not searched is a tool run recorded ``not_requested`` with the reason
(:func:`~funsuite_bgc_np.host_context.host_gate_reason`). One DIAMOND search per partition searched, the options of the
characterized-reference search (``TOOL_DEFAULTS["phibase"]``: ``--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1
--query-cover 50 --subject-cover 50``); each row names its partition (``track``, ``partition``). A protein with interactions on both
kingdoms (``host_dual``, 80 of 11,321) is in both partitions, and each partition's row reads only the interactions of its own host
kingdom. The 79 proteins whose hosts are neither plant nor animal (a fungus, an amoeba) are in the whole-set database only and are not
searched here.

**One row per claim.** A PHI-base protein is a list of interactions, each with a pathogen, a host and a phenotype. A row is one claim
of one hit: the interactions of the hit protein on the track's host kingdom that share a phenotype class and the same-genus verdict
(:func:`group_interactions`), with the strongest as the representative (``phi_base_id``, ``pathogen_species``, ``host_species``,
``pubmed`` ...) and every one listed in ``interactions``. The rows of a hit protein therefore never mix "loss of pathogenicity" with
"unaffected pathogenicity", and the level, the polarity and the genus verdict of a row are about all its interactions alike.

**The level hint** (:func:`level_hint`; the floors are ``TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]``, **measured by T688** (measurement 1, 2026-11-05 and again on 2026-11-20 on the builder-2 partitions of T700 with the same floors,
``resources/virulence/phibase_transfer_calibration.json``, spec §32.14), by host track, phenotype class of the reference and relation of its pathogen to the genome's;
the first release's T270 floors were provisional). Reconciliation (T686) may cap it, never raise it; **no row is E1 at first release** (an E1 is a characterized
reference whose *function* is experimentally shown, spec §5; a knock-out phenotype shows a contribution to virulence, a different claim):

* the **class** of a claim is ``strong`` (``loss of pathogenicity``, ``effector (plant avirulence determinant)``), ``weak`` (``reduced virulence``, ``increased virulence
  (hypervirulence)``) or ``negative`` (a **tested negative**, ``unaffected pathogenicity``: the gene was assayed and found not to matter);
* the **relation** is ``near_identical`` for a hit at identity >= 0.95 (the gene, or a copy of it in another record), else ``same_genus`` (the pathogen is of the
  genome's genus), ``other_genus`` (another genus of Pezizomycotina, or a genus not assessed) or ``outside_pezizomycotina``;
* the measured floors of that track, class and relation give ``E2`` or ``E3`` when the hit reaches them (identity, the smaller coverage, bit score) and ``E4`` otherwise;
  a floor that is ``None`` is a level the measurement found no reliable floor for, so it is never reached there: on the animal track no PHI-base hit is E2 or E3, and a
  tested negative is always E4 (it keeps its row and its ``polarity`` ``negative``);
* every phenotype that is not a virulence phenotype (``lethal``, ``chemistry target: ...``, ``enhanced antagonism``, none recorded) is kept as a row with ``polarity``
  ``none`` and ``virulence_phenotype`` false at E4: it makes no virulence claim and a reader counts nothing of it.

A tested negative is **evidence against** a virulence association, never a positive vote: its row has ``polarity`` ``negative`` and
``tested_negative`` true. The genus verdict (``same_genus`` true, false or null) is the genome's genus against the pathogen's from the
pinned NCBI Taxonomy (:mod:`funsuite_bgc_np.taxon_relation`, T437; ``funsuite-heuristic:taxon-relation``), and ``null`` (the genome
records no taxon, or a taxon is unresolved: ``same_genus_basis`` says which) is read as another genus: E2 needs a verdict of true.

The chunks run through the runner's per-key cache (500 proteins a chunk, each with every CPU), DIAMOND's tables are kept in
``raw/phibase/<chunk>/``, and what decides only how they are read (the thresholds, the phenotype table, the rows version, the vocabulary,
the references' sha256 and the genome's taxon) is the **reading key** (:func:`reading_parameters`, :meth:`Phibase.reread`): a new
threshold re-reads every cached chunk's tables and runs DIAMOND on nothing.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .. import phibase_db as pdb
from .. import refhits_db as refdb
from .. import taxon_relation as taxrel
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..host_context import DEFAULT_HOST_CONTEXT, HOST_TRACKS, host_context_of, host_gate_reason, host_tracks
from ..reporting import TimeLimit, run_process
from ..taxonomy import TOOL as TAXONOMY_TOOL
from ..taxonomy import Taxonomy
from . import virulence_calibration as cal
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)

#: The annotator's id (spec §8), the tool it runs and the feature type it writes.
ANNOTATOR = "phibase"
TOOL = "DIAMOND"
PHI_HIT = "phi_hit"
#: The version of the row rules below (the grouping, the level hint, the qualifiers): in the reading key, so a change reads every cached chunk again.
ROWS_VERSION = "1"
#: The FunSuite rules a row's values carry besides DIAMOND's own numbers (a value not made by the upstream tool names its method).
LEVEL_METHOD = "funsuite-heuristic:phibase-level-hint"
PHENOTYPE_METHOD = "funsuite-heuristic:phibase-phenotype-class"
GENUS_METHOD = taxrel.RELATION_METHOD
LEVEL_NOTE = (
    "A PHI-base hit transfers a virulence phenotype of a mutant (the gene was disrupted in the pathogen named and the host named), not a function, "
    "and does not say the gene is a virulence factor in this organism. Not E1 at first release (decision 79); reconciliation may cap "
    "the level, never raise it; the type informs no level of the gene"
)

POSITIVE = "positive"
NEGATIVE = "negative"
#: ``polarity`` of a phenotype that is not a virulence phenotype: the row makes no virulence claim.
NO_CLAIM = "none"
TESTED_NEGATIVE = "tested_negative"


@dataclass(frozen=True)
class PhenotypeClass:
    """One virulence phenotype of PHI-base's ``Phenotype_of_mutant`` (as the release writes it, compared in lower case), its code, whether it
    is positive evidence of a virulence association or a tested negative, and whether it is a *strong* phenotype (the two that can earn E2)."""

    code: str
    term: str
    polarity: str
    strong: bool


#: The five virulence phenotypes of PHI-base 4.19 that make a claim, in the order a hit's rows are written. Every other phenotype
#: (``lethal``, ``chemistry target: resistance to chemical`` / ``sensitivity to chemical``, ``enhanced antagonism``, none recorded) is a row
#: of polarity ``none`` at E4.
PHENOTYPES: tuple[PhenotypeClass, ...] = (
    PhenotypeClass("loss_of_pathogenicity", "loss of pathogenicity", POSITIVE, True),
    PhenotypeClass("effector", "effector (plant avirulence determinant)", POSITIVE, True),
    PhenotypeClass("reduced_virulence", "reduced virulence", POSITIVE, False),
    PhenotypeClass("increased_virulence", "increased virulence (hypervirulence)", POSITIVE, False),
    PhenotypeClass(TESTED_NEGATIVE, "unaffected pathogenicity", NEGATIVE, False),
)
_BY_TERM = {phenotype.term: phenotype for phenotype in PHENOTYPES}


def classify_phenotype(text: Any) -> PhenotypeClass | None:
    """The class of PHI-base's phenotype text (case and spacing ignored), ``None`` for a phenotype that is not a virulence phenotype."""
    return _BY_TERM.get(" ".join(str(text or "").split()).casefold())


def _slug(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").casefold()).strip("_") or "not_recorded"


def claim_code(text: Any) -> str:
    """The code of a claim: a class code of :data:`PHENOTYPES`, else ``other_<phenotype>`` (``other_lethal``, ``other_not_recorded``)."""
    phenotype = classify_phenotype(text)
    return phenotype.code if phenotype else f"other_{_slug(text)}"


# --------------------------------------------------------------------------------------------------------------------
# The rules (TOOL_DEFAULTS) and the level hint


@dataclass(frozen=True)
class PhibaseRules:
    """``TOOL_DEFAULTS["bgc_annotate"]["phibase"]``: the floors of the level hint, measured by T688 (measurement 1): ``floors[track][class][relation]`` is
    ``{"e2": floors | None, "e3": floors | None}`` and a floors entry is ``{"identity", "coverage", "bitscore"}``."""

    floors: Mapping[str, Any]
    measurement: Mapping[str, Any]

    @classmethod
    def from_defaults(cls) -> PhibaseRules:
        section = TOOL_DEFAULTS["bgc_annotate"]["phibase"]
        rules = cls(floors=section["floors"], measurement=section["measurement"])
        rules.check()
        return rules

    def check(self) -> None:
        """The table is complete, its floors are fractions, a level that has no floor says so with ``None``, E2's floors are not looser than E3's and a tested negative has no E2."""
        problems = []
        for track in cal.TRACKS:
            for klass in cal.CLASSES:
                for relation in cal.RELATIONS:
                    try:
                        entry = self.floors[track][klass][relation]
                        e2, e3 = entry["e2"], entry["e3"]
                    except (KeyError, TypeError):
                        problems.append(f"{track}/{klass}/{relation} is missing")
                        continue
                    for level, floor in (("e2", e2), ("e3", e3)):
                        if floor is None:
                            continue
                        values = [floor.get("identity"), floor.get("coverage"), floor.get("bitscore")]
                        if not all(isinstance(v, (int, float)) for v in values) or not (0.0 <= values[0] <= 1.0 and 0.0 <= values[1] <= 1.0 and values[2] >= 0.0):
                            problems.append(f"{track}/{klass}/{relation} {level} is not {{identity, coverage, bitscore}} within range")
                    if e2 is not None and (e3 is None or not cal.floors_from_dict(e2).at_least(cal.floors_from_dict(e3))):
                        problems.append(f"{track}/{klass}/{relation}: E2's floors are looser than E3's, or E2 has no E3 below it")
                    if klass == "negative" and e2 is not None:
                        problems.append(f"{track}/negative/{relation}: a tested negative is never above E3")
        if problems:
            raise ValueError("TOOL_DEFAULTS['bgc_annotate']['phibase']['floors']: " + "; ".join(problems))

    def floors_for(self, track: str, klass: str, relation: str) -> tuple[Mapping[str, float] | None, Mapping[str, float] | None]:
        entry = self.floors[track][klass][relation]
        return entry["e2"], entry["e3"]

    def record(self) -> dict[str, Any]:
        return {
            "floors": self.floors,
            "measurement": self.measurement,
            "status": f"measured by measurement {self.measurement.get('id')} of the virulence calibration on {self.measurement.get('measured_on')} (separately for the plant and animal tracks, by phenotype class and relation)",
        }

    def text(self, track: str, klass: str, relation: str) -> str:
        e2, e3 = self.floors_for(track, klass, relation)

        def words(floor: Mapping[str, float] | None) -> str:
            if floor is None:
                return "never reached (the measurement found no reliable floor)"
            return f"identity >= {floor['identity']:g}, both coverages >= {floor['coverage']:g}, bit score >= {floor['bitscore']:g}"

        return (
            f"{track}-host track, {klass} phenotype, {relation.replace('_', ' ')}: E2 {words(e2)}; E3 {words(e3)}; E4 below; never E1 "
            f"(floors measured by measurement {self.measurement.get('id')} of the virulence calibration, {self.measurement.get('measured_on')})"
        )


def level_stratum(phenotype: PhenotypeClass | None, same_genus: bool | None, pathogen_group: Any, identity: float) -> tuple[str, str] | None:
    """The phenotype class and the relation that choose a claim's floors (``None``: not a virulence phenotype, so E4)."""
    if phenotype is None:
        return None
    klass = "negative" if phenotype.polarity == NEGATIVE else ("strong" if phenotype.strong else "weak")
    return klass, cal.relation_of_hit(identity, same_genus, pathogen_group)


def level_hint(
    phenotype: PhenotypeClass | None,
    same_genus: bool | None,
    pathogen_group: Any,
    track: str,
    identity: float,
    q_coverage: float,
    t_coverage: float,
    bitscore: float,
    rules: PhibaseRules,
) -> str:
    """The level hint of one claim (see the module doc). Never ``E1``."""
    stratum = level_stratum(phenotype, same_genus, pathogen_group, identity)
    if stratum is None:
        return "E4"
    coverage = min(q_coverage, t_coverage)
    e2, e3 = rules.floors_for(track, *stratum)

    def reached(floor: Mapping[str, float] | None) -> bool:
        return floor is not None and identity >= floor["identity"] - 1e-9 and coverage >= floor["coverage"] - 1e-9 and bitscore >= floor["bitscore"] - 1e-9

    if reached(e2):
        return "E2"
    return "E3" if reached(e3) else "E4"


# --------------------------------------------------------------------------------------------------------------------
# Tracks, partitions and the host context


def search_options() -> tuple[str, ...]:
    """The DIAMOND options of every search (``TOOL_DEFAULTS["phibase"]``, a constant of the code): T270's, ``--ultra-sensitive --evalue 1e-5
    --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50``."""
    section = TOOL_DEFAULTS["phibase"]
    return (
        f"--{section['sensitivity']}",
        "--evalue",
        format(float(section["evalue"]), "g"),
        "--max-target-seqs",
        str(int(section["max_target_seqs"])),
        "--max-hsps",
        str(int(section["max_hsps"])),
        "--query-cover",
        str(int(section["query_cover"])),
        "--subject-cover",
        str(int(section["subject_cover"])),
    )


def tracks_for(host_context: str) -> tuple[str, ...]:
    """The host tracks (partitions) searched under ``host_context``: the declared host's track, or both under ``both`` and ``unknown``
    (PHI-base is host-agnostic: the host-gated tools are the others)."""
    return host_tracks(host_context) or HOST_TRACKS


#: What a track's partition holds, for the reason a partition was not searched (``host_gate_reason``'s "<what> does not occur in this input").
_TRACK_WORDS = {"plant": "a plant-host PHI-base reference", "animal": "an animal-host PHI-base reference"}


def not_searched_reason(host_context: str, track: str) -> str | None:
    """Why ``track``'s partition was not searched under ``host_context`` (``None``: it was)."""
    if track in tracks_for(host_context):
        return None
    return host_gate_reason(host_context, (track,), _TRACK_WORDS[track])


def tool_name(track: str) -> str:
    """The ``tool`` of the rows (and the tool run) of one partition's search: the runner counts the proteins with a row of each tool run."""
    return f"{TOOL} (PHI-base {track}-host partition)"


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[PHI_HIT].emitters if e.annotator == ANNOTATOR)


# --------------------------------------------------------------------------------------------------------------------
# The installed databases and the search


@dataclass(frozen=True)
class PartitionDatabase:
    """One installed PHI-base partition as a run records it."""

    track: str
    key: str
    release: str
    release_tag: str
    dmnd: Path
    refs: Path
    fasta_sha256: str
    refs_sha256: str
    entries: int


class PhibaseSearch:
    """DIAMOND blastp of a chunk's proteins against each host-track partition searched, in the asset root ``funsuite setup --tools phibase``
    built (:func:`funsuite_bgc_np.phibase_db.phibase_root`); the references are read from ``phibase.refs.tsv``."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or pdb.phibase_root()
        self._manifest: dict[str, Any] | None = None

    @property
    def manifest(self) -> dict[str, Any]:
        if self._manifest is None:
            self._manifest = json.loads((self.root / pdb.MANIFEST_FILE).read_text(encoding="utf-8"))
        return self._manifest

    def version(self, limit: TimeLimit) -> str:
        return pdb.diamond_version(limit)

    def databases(self, tracks: Sequence[str]) -> list[PartitionDatabase]:
        """The databases of ``tracks``, in the order of :data:`~funsuite_bgc_np.host_context.HOST_TRACKS`."""
        built = self.manifest["built_files"]
        found = []
        for track in HOST_TRACKS:
            if track not in tracks:
                continue
            files = pdb.database_files(track)
            found.append(
                PartitionDatabase(
                    track=track,
                    key=pdb.DATABASE_NAMES[track],
                    release=str(self.manifest["release"]),
                    release_tag=str(self.manifest["release_tag"]),
                    dmnd=self.root / files["dmnd"],
                    refs=self.root / pdb.REFS_FILE,
                    fasta_sha256=str(built[files["faa"]]["sha256"]),
                    refs_sha256=str(built[pdb.REFS_FILE]["sha256"]),
                    entries=int(self.manifest["partitions"][track]["proteins"]),
                )
            )
        return found

    def search(
        self, query: Path, workdir: Path, threads: int, limit: TimeLimit, tracks: Sequence[str]
    ) -> tuple[dict[str, list[dict[str, Any]]], list[list[str]], dict[str, float]]:
        """Run DIAMOND on ``query`` (FASTA named by query id) against each partition of ``tracks``; each table is kept in ``workdir`` as
        ``diamond_<database>.tsv``. Returns the hits by track, the command lines with the chunk's own files named by placeholders (the record does
        not depend on where the chunk ran) and the seconds each search took."""
        hits: dict[str, list[dict[str, Any]]] = {}
        shown: list[list[str]] = []
        seconds: dict[str, float] = {}
        for database in self.databases(tracks):
            out = workdir / f"diamond_{database.key}.tsv"
            started = time.monotonic()
            hits[database.track] = _run_blastp(database.dmnd, query, out, threads, limit)
            seconds[database.track] = time.monotonic() - started
            shown.append(display_command(database.dmnd.name, threads))
        return hits, shown, seconds

    def references(self, ids: Sequence[str] | set[str]) -> dict[str, dict[str, Any]]:
        return pdb.installed_references(ids, self.root)


def _run_blastp(database: Path, query: Path, out: Path, threads: int, limit: TimeLimit) -> list[dict[str, Any]]:
    binary = pdb.diamond_binary()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        command = refdb.blastp_command(binary, database, query, out, Path(tmp), threads, search_options())
        result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"DIAMOND blastp on {database.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
    return refdb.parse_hits(out.read_text(encoding="utf-8") if out.is_file() else "")


def display_command(database_name: str, threads: int) -> list[str]:
    """A search's command line as a record shows it: the installed database under ``<phibase>``, the chunk's files under placeholders."""
    return refdb.blastp_command(
        "diamond",
        Path("<phibase>") / database_name,
        Path("<query>.faa"),
        Path(f"<chunk>/diamond_{Path(database_name).stem}.tsv"),
        Path("<tmpdir>"),
        threads,
        search_options(),
    )


# --------------------------------------------------------------------------------------------------------------------
# The genus verdict and the claims


#: The last part of a row's ``feature_id``: the genus verdict of its claim.
GENUS_SLUG: Mapping[bool | None, str] = {True: "same_genus", False: "other_genus", None: "genus_not_assessed"}


def _record_number(record_id: Any) -> int:
    found = re.search(r"\d+", str(record_id or ""))
    return int(found.group()) if found else 0


def _taxid_of(interaction: Mapping[str, Any]) -> Any:
    current = interaction.get("pathogen_taxid_current")
    return current if current not in (None, "") else interaction.get("pathogen_taxid")


@dataclass(frozen=True)
class GenusVerdict:
    """Whether the pathogen of one interaction is of the genome's genus, and how it relates to the genome (R0 to R5 of T437)."""

    same_genus: bool | None
    basis: str
    relation: str
    relation_basis: str
    non_independent: bool
    pathogen_genus: str | None


NO_GENOME = GenusVerdict(None, "no_genome_taxon_given", taxrel.NOT_ASSESSED, "genome_taxon_not_recorded", False, None)


def genus_verdict(interaction: Mapping[str, Any], identity: float, q_coverage: float, t_coverage: float, relations: taxrel.RelationContext | None) -> GenusVerdict:
    """The genus verdict of one interaction's pathogen against the genome's taxon (``relations``: T437's context; ``None``: no taxon was given, as for a FASTA search
    with no ``--organism``). ``same_genus`` is ``None``, never a guess, when the genome's taxon or the pathogen's does not resolve to a genus."""
    if relations is None:
        return NO_GENOME
    relation, taxon = relations.relation(
        {"taxon_id": _taxid_of(interaction), "organism": interaction.get("pathogen_species")}, identity, q_coverage, t_coverage
    )
    genus = taxon.genus[1] if taxon.genus else None
    sample = relations.sample
    if not sample.resolved:
        return GenusVerdict(None, "genome_taxon_not_recorded", relation.code, relation.basis, relation.non_independent, genus)
    if sample.genus is None:
        return GenusVerdict(None, "genome_taxon_has_no_genus", relation.code, relation.basis, relation.non_independent, genus)
    if not taxon.resolved:
        return GenusVerdict(None, "pathogen_taxon_unresolved", relation.code, relation.basis, relation.non_independent, genus)
    if taxon.genus is None:
        return GenusVerdict(None, "pathogen_taxon_has_no_genus", relation.code, relation.basis, relation.non_independent, genus)
    return GenusVerdict(sample.genus[0] == taxon.genus[0], "genus_taxid", relation.code, relation.basis, relation.non_independent, genus)


@dataclass(frozen=True)
class Claim:
    """One group of interactions of a hit protein on one track: a phenotype claim (``code``) with one genus verdict, its interactions
    (the representative first)."""

    code: str
    phenotype: PhenotypeClass | None
    same_genus: bool | None
    members: tuple[tuple[Mapping[str, Any], GenusVerdict], ...]


def _relation_rank(code: str) -> int:
    return taxrel.RELATIONS.index(code) if code in taxrel.RELATIONS else len(taxrel.RELATIONS)


def _member_order(member: tuple[Mapping[str, Any], GenusVerdict]) -> tuple[int, int, int, str]:
    interaction, verdict = member
    # the pathogen closest to the genome first, a Pezizomycotina before another group, then PHI-base's own record number
    return (_relation_rank(verdict.relation), 0 if interaction.get("pathogen_group") == pdb.PEZIZOMYCOTINA else 1, _record_number(interaction.get("record_id")), str(interaction.get("phi_id") or ""))


def _claim_order(claim: Claim) -> tuple[int, int, str]:
    position = next((i for i, p in enumerate(PHENOTYPES) if claim.phenotype is p), len(PHENOTYPES))
    genus = {True: 0, False: 1, None: 2}[claim.same_genus]
    return position, genus, claim.code


def group_interactions(
    interactions: Sequence[Mapping[str, Any]],
    track: str,
    identity: float,
    q_coverage: float,
    t_coverage: float,
    relations: taxrel.RelationContext | None,
) -> list[Claim]:
    """The claims of a hit protein on ``track``: its interactions whose host kingdom is the track's, grouped by phenotype claim and genus verdict, each group's
    members ordered closest pathogen first, the groups in the order of :data:`PHENOTYPES` (virulence phenotypes first, then the other phenotypes by name), the
    same genus before another genus before an unassessed one. The interactions of another kingdom are the other partition's."""
    groups: dict[tuple[str, bool | None], list[tuple[Mapping[str, Any], GenusVerdict]]] = {}
    for interaction in interactions:
        if interaction.get("host_kingdom") != track:
            continue
        verdict = genus_verdict(interaction, identity, q_coverage, t_coverage, relations)
        groups.setdefault((claim_code(interaction.get("phenotype")), verdict.same_genus), []).append((interaction, verdict))
    claims = []
    for (code, same_genus), members in groups.items():
        phenotype = next((p for p in PHENOTYPES if p.code == code), None)
        claims.append(Claim(code, phenotype, same_genus, tuple(sorted(members, key=_member_order))))
    return sorted(claims, key=_claim_order)


# --------------------------------------------------------------------------------------------------------------------
# The rows


def _interaction_record(interaction: Mapping[str, Any], verdict: GenusVerdict) -> dict[str, Any]:
    return {
        "phi_id": interaction.get("phi_id"),
        "record_id": interaction.get("record_id"),
        "phenotype": interaction.get("phenotype"),
        "pathogen_species": interaction.get("pathogen_species"),
        "pathogen_taxid": _taxid_of(interaction),
        "pathogen_group": interaction.get("pathogen_group"),
        "host_species": interaction.get("host_species"),
        "host_class": interaction.get("host_class"),
        "disease": interaction.get("disease"),
        "evidence": interaction.get("evidence"),
        "pubmed": interaction.get("pubmed_id"),
        "doi": interaction.get("doi"),
        "same_genus": verdict.same_genus,
        "taxon_relation": verdict.relation,
    }


def _label(accession: str, meta: Mapping[str, Any], claim: Claim) -> str:
    representative = claim.members[0][0]
    names = meta.get("gene_names") or []
    gene = str(representative.get("gene") or (names[0] if names else accession))
    phenotype = representative.get("phenotype") or "no phenotype recorded"
    more = f" and {len(claim.members) - 1} more" if len(claim.members) > 1 else ""
    return f"{phenotype}: {gene} of {representative.get('pathogen_species') or 'an unnamed pathogen'}{more} (PHI-base {accession})"


def claim_row(
    hit: Mapping[str, Any],
    rank: int,
    meta: Mapping[str, Any],
    claim: Claim,
    database: PartitionDatabase,
    version: str,
    rules: PhibaseRules,
    relations: taxrel.RelationContext | None,
) -> dict[str, Any]:
    """The ``phi_hit`` row of one claim of one hit: DIAMOND's numbers as it wrote them, the representative interaction's qualifiers and every interaction of the claim."""
    accession = str(hit["sseqid"])
    identity = round(float(hit["pident"]) / 100.0, 6)
    q_coverage = round(float(hit["qcovhsp"]) / 100.0, 6)
    t_coverage = round(float(hit["scovhsp"]) / 100.0, 6)
    bitscore = float(hit["bitscore"])
    representative, verdict = claim.members[0]
    level = level_hint(claim.phenotype, claim.same_genus, representative.get("pathogen_group"), database.track, identity, q_coverage, t_coverage, bitscore, rules)
    stratum = level_stratum(claim.phenotype, claim.same_genus, representative.get("pathogen_group"), identity)
    members = [interaction for interaction, _ in claim.members]
    verdicts = [v for _, v in claim.members]
    polarity = claim.phenotype.polarity if claim.phenotype else NO_CLAIM
    qualifiers: dict[str, Any] = {
        "reference_id": accession,
        "accession": accession,
        "gene_names": list(meta.get("gene_names") or []),
        "track": database.track,
        "partition": database.key,
        "host_dual": bool(meta.get("host_dual")),
        "ref_sequence_source": meta.get("sequence_source"),
        "phenotype": representative.get("phenotype"),
        "phenotype_class": claim.code,
        "phenotype_method": PHENOTYPE_METHOD,
        "virulence_phenotype": claim.phenotype is not None,
        "polarity": polarity,
        "tested_negative": claim.code == TESTED_NEGATIVE,
        "phi_base_id": representative.get("phi_id"),
        "record_id": representative.get("record_id"),
        "pathogen_species": representative.get("pathogen_species"),
        "pathogen_taxid": _taxid_of(representative),
        "pathogen_group": representative.get("pathogen_group"),
        "pathogen_genus": verdict.pathogen_genus,
        "host_species": representative.get("host_species"),
        "host_kingdom": database.track,
        "host_class": representative.get("host_class"),
        "pubmed": representative.get("pubmed_id"),
        "doi": representative.get("doi"),
        "same_genus": claim.same_genus,
        "same_genus_basis": verdict.basis,
        "same_genus_method": GENUS_METHOD,
        "taxon_relation": verdict.relation,
        "taxon_relation_basis": verdict.relation_basis,
        # decision 56, as for ref_hit: a pathogen of the genome's own strain or species counts, flagged; here only when no interaction of the claim is of another species
        "non_independent": all(v.non_independent for v in verdicts),
        "n_interactions": len(members),
        "host_classes": sorted({str(m["host_class"]) for m in members if m.get("host_class")}),
        "pathogen_groups": sorted({str(m["pathogen_group"]) for m in members if m.get("pathogen_group")}),
        "interactions": [_interaction_record(m, v) for m, v in claim.members],
        "rank": rank,
        "s_start": int(hit["sstart"]),
        "s_end": int(hit["send"]),
        "q_length": int(hit["qlen"]),
        "s_length": int(hit["slen"]),
        "alignment_length": int(hit["length"]),
        "level_rule": rules.text(database.track, *stratum) if stratum else "not a virulence phenotype: E4, no claim",
        "level_stratum": {"track": database.track, "class": stratum[0], "relation": stratum[1]} if stratum else None,
        "level_method": LEVEL_METHOD,
        "level_note": LEVEL_NOTE,
    }
    return {
        "tool": tool_name(database.track),
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "db_name": database.key,
        "db_version": database.release_tag,
        "feature_type": PHI_HIT,
        "feature_id": f"{database.key}:{accession}:{claim.code}:{GENUS_SLUG[claim.same_genus]}",
        "feature_label": _label(accession, meta, claim),
        "q_start": int(hit["qstart"]),
        "q_end": int(hit["qend"]),
        "score": bitscore,
        "score_kind": "bitscore",
        "evalue": float(hit["evalue"]),
        "identity": identity,
        "q_coverage": q_coverage,
        "t_coverage": t_coverage,
        "evidence_class": _evidence_class(),
        "level_hint": level,
        "qualifiers": qualifiers,
    }


def phi_rows(
    hits_by_track: Mapping[str, Sequence[Mapping[str, Any]]],
    references: Mapping[str, Mapping[str, Any]],
    databases: Sequence[PartitionDatabase],
    version: str,
    rules: PhibaseRules,
    relations: taxrel.RelationContext | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """``phi_hit`` rows by query (sequence key or FASTA id): partition by partition, each query's hits best first (bit score, then E-value, then accession), each
    hit's claims in the order of :func:`group_interactions`. A subject DIAMOND names that is not a reference of the installation, or a hit protein with no
    interaction on its partition's host kingdom, is a ``ValueError`` (the database and its references are one build)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for database in databases:
        by_query: dict[str, list[Mapping[str, Any]]] = {}
        for hit in hits_by_track.get(database.track) or []:
            by_query.setdefault(str(hit["qseqid"]), []).append(hit)
        for query in sorted(by_query):
            ordered = sorted(by_query[query], key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))
            for rank, hit in enumerate(ordered, start=1):
                accession = str(hit["sseqid"])
                meta = references.get(accession)
                if meta is None:
                    raise ValueError(f"DIAMOND named the subject {accession!r}, which is not a reference of {database.key}")
                identity = round(float(hit["pident"]) / 100.0, 6)
                q_coverage = round(float(hit["qcovhsp"]) / 100.0, 6)
                t_coverage = round(float(hit["scovhsp"]) / 100.0, 6)
                claims = group_interactions(meta.get("interactions") or [], database.track, identity, q_coverage, t_coverage, relations)
                if not claims:
                    raise ValueError(f"{accession} is in {database.key} but records no interaction on a {database.track} host")
                for claim in claims:
                    out.setdefault(query, []).append(claim_row(hit, rank, meta, claim, database, version, rules, relations))
    return out


def search_rows(
    search: PhibaseSearch,
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    threads: int,
    limit: Any,
    version: str,
    tracks: Sequence[str],
    rules: PhibaseRules,
    relations: taxrel.RelationContext | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int], list[list[str]], dict[str, float]]:
    """Search ``proteins`` (``(query id, sequence)``) and build their rows: ``(rows by query, hits by track, commands, seconds by track)``. The query FASTA is
    written outside ``workdir``, which keeps only DIAMOND's tables."""
    with tempfile.TemporaryDirectory() as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        hits, commands, seconds = search.search(query, workdir, threads, limit, tracks)
    wanted = {name for name, _ in proteins}
    for track, found in hits.items():
        stray = sorted({str(hit["qseqid"]) for hit in found} - wanted)
        if stray:
            raise ValueError(f"DIAMOND named the query {stray[0]!r} in the {track}-host partition, which this search did not ask about")
    databases = search.databases(tracks)
    references = search.references({str(hit["sseqid"]) for found in hits.values() for hit in found})
    rows = phi_rows(hits, references, databases, version, rules, relations)
    return rows, {track: len(found) for track, found in hits.items()}, commands, seconds


def reading_parameters(
    databases: Sequence[PartitionDatabase], rules: PhibaseRules | None = None, relations: taxrel.RelationContext | None = None
) -> dict[str, Any]:
    """What this annotator's rows depend on besides DIAMOND's own tables (the runner's reading key): the level-hint floors, the phenotype table, this module's rows
    version, the vocabulary, the sha256 of the references the claims are read from and the genome's taxon with the taxonomy and rules that give the genus verdict. A
    change of any of them makes the runner read every cached chunk's kept tables again (:meth:`Phibase.reread`) and run DIAMOND on nothing."""
    return {
        "rules": (rules or PhibaseRules.from_defaults()).record(),
        "phenotypes": [{"code": p.code, "term": p.term, "polarity": p.polarity, "strong": p.strong} for p in PHENOTYPES],
        "rows_version": ROWS_VERSION,
        "vocabulary_version": vocabulary().version,
        "refs_sha256": {d.track: d.refs_sha256 for d in databases},
        "taxon_relation": relations.record() if relations is not None else None,
    }


# --------------------------------------------------------------------------------------------------------------------
# The annotator


@register_annotator
class Phibase(Annotator):
    """``phibase`` (T679, spec §32): DIAMOND against the host-track partitions of PHI-base 4.19; a ``phi_hit`` row is a claim about a virulence phenotype."""

    name = ANNOTATOR
    tool = TOOL
    # DIAMOND (funsuite-mibig-blast) and the PHI-base partitions of funsuite setup --tools phibase; the pinned NCBI taxonomy index that gives each claim its genus verdict (T437)
    required_tools = (pdb.TOOL, TAXONOMY_TOOL)
    chunk_size = 500
    cpus_per_chunk = None
    #: The search (a test replaces it).
    search_class = PhibaseSearch

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._search: PhibaseSearch | None = None
        self._version = ""
        self._host = DEFAULT_HOST_CONTEXT
        self._tracks: tuple[str, ...] = ()
        self._rules: PhibaseRules | None = None
        self._cpus = 1
        self._relations: taxrel.RelationContext | None = None
        self._taxonomy: Taxonomy | None = None
        self._seconds: dict[str, float] = {}
        self._searched = 0
        self._hits: dict[str, int] = {}

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        host = host_context_of(context.options)
        tracks = tracks_for(host)
        search = self.search_class()
        version = search.version(context.limit)
        databases = search.databases(tracks)
        manifest = search.manifest
        rules = PhibaseRules.from_defaults()
        taxonomy = Taxonomy.open_installed()
        relations = taxrel.RelationContext.build(taxonomy, context.sample_taxon)
        with self._lock:
            if self._taxonomy is not None:
                self._taxonomy.close()
            self._taxonomy, self._relations = taxonomy, relations
            self._search, self._version, self._host, self._tracks, self._rules, self._cpus = search, version, host, tracks, rules, context.cpus
            self._seconds, self._searched, self._hits = {}, 0, {}
        genome = relations.sample
        context.log(
            f"{ANNOTATOR}: genus of every claim against the genome: "
            + (f"{genome.name} (taxid {genome.taxid}, {genome.rank}; {genome.source})" if genome.resolved else f"not assessed ({genome.reason})")
        )
        context.log(
            f"{ANNOTATOR}: host context {host}: DIAMOND {version} against "
            + ", ".join(f"the {d.track}-host partition of PHI-base {d.release} ({d.entries} proteins)" for d in databases)
            + "".join(f"; the {t}-host partition is not searched ({not_searched_reason(host, t)})" for t in HOST_TRACKS if t not in tracks)
        )
        records = tuple(
            AnnotationDatabase(name=d.key, version=d.release_tag, sha256=d.fasta_sha256, version_source="pinned") for d in databases
        )
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=records,
            # What decides how DIAMOND runs, the cache key's: its options, the partitions searched and what they were built from. The host context itself is not here (the
            # rows depend on the partitions searched, so `plant` of a run and `plant` of another share a cache, and so do `both` and `unknown`).
            parameters={
                "diamond_options": list(search_options()),
                "partitions": {
                    d.track: {"database": d.key, "release": d.release, "release_tag": d.release_tag, "fasta_sha256": d.fasta_sha256, "entries": d.entries}
                    for d in databases
                },
                "builder_version": manifest.get("builder_version"),
            },
            reading_parameters=reading_parameters(databases, rules, relations),
            command=tuple(
                refdb.blastp_command("diamond", Path("<phibase>/<database>.dmnd"), Path("<query>.faa"), Path("<chunk>/diamond_<database>.tsv"), Path("<tmpdir>"), context.cpus, search_options())
            ),
            tool_runs=self._tool_runs(version, search, tracks, host, {}, context.cpus),
        )

    def _tool_runs(
        self, version: str, search: PhibaseSearch, tracks: Sequence[str], host: str, seconds: Mapping[str, float], cpus: int
    ) -> tuple[ToolRunDescription, ...]:
        """One tool run per partition: the ones searched, and the one a declared host leaves out, ``not_requested`` with the reason (a visible, explainable absence)."""
        databases = {d.track: d for d in search.databases(HOST_TRACKS)}
        runs = []
        for track in HOST_TRACKS:
            database = databases[track]
            record = (AnnotationDatabase(name=database.key, version=database.release_tag, sha256=database.fasta_sha256, version_source="pinned"),)
            reason = None if track in tracks else not_searched_reason(host, track)
            runs.append(
                ToolRunDescription(
                    tool=tool_name(track),
                    tool_version=version,
                    version_source="live",
                    databases=record,
                    command=tuple(display_command(database.dmnd.name, cpus)) if reason is None else (),
                    not_run_reason=reason,
                    wall_time_s=round(seconds[track], 3) if track in seconds and reason is None else None,
                )
            )
        return tuple(runs)

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            search, version, tracks, rules, relations = self._search, self._version, self._tracks, self._rules, self._relations
        assert search is not None and rules is not None, "annotate() before describe()"
        if not proteins:
            return {}
        rows, hits, _commands, seconds = search_rows(
            search, [(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, version, tracks, rules, relations
        )
        with self._lock:
            for track, taken in seconds.items():
                self._seconds[track] = self._seconds.get(track, 0.0) + taken
            self._searched += len(proteins)
            for track, count in hits.items():
                self._hits[track] = self._hits.get(track, 0) + count
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own DIAMOND tables (``raw_dir``: ``diamond_<database>.tsv`` of every partition searched,
        read and left as they are), by the same reading as :meth:`annotate`: the runner calls it when only :func:`reading_parameters` changed, so DIAMOND does
        not run. A table that is not there is an error, and the chunk stays as it was."""
        with self._lock:
            search, version, tracks, rules, relations = self._search, self._version, self._tracks, self._rules, self._relations
        assert search is not None and rules is not None, "reread() before describe()"
        wanted = {p.seq_key for p in proteins}
        databases = search.databases(tracks)
        hits: dict[str, list[dict[str, Any]]] = {}
        for database in databases:
            table = raw_dir / f"diamond_{database.key}.tsv"
            if not table.is_file():
                raise FileNotFoundError(f"{table.name} is not in {raw_dir}")
            hits[database.track] = [hit for hit in refdb.parse_hits(table.read_text(encoding="utf-8")) if str(hit["qseqid"]) in wanted]
        references = search.references({str(hit["sseqid"]) for found in hits.values() for hit in found})
        rows = phi_rows(hits, references, databases, version, rules, relations)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            search, version, host, tracks, rules, relations = self._search, self._version, self._host, self._tracks, self._rules, self._relations
            seconds, searched, hits = dict(self._seconds), self._searched, dict(self._hits)
            taxonomy, self._taxonomy = self._taxonomy, None
        assert search is not None and rules is not None, "finish() before describe()"
        summary = summarize(rows, context.proteins, search.databases(tracks), host, tracks, rules)
        if relations is not None:
            summary["taxon_relation"] = relations.record()
        summary["diamond"] = {
            "version": version,
            "options": list(search_options()),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "hits_now": hits,
            "wall_time_s": round(sum(seconds.values()), 3),
        }
        if taxonomy is not None:
            taxonomy.close()
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} phi_hit row(s) on {summary['genes_with_hit']} gene(s) ({summary['genes_with_positive_claim']} with a "
            f"virulence phenotype, {summary['genes_with_tested_negative']} with a tested negative, {summary['genes_with_positive_and_negative']} with both); level hints "
            f"{summary['level_hints']}"
        )
        return replace(description, summary=summary, tool_runs=self._tool_runs(version, search, tracks, host, seconds, self._cpus))


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    databases: Sequence[PartitionDatabase],
    host_context: str,
    tracks: Sequence[str],
    rules: PhibaseRules,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.phibase``: the host context and the partitions searched (and not, with the reason), per partition the rows and the genes with a hit,
    the rows and genes by phenotype class, the genes with a virulence phenotype, with a tested negative and with both (reconciliation, T686, weighs them: this counts), the
    level hints and the floors."""
    per_db: dict[str, dict[str, Any]] = {
        d.track: {"database": d.key, "release": d.release, "release_tag": d.release_tag, "entries": d.entries, "gene_rows": 0, "genes": set()} for d in databases
    }
    by_class: dict[str, dict[str, Any]] = {}
    levels: Counter[str] = Counter()
    genes: set[str] = set()
    positive: set[str] = set()
    negative: set[str] = set()
    same_genus: set[str] = set()
    e2: set[str] = set()
    no_claim_rows = 0
    gene_rows = 0
    for key, protein_rows in rows.items():
        tags = proteins[key].locus_tags if key in proteins else ()
        for row in protein_rows:
            q = row.get("qualifiers") or {}
            entry = per_db[q["track"]]
            entry["gene_rows"] += len(tags)
            entry["genes"].update(tags)
            gene_rows += len(tags)
            genes.update(tags)
            levels[row["level_hint"]] += len(tags)
            code = by_class.setdefault(q["phenotype_class"], {"gene_rows": 0, "genes": set()})
            code["gene_rows"] += len(tags)
            code["genes"].update(tags)
            if q["polarity"] == POSITIVE:
                positive.update(tags)
            elif q["polarity"] == NEGATIVE:
                negative.update(tags)
            else:
                no_claim_rows += len(tags)
            if q["same_genus"] is True:
                same_genus.update(tags)
            if row["level_hint"] == "E2":
                e2.update(tags)
    return {
        "host_context": host_context,
        "partitions_searched": list(tracks),
        "partitions_not_searched": {t: not_searched_reason(host_context, t) for t in HOST_TRACKS if t not in tracks},
        "databases": {
            track: {**{k: v for k, v in entry.items() if k != "genes"}, "genes_with_hit": len(entry["genes"])} for track, entry in per_db.items()
        },
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_hit": len(genes),
        "genes_with_positive_claim": len(positive),
        "genes_with_tested_negative": len(negative),
        "genes_with_positive_and_negative": len(positive & negative),
        "genes_with_same_genus_claim": len(same_genus),
        "genes_with_e2": len(e2),
        "rows_without_virulence_phenotype": no_claim_rows,
        "by_phenotype_class": {code: {"gene_rows": v["gene_rows"], "genes": len(v["genes"])} for code, v in sorted(by_class.items())},
        "level_hints": dict(sorted(levels.items())),
        "thresholds": rules.record(),
        "e1": "not claimed at first release (decision 79)",
        "rows": {"gene_rows": gene_rows, "genes": len(genes)},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite phibase`)

#: The table `funsuite phibase` writes: one line per claim of each hit, the query first.
STANDALONE_TABLE = "phibase.tsv"
STANDALONE_RECORD = "phibase.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "partition",
    "release",
    "accession",
    "rank",
    "identity",
    "q_coverage",
    "t_coverage",
    "evalue",
    "bitscore",
    "q_start",
    "q_end",
    "level_hint",
    "polarity",
    "phenotype",
    "phenotype_class",
    "tested_negative",
    "virulence_phenotype",
    "same_genus",
    "same_genus_basis",
    "taxon_relation",
    "phi_base_id",
    "pathogen_species",
    "pathogen_taxid",
    "pathogen_group",
    "host_species",
    "host_kingdom",
    "host_class",
    "pubmed",
    "host_dual",
    "n_interactions",
    "gene_names",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_phibase(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    host_context: str = DEFAULT_HOST_CONTEXT,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    sample_taxon: Mapping[str, Any] | None = None,
    search: PhibaseSearch | None = None,
    taxonomy: Taxonomy | None = None,
) -> dict[str, Any]:
    """``funsuite phibase``: search ``proteins`` against the partitions ``host_context`` allows and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and
    DIAMOND's tables (``raw/``) in ``out_dir``. The rows and level hints are the annotator's. ``identities`` maps a query (a sequence key) to its locus tags and BGC ids,
    for a sample's BGC proteins. ``sample_taxon`` (``tax_id``, ``organism``, ``strain``) is the genome's taxon for the genus verdict: ``None`` gives no verdict
    (``same_genus`` null, so no E2). Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    host = host_context_of({"host_context": host_context})
    tracks = tracks_for(host)
    search = search or PhibaseSearch()
    version = search.version(limit)
    rules = PhibaseRules.from_defaults()
    relations = None
    opened = None
    if sample_taxon is not None:
        opened = taxonomy or Taxonomy.open_installed()
        relations = taxrel.RelationContext.build(opened, sample_taxon)
    try:
        started = time.monotonic()
        rows, hits, commands, _seconds = search_rows(search, list(proteins), raw, threads, limit, version, tracks, rules, relations)
        seconds = round(time.monotonic() - started, 3)
    finally:
        if opened is not None and taxonomy is None:
            opened.close()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(STANDALONE_COLUMNS)
    levels: Counter[str] = Counter()
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        for row in rows.get(query, []):
            q = row["qualifiers"]
            levels[row["level_hint"]] += 1
            values = {
                **{name: q.get(name) for name in STANDALONE_COLUMNS},
                "query": query,
                "locus_tags": list(tags),
                "bgc_ids": list(bgcs),
                "release": row["db_version"],
                "identity": row["identity"],
                "q_coverage": row["q_coverage"],
                "t_coverage": row["t_coverage"],
                "evalue": row["evalue"],
                "bitscore": row["score"],
                "q_start": row["q_start"],
                "q_end": row["q_end"],
                "level_hint": row["level_hint"],
            }
            writer.writerow([_cell(values[name]) for name in STANDALONE_COLUMNS])
    (out_dir / STANDALONE_TABLE).write_text(buffer.getvalue(), encoding="utf-8")
    databases = search.databases(tracks)
    record = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "host_context": host,
        "partitions_searched": list(tracks),
        "partitions_not_searched": {t: not_searched_reason(host, t) for t in HOST_TRACKS if t not in tracks},
        "options": list(search_options()),
        "commands": commands,
        "databases": [
            {"track": d.track, "name": d.key, "release": d.release, "release_tag": d.release_tag, "entries": d.entries, "fasta_sha256": d.fasta_sha256} for d in databases
        ],
        "thresholds": rules.record(),
        "genome_taxon": relations.sample.record() if relations is not None else None,
        "queries": len(proteins),
        "queries_with_hit": sum(1 for query, _ in proteins if rows.get(query)),
        "rows": sum(len(found) for found in rows.values()),
        "hits": hits,
        "level_hints": dict(sorted(levels.items())),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
