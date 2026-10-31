"""BGC Annotate (Step 2): cytochrome P450 groups, housekeeping classes and P450-reductase fusions (T278; spec
``docs/bgc_annotate.md`` §3, §4.1, §5, §7, §8, §9 and §22, "The P450 annotator").

"PF00067 hit" says little about a P450: the annotator ``p450`` gives each P450 of the consolidated BGCs (spec §1) a
grouping, says whether it belongs to a housekeeping P450 class of fungi (CYP51, CYP61) and whether it is fused to a
P450 reductase. It writes evidence, never a role or a level (spec §3.3), names no CYP family and claims no reaction
(spec P1: reactions come only from characterized references).

* **Candidates.** A protein of the scope whose result in the InterProScan run of the BGC proteins (``interproscan_ingest``,
  decision 41, ``reads_runs`` ``interproscan``; read, never run again) holds a Pfam ``PF00067`` (p450) match or a match
  of a signature InterPro integrates in ``IPR001128`` (Cytochrome P450). A candidate with no Pfam match (PRINTS' fingerprint
  ``PR00385`` alone) says so: its rows carry ``candidate_by`` and ``candidate_basis`` (``PRINTS fingerprint only, no PF00067
  match``) and the summary lists it (``candidates.without_pf00067``, T488).
* ``cyp_clade`` (method ``panther``): each PANTHER match of a candidate, as InterProScan wrote it: its family
  (``PTHR46206``) and, **only when InterProScan's TreeGrafter step assigned one**, its subfamily (``PTHR46206:SF10``,
  InterProScan's ``model-ac``), the feature id being the subfamily when there is one, else the family. A subfamily is
  never inferred from a family. InterProScan 6.0.3.0's own TreeGrafter script assigns none (card T326); since card T343
  ``funsuite setup`` puts upstream's fixed script in its place, so TreeGrafter assigns subfamilies, and the same code
  writes them, with no change (card T344: all six P450s of Af293 chromosome 6 get one). A match TreeGrafter did not place, or placed at a node with no
  subfamily, is a row at the family rank that says why, from the run's own record (``results.panther``: ``status``,
  ``statement``, ``known_cause``). Level hint E3, ``upstream:InterProScan@<version>``.
* ``cyp_project_group``: the P450 candidates of the sample grouped with MMseqs2 (``funsuite-mmseqs2``,
  :mod:`funsuite_bgc_np.mmseqs2`) at 40 % and 55 % identity with 80 % coverage of both sequences
  (``TOOL_DEFAULTS["bgc_annotate"]``), one row per level. The ids are kept **stable** by a persisted representative
  table (``bgc_annotate/cache/p450/project_groups.json``): a protein the table already holds keeps its group; a new one
  joins the group of the representative it matches best (``mmseqs easy-search`` at the level's identity and coverage),
  else the new proteins are clustered among themselves (``mmseqs easy-cluster``) and each cluster opens a group numbered
  after the last one. A group is a grouping of this sample's P450s (one genome per sample, spec §1.3), never a family, a
  clade of CYP nomenclature or a function: level hint E5 (it informs no role), ``funsuite-heuristic:p450-project-group``.
* ``cyp_housekeeping``: the housekeeping classes of ``resources/p450/housekeeping.yaml`` (CYP51, sterol
  14alpha-demethylase; CYP61, sterol 22-desaturase; both of ergosterol biosynthesis), from the rows of this step run's
  ``eggnog_mapper`` (a ``kegg_ko`` row with the class's KEGG ortholog, looked up by name in KEGG) and
  ``reference_homology`` (a ``ref_hit`` to one of the class's characterized Swiss-Prot references at the P450 identity
  of spec P1, both coverages at the E1 coverage, the reference experimental: since T468 that is the E1 level flag of the row, any
  experimental evidence of the reference's function, as before T445; the reference is on a curated list, so the class is the list's). The status is ``housekeeping`` unless a
  reference whose role is ``bgc_self_resistance`` passes too (a CYP51 copy that a cluster carries as its product's
  resistance target: restricticin, lanomycin; PubMed 33857369, 39105744): ``bgc_self_resistance`` when it is closer
  than every primary enzyme, ``undetermined`` at the same identity (:func:`class_status`). And the other side of the
  split: a ``secondary_metabolism`` row when a ``ref_hit`` at the same identity and coverages is a protein of a
  characterized secondary-metabolite cluster (MIBiG, MITE, FunBGCs), named by its entry; a gene with both keeps both,
  each naming the other. Level hint E3, ``funsuite-heuristic:p450-housekeeping-class``.
* ``cyp_fusion``: a candidate whose Pfam matches hold ``PF00067`` with a P450-reductase partner domain (``PF00258``
  Flavodoxin_1, ``PF00667`` FAD_binding_1 or ``PF00175`` NAD_binding_1), the self-sufficient P450 of P450 BM3 (Narhi and
  Fulco 1986, PubMed 3086309) and of the fungal P450foxy (Nakayama et al. 1996, PubMed 8830036). Level hint E3,
  ``funsuite-heuristic:p450-reductase-fusion``.

The rows of the other annotators are read only when they ran in the same step run (``reads_rows``; the runner hands
them over): without ``eggnog_mapper`` or ``reference_homology`` that route of the housekeeping check is not taken, and
the summary says so. The candidate table (``tables/p450.candidates.tsv``) adds, from ``catalytic_integrity`` and
``localization`` when they ran, the integrity label of each PF00067 domain (T277's heme-thiolate rule) and the
transmembrane helices DeepTMHMM2 predicts (T275).
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from .. import mmseqs2 as mm
from ..annotation_contract import NoUsableTranslation, evidence_id_for, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..interproscan import PANTHER_SUBFAMILY, RUN_JSON, RunJsonError, RunJsonStream
from ..step_reports import BGC_ANNOTATE_CACHE_DIR
from .runner import working_base
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)
from .interproscan_ingest import (
    INTERPROSCAN_RUN,
    InterProScanRunUnusable,
    _clean,
    _float,
    _int,
    _jsonable,
    _record_path,
    _tree_path,
    missing_proteins_error,
    readable_run,
)

#: The annotator's id (spec §8) and the tool of its rules.
ANNOTATOR = "p450"
TOOL = "funsuite"
INTERPROSCAN_TOOL = "InterProScan"
#: The version of this module's reading, rules and rows: in the cache key, so a change annotates every protein again.
#: (2: a candidate with no Pfam PF00067 match carries ``candidate_by`` and ``candidate_basis`` on its rows, T488.)
P450_VERSION = "2"

CYP_CLADE = "cyp_clade"
CYP_PROJECT_GROUP = "cyp_project_group"
CYP_HOUSEKEEPING = "cyp_housekeeping"
CYP_FUSION = "cyp_fusion"
FEATURE_TYPES = (CYP_CLADE, CYP_PROJECT_GROUP, CYP_HOUSEKEEPING, CYP_FUSION)

HOUSEKEEPING_METHOD = heuristic_method("p450-housekeeping-class")
FUSION_METHOD = heuristic_method("p450-reductase-fusion")
GROUP_METHOD = heuristic_method("p450-project-group")
#: The card's level hint of the clade, housekeeping and fusion rows (spec §5: a family from a sequence model, E3); a
#: project group informs no role (spec §5: E5).
LEVEL = "E3"
GROUP_LEVEL = "E5"

#: A P450 candidate: a Pfam p450 match, or a match of a signature InterPro integrates in the Cytochrome P450 entry.
P450_PFAM = "PF00067"
P450_INTERPRO = "IPR001128"
#: A candidate with no Pfam p450 match (T488, comparison row B18): the entry integrates PRINTS' fingerprint PR00385 too, and a
#: protein only that fingerprint matches is a candidate the Pfam model does not support. The R. edulis InterProScan 6.0.3.0 run
#: has none (59 proteins with IPR001128, 59 with PF00067, 44 with PR00385, 0 PRINTS-only), so the rule is unchanged: the
#: rows and the summary say it.
PRINTS_LIBRARY = "PRINTS"
PRINTS_ONLY_BASIS = "PRINTS fingerprint only, no PF00067 match"


def candidate_basis(candidate_by: Sequence[str]) -> str | None:
    """Why a candidate is one when its Pfam p450 match does not say so (``None``: it has the match). ``candidate_by`` holds
    ``<library>:<accession>`` for each signature InterProScan matched (``Pfam:PF00067``, ``PRINTS:PR00385``)."""
    if f"Pfam:{P450_PFAM}" in candidate_by:
        return None
    if candidate_by and all(signature.split(":", 1)[0] == PRINTS_LIBRARY for signature in candidate_by):
        return PRINTS_ONLY_BASIS
    return f"{', '.join(candidate_by) or 'no signature'} only, no {P450_PFAM} match"
#: The P450-reductase partner domains of a self-sufficient P450 (the card), with their Pfam 38.2 identifiers
#: (``pfam_a.dat`` of the InterProScan 6.0.3.0 install, read 2026-10-21).
REDUCTASE_PARTNERS: dict[str, str] = {"PF00258": "Flavodoxin_1", "PF00667": "FAD_binding_1", "PF00175": "NAD_binding_1"}
FUSION_CITATIONS: tuple[dict[str, str], ...] = (
    {
        "pubmed": "3086309",
        "citation": "Narhi LO, Fulco AJ. Characterization of a catalytically self-sufficient 119,000-dalton cytochrome "
        "P-450 monooxygenase induced by barbiturates in Bacillus megaterium. J Biol Chem 1986;261:7160-9",
    },
    {
        "pubmed": "8830036",
        "citation": "Nakayama N, Takemae A, Shoun H. Cytochrome P450foxy, a catalytically self-sufficient fatty acid "
        "hydroxylase of the fungus Fusarium oxysporum. J Biochem 1996;119:435-40",
    },
)
FUSION_RULE = (
    "a P450 candidate whose InterProScan Pfam matches hold PF00067 (p450) and at least one P450-reductase partner domain: "
    "PF00258 (Flavodoxin_1), PF00667 (FAD_binding_1) or PF00175 (NAD_binding_1)"
)

HOUSEKEEPING_FILE = "housekeeping.yaml"
HOUSEKEEPING_DB = "p450_housekeeping"
GROUPS_DB = "p450_project_groups"
#: The persisted representative table, in the annotator's cache directory (``bgc_annotate/cache/p450/``).
GROUPS_FILE = "project_groups.json"
GROUPS_FORMAT = 1
#: A chunk's record of its P450s' groups, in its raw directory (``raw/p450/<chunk>/``).
ASSIGNMENTS_FILE = "assignments.tsv"
#: The databases ``reference_homology`` searches whose proteins belong to characterized secondary-metabolite clusters.
SM_DATABASES: tuple[str, ...] = ("mibig", "mite", "funbgcs")
SWISSPROT_DATABASE = "swissprot_fungi"
BENCHMARK_SUFFIX = "_benchmark"

HOUSEKEEPING = "housekeeping"
SELF_RESISTANCE = "bgc_self_resistance"
SECONDARY_METABOLISM = "secondary_metabolism"
UNDETERMINED = "undetermined"

#: The annotators whose rows of the same step run this one reads (``reads_rows``) and what each gives.
ROW_SOURCES: dict[str, str] = {
    "reference_homology": "characterized references (ref_hit): the housekeeping references and the secondary-metabolite clusters",
    "eggnog_mapper": "KEGG orthologs (kegg_ko): the housekeeping classes",
    "localization": "DeepTMHMM2's transmembrane helices (tm_topology), for the candidate table",
    "catalytic_integrity": "the integrity labels of the PF00067 domains (integrity_status), for the candidate table",
}

#: The annotators whose rows the rows of this one rest on (the housekeeping routes): only these are in the cache key and
#: in a row's ``sources_read``; the other two feed the candidate table alone.
ROW_SOURCES_FOR_ROWS: tuple[str, ...] = ("reference_homology", "eggnog_mapper")

GROUP_ID_RULE = (
    "a protein the representative table holds keeps its group; a new protein joins the group of the representative it "
    "matches best (mmseqs easy-search at the level's identity and coverage; highest bit score, then identity, then the "
    "lowest group); the others are clustered among themselves (mmseqs easy-cluster) and each cluster opens a group "
    "numbered after the last one, in the order of its representative's sequence key"
)
CANDIDATE_TABLE = f"{ANNOTATOR}.candidates.tsv"
CANDIDATE_COLUMNS: tuple[str, ...] = (
    "locus_tag",
    "bgc_ids",
    "length",
    "candidate_by",
    "p450_domains",
    "panther_family",
    "panther_subfamily",
    "panther_subfamily_status",
    "project_group_40",
    "project_group_55",
    "housekeeping",
    "secondary_metabolism",
    "characterized_reference",
    "fusion",
    "integrity",
    "tm_helices",
    "first_tm_helix",
)

#: What the candidate table's ``tm_helices`` says of a protein DeepTMHMM2 gave no full-length topology (T501): never ``0``.
TM_NOT_ASSESSED = "not assessed (no full-length DeepTMHMM2 topology)"


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def thresholds() -> dict[str, Any]:
    """The P450 identity and coverage of spec P1 and the identities and coverage of the project groups
    (``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282)."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    return {
        "reference_min_identity": float(section["p450_reference_min_identity"]),
        "reference_min_coverage": float(section["p450_reference_min_coverage"]),
        "project_group_identities": [float(value) for value in section["p450_project_group_identities"]],
        "project_group_min_coverage": float(section["p450_project_group_min_coverage"]),
    }


def level_key(identity: float) -> str:
    """A level's name in the table and in the feature id: the identity in percent (``0.4`` -> ``40``)."""
    return f"{round(identity * 100):d}"


# --------------------------------------------------------------------------------------------------------------------
# The housekeeping classes


@dataclass(frozen=True)
class HousekeepingClass:
    name: str
    enzyme: str
    pathway: str
    ec: str
    kegg_ortholog: str
    kegg_definition: str
    references: Mapping[str, Mapping[str, Any]]  # accession -> entry (its role, versions, organism)


@cache
def _housekeeping_text() -> str:
    return resources.files("funsuite_bgc_np.resources").joinpath("p450").joinpath(HOUSEKEEPING_FILE).read_text(encoding="utf-8")


def housekeeping_sha256() -> str:
    return hashlib.sha256(_housekeeping_text().encode("utf-8")).hexdigest()


@cache
def housekeeping_classes() -> dict[str, HousekeepingClass]:
    """``resources/p450/housekeeping.yaml`` (written by its ``build_housekeeping.py``), by class name."""
    import yaml

    data = yaml.safe_load(_housekeeping_text())
    classes: dict[str, HousekeepingClass] = {}
    for name, entry in (data.get("classes") or {}).items():
        ortholog = entry["kegg_ortholog"]
        classes[name] = HousekeepingClass(
            name=name,
            enzyme=str(entry["name"]),
            pathway=str(entry["pathway"]),
            ec=str(entry["ec"]),
            kegg_ortholog=str(ortholog["id"]),
            kegg_definition=str(ortholog["definition"]),
            references={str(ref["accession"]): dict(ref) for ref in entry.get("references") or []},
        )
    return classes


def housekeeping_release() -> dict[str, str]:
    import yaml

    data = yaml.safe_load(_housekeeping_text())
    return {"version": str(data.get("version")), "read_on": str(data.get("read_on")), "uniprot_release": str(data.get("uniprot_release"))}


# --------------------------------------------------------------------------------------------------------------------
# The InterProScan run


@dataclass
class _Domain:
    accession: str
    name: str
    start: int
    end: int
    evalue: float | None
    score: float | None

    def as_json(self) -> dict[str, Any]:
        return {"accession": self.accession, "name": self.name, "start": self.start, "end": self.end, "evalue": self.evalue, "score": self.score}


@dataclass
class _Candidate:
    length: int
    candidate_by: list[str] = field(default_factory=list)
    pfam: list[_Domain] = field(default_factory=list)
    panther: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _RunReading:
    candidates: dict[str, _Candidate]
    keys_found: set[str]
    version: str
    interpro_version: str
    pfam_release: str | None
    panther_release: str | None
    panther_status: Mapping[str, Any]
    json_sha256: str
    json_bytes: int
    results: int


def _library(match: Mapping[str, Any]) -> tuple[str, str]:
    signature = match.get("signature") or {}
    release = signature.get("signatureLibraryRelease") or {}
    return str(release.get("library") or match.get("source") or ""), str(release.get("version") or "")


def read_run(run_dir: Path, record: Mapping[str, Any], scope: Mapping[str, ProteinInput]) -> _RunReading:
    """Stream the run's JSON once: for every protein of the scope that is a P450 candidate, what made it one, its Pfam
    p450 and reductase-partner locations and its PANTHER matches; the run's PANTHER subfamily status from its record."""
    json_file = run_dir / RUN_JSON
    stream = RunJsonStream(json_file)
    candidates: dict[str, _Candidate] = {}
    found: set[str] = set()
    pfam_releases: set[str] = set()
    panther_releases: set[str] = set()
    wanted = {P450_PFAM, *REDUCTASE_PARTNERS}
    try:
        for result in stream:
            sequence = str(result.get("sequence") or "")
            try:
                key = sequence_key(sequence)
            except NoUsableTranslation:
                continue
            if key not in scope:
                continue
            found.add(key)
            by: set[str] = set()
            pfam: list[_Domain] = []
            panther: list[dict[str, Any]] = []
            for match in result.get("matches") or []:
                library, version = _library(match)
                signature = match.get("signature") or {}
                accession = _clean(signature.get("accession"))
                entry = (signature.get("entry") or {}).get("accession")
                if library.casefold() == "pfam":
                    pfam_releases.add(version)
                    if accession == P450_PFAM:
                        by.add(f"Pfam:{P450_PFAM}")
                    if accession in wanted:
                        for location in match.get("locations") or []:
                            start, end = _int(location.get("start")), _int(location.get("end"))
                            if start is None or end is None:
                                continue
                            pfam.append(
                                _Domain(
                                    accession,
                                    _clean(signature.get("name") or REDUCTASE_PARTNERS.get(accession) or "p450"),
                                    start,
                                    end,
                                    _float(location.get("evalue")),
                                    _float(location.get("score")),
                                )
                            )
                if entry == P450_INTERPRO:
                    by.add(f"{library}:{accession}")
                if library.upper() == "PANTHER":
                    panther_releases.add(version)
                    panther.append(match)
            if by:
                candidates[key] = _Candidate(
                    length=len(sequence.rstrip("*")),
                    candidate_by=sorted(by),
                    pfam=sorted(pfam, key=lambda d: (d.start, d.end, d.accession)),
                    panther=panther,
                )
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    recorded = record.get("tool_version") or {}
    version = stream.header.get("interproscan-version") or str(recorded.get("interproscan") or "")
    interpro = stream.header.get("interpro-version") or str(recorded.get("interpro") or "")
    return _RunReading(
        candidates=candidates,
        keys_found=found,
        version=version,
        interpro_version=interpro,
        pfam_release=",".join(sorted(r for r in pfam_releases if r)) or None,
        panther_release=",".join(sorted(r for r in panther_releases if r)) or None,
        panther_status=dict((record.get("results") or {}).get("panther") or {}),
        json_sha256=stream.sha256 or "",
        json_bytes=stream.bytes,
        results=stream.results,
    )


# --------------------------------------------------------------------------------------------------------------------
# Rows


def _row(feature_type: str, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "tool": TOOL,
        "tool_version": FUNSUITE_VERSION,
        "method": None,
        "db_name": None,
        "db_version": None,
        "feature_type": feature_type,
        "feature_id": "",
        "feature_label": None,
        "q_start": None,
        "q_end": None,
        "score": None,
        "score_kind": None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(feature_type),
        "level_hint": LEVEL,
        "qualifiers": {},
    }
    row.update(fields)
    row["qualifiers"] = _jsonable(row["qualifiers"])
    return row


def clade_rows(candidate: _Candidate, reading: _RunReading) -> list[dict[str, Any]]:
    """The ``cyp_clade`` rows of a candidate: one per PANTHER match, at the subfamily InterProScan assigned, else at the
    family, with the run's own word on why there is no subfamily."""
    rows = []
    status = reading.panther_status
    for match in candidate.panther:
        signature = match.get("signature") or {}
        family = _clean(signature.get("accession"))
        model = _clean(match.get("model-ac"))
        subfamily = model if PANTHER_SUBFAMILY.fullmatch(model) and model.split(":", 1)[0] == family else None
        _, release = _library(match)
        spans = [
            (int(location["start"]), int(location["end"]))
            for location in match.get("locations") or []
            if _int(location.get("start")) is not None and _int(location.get("end")) is not None
        ]
        qualifiers: dict[str, Any] = {
            "grouping": "panther",
            "rank": "subfamily" if subfamily else "family",
            "family": family,
            "family_name": _clean(signature.get("description") or signature.get("name")) or None,
            "subfamily": subfamily,
            "panther_name": _clean(match.get("name")) or None,
            "graft_point": match.get("graftPoint"),
            "ancestral_node": match.get("ancestralNode"),
            "protein_class": match.get("proteinClass"),
            "locations": [list(span) for span in spans],
            "panther_release": release or None,
            "candidate_by": candidate.candidate_by,
            "not_a_cyp_name": "a PANTHER family or subfamily is a grouping; it is not a CYP family of the nomenclature and implies no reaction (spec P1)",
        }
        if not subfamily:
            # This match's own account (the run's counts are the summary's, so a row depends on its protein alone):
            # TreeGrafter did not place it, or placed it at a node PANTHER annotates with no subfamily.
            placed = bool(match.get("ancestralNode"))
            qualifiers["subfamily_reason"] = (
                "InterProScan's TreeGrafter placed this match at a node with no subfamily"
                if placed
                else "InterProScan's TreeGrafter did not place this match: the run gives its family only"
            )
            qualifiers["subfamily_known_cause"] = status.get("known_cause")
        rows.append(
            _row(
                CYP_CLADE,
                tool=INTERPROSCAN_TOOL,
                tool_version=reading.version,
                method=upstream_method(INTERPROSCAN_TOOL, reading.version),
                db_name="PANTHER",
                db_version=release or None,
                feature_id=subfamily or family,
                feature_label=f"PANTHER {'subfamily' if subfamily else 'family'} {subfamily or family}"
                + (f" ({_clean(match.get('name'))})" if match.get("name") else ""),
                q_start=min(s for s, _ in spans) if spans else None,
                q_end=max(e for _, e in spans) if spans else None,
                score=_float(match.get("score")),
                score_kind="bitscore" if _float(match.get("score")) is not None else None,
                evalue=_float(match.get("evalue")),
                qualifiers=qualifiers,
            )
        )
    return sorted(rows, key=lambda r: (r["feature_id"], r["q_start"] or 0))


def fusion_rows(candidate: _Candidate) -> list[dict[str, Any]]:
    """The ``cyp_fusion`` row of a candidate whose Pfam matches hold PF00067 and a P450-reductase partner domain."""
    p450 = [d for d in candidate.pfam if d.accession == P450_PFAM]
    partners = [d for d in candidate.pfam if d.accession in REDUCTASE_PARTNERS]
    if not p450 or not partners:
        return []
    domains = sorted(p450 + partners, key=lambda d: (d.start, d.end, d.accession))
    found = sorted({d.accession for d in partners})
    first_partner = min(d.start for d in partners)
    order = "p450_first" if min(d.start for d in p450) < first_partner else "reductase_first"
    return [
        _row(
            CYP_FUSION,
            method=FUSION_METHOD,
            feature_id="-".join(d.accession for d in domains),
            feature_label="P450-reductase fusion: " + ", ".join(f"{d.accession} {REDUCTASE_PARTNERS.get(d.accession, 'p450')}" for d in domains),
            q_start=min(d.start for d in domains),
            q_end=max(d.end for d in domains),
            qualifiers={
                "rule": FUSION_RULE,
                "domains": [d.as_json() for d in domains],
                "partners_found": found,
                "partners_missing": sorted(set(REDUCTASE_PARTNERS) - set(found)),
                "complete_reductase_module": set(found) == set(REDUCTASE_PARTNERS),
                "order": order,
                "source": "the Pfam matches of the InterProScan run (upstream:InterProScan, read)",
                "citations": list(FUSION_CITATIONS),
            },
        )
    ]


def _plain_database(db_name: str | None) -> str:
    name = str(db_name or "")
    return name[: -len(BENCHMARK_SUFFIX)] if name.endswith(BENCHMARK_SUFFIX) else name


def _subject_evidence_id(annotator: str, seq_key: str, row: Mapping[str, Any]) -> str:
    return evidence_id_for(
        annotator=annotator,
        subject=seq_key,
        feature_type=str(row.get("feature_type")),
        feature_id=str(row.get("feature_id")),
        q_start=row.get("q_start"),
        q_end=row.get("q_end"),
        tool_version=str(row.get("tool_version")),
        db_version=row.get("db_version"),
    )


def housekeeping_facts(
    seq_key: str, rows_read: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]], limits: Mapping[str, Any]
) -> dict[str, Any]:
    """What the rows of ``eggnog_mapper`` and ``reference_homology`` say of one candidate's housekeeping class and its
    secondary-metabolite clusters: ``{"classes": {class: [support ...]}, "secondary_metabolism": [support ...]}``. A
    support names the row it rests on (annotator, feature, evidence id) and, for a reference, its identity, coverages,
    database and role. Nothing else of the rows is read."""
    classes = housekeeping_classes()
    by_ortholog = {cls.kegg_ortholog: name for name, cls in classes.items()}
    by_reference = {acc: name for name, cls in classes.items() for acc in cls.references}
    found: dict[str, list[dict[str, Any]]] = {}
    sm: list[dict[str, Any]] = []
    for row in rows_read.get("eggnog_mapper", {}).get(seq_key, ()) or ():
        if row.get("feature_type") == "kegg_ko" and str(row.get("feature_id")) in by_ortholog:
            name = by_ortholog[str(row["feature_id"])]
            found.setdefault(name, []).append(
                {
                    "annotator": "eggnog_mapper",
                    "feature_type": "kegg_ko",
                    "feature_id": row["feature_id"],
                    "evidence_id": _subject_evidence_id("eggnog_mapper", seq_key, row),
                    "kegg_definition": classes[name].kegg_definition,
                    "method": row.get("method"),
                }
            )
    min_identity = float(limits["reference_min_identity"])
    min_coverage = float(limits["reference_min_coverage"])
    for row in rows_read.get("reference_homology", {}).get(seq_key, ()) or ():
        if row.get("feature_type") != "ref_hit":
            continue
        identity, q_cov, t_cov = row.get("identity"), row.get("q_coverage"), row.get("t_coverage")
        if identity is None or q_cov is None or t_cov is None:
            continue
        if float(identity) < min_identity or float(q_cov) < min_coverage or float(t_cov) < min_coverage:
            continue
        qualifiers = row.get("qualifiers") or {}
        database = _plain_database(row.get("db_name"))
        support = {
            "annotator": "reference_homology",
            "feature_type": "ref_hit",
            "feature_id": row.get("feature_id"),
            "evidence_id": _subject_evidence_id("reference_homology", seq_key, row),
            "database": database,
            "reference": qualifiers.get("reference_id") or qualifiers.get("accession"),
            "name": qualifiers.get("name"),
            "organism": qualifiers.get("organism"),
            "identity": identity,
            "q_coverage": q_cov,
            "t_coverage": t_cov,
            "experimental": bool(qualifiers.get("experimental")),
        }
        accession = str(qualifiers.get("accession") or "")
        if database == SWISSPROT_DATABASE and accession in by_reference and qualifiers.get("experimental"):
            name = by_reference[accession]
            entry = classes[name].references[accession]
            found.setdefault(name, []).append(
                {**support, "accession": accession, "role": entry.get("role"), "pubmed": list(entry.get("pubmed") or [])}
            )
        elif database in SM_DATABASES:
            details = qualifiers.get("source_details") or {}
            sm.append(
                {
                    **support,
                    "mibig_accession": qualifiers.get("mibig_accession"),
                    "mite_accession": qualifiers.get("mite_accession"),
                    "funbgcs_entry": details.get("funbgcs_entry"),
                    "compounds": details.get("compounds") or ([details["metabolite"]] if details.get("metabolite") else []),
                }
            )
    order = lambda s: (str(s.get("annotator")), str(s.get("feature_id")))  # noqa: E731
    return {
        "classes": {name: sorted(items, key=order) for name, items in sorted(found.items())},
        "secondary_metabolism": sorted(sm, key=order),
    }


def _best(supports: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    return max(supports, key=lambda s: (float(s["identity"]), float(s.get("q_coverage") or 0), str(s["reference"])), default=None)


def class_status(references: Sequence[Mapping[str, Any]]) -> tuple[str, Mapping[str, Any] | None, Mapping[str, Any] | None]:
    """A housekeeping class's status from its reference supports: ``(status, best ergosterol reference, best
    self-resistance reference)``. ``housekeeping`` when no self-resistance reference passes (the KEGG ortholog alone
    included), ``bgc_self_resistance`` when only such references pass or one is closer than every primary enzyme,
    ``undetermined`` when the closest of each are at the same identity: identity does not tell them apart then (measured:
    Af293's own CYP51A, Q4WNT5, is 78.6 % identical to A. flavus cyp51C and to the restricticin cluster's Rstn2 alike)."""
    best_e = _best([s for s in references if s.get("role") == "ergosterol"])
    best_s = _best([s for s in references if s.get("role") == "bgc_self_resistance"])
    if best_s is None:
        return HOUSEKEEPING, best_e, None
    if best_e is None or float(best_s["identity"]) > float(best_e["identity"]):
        return SELF_RESISTANCE, best_e, best_s
    if float(best_e["identity"]) > float(best_s["identity"]):
        return HOUSEKEEPING, best_e, best_s
    return UNDETERMINED, best_e, best_s


def housekeeping_rows(facts: Mapping[str, Any], sources_read: Mapping[str, bool], limits: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The ``cyp_housekeeping`` rows of one candidate from :func:`housekeeping_facts`: one per housekeeping class it holds
    and one ``secondary_metabolism`` row for the characterized clusters, each naming the other when both are there (a
    conflict reconciliation decides, spec P4 and P6)."""
    classes = housekeeping_classes()
    version = housekeeping_sha256()[:16]
    rule = (
        f"a kegg_ko row (eggnog_mapper) with the class's KEGG ortholog, or a ref_hit (reference_homology) to one of the "
        f"class's experimental Swiss-Prot references at identity >= {limits['reference_min_identity']} with query and target "
        f"coverage >= {limits['reference_min_coverage']}; status housekeeping unless a cluster's self-resistance copy of "
        "the enzyme passes too: bgc_self_resistance when it is closer than every primary enzyme, undetermined at the same "
        "identity"
    )
    sm = facts["secondary_metabolism"]
    rows = []
    for name, supports in facts["classes"].items():
        cls = classes[name]
        status, best_e, best_s = class_status([s for s in supports if s["annotator"] == "reference_homology"])
        closest = best_s if status == SELF_RESISTANCE else best_e or best_s
        rows.append(
            _row(
                CYP_HOUSEKEEPING,
                method=HOUSEKEEPING_METHOD,
                db_name=HOUSEKEEPING_DB,
                db_version=version,
                feature_id=name,
                feature_label=f"{name} ({cls.enzyme}, {cls.pathway}): {status.replace('_', ' ')}",
                identity=closest["identity"] if closest else None,
                q_coverage=closest["q_coverage"] if closest else None,
                t_coverage=closest["t_coverage"] if closest else None,
                qualifiers={
                    "status": status,
                    "class": name,
                    "enzyme": cls.enzyme,
                    "ec": cls.ec,
                    "pathway": cls.pathway,
                    "kegg_ortholog": cls.kegg_ortholog,
                    "supports": supports,
                    "closest_ergosterol_reference": best_e,
                    "closest_self_resistance_reference": best_s,
                    "secondary_metabolism_too": bool(sm),
                    "sources_read": dict(sources_read),
                    "rule": rule,
                    "self_resistance_note": (
                        "a CYP51 copy inside a biosynthetic gene cluster can be the cluster's self-resistance target "
                        "(restricticin, lanomycin; PubMed 33857369, 39105744): the class is evidence for reconciliation "
                        "(spec P4, P6), never a role by itself"
                    ),
                },
            )
        )
    if sm:
        closest = _best(sm)
        assert closest is not None
        rows.append(
            _row(
                CYP_HOUSEKEEPING,
                method=HOUSEKEEPING_METHOD,
                db_name=HOUSEKEEPING_DB,
                db_version=version,
                feature_id=SECONDARY_METABOLISM,
                feature_label="a P450 of a characterized secondary-metabolite cluster: not a housekeeping class",
                identity=closest["identity"],
                q_coverage=closest["q_coverage"],
                t_coverage=closest["t_coverage"],
                qualifiers={
                    "status": SECONDARY_METABOLISM,
                    "supports": sm,
                    "closest_reference": closest,
                    "clusters": sorted(
                        {str(s.get("mibig_accession") or s.get("funbgcs_entry") or s.get("mite_accession")) for s in sm}
                    ),
                    "housekeeping_classes_too": sorted(facts["classes"]),
                    "sources_read": dict(sources_read),
                    "rule": (
                        f"a ref_hit (reference_homology) to a protein of MIBiG, MITE or FunBGCs at identity >= "
                        f"{limits['reference_min_identity']} with query and target coverage >= {limits['reference_min_coverage']}"
                    ),
                },
            )
        )
    return rows


# --------------------------------------------------------------------------------------------------------------------
# The project groups and their persisted representative table


def group_definition(limits: Mapping[str, Any]) -> dict[str, Any]:
    """What a group means: the levels' identities, the coverage of both sequences and MMseqs2's options. A table made
    under another definition is started again (the ids of the old one meant something else)."""
    return {
        "identities": list(limits["project_group_identities"]),
        "min_coverage": limits["project_group_min_coverage"],
        "coverage_mode": mm.COVERAGE_MODE,
        "cluster": "mmseqs easy-cluster --min-seq-id <identity> -c <coverage> --cov-mode 0 --cluster-reassign 1",
        "search": "mmseqs easy-search --min-seq-id <identity> -c <coverage> --cov-mode 0 --alignment-mode 3",
        "id_rule": GROUP_ID_RULE,
    }


def _definition_sha256(definition: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(definition, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class ProjectGroupTable:
    """The representative table of a sample's P450 project groups (``cache/p450/project_groups.json``): per level, each
    group's representative (its sequence key, sequence and locus tags) and each protein's group with how it was
    assigned. Rows are made from it alone, so a protein's rows repeat byte for byte whatever run assigned it."""

    def __init__(self, path: Path, definition: Mapping[str, Any]) -> None:
        self.path = path
        self.definition = dict(definition)
        self.sha = _definition_sha256(self.definition)
        self.reset_reason: str | None = None
        self.levels: dict[str, dict[str, Any]] = {}
        data: Any = None
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                self.reset_reason = f"{path.name} could not be read ({exc}): started again"
        if isinstance(data, dict):
            if data.get("format") != GROUPS_FORMAT or data.get("definition_sha256") != self.sha:
                self.reset_reason = f"{path.name} was made under another definition of the groups: started again"
            else:
                self.levels = {str(k): v for k, v in (data.get("levels") or {}).items()}
        for identity in self.definition["identities"]:
            self.levels.setdefault(level_key(identity), {"identity": identity, "next": 1, "groups": {}, "members": {}})

    def assignments_tsv(self, proteins: Sequence[ProteinInput]) -> str:
        """The table's entries of ``proteins``, one line per level and protein (``assignments.tsv`` of a chunk)."""
        columns = ("level", "locus_tags", "seq_key", "group", "representative_seq_key", "assignment", "identity", "q_coverage", "t_coverage", "assigned_with")
        lines = ["\t".join(columns)]
        for level, state in sorted(self.levels.items(), key=lambda item: float(item[1]["identity"])):
            for protein in sorted(proteins, key=lambda p: p.seq_key):
                member = state["members"].get(protein.seq_key)
                if member is None:
                    continue
                values = (
                    level,
                    ";".join(protein.locus_tags),
                    protein.seq_key,
                    member["group"],
                    state["groups"][member["group"]]["representative"],
                    member["assignment"],
                    member.get("identity"),
                    member.get("q_coverage"),
                    member.get("t_coverage"),
                    f"upstream:{mm.METHOD_TOOL}@{member['assigned_with']}",
                )
                lines.append("\t".join("" if value is None else str(value) for value in values))
        return "\n".join(lines) + "\n"

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.levels, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        document = {"format": GROUPS_FORMAT, "definition": self.definition, "definition_sha256": self.sha, "levels": self.levels}
        temporary = self.path.with_name(f".{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            temporary.write_text(json.dumps(document, sort_keys=True, indent=1) + "\n", encoding="utf-8")
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def assign(
        self,
        level: str,
        proteins: Sequence[ProteinInput],
        workdir: Path,
        *,
        version: str,
        threads: int,
        limit: Any,
        commands: list[list[str]],
    ) -> int:
        """Give every protein of ``proteins`` a group at ``level``; returns how many were assigned now."""
        state = self.levels[level]
        identity = float(state["identity"])
        coverage = float(self.definition["min_coverage"])
        members, groups = state["members"], state["groups"]
        new = sorted((p for p in proteins if p.seq_key not in members), key=lambda p: p.seq_key)
        if new and groups:
            hits, command = mm.easy_search(
                [(p.seq_key, p.translation) for p in new],
                [(gid, groups[gid]["sequence"]) for gid in sorted(groups)],
                workdir,
                f"search_{level}",
                min_seq_id=identity,
                coverage=coverage,
                threads=threads,
                limit=limit,
            )
            commands.append(command)
            best: dict[str, dict[str, Any]] = {}
            for hit in hits:
                if hit["query"] not in {p.seq_key for p in new} or hit["target"] not in groups:
                    continue
                current = best.get(hit["query"])
                if current is None or (-hit["bits"], -hit["fident"], hit["target"]) < (-current["bits"], -current["fident"], current["target"]):
                    best[hit["query"]] = hit
            for key, hit in best.items():
                members[key] = {
                    "group": hit["target"],
                    "assignment": "representative_match",
                    "identity": round(float(hit["fident"]), 4),
                    "q_coverage": round(float(hit["qcov"]), 4),
                    "t_coverage": round(float(hit["tcov"]), 4),
                    "assigned_with": version,
                }
        rest = [p for p in new if p.seq_key not in members]
        if rest:
            pairs, command = mm.easy_cluster(
                [(p.seq_key, p.translation) for p in rest],
                workdir,
                f"cluster_{level}",
                min_seq_id=identity,
                coverage=coverage,
                threads=threads,
                limit=limit,
            )
            commands.append(command)
            by_key = {p.seq_key: p for p in rest}
            opened: dict[str, str] = {}
            for representative in sorted({rep for rep, _ in pairs}):
                gid = f"{int(state['next']):04d}"
                state["next"] = int(state["next"]) + 1
                groups[gid] = {
                    "representative": representative,
                    "sequence": by_key[representative].translation,
                    "locus_tags": list(by_key[representative].locus_tags),
                }
                opened[representative] = gid
            for representative, member in sorted(pairs):
                members[member] = {
                    "group": opened[representative],
                    "assignment": "representative" if member == representative else "clustered",
                    "identity": None,
                    "q_coverage": None,
                    "t_coverage": None,
                    "assigned_with": version,
                }
        return len(new)


def group_rows(seq_key: str, table: ProjectGroupTable) -> list[dict[str, Any]]:
    """The ``cyp_project_group`` rows of one protein, one per level, from the table alone."""
    rows = []
    for level, state in sorted(table.levels.items(), key=lambda item: float(item[1]["identity"])):
        member = state["members"].get(seq_key)
        if member is None:
            continue
        group = state["groups"][member["group"]]
        rows.append(
            _row(
                CYP_PROJECT_GROUP,
                method=GROUP_METHOD,
                db_name=GROUPS_DB,
                db_version=table.sha[:16],
                feature_id=f"id{level}:{member['group']}",
                feature_label=f"P450 project group {member['group']} at {level} % identity",
                identity=member.get("identity"),
                q_coverage=member.get("q_coverage"),
                t_coverage=member.get("t_coverage"),
                level_hint=GROUP_LEVEL,
                qualifiers={
                    "grouping": "project_group",
                    "level": level,
                    "min_identity": state["identity"],
                    "min_coverage": table.definition["min_coverage"],
                    "coverage_mode": "query and target (mmseqs --cov-mode 0)",
                    "group": member["group"],
                    "representative": member["assignment"] == "representative",
                    "representative_seq_key": group["representative"],
                    "representative_locus_tags": group["locus_tags"],
                    "assignment": member["assignment"],
                    "assigned_with": f"upstream:{mm.METHOD_TOOL}@{member['assigned_with']}",
                    "id_rule": GROUP_ID_RULE,
                    "scope": "the P450 candidates of this sample (one genome per sample, spec §1.3)",
                    "not_a_family": "a group of this sample's P450s by identity: not a family, a CYP clade or a function",
                },
            )
        )
    return rows


# --------------------------------------------------------------------------------------------------------------------
# The annotator


def _read_facts_digest(facts: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


@register_annotator
class P450(Annotator):
    """``p450`` (T278, spec §8 and §22): the P450 candidates of the InterProScan run, their PANTHER clades, project
    groups, housekeeping classes and reductase fusions. :meth:`describe` reads the run, the rows of the annotators it
    reads and the representative table; :meth:`annotate` writes the rows of its chunk (grouping its new P450s with
    MMseqs2); :meth:`finish` makes the summary and the candidate table."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (mm.TOOL,)  # MMseqs2 in funsuite-mmseqs2 (funsuite setup --tools mmseqs2)
    reads_runs = (INTERPROSCAN_RUN,)
    reads_rows = tuple(ROW_SOURCES)
    chunk_size = 1000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reading: _RunReading | None = None
        self._run_dir: Path | None = None
        self._table: ProjectGroupTable | None = None
        self._facts: dict[str, dict[str, Any]] = {}
        self._sources: dict[str, bool] = {}
        self._mmseqs_version = ""
        self._commands: list[list[str]] = []
        self._assigned_now = 0
        self._seconds = 0.0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        run_dir, record = readable_run(context.runs.get(INTERPROSCAN_RUN), ANNOTATOR)
        started = time.monotonic()
        reading = read_run(run_dir, record, context.proteins)
        read_seconds = round(time.monotonic() - started, 3)
        missing = sorted(set(context.proteins) - reading.keys_found)
        if missing:
            raise missing_proteins_error(missing, context.proteins, run_dir, context.sample_dir, reading.results)
        version = mm.mmseqs2_version(context.limit)
        limits = thresholds()
        if context.step_dir is None:
            raise RuntimeError(f"{ANNOTATOR} keeps its representative table in the step's directory, which it was not given")
        table = ProjectGroupTable(working_base(context.step_dir) / BGC_ANNOTATE_CACHE_DIR.name / ANNOTATOR / GROUPS_FILE, group_definition(limits))
        sources = {name: name in context.rows for name in ROW_SOURCES_FOR_ROWS}
        facts = {key: housekeeping_facts(key, context.rows, limits) for key in sorted(reading.candidates)}
        with self._lock:
            self._reading, self._run_dir, self._table, self._facts, self._sources = reading, run_dir, table, facts, sources
            self._mmseqs_version, self._commands, self._assigned_now, self._seconds = version, [], 0, 0.0
        record_file = _record_path(run_dir)
        inputs = (
            *([_tree_path(record_file, context.sample_dir)] if record_file else []),
            _tree_path(run_dir / RUN_JSON, context.sample_dir),
        )
        housekeeping = AnnotationDatabase(name=HOUSEKEEPING_DB, version=housekeeping_sha256()[:16], sha256=housekeeping_sha256(), version_source="pinned")
        groups = AnnotationDatabase(name=GROUPS_DB, version=table.sha[:16], sha256=None, version_source="pinned")
        panther = AnnotationDatabase(name="PANTHER", version=reading.panther_release or "unknown", version_source="live")
        context.log(
            f"{ANNOTATOR}: InterProScan {reading.version} run ({reading.results} sequence(s)) read in {read_seconds} s: "
            f"{len(reading.candidates)} P450 candidate(s); PANTHER subfamilies: {reading.panther_status.get('status') or 'not recorded'}; "
            f"MMseqs2 {version}; rows read from {', '.join(n for n in ROW_SOURCES if n in context.rows) or 'no other annotator'}"
            + (f"; {table.reset_reason}" if table.reset_reason else "")
        )
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=(housekeeping, groups),
            parameters={
                "interproscan_json_sha256": reading.json_sha256,
                "housekeeping_sha256": housekeeping_sha256(),
                "thresholds": limits,
                "group_definition_sha256": table.sha,
                "group_table_sha256": table.digest(),
                "mmseqs2_version": version,
                "rows_read": sources,
                "rows_read_sha256": _read_facts_digest(facts),
                "p450_version": P450_VERSION,
                "funsuite_version": FUNSUITE_VERSION,
            },
            command=(),
            inputs=inputs,
            tool_runs=(
                ToolRunDescription(
                    tool=INTERPROSCAN_TOOL,
                    tool_version=reading.version or "unknown",
                    version_source="live",
                    databases=(panther,),
                    inputs=inputs,
                    wall_time_s=read_seconds,
                ),
                ToolRunDescription(
                    tool=mm.TOOL_NAME,
                    tool_version=version,
                    version_source="live",
                    command=mm.display_commands(limits["project_group_min_coverage"], context.cpus),
                ),
                ToolRunDescription(tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=(housekeeping, groups)),
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            reading, table, facts, sources, version = self._reading, self._table, self._facts, self._sources, self._mmseqs_version
        assert reading is not None and table is not None, "annotate() before describe()"
        limits = thresholds()
        started = time.monotonic()
        candidates = [p for p in proteins if p.seq_key in reading.candidates]
        commands: list[list[str]] = []
        assigned = 0
        if candidates:
            for identity in table.definition["identities"]:
                assigned += table.assign(level_key(identity), candidates, workdir, version=version, threads=context.cpus, limit=context.limit, commands=commands)
            table.save()
            # What this chunk's group rows are made from, beside MMseqs2's own files when it ran now: the table's entries
            # of the chunk's P450s (a chunk whose P450s the table already held runs no MMseqs2 and keeps this alone).
            (workdir / ASSIGNMENTS_FILE).write_text(table.assignments_tsv(candidates), encoding="utf-8")
        rows: dict[str, list[dict[str, Any]]] = {}
        for protein in proteins:
            candidate = reading.candidates.get(protein.seq_key)
            if candidate is None:
                rows[protein.seq_key] = []
                continue
            made = [
                *clade_rows(candidate, reading),
                *group_rows(protein.seq_key, table),
                *housekeeping_rows(facts.get(protein.seq_key) or {"classes": {}, "secondary_metabolism": []}, sources, limits),
                *fusion_rows(candidate),
            ]
            basis = candidate_basis(candidate.candidate_by)
            if basis is not None:  # T488: a candidate no Pfam p450 match supports says so on every row
                made = [
                    {**row, "qualifiers": {**row["qualifiers"], "candidate_by": candidate.candidate_by, "candidate_basis": basis}} for row in made
                ]
            rows[protein.seq_key] = made
        with self._lock:
            self._commands.extend(commands)
            self._assigned_now += assigned
            self._seconds += time.monotonic() - started
        return rows

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            reading, table, commands, assigned, seconds = (
                self._reading,
                self._table,
                list(self._commands),
                self._assigned_now,
                self._seconds,
            )
        assert reading is not None and table is not None, "finish() before describe()"
        summary = summarize(rows, reading, table, {name: name in context.rows for name in ROW_SOURCES}, context)
        summary["mmseqs2"] = {
            "version": self._mmseqs_version,
            "commands_now": [" ".join(Path(part).name if os.sep in part else part for part in command) for command in commands],
            "proteins_assigned_now": assigned,
            "wall_time_s": round(seconds, 3),
        }
        notes = []
        if table.reset_reason:
            notes.append(f"P450 project groups: {table.reset_reason}")
        tool_runs = tuple(
            replace(entry, wall_time_s=round(seconds, 3)) if entry.tool == mm.TOOL_NAME else entry
            for entry in description.tool_runs
        )
        context.log(
            f"{ANNOTATOR}: {summary['candidates']['genes']} P450 gene(s); clades {summary['panther']['rows_by_rank']}, "
            f"project groups {summary['project_groups']['groups']}, housekeeping {summary['housekeeping']['genes_by_status']}, "
            f"fusions {summary['fusions']['genes']}"
        )
        return replace(
            description,
            summary=summary,
            notes=tuple(notes),
            tool_runs=tool_runs,
            tables={CANDIDATE_TABLE: candidate_table(rows, reading, context)},
        )


# --------------------------------------------------------------------------------------------------------------------
# The summary and the candidate table


def _tags(context: AnnotatorContext, key: str) -> tuple[str, ...]:
    protein = context.proteins.get(key)
    return protein.locus_tags if protein is not None else ()


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    reading: _RunReading,
    table: ProjectGroupTable,
    sources: Mapping[str, bool],
    context: AnnotatorContext,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.p450``: the candidates, the PANTHER clades and the run's subfamily status, the
    project groups, the housekeeping classes and the secondary-metabolism side of the split, the fusions, what was read
    from the other annotators, and the rows per feature type."""
    per_type: dict[str, int] = {}
    genes_by_type: dict[str, set[str]] = {}
    by_rank: dict[str, int] = {"family": 0, "subfamily": 0}
    families: dict[str, set[str]] = {}
    subfamilies: dict[str, set[str]] = {}
    status_genes: dict[str, set[str]] = {}
    class_genes: dict[str, set[str]] = {}
    routes: dict[str, int] = {}
    fusions: list[dict[str, Any]] = []
    both: set[str] = set()
    for key, protein_rows in rows.items():
        tags = _tags(context, key)
        kinds = {row["feature_id"] == SECONDARY_METABOLISM for row in protein_rows if row["feature_type"] == CYP_HOUSEKEEPING}
        if kinds == {True, False}:
            both.update(tags)
        for row in protein_rows:
            feature_type = str(row["feature_type"])
            per_type[feature_type] = per_type.get(feature_type, 0) + len(tags)
            genes_by_type.setdefault(feature_type, set()).update(tags)
            qualifiers = row.get("qualifiers") or {}
            if feature_type == CYP_CLADE:
                by_rank[str(qualifiers.get("rank"))] = by_rank.get(str(qualifiers.get("rank")), 0) + len(tags)
                families.setdefault(str(qualifiers.get("family")), set()).update(tags)
                if qualifiers.get("subfamily"):
                    subfamilies.setdefault(str(qualifiers["subfamily"]), set()).update(tags)
            elif feature_type == CYP_HOUSEKEEPING:
                status_genes.setdefault(str(qualifiers.get("status")), set()).update(tags)
                if qualifiers.get("class"):
                    class_genes.setdefault(str(qualifiers["class"]), set()).update(tags)
                for support in qualifiers.get("supports") or []:
                    route = f"{support.get('annotator')}:{support.get('feature_type')}"
                    routes[route] = routes.get(route, 0) + len(tags)
            elif feature_type == CYP_FUSION:
                for tag in tags:
                    fusions.append({"locus_tag": tag, "architecture": row["feature_id"], "complete_reductase_module": qualifiers.get("complete_reductase_module")})
    candidate_tags = sorted({tag for key in reading.candidates for tag in _tags(context, key)})
    without_pf00067 = sorted(key for key, candidate in reading.candidates.items() if candidate_basis(candidate.candidate_by) is not None)
    housekeeping_or_sm = set().union(*status_genes.values()) if status_genes else set()
    levels = {}
    for level, state in sorted(table.levels.items(), key=lambda item: float(item[1]["identity"])):
        in_scope = {key: state["members"][key] for key in reading.candidates if key in state["members"]}
        groups_in_scope = sorted({member["group"] for member in in_scope.values()})
        sizes: dict[str, int] = {}
        for member in in_scope.values():
            sizes[member["group"]] = sizes.get(member["group"], 0) + 1
        levels[level] = {
            "min_identity": state["identity"],
            "groups_in_scope": len(groups_in_scope),
            "groups_in_table": len(state["groups"]),
            "proteins_in_table": len(state["members"]),
            "largest_group": max(sizes.values(), default=0),
            "singletons": sum(1 for size in sizes.values() if size == 1),
            "assignments": {
                kind: sum(1 for member in in_scope.values() if member["assignment"] == kind)
                for kind in ("representative", "clustered", "representative_match")
            },
        }
    status = reading.panther_status
    return {
        "interproscan": {
            "version": reading.version,
            "interpro_version": reading.interpro_version,
            "pfam_release": reading.pfam_release,
            "panther_release": reading.panther_release,
            "json_results": reading.results,
            "json_bytes": reading.json_bytes,
            "read": "interproscan.json, streamed one result at a time: the Pfam and InterPro-integrated matches that make a P450 candidate, its Pfam p450 and reductase-partner locations and its PANTHER matches",
        },
        "candidates": {
            "rule": f"a Pfam {P450_PFAM} match, or a match of a signature InterPro integrates in {P450_INTERPRO}",
            "proteins": len(reading.candidates),
            "genes": len(candidate_tags),
            "locus_tags": candidate_tags,
            "by_signature": _count_by(reading.candidates, lambda c: c.candidate_by, context),
            # T488 (comparison row B18): a candidate no Pfam p450 match supports (a PRINTS fingerprint of IPR001128 only)
            "without_pf00067": {
                "statement": "; ".join(sorted({candidate_basis(reading.candidates[key].candidate_by) or "" for key in without_pf00067}))
                or f"every candidate has a Pfam {P450_PFAM} match",
                "proteins": len(without_pf00067),
                "genes": sorted(
                    (
                        {"locus_tag": tag, "candidate_by": reading.candidates[key].candidate_by, "basis": candidate_basis(reading.candidates[key].candidate_by)}
                        for key in without_pf00067
                        for tag in _tags(context, key)
                    ),
                    key=lambda entry: entry["locus_tag"],
                ),
            },
        },
        "panther": {
            "subfamilies": {
                "status": status.get("status"),
                "statement": status.get("statement"),
                "known_cause": status.get("known_cause"),
                "source": "the run's record, results.panther (card T326)",
            },
            "rows_by_rank": by_rank,
            "genes_by_family": {family: len(tags) for family, tags in sorted(families.items())},
            "genes_by_subfamily": {sub: len(tags) for sub, tags in sorted(subfamilies.items())},
            "rule": "a subfamily only when InterProScan's TreeGrafter assigned one (model-ac PTHR<n>:SF<n>); never inferred from a family",
        },
        "project_groups": {
            "table": _tree_path(table.path, context.sample_dir),
            "definition": table.definition,
            "definition_sha256": table.sha,
            "reset": table.reset_reason,
            "groups": {level: entry["groups_in_scope"] for level, entry in levels.items()},
            "levels": levels,
        },
        "housekeeping": {
            "classes": {
                name: {"kegg_ortholog": cls.kegg_ortholog, "ec": cls.ec, "references": len(cls.references)}
                for name, cls in housekeeping_classes().items()
            },
            "file": f"resources/p450/{HOUSEKEEPING_FILE}",
            "sha256": housekeeping_sha256(),
            "release": housekeeping_release(),
            "genes_by_status": {name: len(tags) for name, tags in sorted(status_genes.items())},
            "genes_by_class": {name: len(tags) for name, tags in sorted(class_genes.items())},
            "supports_by_route": dict(sorted(routes.items())),
            "candidates_without_either": sorted(set(candidate_tags) - housekeeping_or_sm),
            # a housekeeping class and a characterized cluster's protein at the P450 identity on one gene: both rows
            # stand, reconciliation decides (spec P4, P6)
            "genes_with_both": sorted(both),
            "thresholds": thresholds(),
        },
        "fusions": {"rule": FUSION_RULE, "genes": len({f["locus_tag"] for f in fusions}), "list": sorted(fusions, key=lambda f: f["locus_tag"])},
        "rows_read": {name: {"read": bool(sources.get(name)), "what": what} for name, what in ROW_SOURCES.items()},
        "rows_by_feature_type": {name: {"gene_rows": per_type.get(name, 0), "genes": len(genes_by_type.get(name, ()))} for name in FEATURE_TYPES},
        "rows": {"gene_rows": sum(per_type.values()), "genes": len(set().union(*genes_by_type.values())) if genes_by_type else 0},
    }


def _count_by(candidates: Mapping[str, _Candidate], keys: Any, context: AnnotatorContext) -> dict[str, int]:
    counts: dict[str, int] = {}
    for key, candidate in candidates.items():
        for name in keys(candidate):
            counts[name] = counts.get(name, 0) + len(_tags(context, key))
    return dict(sorted(counts.items()))


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ";".join(_cell(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def candidate_table(rows: Mapping[str, Sequence[Mapping[str, Any]]], reading: _RunReading, context: AnnotatorContext) -> str:
    """``tables/p450.candidates.tsv``: one line per P450 gene, its PANTHER clade, project groups, housekeeping class,
    secondary-metabolite clusters and fusion from this annotator's rows, and, when those annotators ran in this step
    run, the integrity label of its PF00067 domains (``catalytic_integrity``) and the transmembrane helices DeepTMHMM2
    predicts (``localization``)."""
    integrity_rows = context.rows.get("catalytic_integrity", {})
    localization_rows = context.rows.get("localization", {})
    reference_rows = context.rows.get("reference_homology", {})
    limits = thresholds()
    lines = ["\t".join(CANDIDATE_COLUMNS)]
    entries = []
    for key, candidate in reading.candidates.items():
        own = rows.get(key) or []
        clades = [r for r in own if r["feature_type"] == CYP_CLADE]
        groups = {r["qualifiers"]["level"]: r["feature_id"] for r in own if r["feature_type"] == CYP_PROJECT_GROUP}
        housekeeping = [f"{r['feature_id']}:{r['qualifiers']['status']}" for r in own if r["feature_type"] == CYP_HOUSEKEEPING and r["feature_id"] != SECONDARY_METABOLISM]
        sm = [";".join(r["qualifiers"]["clusters"]) for r in own if r["feature_id"] == SECONDARY_METABOLISM]
        fusion = [r["feature_id"] for r in own if r["feature_type"] == CYP_FUSION]
        reference: Any = "reference_homology not run"
        if "reference_homology" in context.rows:
            reference = closest_characterized_reference(reference_rows.get(key, ()), limits) or ""
        if "catalytic_integrity" in context.rows:
            integrity: Any = sorted(
                str(r["feature_id"]).split(":", 1)[1]
                for r in integrity_rows.get(key, ())
                if r.get("feature_type") == "integrity_status" and str(r.get("feature_id", "")).startswith(f"{P450_PFAM}:")
            ) or "no PF00067 domain assessed"
        else:
            integrity = "catalytic_integrity not run"
        if "localization" in context.rows:
            helices = sorted(
                (int(r["q_start"]), int(r["q_end"]))
                for r in localization_rows.get(key, ())
                if r.get("tool") == "DeepTMHMM2" and str(r.get("feature_id", "")).endswith(":TM_HELIX") and r.get("q_start") is not None
            )
            tm_count: Any = len(helices)
            first: Any = f"{helices[0][0]}-{helices[0][1]}" if helices else ""
            # T501: DeepTMHMM2 writes a record only for the proteins it calls membrane proteins, so a protein it gave no
            # full-length topology (a tm_topology_check row of localization) has no helix recorded and is not a protein with none
            if any(r.get("feature_type") == "tm_topology_check" for r in localization_rows.get(key, ())):
                tm_count, first = TM_NOT_ASSESSED, ""
        else:
            tm_count, first = "localization not run", ""
        for tag in _tags(context, key):
            entries.append(
                (
                    tag,
                    {
                        "locus_tag": tag,
                        "bgc_ids": [],
                        "length": candidate.length,
                        "candidate_by": candidate.candidate_by,
                        "p450_domains": [f"{d.start}-{d.end}" for d in candidate.pfam if d.accession == P450_PFAM],
                        "panther_family": [r["qualifiers"]["family"] for r in clades],
                        "panther_subfamily": [r["qualifiers"]["subfamily"] or "" for r in clades],
                        "panther_subfamily_status": "assigned" if any(r["qualifiers"]["subfamily"] for r in clades) else (reading.panther_status.get("status") or ""),
                        "project_group_40": groups.get("40"),
                        "project_group_55": groups.get("55"),
                        "housekeeping": housekeeping,
                        "secondary_metabolism": sm,
                        "characterized_reference": reference,
                        "fusion": fusion,
                        "integrity": integrity,
                        "tm_helices": tm_count,
                        "first_tm_helix": first,
                    },
                )
            )
    bgcs = _bgc_ids(context)
    for tag, values in sorted(entries, key=lambda item: item[0]):
        values["bgc_ids"] = bgcs.get(tag, [])
        lines.append("\t".join(_cell(values[column]) for column in CANDIDATE_COLUMNS))
    return "\n".join(lines) + "\n"


def closest_characterized_reference(rows: Sequence[Mapping[str, Any]], limits: Mapping[str, Any]) -> str | None:
    """The experimental reference (any of ``reference_homology``'s databases) a candidate is closest to at spec P1's P450
    identity and the E1 coverage, as ``<feature id> <name> (<organism>) identity <x>``: a pointer for the reader, never a
    row or a name given to the gene."""
    passing = [
        row
        for row in rows
        if row.get("feature_type") == "ref_hit"
        and (row.get("qualifiers") or {}).get("experimental")
        and row.get("identity") is not None
        and float(row["identity"]) >= float(limits["reference_min_identity"])
        and float(row.get("q_coverage") or 0) >= float(limits["reference_min_coverage"])
        and float(row.get("t_coverage") or 0) >= float(limits["reference_min_coverage"])
    ]
    if not passing:
        return None
    best = max(passing, key=lambda r: (float(r["identity"]), float(r.get("score") or 0), str(r["feature_id"])))
    qualifiers = best.get("qualifiers") or {}
    return f"{best['feature_id']} {qualifiers.get('name')} ({qualifiers.get('organism')}) identity {float(best['identity']):.3f}"


def _bgc_ids(context: AnnotatorContext) -> dict[str, list[str]]:
    """``locus tag -> the BGC ids that list it`` (sorted), from the scope's BGCs."""
    bgcs: dict[str, list[str]] = {}
    for bgc in context.bgcs:
        for tag in bgc.locus_tags:
            bgcs.setdefault(tag, []).append(bgc.bgc_id)
    return {tag: sorted(set(ids)) for tag, ids in bgcs.items()}
