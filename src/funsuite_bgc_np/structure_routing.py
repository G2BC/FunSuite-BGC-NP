"""Chemical Structure structure routing: core classes, gates G1 to G6 and the roll-up to the locus (T228).

``docs/chemical_structure_routing.md`` (the approved design, decisions D1 to D18) and
``docs/chemical_structure_routing_mapping.md`` (the approved label mapping, in code as :mod:`routing_mapping`) say what
this module computes. It turns the per-core evidence of T227 (:class:`~funsuite_bgc_np.consolidation.models.CoreEvidence`)
into a **route** for every core protein and one for the BGC:

* ``A_ASSEMBLE`` (assemble a backbone), ``A_PARTIAL`` (building blocks only), ``B_HOMOLOGY`` (closest reference),
  ``B_CLASS`` (class only), ``REVIEW`` (evidence missing, a tool disagrees or a gate failed), ``SKIP`` (no core).

The functions are **pure**: they read their arguments, open no file, run no tool, reach no network and download
nothing, and the same inputs give the same :class:`RoutingResult` (the result does not depend on the order of the
cores). The orchestrator (:mod:`funsuite_bgc_np.chemical_structure`) calls :func:`route_locus` and, since T233,
**the route drives the engines**: :func:`plan_engines` turns a result into what runs (RAIChU only for an ``A_ASSEMBLE``
locus, the A-domain predictors' calls recorded for an ``A_ASSEMBLE`` locus, for the NRPS-like cores of an ``A_PARTIAL``
one and (T237) for the NRPS module of a fused PKS-NRPS core of a ``B_HOMOLOGY`` one, the RiPP precursor hunter for an
``A_PARTIAL`` RiPP, nothing for the other routes), :func:`tractability_tier_for`
derives the alias ``tractability_tier`` from the locus route (kept until the next minor version), and
:func:`bypass_reason` / :func:`iterative_pks_evidence` word the ``metadata`` of a record that holds no structure from the
route's own evidence. :func:`explains_route` / :func:`explaining_reasons` are the one statement of which reasons explain a
route; :func:`bypass_reason` joins them and :func:`deciding_reason` (T240) picks the first, which Chemical Classification and Bioactivity & Properties carry.
Everything the route says is FunSuite's reading of the tools' records (``funsuite-heuristic:structure-routing``), never an
upstream tool's.

What it does, in order:

1. **Class of each protein** (:func:`classify_core`). Every label of every routing tool (antiSMASH rule, FunBGCeX
   class, f-BGM family) is looked up in the approved mapping; a label with no row is ``REVIEW`` with
   ``unclassified_label`` (never a guessed class, never a failed run). The union rule: a protein named by any tool is
   routed, and another tool's silence is no conflict. A specific PKS class replaces ``PKS_T1_UNRESOLVED``; a protein with
   a PKS and an NRPS class is one fused PKS-NRPS (``PKS_NRPS_FUSED``: ``B_HOMOLOGY``, its NRPS module an ``A_PARTIAL``
   contribution); an NRPS call against an NRPS-like call on one protein is settled by the domain order (``tool_disagreement``)
   and is ``REVIEW`` only where there is none (``tools_disagree``); a protein that only antiSMASH's ``NRP-metallophore``
   rule named, with no A or C domain, is a siderophore-enzyme *component*, not a core.
2. **Gates G1 to G6 on the NRPS assembly line** (:func:`evaluate_nrps_group`): all ``NRPS_MODULAR`` proteins of a locus are
   one group. G1 least ``min_at_modules`` A-T modules (initiation module counted; antiSMASH ``aSModule`` and FunBGCeX
   domain order, ``REVIEW`` where they disagree); G2 catalytic integrity (``not_assessed`` for an NRPS, recorded, never
   gating); G3 iterative signature (the ``NRP-metallophore`` label, an active MIBiG accession of table G3a whose hit holds the
   core's own locus tag, a FunBGCs id of table G3b); G4 no contig edge and an antiSMASH region; G5 every A domain has a
   call from any predictor; G6 a CoreFinder product class that no routed class of the locus matches is a conflict. A group
   that fails G3 is ``B_HOMOLOGY`` whatever else failed (the other codes are recorded); any other failure is ``REVIEW``; all
   pass: ``A_ASSEMBLE``.
3. **Roll-up** (:func:`route_locus`): the locus takes the first of ``REVIEW``, ``B_CLASS``, ``B_HOMOLOGY``, ``A_PARTIAL``,
   ``A_ASSEMBLE`` that a scaffold-forming contribution has; non-scaffold classes (DMATS, tailoring prenyltransferase,
   prenyl diphosphate synthase, primary-metabolism rules) are left out whenever a scaffold-forming core exists and, alone,
   give the locus their own route (``REVIEW`` > ``B_CLASS`` > ``SKIP`` where several kinds meet); no core at all is ``SKIP``.
   ``mixed_locus`` is true when the scaffold-forming cores' routes differ.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from . import routing_mapping as mapping
from .consolidation.models import (
    ANALOG_SOURCE_FUNBGCS,
    ANALOG_SOURCE_MIBIG,
    COREFINDER_INPUT_SCOPES,
    SIMILARITY_BASIS_FUNBGCEX,
    SIMILARITY_BASIS_KCB,
    ADomainFeature,
    AnalogHit,
    CoreEvidence,
    FunbgcsSimilarBgc,
    IterativePksEvidence,
    RouteContribution,
    RouteReason,
    TierAStructurePrediction,
    ToolEvidence,
    heuristic_method,
    is_funbgcs_accession,
)
from .consolidation.mibig_label import label_allows, label_refusal
from .defaults import TOOL_DEFAULTS

#: ``route_method`` of every route field: FunSuite's reading of the tools' records, not an upstream tool's.
ROUTE_METHOD = heuristic_method("structure-routing")

A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP = mapping.ROUTES

#: The two values of the derived alias ``tractability_tier`` (decision D3, kept until the next minor version, 0.2.0).
TIER_A, TIER_BYPASSED = "Tier A", "Bypassed"
#: ``structure_source`` of a record: where ``predicted_structure_smiles`` came from (decision D4: no homology transfer).
STRUCTURE_ASSEMBLED, STRUCTURE_NONE = "assembled", "none"

#: ``structure_scope`` (T454): what a predicted structure is. ``TAILORING_MODELLED`` is the one statement behind every ``tailoring_modelled: false`` of a record; ``SCOPE_METHOD`` labels
#: the scope FunSuite derives from it (``TierAStructurePrediction.structure_scope_method``).
TAILORING_MODELLED = False
SCOPE_CORE_SCAFFOLD, SCOPE_TAILORED_PRODUCT = "core_scaffold", "tailored_product"
SCOPE_METHOD = heuristic_method("structure-scope")
#: What a person reads for each scope (the web's chip and the CLI's line; ``web/src/utils/structureCompleteness.ts`` mirrors both and ``web/src/tests/structureScope.test.mjs`` compares them): the label, and
#: what the structure is. "Complete" says only that the SMILES has no wildcard atom; these words say what is drawn.
SCOPE_WORDS: dict[str, str] = {SCOPE_CORE_SCAFFOLD: "Core scaffold", SCOPE_TAILORED_PRODUCT: "Tailored product"}
SCOPE_MEANINGS: dict[str, str] = {
    SCOPE_CORE_SCAFFOLD: "the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite",
    SCOPE_TAILORED_PRODUCT: "a predicted product whose tailoring reactions were modelled",
}


def scope_words(scopes: Iterable[str | None], subject: str) -> str | None:
    """The one line a command prints about the scope of the records it wrote (T454), or ``None`` when none is a core scaffold. ``subject`` is ``structures`` (Chemical Structure),
    ``classes`` (Chemical Classification) or ``values`` (Bioactivity & Properties). It counts the scope the records carry and infers none."""
    count = sum(1 for scope in scopes if scope == SCOPE_CORE_SCAFFOLD)
    if not count:
        return None
    meaning, tag = SCOPE_MEANINGS[SCOPE_CORE_SCAFFOLD], "(structure_scope: core_scaffold)"
    if subject == "structures":
        return f"{count} structure(s) are {meaning} {tag}."
    return f"The {subject} of {count} record(s) are those of {meaning} {tag}."

#: Which route outranks which where several meet (decision D5: ``REVIEW`` > ``B_CLASS`` > ``B_HOMOLOGY`` > ``A_PARTIAL`` >
#: ``A_ASSEMBLE``; ``SKIP`` is below all of them, so that non-scaffold cores combine as ``REVIEW`` > ``B_CLASS`` > ``SKIP``).
ROLL_UP_ORDER = (REVIEW, B_CLASS, B_HOMOLOGY, A_PARTIAL, A_ASSEMBLE, SKIP)
_RANK = {route: len(ROLL_UP_ORDER) - position for position, route in enumerate(ROLL_UP_ORDER)}

# --- reason codes (documented in docs/data_dictionary.md; a code may carry a detail after a colon) -------------------
NO_CORE_ENZYME = "no_core_enzyme"
CLASS_ROUTE = "class_route"
CLASS_VOTE_NOTED = "class_vote_noted"
CLASS_VOTE_CONFLICT = "class_vote_conflict"  # G6
MODULE_COUNT_BELOW_MIN = "module_count_below_min"  # G1
MODULE_COUNT_SOURCES_DISAGREE = "module_count_sources_disagree"  # G1
NO_MODULE_EVIDENCE = "no_module_evidence"  # G1
INTEGRITY_NOT_ASSESSED = "integrity_not_assessed"  # G2
ITERATIVE_NRPS_SIGNATURE = "iterative_nrps_signature"  # G3, + ":label:<label>" / ":accession:<bare id>" / ":funbgcs:<id>"
ITERATIVE_RISK_UNKNOWN = "iterative_risk_unknown"  # G3, no match
CONTIG_EDGE = "contig_edge"  # G4
NO_ANTISMASH_REGION = "no_antismash_region"  # G4
A_DOMAIN_UNCALLED = "a_domain_uncalled"  # G5
TAILORING_NOT_MODELLED = "tailoring_not_modelled"
TOOLS_DISAGREE = "tools_disagree"  # + ":<labels>"
TOOL_DISAGREEMENT = "tool_disagreement"
UNCLASSIFIED_LABEL = "unclassified_label"  # + ":<tool>:<label>"
EVIDENCE_MISSING = "evidence_missing"  # + ":<file>"
NO_PRECURSOR_ORF = "no_precursor_orf"
EXCLUDED_FROM_ROLL_UP = "excluded_from_roll_up"
METALLOPHORE_COMPONENT = "metallophore_component"
COMPONENT_WITHOUT_CORE = "component_without_core"
NO_SCAFFOLD_FORMING_CORE = "no_scaffold_forming_core"
BACTERIAL_TYPE_PROFILE = "bacterial_type_profile"
LONE_TAILORING_PRENYLTRANSFERASE = "lone_tailoring_prenyltransferase"

#: The classes whose lone core is ``REVIEW`` for a reason a reader should see (everything else says ``class_route``).
_REVIEW_CODES = {
    "NRPS_BACTERIAL_TYPE": BACTERIAL_TYPE_PROFILE,
    "PKS_BACTERIAL_TYPE": BACTERIAL_TYPE_PROFILE,
    "RIPP_BACTERIAL_TYPE": BACTERIAL_TYPE_PROFILE,
    "OTHER_BACTERIAL_TYPE": BACTERIAL_TYPE_PROFILE,
    "PT_TAILORING": LONE_TAILORING_PRENYLTRANSFERASE,
}

# Class names the logic below refers to (all are rows of the approved mapping; a test checks it).
NRPS_MODULAR, NRPS_LIKE, NRPS_ITERATIVE = "NRPS_MODULAR", "NRPS_LIKE", "NRPS_ITERATIVE"
PKS_NRPS_FUSED, RIPP_FUNGAL, OTHER = "PKS_NRPS_FUSED", "RIPP_FUNGAL", "OTHER"
_PKS_SPECIFIC = ("PKS_HR", "PKS_NR", "PKS_PR")
_PKS_CLASSES = (*_PKS_SPECIFIC, "PKS_T1_UNRESOLVED", PKS_NRPS_FUSED)

#: FunBGCeX's own label for the precursor ORF of a fungal RiPP (mapping FB-26): the label *is* the precursor.
PRECURSOR_LABEL = (mapping.TOOL_FUNBGCEX, "RiPP PP")

#: Domain names that make a condensation (C) or an adenylation (A) domain, as each tool writes them.
_FUNBGCEX_C, _FUNBGCEX_A = frozenset({"C", "CT"}), frozenset({"A"})
_ANTISMASH_C_PREFIXES = ("Condensation", "Cglyc", "CXglyc", "Heterocyclization")
_ANTISMASH_A = frozenset({"AMP-binding", "A-OX"})

#: A substrate that is no call (a placeholder some producers write).
_NOT_A_CALL = frozenset({"", "X", "Unknown", "Unassigned"})


@dataclass(frozen=True)
class RoutingParameters:
    """The two constants of ``TOOL_DEFAULTS["structure_routing"]`` (no command-line option, decision item 8)."""

    min_at_modules: int
    assembly_cap: int

    @classmethod
    def from_defaults(cls) -> RoutingParameters:
        """The values in force: read from the table when asked, never at import."""
        section = TOOL_DEFAULTS["structure_routing"]
        return cls(min_at_modules=int(section["min_at_modules"]), assembly_cap=int(section["assembly_cap"]))


@dataclass
class RoutingInputs:
    """What the routing reads for one BGC.

    ``cores`` is the T227 evidence (``TierAStructurePrediction.cores``). ``a_domains`` is called only when gate G5 has to
    be evaluated (the group passed G1, G3, G4 and G6): the A domains with their calls, from the record when it has them,
    else computed by the orchestrator without recording them. ``mibig_top_hit`` and ``funbgcs_similar_bgc`` are the BGC's
    (a report older than T134 may hold a FunBGCs id in ``mibig_top_hit``), ``class_votes`` the CoreFinder product classes
    (votes, decision D10), ``evidence_problem_files`` the evidence files that were there and could not be read.
    """

    cores: Sequence[CoreEvidence]
    mibig_top_hit: Mapping[str, Any] | None = None
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None = None
    class_votes: Sequence[str] = ()
    evidence_problem_files: Sequence[str] = ()
    a_domains: Callable[[], Sequence[ADomainFeature]] = lambda: ()
    parameters: RoutingParameters = field(default_factory=RoutingParameters.from_defaults)


@dataclass(frozen=True)
class UnclassifiedLabel:
    """A label of a routing tool that the approved mapping has no row for (a newer tool version, a typo)."""

    locus_tag: str
    tool: str
    label: str


@dataclass
class RoutingResult:
    """The route of one BGC: the locus route and its reasons, ``mixed_locus`` and the routed copy of every core."""

    structure_route: str
    route_reasons: list[RouteReason]
    mixed_locus: bool
    cores: list[CoreEvidence]
    unclassified: list[UnclassifiedLabel] = field(default_factory=list)
    #: The proteins MASPR may be asked about (design 5.2): the NRPS assembly line when it passed G1, G3, G4 and G6, the
    #: NRPS-like cores of an ``A_PARTIAL`` locus and the fused PKS-NRPS cores of a ``B_HOMOLOGY`` locus (their NRPS module,
    #: T237). Never a core of another route.
    maspr_loci: list[str] = field(default_factory=list)


@dataclass
class CoreClassification:
    """What :func:`classify_core` made of one protein, before any gate.

    ``classes`` are the canonical class names the protein resolved to (empty for a *component*), ``component`` is true
    for a siderophore enzyme that only the ``NRP-metallophore`` rule named, ``unresolved`` for an NRPS-against-NRPS-like
    disagreement with no domain order to settle it, ``reasons`` the facts the classification itself recorded.
    """

    core: CoreEvidence
    classes: list[str] = field(default_factory=list)
    component: bool = False
    unresolved: bool = False
    reasons: list[RouteReason] = field(default_factory=list)
    unclassified: list[UnclassifiedLabel] = field(default_factory=list)


@dataclass
class GroupOutcome:
    """The NRPS assembly line of a locus after gates G1 to G6 (:func:`evaluate_nrps_group`)."""

    route: str
    iterative_risk: str
    reasons: list[RouteReason]
    reached_g5: bool = False  # G1, G3, G4 and G6 passed, so the A-domain calls were read (and MASPR may be asked, design 5.2)


# =====================================================================================================================
# 1. The class of each protein
# =====================================================================================================================


def _reason(code: str, message: str, *, gate: str | None = None, core: str | None = None) -> RouteReason:
    return RouteReason(code=code, gate=gate, core=core, message=message)


def _labels_text(core: CoreEvidence) -> str:
    return ", ".join(f"{label.tool} {label.label}" for label in core.source_labels) or "no label"


def architecture_flags(core: CoreEvidence) -> tuple[bool, bool, bool]:
    """``(has_domain_order, has_condensation, has_adenylation)`` of the protein's domain architecture.

    The architecture is antiSMASH's ``aSDomain`` list and FunBGCeX's domain order (:class:`CoreDomain`, T227); either
    source is a domain order. Condensation: FunBGCeX ``C`` / ``CT``, antiSMASH ``Condensation*`` / ``Cglyc`` /
    ``CXglyc`` / ``Heterocyclization``. Adenylation: FunBGCeX ``A``, antiSMASH ``AMP-binding`` / ``A-OX``.
    """
    has_c = has_a = False
    for domain in core.domain_architecture:
        if domain.source == mapping.TOOL_FUNBGCEX:
            has_c = has_c or domain.name in _FUNBGCEX_C
            has_a = has_a or domain.name in _FUNBGCEX_A
        else:
            has_c = has_c or domain.name.startswith(_ANTISMASH_C_PREFIXES)
            has_a = has_a or domain.name in _ANTISMASH_A
    return bool(core.domain_architecture), has_c, has_a


def classify_core(core: CoreEvidence) -> CoreClassification:
    """Resolve the labels of one protein to its canonical classes (union rule, then the mapping's refinements).

    Pure: the result depends on the protein's ``source_labels`` and domain architecture only.
    """
    result = CoreClassification(core)
    classes: list[str] = []
    nrps_by_other_label = False
    metallophore = False
    for label in core.source_labels:
        row = mapping.classify_label(label.tool, label.label)
        if row is None:
            result.unclassified.append(UnclassifiedLabel(core.locus_tag, label.tool, label.label))
            result.reasons.append(
                _reason(
                    f"{UNCLASSIFIED_LABEL}:{label.tool}:{label.label}",
                    f"{label.tool} wrote {label.label!r}, which the approved mapping has no row for; the core needs review "
                    "(a newer tool version adds labels: the mapping is extended by a card, never guessed)",
                    core=core.locus_tag,
                )
            )
            continue
        if (row.tool, row.label) in mapping.G3_LABEL_NOMINATORS:
            metallophore = True
        else:
            nrps_by_other_label = nrps_by_other_label or any(name in (NRPS_MODULAR, NRPS_LIKE) for name in row.classes)
        for name in row.classes:
            if name not in classes:
                classes.append(name)

    # A siderophore enzyme only the NRP-metallophore rule named (no A or C domain) is a pathway component, not a core.
    _, has_c, has_a = architecture_flags(core)
    if metallophore and not nrps_by_other_label and not (has_c or has_a) and NRPS_MODULAR in classes:
        classes.remove(NRPS_MODULAR)
        if not classes and not result.unclassified:
            result.component = True
            result.reasons.append(
                _reason(
                    METALLOPHORE_COMPONENT,
                    "antiSMASH's NRP-metallophore rule named this protein, which has no adenylation or condensation domain: "
                    "a siderophore-pathway component, not a core enzyme; it takes no route",
                    core=core.locus_tag,
                )
            )

    # DP-01: a specific PKS class replaces the unresolved one (the route is the same).
    if any(name in classes for name in _PKS_SPECIFIC) and "PKS_T1_UNRESOLVED" in classes:
        classes.remove("PKS_T1_UNRESOLVED")

    # DP-04: KS and A domains on one protein: one fused PKS-NRPS.
    if any(name in classes for name in _PKS_CLASSES) and any(name in classes for name in (NRPS_MODULAR, NRPS_LIKE)):
        position = min(classes.index(name) for name in classes if name in _PKS_CLASSES or name in (NRPS_MODULAR, NRPS_LIKE))
        classes = [name for name in classes if name not in _PKS_CLASSES and name not in (NRPS_MODULAR, NRPS_LIKE)]
        classes.insert(min(position, len(classes)), PKS_NRPS_FUSED)

    # DP-05: the same protein called an NRPS and an NRPS-like enzyme: the domain order decides.
    if NRPS_MODULAR in classes and NRPS_LIKE in classes:
        has_order, has_c, _ = architecture_flags(core)
        labels = _labels_text(core)
        if has_order:
            chosen = NRPS_MODULAR if has_c else NRPS_LIKE
            classes.remove(NRPS_LIKE if chosen == NRPS_MODULAR else NRPS_MODULAR)
            result.reasons.append(
                _reason(
                    TOOL_DISAGREEMENT,
                    f"the tools disagree on this protein ({labels}); its domain order "
                    f"{'has' if has_c else 'has no'} condensation domain, so it is {chosen}",
                    core=core.locus_tag,
                )
            )
        else:
            result.unresolved = True
            result.reasons.append(
                _reason(
                    f"{TOOLS_DISAGREE}:{labels}",
                    f"the tools call this protein both an NRPS and an NRPS-like enzyme ({labels}) and no domain order "
                    "settles it",
                    core=core.locus_tag,
                )
            )

    if not core.source_labels:
        # The harvest nominates a core by a label, so this cannot come from it; a core nobody named is not hidden.
        result.unclassified.append(UnclassifiedLabel(core.locus_tag, "", ""))
        result.reasons.append(
            _reason(f"{UNCLASSIFIED_LABEL}:none", "no routing tool's label names this protein as a core", core=core.locus_tag)
        )
    if result.unclassified:
        classes.append(OTHER)
    result.classes = classes
    return result


# =====================================================================================================================
# 2. Gates G1 to G6 on the NRPS assembly line
# =====================================================================================================================

#: CoreFinder product class -> the canonical classes that count as its counterpart (mapping SG-01); ``Other`` never conflicts.
_VOTE_COUNTERPARTS: dict[str, Callable[[str], bool]] = {
    "nrp": lambda name: name.startswith("NRPS_") or name == "CDPS",
    "polyketide": lambda name: name.startswith("PKS_"),
    "terpene": lambda name: name.startswith("TERPENE_"),
    "ripp": lambda name: name.startswith("RIPP_"),
    "alkaloid": lambda name: name in ("INDOLE_DMATS", "ICS") or name.startswith("NRPS_"),
    "saccharide": lambda name: name == "OTHER_BACTERIAL_TYPE",
}


def corefinder_votes(tool_predictions: Sequence[ToolEvidence]) -> list[str]:
    """The CoreFinder product classes of a BGC, each once, as written (``Alkaloid``, ``NRP``, ``Other``, ``Polyketide`` ...).

    A CoreFinder entry that is the answer for a whole Gene Prediction (Step 0) sequence (``metadata.scope`` ``whole_sequence``, T614) or for a window of a long one
    (``window``, T637) casts no vote: it is the class of an input that holds loci of other classes, so it cannot contradict the core of one locus (gate G6 would send an
    NRPS locus of a Starship that also carries a PKS locus to ``REVIEW``). A genome input's entry, CoreFinder's answer for the BGC's own cluster, votes as it always did.
    """
    votes: list[str] = []
    for evidence in tool_predictions:
        if re.sub(r"[^a-z0-9]", "", evidence.tool_name.lower()) != "corefinder":
            continue
        if evidence.metadata.get("scope") in COREFINDER_INPUT_SCOPES:
            continue
        for part in re.split(r"[,;]", evidence.raw_class or ""):
            vote = part.strip()
            if vote and vote not in votes:
                votes.append(vote)
    return votes


def conflicting_votes(votes: Sequence[str], locus_classes: Sequence[str]) -> list[str]:
    """The votes with no counterpart among ``locus_classes`` (gate G6, decision D10). ``Other`` and a class the table
    does not know never conflict."""
    out: list[str] = []
    for vote in votes:
        counterpart = _VOTE_COUNTERPARTS.get(vote.strip().lower())
        if counterpart is not None and not any(counterpart(name) for name in locus_classes) and vote not in out:
            out.append(vote)
    return out


@dataclass(frozen=True)
class IterativeNominator:
    """One reason gate G3 fails: ``kind`` is ``label``, ``accession`` or ``funbgcs``, ``detail`` the label, the bare MIBiG
    accession or the FunBGCs id, ``message`` the sentence a reader sees."""

    kind: str
    detail: str
    message: str

    @property
    def code(self) -> str:
        return f"{ITERATIVE_NRPS_SIGNATURE}:{self.kind}:{self.detail}"


def _g3_accession_match(group_tags: Sequence[str], mibig_top_hit: Mapping[str, Any] | None) -> tuple[str, str, list[str]] | None:
    """The MIBiG top hit when it is an **active** entry of table G3a and holds a core of the group: ``(accession as recorded,
    bare accession, the group's locus tags among its synteny genes)``, else ``None``. It reads the hit only; whether the hit
    may name the BGC is :func:`g3_nominators`' question (:func:`g3_set_aside`)."""
    hit_accession = str((mibig_top_hit or {}).get("accession") or "")
    if not hit_accession.startswith("BGC"):
        return None
    bare = hit_accession.split(".", 1)[0]
    if bare not in mapping.active_mibig_accessions():
        return None
    genes = {
        str(gene.get("source_locus"))
        for gene in (mibig_top_hit or {}).get("synteny_genes") or []
        if isinstance(gene, Mapping) and gene.get("source_locus")
    }
    matched = [tag for tag in group_tags if tag in genes]
    return (hit_accession, bare, matched) if matched else None


def g3_set_aside(group_tags: Sequence[str], mibig_top_hit: Mapping[str, Any] | None) -> str | None:
    """The sentence that says the MIBiG top hit would have nominated an iterative NRPS (T524) but nominates nothing, or ``None``.

    A hit is set aside when it is an active entry of table G3a that holds a core of the group and the consolidation judged that
    it **may not name the BGC** (``label_eligible`` ``false``: :func:`~funsuite_bgc_np.consolidation.mibig_label.label_refusal`
    gives the rule's own words). Nothing else is set aside: an eligible hit (``true`` or ``"borderline"``) and a hit that records
    no eligibility (a report written before T479, or one the rule could not assess) nominate as they always did.
    """
    match = _g3_accession_match(group_tags, mibig_top_hit)
    if match is None or label_allows(mibig_top_hit) is not False:
        return None
    accession, _bare, matched = match
    return (
        f"the MIBiG hit {accession} is a curated iterative fungal NRPS and holds {', '.join(matched)}, but it may not name "
        f"this BGC ({label_refusal(mibig_top_hit)}), so it nominates nothing"
    )


def g3_nominators(
    cores: Sequence[CoreEvidence],
    group_tags: Sequence[str],
    mibig_top_hit: Mapping[str, Any] | None,
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None,
) -> list[IterativeNominator]:
    """The iterative-NRPS nominators that fire for an NRPS group (decisions items 12 to 17).

    * ``label``: a core of the BGC carries antiSMASH's ``NRP-metallophore`` rule;
    * ``accession``: the MIBiG top hit's accession (version suffix stripped; only an accession that starts ``BGC``) is an
      **active** entry of table G3a **and** a core of the group has its own locus tag among the hit's ``synteny_genes``
      (no cluster-similarity threshold; the search's own floor stays) **and** the hit may name the BGC (T524, the user's decision
      of 2026-10-29: a hit the consolidation judged ``label_eligible`` ``false`` names nothing, so it nominates nothing; ``true``,
      ``"borderline"`` (it passes the rule, exactly on the floor) and a hit that records no eligibility are read as they
      always were; :func:`g3_set_aside` says when a hit was set aside);
    * ``funbgcs``: FunBGCeX's "Similar BGC" (or, in a report older than T134, a FunBGCs id kept in ``mibig_top_hit``) is an
      **active** entry of table G3b (a cluster-level hit: it names no gene; it is another source and is not judged by the MIBiG
      label rule).

    An inactive, excluded or unlisted entry never matches.
    """
    found: list[IterativeNominator] = []

    def add(nominator: IterativeNominator) -> None:
        if not any((n.kind, n.detail) == (nominator.kind, nominator.detail) for n in found):
            found.append(nominator)

    for core in cores:
        for label in core.source_labels:
            row = mapping.classify_label(label.tool, label.label)
            if row is not None and (row.tool, row.label) in mapping.G3_LABEL_NOMINATORS:
                add(
                    IterativeNominator(
                        "label",
                        row.label,
                        f"{row.tool}'s {row.label} rule fired on this locus (an NRPS with a siderophore enzyme, the "
                        "iterative-risk family): the modules are reused, so no collinear assembly",
                    )
                )
    hit_accession = str((mibig_top_hit or {}).get("accession") or "")
    match = _g3_accession_match(group_tags, mibig_top_hit)
    if match is not None and label_allows(mibig_top_hit) is not False:
        accession, bare, matched = match
        add(
            IterativeNominator(
                "accession",
                bare,
                f"the MIBiG hit {accession} is a curated iterative fungal NRPS and holds {', '.join(matched)}: "
                "the modules are reused, so no collinear assembly",
            )
        )
    funbgcs_ids = [funbgcs_similar_bgc.accession] if funbgcs_similar_bgc is not None else []
    if is_funbgcs_accession(hit_accession):
        funbgcs_ids.append(hit_accession)
    for funbgcs_id in funbgcs_ids:
        if funbgcs_id in mapping.active_funbgcs_ids():
            add(
                IterativeNominator(
                    "funbgcs",
                    funbgcs_id,
                    f"FunBGCeX's similar BGC {funbgcs_id} (FunBGCs) is a curated iterative NRPS: the modules are reused, "
                    "so no collinear assembly",
                )
            )
    return found


def analog_hits(
    mibig_top_hit: Mapping[str, Any] | None,
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None,
) -> list[AnalogHit]:
    """The closest characterised clusters of a BGC, by name only (T229, decision D4): the MIBiG hit, then the FunBGCs entry.

    The sources are told apart by the **accession**, never by the field it was stored in: ``mibig_top_hit`` is a MIBiG
    KnownClusterBlast hit, ``funbgcs_similar_bgc`` FunBGCeX's "Similar BGC" (an id of the FunBGCs database, ``FBGC#####`` /
    ``FPROT#####``), and a report written before T134 holds a FunBGCs entry in ``mibig_top_hit`` (``is_funbgcs_accession``),
    which is returned as the FunBGCs entry it is. A report holds at most one of each (an old one only the FunBGCs entry in
    ``mibig_top_hit``); a FunBGCs id is listed once (the dedicated field wins over an old ``mibig_top_hit`` that repeats
    it). The analog hit records no structure, ever: Chemical Structure reads no curated table and never BGC Annotate (decision 30), and FunBGCs holds none. The curated compounds of a reliable
    match, with their structures (T597 to T601), are BGC Annotate's: they reach a BGC's record only through the join of the two steps (T602, ``curated_join.py``: ``structure_of_record``,
    ``curated_structures``), which makes them the structure of record for an S1 match and keeps this step's prediction as a benchmark. Every value is the stored one; nothing is derived or looked up.

    **A MIBiG hit that may not name the BGC is never an analog hit (T479, decisions 56 and 58).** The consolidation judges the
    BGC's top hit (``consolidation.mibig_label``) and records ``label_eligible`` on it: ``false`` (a reference of fewer than
    three genes, no core gene hit, too few of the BGC's genes hit, or a one-to-one similarity under 0.50) gives no
    ``mibig_knownclusterblast`` entry, ``true`` and ``"borderline"`` (exactly at the floor) give one that carries the label. A
    hit that records no ``label_eligible`` (a report written before T479, or one the rule could not assess) is read as it
    always was: nothing is inferred. FunBGCeX's Similar BGC is a different source and is not judged here.
    """
    hit = mibig_top_hit or {}
    hit_accession = str(hit.get("accession") or "").strip()
    hits: list[AnalogHit] = []

    def number(value: Any) -> int | float | None:
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    def text(value: Any) -> str | None:
        return value if isinstance(value, str) and value else None

    if hit_accession and not is_funbgcs_accession(hit_accession) and label_allows(hit) is not False:
        similarity = number(hit.get("similarity"))
        eligible = hit.get("label_eligible")
        hits.append(
            AnalogHit(
                source=ANALOG_SOURCE_MIBIG,
                accession=hit_accession,
                name=text(hit.get("description")) or text(hit.get("compound")) or "",
                cluster_type=text(hit.get("cluster_type")),
                similarity=similarity,
                similarity_basis=SIMILARITY_BASIS_KCB if similarity is not None else None,
                method=text(hit.get("method")),
                label_eligible=eligible if label_allows(hit) else None,
                label_reason=text(hit.get("label_reason")) if label_allows(hit) else None,
            )
        )
    funbgcs: list[tuple[str, str, int | float | None, str | None]] = []
    if funbgcs_similar_bgc is not None and funbgcs_similar_bgc.accession:
        funbgcs.append(
            (
                funbgcs_similar_bgc.accession,
                funbgcs_similar_bgc.description,
                funbgcs_similar_bgc.similarity,
                funbgcs_similar_bgc.method,
            )
        )
    if is_funbgcs_accession(hit_accession) and hit_accession not in {entry[0] for entry in funbgcs}:
        funbgcs.append((hit_accession, text(hit.get("description")) or "", number(hit.get("similarity")), text(hit.get("method"))))
    for accession, name, similarity, method in funbgcs:
        hits.append(
            AnalogHit(
                source=ANALOG_SOURCE_FUNBGCS,
                accession=accession,
                name=name,
                similarity=similarity,
                similarity_basis=SIMILARITY_BASIS_FUNBGCEX if similarity is not None else None,
                method=method,
            )
        )
    return hits


def domain_is_called(domain: ADomainFeature) -> bool:
    """Does any predictor call this A domain (decision D17)? ``predictor_calls`` lists them; a record written before them
    is read by its headline substrate."""
    if domain.predictor_calls:
        return True
    return bool(domain.predicted_substrate) and domain.predicted_substrate not in _NOT_A_CALL


def evaluate_nrps_group(
    members: Sequence[CoreClassification],
    inputs: RoutingInputs,
    locus_classes: Sequence[str],
) -> GroupOutcome:
    """Gates G1 to G6 on the ``NRPS_MODULAR`` proteins of a locus, which are one assembly line.

    Every gate is evaluated and every failing reason recorded; then the outcome follows decision D6 and item 6: a
    group that fails G3 is ``B_HOMOLOGY`` (an iterative NRPS has no collinear module order to count), any other failure
    ``REVIEW``, no failure ``A_ASSEMBLE``. ``locus_classes`` are the classes of all the locus's cores (for G6).
    """
    cores = [member.core for member in members]
    tags = sorted(core.locus_tag for core in cores)
    params = inputs.parameters
    failures: list[RouteReason] = []
    infos: list[RouteReason] = []
    line = ", ".join(tags)

    # G1: A-T modules, antiSMASH aSModule and FunBGCeX domain order, summed over the line (a None count: not seen).
    as_counts = [core.module_counts.antismash for core in cores]
    fb_counts = [core.module_counts.funbgcex for core in cores]
    as_total = sum(count or 0 for count in as_counts) if any(count is not None for count in as_counts) else None
    fb_total = sum(count or 0 for count in fb_counts) if any(count is not None for count in fb_counts) else None
    if as_total is None and fb_total is None:
        failures.append(
            _reason(
                NO_MODULE_EVIDENCE,
                f"neither antiSMASH (aSModule) nor FunBGCeX (domain order) counted the A-T modules of {line}",
                gate="G1",
            )
        )
    elif as_total is not None and fb_total is not None and as_total != fb_total:
        failures.append(
            _reason(
                MODULE_COUNT_SOURCES_DISAGREE,
                f"A-T modules of {line}: antiSMASH {as_total}, FunBGCeX {fb_total}",
                gate="G1",
            )
        )
    else:
        total = as_total if as_total is not None else fb_total
        assert total is not None
        if total < params.min_at_modules:
            failures.append(
                _reason(
                    MODULE_COUNT_BELOW_MIN,
                    f"{total} A-T module(s) in {line}; at least {params.min_at_modules} are needed for an assembly line",
                    gate="G1",
                )
            )

    # G2: the catalytic integrity of an NRPS is not assessed (antiSMASH's active-site finder has no NRPS check): a pass.
    infos.append(
        _reason(
            INTEGRITY_NOT_ASSESSED,
            "catalytic integrity of the NRPS domains is not assessed (antiSMASH's active-site finder covers PKS, "
            "thioesterase and p450 only)",
            gate="G2",
        )
    )

    # G3: the iterative signature.
    nominators = g3_nominators(inputs.cores, tags, inputs.mibig_top_hit, inputs.funbgcs_similar_bgc)
    signature = [_reason(nominator.code, nominator.message, gate="G3") for nominator in nominators]
    if not nominators:
        set_aside = g3_set_aside(tags, inputs.mibig_top_hit)
        infos.append(
            _reason(
                ITERATIVE_RISK_UNKNOWN,
                "no curated iterative NRPS matches this assembly line" + (f" ({set_aside})" if set_aside else ""),
                gate="G3",
            )
        )

    # G4: a contig edge, or no antiSMASH region whose edge is known (nothing says the region is whole): a BGC with no region
    # file, and one whose region file could not be read, both leave `contig_edge` unset.
    if any(core.contig_edge for core in cores):
        failures.append(
            _reason(CONTIG_EDGE, f"the antiSMASH region of {line} touches a contig edge: the cluster may be incomplete", gate="G4")
        )
    elif any(core.contig_edge is None for core in cores):
        failures.append(
            _reason(
                NO_ANTISMASH_REGION,
                f"no readable antiSMASH region holds {line}: the contig edge cannot be assessed",
                gate="G4",
            )
        )

    # G6: a CoreFinder class that no routed class of the locus matches.
    conflicts = conflicting_votes(inputs.class_votes, locus_classes)
    if conflicts:
        failures.append(
            _reason(
                CLASS_VOTE_CONFLICT,
                f"CoreFinder named {', '.join(conflicts)}, which no routed class of this locus matches",
                gate="G6",
            )
        )

    # G5 needs the calls, which are only worth fetching when the other gates leave a route to decide (item 5.2 of the
    # design): it is evaluated when nothing else already settled the route.
    reached_g5 = not nominators and not failures
    if reached_g5:
        a_domains = [d for d in inputs.a_domains() if d.domain_type == "A" and d.locus_tag in tags]
        uncalled = [d.domain_id for d in a_domains if not domain_is_called(d)]
        if not a_domains:
            failures.append(
                _reason(A_DOMAIN_UNCALLED, f"no A domain record exists for {line}: no predictor called a substrate", gate="G5")
            )
        elif uncalled:
            failures.append(
                _reason(
                    A_DOMAIN_UNCALLED,
                    f"{len(uncalled)} of {len(a_domains)} A domain(s) of {line} have no call from any predictor "
                    f"({', '.join(uncalled)})",
                    gate="G5",
                )
            )

    risk = "signature" if nominators else "unknown"
    if nominators:
        return GroupOutcome(B_HOMOLOGY, risk, [*signature, *failures])
    if failures:
        return GroupOutcome(REVIEW, risk, failures, reached_g5=reached_g5)
    problems = [
        _reason(f"{EVIDENCE_MISSING}:{name}", f"{name} was there and could not be read", gate=None) for name in inputs.evidence_problem_files
    ]
    if problems:
        return GroupOutcome(REVIEW, risk, problems, reached_g5=True)
    return GroupOutcome(
        A_ASSEMBLE,
        risk,
        [*infos, _reason(TAILORING_NOT_MODELLED, "no tailoring reaction is declared: the backbone only", gate=None)],
        reached_g5=True,
    )


# =====================================================================================================================
# 3. Contributions per core and the roll-up
# =====================================================================================================================


def _worst(routes: Sequence[str]) -> str:
    return max(routes, key=lambda route: _RANK[route])


def _unique(reasons: Sequence[RouteReason]) -> list[RouteReason]:
    seen: set[tuple[str, str | None, str | None, str]] = set()
    out: list[RouteReason] = []
    for reason in reasons:
        key = (reason.code, reason.gate, reason.core, reason.message)
        if key not in seen:
            seen.add(key)
            out.append(reason)
    return out


@dataclass
class _Built:
    """One core on its way to a :class:`RoutingResult`: its contributions and the reasons collected so far."""

    item: CoreClassification
    contributions: list[RouteContribution] = field(default_factory=list)
    reasons: list[RouteReason] = field(default_factory=list)
    iterative_risk: str | None = None


def _canonical_order(cores: Sequence[CoreEvidence]) -> list[CoreEvidence]:
    """The order T227 gives the evidence (genomic order, a core with no recorded place last, then the locus tag)."""
    return sorted(cores, key=lambda core: (core.start == 0, core.start, core.end, core.locus_tag))


def _in_nrps_line(item: CoreClassification) -> bool:
    return NRPS_MODULAR in item.classes and not item.unresolved


def nrps_line_loci(cores: Sequence[CoreEvidence]) -> list[str]:
    """The locus tags of the proteins that make up the NRPS assembly line of a locus (all ``NRPS_MODULAR`` proteins, decision
    item 3), sorted: the proteins gate G5 reads the A domains of, and MASPR may be asked about once G1, G3, G4 and G6 pass."""
    return sorted(item.core.locus_tag for item in (classify_core(core) for core in cores) if _in_nrps_line(item))


def route_locus(inputs: RoutingInputs) -> RoutingResult:
    """Route every core of a BGC and roll the routes up to the locus (decisions D5, D6 and the 29 answers).

    Pure and deterministic: the result does not depend on the order of ``inputs.cores`` and routing the cores of a
    result again gives the same result (the route fields of an input core are ignored, never read).
    """
    classified = [classify_core(core) for core in _canonical_order(inputs.cores)]
    unclassified = [label for item in classified for label in item.unclassified]

    locus_classes = [name for item in classified for name in item.classes]
    group = [item for item in classified if _in_nrps_line(item)]
    outcome = evaluate_nrps_group(group, inputs, locus_classes) if group else None
    precursor = any(
        (label.tool, label.label) == PRECURSOR_LABEL for core in inputs.cores for label in core.source_labels
    )

    # --- pass 1: the contributions of every core --------------------------------------------------------------------
    built: list[_Built] = []
    for item in classified:
        entry = _Built(item, reasons=list(item.reasons))
        built.append(entry)
        core = item.core
        for name in item.classes:
            cls = mapping.class_of(name)
            scaffold = cls.scaffold or name == OTHER  # an unclassified label needs review: it must reach the roll-up
            if item.unresolved and name in (NRPS_MODULAR, NRPS_LIKE):
                entry.contributions.append(RouteContribution(canonical_class=name, structure_route=REVIEW, scaffold_forming=True))
            elif name == NRPS_MODULAR:
                assert outcome is not None
                entry.contributions.append(RouteContribution(canonical_class=name, structure_route=outcome.route, scaffold_forming=True))
                entry.reasons.extend(outcome.reasons)
                entry.iterative_risk = outcome.iterative_risk
            elif name == RIPP_FUNGAL:
                route = A_PARTIAL if precursor else REVIEW
                entry.contributions.append(RouteContribution(canonical_class=name, structure_route=route, scaffold_forming=True))
                if not precursor:
                    entry.reasons.append(
                        _reason(
                            NO_PRECURSOR_ORF,
                            "a fungal RiPP enzyme was named and no precursor ORF (FunBGCeX 'RiPP PP') was found, so there "
                            "are no core-peptide candidates to report",
                            core=core.locus_tag,
                        )
                    )
            elif name == PKS_NRPS_FUSED:
                entry.contributions.append(RouteContribution(canonical_class=name, structure_route=B_HOMOLOGY, scaffold_forming=True))
                entry.contributions.append(
                    RouteContribution(canonical_class=name, structure_route=A_PARTIAL, part="nrps_module", scaffold_forming=True)
                )
            else:
                entry.contributions.append(RouteContribution(canonical_class=name, structure_route=cls.route, scaffold_forming=scaffold))
            if name == NRPS_ITERATIVE:
                entry.iterative_risk = "signature"

    has_scaffold = any(c.scaffold_forming for entry in built for c in entry.contributions)

    # --- pass 2: the reasons, the route of each core ----------------------------------------------------------------
    routed: list[CoreEvidence] = []
    core_reasons: list[RouteReason] = []
    for entry in built:
        core = entry.item.core
        reasons = entry.reasons
        if entry.item.component or not entry.contributions:
            routed.append(
                core.model_copy(
                    update={
                        "canonical_class": None,
                        "structure_route": None,
                        "route_reasons": _unique(reasons),
                        "contributions": [],
                        "iterative_risk": None,
                        "tailoring_modelled": TAILORING_MODELLED,
                        "route_method": ROUTE_METHOD,
                    }
                )
            )
            core_reasons.extend(reasons)
            continue
        for c in entry.contributions:
            if c.canonical_class == OTHER or (entry.item.unresolved and c.canonical_class in (NRPS_MODULAR, NRPS_LIKE)):
                continue  # unclassified_label / tools_disagree already say why
            if not c.scaffold_forming and has_scaffold:
                reasons.append(
                    _reason(
                        EXCLUDED_FROM_ROLL_UP,
                        f"{c.canonical_class} is a tailoring or accessory class: left out of the roll-up while a "
                        "scaffold-forming core exists",
                        core=core.locus_tag,
                    )
                )
                continue
            code = _REVIEW_CODES.get(c.canonical_class) if c.structure_route == REVIEW else None
            reasons.append(
                _reason(
                    code or CLASS_ROUTE,
                    f"{_labels_text(core)} -> {c.canonical_class}{' (NRPS module)' if c.part == 'nrps_module' else ''}: "
                    f"{c.structure_route}",
                    core=core.locus_tag,
                )
            )
        pool = [c for c in entry.contributions if c.scaffold_forming] or entry.contributions
        core_route = _worst([c.structure_route for c in pool])
        deciding = next(c for c in pool if c.structure_route == core_route)
        routed.append(
            core.model_copy(
                update={
                    "canonical_class": deciding.canonical_class,
                    "structure_route": core_route,
                    "route_reasons": _unique(reasons),
                    "contributions": entry.contributions,
                    "iterative_risk": entry.iterative_risk,
                    "tailoring_modelled": TAILORING_MODELLED,
                    "route_method": ROUTE_METHOD,
                }
            )
        )
        core_reasons.extend(reasons)

    # --- the locus ----------------------------------------------------------------------------------------------------
    locus_reasons: list[RouteReason] = []
    contributions = [c for entry in built if not entry.item.component for c in entry.contributions]
    scaffold_all = [c.structure_route for c in contributions if c.scaffold_forming]
    mixed = len({c.structure_route for c in contributions if c.scaffold_forming and c.part == "protein"}) > 1
    votes = [vote for vote in inputs.class_votes if vote.strip().lower() != "other"]
    if scaffold_all:
        locus_route = _worst(scaffold_all)
    elif contributions:
        locus_route = _worst([c.structure_route for c in contributions])
        if locus_route == SKIP:
            locus_reasons.append(
                _reason(
                    NO_SCAFFOLD_FORMING_CORE,
                    "the only cores are prenyl diphosphate synthases or primary-metabolism rules: no scaffold-forming core",
                )
            )
    elif any(entry.item.component for entry in built):
        locus_route = REVIEW
        locus_reasons.append(
            _reason(
                COMPONENT_WITHOUT_CORE,
                "antiSMASH's NRP-metallophore rule fired and no protein of the locus is an NRPS core to route",
            )
        )
    else:
        locus_route = SKIP
        locus_reasons.append(
            _reason(NO_CORE_ENZYME, "no core enzyme was named by antiSMASH, FunBGCeX or f-BGM (CoreFinder and icsbgc route nothing)")
        )
        locus_reasons.extend(
            _reason(
                CLASS_VOTE_NOTED,
                f"CoreFinder named {vote} for this region; a product-class vote routes nothing (decision D10)",
                gate="G6",
            )
            for vote in votes
        )

    if contributions and outcome is None:
        # No NRPS group carries gate G6: a vote that no routed class matches is a flag, never a change of route.
        locus_reasons.extend(
            _reason(
                CLASS_VOTE_CONFLICT,
                f"CoreFinder named {vote}, which no routed class of this locus matches (a flag; the route is unchanged)",
                gate="G6",
            )
            for vote in conflicting_votes(votes, [c.canonical_class for c in contributions])
        )

    # MASPR may be asked about the NRPS line once G1, G3, G4 and G6 passed (design 5.2: gate G5 reads its calls, so the
    # route needs them whatever the locus ends as), and about the NRPS-like cores of an A_PARTIAL locus (the only place
    # their calls are recorded, decision D12).
    maspr_loci = [item.core.locus_tag for item in group] if outcome is not None and outcome.reached_g5 else []
    if locus_route == A_PARTIAL:
        maspr_loci.extend(
            item.core.locus_tag
            for item in classified
            if NRPS_LIKE in item.classes and not item.unresolved and not item.component and item.core.locus_tag not in maspr_loci
        )
    # ... and about the NRPS module of a fused PKS-NRPS core of a B_HOMOLOGY locus (T237: the other place a call is recorded).
    maspr_loci.extend(tag for tag in nrps_module_loci(routed, locus_route) if tag not in maspr_loci)

    return RoutingResult(
        structure_route=locus_route,
        route_reasons=_unique([*locus_reasons, *core_reasons]),
        mixed_locus=mixed,
        cores=routed,
        unclassified=unclassified,
        maspr_loci=sorted(maspr_loci),
    )


# =====================================================================================================================
# 4. What the route does: the engines, the alias, the words of a record that holds no structure (T233)
# =====================================================================================================================


@dataclass(frozen=True)
class EnginePlan:
    """What runs for one BGC, read from the **locus** route (design section 3.2, decision item 5).

    ``assemble``: RAIChU assembles a backbone (and BGC-MAP scores a whole SMILES) only when the locus route is
    ``A_ASSEMBLE``: in a mixed locus such as demo BGC_007 (two ``A_ASSEMBLE`` NRPS cores beside a terpene synthase, a
    ``B_CLASS`` locus) nothing runs on the ``A_ASSEMBLE`` cores. ``record_domains``: an ``A_ASSEMBLE`` locus records every A and
    AT domain the extractor isolates, as the record always did. ``substrate_loci``: an ``A_PARTIAL`` locus records the A-domain
    calls of its NRPS-like cores only (the substrate, no SMILES, flagged low confidence). ``module_loci`` (T237): a
    ``B_HOMOLOGY`` locus records the A-domain calls of the NRPS module of its fused PKS-NRPS cores (the core's ``A_PARTIAL``
    contribution: the substrate of the module's A domain, no SMILES, flagged low confidence; the PKS part of the protein gets
    no call and no AT domain is recorded). ``ripp``: an ``A_PARTIAL`` locus with a
    fungal RiPP core runs the precursor hunter, which reports core-peptide candidates and assembles nothing. ``B_CLASS``,
    ``REVIEW`` and ``SKIP`` and a ``B_HOMOLOGY`` locus without a fused core run nothing beyond the evidence harvest.
    """

    route: str
    assemble: bool = False
    record_domains: bool = False
    substrate_loci: tuple[str, ...] = ()
    module_loci: tuple[str, ...] = ()
    ripp: bool = False

    @property
    def runs_an_engine(self) -> bool:
        return self.assemble or self.record_domains or bool(self.substrate_loci) or bool(self.module_loci) or self.ripp

    def describe(self) -> str:
        """One line for the log: which engines the route lets run (the A/B check reads it)."""
        if not self.runs_an_engine:
            return "no engine runs (the evidence harvest only)"
        parts = []
        if self.record_domains:
            parts.append("A-domain predictors on every A and AT domain")
        if self.substrate_loci:
            parts.append(f"A-domain predictors on the NRPS-like core(s) {', '.join(self.substrate_loci)}")
        if self.module_loci:
            parts.append(f"A-domain predictors on the NRPS module of the fused PKS-NRPS core(s) {', '.join(self.module_loci)}")
        if self.assemble:
            parts.append("RAIChU (and BGC-MAP on a whole SMILES)")
        if self.ripp:
            parts.append("the RiPP precursor hunter")
        return "; ".join(parts)


def nrps_module_loci(cores: Sequence[CoreEvidence], locus_route: str) -> tuple[str, ...]:
    """The proteins whose NRPS module the A-domain predictors are asked about (T237, design 3.2 and the user's decision on
    PKS-NRPS hybrids): the cores of a ``B_HOMOLOGY`` locus that carry an ``A_PARTIAL`` contribution of part ``nrps_module``
    (a fused PKS-NRPS protein: ``B_HOMOLOGY`` for its polyketide part, ``A_PARTIAL`` for the NRPS module, whose amino-acid
    building block is predictable). The design's table gives the other locus routes (``B_CLASS``, ``REVIEW``) no A-domain
    call, so a fused core in such a locus is not asked. In the order of ``cores``. The one place the rule is written:
    :func:`plan_engines` and ``RoutingResult.maspr_loci`` both read it."""
    if locus_route != B_HOMOLOGY:
        return ()
    return tuple(
        core.locus_tag
        for core in cores
        if any(c.part == "nrps_module" and c.structure_route == A_PARTIAL and c.scaffold_forming for c in core.contributions)
    )


def plan_engines(result: RoutingResult | None) -> EnginePlan:
    """The engines the locus route lets run. ``None`` (the route could not be computed) lets none run."""
    if result is None:
        return EnginePlan(route=REVIEW)
    route = result.structure_route
    if route == A_ASSEMBLE:
        return EnginePlan(route, assemble=True, record_domains=True)
    if route == B_HOMOLOGY:
        return EnginePlan(route, module_loci=nrps_module_loci(result.cores, route))
    if route != A_PARTIAL:
        return EnginePlan(route)

    def adds(core: CoreEvidence, name: str) -> bool:
        return any(
            c.canonical_class == name and c.structure_route == A_PARTIAL and c.part == "protein" and c.scaffold_forming
            for c in core.contributions
        )

    return EnginePlan(
        route,
        substrate_loci=tuple(core.locus_tag for core in result.cores if adds(core, NRPS_LIKE)),
        ripp=any(adds(core, RIPP_FUNGAL) for core in result.cores),
    )


def tractability_tier_for(route: str | None) -> str:
    """The derived alias ``tractability_tier`` (decision D3, item 9): ``"Tier A"`` for ``A_ASSEMBLE`` and ``A_PARTIAL``, else
    ``"Bypassed"``. The one place it is derived; kept until the next minor version (0.2.0). A route that could not be
    computed (``None``) is ``"Bypassed"``: nothing ran for it."""
    return TIER_A if route in (A_ASSEMBLE, A_PARTIAL) else TIER_BYPASSED


def structure_source_for(smiles: str | None) -> str:
    """``structure_source`` of a record (decision D4: ``assembled`` or ``none``, never a homology transfer): ``assembled``
    when RAIChU assembled the SMILES the record holds, which only an ``A_ASSEMBLE`` locus allows."""
    return STRUCTURE_ASSEMBLED if smiles else STRUCTURE_NONE


def structure_scope_for(smiles: str | None, tailoring_modelled: bool = TAILORING_MODELLED) -> str | None:
    """``structure_scope`` of a record (T454, board decision 56 Q9.2), the one place the word is chosen: ``core_scaffold`` for a SMILES whose
    tailoring was not modelled (``tailoring_modelled`` is ``False`` on every record: RAIChU performs only the reactions it is given and FunSuite
    declares none), ``tailored_product`` for one whose tailoring was (no engine writes one), ``None`` for a record that holds no SMILES. The
    wildcard check (``structure_completeness``) is a separate fact: a fragment is a core scaffold with a wildcard atom."""
    if not smiles or not smiles.strip():
        return None
    return SCOPE_TAILORED_PRODUCT if tailoring_modelled else SCOPE_CORE_SCAFFOLD


# --- what a person reads, and the routes table (T235) -------------------------------------------------------------------

#: The interface's plain words for the six routes (decision D3, design 3.1). The code values are for files and reports; the
#: text a person reads (the CLI summary, the web job's card) says these and never "Tier".
ROUTE_WORDS: dict[str, str] = {
    A_ASSEMBLE: "Assembled",
    A_PARTIAL: "Partial",
    B_HOMOLOGY: "Homology analog",
    B_CLASS: "Class only",
    REVIEW: "Needs review",
    SKIP: "Skipped",
}

#: Why a record of each route holds no structure (design 3.1 and 3.2), in the same plain words. ``A_ASSEMBLE`` is the one route
#: that is meant to hold one: a record of it with none is a run that skipped RAIChU or where RAIChU failed.
NO_STRUCTURE_WHY: dict[str, str] = {
    A_ASSEMBLE: "assembly gave none: RAIChU was skipped or failed",
    A_PARTIAL: "building blocks only, no SMILES",
    B_HOMOLOGY: "iterative or hybrid core, no assembly",
    B_CLASS: "class recorded, no structure",
    REVIEW: "reasons in structure_routes.tsv",
    SKIP: "no scaffold-forming core enzyme",
}

#: The routes table ``chemical_structure/structure_routes.tsv`` (one ``locus`` row per BGC and one ``core`` row per core protein), and
#: the spelling of "no value" every TSV of the suite shares.
ROUTES_TSV_NAME = "structure_routes.tsv"
ROUTES_TSV_COLUMNS = (
    "bgc_id",
    "scope",
    "locus_tag",
    "canonical_class",
    "structure_route",
    "route_reasons",
    "mixed_locus",
    "module_counts",
    "contig_edge",
)
NOT_AVAILABLE = "N/A"


def route_count_words(route_counts: Mapping[str, int] | None, total_bgcs: int, *, zeros: bool = True) -> str:
    """The routes of a Chemical Structure report in plain words, the six in a fixed order: ``1 Assembled, 20 Partial, 18 Homology analog,
    27 Class only, 10 Needs review, 40 Skipped`` (``zeros=False`` leaves out a route nobody has, for a short line). A BGC no route
    could be computed for (a ``routing`` warning in ``metadata.chemical_structure_warnings``) is in no count and is told apart; a report with no
    ``route_counts`` (written before T228) says so."""
    if route_counts is None:
        return "no route recorded (a report written before the structure routing)"
    text = ", ".join(
        f"{route_counts.get(route, 0)} {ROUTE_WORDS[route]}" for route in mapping.ROUTES if zeros or route_counts.get(route, 0)
    )
    unrouted = total_bgcs - sum(route_counts.get(route, 0) for route in mapping.ROUTES)
    if unrouted > 0:
        text += f", {unrouted} with no route (see metadata.chemical_structure_warnings)"
    return text


def no_structure_words(predictions: Sequence[TierAStructurePrediction]) -> str:
    """How many records carry a structure and, for those that carry none, why, by route in plain words: ``1 of 9 BGC(s) carry a
    structure; 8 carry none: 3 Partial (building blocks only, no SMILES), 4 Class only (class recorded, no structure) ...``.
    A record carries a structure when it holds a ``predicted_structure_smiles`` (a partial one included: it is flagged in
    ``structure_completeness``); the reason is the record's route, which is what the design says each route predicts."""
    without = [p for p in predictions if not p.predicted_structure_smiles]
    text = f"{len(predictions) - len(without)} of {len(predictions)} BGC(s) carry a structure"
    if not without:
        return text
    by_route = Counter(p.structure_route for p in without)
    parts = [
        f"{by_route[route]} {ROUTE_WORDS[route]} ({NO_STRUCTURE_WHY[route]})" for route in mapping.ROUTES if by_route[route]
    ]
    if by_route[None]:
        parts.append(f"{by_route[None]} with no route recorded")
    return f"{text}; {len(without)} carry none: " + ", ".join(parts)


def _bool_text(value: bool | None) -> str:
    return NOT_AVAILABLE if value is None else ("true" if value else "false")


def _module_counts_text(core: CoreEvidence) -> str:
    """``antismash:2;funbgcex:2``: the A-T modules of a core as each source counted them, ``N/A`` for a source that did not see
    the protein (``CoreModuleCounts``); ``N/A`` alone when neither did."""
    counts = core.module_counts
    if counts.antismash is None and counts.funbgcex is None:
        return NOT_AVAILABLE
    return ";".join(
        f"{source}:{NOT_AVAILABLE if value is None else value}"
        for source, value in (("antismash", counts.antismash), ("funbgcex", counts.funbgcex))
    )


def _reason_codes_text(reasons: Sequence[RouteReason]) -> str:
    return ";".join(reason.code for reason in reasons) or NOT_AVAILABLE


def routes_table(predictions: Sequence[TierAStructurePrediction]) -> list[list[str]]:
    """The rows of ``structure_routes.tsv`` (columns ``ROUTES_TSV_COLUMNS``), in the order of the predictions: for each BGC its
    ``locus`` row, then one ``core`` row per core protein in the order the record lists them.

    A ``locus`` row holds the BGC's ``structure_route``, its ``route_reasons`` codes (one per reason, in the recorded order,
    repeats included: the row equals the JSON) and ``mixed_locus``; ``locus_tag``, ``canonical_class``, ``module_counts`` and
    ``contig_edge`` belong to a protein and are ``N/A``. A ``core`` row holds the protein's ``canonical_class``, route and reason
    codes, its ``module_counts`` (``antismash:<n>;funbgcex:<n>``) and ``contig_edge`` of its antiSMASH region; ``mixed_locus``
    belongs to the locus and is ``N/A``. ``N/A`` is also a value no tool recorded (a BGC with no antiSMASH region has no
    ``contig_edge``) and a record written before T228 (no route at all): nothing is inferred. A record whose ``cores`` is ``None``
    (written before T227) has its ``locus`` row only. No time, no path and no random value enters a row, so a rerun on the same
    report gives the same bytes.
    """
    rows: list[list[str]] = []
    for prediction in predictions:
        rows.append(
            [
                prediction.bgc_id,
                "locus",
                NOT_AVAILABLE,
                NOT_AVAILABLE,
                prediction.structure_route or NOT_AVAILABLE,
                _reason_codes_text(prediction.route_reasons),
                _bool_text(prediction.mixed_locus),
                NOT_AVAILABLE,
                NOT_AVAILABLE,
            ]
        )
        for core in prediction.cores or []:
            rows.append(
                [
                    prediction.bgc_id,
                    "core",
                    core.locus_tag,
                    core.canonical_class or NOT_AVAILABLE,
                    core.structure_route or NOT_AVAILABLE,
                    _reason_codes_text(core.route_reasons),
                    NOT_AVAILABLE,
                    _module_counts_text(core),
                    _bool_text(core.contig_edge),
                ]
            )
    return rows


#: Reason codes that record a fact or a flag, not why the locus has the route it has.
INFORMATIONAL_CODES = frozenset(
    {
        INTEGRITY_NOT_ASSESSED,
        ITERATIVE_RISK_UNKNOWN,
        TAILORING_NOT_MODELLED,
        EXCLUDED_FROM_ROLL_UP,
        CLASS_VOTE_NOTED,
        TOOL_DISAGREEMENT,
        METALLOPHORE_COMPONENT,
    }
)


def _reason_key(reason: RouteReason) -> tuple[str, str | None, str | None, str]:
    return (reason.code, reason.gate, reason.core, reason.message)


def explains_route(reason: RouteReason, route: str) -> bool:
    """True when ``reason`` can be why a locus has ``route`` (T240: the one statement, read by :func:`bypass_reason` and by
    :func:`deciding_reason`).

    A reason whose code only records a fact or a flag (:data:`INFORMATIONAL_CODES`) does not, and a ``class_route`` line
    names the route of one contribution of one core ("... -> PKS_NRPS_FUSED (NRPS module): A_PARTIAL"), so it explains the
    route only when it ends in that route. Every other code is a reason: a gate that failed, an evidence problem, a profile
    that cannot be routed, no core enzyme. (A ``class_vote_conflict`` is a reason or a flag by *where* it stands, which this
    function cannot see: see :func:`explaining_reasons`.)
    """
    return reason.code not in INFORMATIONAL_CODES and (reason.code != CLASS_ROUTE or reason.message.endswith(f": {route}"))


class CoreRoute(NamedTuple):
    """What the explanation of a locus route reads of one core protein: its route and its reasons."""

    route: str | None
    reasons: Sequence[RouteReason]


def _core_reason_keys(cores: Sequence[CoreRoute]) -> set[tuple[str, str | None, str | None, str]]:
    return {_reason_key(r) for core in cores for r in core.reasons}


def explaining_reasons(route: str, route_reasons: Sequence[RouteReason], cores: Sequence[CoreRoute]) -> list[RouteReason]:
    """The reasons that explain the route ``route`` of a locus, in the order the record lists them (T240: lifted out of
    :func:`bypass_reason`, whose sentence it feeds; T242: without the gate-6 flag).

    First the locus-level reasons (those no core lists: no core enzyme, a component without a core ...), then, core by core,
    the reasons of the cores whose own route is the locus route and that were not excluded from the roll-up. A reason is kept
    only if :func:`explains_route` says so. ``route_reasons`` is the record's own list (locus-level reasons first, then the
    cores' in order) and ``cores`` are the routed cores: both are stored in ``chemical_structure.json``.

    A ``class_vote_conflict`` explains the route only when a core lists it (T242): that is the gate-6 failure that made an
    assembly line ``REVIEW``. At the locus level, where no core lists it, it is the *flag* Chemical Structure records beside a route the
    class decided ("a flag; the route is unchanged", design section 5.1), so it is left out here, and with it from the
    sentence of :func:`bypass_reason` and from :func:`deciding_reason`. With no ``cores`` (a record that lists none) every
    conflict is read as that flag, so no reason is ever invented.
    """
    on_cores = _core_reason_keys(cores)
    wanted: list[RouteReason] = [
        r
        for r in route_reasons
        if _reason_key(r) not in on_cores and r.code != CLASS_VOTE_CONFLICT and explains_route(r, route)
    ]
    for core in cores:
        excluded = any(r.code == EXCLUDED_FROM_ROLL_UP for r in core.reasons)
        if core.route == route and not excluded:
            wanted.extend(r for r in core.reasons if explains_route(r, route))
    return wanted


def deciding_reason(route: str, route_reasons: Sequence[RouteReason], cores: Sequence[CoreRoute] = ()) -> RouteReason | None:
    """The reason that decided ``route``, which Chemical Classification and Bioactivity & Properties carry as ``structure_route_reason`` (T240, option 2).

    The first of :func:`explaining_reasons` (which leaves out the gate-6 *flag*, a ``class_vote_conflict`` that no core
    lists: T242 moved that condition there, so the sentence of :func:`bypass_reason` shares it). When nothing explains the
    route the first listed reason is returned (a route the record gives no better reason for), and ``None`` only when the
    record lists no reason at all.
    """
    if not route_reasons:
        return None
    explaining = explaining_reasons(route, route_reasons, cores)
    return explaining[0] if explaining else route_reasons[0]


def bypass_reason(result: RoutingResult) -> str:
    """The sentence of ``metadata.reason`` of a record that holds no structure, from the route's own reasons.

    The messages of the reasons that explain the locus route (:func:`explaining_reasons`), joined by ``; ``: the locus-level
    reasons (no core enzyme, a component without a core ...) and the reasons of the scaffold-forming cores whose route is the
    locus route (their ``class_route`` line, the gates they failed). Reasons that only record a fact or a flag
    (``integrity_not_assessed``, ``excluded_from_roll_up``, the locus-level gate-6 ``class_vote_conflict`` ...) are left out.
    Nothing is invented: every word is a route reason's message. A route with no such reason says only which route it is.
    """
    wanted = explaining_reasons(
        result.structure_route, result.route_reasons, [CoreRoute(core.structure_route, core.route_reasons) for core in result.cores]
    )
    messages = list(dict.fromkeys(r.message.strip().rstrip(".") for r in wanted if r.message.strip()))
    return "; ".join(messages) if messages else f"Structure route {result.structure_route}"


def iterative_pks_evidence(
    cores: Sequence[CoreEvidence], tool_predictions: Sequence[ToolEvidence]
) -> list[IterativePksEvidence]:
    """The tool predictions that named an iterative PKS to a routed core (T204's evidence, derived from the route evidence).

    A core whose class is ``PKS_HR``, ``PKS_NR`` or ``PKS_PR`` was nominated by a label of a routing tool (FunBGCeX's own
    ``HR-PKS`` / ``NR-PKS`` / ``PR-PKS``): the tool prediction that label came from (``original_id``) is the evidence, with
    the tool's string unchanged and the labels of it that the approved mapping classes as iterative PKS (case and spacing
    folded by the mapping), in report order. antiSMASH's ``T1PKS`` is ``PKS_T1_UNRESOLVED`` and never evidence (it covers
    modular and iterative type I PKS alike). Empty when no routed core is an iterative PKS. Replaces T204's rule, which read
    the raw class of every tool prediction as a gate.
    """

    def is_iterative(tool: str, label: str) -> bool:
        row = mapping.classify_label(tool, label)
        return row is not None and any(name in _PKS_SPECIFIC for name in row.classes)

    named = {
        (label.tool.lower(), label.original_id)
        for core in cores
        if any(c.canonical_class in _PKS_SPECIFIC for c in core.contributions)
        for label in core.source_labels
        if label.original_id is not None and is_iterative(label.tool, label.label)
    }
    evidence: list[IterativePksEvidence] = []
    for prediction in tool_predictions:
        if (prediction.tool_name.lower(), prediction.original_id) not in named:
            continue
        labels: list[str] = []
        for part in re.split(r"[,;]", prediction.raw_class or ""):
            row = mapping.classify_label(mapping.TOOL_FUNBGCEX, part.strip()) if part.strip() else None
            if row is not None and any(name in _PKS_SPECIFIC for name in row.classes) and row.label.upper() not in labels:
                labels.append(row.label.upper())
        if labels:
            evidence.append(
                IterativePksEvidence(
                    tool_name=prediction.tool_name,
                    original_id=prediction.original_id,
                    raw_class=prediction.raw_class or "",
                    iterative_pks_classes=labels,
                )
            )
    return evidence
