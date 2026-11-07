"""BGC Annotate: ingest the BGC Mining context the consolidated report records (T269; spec §3, §4.1, §5, §7 and §13,
"The context ingest").

The annotator ``context_ingest`` runs no tool and reads one file: BGC Mining's consolidated report
(``consolidated/fungi_bgc_consolidated.json``), never a tool's own output again. Consolidation already read CoreFinder,
BiG-SCAPE, the MIBiG search, FunBGCeX and starfish into it; this module turns what the report records about the
consolidated BGCs and their genes into evidence rows, each with the ``method`` its BGC Mining source recorded:

gene rows (on the genes of the consolidated BGCs, spec §1)

* ``corefinder_gene_role``: CoreFinder's label of a gene (``biosynthetic``, ``biosynthetic-additional``, ``transport``,
  ``regulatory``, ``other``), from either way the report records it: the gene's ``origins`` from the
  ``corefinder_annotation`` rule's run on the antiSMASH regions (Snakemake), or ``annotations.corefinder_function`` from
  consolidation's own CoreFinder run of the BGC (``funsuite consolidate --run-corefinder``, ``bgc-mining``, a web job);
  ML, E4 (P3); ``biosynthetic`` is an independent core vote (P10). With Gene Prediction CoreFinder reads the whole sequence (T614): its labels of the genes of the
  BGCs and of the genes no BGC lists (``genes_outside_bgcs``, ``source.scope`` ``sequence``) are read the same way, and the sequence's product class gives
  a ``corefinder_product_class`` row to each BGC on it, whose source says ``scope`` ``whole_sequence`` (a BGC a detector called has it as a tool
  prediction, the BGC no detector called as its evidence record);
* ``miner_core_call``: the core genes the report records for a miner no other annotator reads (f-BGM's
  ``putative_core_enzyme``, E4: f-BGM's core-enzyme model; icsbgc's PF05141 anchor and co-anchors, E3; FunBGCeX's
  per-protein core calls, ``core_genes`` with their classes in ``core_labels`` (T327), E3: its own core-enzyme profiles
  and domain rules, except ``RiPP PP``, E4: a signal-peptide model and a repeat search). antiSMASH's core genes are
  ``antismash_harvest``'s (T267), SMIPS's anchors ``interproscan_ingest``'s (T268); a ``CASSIS`` cluster's core gene is
  the anchor it was given, not a call;
* ``starship_captain``: a starfish candidate captain that is a gene of a consolidated BGC or a gene no BGC lists (decision 36: the captain gene
  and its family only; no element, cargo or position inside an element; T628: a gene outside every BGC too), E3. Its row carries the state of the
  Starship component the gene is (``component_state`` intact, disrupted, truncated; board decision 72), as evidence and a note, never in a name;
* ``starship_family_gene`` (T628, board decision 72, D6, D7): a gene of one of starfish's other five families on a Gene Prediction sequence (DUF3723, FRE,
  MYB, NLR, PLP), one row for each source that calls it (a starfish profile, or a Pfam entry of the family at the domain-coverage floor), E3, with the
  same component qualifiers; a remnant (no gene) has no row;
* ``starship_cargo_position`` (T685, board decision 79): where a gene that is not starfish machinery lies in the Starship element it is on, E5, a position that informs
  no level and no role (``starship_cargo``: on a Gene Prediction input the input record is the element; a genome input delimits none, so it gets no row and the summary says why).

BGC rows (spec §3.2)

* ``corefinder_product_class``: CoreFinder's product class of the input it labelled (ML, E4); for a BGC no detector called (the
  whole-sequence BGC of a Gene Prediction input) it is read from the BGC's ``metadata.corefinder_evidence`` record, which keeps CoreFinder's
  answer as evidence only (T611: no tool prediction, no class), and the source says ``evidence_only``;
* ``gcf_membership``: each BiG-SCAPE family a tool prediction of the BGC was put in, with the other consolidated BGCs
  of the family and the below-cutoff edges of the BGC's records (E4, BGC context);
* ``mibig_hit``: the BGC's ``mibig_top_hit`` and the rank-1 hit of each of its tool predictions (antiSMASH's
  KnownClusterBlast, or consolidation's MIBiG search; names only), E4, each with the coverage metrics, the one-to-one
  similarity and the label eligibility the consolidation recorded beside antiSMASH's score (T479), and the BGC's
  ``known_cluster`` status in the summary;
* ``funbgcs_similar_bgc``: FunBGCeX's "Similar BGC", an entry of the FunBGCs database (names only), E4;
* ``captain_proximity``: the BGC's ``mobilome.nearest_captain`` as consolidation recorded it (read, never recomputed;
  ``boundary_method`` ``not_computed``), E5: context, never a role (P5);
* ``starship_cargo_bgc`` (T685): a consolidated BGC that lies in, or overlaps, the Starship element of a Gene Prediction input, with its containment (``contained`` or ``partial``
  with the overlapping fraction), E5, a position and never a detection (``whole_sequence`` marks the BGC a Gene Prediction run made of the whole sequence).

A source the run did not have is not an error: the report's ``metadata.annotator_summaries.context_ingest`` says, per
source, what the consolidated report records (ingested, not run, skipped with its reason, failed), so "not run" never
reads as "nothing found". A value the report records without a ``method`` gives no row (spec §3.3 rule 2) and a
warning.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from ..annotation_contract import vocabulary
from ..defaults import TOOL_DEFAULTS
from ..consolidation.models import (
    COREFINDER_WHOLE_SEQUENCE_SCOPE,
    COREFINDER_WINDOW_SCOPE,
    METHOD_LABEL_PATTERN,
    AnnotationDatabase,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CorefinderSequenceRun,
    ToolEvidence,
    is_funbgcs_accession,
)
from ..consolidation.corefinder_evidence import corefinder_evidence_of
from ..consolidation.mibig_label import (
    BORDERLINE,
    KNOWN_CLUSTER_NONE,
    KNOWN_CLUSTER_STATUSES,
    kcb_order,
    known_cluster_wording,
    pairs_no_gene_of_bgc,
)
from ..consolidation.parsers.antismash import AntiSMASHParser
from ..consolidation.parsers.cassis import CASSISParser
from ..consolidation.parsers.corefinder import CoreFinderParser
from ..consolidation.parsers.fbgm import FBGMParser
from ..consolidation.parsers.funbgcex import CORE_LABELS_KEY, FunBGCeXParser
from ..consolidation.parsers.icsbgc import ICSBGCParser
from ..consolidation.parsers.smips import SMIPSParser
from ..consolidation.parsers.starfish import StarfishParser
from ..step_reports import read_report
from . import starship_cargo as cargo
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8). It runs no tool and reads FunSuite's own consolidated report: its tool is ``funsuite``
#: and its version the package's; each row names the upstream tool its value came from.
ANNOTATOR = "context_ingest"
TOOL = "funsuite"
#: The version of this module's reading of the report: it is in the cache key, so a change ingests every protein again.
#: 2: FunBGCeX's per-gene core calls (T327). 3: a ``mibig_hit`` row for each tool prediction's rank-1 hit, with the coverage
#: metrics, the one-to-one similarity, the eligibility and the ``known_cluster`` status (T479).
INGEST_VERSION = "5"  # 5 (T685): the starship_cargo_position and starship_cargo_bgc rows; 4 (T628): the captain row of a gene outside every BGC, the Starship component qualifiers and the starship_family_gene rows

#: FunBGCeX's class of a RiPP precursor peptide, the one core class it does not name from a profile HMM (``LEVELS``).
FUNBGCEX_RIPP_PRECURSOR = "RiPP PP"

#: Tool names as the consolidated report writes them (each parser's ``tool_name``).
COREFINDER = CoreFinderParser.tool_name
FBGM = FBGMParser.tool_name
ICSBGC = ICSBGCParser.tool_name
FUNBGCEX = FunBGCeXParser.tool_name
ANTISMASH = AntiSMASHParser.tool_name
SMIPS = SMIPSParser.tool_name
CASSIS = CASSISParser.tool_name
STARFISH = StarfishParser.tool_name

#: The ways the report records CoreFinder's labels (``via`` of a row's source).
VIA_COREFINDER_RULE = "corefinder_annotation"  # results/<sample>/corefinder read as gene roles (T108)
VIA_COREFINDER_CONSOLIDATION = "consolidation --run-corefinder"  # consolidation's own run of the BGC (T105)
#: CoreFinder's per-gene labels (``gene_function`` of its summary; ``corefinder_function`` of a gene's annotations).
COREFINDER_FUNCTION_KEY = "function"
COREFINDER_ANNOTATION_KEY = "corefinder_function"

#: Why a miner's core genes, which the report records per gene, are not this annotator's ``miner_core_call`` rows.
CORE_CALLS_READ_ELSEWHERE: dict[str, str] = {
    ANTISMASH: "antismash_harvest (T267) writes antiSMASH's core genes from its JSON",
    SMIPS: "interproscan_ingest (T268) writes SMIPS's anchors from its anchor table",
    CASSIS: "a cassis.pl cluster's core gene is the anchor it was given (SMIPS's, or the user's), not a call of CASSIS",
    COREFINDER: "its labels are corefinder_gene_role rows: an independent vote (P10), not a miner's core call",
}
#: The level hints (spec §5): ML predictions E4 (P3); a profile-HMM family E3; BGC context E4 (as antismash_harvest's
#: KnownClusterBlast and ClusterBlast rows); the captain's proximity never informs a role (P5), E5.
LEVELS: dict[str, str] = {
    "corefinder_gene_role": "E4",
    "corefinder_product_class": "E4",
    f"miner_core_call:{FBGM}": "E4",  # f-BGM's CoreEnzymeIdentificationModel (src/model/fbgm/bgc_prediction.py)
    f"miner_core_call:{ICSBGC}": "E3",  # the PF05141 (DIT1_PvcA) profile scan
    # FunBGCeX 1.0.1 names a protein's core class from a hmmscan against its own core-enzyme profiles
    # (data/hmm/core/core.hmm) and its domain rules (BGfinder.Core_extractor, CoreAnnotation.Annotation) ...
    f"miner_core_call:{FUNBGCEX}": "E3",
    # ... except a RiPP precursor, which a signal-peptide model (data/signal_peptide_model.keras) and a repeat search
    # name (BGfinder.RiPPppFinder): ML and a heuristic
    f"miner_core_call:{FUNBGCEX}:{FUNBGCEX_RIPP_PRECURSOR}": "E4",
    "starship_captain": "E3",  # starfish's YR profiles and the YRsuperfams family search
    "starship_family_gene": "E3",  # a gene of starfish's other five families: a starfish profile call or a Pfam call at the domain-coverage floor (T628)
    "gcf_membership": "E4",
    "mibig_hit": "E4",
    "funbgcs_similar_bgc": "E4",
    "captain_proximity": "E5",
    "starship_cargo_position": "E5",  # a position in the element, informs no level and no role (T685, decision 79)
    "starship_cargo_bgc": "E5",
}
#: Spec §6.2 P5, written on the starfish rows.
CAPTAIN_POLICY = "P5: the genes of starfish's six families get starship_machinery (decisions 36 and 72); no element, cargo or position inside one"
PROXIMITY_POLICY = "P5: the BGC's captain proximity is context, never a role (decision 36)"
#: The database a captain's family comes from: the profiles the starfish package ships (``YRsuperfams.p1-512.hmm``).
STARFISH_FAMILY_DB = "YRsuperfams.p1-512.hmm"
#: The database of FunBGCeX's "Similar BGC": the FunBGCs database its package ships.
FUNBGCS_DB = "FunBGCs"
MIBIG_DB = "MIBiG"
#: Who made a MIBiG hit, by the ``<tool>`` of its method (``mibig_blast.KCB_METHOD`` for consolidation's search).
MIBIG_SOURCES: dict[str, str] = {
    "antiSMASH": "antiSMASH's KnownClusterBlast of the BGC's antiSMASH region",
    "antismash-kcb-algorithm": "consolidation's MIBiG search (mibig_blast: DIAMOND, ranked by antiSMASH's KnownClusterBlast scoring)",
}


class ContextReportUnusable(ValueError):
    """The consolidated report cannot be read as a BGC Mining report; the message names the file."""


def _evidence_class(feature_type: str) -> str:
    """The evidence class the vocabulary gives ``feature_type`` from this annotator (spec §4.1)."""
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def _clean(text: Any) -> str:
    """One line of text: a run of whitespace (tabs and line breaks included) is one space."""
    return " ".join(str(text if text is not None else "").split())


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _tree_path(path: Path, sample_dir: Path) -> str:
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def split_method(method: Any) -> tuple[str, str] | None:
    """``(tool, version)`` of an ``upstream:<tool>@<version>`` label, ``("funsuite", <this package's version>)`` of a
    ``funsuite-heuristic:<name>`` one; ``None`` for anything else (no method, ``not_computed``, a malformed label)."""
    if not isinstance(method, str) or not METHOD_LABEL_PATTERN.match(method):
        return None
    if method.startswith("upstream:"):
        tool, version = method.removeprefix("upstream:").split("@", 1)
        return tool, version
    if method.startswith("funsuite-heuristic:"):
        return TOOL, FUNSUITE_VERSION
    return None


# --------------------------------------------------------------------------- facts and rows


@dataclass
class _Fact:
    """One fact the report records, before it is a row: the fields of the row, and the provenance lists that two
    records of one fact are merged on (``locus_tags``, ``sources``)."""

    feature_type: str
    feature_id: str
    method: str
    level_hint: str
    feature_label: str | None = None
    score: float | None = None
    score_kind: str | None = None
    evalue: float | None = None
    database: tuple[str, str, str] | None = None  # (name, version, version source)
    qualifiers: dict[str, Any] = field(default_factory=dict)
    locus_tags: set[str] = field(default_factory=set)
    sources: list[dict[str, Any]] = field(default_factory=list)

    def key(self) -> tuple[Any, ...]:
        """What the row's evidence id hashes besides the subject (spec §3.1): two facts with one key are one row."""
        _tool, version = split_method(self.method) or ("", "")
        return (self.feature_type, self.feature_id, version, self.database[1] if self.database else None)

    def row(self) -> dict[str, Any]:
        tool, version = split_method(self.method) or ("", "")
        qualifiers = dict(self.qualifiers)
        if self.locus_tags:
            qualifiers["locus_tags"] = sorted(self.locus_tags)
        if self.sources:
            qualifiers["sources"] = sorted(
                {json.dumps(_jsonable(s), sort_keys=True): s for s in self.sources}.values(),
                key=lambda s: json.dumps(_jsonable(s), sort_keys=True),
            )
        if tool == TOOL:
            qualifiers["version_source"] = (
                "this FunSuite: the consolidated report records no version of the consolidation that computed it"
            )
        if self.database is not None and self.database[2] == "pinned":
            qualifiers["db_version_source"] = "pinned"
        return {
            "tool": tool,
            "tool_version": version,
            "db_name": self.database[0] if self.database else None,
            "db_version": self.database[1] if self.database else None,
            "method": self.method,
            "feature_type": self.feature_type,
            "feature_id": _clean(self.feature_id),
            "feature_label": _clean(self.feature_label) if self.feature_label else None,
            "q_start": None,
            "q_end": None,
            "score": self.score,
            "score_kind": self.score_kind if self.score is not None else None,
            "evalue": self.evalue,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": _evidence_class(self.feature_type),
            "level_hint": self.level_hint,
            "qualifiers": _jsonable(qualifiers),
        }


class _Facts:
    """The facts of one subject kind (sequence keys or BGC ids), merged by evidence identity."""

    def __init__(self, notes: list[str]) -> None:
        self.by_subject: dict[str, dict[tuple[Any, ...], _Fact]] = {}
        self.notes = notes

    def add(self, subject: str, fact: _Fact) -> None:
        facts = self.by_subject.setdefault(subject, {})
        kept = facts.get(fact.key())
        if kept is None:
            facts[fact.key()] = fact
        elif kept.method != fact.method:
            self.notes.append(
                f"{fact.feature_type} {fact.feature_id} of {subject} is recorded with two methods ({kept.method}, "
                f"{fact.method}) and one version: only the first is written"
            )
        else:
            kept.locus_tags |= fact.locus_tags
            kept.sources.extend(fact.sources)

    def rows(self) -> dict[str, list[dict[str, Any]]]:
        return {
            subject: [facts[key].row() for key in sorted(facts, key=lambda k: json.dumps(k, default=str))]
            for subject, facts in self.by_subject.items()
        }


# --------------------------------------------------------------------------- the reading


@dataclass
class _Reading:
    """What :func:`read_context` made of the report: rows by sequence key and by BGC id, and the summary."""

    gene_rows: dict[str, list[dict[str, Any]]]
    bgc_rows: dict[str, list[dict[str, Any]]]
    summary: dict[str, Any]
    notes: list[str]
    databases: list[AnnotationDatabase]
    #: What the rows depend on besides the consolidated report (the files of a Gene Prediction element, T685): part of the annotator's parameters, so of its cache key.
    parameters: dict[str, Any] = field(default_factory=dict)
    #: The tree files read besides the consolidated report (relative to the results tree).
    inputs: tuple[str, ...] = ()


class _Reader:
    """One pass over the consolidated report. ``sample_dir`` (the results tree) is read only for a Gene Prediction input's element (T685)."""

    def __init__(self, report: ConsolidatedSampleReport, proteins: Mapping[str, ProteinInput], sample_dir: Path | None = None) -> None:
        self.report = report
        self.sample_dir = sample_dir
        self.machinery_with_row: set[str] = set()
        self.cargo_parameters: dict[str, Any] = {}
        self.cargo_inputs: tuple[str, ...] = ()
        self.key_of = {tag: key for key, protein in proteins.items() for tag in protein.locus_tags}
        self.notes: list[str] = []
        self.genes = _Facts(self.notes)
        self.bgcs = _Facts(self.notes)
        self.no_method: dict[str, set[str]] = {}
        self.no_key: dict[str, set[str]] = {}
        self.tools = set(report.tools_detected) | set((report.metadata or {}).get("tool_runs") or {})

    # -- helpers

    def _skip_no_method(self, what: str, where: str) -> None:
        self.no_method.setdefault(what, set()).add(where)

    def _gene(self, bgc: ConsolidatedBGC | None, tag: str, fact: _Fact) -> bool:
        """Add a gene fact on ``tag`` (a gene of ``bgc``, or a gene no BGC lists: ``bgc`` ``None``, T614); ``False`` when the gene carries no sequence key."""
        key = self.key_of.get(tag)
        if key is None:
            self.no_key.setdefault(fact.feature_type, set()).add(tag)
            return False
        fact.locus_tags.add(tag)
        self.genes.add(key, fact)
        return True

    # -- CoreFinder

    def corefinder(self) -> dict[str, Any]:
        labels: dict[str, set[str]] = {}
        products: dict[str, set[str]] = {}
        routes: dict[str, int] = {}
        sequences = self._sequence_runs()
        for bgc in self.report.bgcs:
            genes = {gene.locus_tag: gene for gene in bgc.genes}
            # The corefinder_annotation rule's run on the antiSMASH regions (T108): the merger's gene origins.
            inputs: dict[tuple[str, str, str | None], set[str]] = {}
            for gene in bgc.genes:
                for origin in gene.origins:
                    if origin.tool_name != COREFINDER or COREFINDER_FUNCTION_KEY not in origin.metadata:
                        continue
                    label = str(origin.metadata.get(COREFINDER_FUNCTION_KEY) or "")
                    source = {"via": VIA_COREFINDER_RULE, "bgc": bgc.consolidated_id, "corefinder_input": origin.original_id,
                              "product": origin.raw_class}
                    if origin.method is None or split_method(origin.method) is None:
                        self._skip_no_method("corefinder_gene_role", gene.locus_tag)
                        continue
                    flags = {k: origin.metadata[k] for k in ("is_core", "is_tailoring") if k in origin.metadata}
                    fact = _Fact("corefinder_gene_role", label, origin.method, LEVELS["corefinder_gene_role"],
                                 sources=[{**source, **flags}])
                    if label and self._gene(bgc, gene.locus_tag, fact):
                        labels.setdefault(label, set()).add(gene.locus_tag)
                        routes[VIA_COREFINDER_RULE] = routes.get(VIA_COREFINDER_RULE, 0) + 1
                    inputs.setdefault((origin.original_id, origin.raw_class, origin.method), set()).add(gene.locus_tag)
            for (region, product, method), tags in inputs.items():
                self._product(bgc, product, method, {"via": VIA_COREFINDER_RULE, "corefinder_input": region,
                                                     "genes_labelled_in_this_bgc": len(tags)}, products)
            # Consolidation's own CoreFinder run of the BGC (--run-corefinder, or, with Gene Prediction, over the whole sequence the BGC lies on, T614): a tool
            # prediction and gene annotations, or, for a BGC no detector called (the whole-sequence BGC of a Gene Prediction input, T611), the record that keeps
            # CoreFinder's answer as evidence only (``ConsolidatedBGC.metadata["corefinder_evidence"]``): the labels of its genes and its product class are
            # read the same way. A prediction that says ``scope`` ``whole_sequence`` (and the record of a BGC on a sequence CoreFinder ran on) is the class of the
            # sequence, and the rows say so.
            runs = [(prediction.original_id, prediction.raw_class, prediction.method, False, prediction.metadata.get("scope"))
                    for prediction in bgc.tool_predictions if prediction.tool_name == COREFINDER]
            kept = corefinder_evidence_of(bgc)
            if kept is not None:
                of_sequence = sequences.get(bgc.scaffold)
                of_sequence_scope = COREFINDER_WINDOW_SCOPE if of_sequence is not None and of_sequence.windows else COREFINDER_WHOLE_SEQUENCE_SCOPE
                runs.append((kept.original_id, kept.raw_class, kept.method, True,
                             of_sequence_scope if of_sequence is not None and of_sequence.sequence_id == kept.original_id else None))
            for original_id, product, method, evidence_only, scope in runs:
                if method is None or split_method(method) is None:
                    self._skip_no_method("corefinder_product_class", bgc.consolidated_id)
                    self._skip_no_method("corefinder_gene_role", bgc.consolidated_id)
                    continue
                labelled = 0
                for tag, gene in genes.items():
                    label = str((gene.annotations or {}).get(COREFINDER_ANNOTATION_KEY) or "")
                    if not label:
                        continue
                    fact = _Fact("corefinder_gene_role", label, method, LEVELS["corefinder_gene_role"],
                                 sources=[{"via": VIA_COREFINDER_CONSOLIDATION, "bgc": bgc.consolidated_id,
                                           "corefinder_input": original_id, "product": product,
                                           **({"scope": scope} if scope else {}),
                                           **({"evidence_only": True} if evidence_only else {})}])
                    if self._gene(bgc, tag, fact):
                        labels.setdefault(label, set()).add(tag)
                        routes[VIA_COREFINDER_CONSOLIDATION] = routes.get(VIA_COREFINDER_CONSOLIDATION, 0) + 1
                        labelled += 1
                # one row per class: a BGC whose genes lie in several windows of a long sequence carries each window's class (T637, ``raw_class`` joins them with ", ")
                for product_class in (part.strip() for part in product.split(",")):
                    self._product(bgc, product_class, method, {"via": VIA_COREFINDER_CONSOLIDATION,
                                                               "corefinder_input": original_id,
                                                               "genes_labelled_in_this_bgc": labelled,
                                                               **({"scope": scope} if scope else {}),
                                                               **({"evidence_only": True} if evidence_only else {})}, products)
        # The genes of a Gene Prediction sequence no BGC lists (T614): CoreFinder labelled them with the others
        outside_labelled: set[str] = set()
        for gene in self.report.genes_outside_bgcs or []:
            label = str((gene.annotations or {}).get(COREFINDER_ANNOTATION_KEY) or "")
            run = sequences.get(gene.scaffold)
            if not label or run is None:
                continue
            if run.method is None or split_method(run.method) is None:
                self._skip_no_method("corefinder_gene_role", gene.locus_tag)
                continue
            fact = _Fact("corefinder_gene_role", label, run.method, LEVELS["corefinder_gene_role"],
                         sources=[{"via": VIA_COREFINDER_CONSOLIDATION, "bgc": None, "corefinder_input": run.sequence_id,
                                   "scope": "sequence", "evidence_only": True}])
            if self._gene(None, gene.locus_tag, fact):
                labels.setdefault(label, set()).add(gene.locus_tag)
                routes[VIA_COREFINDER_CONSOLIDATION] = routes.get(VIA_COREFINDER_CONSOLIDATION, 0) + 1
                outside_labelled.add(gene.locus_tag)
        recorded = (self.report.metadata or {}).get("corefinder")
        recorded = recorded if isinstance(recorded, dict) else {}
        if labels or products:
            status = "ingested"
        elif recorded.get("status"):
            status = str(recorded["status"])  # a consolidation run that was skipped, failed or labelled nothing here
        elif COREFINDER in self.tools:
            status = "in the report, nothing on the scope"
        else:
            status = "not_run"
        if recorded.get("status") == "failed":
            self.notes.append(f"the consolidated report records a failed CoreFinder run: {recorded.get('error') or 'no message'}")
        summary: dict[str, Any] = {
            "status": status,
            "routes": dict(sorted(routes.items())),
            "labels": {label: len(tags) for label, tags in sorted(labels.items())},
            "genes_labelled": len({tag for tags in labels.values() for tag in tags}),
            "bgcs_with_a_product_class": len(products),
            "product_classes": dict(sorted((p, len(b)) for p, b in _invert(products).items())),
        }
        if sequences or recorded.get("scope") == "sequence":
            # CoreFinder's input was the whole Gene Prediction sequence (T614): the genes outside every BGC it labelled are counted apart
            summary["scope"] = "sequence"
            summary["genes_labelled_outside_bgcs"] = len(outside_labelled)
        if recorded:
            summary["consolidation_run"] = {
                k: recorded[k] for k in ("status", "scope", "reason", "error", "reused", "bgcs_enriched") if k in recorded
            }
        if summary["status"] == "not_run":
            summary["why"] = "the consolidated report records no CoreFinder label (corefinder was not part of this sample's BGC Mining)"
        return summary

    def _sequence_runs(self) -> dict[str, CorefinderSequenceRun]:
        """The Gene Prediction sequences CoreFinder ran on (T614: ``metadata.corefinder.sequences``, status ``ran``), by sequence id (the id of the record)."""
        recorded = (self.report.metadata or {}).get("corefinder")
        sequences = recorded.get("sequences") if isinstance(recorded, dict) else None
        runs = [CorefinderSequenceRun.model_validate(entry) for entry in sequences or [] if isinstance(entry, dict)]
        return {run.sequence_id: run for run in runs if run.status == "ran"}

    def _product(self, bgc: ConsolidatedBGC, product: str, method: str, source: dict[str, Any], products: dict[str, set[str]]) -> None:
        if not product:
            return
        self.bgcs.add(bgc.consolidated_id, _Fact("corefinder_product_class", product, method, LEVELS["corefinder_product_class"],
                                                 sources=[source]))
        products.setdefault(bgc.consolidated_id, set()).add(product)

    # -- the miners' core calls

    def core_calls(self) -> dict[str, Any]:
        ingested: dict[str, set[str]] = {}
        elsewhere: dict[str, set[str]] = {}
        not_read: dict[str, set[str]] = {}
        unrecorded: list[str] = []
        for bgc in self.report.bgcs:
            genes = {gene.locus_tag for gene in bgc.genes}
            for prediction in bgc.tool_predictions:
                if prediction.tool_name == FUNBGCEX and CORE_LABELS_KEY not in prediction.metadata:
                    unrecorded.append(f"{prediction.original_id} ({bgc.consolidated_id})")
                reader = CORE_CALL_READERS.get(prediction.tool_name)
                if reader is None:
                    called = [str(g) for g in prediction.metadata.get("core_genes") or []]
                    if prediction.tool_name in CORE_CALLS_READ_ELSEWHERE:
                        elsewhere.setdefault(prediction.tool_name, set()).update(g for g in called if g in genes)
                    elif any(g in genes for g in called):
                        not_read.setdefault(prediction.tool_name, set()).update(g for g in called if g in genes)
                    continue
                for tag, fact in reader(prediction):
                    if tag not in genes:
                        continue
                    if fact is None:
                        self._skip_no_method(f"miner_core_call:{prediction.tool_name}", tag)
                    elif self._gene(bgc, tag, fact):
                        ingested.setdefault(prediction.tool_name, set()).add(tag)
        for tool, tags in sorted(not_read.items()):
            self.notes.append(
                f"the consolidated report records core genes of {tool} ({', '.join(sorted(tags)[:10])}), which "
                "context_ingest has no reading for: not ingested"
            )
        summary: dict[str, Any] = {
            "ingested": {tool: sorted(tags) for tool, tags in sorted(ingested.items())},
            "read_by_another_annotator_or_not_a_call": {
                tool: {"why": CORE_CALLS_READ_ELSEWHERE[tool], "genes_on_the_scope": len(tags)}
                for tool, tags in sorted(elsewhere.items())
            },
            "not_read": {tool: sorted(tags) for tool, tags in sorted(not_read.items())},
        }
        if unrecorded:
            summary["funbgcex_core_calls_not_recorded"] = sorted(unrecorded)
            self.notes.append(
                f"the consolidated report records no per-gene core calls of FunBGCeX for {len(unrecorded)} prediction(s) "
                f"({', '.join(sorted(unrecorded)[:10])}): a report written before T327, whose core_genes hold FunBGCeX's "
                "class label, or a FunBGCeX run without its <genome>_analysis.csv (metadata.tool_runs['FunBGCeX'].notes "
                "says so); re-run the consolidation to ingest them"
            )
        return summary

    # -- starfish

    def _components_of(self, tag: str, family: str) -> list[Any]:
        """The Starship components (T628) of ``family`` whose gene is ``tag``, in component order (none for a report that records none)."""
        return [c for c in self.report.starship_components or [] if c.locus_tag == tag and c.family == family]

    def _component_qualifiers(self, tag: str, family: str) -> dict[str, Any]:
        """What a Starship row says of the component its gene is (T628, board decision 72): its id, family, state, the reasons in words, the domain coverage and the called lesions. Empty for a report
        that records no component for the gene. The state is evidence and a note of the gene's summary, never part of its name (D5)."""
        found = self._components_of(tag, family)
        if not found:
            return {}
        component = found[0]
        return {
            "component_id": component.component_id,
            "component_family": component.family,
            "component_state": component.state,
            "component_reasons": list(component.state_reasons),
            "component_domain_coverage": component.domain_coverage,
            "component_lesions": sorted({lesion.call for lesion in component.lesions if lesion.call}),
        }

    def starfish(self) -> dict[str, Any]:
        captains = list(self.report.starfish_captains)
        threshold = (self.report.metadata or {}).get("captain_max_distance_bp")
        scaffold_of: dict[str, set[str]] = {}
        bgc_of: dict[str, ConsolidatedBGC] = {}
        for bgc in self.report.bgcs:
            for gene in bgc.genes:
                scaffold_of.setdefault(gene.locus_tag, set()).add(bgc.scaffold)
                bgc_of.setdefault(gene.locus_tag, bgc)
        # the genes of a Gene Prediction sequence no BGC lists (T614) are annotated too, so a captain or a family gene among them gets its row (T628, board decision 72, D7)
        outside = {gene.locus_tag: gene for gene in self.report.genes_outside_bgcs or []}
        for tag, gene in outside.items():
            scaffold_of.setdefault(tag, set()).add(gene.scaffold)
        on_scope: list[str] = []
        on_outside: list[str] = []
        predicted: list[str] = []
        elsewhere: list[str] = []
        # With Gene Prediction's starfish run (T569, decision 36) an `existing` captain IS the Gene Prediction gene model: its coordinates are the gene's own and no metaeuk model was renamed.
        from_step_0 = (self.report.metadata or {}).get("starfish_from_step") == "gene_prediction"
        coord_source = (
            "Gene Prediction gene model"
            if from_step_0
            else "starfish (metaeuk's gene model, renamed to the input gene it overlaps)"
        )
        for captain in captains:
            if captain.gene_origin != "existing":
                predicted.append(captain.gene_id)
                continue
            if captain.gene_id not in bgc_of and captain.gene_id not in outside:
                elsewhere.append(captain.gene_id)
                continue
            if captain.contig not in scaffold_of[captain.gene_id]:
                self.notes.append(
                    f"starfish captain {captain.gene_id} is on {captain.contig}, the consolidated gene of that locus tag "
                    f"on {', '.join(sorted(scaffold_of[captain.gene_id]))}: no starship_captain row"
                )
                continue
            if split_method(captain.method) is None:
                self._skip_no_method("starship_captain", captain.gene_id)
                continue
            _tool, version = split_method(captain.method)
            fact = _Fact(
                "starship_captain",
                f"captain:{captain.captain_family or 'no_family_hit'}",
                captain.method,
                LEVELS["starship_captain"],
                feature_label=captain.captain_family,
                score=captain.family_bitscore,
                score_kind="bitscore",
                evalue=captain.family_evalue,
                database=(STARFISH_FAMILY_DB, f"starfish-{version}", "pinned") if captain.captain_family else None,
                qualifiers={
                    "captain_gene": captain.gene_id,
                    "contig": captain.contig,
                    "start": captain.start,
                    "end": captain.end,
                    "strand": captain.strand,
                    "coord_source": coord_source,
                    "gene_origin": captain.gene_origin,
                    "captain_family": captain.captain_family,
                    "scope": captain.scope,
                    "boundary_method": captain.boundary_method,
                    "captain_source": "starfish",
                    "policy": CAPTAIN_POLICY,
                    **self._component_qualifiers(captain.gene_id, "tyr"),
                },
            )
            if self._gene(bgc_of.get(captain.gene_id), captain.gene_id, fact):
                (on_scope if captain.gene_id in bgc_of else on_outside).append(captain.gene_id)
        # T621 (board decision 70, D-O5): a Gene Prediction captain-family gene whose Pfam call (or starfish profile) covers the model enough is a captain candidate too: a starship_captain
        # row of its own (source `pfam`, E3), so a candidate no starfish run called still gets the role (P5); both sources on one gene make E2 (reconciliation).
        floor = float(TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"])
        pfam_candidates: list[str] = []
        below_floor: list[str] = []
        for candidate in self.report.starship_captain_candidates:
            if candidate.source == "starfish":
                continue  # starfish's own row is the evidence (above)
            if candidate.locus_tag not in bgc_of and candidate.locus_tag not in outside:
                continue
            if candidate.domain_coverage is None or candidate.domain_coverage < floor:
                below_floor.append(candidate.locus_tag)
                continue
            if split_method(candidate.method) is None:
                self._skip_no_method("starship_captain", candidate.locus_tag)
                continue
            best = max(candidate.pfam_hits, key=lambda hit: float(hit.get("bit_score") or 0.0), default=None)
            _tool, version = split_method(candidate.method)  # type: ignore[misc]
            fact = _Fact(
                "starship_captain",
                f"captain:pfam:{candidate.profile or (best or {}).get('accession', 'domain')}",
                candidate.method,
                LEVELS["starship_captain"],
                feature_label=candidate.profile,
                score=(best or {}).get("bit_score"),
                score_kind="bitscore",
                database=("Pfam-A", candidate.pfam_release or version, "pinned"),
                qualifiers={
                    "captain_gene": candidate.locus_tag,
                    "captain_source": "pfam",
                    "step0_source": candidate.source,
                    "domain_coverage": candidate.domain_coverage,
                    "domain_coverage_floor": floor,
                    "pfam_hits": [f"{h.get('accession')}:{h.get('bit_score')}:{h.get('i_evalue')}" for h in candidate.pfam_hits],
                    "start": candidate.start,
                    "end": candidate.end,
                    "strand": candidate.strand,
                    "coord_source": "Gene Prediction gene model",
                    "policy": CAPTAIN_POLICY + "; a Pfam captain-family call is a candidate, never a captain call (T621)",
                    **self._component_qualifiers(candidate.locus_tag, "tyr"),
                },
            )
            if self._gene(bgc_of.get(candidate.locus_tag), candidate.locus_tag, fact):
                pfam_candidates.append(candidate.locus_tag)
        # T628 (board decision 72, D6, D7): a gene of one of starfish's other five families on the Gene Prediction sequence is Starship machinery too: a starship_family_gene row for each source that
        # calls it (a starfish profile; a Pfam entry of the family at a domain coverage of at least the same floor), E3, E2 when both agree (reconciliation); a remnant has no gene and no row
        family_genes: dict[str, list[str]] = {}
        family_below_floor: list[str] = []
        for component in self.report.starship_components or []:
            tag = component.locus_tag
            if component.family == "tyr" or tag is None or (tag not in bgc_of and tag not in outside):
                continue
            starfish_profiles = [p for p in component.profiles if p.source == "starfish"]
            pfam_profiles = [p for p in component.profiles if p.source == "pfam"]
            covered = component.domain_coverage is not None and component.domain_coverage >= floor
            if pfam_profiles and not covered and not starfish_profiles:
                family_below_floor.append(tag)
            calls = [(p, "starfish") for p in starfish_profiles[:1]] + ([(pfam_profiles[0], "pfam")] if pfam_profiles and covered else [])
            for profile, source in calls:
                if split_method(profile.method) is None:
                    self._skip_no_method("starship_family_gene", tag)
                    continue
                _tool, version = split_method(profile.method)  # type: ignore[misc]
                fact = _Fact(
                    "starship_family_gene",
                    f"{component.family}:{source}",
                    profile.method,
                    LEVELS["starship_family_gene"],
                    feature_label=profile.name,
                    score=profile.bitscore,
                    score_kind="bitscore",
                    evalue=profile.evalue,
                    database=(f"{component.family}.hmm", f"starfish-{version}", "pinned") if source == "starfish" else ("Pfam-A", version, "pinned"),
                    qualifiers={
                        "component_source": source,
                        "profile": profile.accession or profile.name,
                        "domain_coverage": component.domain_coverage,
                        "domain_coverage_floor": floor,
                        "start": component.start,
                        "end": component.end,
                        "strand": component.strand,
                        "coord_source": "Gene Prediction gene model",
                        "policy": CAPTAIN_POLICY,
                        **self._component_qualifiers(tag, component.family),
                    },
                )
                if self._gene(bgc_of.get(tag), tag, fact):
                    family_genes.setdefault(component.family, []).append(tag)
        near = 0
        for bgc in self.report.bgcs:
            proximity = bgc.mobilome.nearest_captain
            if proximity is None:
                continue
            if split_method(proximity.method) is None:
                self._skip_no_method("captain_proximity", bgc.consolidated_id)
                continue
            near += 1
            self.bgcs.add(
                bgc.consolidated_id,
                _Fact(
                    "captain_proximity",
                    f"captain:{proximity.gene_id}",
                    proximity.method,
                    LEVELS["captain_proximity"],
                    feature_label=proximity.captain_family,
                    qualifiers={
                        "captain_gene": proximity.gene_id,
                        "captain_family": proximity.captain_family,
                        "contig": proximity.contig,
                        "distance_bp": proximity.distance_bp,
                        "bgc_side": proximity.bgc_side,
                        "captain_strand": proximity.captain_strand,
                        "first_gene_id": proximity.first_gene_id,
                        "first_gene_strand": proximity.first_gene_strand,
                        "strand_relation": proximity.strand_relation,
                        "captain_max_distance_bp": threshold,
                        "boundary_method": "not_computed",
                        "computed_by": "BGC Mining's consolidation (consolidator.nearest_captain_proximity), read, never recomputed",
                        "policy": PROXIMITY_POLICY,
                    },
                ),
            )
        # the genes that have a machinery row (a captain, a Pfam captain candidate at the floor, a family gene): the cargo rows (T685) leave out these and the genes of every family locus
        self.machinery_with_row = {*on_scope, *on_outside, *pfam_candidates, *(tag for tags in family_genes.values() for tag in tags)}
        ran = STARFISH in self.tools or bool(captains) or bool(self.report.starship_captain_candidates) or bool(self.report.starship_components)
        summary: dict[str, Any] = {
            "starship_pfam_candidates": sorted(pfam_candidates),
            "starship_candidates_below_coverage_floor": {"floor": floor, "genes": sorted(below_floor)},
            "starship_family_genes": {family: sorted(set(tags)) for family, tags in sorted(family_genes.items())},
            "starship_family_genes_below_coverage_floor": {"floor": floor, "genes": sorted(set(family_below_floor))},
            "status": "ingested" if ran else "not_run",
            "captains": len(captains),
            "captains_on_scope_genes": sorted(on_scope),
            "captains_on_genes_outside_bgcs": sorted(on_outside),
            "captains_predicted_by_metaeuk": sorted(predicted),
            "captains_outside_every_bgc": sorted(elsewhere),  # a captain on a gene that is no gene of the scope (T628: a gene outside every BGC is a gene of the scope)
            "bgcs_with_a_captain_within_the_threshold": near,
            "captain_max_distance_bp": threshold,
        }
        if not ran:
            summary["why"] = "the consolidated report records no starfish run (starfish was not part of this sample's BGC Mining)"
        if predicted:
            summary["predicted_note"] = (
                "a captain metaeuk predicted is a gene model the input does not have, so it is no gene of a consolidated BGC "
                "(spec §1): no starship_captain row"
            )
        return summary

    # -- Starship cargo position (T685)

    def _machinery_genes(self, called: Sequence[Mapping[str, Any]]) -> dict[str, str]:
        """Every gene of the sample that is starfish machinery or sits on a machinery locus, with the first reason that holds: a starfish captain (``captain_call``), a Pfam captain-family
        candidate (``captain_family_domain``), a gene of one of the six family loci in any state and at any domain coverage (``family_component``) or another model overlapping such a locus
        (``other_model_on_family_locus``). A gene with family evidence below the coverage floor has no machinery row, and is no cargo either: a cargo row says the gene is not machinery."""
        found: dict[str, str] = {}
        for captain in (*called, *(c.model_dump(mode="json") for c in self.report.starfish_captains)):
            if captain.get("gene_origin") == "existing":
                found.setdefault(str(captain["gene_id"]), "captain_call")
        for candidate in self.report.starship_captain_candidates:
            found.setdefault(candidate.locus_tag, "captain_call" if candidate.source == "starfish" else "captain_family_domain")
        for component in self.report.starship_components or []:
            if component.locus_tag:
                found.setdefault(component.locus_tag, "family_component")
            for other in component.other_models:
                found.setdefault(other, "other_model_on_family_locus")
        return found

    def starship_cargo(self) -> dict[str, Any]:
        """The position of every gene that is not starfish machinery, and of every consolidated BGC, in the Starship element of a Gene Prediction input (``starship_cargo.py``).

        A genome input delimits no element (starfish needs empty insertion sites in other genomes): no row is written and the summary says why, so the absence of a row is never "not
        cargo". On a Gene Prediction input the input record is the element; the distances are to the record's ends and the rows say so. The rows are E5: a position, no role, no level."""
        reading = cargo.read_input_element(self.sample_dir, self.report.metadata, [c.model_dump(mode="json") for c in self.report.starfish_captains])
        self.cargo_parameters, self.cargo_inputs = dict(reading.cache_inputs), reading.inputs
        summary: dict[str, Any] = {"rule": cargo.GENE_METHOD, "bgc_rule": cargo.BGC_METHOD, "rule_version": cargo.RULE_VERSION, "input": reading.kind}
        element = reading.element
        if element is None:
            summary.update(status="not_assessable", why=reading.why_not)
            if reading.kind == cargo.STEP_0_KIND:  # a Gene Prediction input whose element cannot be read is a problem of the tree, not a property of the input
                self.notes.append(f"starship_cargo: {reading.why_not}")
            return summary
        captains = [dict(c) for c in reading.captains]
        machinery = self._machinery_genes(captains)
        genes: dict[str, tuple[Any, str]] = {}
        for bgc in self.report.bgcs:
            for gene in bgc.genes:
                genes.setdefault(gene.locus_tag, (gene, bgc.scaffold))
        for gene in self.report.genes_outside_bgcs or []:
            genes.setdefault(gene.locus_tag, (gene, gene.scaffold))
        label = f"position in Starship element {element.element_id}" + (f" ({element.family})" if element.family else "")
        excluded: dict[str, list[str]] = {}
        off_record: list[str] = []
        written = 0
        for tag in sorted(genes, key=lambda t: (genes[t][0].start, t)):
            gene, scaffold = genes[tag]
            if tag in machinery:
                excluded.setdefault(machinery[tag], []).append(tag)
                continue
            if scaffold != element.record_id:
                off_record.append(tag)
                continue
            fact = _Fact(
                "starship_cargo_position",
                f"cargo:{element.element_id}:{tag}",
                cargo.GENE_METHOD,
                LEVELS["starship_cargo_position"],
                feature_label=label,
                qualifiers=cargo.gene_qualifiers(element, scaffold, gene.start, gene.end, gene.strand, captains, reading.captains_from),
            )
            if self._gene(None, tag, fact):
                written += 1
        bgc_rows = 0
        off_element: list[str] = []
        whole: list[str] = []
        for bgc in self.report.bgcs:
            qualifiers = (
                cargo.bgc_qualifiers(element, bgc.consolidated_id, bgc.scaffold, bgc.max_start, bgc.max_end, bgc.whole_sequence is not None, captains, reading.captains_from)
                if bgc.scaffold == element.record_id
                else None
            )
            if qualifiers is None:
                off_element.append(bgc.consolidated_id)
                continue
            bgc_rows += 1
            if qualifiers["whole_sequence"]:
                whole.append(bgc.consolidated_id)
            self.bgcs.add(
                bgc.consolidated_id,
                _Fact("starship_cargo_bgc", f"cargo:{element.element_id}", cargo.BGC_METHOD, LEVELS["starship_cargo_bgc"], feature_label=label, qualifiers=qualifiers),
            )
        summary.update(
            status="ingested",
            element=cargo.element_summary(element),
            captains=len(captains),
            captains_from=reading.captains_from,
            cargo_genes=written,
            machinery_genes_left_out=dict(sorted((reason, sorted(tags)) for reason, tags in excluded.items())),
            machinery_evidence_without_a_machinery_row=sorted(set(machinery) & set(genes) - self.machinery_with_row),
            genes_off_the_input_record=sorted(off_record),
            bgc_rows=bgc_rows,
            whole_sequence_bgcs=sorted(whole),
            bgcs_off_the_element=sorted(off_element),
            policy=cargo.POSITION_POLICY,
        )
        if self.report.genes_outside_bgcs is None:
            summary["genes_outside_bgcs"] = "not recorded: this Gene Prediction report predates T614, so only the genes of the BGCs have a cargo row"
        return summary

    # -- BiG-SCAPE

    def bigscape(self) -> dict[str, Any]:
        from ..bigscape import staged_record_stem

        meta = (self.report.metadata or {}).get("bigscape")
        if not isinstance(meta, dict):
            return {
                "status": "not_run",
                "why": "the consolidated report records no BiG-SCAPE run (--skip-bigscape, or bigscape not in BGC Mining)",
            }
        if meta.get("status") != "completed":
            return {"status": meta.get("status") or "unknown", "why": meta.get("reason")}
        method = meta.get("method")
        if split_method(method) is None:
            self._skip_no_method("gcf_membership", "the BiG-SCAPE run")
            return {"status": "completed", "why": "the run records no method: no gcf_membership row"}
        if meta.get("gcf_reported") is False:
            # One genome (T451, decision 56): BiG-SCAPE's families hold the same locus seen by two tools, the consolidation wrote
            # no gcf_id, and a gcf_membership row would name such a family a gene cluster family
            return {
                "status": "completed",
                "method": method,
                "why": meta.get("gcf_reason") or "one genome: BiG-SCAPE's families are not gene cluster families, so no gcf_membership row",
            }
        members: dict[str, set[str]] = {}  # family -> consolidated BGCs with a record in it
        for bgc in self.report.bgcs:
            for prediction in bgc.tool_predictions:
                family = prediction.metadata.get("gcf_id")
                if family:
                    members.setdefault(str(family), set()).add(bgc.consolidated_id)
        edges = [edge for edge in meta.get("edges") or [] if isinstance(edge, dict)]
        families_on: dict[str, int] = {}
        without: list[str] = []
        unplaced = 0
        for bgc in self.report.bgcs:
            records: dict[str, list[dict[str, Any]]] = {}
            for prediction in bgc.tool_predictions:
                family = prediction.metadata.get("gcf_id")
                stem = staged_record_stem(prediction.tool_name, bgc.scaffold, prediction.original_id)
                if not family:
                    if prediction.tool_name != COREFINDER:  # CoreFinder's own run is not staged for BiG-SCAPE
                        unplaced += 1
                    continue
                records.setdefault(str(family), []).append(
                    {"tool": prediction.tool_name, "original_id": prediction.original_id, "record": stem}
                )
            if not records:
                without.append(bgc.consolidated_id)
            for family, recs in records.items():
                stems = {rec["record"] for rec in recs}
                linked = [
                    {key: edge.get(key) for key in ("source", "target", "distance", "jaccard", "adjacency", "dss", "bin",
                                                    "source_bgc", "target_bgc")}
                    for edge in edges
                    if edge.get("source") in stems or edge.get("target") in stems
                ]
                self.bgcs.add(
                    bgc.consolidated_id,
                    _Fact(
                        "gcf_membership",
                        family,
                        method,
                        LEVELS["gcf_membership"],
                        qualifiers={
                            "family": family,
                            "records": sorted(recs, key=lambda r: r["record"]),
                            "family_bgcs": sorted(members[family] - {bgc.consolidated_id}),
                            "consolidated_gcf": bgc.gcf_id == family,
                            "edges_below_cutoff": sorted(linked, key=lambda e: (str(e["source"]), str(e["target"]))),
                            **{key: meta.get(key) for key in ("run_label", "cutoff", "classify", "mix")},
                        },
                    ),
                )
                families_on[family] = families_on.get(family, 0) + 1
        return {
            "status": "completed",
            "method": method,
            **{key: meta.get(key) for key in ("run_label", "cutoff", "classify", "mix", "records_staged", "records_in_gcfs", "gcf_count")},
            "families_on_the_bgcs": dict(sorted(families_on.items())),
            "tool_predictions_without_a_family": unplaced,
            "bgcs_without_a_family": sorted(without),
        }

    # -- MIBiG and FunBGCs

    def mibig(self) -> dict[str, Any]:
        """The MIBiG hits: one ``mibig_hit`` row for each accession a tool prediction of the BGC ranked first and for the
        BGC's own top hit (T479, comparison row C16), each with the metrics, the one-to-one similarity and the eligibility the
        consolidation recorded beside antiSMASH's score (``consolidation.mibig_label``; read, never recomputed), and the
        BGC's ``known_cluster`` status (decision 56) in the summary: never a claim that a BGC is novel."""
        sources: dict[str, int] = {}
        without: list[str] = []
        by_status: dict[str, list[str]] = {name: [] for name in KNOWN_CLUSTER_STATUSES}
        unrecorded: list[str] = []
        labels: dict[str, int] = {}
        rows = 0
        data_version: str | None = None
        for bgc in self.report.bgcs:
            hit = bgc.mibig_top_hit
            if not isinstance(hit, dict) or not hit.get("accession"):
                without.append(bgc.consolidated_id)
                continue
            accession = str(hit["accession"])
            if is_funbgcs_accession(accession):  # a report written before T134; never a MIBiG hit
                self.notes.append(f"{bgc.consolidated_id}: mibig_top_hit holds the FunBGCs entry {accession}, not a MIBiG hit: no row")
                without.append(bgc.consolidated_id)
                continue
            data_version = data_version or (str(hit["data_version"]) if hit.get("data_version") else None)
            written = 0
            for rank_accession, ranked in self._hits_of(bgc, hit).items():
                top = rank_accession == accession
                chosen = hit if top else max((h for _, h in ranked), key=kcb_order)
                parts = split_method(chosen.get("method"))
                if parts is None:
                    self._skip_no_method("mibig_hit", bgc.consolidated_id)
                    continue
                qualifiers = {key: value for key, value in chosen.items() if key not in ("method", "data_version")}
                qualifiers["source"] = MIBIG_SOURCES.get(parts[0], parts[0])
                qualifiers["top_hit"] = top
                if ranked:
                    qualifiers["tool_predictions_ranked_first"] = sorted(original_id for original_id, _ in ranked)
                self.bgcs.add(
                    bgc.consolidated_id,
                    _Fact(
                        "mibig_hit",
                        f"{MIBIG_DB}:{rank_accession}",
                        chosen["method"],
                        LEVELS["mibig_hit"],
                        feature_label=str(chosen.get("description") or "") or None,
                        score=_float(chosen.get("similarity")),
                        score_kind="kcb_similarity_percent",
                        database=(MIBIG_DB, str(chosen.get("data_version") or "not recorded"), "live"),
                        qualifiers=qualifiers,
                    ),
                )
                written += 1
            if not written:
                continue
            rows += written
            top_parts = split_method(hit.get("method"))
            if top_parts is not None:
                sources[top_parts[0]] = sources.get(top_parts[0], 0) + 1
            status = hit.get("known_cluster")
            (by_status[status] if status in by_status else unrecorded).append(bgc.consolidated_id)
            label = hit.get("label_eligible")
            word = {True: "true", False: "false"}.get(label) if isinstance(label, bool) else (label if label == BORDERLINE else None)
            labels[word or "not_recorded"] = labels.get(word or "not_recorded", 0) + 1
        search = (self.report.metadata or {}).get("mibig_blast")
        search_status = search.get("status") if isinstance(search, dict) else None
        known: dict[str, Any] = {}
        # FunBGCeX's Similar BGC is a FunBGCs entry this rule does not judge: a BGC with one and no MIBiG hit is not told
        # "no qualifying match in FunBGCs"
        funbgcs_only = sorted(b.consolidated_id for b in self.report.bgcs if b.consolidated_id in without and b.funbgcs_similar_bgc is not None)
        without_any = [b for b in without if b not in funbgcs_only]
        if search_status == "skipped":
            reason = search.get("reason") or "the MIBiG search was skipped"
            known["not_assessed"] = {
                "bgcs": sorted(without),
                "why": f"{reason}: a BGC with no hit is not a BGC with no match (antiSMASH's own KnownClusterBlast hits, where the run has them, are rows)",
            }
        elif search_status is None:
            known["not_assessed"] = {
                "bgcs": sorted(without),
                "why": "the consolidated report records no MIBiG search (a report written before T431)",
            }
        else:
            by_status[KNOWN_CLUSTER_NONE] = sorted(without_any)
            if funbgcs_only:
                known["funbgcs_entry_only"] = {
                    "bgcs": funbgcs_only,
                    "why": "no MIBiG hit, and FunBGCeX names a FunBGCs entry (funbgcs_similar_bgc), which this rule does not judge: "
                    "no known_cluster status is given",
                }
        known.update(
            {
                status: {"bgcs": sorted(ids), "wording": known_cluster_wording(status, data_version=data_version)}
                for status, ids in by_status.items()
                if ids
            }
        )
        if unrecorded:
            known["not_recorded"] = {
                "bgcs": sorted(unrecorded),
                "why": "the top hit records no eligibility (a report written before T479): no known_cluster status is inferred",
            }
        return {
            "bgcs_with_a_hit": sum(sources.values()),
            "mibig_hit_rows": rows,
            "by_source": {MIBIG_SOURCES.get(tool, tool): count for tool, count in sorted(sources.items())},
            "bgcs_without_a_hit": sorted(without),
            "top_hit_label_eligible": dict(sorted(labels.items())),
            "known_cluster": known,
            "mibig_search": search_status or "not_recorded",
            "note": "a BGC's rows are its top MIBiG hit and the rank-1 hit of each tool prediction; a BGC with no hit is "
            "`no_reference_match` only when the report records that the MIBiG search ran",
        }

    @staticmethod
    def _hits_of(bgc: ConsolidatedBGC, top: dict[str, Any]) -> dict[str, list[tuple[str, dict[str, Any]]]]:
        """``{accession: [(tool prediction, its rank-1 hit)]}``: every MIBiG accession a tool prediction ranked first, and the
        BGC's top hit (with no prediction when the report does not record the ranking of the prediction it came from: an
        antiSMASH prediction of a report written before T479)."""
        out: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for prediction in bgc.tool_predictions:
            first = _ranked_first_hit(prediction)
            if first is not None and not is_funbgcs_accession(str(first["accession"])) and not pairs_no_gene_of_bgc(first):
                out.setdefault(str(first["accession"]), []).append((prediction.original_id, first))
        out.setdefault(str(top["accession"]), [])
        return out

    def funbgcs(self) -> dict[str, Any]:
        with_entry = 0
        for bgc in self.report.bgcs:
            entry = bgc.funbgcs_similar_bgc
            if entry is None:
                continue
            parts = split_method(entry.method)
            if parts is None:
                self._skip_no_method("funbgcs_similar_bgc", bgc.consolidated_id)
                continue
            self.bgcs.add(
                bgc.consolidated_id,
                _Fact(
                    "funbgcs_similar_bgc",
                    f"{FUNBGCS_DB}:{entry.accession}",
                    entry.method,
                    LEVELS["funbgcs_similar_bgc"],
                    feature_label=entry.description or None,
                    score=entry.similarity,
                    score_kind="funbgcex_similarity_score",
                    database=(FUNBGCS_DB, f"{parts[0]}-{parts[1]}", "pinned"),
                    qualifiers={
                        "accession": entry.accession,
                        "metabolite": entry.description,
                        "similarity_column": "Similarity score",
                        "not_mibig": "an entry of the FunBGCs database FunBGCeX ships (T134)",
                    },
                ),
            )
            with_entry += 1
        ran = FUNBGCEX in self.tools
        summary: dict[str, Any] = {"status": "ingested" if ran or with_entry else "not_run", "bgcs_with_an_entry": with_entry}
        if not (ran or with_entry):
            summary["why"] = "the consolidated report records no FunBGCeX run (funbgcex was not part of this sample's BGC Mining)"
        return summary

    # -- the whole

    def read(self) -> _Reading:
        summary: dict[str, Any] = {
            "corefinder": self.corefinder(),
            "core_calls": self.core_calls(),
            "bigscape": self.bigscape(),
            "mibig": self.mibig(),
            "funbgcs": self.funbgcs(),
            "starfish": self.starfish(),
            "starship_cargo": self.starship_cargo(),
        }
        if self.no_method:
            summary["not_written_without_a_method"] = {kind: sorted(where) for kind, where in sorted(self.no_method.items())}
            for kind, where in sorted(self.no_method.items()):
                self.notes.append(
                    f"{kind}: the consolidated report records it without a method on {', '.join(sorted(where)[:10])}: "
                    "no row (spec §3.3 rule 2)"
                )
        if self.no_key:
            summary["genes_without_a_sequence_key"] = {kind: sorted(tags) for kind, tags in sorted(self.no_key.items())}
        gene_rows, bgc_rows = self.genes.rows(), self.bgcs.rows()
        databases: dict[tuple[str, str], AnnotationDatabase] = {}
        for rows in (*gene_rows.values(), *bgc_rows.values()):
            for row in rows:
                if row["db_name"]:
                    source = "pinned" if row["qualifiers"].get("db_version_source") == "pinned" else "live"
                    databases.setdefault((row["db_name"], row["db_version"]), AnnotationDatabase(
                        name=row["db_name"], version=row["db_version"], version_source=source))
        return _Reading(
            gene_rows,
            bgc_rows,
            summary,
            self.notes,
            [databases[k] for k in sorted(databases)],
            {"starship_cargo": self.cargo_parameters} if self.cargo_parameters else {},
            self.cargo_inputs,
        )


def _ranked_first_hit(prediction: ToolEvidence) -> dict[str, Any] | None:
    """The hit ranked first for a tool prediction (``metadata.mibig_hits[0]``: FunSuite's search keeps its ranking, and since
    T479 an antiSMASH prediction keeps its rank-1 hit there too), or ``None``."""
    hits = prediction.metadata.get("mibig_hits")
    first = hits[0] if isinstance(hits, list) and hits else None
    return first if isinstance(first, dict) and first.get("accession") else None


def _ranked_first(prediction: ToolEvidence) -> str | None:
    """The accession ranked first for a tool prediction (``metadata.mibig_hits``)."""
    first = _ranked_first_hit(prediction)
    return str(first["accession"]) if first is not None else None


def _invert(by_bgc: Mapping[str, set[str]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for bgc, values in by_bgc.items():
        for value in values:
            out.setdefault(value, set()).add(bgc)
    return out


def _fbgm_core_calls(prediction: ToolEvidence) -> Iterable[tuple[str, _Fact | None]]:
    """f-BGM's ``putative_core_enzyme`` (gene -> its core-enzyme labels), one fact per gene and label."""
    if split_method(prediction.method) is None:
        for gene in prediction.metadata.get("putative_core_enzyme") or {}:
            yield str(gene), None
        return
    for gene, labels in sorted((prediction.metadata.get("putative_core_enzyme") or {}).items()):
        for label in labels or [prediction.raw_class]:
            yield str(gene), _Fact(
                "miner_core_call",
                f"{FBGM}:{label}",
                prediction.method,
                LEVELS[f"miner_core_call:{FBGM}"],
                feature_label=str(label),
                sources=[{"tool_prediction": prediction.original_id, "labels": list(labels or []),
                          "raw_class": prediction.raw_class}],
            )


def core_call_level(tool: str, label: str) -> str:
    """The level hint of a ``miner_core_call`` row of ``tool`` with ``label`` (spec §5; ``LEVELS``)."""
    return LEVELS.get(f"miner_core_call:{tool}:{label}") or LEVELS[f"miner_core_call:{tool}"]


def _funbgcex_core_calls(prediction: ToolEvidence) -> Iterable[tuple[str, _Fact | None]]:
    """FunBGCeX's per-protein core calls (T327): each gene of ``core_genes`` with each of its classes in ``core_labels``,
    one fact per gene and class. A report written before T327 has no ``core_labels`` (its ``core_genes`` hold the class
    label, no gene): nothing is read from it (:meth:`_Reader.core_calls` says so)."""
    labels_of = prediction.metadata.get(CORE_LABELS_KEY)
    if not isinstance(labels_of, dict):
        return
    for gene in prediction.metadata.get("core_genes") or []:
        labels = [str(label) for label in labels_of.get(gene) or []]
        if split_method(prediction.method) is None:
            yield str(gene), None
            continue
        for label in labels:
            yield str(gene), _Fact(
                "miner_core_call",
                f"{FUNBGCEX}:{label}",
                prediction.method,
                core_call_level(FUNBGCEX, label),
                feature_label=label,
                sources=[{"tool_prediction": prediction.original_id, "labels": labels, "raw_class": prediction.raw_class}],
            )


def _icsbgc_core_calls(prediction: ToolEvidence) -> Iterable[tuple[str, _Fact | None]]:
    """icsbgc's anchor gene (its PF05141 hit) and co-anchors, each with the anchor scan's own method."""
    core = [str(gene) for gene in prediction.metadata.get("core_genes") or []]
    co_anchors = {str(gene) for gene in prediction.metadata.get("co_anchor_locus_tags") or []}
    method = prediction.metadata.get("anchor_method")
    for gene in core:
        if split_method(method) is None:
            yield gene, None
            continue
        source = {"tool_prediction": prediction.original_id, "anchor": gene not in co_anchors}
        if gene not in co_anchors and prediction.metadata.get("anchor_evalue") is not None:
            source["anchor_evalue"] = prediction.metadata.get("anchor_evalue")
        yield gene, _Fact(
            "miner_core_call",
            f"{ICSBGC}:{prediction.raw_class}",
            method,
            LEVELS[f"miner_core_call:{ICSBGC}"],
            feature_label=prediction.raw_class,
            sources=[source],
        )


#: The miners whose per-gene core calls this annotator reads from the report (spec §4.1 ``miner_core_call``, T269).
CORE_CALL_READERS: dict[str, Callable[[ToolEvidence], Iterable[tuple[str, _Fact | None]]]] = {
    FBGM: _fbgm_core_calls,
    ICSBGC: _icsbgc_core_calls,
    FUNBGCEX: _funbgcex_core_calls,
}


def read_context(report: ConsolidatedSampleReport, proteins: Mapping[str, ProteinInput], sample_dir: Path | None = None) -> _Reading:
    """The rows and the summary of the consolidated ``report`` for the scope's ``proteins`` (by sequence key). ``sample_dir`` is the results tree, read only for the element of a Gene Prediction input (T685)."""
    return _Reader(report, proteins, sample_dir).read()


def _rows_summary(reading: _Reading, proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    by_type: dict[str, dict[str, Any]] = {}
    genes: dict[str, set[str]] = {}
    for key, rows in reading.gene_rows.items():
        for row in rows:
            entry = by_type.setdefault(row["feature_type"], {"gene_rows": 0})
            entry["gene_rows"] += len(proteins[key].locus_tags)
            genes.setdefault(row["feature_type"], set()).update(proteins[key].locus_tags)
    for feature_type, tags in genes.items():
        by_type[feature_type]["genes"] = len(tags)
    for bgc_id, rows in reading.bgc_rows.items():
        for row in rows:
            entry = by_type.setdefault(row["feature_type"], {"bgc_rows": 0, "bgcs": set()})
            entry["bgc_rows"] = entry.get("bgc_rows", 0) + 1
            entry.setdefault("bgcs", set()).add(bgc_id)
    for entry in by_type.values():
        if "bgcs" in entry:
            entry["bgcs"] = len(entry["bgcs"])
    return dict(sorted(by_type.items()))


@register_annotator
class ContextIngest(Annotator):
    """``context_ingest`` (T269, spec §8, §13): the BGC Mining context the consolidated report records, as evidence rows.
    Runs no tool: :meth:`describe` reads the report once (its sha256 is in the cache key); :meth:`annotate` and
    :meth:`annotate_bgcs` hand out the rows."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = ()  # reads the consolidated report only; nothing to verify at pre-flight
    # Every source is optional and the consolidated report, which the bgc_annotate rule already waits for, holds them
    # all: no BGC Mining tool is required, so a run whose BGC Mining lacks one ingests what exists (spec §13).
    reads_bgc_mining_tools = ()
    chunk_size = 1_000_000  # a lookup: every protein in one chunk
    cpus_per_chunk = 1
    bgc_rows = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reading: _Reading | None = None

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        path = context.consolidated_report
        try:
            report = ConsolidatedSampleReport.model_validate(read_report(path))
        except ValueError as exc:  # ReportInputError and pydantic's ValidationError are ValueErrors
            raise ContextReportUnusable(f"{path} is not a BGC Mining report: {exc}") from exc
        reading = read_context(report, context.proteins, context.sample_dir)
        with self._lock:
            self._reading = reading
        summary = {
            "consolidated_report": _tree_path(path, context.sample_dir),
            "tools_detected": sorted(report.tools_detected),
            "sources": reading.summary,
            "rows_by_feature_type": _rows_summary(reading, context.proteins),
        }
        rows = summary["rows_by_feature_type"]
        per_type = ", ".join(f"{kind}: {entry.get('gene_rows', entry.get('bgc_rows', 0))}" for kind, entry in rows.items())
        context.log(
            f"{ANNOTATOR}: {sum(e.get('gene_rows', 0) for e in rows.values())} gene row(s) and "
            f"{sum(e.get('bgc_rows', 0) for e in rows.values())} BGC row(s) from the consolidated report "
            f"({per_type or 'none'})"
        )
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=tuple(reading.databases),
            parameters={
                "consolidated_report_sha256": _sha256_file(path),
                "ingest_version": INGEST_VERSION,
                "funsuite_version": FUNSUITE_VERSION,
                **reading.parameters,
            },
            command=(),
            inputs=(_tree_path(path, context.sample_dir), *reading.inputs),
            notes=tuple(reading.notes),
            summary=summary,
        )

    def _rows(self) -> _Reading:
        with self._lock:
            if self._reading is None:
                raise RuntimeError("describe() reads the report before any chunk")
            return self._reading

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        reading = self._rows()
        return {protein.seq_key: list(reading.gene_rows.get(protein.seq_key, [])) for protein in proteins}

    def annotate_bgcs(self, bgcs: Sequence[BgcInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        reading = self._rows()
        return {bgc.bgc_id: list(reading.bgc_rows.get(bgc.bgc_id, [])) for bgc in bgcs}
