"""BGC Annotate: reconciliation, one role, level and summary per gene and per BGC (T279).

``docs/bgc_annotate.md`` §5 (levels), §6 (policies P1-P17), §7 (declared overlaps) and §2.2 (the summary blocks) are the
specification. Every annotator emits evidence rows and never a role or a final level (§3.3); this module is the one place
a gene's ``role``, ``level``, ``integrity``, ``flags``, ``conflicts`` and ``summary`` are decided, and a BGC's counts
(``method`` ``funsuite-heuristic:annotation-reconcile``). It runs no tool and reads no file but three package resources:

- ``resources/annotation_policies.yaml``: the policies as data (§6.1 rule 2), the thresholds and switches named there read
  from ``TOOL_DEFAULTS["bgc_annotate"]``;
- ``resources/annotation_class_map.yaml``: a domain or family of the rows -> a protein class -> its default role, in
  precedence order (``curation_status: proposed``, T282 calibrates); the transposable-element classes also read two package
  tables, ``resources/tf/te_domains.tsv`` and the signed additions ``resources/tf/te_signatures_added.tsv``;
- ``resources/primary_metabolism_kos.yaml``: P4's KEGG orthologs, the orthologs of named KEGG primary-metabolism maps
  (board decision 42, card T346: written once by ``resources/build_primary_metabolism_kos.py``, which records the maps,
  their KEGG release and every query; nothing queries KEGG at setup or at run time). An empty list makes P4 flag no gene,
  and the report then says so;
- ``resources/kegg/ko_specificity.tsv``: the KEGG orthologs that are specific to one pathway or compound (flags R1-R4, card
  T493, written once by ``resources/kegg/build_ko_specificity.py``; ``curation_status: proposed``). With the policies'
  ``ko_evidence`` rule and KofamScan's rows it decides which eggNOG-mapper KEGG orthologs are used (:mod:`.ko_evidence`).

**Donor independence (T437, board decision 56, audit C03).** A ``ref_hit`` to a protein of the same strain or the same species as the genome
(relations R0-R2 of :mod:`funsuite_bgc_np.taxon_relation`; the row's ``non_independent`` qualifier) counts as before, flagged; reconciliation
then reads the gene's rows a second time without those hits and records the level that gives (``GeneAnnotation.level_independent``,
``BgcAnnotationSummary.level_counts_independent``, ``metadata.reconciliation.donor_independence``), so both numbers are shown. It reads no taxonomy:
the relation is on the rows.

The EC numbers of a gene (``GeneAnnotation.ec``) are decided by P17, the EC consensus of :mod:`.ec_consensus` (card T474): an EC is
reported when at least two independent method families (orthology, characterised reference, learned predictor, specialised family
classifier) support it, and every other EC stays a vote (``ec_votes``). It reads the rows, the classes and the integrity labels
decided here, sets no level and no role.

How one gene is decided (§6.1):

1. **Rows.** The gene rows of every annotator that finished in this step run, at its sequence key (§1.5), less the
   sources a switch ignores (cards T336, T338, T332). Each row counts at the level its hint gives, capped by the policies
   (P2, P3, P11, P15; T340's MEROPS floor); only a ``ref_hit`` can be E1 and only a specialized family with a verified
   site E2 (§5), so every other hint counts at most E3. A row that never informs a level (localization, EC numbers,
   antiSMASH TTA codons, P450 project groups, CoreFinder's and antiSMASH's "other", eggNOG 7's COG ``S``, which says that
   eggNOG mapped no COG: card T478) is evidence of nothing for the level, and so is an eggNOG-mapper KEGG ortholog that the KO
   specificity table flags and that no KofamScan row supports (card T493: withheld, the row stays evidence);
   antiSMASH's TFBS hits are not rows at all (T370: every PWM of its finder is bacterial).
2. **Class.** The class map's classes the rows match; the gene's class is the first in precedence order among those at
   the strongest level (§6.1 rule 3). A MEROPS non-peptidase homologue (identifier ``X.9nn``) names no peptidase class, and
   neither does a MEROPS family T340's floor capped while ``reconcile_class_from_capped_rows`` is false (card T477). The three CAZy classes also match a family at least two of dbCAN, CUPP and
   eggNOG-mapper name (P8's consensus, decision 45, card T395; dbCAN's own family row still gives its class alone, and the
   consensus never takes a class away). dbCAN's vote is its family row or, where its two-method rule kept none, the family
   one of its profile methods names (its E4 ``cazy_family_candidate`` row, decision 46, card T399; no class alone). A gene with no class at
   all takes one from its confirmed E1 characterized reference (P1, card T534: the EC group a class defines, or a signed row of the PI's
   ``reference_name_to_class.tsv``; :mod:`.reference_class`).
3. **Integrity** (§4.4): the most severe label of its ``integrity_status`` rows (``catalytic_integrity``'s, per Pfam, and, T534, antiSMASH's
   active-site finder's, per PKS-type domain that P16's ``asf.integrity_domains`` counts); without a row, ``not_applicable`` for a
   class that is no enzyme family, else ``not_assessed``; ``None`` when no integrity annotator ran.
4. **Level** (§5, P16): the strongest level an informing row reaches; a characterized reference is E1 only when it is
   class-consistent, reaches P1's P450 identity on a P450 and no catalytic domain of the gene is degraded (T438: an integrity that
   is not_assessed or not recorded does not block it and the gene carries ``e1_without_integrity_check``; a truncated_model
   domain blocks it only when the truncation covers an essential site); its reaction class is cut to the EC fields decision
   56's table gives for its identity (``ec_depth_by_relation``); a specialized
   family (``cyp_clade``, a MEROPS S08/S09/S10 family that is no non-peptidase homologue, an ABC TC subfamily) is E2 only with its
   domain and the gene competent.
5. **Role**: a captain row first (P5); else the strongest of the role votes at E3 or better (a reference's own role, P1,
   with P6 and P12 applied; a BGC Mining detector's core call, P10, which decides over the class at any level and gives way
   in P10's four cases: a class the detectors anchor on, a MIBiG gene function recorded with evidence on a confirmed reference,
   an ML vote alone against a class or a reference, a label that asks for no scaffold-enzyme domain; the class's role), a
   reference before a core call before a class at the same level; else ``unknown_conserved`` (family or orthology evidence, no
   role-giving class) or ``unknown`` (E5); a gene that would be ``unknown_conserved`` and has evidence that it is an enzyme takes ``other_enzymatic`` (P20, card T825: an accepted EC, a
   reference that shows an activity, a KofamScan KO whose definition names an EC, an InterPro2GO catalytic-activity term; a protein kinase is left out), and where the gene lies decides two roles
   (P1's ``cluster_membership`` gives ``tailoring`` inside a BGC, P20's ``outside_cluster`` takes it away outside one). Then, with the BGCs that list the gene, P4 (it keeps a role the gene's own
   class gives at E3 or stronger, or the captain's, and only flags: decision 44, card T392), P9 and P13.

Every value lists the evidence ids it rests on (``evidence_ids``), a conflict names the rows that disagree and nothing is
overridden silently (§4.5); the summary is template text (§6.1 rule 4). The result depends on the rows only, so a re-run on
the same rows gives the same bytes.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib import resources
from typing import Any, get_args

from ..annotation_contract import vocabulary
from ..captain_words import CANDIDATE_CAPTAIN, CaptainWords, captain_words
from ..consolidation.models import (
    ANNOTATION_RECONCILE_METHOD,
    INTEGRITY_ANNOTATOR,
    INTEGRITY_SOURCES,
    LOCALIZATION_ANNOTATOR,
    AnnotationConflict,
    AnnotationDatabase,
    AnnotationEvidence,
    AnnotationFlag,
    AnnotationToolRun,
    BgcAnnotationSummary,
    CaptainProximity,
    GeneAnnotation,
    HostLocalizationAnnotation,
    SecretionClass,
    SecretionReason,
)
from ..defaults import TOOL_DEFAULTS
from ..ec_nomenclature import RELEASE_QUALIFIER, Nomenclature
from ..host_context import DEFAULT_HOST_CONTEXT
from .. import taxon_relation as taxrel
from ..go_ontology import STATUS_KINDS as GO_STATUS_KINDS
from ..go_ontology import GoOntology
from ..go_ontology import TAGS as GO_TAGS
from ..go_ontology import status_kind as go_status_kind
from . import antismash_asf as asf_messages
from . import ec_consensus as ec_con
from . import enzyme_role as enz
from . import ko_evidence as ko_ev
from . import naming
from . import product_names as pn
from . import structure_te_like as ste
from . import tcdb_transport as tcdb_tr
from . import reference_class as refclass
from . import host_localization_block as hlb
from . import resistance_block as rb
from . import virulence_axis as vax
from .cazy_families import CAZY_MODULE_CLASS, class_of_family, ordered_families
from .gpi_proxy import GPI_PROXY_METHOD, GpiCalibration, calibration_bytes, parse_calibration, proxy_usability
from .mibig_entry_similarity import choose_analogue as choose_mibig_analogue
from .curated_match import ANNOTATOR as CURATED_MATCH_ANNOTATOR
from .curated_match import reconcile_curated_match
from .syntenic_ortholog import syntenic_genes

#: The annotator id of reconciliation in the vocabulary (§8): it writes the summaries and no evidence row.
RECONCILE_ANNOTATOR = "annotation_reconcile"
#: The annotator whose ``ref_hit`` rows carry the taxon relation and the ``non_independent`` flag (T437).
REFERENCE_ANNOTATOR = "reference_homology"
#: The annotator whose ``cazy_family`` rows name the CAZy families of a protein (T810: ``GeneAnnotation.cazy_families`` is ``None`` where it did not run and no family reached the consensus).
CAZY_FAMILY_ANNOTATOR = "dbcan"
CAZY_FAMILY_FEATURE = "cazy_family"
#: The package resources this module reads (``src/funsuite_bgc_np/resources/``).
POLICIES_FILE = "annotation_policies.yaml"
GPI_CALIBRATION_NAME = "localization/gpi_proxy_calibration.json"
#: Which TCDB calls count as transport (card T539): its name in the tool run's databases.
TC_CALLS_NAME = "/".join(tcdb_tr.RULES_FILE)
CLASS_MAP_FILE = "annotation_class_map.yaml"
#: The review status of the class map's generic class names (``product_name_curation_status``); absent means ``auto``.
CLASS_NAME_STATUSES = ("auto", "reviewed")
#: The review status of the class map itself (its ``curation_status``: the classes, their identifiers and their default roles). ``confirmed``
#: reads as ``reviewed`` does and means that the maintainers went through the whole table; absent means ``proposed``.
CLASS_MAP_STATUSES = ("proposed", "reviewed", "confirmed")
#: The two package tables the transposable-element classes read, under ``resources/tf/`` (a class map names them by these paths): the TF
#: annotator's Pfam families (T276) and the signatures the user signed afterwards (T776), kept apart so the TF annotator's discount is unchanged.
TE_DOMAINS_TABLE = "tf/te_domains.tsv"
TE_SIGNATURES_TABLE = "tf/te_signatures_added.tsv"
#: The kinds of a row of ``te_signatures_added.tsv``: ``te_specific`` and ``domesticated`` are matched by a class, ``excluded`` records the
#: ambiguous signatures the user decided to keep out of the class (they match nothing).
#: ``te_fallback`` (card T788, the user's decision of 2026-11-12, "Rank below functional"): a transposable-element signature that gives the class only for a gene with no
#: other protein class (a class map ``fallback`` identifier, below). ``excluded`` stays the last kind (the error message names it).
TE_SIGNATURE_KINDS = ("te_specific", "te_fallback", "domesticated", "excluded")
TE_SIGNATURE_MATCHED_KINDS = ("te_specific", "te_fallback", "domesticated")
KO_FILE = "primary_metabolism_kos.yaml"
#: The KO specificity table (card T493), under ``resources/``; its name in the tool run's databases is this path.
KO_SPECIFICITY_FILE = "kegg/ko_specificity.tsv"
#: The products the input annotated with nothing (card T475): the preservation rule of ``GeneAnnotation.product``.
NAMING_FILE = naming.UNINFORMATIVE_PRODUCTS_FILE
#: The switches and thresholds of ``TOOL_DEFAULTS["bgc_annotate"]`` this module reads (they enter the version).
THRESHOLD_KEYS = (
    "gpi_proxy_min_ppv",
    "localization_partial_min_fraction",
    "ref_hit_e3_min_identity",
    "p450_reference_min_identity",
    "p450_reference_min_coverage",
    "reconcile_merops_min_unit_coverage",
    "reconcile_class_from_capped_rows",
    "reconcile_p7_family_level",
    "reconcile_p7_require_tm_source",
    "reconcile_transport_requires_tcdb_and_tm",
    "reconcile_ignored_reference_databases",
    "reconcile_ignored_annotators",
    "reconcile_ignored_interproscan_members",
    "ko_support_min_score_ratio",
    "ec_consensus_min_families",
    "ec_consensus_min_depth",
    "ec_consensus_block_on_degraded",
    "ec_ml_min_probability",
    "ec_ref_min_coverage",
    "ec_ref_require_shown_activity",
    "ec_depth_default_relation",
    "ec_depth_by_relation",
    "product_ref_min_identity_by_relation",
    "product_ref_min_coverage",
    "product_own_record_min_identity",
    "product_own_record_min_coverage",
    "product_family_min_coverage",
    "product_enzyme_max_ecs",
    "product_max_inferences",
    "syntenic_min_pair_identity",
    "characterized_min_identity",
    "characterized_min_coverage",
    "characterized_relations",
)
#: The secretion class's method (T481) and the hint its class carries: a FunSuite rule over DeepLoc's and SignalP's answers, E4,
#: never a role or a level.
SECRETION_METHOD = "funsuite-heuristic:classical-secretion"
SECRETION_LEVEL_HINT = "E4"
#: The switches of ``TOOL_DEFAULTS["bgc_annotate"]`` whose value the report states on its own (``metadata.reconciliation.switches``): each one turns a rule on or off, or sets
#: the floor a rule reads. The specification says what each one does (``docs/bgc_annotate.md`` §6.2, "The switches").
SWITCHES = (
    "reconcile_merops_min_unit_coverage",
    "reconcile_class_from_capped_rows",
    "reconcile_p7_family_level",
    "reconcile_p7_require_tm_source",
    "reconcile_transport_requires_tcdb_and_tm",
    "reconcile_ignored_reference_databases",
    "reconcile_ignored_annotators",
    "reconcile_ignored_interproscan_members",
    "ko_support_min_score_ratio",
    "ec_ref_require_shown_activity",
)
#: What :func:`row_level` records, beside the policies that capped a row, when the MEROPS unit-coverage floor did (``reconcile_merops_min_unit_coverage``). Compared in code, never written.
MEROPS_FLOOR_CAP = "merops_unit_coverage_floor"
#: P7's two ABC domain orders: the protein's first NBD before its first TMD, or after it (``abc_domain_order``, T347).
ABC_DOMAIN_ORDERS = ("NBD-TMD", "TMD-NBD")
#: antiSMASH's feature types whose feature id is a profile or domain name (the class map's ``antismash`` identifiers).
ANTISMASH_NAMED_TYPES = frozenset({"antismash_domain", "antismash_nrps_pks_domain", "antismash_terpene_domain"})
#: How a role is said in a summary.
ROLE_WORDS = {
    "scaffold_biosynthesis": "Scaffold biosynthesis",
    "tailoring": "Tailoring",
    "precursor_biosynthesis": "Precursor biosynthesis",
    "activation_processing": "Activation / processing",
    "transport": "Transport",
    "regulation": "Regulation",
    "resistance_immunity": "Resistance / immunity",
    "other_enzymatic": "Other enzymatic",
    "signaling": "Signaling",
    "nonself_recognition": "Nonself recognition",
    "meiotic_drive": "Meiotic drive",
    "virulence": "Virulence",
    "stress_resistance": "Stress resistance",
    "dna_chromatin": "DNA and chromatin",
    "other_cellular": "Other cellular",
    "starship_machinery": "Starship machinery (starfish family)",
    "te_derived": "Transposable-element-derived",
    "housekeeping_likely": "Housekeeping (likely)",
    "unknown_conserved": "Unknown, conserved",
    "unknown": "Unknown",
}


class ReconciliationResourceError(ValueError):
    """A resource of reconciliation breaks its own rules (a programming error of the card that edited it)."""


# --------------------------------------------------------------------------- the resources


def _resource_bytes(*parts: str) -> bytes:
    # Chained: Traversable.joinpath takes several arguments only from Python 3.11 (T449a).
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in parts:
        node = node.joinpath(part)
    return node.read_bytes()


def _sha256(data: bytes | str) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReconciliationResourceError(message)


@dataclass(frozen=True)
class FeatureMatch:
    """A ``feature`` identifier of the class map: an evidence row of ``type`` (its ``ids``, ``prefixes``, ``qualifier``)."""

    type: str
    ids: frozenset[str] | None = None
    prefixes: tuple[str, ...] = ()
    qualifier: tuple[tuple[str, tuple[Any, ...]], ...] = ()

    def matches(self, row: Row) -> bool:
        if row.feature_type != self.type:
            return False
        if self.ids is not None and row.feature_id not in self.ids:
            return False
        if self.prefixes and not row.feature_id.startswith(self.prefixes):
            return False
        return all(row.qualifiers.get(key) in values for key, values in self.qualifier)


@dataclass(frozen=True)
class Matcher:
    """A set of identifiers a row may carry (spec §6.1: the class map's ``any``, a group of ``all``, ``none``)."""

    pfam: frozenset[str] = frozenset()
    interpro: frozenset[str] = frozenset()
    antismash: frozenset[str] = frozenset()
    features: tuple[FeatureMatch, ...] = ()
    #: Prefixes of CAZy families (T395): a row matches when its family is in the gene's CAZy consensus (``consensus``).
    cazy_consensus: tuple[str, ...] = ()

    def matches(self, row: Row, ignored_members: frozenset[str], consensus: Mapping[str, str] | None = None) -> bool:
        if self.cazy_consensus and consensus is not None:
            family = consensus.get(row.evidence_id)
            if family is not None and family.startswith(self.cazy_consensus):
                return True
        if row.feature_type == "domain":
            member = str(row.qualifiers.get("member") or "")
            if member in ignored_members:
                return False
            if member == "Pfam" and row.feature_id in self.pfam:
                return True
            if row.qualifiers.get("interpro") in self.interpro:
                return True
        elif row.feature_type == "antismash_pfam" and row.feature_id in self.pfam:
            return True
        elif row.feature_type in ANTISMASH_NAMED_TYPES and row.feature_id in self.antismash:
            return True
        elif row.feature_type == STRUCTURE_HIT:
            # T287 split (b): a structural neighbour's FAMILY units (`pf:PF...`, `ipf:IPR...`) are Pfam and InterPro identifiers, matched by the class map's own lists; its superfamily units are none
            units = [str(unit) for unit in row.qualifiers.get("family_units") or ()]
            if any(unit.startswith("pf:") and unit[3:] in self.pfam or unit.startswith("ipf:") and unit[4:] in self.interpro for unit in units):
                return True
        return any(feature.matches(row) for feature in self.features)

    @property
    def empty(self) -> bool:
        return not (self.pfam or self.interpro or self.antismash or self.features or self.cazy_consensus)


@dataclass(frozen=True)
class ProteinClass:
    """A class of the class map (its fields are the YAML's, documented there)."""

    id: str
    label: str
    role: str | None
    enzyme: bool
    ec_prefixes: tuple[str, ...]
    core_compatible: bool
    sm_oxidoreductase: bool
    cazy_auxiliary_activity: bool
    subclass_from: str | None
    any: Matcher
    all: tuple[Matcher, ...]
    none: Matcher | None
    precedence: int
    #: Qualifiers a row of ``subclass_from`` must carry to give the subclass (T477: a MEROPS non-peptidase homologue is not a
    #: peptidase's family); empty: every row of the type.
    subclass_qualifier: tuple[tuple[str, tuple[Any, ...]], ...] = ()
    #: Qualifiers (qualifier -> values, ``None`` for absent) a row of ``subclass_from`` should carry to be chosen: a row that does not is
    #: the subclass only when no row of the type does (T779: a transcription factor's family label is a domain or family entry of the
    #: list before a homologous superfamily one); empty: every row alike.
    subclass_prefer: tuple[tuple[str, tuple[Any, ...]], ...] = ()
    #: Prefixes of the feature ids a row of ``subclass_from`` may carry to give the subclass (T791: a glycosyltransferase's subclass is the ``GT`` family dbCAN recorded, never a
    #: ``GH`` or ``AA`` family the same gene also carries); empty: every row of the type.
    subclass_prefixes: tuple[str, ...] = ()
    #: Prefixes the subclass takes only when no row of ``subclass_from`` has one of ``subclass_prefixes`` (T810: a CAZyme's subclass is its catalytic family, and the carbohydrate-binding module of a gene
    #: that has none); empty: no fallback.
    subclass_fallback_prefixes: tuple[str, ...] = ()
    #: The generic name of a gene of this class (policy P18, rung N4, card T476), or ``None`` when the class names no protein by itself.
    product_name: str | None = None
    #: ``True``: the class's ``product_name`` is read after every other rung of the ladder (the signature rungs and the structural neighbour's), so it names only a gene that nothing else names
    #: and never replaces a name another rung gives; ``False``: rung N4's place, above the KO and InterPro rungs.
    product_name_last: bool = False
    #: The class has no catalytic residue for the integrity check to read (its ``enzyme`` stays true for the EC veto): a gene with no integrity row is ``not_applicable``, and the class
    #: alone does not make it an enzyme for the flag ``e1_without_integrity_check``.
    no_catalytic_residue: bool = False
    #: The EC groups whose IUBMB definition is this class (card T534: ``2.1.1.`` methyltransferases): a characterized reference whose EC
    #: numbers all lie in them names this class for a gene that has none. Not ``ec_prefixes``, the allow-list of the consistency check.
    ec_defines: tuple[str, ...] = ()
    #: The label on a Starship sequence, the output of Gene Prediction (T634, board decision 74: a starfish YR call is a captain there and a candidate captain on a whole
    #: genome), or ``None`` when the class is spoken of in one word for every input. :meth:`Resources.for_input` swaps it in; ``captain_words`` decides which input.
    label_step_0: str | None = None
    #: Identifiers that give this class only for a gene that has NO other class (card T788, the user's decision of 2026-11-12, "Rank below functional": the CCHC zinc knuckle and the
    #: RNase H domain signatures give ``transposable_element`` below every functional class, a TF call and an E1 reference's class, and only to a gene with no confirmed E1 reference at all). They are
    #: matched last, by :func:`fallback_matches`, after the classes of the rows, the class of an E1 reference and before the structural neighbour's; ``None``: the class has none.
    fallback: Matcher | None = None


@dataclass(frozen=True)
class CazySource:
    """One source of the CAZy consensus (P8, T395): the rows of ``feature_types`` an ``annotator`` writes, the CAZy family
    standing in the row's ``family_qualifier`` or, without one, in its feature id. The annotator votes once for a family,
    whatever its rows: ``candidate_feature_type`` (one of the ``feature_types``, T399, decision 46) is the weaker row that
    stands in its vote where its own rule kept no family row."""

    annotator: str
    label: str
    feature_types: tuple[str, ...]
    family_qualifier: str | None = None
    candidate_feature_type: str | None = None


@dataclass(frozen=True)
class CazyRule:
    """P8's consensus: a CAZy family is named when at least ``min_annotators`` annotators of ``sources`` name it."""

    min_annotators: int
    sources: tuple[CazySource, ...]
    family_rule: str

    def source_of(self, row: Row) -> CazySource | None:
        return next((s for s in self.sources if s.annotator == row.annotator and row.feature_type in s.feature_types), None)

    def is_candidate(self, row: Row) -> bool:
        """Whether ``row`` is the weaker row that stands in its annotator's vote (T399), not the annotator's own family row."""
        source = self.source_of(row)
        return source is not None and source.candidate_feature_type is not None and row.feature_type == source.candidate_feature_type

    def family_of(self, row: Row) -> str | None:
        """The CAZy family a row of a source names, at the family level (the part before the first ``_``), else ``None``."""
        source = self.source_of(row)
        if source is None:
            return None
        raw = row.qualifiers.get(source.family_qualifier) if source.family_qualifier else row.feature_id
        return str(raw).split("_")[0] if isinstance(raw, str) and raw else None

    def label(self, annotator: str) -> str:
        return next((s.label for s in self.sources if s.annotator == annotator), annotator)


@dataclass(frozen=True)
class CazyConsensus:
    """A CAZy family named by the required number of annotators of P8's sources, with the rows that name it."""

    family: str
    annotators: tuple[str, ...]
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Resources:
    """The parsed resources and their checksums."""

    policies: Mapping[str, Any]
    classes: tuple[ProteinClass, ...]
    kos: frozenset[str]
    ko_document: Mapping[str, Any]
    policies_sha256: str
    class_map_sha256: str
    ko_sha256: str
    te_table_sha256: str
    te_signatures_sha256: str
    versions: Mapping[str, str]
    #: The KEGG maps of the KO list that list each KO (``maps[].kos``), sorted: what P4's flag names (card T392).
    ko_maps: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    cazy: CazyRule | None = None
    #: The policies' ``ko_evidence`` rule and the KO specificity table it reads (card T493).
    ko_rule: ko_ev.KoRule | None = None
    ko_specificity: ko_ev.SpecificityTable | None = None
    #: The measurement of the GPI proxy under DeepLoc's Fast model (T481), or ``None`` when it was never made.
    gpi_calibration: GpiCalibration | None = None
    #: P17, the EC consensus (card T474).
    ec_rule: ec_con.EcRule | None = None
    #: The input products FunSuite does not keep (card T475), ``resources/naming/uninformative_products.yaml``.
    uninformative: naming.UninformativeProducts = field(default_factory=lambda: naming.load_uninformative_products())
    #: P18, the predicted product names (card T476): the policy, and the four tables of ``resources/naming/`` it reads.
    product_policy: pn.ProductPolicy | None = None
    product_names: pn.ProductNameRules = field(default_factory=lambda: pn.load_rules())
    #: The complete EC numbers the definitions of the flagged KEGG orthologs of the KO specificity table list (policy P18, N1).
    product_specific_ecs: frozenset[str] = frozenset()
    #: Which TCDB calls count as transport (card T539, ``resources/tcdb/transport_calls.yaml``): the one answer to "does this TCDB row vote".
    tc_calls: tcdb_tr.TransportRules = field(default_factory=lambda: tcdb_tr.load_rules())
    #: The EC groups that define a class (the class map's ``ec_defines``) and the PI's table of reference entries and their class
    #: (``resources/refhits/reference_name_to_class.tsv``): P1's two ways to name a class from a characterized reference (card T534).
    ec_defining: tuple[refclass.DefiningPrefix, ...] = ()
    reference_names: refclass.NameTable = field(default_factory=refclass.empty_table)
    #: P19, the virulence axis (card T686, decision 79): the rule as data, the release gate of T688 and the classifier constants it will write.
    virulence: vax.VirulenceRule | None = None
    #: P6's resistance-candidate block (card T694, decisions 79 and 80): the rule as data and the guarantee that no row of the resistance track can give a role, checked at load.
    resistance: rb.ResistanceRule | None = None
    #: P20, the enzyme rule, and P1's ``cluster_membership`` (card T825, the user's decisions of 2026-11-20): the rule as data, read by :mod:`.enzyme_role`.
    enzyme_role: enz.EnzymeRule | None = None
    #: P2's review flag ``structure_te_like`` (T785, the user's decision of 2026-11-12, option A): the units and target names that make a dark gene's structural neighbour a transposon protein
    #: (``resources/structure_search/te_like_units.tsv``, ``curation_status: proposed``, with the signed rows of the two TE tables). The flag changes no role, class, level or name; the naming code
    #: never reads this list.
    structure_te: ste.TeLikeRules = field(default_factory=ste.load_rules)

    #: How the run's input words a starfish YR call (T634): ``candidate captain`` for a whole genome, ``captain`` for a Starship sequence
    #: (:meth:`for_input`); the one place the reconciliation's sentences take that word from (``captain_words.captain_words`` decides which).
    captain_words: CaptainWords = CANDIDATE_CAPTAIN
    #: The review status of the classes' generic names (the class map's ``product_name_curation_status``: ``auto`` or ``reviewed``). The names are reviewed with the naming
    #: tables; the classes, their identifiers and their default roles carry the class map's own ``curation_status``, the field below.
    class_product_name_status: str = "auto"
    #: The review status of the class map itself (``curation_status``: ``proposed``, ``reviewed`` or ``confirmed``), recorded in every report.
    class_map_status: str = "proposed"

    def for_input(self, step_0: bool) -> Resources:
        """These resources spoken in the words of the run's input (T634, board decision 74): for a Starship sequence (``step_0``, the report's
        ``metadata.input_from_step`` is ``gene_prediction``) every class that has a ``label_step_0`` takes it and the sentences say ``captain``;
        otherwise the resources are returned as they are (``candidate captain``). Only words change: no match, role, level or checksum."""
        if not step_0:
            return self
        classes = tuple(replace(entry, label=entry.label_step_0) if entry.label_step_0 else entry for entry in self.classes)
        return replace(self, classes=classes, captain_words=captain_words(True))

    def klass(self, class_id: str) -> ProteinClass:
        return next(entry for entry in self.classes if entry.id == class_id)

    def policy(self, name: str) -> Mapping[str, Any]:
        return self.policies["policies"][name]


def _matcher(
    raw: Any,
    where: str,
    pfam_tables: Mapping[str, frozenset[str]],
    signature_tables: Mapping[str, Mapping[str, tuple[frozenset[str], frozenset[str]]]] | None = None,
) -> Matcher:
    _require(isinstance(raw, Mapping), f"{where}: expected a mapping of identifiers")
    unknown = set(raw) - {"pfam", "interpro", "antismash", "feature", "pfam_table", "signature_table", "cazy_consensus"}
    _require(not unknown, f"{where}: unknown identifier kind {sorted(unknown)}")
    consensus = raw.get("cazy_consensus") or []
    _require(
        isinstance(consensus, list) and all(isinstance(prefix, str) and prefix.isalpha() and prefix.isupper() for prefix in consensus),
        f"{where}: cazy_consensus lists the letters that open a CAZy family name (GT, GH ...), not {consensus!r}",
    )
    pfam = set(raw.get("pfam") or ())
    if raw.get("pfam_table"):
        table = str(raw["pfam_table"])
        _require(table in pfam_tables, f"{where}: unknown pfam_table {table}")
        pfam |= pfam_tables[table]
    interpro = set(raw.get("interpro") or ())
    signature = raw.get("signature_table")
    if signature is not None:
        _require(
            isinstance(signature, Mapping) and set(signature) == {"file", "kind"},
            f"{where}: signature_table is {{file: <package table>, kind: <kind>}}, not {signature!r}",
        )
        tables = signature_tables or {}
        _require(str(signature["file"]) in tables, f"{where}: unknown signature_table {signature['file']}")
        kind = str(signature["kind"])
        _require(
            kind in TE_SIGNATURE_MATCHED_KINDS,
            f"{where}: signature_table kind {kind!r} is one of {list(TE_SIGNATURE_MATCHED_KINDS)} ({TE_SIGNATURE_KINDS[-1]!r} rows match nothing)",
        )
        table_pfam, table_interpro = tables[str(signature["file"])][kind]
        pfam |= table_pfam
        interpro |= table_interpro
    features = []
    for entry in raw.get("feature") or ():
        _require(isinstance(entry, Mapping) and entry.get("type"), f"{where}: a feature identifier names its type")
        qualifier = tuple(
            (str(key), tuple(values)) for key, values in sorted((entry.get("qualifier") or {}).items())
        )
        features.append(
            FeatureMatch(
                type=str(entry["type"]),
                ids=frozenset(str(value) for value in entry["ids"]) if entry.get("ids") is not None else None,
                prefixes=tuple(str(value) for value in entry.get("prefixes") or ()),
                qualifier=qualifier,
            )
        )
    vocab = vocabulary()
    for feature in features:
        _require(feature.type in vocab.feature_types, f"{where}: {feature.type} is no feature type of the vocabulary")
    return Matcher(
        pfam=frozenset(pfam),
        interpro=frozenset(interpro),
        antismash=frozenset(raw.get("antismash") or ()),
        features=tuple(features),
        cazy_consensus=tuple(consensus),
    )


def _is_pfam(accession: Any) -> bool:
    return isinstance(accession, str) and len(accession) == 7 and accession.startswith("PF") and accession[2:].isdigit()


def _is_abc_subfamily(tc_id: Any) -> bool:
    """A TC subfamily of the ABC superfamily, ``3.A.1.<n>`` (the level P7 checks; spec §21.2)."""
    parts = tc_id.split(".") if isinstance(tc_id, str) else []
    return len(parts) == 4 and parts[:3] == ["3", "A", "1"] and parts[3].isdigit()


def _te_table(text: str) -> frozenset[str]:
    lines = [line.split("\t") for line in text.splitlines() if line.strip()]
    _require(bool(lines) and lines[0][0] == "accession", "tf/te_domains.tsv: expected an accession column first")
    return frozenset(cells[0] for cells in lines[1:] if cells[0].startswith("PF"))


TE_SIGNATURE_COLUMNS = (
    "accession",
    "db",
    "name",
    "description",
    "entry_type",
    "integrated_in",
    "kind",
    "kind_basis",
    "interpro_release",
    "pfam_release",
    "curation_status",
    "reason",
)


def _te_signatures(text: str, te_pfam: frozenset[str]) -> dict[str, tuple[frozenset[str], frozenset[str]]]:
    """``tf/te_signatures_added.tsv``: the signed signatures a transposable-element class matches beside ``te_domains.tsv``, by
    kind, as ``(Pfam accessions, InterPro accessions)``. The table is read strictly: its columns, one row for each accession, an accession
    of its ``db`` (``Pfam`` ``PF`` + 5 digits, ``InterPro`` ``IPR`` + 6), a known ``kind`` and ``curation_status``, a ``domesticated`` row that says why
    (``kind_basis``) and no Pfam family that ``te_domains.tsv`` already holds (the two tables are kept apart, so one signature has one table)."""
    lines = [line.split("\t") for line in text.splitlines() if line.strip()]
    _require(bool(lines) and tuple(lines[0]) == TE_SIGNATURE_COLUMNS, f"{TE_SIGNATURES_TABLE}: the columns are {list(TE_SIGNATURE_COLUMNS)}")
    pfam: dict[str, set[str]] = {kind: set() for kind in TE_SIGNATURE_KINDS}
    interpro: dict[str, set[str]] = {kind: set() for kind in TE_SIGNATURE_KINDS}
    seen: set[str] = set()
    for number, cells in enumerate(lines[1:], start=2):
        where = f"{TE_SIGNATURES_TABLE} line {number}"
        _require(len(cells) == len(TE_SIGNATURE_COLUMNS), f"{where}: {len(cells)} cells, expected {len(TE_SIGNATURE_COLUMNS)}")
        row = dict(zip(TE_SIGNATURE_COLUMNS, cells, strict=True))
        accession, db, kind = row["accession"], row["db"], row["kind"]
        is_pfam = db == "Pfam" and _is_pfam(accession)
        is_interpro = db == "InterPro" and len(accession) == 9 and accession.startswith("IPR") and accession[3:].isdigit()
        _require(is_pfam or is_interpro, f"{where}: {accession!r} is no {db!r} accession (db is Pfam or InterPro)")
        _require(accession not in seen, f"{where}: {accession} is listed twice")
        seen.add(accession)
        _require(kind in TE_SIGNATURE_KINDS, f"{where}: kind {kind!r} is one of {list(TE_SIGNATURE_KINDS)}")
        _require(row["curation_status"] in ("confirmed", "proposed"), f"{where}: curation_status is confirmed or proposed")
        _require(bool(row["reason"]) and bool(row["name"]), f"{where}: a name and the reason (the decision that signed the row) are required")
        _require(kind != "domesticated" or bool(row["kind_basis"]), f"{where}: a domesticated row quotes InterPro's words in kind_basis")
        _require(accession not in te_pfam, f"{where}: {accession} is in te_domains.tsv already (a signature is in one table)")
        (pfam if is_pfam else interpro)[kind].add(accession)
    return {kind: (frozenset(pfam[kind]), frozenset(interpro[kind])) for kind in TE_SIGNATURE_KINDS}


def _cazy_rule(p8: Mapping[str, Any], vocab: Any) -> CazyRule | None:
    """P8's consensus block (T395, decision 45), checked against the vocabulary: each source is an annotator that emits
    its feature type, at least two annotators vote and no annotator is listed twice; ``None`` when P8 states none."""
    raw = p8.get("consensus")
    if raw is None:
        return None
    _require(isinstance(raw, Mapping), f"P8 consensus is a table, not {raw!r}")
    listed = raw.get("sources")
    _require(isinstance(listed, list) and bool(listed), "P8 consensus lists its sources (an annotator and a feature type each)")
    sources: list[CazySource] = []
    for entry in listed:
        _require(isinstance(entry, Mapping), f"P8 consensus source {entry!r} is a table")
        annotator, feature_types = entry.get("annotator"), entry.get("feature_types")
        qualifier, candidate = entry.get("family_qualifier"), entry.get("candidate_feature_type")
        label = entry.get("label") or annotator
        _require(
            isinstance(annotator, str)
            and annotator in vocab.annotators
            and isinstance(feature_types, list)
            and bool(feature_types)
            and all(isinstance(t, str) and t in vocab.feature_types for t in feature_types),
            f"P8 consensus source {entry!r}: an annotator and feature_types, a list of feature types of the vocabulary",
        )
        _require(len(set(feature_types)) == len(feature_types), f"P8 consensus source {annotator}: a feature type is listed once")
        for feature_type in feature_types:
            _require(
                any(emitter.annotator == annotator for emitter in vocab.feature_types[feature_type].emitters),
                f"P8 consensus source {annotator}: {feature_type} is not a feature type {annotator} emits",
            )
        _require(
            candidate is None or (isinstance(candidate, str) and candidate in feature_types),
            f"P8 consensus source {annotator}: candidate_feature_type is one of its feature_types, not {candidate!r}",
        )
        _require(qualifier is None or (isinstance(qualifier, str) and bool(qualifier)), f"P8 consensus source {annotator}: family_qualifier is a qualifier name")
        _require(isinstance(label, str) and bool(label), f"P8 consensus source {annotator}: a label")
        sources.append(CazySource(annotator, label, tuple(feature_types), qualifier, candidate))
    annotators = [source.annotator for source in sources]
    _require(len(set(annotators)) == len(annotators), "P8 consensus: an annotator is a source once (each votes once)")
    minimum = raw.get("min_annotators")
    _require(
        isinstance(minimum, int) and not isinstance(minimum, bool) and 2 <= minimum <= len(annotators),
        f"P8 consensus min_annotators is at least 2 (one annotator is no consensus) and at most the {len(annotators)} sources, not {minimum!r}",
    )
    return CazyRule(minimum, tuple(sources), str(raw.get("family_rule") or ""))


def parse_resources(
    policies_text: str | bytes,
    class_map_text: str | bytes,
    kos_text: str | bytes,
    te_table_text: str | bytes,
    ko_specificity_text: str | bytes,
    gpi_calibration_text: str | bytes | None = None,
    naming_text: str | bytes | None = None,
    product_name_files: Mapping[str, str | bytes] | None = None,
    tc_calls_text: str | bytes | None = None,
    reference_class_text: str | bytes | None = None,
    te_signatures_text: str | bytes | None = None,
    structure_te_text: str | bytes | None = None,
) -> Resources:
    """The resources (the policies, the class map, P4's KO list, the TE table the class map names and, since T776, the signed
    signatures added to it (``te_signatures_text``, the package's own when not given), the KO specificity
    table and the naming resource, the package's own when ``naming_text`` is not given, and the four naming tables of P18, the
    package's own unless ``product_name_files`` replaces some of them by resource path, and the table of reference entries and their class
    (T534), the package's own when ``reference_class_text`` is not given, and the list of transposon units of P2's review flag (T785), the package's own when ``structure_te_text``
    is not given), checked against the vocabulary and each other."""
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    def text(value: str | bytes) -> str:
        return value.decode("utf-8") if isinstance(value, bytes) else value

    vocab = vocabulary()
    policies = yaml.safe_load(text(policies_text))
    class_map = yaml.safe_load(text(class_map_text))
    kos_document = yaml.safe_load(text(kos_text))
    te = _te_table(text(te_table_text))
    te_signatures_source = text(te_signatures_text if te_signatures_text is not None else _resource_bytes("tf", "te_signatures_added.tsv"))
    te_signatures = _te_signatures(te_signatures_source, te)
    pfam_tables = {TE_DOMAINS_TABLE: te}
    signature_tables = {TE_SIGNATURES_TABLE: te_signatures}
    _require(isinstance(policies, Mapping) and isinstance(policies.get("policies"), Mapping), f"{POLICIES_FILE}: no policies")
    _require(tuple(policies.get("levels") or ()) == vocab.levels, f"{POLICIES_FILE}: levels must be the vocabulary's")
    named = set(policies["policies"])
    _require(named == {f"P{n}" for n in range(1, 21)}, f"{POLICIES_FILE}: every policy P1-P20 is data, once ({sorted(named)})")
    for name, entry in policies["policies"].items():
        _require(isinstance(entry, Mapping) and bool(entry.get("rule")), f"{POLICIES_FILE}: {name} states its rule")
    _require(policies.get("role_giving_max_level") in vocab.levels, f"{POLICIES_FILE}: role_giving_max_level")
    for cap in policies.get("caps") or ():
        _require(cap.get("max") in vocab.levels and str(cap.get("policy", "")).startswith("P"), f"{POLICIES_FILE}: bad cap {cap}")
    never = policies.get("never_informs_level") or {}
    for feature_type in [*(never.get("feature_types") or ()), *(never.get("feature_ids") or {}), *(never.get("qualifiers") or {})]:
        _require(feature_type in vocab.feature_types, f"{POLICIES_FILE}: {feature_type} is no feature type")
    for feature_type, wanted in (never.get("qualifiers") or {}).items():
        _require(
            isinstance(wanted, Mapping) and bool(wanted) and all(isinstance(values, list) and values for values in wanted.values()),
            f"{POLICIES_FILE}: never_informs_level qualifiers of {feature_type} is {{qualifier: [values]}}",
        )
    go = policies.get("go_hygiene")
    _require(isinstance(go, Mapping), f"{POLICIES_FILE}: go_hygiene is a mapping")
    _require(go.get("feature_type") in vocab.feature_types, f"{POLICIES_FILE}: go_hygiene feature_type is no feature type")
    for key in ("status_qualifier", "primary_id_qualifier", "tags_qualifier"):
        _require(isinstance(go.get(key), str) and bool(go[key]), f"{POLICIES_FILE}: go_hygiene {key}")
    _require(
        bool(go.get("never_informs_level_statuses")) and set(go["never_informs_level_statuses"]) <= set(GO_STATUS_KINDS),
        f"{POLICIES_FILE}: go_hygiene never_informs_level_statuses are kinds of go_status ({', '.join(GO_STATUS_KINDS)})",
    )
    _require(
        bool(go.get("not_product_evidence_tags")) and set(go["not_product_evidence_tags"]) <= set(GO_TAGS),
        f"{POLICIES_FILE}: go_hygiene not_product_evidence_tags are go tags ({', '.join(GO_TAGS)})",
    )
    _require(list(policies.get("flags") or ()) == list(vocab.flags), f"{POLICIES_FILE}: flags must be the vocabulary's")
    for key in ("p450_min_identity", "p450_min_coverage", "e3_min_identity"):
        _require(policies["policies"]["P1"].get(key) in TOOL_DEFAULTS["bgc_annotate"], f"P1 {key} names no threshold")
    # P16 (T438): E1 is blocked by these integrity labels only (and by a truncated one whose essential sites the alignment does not reach).
    p16 = policies["policies"]["P16"]
    severity = list((policies.get("integrity") or {}).get("severity") or ())
    _require(
        bool(p16.get("e1_blocking_integrity")) and set(p16["e1_blocking_integrity"]) <= set(severity) - {"competent"},
        "P16 e1_blocking_integrity lists integrity labels that are not competent",
    )
    # T820: the two kinds of integrity check, the Starship component states that are a domain-integrity verdict, and the label of a gene with no verdict
    integrity_rule = policies.get("integrity") or {}
    kinds_rule = integrity_rule.get("kinds")
    _require(
        isinstance(kinds_rule, Mapping)
        and bool(kinds_rule.get("qualifier"))
        and kinds_rule.get("default") in vocab.integrity_kinds
        and sorted(kinds_rule.get("precedence") or ()) == sorted(vocab.integrity_kinds),
        "integrity kinds names the qualifier of a row's kind, a default kind and the precedence of every kind of the vocabulary",
    )
    copies_rule = integrity_rule.get("copies")
    _require(
        isinstance(copies_rule, Mapping)
        and bool(copies_rule.get("qualifier"))
        and bool(copies_rule.get("best"))
        and sorted(copies_rule.get("best_order") or ()) == sorted(severity),
        "integrity copies names the qualifier of a best-copy row, its value and the order of every integrity label from the best",
    )
    positive_rule = integrity_rule.get("positive_only")
    _require(
        isinstance(positive_rule, Mapping)
        and bool(positive_rule.get("qualifier"))
        and bool(positive_rule.get("value"))
        and set(positive_rule.get("displaced_by") or ()) <= set(severity)
        and bool(positive_rule.get("displaced_by")),
        "integrity positive_only names a qualifier, its value and the labels of a row that reads residues and so stands over it",
    )
    _require(
        list((integrity_rule.get("sources") or {}).get("precedence") or ()) == list(INTEGRITY_SOURCES) and positive_rule.get("value") in INTEGRITY_SOURCES,
        "integrity sources precedence lists every source of GeneAnnotation.integrity_source, in the model's order",
    )
    components = integrity_rule.get("component_states")
    _require(
        isinstance(components, Mapping)
        and bool(components.get("feature_types"))
        and set(components["feature_types"]) <= set(vocab.feature_types)
        and bool(components.get("qualifier"))
        and components.get("kind") in vocab.integrity_kinds
        and isinstance(components.get("labels"), Mapping)
        and bool(components["labels"])
        and set(components["labels"].values()) <= {name for name, assessed in vocab.integrity.items() if assessed},
        "integrity component_states names feature types, the qualifier of a component's state, a kind and the verdict each state is",
    )
    no_verdict = integrity_rule.get("no_verdict")
    _require(
        isinstance(no_verdict, Mapping)
        and set(no_verdict) == {"enzyme_class", "other_class", "no_class"}
        and all(
            isinstance(entry, Mapping)
            and entry.get("integrity") in vocab.integrity
            and not vocab.integrity[entry["integrity"]]
            and (entry.get("kind") is None or entry["kind"] in vocab.integrity_kinds)
            for entry in no_verdict.values()
        ),
        "integrity no_verdict gives the label (never a verdict) and the kind of a gene with no verdict, by its class",
    )
    truncated = p16.get("e1_truncated_blocks_when")
    _require(
        isinstance(truncated, Mapping) and truncated.get("status") in severity and bool(truncated.get("qualifiers")),
        "P16 e1_truncated_blocks_when names an integrity label and the qualifiers of the sites that make it block",
    )
    for key in ("e1_unchecked_flag", "e1_truncated_flag"):
        _require(p16.get(key) in vocab.flags, f"P16 {key} is no flag of the vocabulary")
    signs = p16.get("enzyme_signs")
    _require(
        isinstance(signs, Mapping) and bool(signs.get("roles")) and set(signs["roles"]) <= set(vocab.roles),
        "P16 enzyme_signs lists the roles of the vocabulary that show a protein to be an enzyme",
    )
    as_reference = p16.get("e1_degraded_as_reference")
    _require(
        isinstance(as_reference, Mapping) and bool(as_reference.get("qualifier")) and as_reference.get("flag") in vocab.flags,
        "P16 e1_degraded_as_reference names the qualifier of a degraded row that lists the proteins lacking the residue, and a flag of the vocabulary",
    )
    asf_rule = p16.get("asf")
    _require(
        isinstance(asf_rule, Mapping) and asf_rule.get("annotator") in vocab.annotators and bool(asf_rule.get("integrity_domains")),
        "P16 asf names the annotator of antiSMASH's active-site finder rows and the domains whose state counts toward the gene's integrity",
    )
    _require(
        asf_rule.get("curation_status") in enz.POLICY_BLOCK_STATUSES,
        f"P16 asf states its curation_status ({', '.join(enz.POLICY_BLOCK_STATUSES)}): the domains that count toward a gene's integrity are a curated list",
    )
    _require(
        set(asf_rule["integrity_domains"]) <= set(asf_messages.load_table().domains),
        "P16 asf integrity_domains lists a domain antismash_asf_messages.yaml does not know",
    )
    p7 = policies["policies"]["P7"]
    _require(p7.get("family_level_switch") in TOOL_DEFAULTS["bgc_annotate"], "P7 names no switch")
    caps = p7.get("family_caps")
    _require(isinstance(caps, Mapping), "P7 family_caps is a mapping")
    _require(caps.get("unchecked_switch") in TOOL_DEFAULTS["bgc_annotate"], "P7 family_caps names no unchecked_switch")
    _require(caps.get("unchecked_flag") in vocab.flags, "P7 family_caps unchecked_flag is no flag of the vocabulary")
    _require(p7.get("not_assessed_flag") in vocab.flags, "P7 not_assessed_flag is no flag of the vocabulary")
    transport = p7.get("transport_role")
    _require(isinstance(transport, Mapping), "P7 transport_role is a mapping")
    _require(transport.get("switch") in TOOL_DEFAULTS["bgc_annotate"], "P7 transport_role names no switch")
    _require(transport.get("flag") in vocab.flags, "P7 transport_role flag is no flag of the vocabulary")
    _require(transport.get("role") in vocab.roles, "P7 transport_role role is no role of the vocabulary")
    votes = transport.get("votes")
    _require(isinstance(votes, list) and bool(votes), "P7 transport_role votes is a list")
    ids = [vote.get("id") for vote in votes]
    _require(len(set(ids)) == len(ids) and all(isinstance(i, str) and i for i in ids), "P7 transport_role votes have distinct ids")
    for vote in votes:
        where = f"P7 transport_role vote {vote.get('id')!r}"
        _require(vote.get("annotator") in vocab.annotators, f"{where}: annotator is no annotator of the vocabulary")
        _require(vote.get("feature_type") in vocab.feature_types, f"{where}: feature_type is no feature type of the vocabulary")
        for key in ("name", "label", "absent"):
            _require(isinstance(vote.get(key), str) and bool(vote[key]), f"{where}: {key} is a sentence")
        _require(
            not vote.get("tc_levels") or set(vote["tc_levels"]) <= {"family", "subfamily"},
            f"{where}: tc_levels are TC levels (family, subfamily)",
        )
        _require(
            vote.get("tc_classes_from") in (None, "membrane_tc_classes")
            and not (vote.get("tc_classes_from") and vote.get("tc_classes") is not None),
            f"{where}: tc_classes_from is membrane_tc_classes, and no list beside it",
        )
        if vote.get("tc_classes") is not None:
            _require(
                bool(vote["tc_classes"]) and set(vote["tc_classes"]) <= set(p7.get("membrane_tc_classes") or ()),
                f"{where}: tc_classes are membrane classes of P7",
            )
        if vote.get("accessions") is not None:
            _require(
                bool(vote["accessions"]) and all(_is_pfam(accession) for accession in vote["accessions"]),
                f"{where}: accessions are Pfam accessions",
            )
        _require(isinstance(vote.get("absent_detail"), str) and bool(vote["absent_detail"]), f"{where}: absent_detail is a sentence")
    _require(
        isinstance(transport.get("with_segment"), Mapping) and 1 <= int(transport["with_segment"].get("min_votes", 0)) <= len(votes),
        "P7 transport_role with_segment.min_votes is a count of the votes",
    )
    unknown = transport.get("unknown_topology")
    _require(isinstance(unknown, Mapping), "P7 transport_role unknown_topology is a mapping")
    _require(unknown.get("subfamily_of") in ids, "P7 transport_role unknown_topology.subfamily_of is a vote id")
    _require(
        bool(unknown.get("all_of")) and set(unknown["all_of"]) <= set(ids),
        "P7 transport_role unknown_topology.all_of lists vote ids",
    )
    _require(caps.get("max_level") in _LEVELS and bool(caps.get("levels")), "P7 family_caps has a max_level and the TC levels it caps")
    _require(
        bool(caps.get("putative_tc_classes")) and set(caps["putative_tc_classes"]) <= set(p7.get("membrane_tc_classes") or ()),
        "P7 family_caps putative_tc_classes are membrane classes (P7 membrane_tc_classes)",
    )
    for key in ("abc_nbd_pfam", "abc_tmd_pfam"):
        _require(bool(p7.get(key)) and all(_is_pfam(a) for a in p7[key]), f"P7 {key} lists Pfam accessions")
    orders = p7.get("abc_domain_order")
    _require(isinstance(orders, Mapping), "P7 abc_domain_order is a table (TC subfamily -> order)")
    for subfamily, order in orders.items():
        _require(
            _is_abc_subfamily(subfamily) and order in ABC_DOMAIN_ORDERS,
            f"P7 abc_domain_order {subfamily!r}: {order!r} (a TC subfamily of 3.A.1, then one of {', '.join(ABC_DOMAIN_ORDERS)})",
        )

    cazy = _cazy_rule(policies["policies"]["P8"], vocab)
    aa_families = policies["policies"]["P8"].get("cazy_families")
    _require(
        isinstance(aa_families, list) and bool(aa_families) and len(set(map(str, aa_families))) == len(aa_families)
        and all(str(f).startswith("AA") and str(f)[2:].isdigit() for f in aa_families),
        "P8 cazy_families lists CAZy auxiliary-activity families (AA<n>), once each (cazy_families.SM_OVERLAP_FAMILIES reads it)",
    )
    # T488 (comparison row C20): P11's exception names whose signal_peptide rows open it; applied once T283/T291 are built.
    listed: list[str] = []
    p11_sources = policies["policies"]["P11"].get("exception_gene_sources")
    _require(isinstance(p11_sources, list) and bool(p11_sources), "P11 exception_gene_sources lists the tools whose signal_peptide rows open the exception")
    for entry in p11_sources:
        tool = entry.get("tool") if isinstance(entry, Mapping) else None
        _require(isinstance(tool, str) and bool(tool) and tool not in listed, f"P11 exception_gene_sources: {entry!r} names a tool once")
        fallback_for = entry.get("only_when_not_run") or []
        _require(
            isinstance(fallback_for, list) and set(fallback_for) <= set(listed),
            f"P11 exception_gene_sources: {tool} reads only when tools listed before it did not run, not {fallback_for!r}",
        )
        listed.append(tool)
    _require(
        policies["policies"]["P14"].get("same_cazy_family_from") in (None, "P8"),
        "P14 same_cazy_family_from names P8's consensus sources, or is absent",
    )

    _require(isinstance(class_map, Mapping) and class_map.get("classes"), f"{CLASS_MAP_FILE}: no class")
    class_product_name_status = str(class_map.get("product_name_curation_status") or "auto")
    _require(class_product_name_status in CLASS_NAME_STATUSES, f"{CLASS_MAP_FILE}: product_name_curation_status is one of {', '.join(CLASS_NAME_STATUSES)}")
    class_map_status = str(class_map.get("curation_status") or "proposed")
    _require(class_map_status in CLASS_MAP_STATUSES, f"{CLASS_MAP_FILE}: curation_status is one of {', '.join(CLASS_MAP_STATUSES)}")
    roles = set(vocab.roles)
    classes: list[ProteinClass] = []
    for index, raw in enumerate(class_map["classes"]):
        class_id = str(raw.get("id") or "")
        where = f"{CLASS_MAP_FILE}: class {class_id or index}"
        _require(bool(class_id) and bool(raw.get("label")), f"{where}: id and label are required")
        _require(raw.get("role") is None or raw["role"] in roles, f"{where}: role {raw.get('role')!r} is not of §4.3")
        _require(raw.get("role") not in ("unknown", "unknown_conserved", "housekeeping_likely"), f"{where}: a class never gives {raw.get('role')} (§6.1)")
        match = raw.get("match") or {}
        any_matcher = _matcher(match.get("any") or {}, where, pfam_tables, signature_tables)
        all_matchers = tuple(
            _matcher(group, f"{where} all[{n}]", pfam_tables, signature_tables) for n, group in enumerate(match.get("all") or ())
        )
        none_matcher = _matcher(match["none"], f"{where} none", pfam_tables, signature_tables) if match.get("none") else None
        _require(set(match) <= {"any", "all", "none", "fallback"}, f"{where}: match keys are any, all, none and fallback, not {sorted(set(match) - {'any', 'all', 'none', 'fallback'})}")
        fallback_matcher = _matcher(match["fallback"], f"{where} fallback", pfam_tables, signature_tables) if match.get("fallback") else None
        _require(fallback_matcher is None or not fallback_matcher.empty, f"{where}: fallback matches nothing")
        _require(not any_matcher.empty or bool(all_matchers) or fallback_matcher is not None, f"{where}: matches nothing")
        subclass_from = raw.get("subclass_from")
        _require(subclass_from is None or subclass_from in vocab.feature_types, f"{where}: subclass_from {subclass_from}")
        subclass_qualifier = raw.get("subclass_qualifier") or {}
        _require(
            isinstance(subclass_qualifier, Mapping)
            and all(isinstance(values, list) and bool(values) for values in subclass_qualifier.values())
            and (not subclass_qualifier or subclass_from is not None),
            f"{where}: subclass_qualifier is a table (qualifier -> accepted values) of the subclass_from rows",
        )
        subclass_prefer = raw.get("subclass_prefer") or {}
        _require(
            isinstance(subclass_prefer, Mapping)
            and all(isinstance(values, list) and bool(values) for values in subclass_prefer.values())
            and (not subclass_prefer or subclass_from is not None),
            f"{where}: subclass_prefer is a table (qualifier -> preferred values) of the subclass_from rows",
        )
        subclass_prefixes = raw.get("subclass_prefixes") or []
        _require(
            isinstance(subclass_prefixes, list)
            and all(isinstance(prefix, str) and bool(prefix) for prefix in subclass_prefixes)
            and (not subclass_prefixes or subclass_from is not None),
            f"{where}: subclass_prefixes lists prefixes of the feature ids of the subclass_from rows",
        )
        subclass_fallback_prefixes = raw.get("subclass_fallback_prefixes") or []
        _require(
            isinstance(subclass_fallback_prefixes, list)
            and all(isinstance(prefix, str) and bool(prefix) for prefix in subclass_fallback_prefixes)
            and (not subclass_fallback_prefixes or bool(subclass_prefixes)),
            f"{where}: subclass_fallback_prefixes lists prefixes the subclass takes when no row has one of subclass_prefixes",
        )
        _require("product_name" in raw, f"{where}: product_name is required (a generic name, or null: policy P18)")
        product_name = raw["product_name"]
        _require(product_name is None or (isinstance(product_name, str) and bool(product_name.strip())), f"{where}: product_name is a name or null")
        product_name_last = raw.get("product_name_last", False)
        _require(isinstance(product_name_last, bool), f"{where}: product_name_last is true or false")
        _require(not product_name_last or product_name is not None, f"{where}: product_name_last needs a product_name")
        no_catalytic_residue = raw.get("no_catalytic_residue", False)
        _require(isinstance(no_catalytic_residue, bool), f"{where}: no_catalytic_residue is true or false")
        classes.append(
            ProteinClass(
                id=class_id,
                label=str(raw["label"]),
                role=raw.get("role"),
                enzyme=bool(raw.get("enzyme", True)),
                ec_prefixes=tuple(str(prefix) for prefix in raw.get("ec_prefixes") or ()),
                core_compatible=bool(raw.get("core_compatible", False)),
                sm_oxidoreductase=bool(raw.get("sm_oxidoreductase", False)),
                cazy_auxiliary_activity=bool(raw.get("cazy_auxiliary_activity", False)),
                subclass_from=subclass_from,
                any=any_matcher,
                all=all_matchers,
                none=none_matcher,
                precedence=index,
                subclass_qualifier=tuple((str(key), tuple(values)) for key, values in sorted(subclass_qualifier.items())),
                subclass_prefer=tuple((str(key), tuple(values)) for key, values in sorted(subclass_prefer.items())),
                subclass_prefixes=tuple(str(prefix) for prefix in subclass_prefixes),
                subclass_fallback_prefixes=tuple(str(prefix) for prefix in subclass_fallback_prefixes),
                product_name=product_name,
                product_name_last=product_name_last,
                no_catalytic_residue=no_catalytic_residue,
                ec_defines=tuple(str(prefix) for prefix in raw.get("ec_defines") or ()),
                label_step_0=str(raw["label_step_0"]) if raw.get("label_step_0") else None,
                fallback=fallback_matcher,
            )
        )
    ids = [entry.id for entry in classes]
    _require(len(ids) == len(set(ids)), f"{CLASS_MAP_FILE}: a class id is listed twice")
    try:  # T534: the EC groups that define a class, inside each class's allow-list, once each
        ec_defining = refclass.defining_prefixes((entry.id, entry.ec_defines, entry.ec_prefixes) for entry in classes)
        reference_names = refclass.parse_table(
            refclass.package_table_text() if reference_class_text is None else text(reference_class_text), ids
        )
    except refclass.ReferenceClassError as exc:
        raise ReconciliationResourceError(f"{CLASS_MAP_FILE} / {refclass.TABLE_NAME}: {exc}") from exc
    p1_reference = policies["policies"]["P1"].get("class_from_reference")
    _require(
        isinstance(p1_reference, Mapping)
        and p1_reference.get("database") == refclass.DATABASE
        and list(p1_reference.get("routes") or ()) == [refclass.ROUTE_EC, refclass.ROUTE_NAME_TABLE]
        and isinstance(p1_reference.get("name_table_needs_shown_activity"), bool)
        and all(isinstance(p1_reference.get(key), str) and p1_reference[key] for key in ("ec_qualifier", "ec_normalised_qualifier")),
        "P1 class_from_reference names the database, the two routes (ec, name_table), the EC qualifiers and name_table_needs_shown_activity",
    )
    p12 = policies["policies"]["P12"]
    _require(p12.get("class") in ids, "P12 names the transcription-factor class of the class map")
    _require(
        [entry.id for entry in classes if entry.role == "regulation"] == [p12["class"]],
        "P12: only the transcription-factor class gives regulation",
    )
    # T484 (comparison rows B23, B27): P12's review flags are data; each names a flag of the vocabulary and a feature type of it.
    review = p12.get("review")
    _require(isinstance(review, Mapping), "P12 review is a mapping")
    for key in ("without_dbd_flag", "split_flag", "zn2cys6_flag"):
        _require(review.get(key) in vocab.flags, f"P12 review {key} is no flag of the vocabulary")
    for key in ("candidate_feature_type", "family_feature_type", "subtype_feature_type"):
        _require(review.get(key) in vocab.feature_types, f"P12 review {key} is no feature type")
    for key in ("candidate_id", "basis_qualifier", "non_dbd_basis", "zn2cys6_only_qualifier", "spacing_qualifier", "canonical_key", "fungal_specific_qualifier", "zn2cys6_integrity_pfam"):
        _require(isinstance(review.get(key), str) and bool(review[key]), f"P12 review {key} is a non-empty string")
    # T785 (the user's decision of 2026-11-12, option A): P2's review flag for a dark gene whose structural neighbour is a transposon protein. It names a flag, the final roles it applies to, the
    # feature type it reads and the package table that lists the units; it changes no role, class, level or name.
    p2 = policies["policies"]["P2"]
    te_like = p2.get("te_like")
    _require(isinstance(te_like, Mapping), "P2 te_like is a mapping")
    _require(te_like.get("flag") == ste.FLAG and ste.FLAG in vocab.flags, f"P2 te_like flag is {ste.FLAG}, a flag of the vocabulary")
    _require(bool(te_like.get("roles")) and set(te_like["roles"]) <= {"unknown", "unknown_conserved"}, "P2 te_like roles are unknown and/or unknown_conserved: the flag is for a dark gene")
    _require(te_like.get("feature_type") == STRUCTURE_HIT and STRUCTURE_HIT in vocab.feature_types, "P2 te_like reads the structure_hit rows")
    _require(te_like.get("table") == ste.TABLE_NAME, f"P2 te_like table is {ste.TABLE_NAME}")
    try:
        structure_te = ste.parse_rules(
            text(structure_te_text) if structure_te_text is not None else ste.package_text(*ste.TABLE_PATH),
            text(te_table_text),
            te_signatures_source,
        )
    except ste.TeLikeError as exc:
        raise ReconciliationResourceError(f"{ste.TABLE_NAME}: {exc}") from exc
    # T484 (comparison row B21): the fused-gene-model flag, its classes' roles and the domains of the cited natural fusions.
    fused = policies.get("fused_gene_models")
    _require(isinstance(fused, Mapping), "fused_gene_models is a mapping")
    _require(fused.get("flag") in vocab.flags, "fused_gene_models flag is no flag of the vocabulary")
    _require(fused.get("span_feature_type") in vocab.feature_types, "fused_gene_models span_feature_type is no feature type")
    _require(bool(fused.get("roles")) and set(fused["roles"]) <= set(vocab.roles), "fused_gene_models roles are roles of the vocabulary")
    _require(
        bool(fused.get("exempt_roles"))
        and set(fused["exempt_roles"]) <= set(vocab.roles)
        and {"scaffold_biosynthesis"} <= set(fused["exempt_roles"])
        and not set(fused["roles"]) & set(fused["exempt_roles"]),
        "fused_gene_models: exempt_roles are roles of the vocabulary, hold scaffold_biosynthesis (PKS/NRPS modules are cited natural "
        "fusions) and share none with roles",
    )
    _require(
        bool(fused.get("cited_partner_pfams")) and all(_is_pfam(acc) for acc in fused["cited_partner_pfams"]),
        "fused_gene_models cited_partner_pfams lists Pfam accessions",
    )
    _require(
        [entry.id for entry in classes if entry.role == "starship_machinery"] == ["starship_captain", "starship_family_component"],
        "P5: one class for the captain and one for the genes of the other starfish families",
    )
    p5_expected = policies["policies"]["P5"].get("expected_class_overrides")
    _require(
        isinstance(p5_expected, Mapping)
        and p5_expected.get("curation_status") in enz.POLICY_BLOCK_STATUSES
        and isinstance(p5_expected.get("classes"), list)
        and len(set(p5_expected["classes"])) == len(p5_expected["classes"])
        and all(isinstance(name, str) and name in ids for name in p5_expected["classes"])
        and not {entry.id for entry in classes if entry.role == "starship_machinery"} & set(p5_expected["classes"]),
        "P5 expected_class_overrides is {curation_status, classes}: class ids of the class map, each once, none of them a Starship class",
    )
    p5_types = policies["policies"]["P5"].get("feature_types")
    _require(
        isinstance(p5_types, list) and p5_types[:1] == [policies["policies"]["P5"]["feature_type"]] and set(p5_types) <= set(vocab.feature_types) and len(set(p5_types)) == len(p5_types),
        "P5 feature_types lists the captain's feature type first and only feature types of the vocabulary, once each",
    )
    _require(policies["policies"]["P1"].get("p450_class") in ids, "P1 names the P450 class")
    for key in ("hydrolase_class", "partner_class"):
        _require(policies["policies"]["P9"].get(key) in ids, f"P9 {key} names a class")
    # P10 (decision 42, T354): two disjoint lists of miners (a core call's feature id is <miner>:<label>, so a miner name
    # holds no colon), and the labels of a rule-based miner that are ML votes.
    p10 = policies["policies"]["P10"]

    def names(value: Any, colon: bool = False) -> bool:
        return (
            isinstance(value, list)
            and all(isinstance(name, str) and name.strip() == name and bool(name) and (colon or ":" not in name) for name in value)
            and len(set(value)) == len(value)
        )

    for key in ("rule_based_miners", "ml_miners"):
        _require(names(p10.get(key)), f"P10 {key} lists miner names, each once ({p10.get(key)!r})")
    both = sorted(set(p10["rule_based_miners"]) & set(p10["ml_miners"]))
    _require(not both, f"P10: a miner is rule-based or ML, not both ({', '.join(both)})")
    ml_labels = p10.get("ml_labels", {})
    _require(isinstance(ml_labels, Mapping), f"P10 ml_labels is a table (rule-based miner -> labels), not {ml_labels!r}")
    for miner, labels in ml_labels.items():
        _require(
            miner in p10["rule_based_miners"] and bool(labels) and names(labels, colon=True),
            f"P10 ml_labels {miner!r}: {labels!r} (a miner of rule_based_miners, then the labels of its calls that are ML votes)",
        )
    # Whether a core call of the BGC Mining detectors gives the gene its role over the gene's class (true), or only when no
    # class or reference of another role contradicts it at the same or a stronger level (false); the second switch does the
    # same for an ML core vote with no rule-based call (f-BGM, CoreFinder's biosynthetic label, FunBGCeX's RiPP PP). The
    # next two say when a call that prevails still gives way: to a core_compatible class, and (an ML vote alone) to any
    # class or reference vote and to P4.
    for key in ("core_call_prevails", "ml_core_vote_prevails", "core_compatible_class_keeps_role", "ml_vote_yields"):
        _require(isinstance(p10.get(key), bool), f"P10 {key} is true or false ({p10.get(key)!r})")
    # The reference that decides over a core call: databases P1 reads a role from, at one evidence level.
    outranking = p10.get("outranking_reference")
    _require(
        isinstance(outranking, Mapping) and set(outranking) == {"databases", "level"} and names(outranking.get("databases")),
        f"P10 outranking_reference is a table with databases (a list of names, each once; empty: no reference outranks a call) and level ({outranking!r})",
    )
    known_databases = set(policies["policies"]["P1"].get("reference_roles") or {})
    unknown = sorted(set(outranking["databases"]) - known_databases)
    _require(not unknown, f"P10 outranking_reference names a database P1 reads no role from: {', '.join(unknown)} (P1 reference_roles: {', '.join(sorted(known_databases))})")
    _require(outranking["level"] in vocabulary().levels, f"P10 outranking_reference level is an evidence level ({outranking['level']!r})")
    # The labels of a rule-based miner that cast no role vote.
    no_role = p10.get("no_role_labels")
    _require(isinstance(no_role, Mapping), f"P10 no_role_labels is a table (rule-based miner -> labels; empty: every label casts a vote), not {no_role!r}")
    for miner, labels in no_role.items():
        _require(
            miner in p10["rule_based_miners"] and bool(labels) and names(labels, colon=True),
            f"P10 no_role_labels {miner!r}: {labels!r} (a miner of rule_based_miners, then the labels of its calls that cast no role vote)",
        )
        twice = sorted(set(labels) & set(ml_labels.get(miner) or ()))
        _require(not twice, f"P10: a label of {miner} is an ML vote or casts no role vote, not both ({', '.join(twice)})")
    # The scaffold classes whose enzyme is a scaffold enzyme in one kind of cluster and a tailoring enzyme in another, and the flag such a gene carries beside another scaffold gene.
    ambiguous = p10.get("core_or_tailoring")
    _require(
        isinstance(ambiguous, Mapping) and set(ambiguous) == {"flag", "classes"} and names(ambiguous.get("classes")),
        f"P10 core_or_tailoring is a table with flag and classes (class ids, each once; empty: no gene carries the flag) ({ambiguous!r})",
    )
    _require(ambiguous["flag"] in vocab.flags, "P10 core_or_tailoring flag is no flag of the vocabulary")
    role_of_class = {entry.id: entry.role for entry in classes}
    for class_id in ambiguous["classes"]:
        _require(
            role_of_class.get(class_id) == p10["role"],
            f"P10 core_or_tailoring {class_id!r}: a class of the class map whose role is {p10['role']} (the flag is for a gene that keeps that role)",
        )
    # P1's role corrections: a reference whose recorded categories are read as another role.
    roles_known = set(vocabulary().roles)
    for database, rule in (policies["policies"]["P1"].get("reference_roles") or {}).items():
        corrections = rule.get("role_corrections") or []
        _require(isinstance(corrections, list), f"P1 reference_roles {database} role_corrections is a list ({corrections!r})")
        seen_corrections: set[tuple[str, str]] = set()
        for correction in corrections:
            ok = (
                isinstance(correction, Mapping)
                and {"entry", "protein", "recorded", "role"} <= set(correction)
                and all(isinstance(correction[key], str) and correction[key] for key in ("entry", "protein", "role"))
                and isinstance(correction["recorded"], list)
                and bool(correction["recorded"])
                and all(isinstance(category, str) and category for category in correction["recorded"])
            )
            _require(ok, f"P1 reference_roles {database} role_corrections: {correction!r} (entry, protein, recorded: the categories the reference records, role)")
            _require(bool(rule.get("from_qualifier")), f"P1 reference_roles {database} role_corrections needs from_qualifier: a correction answers recorded categories")
            _require(correction["role"] in roles_known, f"P1 reference_roles {database} role_corrections {correction['entry']}:{correction['protein']}: {correction['role']!r} is no role of the vocabulary")
            key = (correction["entry"], _bare_accession(correction["protein"]))
            _require(key not in seen_corrections, f"P1 reference_roles {database} role_corrections lists {key[0]}:{key[1]} twice")
            seen_corrections.add(key)
        # P1's curated reference roles: a reviewed entry whose FUNCTION statement documents a role the source records in no category.
        curated = rule.get("curated_roles")
        bases = rule.get("bases")
        _require(
            (curated is None) == (bases is None),
            f"P1 reference_roles {database}: curated_roles and bases come together ({curated!r}, {bases!r})",
        )
        if curated is None:
            continue
        _require(isinstance(curated, list) and bool(curated), f"P1 reference_roles {database} curated_roles is a non-empty list ({curated!r})")
        _require(
            isinstance(rule.get("from_accession"), str) and bool(rule["from_accession"]),
            f"P1 reference_roles {database} curated_roles needs from_accession: the qualifier that carries the reference's accession",
        )
        _require(
            not rule.get("from_qualifier") and not rule.get("when_qualifier"),
            f"P1 reference_roles {database}: curated_roles reads accessions, not a category or a reaction qualifier",
        )
        _require(isinstance(bases, Mapping) and bool(bases), f"P1 reference_roles {database} bases is a non-empty table of basis to role ({bases!r})")
        for basis, role in bases.items():
            _require(
                isinstance(basis, str) and bool(basis) and isinstance(role, str) and role in roles_known,
                f"P1 reference_roles {database} bases {basis!r}: {role!r} is no role of the vocabulary",
            )
        seen_curated: set[str] = set()
        for entry in curated:
            fields = ("accession", "gene", "organism", "basis", "sentence")
            ok = (
                isinstance(entry, Mapping)
                and {*fields, "entry_version"} <= set(entry)
                and all(isinstance(entry[field], str) and entry[field] for field in fields)
                and isinstance(entry["entry_version"], int)
                and not isinstance(entry["entry_version"], bool)
                and entry["entry_version"] > 0
            )
            _require(ok, f"P1 reference_roles {database} curated_roles: {entry!r} (accession, entry_version, gene, organism, basis, sentence)")
            _require(
                entry["basis"] in bases,
                f"P1 reference_roles {database} curated_roles {entry['accession']}: {entry['basis']!r} is no basis of bases ({_and(sorted(bases))})",
            )
            accession = _bare_accession(str(entry["accession"]))
            _require(accession not in seen_curated, f"P1 reference_roles {database} curated_roles lists {accession} twice")
            seen_curated.add(accession)

    # P4 (decision 44, card T392): a gene whose class gives a role at role_giving_max_level or stronger keeps it, and P4
    # only flags it; the switch is data so a reader of the policies sees the rule, and a test flips it (T346's rule).
    _require(isinstance(policies["policies"]["P4"].get("class_role_kept"), bool), "P4 class_role_kept is true or false")
    _require(isinstance(policies["policies"]["P4"].get("require_ko_support"), bool), "P4 require_ko_support is true or false")
    _require(isinstance(policies["policies"]["P12"].get("yield_to_enzyme_class"), bool), "P12 yield_to_enzyme_class is true or false")
    try:
        enzyme_rule = enz.parse_rule(
            policies["policies"]["P20"],
            policies["policies"]["P1"].get("cluster_membership"),
            vocab=vocab,
            go_hygiene=go,
            p12_role=policies["policies"]["P12"].get("role"),
        )
    except enz.EnzymeRoleError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc
    try:
        ko_rule = ko_ev.parse_rule(
            policies.get("ko_evidence"), vocab.feature_types, vocab.annotators, TOOL_DEFAULTS["bgc_annotate"]
        )
        ko_specificity = ko_ev.parse_specificity(ko_specificity_text)
    except ko_ev.KoEvidenceError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc
    _require(
        ko_rule.feature_type == policies["policies"]["P4"]["feature_type"],
        "ko_evidence and P4 read the same feature type (kegg_ko)",
    )
    try:
        ec_rule = ec_con.parse_rule(policies["policies"]["P17"], vocab, TOOL_DEFAULTS["bgc_annotate"])
    except ec_con.EcConsensusError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc
    try:
        virulence = vax.parse_rule(
            policies["policies"]["P19"],
            feature_types=vocab.feature_types,
            annotators=vocab.annotators,
            secretion_gate=(policies.get("virulence") or {}).get("secretion_gate") or {},  # T681's gate rule, in the same file: P19 applies it and types none of it twice
        )
    except vax.VirulenceRuleError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc
    try:
        resistance = rb.parse_rule(
            policies["policies"]["P6"],
            feature_types=vocab.feature_types,
            annotators=vocab.annotators,
            roles=vocab.roles,
            never_informs_level=(policies.get("never_informs_level") or {}).get("feature_types") or (),
            caps=policies.get("caps") or (),
            class_feature_types=_class_feature_types(classes),
            reference_feature_type=policies["policies"]["P1"]["feature_type"],
        )
    except rb.ResistanceRuleError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc
    # decision 80 (T694): antiSMASH's generic rows for a Resfams hit count at E5 like the bacterial_amr_model_hit row; an edit that takes the cap away fails here, loudly
    for probe in _RESFAMS_GENERIC_ROWS:
        _require(
            _apply_caps("E3", probe, _CapsOnly(policies))[0] == "E5",
            f"{POLICIES_FILE}: caps no longer hold antiSMASH's generic row of a Resfams hit ({probe.feature_type} {probe.feature_id}) at E5",
        )
    try:
        product_policy = pn.parse_policy(policies["policies"]["P18"], vocab, TOOL_DEFAULTS["bgc_annotate"])
        product_rules = pn.parse_rules(product_name_files)
        product_rules.check_classes((entry.id for entry in classes), product_policy.scaffold_classes)
        product_rules.check_signatures(product_policy)
        named_products = [entry.product_name for entry in classes if entry.product_name] + product_rules.architecture.names() + product_rules.templates.names()
        bad = [(name, why) for name in named_products if (why := product_rules.name_rules.qc(name))]
        _require(not bad, f"{CLASS_MAP_FILE} and the naming tables write names that fail the QC of name_rules.yaml: {bad[:3]}")
    except pn.ProductNameError as exc:
        raise ReconciliationResourceError(f"{POLICIES_FILE}: {exc}") from exc

    # T481: the localization additions and the secretion section name thresholds that exist, features of the vocabulary and
    # the classes the model knows.
    loc_rule = policies["localization"]
    _require(
        loc_rule.get("partial_min_fraction") in TOOL_DEFAULTS["bgc_annotate"],
        f"{POLICIES_FILE}: localization partial_min_fraction names no threshold",
    )
    secretion = policies.get("secretion")
    _require(isinstance(secretion, Mapping), f"{POLICIES_FILE}: no secretion section")
    _require(
        secretion.get("gpi_proxy_min_ppv") in TOOL_DEFAULTS["bgc_annotate"],
        f"{POLICIES_FILE}: secretion gpi_proxy_min_ppv names no threshold",
    )
    for feature_type in (
        secretion["signal_peptide"]["feature_type"],
        secretion["er_retention"]["feature_type"],
    ):
        _require(feature_type in vocab.feature_types, f"{POLICIES_FILE}: secretion names {feature_type}, which is no feature type")
    # T501: a TM source may name the feature type of the rows that say it did not assess a protein; the P7 flag for it exists
    for source in policies["tm_count_sources"]:
        not_assessed = source.get("not_assessed_feature_type")
        _require(
            not_assessed is None or not_assessed in vocab.feature_types,
            f"{POLICIES_FILE}: tm_count_sources names {not_assessed}, which is no feature type",
        )
    _require(
        any(source.get("not_assessed_feature_type") for source in policies["tm_count_sources"]),
        f"{POLICIES_FILE}: no TM source names a not_assessed_feature_type",
    )
    # T681: TargetP 2.0 as a second opinion: its tool, the rows of its signal-peptide call, the one class and the one reason it adds
    targetp = secretion.get("targetp")
    _require(isinstance(targetp, Mapping), f"{POLICIES_FILE}: secretion has no targetp section")
    _require(
        targetp["signal_peptide"]["feature_type"] in vocab.feature_types,
        f"{POLICIES_FILE}: secretion targetp names {targetp['signal_peptide']['feature_type']}, which is no feature type",
    )
    _require(
        targetp["only_class"] in get_args(SecretionClass) and targetp["disagreement_reason"] in get_args(SecretionReason),
        f"{POLICIES_FILE}: secretion targetp names a class or a reason the model does not know",
    )
    _require(
        list(secretion.get("classes") or ()) == list(get_args(SecretionClass)),
        f"{POLICIES_FILE}: secretion classes must be the model's SecretionClass ({list(get_args(SecretionClass))})",
    )
    _require(
        set(secretion["tm_helix_feature_ids"]) == {source["tool"] for source in policies["tm_count_sources"]},
        f"{POLICIES_FILE}: secretion names the transmembrane helices of every TM source",
    )

    _require(
        cazy is not None or not any(c.any.cazy_consensus or any(g.cazy_consensus for g in c.all) for c in classes),
        f"{CLASS_MAP_FILE}: a class names cazy_consensus but P8 states no consensus",
    )
    _require(isinstance(kos_document, Mapping) and isinstance(kos_document.get("kos"), list), f"{KO_FILE}: kos is a list")
    kos = frozenset(str(ko) for ko in kos_document["kos"])
    _require(all(ko.startswith("K") and ko[1:].isdigit() for ko in kos), f"{KO_FILE}: a KO is K followed by digits")
    ko_maps: dict[str, set[str]] = {}
    for entry in kos_document.get("maps") or ():
        _require(isinstance(entry, Mapping) and str(entry.get("id", "")).startswith("map"), f"{KO_FILE}: a map has an id mapNNNNN")
        for ko in entry.get("kos") or ():
            ko_maps.setdefault(str(ko), set()).add(str(entry["id"]))
    return Resources(
        policies=policies,
        classes=tuple(classes),
        kos=kos,
        ko_document=kos_document,
        policies_sha256=_sha256(text(policies_text)),
        class_map_sha256=_sha256(
            _canonical(
                {
                    "class_map": _sha256(text(class_map_text)),
                    "te_domains": _sha256(text(te_table_text)),
                    "te_signatures_added": _sha256(te_signatures_source),
                }
            )
        ),
        ko_sha256=_sha256(text(kos_text)),
        te_table_sha256=_sha256(text(te_table_text)),
        te_signatures_sha256=_sha256(te_signatures_source),
        versions={
            "policies": str(policies.get("version")),
            "class_map": str(class_map.get("version")),
            "primary_metabolism_kos": str(kos_document.get("version")),
        },
        ko_maps={ko: tuple(sorted(maps)) for ko, maps in sorted(ko_maps.items())},
        cazy=cazy,
        ko_rule=ko_rule,
        ko_specificity=ko_specificity,
        gpi_calibration=parse_calibration(gpi_calibration_text) if gpi_calibration_text is not None else None,
        ec_rule=ec_rule,
        uninformative=(
            naming.load_uninformative_products() if naming_text is None else naming.parse_uninformative_products(naming_text)
        ),
        product_policy=product_policy,
        product_names=product_rules,
        product_specific_ecs=frozenset(
            ec for ko in ko_specificity.flags for ec in ko_specificity.ecs_of(ko) if ec.count(".") == 3 and "-" not in ec
        ),
        tc_calls=tcdb_tr.load_rules() if tc_calls_text is None else tcdb_tr.parse_rules(tc_calls_text),
        ec_defining=ec_defining,
        reference_names=reference_names,
        virulence=virulence,
        resistance=resistance,
        structure_te=structure_te,
        enzyme_role=enzyme_rule,
        class_product_name_status=class_product_name_status,
        class_map_status=class_map_status,
    )


@cache
def load_resources() -> Resources:
    """The package's resources, read and checked once."""
    return parse_resources(
        _resource_bytes(POLICIES_FILE),
        _resource_bytes(CLASS_MAP_FILE),
        _resource_bytes(KO_FILE),
        _resource_bytes("tf", "te_domains.tsv"),
        _resource_bytes(*ko_ev.SPECIFICITY_PATH),
        calibration_bytes(),
    )


def thresholds() -> dict[str, Any]:
    """The values of ``TOOL_DEFAULTS["bgc_annotate"]`` reconciliation reads (read at each call, so a test may set one)."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    return {key: section[key] for key in THRESHOLD_KEYS}


def policies_sha256(res: Resources, values: Mapping[str, Any]) -> str:
    """The first part of the reconciliation version: the policies as applied (the file, the values it reads, the KO
    list and the KO specificity table, and the GPI proxy's calibration when there is one), §6.1 rule 2."""
    payload: dict[str, Any] = {
        "policies": res.policies_sha256,
        "thresholds": dict(values),
        "kos": res.ko_sha256,
        "ko_specificity": res.ko_specificity.sha256 if res.ko_specificity is not None else None,
        "naming": res.uninformative.sha256,  # T475: the list decides which input product is kept, so it is part of the version
        "product_names": res.product_names.sha256,  # T476: the four tables that decide the predicted names
        "tc_transport_calls": res.tc_calls.sha256,  # T539: which TCDB calls count as transport (the list, the subclasses)
        "reference_names": res.reference_names.sha256,  # T534: the PI's table of reference entries and their class decides a gene's class
        "structure_te_like": res.structure_te.sha256,  # T785: the list that decides P2's review flag (it changes no role, class, level or name)
    }
    if res.gpi_calibration is not None:  # T481: the GPI proxy's measurement decides whether the proxy is used
        payload["gpi_proxy_calibration"] = res.gpi_calibration.sha256
    return _sha256(_canonical(payload))


def reconciliation_version(res: Resources, values: Mapping[str, Any]) -> str:
    """``<sha256 of policies>-<sha256 of class map>-<vocabulary version>`` (§6.1 rule 2)."""
    return f"{policies_sha256(res, values)}-{res.class_map_sha256}-{vocabulary().version}"


def resource_databases(res: Resources) -> list[AnnotationDatabase]:
    """The resources as the databases of reconciliation's tool run (their own ``version`` and sha256): the policies, the class
    map, the KO list, the KO specificity table and the list of uninformative products (T475), and the GPI proxy's calibration when
    there is one (T481)."""
    specificity = res.ko_specificity
    databases = [
        AnnotationDatabase(name=POLICIES_FILE, version=res.versions["policies"], sha256=res.policies_sha256, version_source="live"),
        AnnotationDatabase(name=CLASS_MAP_FILE, version=res.versions["class_map"], sha256=res.class_map_sha256, version_source="live"),
        AnnotationDatabase(
            name=KO_FILE, version=res.versions["primary_metabolism_kos"], sha256=res.ko_sha256, version_source="live"
        ),
        AnnotationDatabase(
            name=KO_SPECIFICITY_FILE,
            version=specificity.version if specificity is not None else "none",
            sha256=specificity.sha256 if specificity is not None else None,
            version_source="live",
        ),
        AnnotationDatabase(name=NAMING_FILE, version=res.uninformative.version, sha256=res.uninformative.sha256, version_source="live"),
        AnnotationDatabase(name=refclass.TABLE_NAME, version=res.reference_names.version, sha256=res.reference_names.sha256, version_source="live"),
        *(
            AnnotationDatabase(name=name, version=version, sha256=digest, version_source="live")
            for name, version, digest, _status in res.product_names.tables()
        ),
    ]
    databases.append(AnnotationDatabase(name=TC_CALLS_NAME, version=res.tc_calls.version, sha256=res.tc_calls.sha256, version_source="live"))  # T539
    if res.structure_te.version:  # T785: a list that fires nothing (the flag switched off in a test) is not a database
        databases.append(AnnotationDatabase(name=ste.TABLE_NAME, version=res.structure_te.version, sha256=res.structure_te.sha256, version_source="live"))
    if res.gpi_calibration is not None:
        databases.append(
            AnnotationDatabase(
                name=GPI_CALIBRATION_NAME,
                version=str(res.gpi_calibration.record.get("measured_on") or "unrecorded"),
                sha256=res.gpi_calibration.sha256,
                version_source="live",
            )
        )
    return databases


# --------------------------------------------------------------------------- the rows


_LEVELS = ("E1", "E2", "E3", "E4", "E5")


#: The feature type of the opt-in structure search (T287 split (b)): E4 evidence of a class and a name, never of a role (policy P2).
STRUCTURE_HIT = "structure_hit"


def _rank(level: str) -> int:
    return _LEVELS.index(level)


def _weaker(level: str, cap: str) -> str:
    """The weaker of two levels (the cap a row cannot rise above)."""
    return level if _rank(level) >= _rank(cap) else cap


def _stronger(*levels: str) -> str:
    return min(levels, key=_rank) if levels else "E5"


@dataclass(frozen=True)
class Row:
    """One evidence row as reconciliation reads it (the fields of spec §3.1 it uses)."""

    evidence_id: str
    annotator: str
    tool: str
    feature_type: str
    feature_id: str
    feature_label: str | None
    evidence_class: str
    level_hint: str
    qualifiers: Mapping[str, Any] = field(default_factory=dict)
    q_start: int | None = None
    q_end: int | None = None
    score: float | None = None
    identity: float | None = None
    q_coverage: float | None = None
    t_coverage: float | None = None
    db_name: str | None = None
    tool_version: str | None = None
    #: The release of the database the row's signature belongs to (``Pfam`` 38.2): rung N6c of the naming records it (T778).
    db_version: str | None = None

    @classmethod
    def of(cls, evidence: AnnotationEvidence) -> Row:
        return cls(
            evidence_id=evidence.evidence_id,
            annotator=evidence.annotator,
            tool=evidence.tool,
            feature_type=evidence.feature_type,
            feature_id=evidence.feature_id,
            feature_label=evidence.feature_label,
            evidence_class=evidence.evidence_class,
            level_hint=evidence.level_hint,
            qualifiers=evidence.qualifiers,
            q_start=evidence.q_start,
            q_end=evidence.q_end,
            score=evidence.score,
            identity=evidence.identity,
            q_coverage=evidence.q_coverage,
            t_coverage=evidence.t_coverage,
            db_name=evidence.db_name,
            tool_version=evidence.tool_version,
            db_version=evidence.db_version,
        )


def _qualifier_matches(row: Row, wanted: Mapping[str, Sequence[Any]] | None) -> bool:
    return all(row.qualifiers.get(key) in tuple(values) for key, values in (wanted or {}).items())


def _apply_caps(level: str, row: Row, res: Resources) -> tuple[str, list[str]]:
    """``level`` held to the policies' ``caps`` that match ``row`` (P2, P3, P11, P15 ...), and the policies that held it. The one place the caps are applied: a level (of a gene's row, T279; of
    a row of the virulence axis, T686) never rises above what they say."""
    capped: list[str] = []
    for cap in res.policies.get("caps") or ():
        if cap.get("evidence_class") and row.evidence_class != cap["evidence_class"]:
            continue
        if cap.get("feature_type") and row.feature_type != cap["feature_type"]:
            continue
        if cap.get("feature_id_prefixes") and not row.feature_id.startswith(tuple(cap["feature_id_prefixes"])):
            continue
        if cap.get("feature_ids") and row.feature_id not in set(cap["feature_ids"]):  # T694: an exact id (antiSMASH's gene kind `resistance`), not a prefix
            continue
        if not _qualifier_matches(row, cap.get("qualifier")):
            continue
        if _rank(cap["max"]) > _rank(level):
            level = cap["max"]
            capped.append(str(cap["policy"]))
    return level, capped


@dataclass(frozen=True)
class _CapsOnly:
    """The one thing :func:`_apply_caps` reads of the resources, for a check made while the resources are still being loaded."""

    policies: Mapping[str, Any]


#: antiSMASH's generic rows for a Resfams hit as ``antismash_harvest`` writes them (T690): the gene function of the ``resist`` tool and the gene kind ``resistance``. Decision 80 (T694) holds both
#: at E5 like the ``bacterial_amr_model_hit`` row; :func:`parse_resources` probes the caps with these two rows.
_RESFAMS_GENERIC_ROWS: tuple[Row, ...] = (
    Row(
        evidence_id="probe-gene-function", annotator="antismash_harvest", tool="antiSMASH", feature_type="antismash_gene_function", feature_id="resistance", feature_label=None,
        evidence_class="imported_tool_output", level_hint="E4", qualifiers={"genefunctions_tool": "resist", "function": "resistance"},
    ),
    Row(
        evidence_id="probe-gene-kind", annotator="antismash_harvest", tool="antiSMASH", feature_type="antismash_gene_kind", feature_id="resistance", feature_label=None,
        evidence_class="imported_tool_output", level_hint="E4",
    ),
)


def _class_feature_types(classes: Iterable[ProteinClass]) -> frozenset[str]:
    """Every evidence feature type a class of the class map names through a ``feature`` identifier (P6 asks that none of the resistance track's is among them)."""
    found: set[str] = set()
    for entry in classes:
        for matcher in (entry.any, *entry.all, *([entry.none] if entry.none is not None else []), *([entry.fallback] if entry.fallback is not None else [])):
            found.update(match.type for match in matcher.features)
        if entry.subclass_from:
            found.add(entry.subclass_from)
    return frozenset(found)


def row_level(row: Row, res: Resources, values: Mapping[str, Any]) -> tuple[str, list[str]]:
    """The level a row counts for before the gene-level confirmations (E1, E2), and the policies that capped it.

    Only a ``ref_hit`` can reach E1 (once P1 and P16 confirm it) and only a specialized family with a verified site E2
    (P16), so any other hint counts at most E3 here; a ``ref_hit`` E1 candidate counts as E3 until confirmed (its identity
    reaches the E3 threshold by construction). The caps of the policies, and T340's MEROPS floor, then apply."""
    level = _weaker(row.level_hint, "E3")
    p1 = res.policy("P1")
    if row.feature_type == p1["feature_type"]:
        # §5: a reference that misses E1 is E3 at the E3 identity, E4 below it (the same threshold T270 hints with)
        level = "E3" if (row.identity or 0.0) >= float(values[p1["e3_min_identity"]]) else "E4"
    level, capped = _apply_caps(level, row, res)
    floor = values.get("reconcile_merops_min_unit_coverage")
    if (
        floor is not None
        and row.feature_type == "peptidase_family"
        and row.t_coverage is not None
        and row.t_coverage < float(floor)
        and _rank(level) < _rank("E4")
    ):
        level = "E4"
        capped.append(MEROPS_FLOOR_CAP)
    return level, capped


def informs_level(row: Row, level: str, res: Resources) -> bool:
    """Whether a row can raise a gene's level (§5 rule 1, rule 3, E5's definition)."""
    never = res.policies.get("never_informs_level") or {}
    if row.feature_type in set(never.get("feature_types") or ()):
        return False
    if row.feature_id in set((never.get("feature_ids") or {}).get(row.feature_type) or ()):
        return False
    wanted = (never.get("qualifiers") or {}).get(row.feature_type)
    if wanted and _qualifier_matches(row, wanted):
        return False  # T478: eggNOG 7's COG 'S' says no COG was assigned
    if go_excluded(row, res):
        return False  # T483: an obsolete or do-not-annotate GO term informs nothing
    return _rank(level) <= _rank("E4")


def go_excluded(row: Row, res: Resources) -> bool:
    """Whether a GO row is of a ``go_status`` kind that never informs a level (T483: an obsolete term, with or without a single
    replacement, or a ``gocheck_do_not_annotate`` term). A GO row the runner did not stamp (written before the check) is not."""
    go = res.policies["go_hygiene"]
    if row.feature_type != go["feature_type"]:
        return False
    status = row.qualifiers.get(go["status_qualifier"])
    return isinstance(status, str) and go_status_kind(status) in set(go["never_informs_level_statuses"])


def go_tags(row: Row, res: Resources) -> list[str]:
    """The over-propagation tags of a GO row that make it no product evidence (T483; ``[]`` for an untagged or unstamped row, or
    a row of another feature type)."""
    go = res.policies["go_hygiene"]
    if row.feature_type != go["feature_type"]:
        return []
    tags = row.qualifiers.get(go["tags_qualifier"])
    wanted = set(go["not_product_evidence_tags"])
    return [tag for tag in tags if tag in wanted] if isinstance(tags, list) else []


def go_product_evidence(rows: Iterable[Row], res: Resources) -> list[Row]:
    """The GO rows a product name may rest on (T483): a term the pinned release holds as current, that none of the
    over-propagation tags marks. An obsolete or do-not-annotate term, a bulk transfer, a compound-specific or a symbiont term are
    evidence rows and are never cited here. A row the runner did not stamp has no status and is left out: nothing is assumed."""
    go = res.policies["go_hygiene"]
    return [
        row
        for row in rows
        if row.feature_type == go["feature_type"]
        and go_status_kind(str(row.qualifiers.get(go["status_qualifier"]) or "")) == "current"
        and not go_tags(row, res)
    ]


def _core_vote_name(row: Row, p10: Mapping[str, Any]) -> str:
    """How a summary names an ML core vote: a miner's call by its feature id, CoreFinder's gene label as ``CoreFinder:<label>``."""
    return f"CoreFinder:{row.feature_id}" if row.feature_type == p10["corefinder_feature_type"] else row.feature_id


def _bare_accession(accession: str) -> str:
    """A protein accession without its entry prefix and its version (``BGC0001118:EAL84397.1`` and ``EAL84397.2`` are ``EAL84397``)."""
    return accession.rsplit(":", 1)[-1].split(".", 1)[0]


def core_call_gives_no_role(feature_id: str, p10: Mapping[str, Any]) -> bool:
    """True for a rule-based core call whose label P10 lists in ``no_role_labels``: the label asks for no domain of a scaffold
    enzyme (SMIPS's ``trans-AT`` is one acyltransferase-superfamily domain), so the call casts no role vote. The gene stays the
    detector's anchor: the row is still one of its core rows."""
    miner, _, label = feature_id.partition(":")
    return label in ((p10.get("no_role_labels") or {}).get(miner) or ())


def core_call_kind(feature_id: str, p10: Mapping[str, Any]) -> str | None:
    """How P10 counts a ``miner_core_call`` row, read from its feature id ``<miner>:<label>``: ``"rule_based"`` (a call
    of ``rule_based_miners``), ``"ml"`` (a vote of ``ml_miners``, or a label ``ml_labels`` names for a rule-based miner:
    FunBGCeX's ``RiPP PP``) or ``None`` (a miner P10 does not list: no vote, no flag)."""
    miner, _, label = feature_id.partition(":")
    if miner in p10["ml_miners"]:
        return "ml"
    if miner in p10["rule_based_miners"]:
        return "ml" if label in ((p10.get("ml_labels") or {}).get(miner) or ()) else "rule_based"
    return None


# --------------------------------------------------------------------------- one protein


@dataclass
class ClassMatch:
    klass: ProteinClass
    level: str
    rows: list[Row]


@dataclass
class Vote:
    """A role vote: who gives it (``kind``), the role, the level it counts at and its rows."""

    kind: str  # captain, reference, core_call, class
    role: str
    level: str
    rows: list[Row]
    what: str


@dataclass
class ProteinCall:
    """What reconciliation decides from one protein's rows, before the BGC-level policies (P4, P9, P13)."""

    level: str
    role: str
    role_source: str
    klass: ProteinClass | None
    subclass: str | None
    other_classes: list[str]
    integrity: str | None
    integrity_by_pfam: dict[str, str]
    reaction_class: str | None
    ec: list[str]
    localization: str | None
    tm_count: int | None
    flags: dict[str, AnnotationFlag]
    conflicts: list[AnnotationConflict]
    evidence_ids: set[str]
    level_rows: list[Row]
    notes: list[str]
    support_items: int
    informing_rows: int
    core_rows: list[Row]
    class_matches: list[ClassMatch]
    e1_reference: Row | None
    biosynthetic: bool = False
    #: The role is a BGC Mining core vote's that prevails (P10 core_call_prevails / ml_core_vote_prevails): P4 then flags and keeps it,
    #: unless the vote is an ML vote with no rule-based call and P10's ml_vote_yields is on (``core_ml_alone``).
    core_prevailed: bool = False
    core_ml_alone: bool = False
    #: A characterized reference gives the role the call has (a reference vote of P1, or the vote of a syntenic ortholog of a curated cluster), whether or not that vote decided: the function
    #: was shown for a homolog, so P10's ``core_or_tailoring`` flag has nothing to ask.
    role_referenced: bool = False
    #: The role the gene's own class gives at role_giving_max_level (E3) or stronger, as the class votes it (§6.1 rule 3),
    #: or None when its class gives no role at that level: P4 keeps such a role and only flags (decision 44, card T392).
    class_vote: Vote | None = None
    #: The CAZy families at least P8's ``min_annotators`` annotators name (T395), by family, and the ids of the classes
    #: that consensus adds to the ones the rows give without it.
    cazy_consensus: dict[str, CazyConsensus] = field(default_factory=dict)
    cazy_added_classes: list[str] = field(default_factory=list)
    #: Every CAZy family the gene carries, catalytic families first and the modules after them (T810, ``GeneAnnotation.cazy_families``); ``None``: not assessed.
    cazy_families: tuple[str, ...] | None = None
    #: What is known about each ``kegg_ko`` row of the protein, by evidence id (card T493): its specificity flags and whether a
    #: KofamScan row supports it. A row with ``withheld`` set informs no level; the orthology vote (P17, T474) and the naming
    #: (T476) read this to leave such a row out, and P4 reads ``supported``.
    ko_assessments: dict[str, ko_ev.KoAssessment] = field(default_factory=dict)
    #: T481: the localization values beside ``localization`` (the top and sorted labels, the share of the protein DeepLoc read), the
    #: GPI proxy's reading and the classical-secretion class with its reasons and whether the proxy was usable for this gene.
    localization_top: str | None = None
    localization_set: str | None = None
    localization_fraction_read: float | None = None
    localization_partial: bool | None = None
    plastid_only: bool = False
    gpi_proxy: str | None = None
    gpi_usability: tuple[bool, str] | None = None
    secretion_class: str | None = None
    secretion_reasons: list[str] = field(default_factory=list)
    #: The EC consensus (P17, card T474): the votes behind ``ec``, the ECs below ``ec_consensus_min_depth`` fields no vote lists and
    #: the ECs the orthology vote left out because they rest only on a withheld KEGG ortholog (EC, KO).
    ec_votes: list[Any] = field(default_factory=list)
    ec_below_min_depth: int = 0
    ec_orth_withheld: list[tuple[str, str]] = field(default_factory=list)
    ec_not_an_ec: int = 0
    ec_rejection_kinds: dict[str, str] = field(default_factory=dict)
    #: The protein's rows as reconciliation read them (ignored sources removed, sorted by evidence id) and the E1 candidates P1 and
    #: P16 confirmed: what the predicted product name (policy P18, card T476) reads besides the call.
    rows: list[Row] = field(default_factory=list)
    e1_rows: list[Row] = field(default_factory=list)
    #: T468 (board decision 61): why the gene's E1 transfers no reaction class, EC number or reference name: none of the E1 references
    #: shows an activity (their experimental evidence is of a phenotype, a pathway, a localisation, a knock-out ...). ``None``: the
    #: function transfers from at least one E1 reference, or the gene is not E1.
    function_withheld: str | None = None
    #: T438 (P16): whether a residue check read the gene of an E1 call (None: the gene is not E1, or its class is no enzyme family).
    integrity_checked: bool | None = None
    #: T820: the kind of integrity check ``integrity`` is the verdict of (catalytic or domain); None when no check applies or none ran.
    integrity_kind: str | None = None
    #: T824: the source of the verdict (residue_rule, antismash_asf, starship_component, pirsr); None for no verdict.
    integrity_source: str | None = None
    #: T534 (P1): the class a characterized reference gave a gene that had none (by its EC, or by a signed row of the PI's table), or, for an E1 gene
    #: with no class that neither route gave one, its confirmed E1 references, best identity first (``class_gap_references``: the unmapped entry of the report).
    reference_class: refclass.ReferenceClass | None = None
    class_gap_references: tuple[Row, ...] = ()
    #: T825 (P20, the enzyme rule): what the rule found on a gene that would otherwise end ``unknown_conserved`` (``None``: the rule did not apply, the gene has a role or none of the rows is evidence
    #: of anything). When ``enzyme.moves`` the call's ``role`` is already the rule's.
    enzyme: enz.EnzymeCall | None = None
    #: T825 (P12's ``yield_to_enzyme_class``): the transcription-factor call rested on the fungal-specific TF domains alone and an enzyme class decided instead.
    tf_yielded: bool = False


def cazy_consensus(rows: Sequence[Row], res: Resources) -> dict[str, CazyConsensus]:
    """The CAZy families that at least P8's ``min_annotators`` annotators name on one protein (decision 45, card T395),
    by family, each with the annotators that name it and their rows. A family is read at the family level (GH5_7 is
    GH5); an annotator votes once whatever number of rows it has (CUPP's two domains of one family are one vote)."""
    rule = res.cazy
    if rule is None:
        return {}
    named: dict[str, dict[str, list[Row]]] = {}
    for row in rows:
        family = rule.family_of(row)
        if family:
            named.setdefault(family, {}).setdefault(row.annotator, []).append(row)
    order = [source.annotator for source in rule.sources]  # the order P8 lists the sources in, not the alphabet's
    return {
        family: CazyConsensus(
            family,
            tuple(annotator for annotator in order if annotator in by_annotator),
            tuple(sorted((row for group in by_annotator.values() for row in group), key=lambda r: r.evidence_id)),
        )
        for family, by_annotator in sorted(named.items())
        if len(by_annotator) >= rule.min_annotators
    }


def cazy_class_of(family: str, res: Resources) -> ProteinClass | None:
    """The class a consensus on ``family`` gives: the first class of the class map (precedence order) whose
    ``cazy_consensus`` prefixes open the family's name."""
    return next((klass for klass in res.classes if klass.any.cazy_consensus and family.startswith(klass.any.cazy_consensus)), None)


def _rows_matching(
    rows: Sequence[Row], matcher: Matcher, ignored_members: frozenset[str], consensus: Mapping[str, str] | None = None
) -> list[Row]:
    return [row for row in rows if matcher.matches(row, ignored_members, consensus)]


def class_matches(
    rows_with_levels: Sequence[tuple[Row, str]],
    res: Resources,
    ignored_members: frozenset[str],
    consensus: Mapping[str, str] | None = None,
) -> list[ClassMatch]:
    """Every class of the class map the rows match (rows at E4 or better), with the level it reaches, in precedence
    order: the strongest level of its matching rows, or for an ``all`` class the weakest of its groups' strongest.
    ``consensus`` maps the evidence id of a row of the CAZy consensus to its family (T395); without it no
    ``cazy_consensus`` identifier matches."""
    usable = [(row, level) for row, level in rows_with_levels if _rank(level) <= _rank("E4")]
    rows = [row for row, _ in usable]
    level_of = {row.evidence_id: level for row, level in usable}
    matches: list[ClassMatch] = []
    for klass in res.classes:
        if klass.none is not None and _rows_matching(rows, klass.none, ignored_members, consensus):
            continue
        matched = _rows_matching(rows, klass.any, ignored_members, consensus) if not klass.any.empty else []
        if klass.all:
            groups = [_rows_matching(rows, group, ignored_members, consensus) for group in klass.all]
            if not all(groups):
                continue
            level = max((_stronger(*(level_of[r.evidence_id] for r in group)) for group in groups), key=_rank)
            matched = sorted({r.evidence_id: r for group in groups for r in group}.values(), key=lambda r: r.evidence_id)
        elif not matched:
            continue
        else:
            level = _stronger(*(level_of[r.evidence_id] for r in matched))
        matches.append(ClassMatch(klass, level, sorted(matched, key=lambda r: r.evidence_id)))
    return matches


def fallback_matches(rows_with_levels: Sequence[tuple[Row, str]], res: Resources, ignored_members: frozenset[str]) -> list[ClassMatch]:
    """The classes whose ``fallback`` identifiers (card T788) the rows match (rows at E4 or better), with the level they reach: the classes a gene takes only when it has no other class.
    Not called for a gene that has one: the caller decides, :func:`class_matches` never reads a ``fallback``."""
    usable = [(row, level) for row, level in rows_with_levels if _rank(level) <= _rank("E4")]
    rows = [row for row, _ in usable]
    level_of = {row.evidence_id: level for row, level in usable}
    found: list[ClassMatch] = []
    for klass in res.classes:
        if klass.fallback is None or (klass.none is not None and _rows_matching(rows, klass.none, ignored_members)):
            continue
        matched = _rows_matching(rows, klass.fallback, ignored_members)
        if matched:
            found.append(ClassMatch(klass, _stronger(*(level_of[r.evidence_id] for r in matched)), sorted(matched, key=lambda r: r.evidence_id)))
    return found


def _choose_class(matches: Sequence[ClassMatch], passed_over: frozenset[str] = frozenset()) -> ClassMatch | None:
    """The gene's class: the strongest level first, then the class map's precedence (§6.1 rule 3). A class in ``passed_over`` (the class ids of
    :func:`_tf_yields`) is not chosen while another class is."""
    pool = [m for m in matches if m.klass.id not in passed_over]
    return min(pool, key=lambda m: (_rank(m.level), m.klass.precedence)) if pool else None


def _tf_yields(matches: Sequence[ClassMatch], res: Resources) -> frozenset[str]:
    """P12's ``yield_to_enzyme_class`` (card T825, the orchestrator's recommendation): the class id of the transcription-factor call that yields, or nothing.

    The call yields when the class rests only on ``tf_candidate`` rows whose basis is the fungal-specific TF domains alone (no DNA-binding domain found: the rows
    ``tf_without_dbd_check_gene_model`` is raised for, and no known-regulator ortholog supports it) and the gene also matches a class that is an enzyme family and gives a role at
    ``role_giving_max_level`` or stronger."""
    p12 = res.policy("P12")
    if not p12.get("yield_to_enzyme_class"):
        return frozenset()
    tf = next((m for m in matches if m.klass.id == p12["class"]), None)
    if tf is None:
        return frozenset()
    review = p12["review"]
    if not tf.rows or not all(
        row.feature_type == review["candidate_feature_type"] and row.qualifiers.get(review["basis_qualifier"]) == review["non_dbd_basis"] for row in tf.rows
    ):
        return frozenset()
    role_max = res.policies["role_giving_max_level"]
    if not any(m is not tf and m.klass.enzyme and m.klass.role is not None and _rank(m.level) <= _rank(role_max) for m in matches):
        return frozenset()
    return frozenset({tf.klass.id})


def _integrity(rows: Sequence[Row], res: Resources) -> tuple[str | None, dict[str, str], list[Row], list[Row]]:
    """The most severe integrity label of the gene's rows, the label per Pfam (or per domain of antiSMASH's active-site finder), the rows
    used, and the rows left out (§4.4). A row of the active-site finder (T534: ``antismash_harvest``, keyed by the ``aSDomain`` name) counts
    toward the gene's label, and blocks E1 when degraded, only for the domains P16's ``asf.integrity_domains`` lists: a KR or DH that lost its
    triad changes the product's reduction, not whether the gene does what its reference shows, so those rows stay evidence of the domain."""
    severity = list(res.policies["integrity"]["severity"])
    copies = res.policies["integrity"]["copies"]
    best_order = list(copies["best_order"])
    asf = res.policy("P16")["asf"]
    by_pfam: dict[str, str] = {}
    best_copy: set[str] = set()
    used: list[Row] = []
    left_out: list[Row] = []
    for row in rows:
        if row.feature_type != res.policies["integrity"]["feature_type"] or ":" not in row.feature_id:
            continue
        pfam, status = row.feature_id.split(":", 1)
        if status not in severity:
            continue
        if row.annotator == asf["annotator"] and pfam not in asf["integrity_domains"]:
            left_out.append(row)
            continue
        used.append(row)
        if row.qualifiers.get(copies["qualifier"]) == copies["best"]:
            best_copy.add(pfam)
    for row in used:
        pfam, status = row.feature_id.split(":", 1)
        if pfam in best_copy:  # T821: the best copy gives the model's verdict
            if pfam not in by_pfam or best_order.index(status) < best_order.index(by_pfam[pfam]):
                by_pfam[pfam] = status
        elif pfam not in by_pfam or severity.index(status) < severity.index(by_pfam[pfam]):
            by_pfam[pfam] = status
    # A positive-only row (InterProScan's PIRSR) cannot report a loss, so a row that reads residues stands over it: a competent or degraded row, or a truncated one that
    # lists an essential site the protein lacks or does not reach. A row that reads none (a domain no alignment read, a truncation that shows no loss) is no verdict about
    # the residues and does not erase PIRSR's: the gene takes PIRSR's, and those rows stay evidence of their domains.
    positive = res.policies["integrity"]["positive_only"]
    positive_rows = [row for row in used if row.qualifiers.get(positive["qualifier"]) == positive["value"]]
    others = [row for row in used if row not in positive_rows]
    if positive_rows and others:
        truncated = res.policy("P16")["e1_truncated_blocks_when"]

        def reads_residues(row: Row) -> bool:
            status = row.feature_id.split(":", 1)[1]
            return status in positive["displaced_by"] or (status == truncated["status"] and any(row.qualifiers.get(key) for key in truncated["qualifiers"]))

        dropped = positive_rows if any(reads_residues(row) for row in others) else others
        used = [row for row in used if row not in dropped]
        for row in dropped:
            by_pfam.pop(row.feature_id.split(":", 1)[0], None)
    # T821: the other copies of a best-copy model are evidence, not the verdict: they neither label the gene nor block E1
    other_copies = [row for row in used if row.feature_id.split(":", 1)[0] in best_copy and row.feature_id.split(":", 1)[1] != by_pfam[row.feature_id.split(":", 1)[0]]]
    used = [row for row in used if row not in other_copies]
    left_out.extend(other_copies)
    if not by_pfam:
        return None, {}, [], left_out
    return min(by_pfam.values(), key=severity.index), by_pfam, used, left_out


def _pirsr_and_rules(rows: Sequence[Row], integrity_rows: Sequence[Row], call: "IntegrityCall", res: Resources) -> list[str]:
    """What a gene says where InterProScan's PIRSR (positive only: it reports no loss) and a residue rule both read it. A rule's loss stands over PIRSR's competent
    group, and the disagreement is said; a rule row that reads no residue (an unread site, a truncation that shows none) leaves PIRSR's verdict, and that is said too."""
    policy = res.policies["integrity"]
    positive = policy["positive_only"]
    pirsr = [row for row in rows if row.feature_type == policy["feature_type"] and row.qualifiers.get(positive["qualifier"]) == positive["value"]]
    if not pirsr:
        return []
    named = _and(sorted({row.feature_id.split(":", 1)[0] for row in pirsr}))
    if call.source != positive["value"]:
        lost = [row for row in integrity_rows if row.qualifiers.get("lost_essential_sites")]
        if call.source != "residue_rule" or not lost:
            return []
        sites = _and(sorted({site for row in lost for site in row.qualifiers["lost_essential_sites"]}))
        domains = _and(sorted({row.feature_id.split(":", 1)[0] for row in lost}))
        return [f"InterProScan's PIRSR rule {named} finds its active-site or metal group in place while the residue rule finds {sites} lost in {domains}: the rule's reading stands, because PIRSR reports no loss."]
    kept = {id(row) for row in integrity_rows}
    unread = [row for row in rows if row.feature_type == policy["feature_type"] and row.annotator == INTEGRITY_ANNOTATOR and row.qualifiers.get(positive["qualifier"]) != positive["value"] and id(row) not in kept]
    if not unread:
        return []
    said = _and(sorted({f"{row.feature_id.split(':', 1)[0]} {row.feature_id.split(':', 1)[1]}" for row in unread}))
    return [f"The residue rule reads {said} without showing a loss, which does not replace InterProScan's PIRSR {named}."]


def _component_integrity(rows: Sequence[Row], res: Resources) -> tuple[str | None, list[Row]]:
    """T820: the domain-integrity verdict that the state of the gene's Starship component is (``integrity.component_states`` of the policies), and the
    rows that give it. Gene Prediction records the state of each component of a Starship sequence (intact, truncated, disrupted: T628) and
    ``context_ingest`` carries it on the component's rows; a row with no state (a starfish call on a genome) gives no verdict. The most severe
    verdict of the gene's components is the gene's."""
    rule = res.policies["integrity"]["component_states"]
    severity = list(res.policies["integrity"]["severity"])
    found = [
        (str(rule["labels"][state]), row)
        for row in rows
        if row.feature_type in rule["feature_types"] and (state := row.qualifiers.get(rule["qualifier"])) in rule["labels"]
    ]
    if not found:
        return None, []
    label = min((verdict for verdict, _ in found), key=severity.index)
    return label, [row for verdict, row in found if verdict == label]


@dataclass(frozen=True)
class IntegrityCall:
    """The gene's integrity (§4.4, T820): its label, the kind of integrity check the label is of (``None``: no check applies, or none ran) and, for a
    verdict, its source (T824: ``residue_rule``, ``antismash_asf``, ``starship_component`` or ``pirsr``; ``None`` for no verdict)."""

    label: str | None
    kind: str | None
    source: str | None = None


def _row_source(row: Row, res: Resources) -> str:
    """The source of an integrity row (T824): InterProScan's PIRSR (positive only), antiSMASH's active-site finder, or one of FunSuite's residue rules."""
    positive = res.policies["integrity"]["positive_only"]
    if row.qualifiers.get(positive["qualifier"]) == positive["value"]:
        return str(positive["value"])
    return "antismash_asf" if row.annotator == res.policy("P16")["asf"]["annotator"] else "residue_rule"


def _integrity_call(integrity_rows: Sequence[Row], component_label: str | None, klass: ProteinClass | None, ran: bool, res: Resources) -> IntegrityCall:
    """The gene's integrity label and its kind (T820, ``integrity`` of the policies). The label is the most severe verdict of the residue rows that count
    (``integrity_rows``: ``catalytic_integrity``'s and the counted domains of antiSMASH's active-site finder) and of the gene's Starship component; the
    kind is that of the check that gave it (a row names its kind in a qualifier, a row that names none is of the default kind, a component's state is
    of the component rule's kind), the first of ``kinds.precedence`` when checks of both kinds give the label. With no verdict the class decides
    (``no_verdict``): a check of the class's kind applies and no rule covers the gene's domains, or the gene has no class (or a class with ``no_catalytic_residue``) and no
    check applies.
    ``ran``: whether the residue-rule annotator searched the gene; when it did not and nothing else gave a verdict, the label is ``None``."""
    rule = res.policies["integrity"]
    severity = list(rule["severity"])
    kinds = rule["kinds"]
    verdicts: dict[str, str] = {}
    sources: dict[str, set[str]] = {}

    def note(kind: str, status: str, source: str) -> None:
        if kind not in verdicts or severity.index(status) < severity.index(verdicts[kind]):
            verdicts[kind] = status
        sources.setdefault(status, set()).add(source)

    for row in integrity_rows:
        note(str(row.qualifiers.get(kinds["qualifier"]) or kinds["default"]), row.feature_id.split(":", 1)[1], _row_source(row, res))
    if component_label is not None:
        note(str(rule["component_states"]["kind"]), component_label, "starship_component")
    if verdicts:
        label = min(verdicts.values(), key=severity.index)
        # a row that reads not_assessed (the stretch aligns to no match state) is no verdict: it has no source
        source = next(source for source in rule["sources"]["precedence"] if source in sources.get(label, set())) if vocabulary().integrity.get(label) else None
        return IntegrityCall(label, next(kind for kind in kinds["precedence"] if verdicts.get(kind) == label), source)
    if not ran:
        return IntegrityCall(None, None)
    entry = rule["no_verdict"]["no_class" if klass is None or klass.no_catalytic_residue else "enzyme_class" if klass.enzyme else "other_class"]
    return IntegrityCall(str(entry["integrity"]), None if entry["kind"] is None else str(entry["kind"]))


@dataclass(frozen=True)
class E1IntegrityGate:
    """What the gene's integrity says about an E1 call (P16, card T438): why it blocks E1 (``blocked``), whether a residue check
    read the gene (``checked``: ``None`` for a class that is no enzyme family) and the truncated domains it only warns about."""

    blocked: str | None
    checked: bool | None
    warned: tuple[Row, ...] = ()
    #: T820: the part of ``blocked`` that is a degraded domain (an essential residue lost), the rows of those domains, and the rest of it (a truncation
    #: that covers an essential site, a disrupted Starship component). A reference the degraded rows list as lacking the residue itself is not blocked by
    #: the first part (:meth:`blocked_for`).
    degraded: str | None = None
    degraded_rows: tuple[Row, ...] = ()
    other: tuple[str, ...] = ()

    def excuses(self, reference: Row, qualifier: str) -> bool:
        """Whether every degraded domain of the gene is of a rule that lists ``reference`` (a characterized protein, by the accession that ends its row's
        ``feature_id``) among the reviewed entries that lack the same essential residue: the function was shown on a protein without it (P16, T820)."""
        accession = reference.feature_id.rsplit(":", 1)[-1]
        return bool(self.degraded_rows) and all(accession in (row.qualifiers.get(qualifier) or ()) for row in self.degraded_rows)

    def blocked_for(self, reference: Row, qualifier: str) -> str | None:
        """Why this reference is no E1 candidate for the gene's integrity, ``None`` when nothing blocks it."""
        reasons = [*([self.degraded] if self.degraded and not self.excuses(reference, qualifier) else []), *self.other]
        return "; ".join(reasons) or None


def _e1_integrity_gate(
    by_pfam: Mapping[str, str],
    integrity_rows: Sequence[Row],
    res: Resources,
    *,
    no_residue_check_applies: bool,
    component_label: str | None = None,
    component_rows: Sequence[Row] = (),
) -> E1IntegrityGate:
    """P16 since T438 (board decision 56, Q2 D-A1 and D-A2): transfer reliability and catalytic integrity are two axes. E1 is blocked only by
    a ``degraded`` domain (an essential residue is lost) and by a ``truncated_model`` domain whose truncation covers the catalytic position
    (an essential site is not reached by the alignment or is lost); a truncated domain that still reaches every essential site warns. An
    integrity that is ``not_assessed``, ``not_applicable`` or not recorded (``catalytic_integrity`` did not run) does not block it.
    ``no_residue_check_applies`` (T820: the class is no enzyme family and no residue row read the gene, what the label ``not_applicable`` said until
    then) leaves ``checked`` ``None``. T820: a Starship component whose state is a blocking label (``disrupted``: a called frameshift or stop
    lies in the gene) blocks E1 as a lost residue does; a component's state is no residue check, so it never makes ``checked`` true."""
    p16 = res.policy("P16")
    blocking = tuple(p16["e1_blocking_integrity"])
    rule = p16["e1_truncated_blocks_when"]
    sites_by_row = {
        row.evidence_id: sorted({str(site) for key in rule["qualifiers"] for site in (row.qualifiers.get(key) or ())}) for row in integrity_rows
    }
    degraded = sorted({pfam for pfam, status in by_pfam.items() if status in blocking})
    truncated = [row for row in integrity_rows if row.feature_id.split(":", 1)[1] == rule["status"]]
    covering = [row for row in truncated if sites_by_row[row.evidence_id]]
    warned = tuple(row for row in truncated if not sites_by_row[row.evidence_id])
    reasons = []
    degraded_reason = f"integrity {', '.join(blocking)} ({_and(degraded)}: an essential residue is lost) (P16)" if degraded else None
    degraded_rows = tuple(row for row in integrity_rows if row.feature_id.split(":", 1)[1] in blocking and row.feature_id.split(":", 1)[0] in degraded)
    if covering:
        sites = _and(sorted({site for row in covering for site in sites_by_row[row.evidence_id]}))
        reasons.append(
            f"integrity {rule['status']} ({_and(sorted({row.feature_id.split(':', 1)[0] for row in covering}))}: the truncation covers the catalytic position, "
            f"essential site(s) {sites} not reached or lost) (P16)"
        )
    if component_label in blocking:
        component_rule = res.policies["integrity"]["component_states"]
        families = _and(sorted({str(row.qualifiers.get(component_rule["family_qualifier"]) or "of no recorded family") for row in component_rows}))
        states = _and(sorted({str(row.qualifiers.get(component_rule["qualifier"])) for row in component_rows}))
        reasons.append(f"integrity {component_label} (the Starship component {families} is {states}: a called lesion lies in the gene) (P16)")
    if no_residue_check_applies:
        checked = None
    else:
        checked = any(status in ("competent", rule["status"], *blocking) for status in by_pfam.values())
    return E1IntegrityGate(
        "; ".join([*([degraded_reason] if degraded_reason else []), *reasons]) or None, checked, warned, degraded=degraded_reason, degraded_rows=degraded_rows, other=tuple(reasons)
    )


def _is_enzyme(klass: ProteinClass | None, ec: Sequence[str], reaction_class: str | None, role: str, res: Resources) -> bool:
    """Whether the call shows the protein to be an enzyme (P16's ``enzyme_signs``): its protein class is an enzyme family, it has an accepted EC number or a
    reaction class, or its role is one of the enzymatic roles the policy lists. A protein with none of these has no catalytic residue for the integrity check to read."""
    return bool((klass is not None and klass.enzyme and not klass.no_catalytic_residue) or ec or reaction_class or role in res.policy("P16")["enzyme_signs"]["roles"])


def _stated_ecs(row: Row) -> tuple[list[str], list[str]]:
    """The EC numbers a reference states and the changes the pinned ENZYME release made to them (T495 part 2): each EC of ``qualifiers.ec`` as the runner's
    check (T489) normalised it, a transferred EC by its single target, an EC the release dropped (deleted, an ambiguous transfer, unknown) stating none;
    a row written before the check keeps the EC as written when it parses. The second list is the words of the changes (``3.1.1.1 to 2.1.1.4``)."""
    checks = ec_con.row_checks(row, ("qualifiers.ec",))
    stated = list(dict.fromkeys(check.normalised for check in checks if check.normalised))
    changed = [f"{check.written} to {check.normalised}" for check in checks if check.normalised and check.normalised != check.written]
    return stated, list(dict.fromkeys(changed))


def _consistent(reference: Row, klass: ProteinClass | None) -> tuple[bool, str | None]:
    """P1/§5 "class-consistent": a characterized reference whose EC numbers do not begin as the gene's class allows is
    not; one that states none, or a gene whose class states no EC, has nothing to contradict it. The reference's ECs are read as the pinned
    ENZYME release normalised them (T495 part 2, policies 1.42.0): a transferred EC counts by its target, an EC the release dropped states none."""
    ecs, changed = _stated_ecs(reference)
    if klass is None or not ecs or (not klass.ec_prefixes and klass.enzyme):
        return True, None
    if klass.ec_prefixes and any(ec.startswith(klass.ec_prefixes) for ec in ecs):
        return True, None
    allowed = f"EC {', '.join(klass.ec_prefixes)}" if klass.ec_prefixes else "no EC number: it is no enzyme family"
    followed = f" (ENZYME release {reference.qualifiers.get(RELEASE_QUALIFIER) or 'unrecorded'} follows {', '.join(changed)})" if changed else ""
    return False, (
        f"the characterized reference {reference.qualifiers.get('name') or reference.feature_id} states EC "
        f"{', '.join(sorted(ecs))}{followed}; the class {klass.label} allows {allowed}"
    )


def _role_of_categories(categories: Iterable[str]) -> str | None:
    """The one role the vocabulary's role table gives a set of MIBiG gene-function categories (§4.3; MIBiG ``Other`` gives none, several roles give none)."""
    categories = [str(c) for c in categories]
    roles = {
        role
        for category in categories
        for role, mapped in vocabulary().roles.items()
        if category in mapped and role != "other_enzymatic"
    }
    return roles.pop() if len(roles) == 1 else None


def _syntenic_role_vote(
    syntenic: Sequence[Any],
    informing: Sequence[Row],
    levels: Mapping[str, str],
    matches: Sequence[ClassMatch],
    e1_rows: Sequence[Row],
    gate: TransportGate,
    withheld_votes: list[Vote],
    res: Resources,
    values: Mapping[str, Any],
) -> tuple[Vote | None, list[str]]:
    """P1's ``syntenic_ortholog`` vote (T605, board decision 68): the role MIBiG curates for the reference gene a pair of an S1 or S2 match pairs the protein with, where the entry
    records evidence for the function. One vote (the pair of the highest identity), at the level of the pair's own ``ref_hit`` row but never above the block's ``max_vote_level``, of kind
    ``syntenic`` (see ``kind_order``). It is cast only when an informing ``ref_hit`` row is that pair: the vote cites the row, so the evidence the gene's summary lists is a row of the gene.
    The role checks of a reference vote hold (P6, P12, P7's transport gate)."""
    from .syntenic_ortholog import row_is_pair

    block = res.policy("P1").get("syntenic_ortholog")
    if not syntenic or not block or not block.get("enabled"):
        return None, []
    floor = float(values[block["min_pair_identity"]])
    cap = str(block["max_vote_level"])
    candidates: list[tuple[Any, str, list[Row]]] = []
    for pair in syntenic:
        if pair.source != "mibig" or not pair.functions or (block["requires_function_evidence"] and not pair.evidence):
            continue
        if pair.identity is None or pair.identity < floor:
            continue
        role = _role_of_categories(pair.functions)
        rows = [row for row in informing if row_is_pair(row.qualifiers, row.feature_type, pair) and _rank(levels[row.evidence_id]) <= _rank(cap)]
        if role is not None and rows:
            candidates.append((pair, role, rows))
    if not candidates:
        return None, []
    pair, role, rows = min(candidates, key=lambda c: (-(c[0].identity or 0.0), c[0].record_id, c[0].reference))
    level = _weaker(_stronger(*(levels[row.evidence_id] for row in rows)), cap)
    methods = sorted({str(item.get("method")) for item in pair.evidence if item.get("method")})
    references = sorted({str(ref) for item in pair.evidence for ref in item.get("references") or ()})
    what = (
        f"the syntenic ortholog {_bare_reference(pair.reference)} of {pair.accession} ({pair.label} match, identity {100 * (pair.identity or 0.0):.0f}%; "
        f"MIBiG function {', '.join(sorted(pair.functions))}; evidence {', '.join(methods) or 'recorded'}"
        + (f"; {', '.join(references[:3])}" if references else "")
        + ")"
    )
    notes: list[str] = []
    if role == res.policy("P6")["role"] and not any(row in e1_rows for row in rows):
        return None, [f"The syntenic ortholog {_bare_reference(pair.reference)} names {role}, which only a confirmed E1 reference gives (P6)."]
    if role == res.policy("P12")["role"] and not any(m.klass.id == res.policy("P12")["class"] for m in matches):
        return None, [f"The syntenic ortholog {_bare_reference(pair.reference)} names regulation, which only a transcription-factor call gives (P12)."]
    vote = Vote("syntenic", role, level, rows, what)
    if role == gate.role and gate.withholds:
        withheld_votes.append(vote)
        return None, notes
    return vote, notes


def _bare_reference(reference: str) -> str:
    return reference.partition(":")[2] or reference


def _corrected_reference_role(row: Row, categories: Sequence[str], rule: Mapping[str, Any]) -> str | None:
    """The role P1's ``role_corrections`` give a reference in place of its recorded categories, or ``None``. A correction names the
    reference by its entry and protein (compared without the version) and applies only while the reference records exactly the
    categories the correction answers."""
    entry = str(row.qualifiers.get("mibig_accession") or "")
    protein = _bare_accession(str(row.qualifiers.get("accession") or ""))
    for correction in rule.get("role_corrections") or ():
        if (
            entry == correction["entry"]
            and protein == _bare_accession(correction["protein"])
            and sorted(categories) == sorted(correction["recorded"])
        ):
            return str(correction["role"])
    return None


def _curated_reference_role(row: Row, rule: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The row of P1's ``curated_roles`` that documents this reference, compared by accession without its version, or ``None``."""
    accession = _bare_accession(str(row.qualifiers.get(rule["from_accession"]) or ""))
    if not accession:
        return None
    for entry in rule.get("curated_roles") or ():
        if accession == _bare_accession(str(entry["accession"])):
            return entry
    return None


def _is_curated_reference_role(row: Row, res: Resources) -> bool:
    """True when the role of this reference comes from P1's ``curated_roles``: it needs a confirmed E1 reference, like a role of P6."""
    rule = (res.policy("P1").get("reference_roles") or {}).get(str(row.qualifiers.get("database") or ""))
    return bool(rule and rule.get("curated_roles") and _curated_reference_role(row, rule))


def _reference_role(row: Row, res: Resources) -> tuple[str | None, str | None]:
    """The role a reference states of itself (P1): a MIBiG entry's gene-function category through the vocabulary's role
    table (§4.3; MIBiG ``Other`` gives none, several roles give none), a MITE entry's tailoring reaction, or the role
    ``curated_roles`` reads from the FUNCTION statement of a reviewed entry that records no category at all (Swiss-Prot)."""
    policy = res.policy("P1")
    database = str(row.qualifiers.get("database") or "")
    rule = (policy.get("reference_roles") or {}).get(database)
    if not rule:
        return None, None
    if policy.get("require_experimental_for_role") and row.qualifiers.get("experimental") is not True:
        return None, None
    if rule.get("curated_roles"):
        entry = _curated_reference_role(row, rule)
        if entry is None:
            return None, None
        role = str(rule["bases"][entry["basis"]])
        details = row.qualifiers.get("source_details")
        read = str((details.get("entry_version") if isinstance(details, Mapping) else None) or "")
        moved = f", read at entry version {entry['entry_version']}, the reference records {read}" if read and read != str(entry["entry_version"]) else ""
        return role, f"{database} {entry['gene']} of {entry['organism']}, {entry['basis']} (P1 curated_roles{moved})"
    if rule.get("from_qualifier"):
        categories = [str(value) for value in row.qualifiers.get(rule["from_qualifier"]) or ()]
        corrected = _corrected_reference_role(row, categories, rule)
        if corrected is not None:
            return corrected, f"{database} category {', '.join(sorted(categories))}, read as {corrected} (P1 role_corrections)"
        role = _role_of_categories(categories)
        return (role, f"{database} category {', '.join(sorted(categories))}") if role is not None else (None, None)
    reactions = row.qualifiers.get(rule.get("when_qualifier")) or []
    kinds = sorted({str(kind) for reaction in reactions if isinstance(reaction, Mapping) for kind in reaction.get(rule["reaction_key"]) or ()})
    if kinds:
        return str(rule["role"]), f"{database} tailoring reaction {', '.join(kinds)}"
    return None, None


def _reaction_class(row: Row, res: Resources, thresholds: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """The reaction class of a confirmed E1 reference (P1) and the note on its EC depth: its EC numbers (Swiss-Prot) as the pinned ENZYME release
    normalised them (T736, the reading P1's class check and P17's REF family already use: a transferred EC by its single target, an EC the release
    dropped stating none), each cut to the fields decision 56's table gives for the hit's taxon relation and identity (T438, the table and the function
    P17's REF family reads), its tailoring reaction (MITE)."""
    rule = (res.policy("P1").get("reaction_class") or {}).get(str(row.qualifiers.get("database") or ""))
    if not rule:
        return None, None
    values = row.qualifiers.get(rule["qualifier"]) or []
    if rule.get("reaction_key"):
        kinds = sorted({str(k) for reaction in values if isinstance(reaction, Mapping) for k in reaction.get(rule["reaction_key"]) or ()})
        return ", ".join(kinds) or None, None
    if not [value for value in values if value]:
        return None, None
    checks = ec_con.row_checks(row, (f"qualifiers.{rule['qualifier']}",))
    ecs = sorted({check.normalised for check in checks if check.normalised})
    name = _row_name(row)
    followed = list(dict.fromkeys(f"{check.written} to {check.normalised}" for check in checks if check.normalised and check.normalised != check.written))
    dropped = list(dict.fromkeys(check.written for check in checks if not check.normalised))
    notes: list[str] = []
    if followed or dropped:
        changes = [*([f"follows {_and(followed)}"] if followed else []), *([f"drops {_and(dropped)}"] if dropped else [])]
        notes.append(
            f"The reaction class of {name} reads its EC numbers as ENZYME release {row.qualifiers.get(RELEASE_QUALIFIER) or 'unrecorded'} normalised them: "
            f"the release {' and '.join(changes)} (P1)."
        )
    if not ecs:
        return None, " ".join(notes) or None
    assert res.ec_rule is not None
    digits, basis = ec_con.reference_ec_depth(row, res.ec_rule, thresholds)
    cut = sorted({ec_con.cut_ec(ec, digits) for ec in ecs})
    shown = [ec for ec in cut if ec]
    if cut != ecs:
        notes.append(
            f"The reaction class of {name} (identity {(row.identity or 0.0):.2f}) is cut to {digits} EC field(s) by the EC depth table's {basis}: "
            f"{_and([f'EC {ec}' for ec in ecs])} gives {_and([f'EC {ec}' for ec in shown]) if shown else 'no reaction class'} (P1)."
        )
    return (f"{rule.get('prefix', '')}{', '.join(shown)}" if shown else None), " ".join(notes) or None


def _transfers(row: Row, res: Resources) -> bool:
    """P1 (T468): whether the function of an E1 reference transfers: it shows an activity, or some of its EC numbers have experimental
    evidence of their own (the annotator's ``experimental_activity`` and ``ec_transferable`` qualifiers)."""
    p1 = res.policy("P1")
    return bool(row.qualifiers.get(p1["activity_qualifier"])) or bool(row.qualifiers.get(p1["transferable_ec_qualifier"]))


def _function_withheld(rows: Sequence[Row], res: Resources) -> str:
    """The reasons the references of ``rows`` give for transferring no function (the annotator wrote each on its row), distinct, joined."""
    key = res.policy("P1")["function_withheld_qualifier"]
    reasons = sorted({str(row.qualifiers[key]) for row in rows if row.qualifiers.get(key)})
    return "; ".join(reasons) if reasons else "the reference shows no activity"


def _overlap(a: Row, b: Row) -> bool:
    if a.q_start is None or b.q_start is None or a.q_end is None or b.q_end is None:
        return True
    return min(a.q_end, b.q_end) - max(a.q_start, b.q_start) + 1 > 0


def support_items(rows: Sequence[Row], res: Resources) -> int:
    """P14: the facts the rows hold, a fact two sources report counted once (same accession at overlapping positions,
    the same GO term on the gene whichever source gave it, a P450 housekeeping class with the rows it names as support).

    A GO term is one item for every row of it (T400, decision 47): InterProScan's InterPro2GO mapping and PANTHER's tree-node
    terms are both ``interproscan_ingest``'s rows (``db_name`` ``InterPro`` and ``PANTHER``), eggNOG-mapper's and
    antiSMASH's Pfam-to-GO are other annotators', and each source writes one row per gene and term. The term is its
    ``go_primary_id`` (T483): an ``alt_id`` one source wrote and the primary term another wrote are one item."""
    policy = res.policy("P14")
    parent = {row.evidence_id: row.evidence_id for row in rows}

    def find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    accession_types = set(policy.get("same_accession_feature_types") or ())
    term_types = set(policy.get("same_term_feature_types") or ())
    term_identity = policy.get("term_identity_qualifier") or {}
    cazy = res.cazy if policy.get("same_cazy_family_from") else None
    by_accession: dict[str, list[Row]] = {}
    by_term: dict[str, list[Row]] = {}
    by_family: dict[str, list[Row]] = {}
    for row in rows:
        if row.feature_type in accession_types:
            by_accession.setdefault(row.feature_id.split(":", 1)[0], []).append(row)
        elif row.feature_type in term_types:
            identity = row.qualifiers.get(term_identity[row.feature_type]) if row.feature_type in term_identity else None
            by_term.setdefault(identity if isinstance(identity, str) and identity else row.feature_id, []).append(row)
        elif cazy is not None and (family := cazy.family_of(row)):
            by_family.setdefault(family, []).append(row)
    for group in by_accession.values():
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                if a.annotator != b.annotator or a.feature_type != b.feature_type:
                    if _overlap(a, b):
                        union(a.evidence_id, b.evidence_id)
    for group in by_term.values():  # a GO term on a gene is one fact, whichever source gave it (T400, decision 47)
        for a in group[1:]:
            union(group[0].evidence_id, a.evidence_id)
    for group in by_family.values():  # the same CAZy family from two annotators: one fact (T395)
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                if a.annotator != b.annotator:
                    union(a.evidence_id, b.evidence_id)
    for feature_type, key in (policy.get("supports_qualifier") or {}).items():
        for row in rows:
            if row.feature_type != feature_type:
                continue
            for support in row.qualifiers.get(key) or ():
                support_id = support.get("evidence_id") if isinstance(support, Mapping) else support
                if isinstance(support_id, str) and support_id in parent:
                    union(row.evidence_id, support_id)
    return len({find(row.evidence_id) for row in rows})


def _and(words: Sequence[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _flag(name: str, rows: Iterable[Row], reason: str | None = None) -> AnnotationFlag:
    return AnnotationFlag(flag=name, reason=reason, evidence_ids=sorted({row.evidence_id for row in rows}))


def _conflict(policy: str, rows: Iterable[Row], note: str) -> AnnotationConflict:
    return AnnotationConflict(policy=policy, evidence_ids=sorted({row.evidence_id for row in rows}), note=note)


def _row_name(row: Row) -> str:
    name = row.qualifiers.get("name") if isinstance(row.qualifiers.get("name"), str) else None
    return f"{row.feature_id}" + (f" ({name})" if name else "")


def _with_transport_vote(row: Row, res: Resources) -> Row:
    """``row`` with the qualifiers that say whether a TCDB row, or a ConTP call through its nearest TC prototype, counts as a transport vote (card T539;
    the evidence row is unchanged). One data source decides both (``resources/tcdb/transport_calls.yaml``)."""
    if row.feature_type == res.policy("P7")["feature_type"]:
        return replace(row, qualifiers=res.tc_calls.qualifiers_for(row.qualifiers))
    if row.feature_type == tcdb_tr.CONTP_FEATURE_TYPE and row.qualifiers.get("status") == "called":
        return replace(row, qualifiers=res.tc_calls.prototype_qualifiers_for(row.feature_id, row.qualifiers))
    return row


def _waived_without_vote(row: Row, res: Resources) -> bool:
    """Whether a ``transporter_tc`` row exists only because the identity waiver of the coverage floors lifted them (``family_floors_waived``, T539)
    and its hit casts no transport vote (:func:`_with_transport_vote` already ran)."""
    return (
        row.feature_type == res.policy("P7")["feature_type"]
        and row.qualifiers.get(tcdb_tr.WAIVED_QUALIFIER) is True
        and not _casts_transport_vote(row)
    )


def _casts_transport_vote(row: Row) -> bool:
    """Whether a ``transporter_tc`` row (already through :func:`_with_transport_vote`) counts as a transport vote."""
    return row.qualifiers.get(tcdb_tr.VOTE_QUALIFIER) is True
def _reference_ecs(row: Row, rule: Mapping[str, Any]) -> list[str]:
    """The EC numbers of a reference that transfer, as the ENZYME release normalised them (T489): an EC the check dropped (deleted, an ambiguous
    transfer, unknown) names nothing, an EC the stamps do not list stays as written."""
    stamps = row.qualifiers.get(rule["ec_normalised_qualifier"])
    out: list[str] = []
    for written in row.qualifiers.get(rule["ec_qualifier"]) or ():
        ec = stamps[written] if isinstance(stamps, Mapping) and written in stamps else written
        if ec:
            out.append(str(ec))
    return out


def _by_identity(rows: Iterable[Row]) -> list[Row]:
    return sorted(rows, key=lambda r: (-(r.identity or 0.0), -(r.score or 0.0), r.evidence_id))


def class_from_reference(
    function_rows: Sequence[Row], e1_rows: Sequence[Row], res: Resources
) -> tuple[refclass.ReferenceClass | None, list[str]]:
    """P1 (card T534): the class a gene with none takes from its confirmed E1 references, and the notes that say why a reference gave none. First the
    EC numbers of the references that show an activity (the group that defines a class, :mod:`.reference_class`), best identity first; then a
    signed row of the PI's table for a confirmed E1 reference of Swiss-Prot Fungi. An unsigned row gives no class."""
    rule = res.policy("P1")["class_from_reference"]
    notes: list[str] = []
    for row in _by_identity(function_rows):
        if row.qualifiers.get("database") != rule["database"]:
            continue
        found = refclass.class_from_ecs(_reference_ecs(row, rule), res.ec_defining)
        if found.class_id is None:
            continue
        klass = res.klass(found.class_id)
        words = (
            f"The class {klass.label} is named by the characterized reference {_row_name(row)}: its EC {_and(list(found.ecs))} lies in "
            f"{_and([f'EC {p}' for p in found.prefixes])}, which the class map says defines it (P1)."
        )
        notes.append(words)
        return refclass.ReferenceClass(found.class_id, refclass.ROUTE_EC, row, words, found.ecs, found.prefixes), notes
    for row in _by_identity(function_rows if rule["name_table_needs_shown_activity"] else e1_rows):
        if row.qualifiers.get("database") != rule["database"]:
            continue
        entry = res.reference_names.by_key.get((rule["database"], str(row.qualifiers.get("accession") or "")))
        if entry is None or not entry.signed:
            continue
        assert entry.protein_class is not None
        klass = res.klass(entry.protein_class)
        consistent, why = _consistent(row, klass)
        if not consistent:
            notes.append(f"The signed row of {refclass.TABLE_NAME} for {_row_name(row)} names the class {klass.label}, which is not used: {why} (P1).")
            continue
        words = (
            f"The class {klass.label} is named by the characterized reference {_row_name(row)}: {refclass.TABLE_NAME} lists the entry "
            f"{entry.accession} as that class, signed by {entry.signed_by} on {entry.signed_on} (P1)."
        )
        notes.append(words)
        return refclass.ReferenceClass(entry.protein_class, refclass.ROUTE_NAME_TABLE, row, words), notes
    return None, notes


def call_protein(
    rows: Sequence[Row],
    res: Resources,
    values: Mapping[str, Any],
    tools_done: frozenset[str],
    tool_runs_done: frozenset[tuple[str, str]],
    nomenclature: Nomenclature | None = None,
    syntenic: Sequence[Any] = (),
    ontology: GoOntology | None = None,
) -> ProteinCall:
    """Decide what one protein's rows say (spec §5, §6.2 except the BGC-level P4, P9 and P13). ``nomenclature`` is the pinned
    ENZYME release the EC consensus (P17) takes the names of its ECs from (``None``: the votes carry no name). ``syntenic`` are the pairs of S1 and S2 curated matches of the
    protein's loci (card T605, :class:`~.syntenic_ortholog.SyntenicGene`): they add a role vote (P1's ``syntenic_ortholog`` block) and nothing else. ``ontology`` is the pinned Gene Ontology
    (card T825): P20's GO sign and its kinase check read it, and are not assessed without it."""
    ignored_annotators = set(values.get("reconcile_ignored_annotators") or ())
    ignored_databases = set(values.get("reconcile_ignored_reference_databases") or ())
    ignored_members = frozenset(values.get("reconcile_ignored_interproscan_members") or ())
    rows = [
        row
        for row in rows
        if row.annotator not in ignored_annotators
        and not (row.feature_type == "ref_hit" and row.qualifiers.get("database") in ignored_databases)
    ]
    rows = sorted(rows, key=lambda r: r.evidence_id)
    # T539 (the user's decision of 2026-10-29): whether each TCDB row counts as a transport vote is decided HERE, once, by the transport-call
    # data (tcdb_transport.TransportRules.verdict); the class map, P7 and the BGC summary read the qualifier, never a TC class of their own.
    rows = [_with_transport_vote(row, res) for row in rows]
    # T539, option B: the tcdb annotator gives a TC family to a best hit under its coverage floors when the identity reaches the waiver's, so that a
    # real transporter is not missed (family_floors_waived). That is a transport call: a waived row whose hit casts no transport vote (a toxin, a
    # group translocator, an enzyme of the list ...) is no evidence at all here, so it neither names a class nor informs a level; the row stays in the
    # evidence tables and the summary says so.
    waived_ignored = [row for row in rows if _waived_without_vote(row, res)]
    waived_ids = frozenset(row.evidence_id for row in waived_ignored)
    rows = [row for row in rows if row.evidence_id not in waived_ids]
    leveled = [(row, *row_level(row, res, values)) for row in rows]
    # T485 (comparison rows B16, B17): a TC family row of TCDB class 9, or of a membrane class when no TM source ran, counts at
    # most P7's family_caps.max_level (E4); the rows are unchanged, a subfamily row is not capped.
    p7 = res.policy("P7")
    p7_caps = p7["family_caps"]
    unchecked_rows = _p7_unchecked_rows(rows, res, values, tool_runs_done)
    unchecked_ids = frozenset(row.evidence_id for row in unchecked_rows)
    tc_capped: dict[str, list[str]] = {}
    for index, (row, level, capped) in enumerate(leveled):
        why = _p7_family_caps(row, res, unchecked_ids)
        if why and _rank(p7_caps["max_level"]) > _rank(level):
            leveled[index] = (row, p7_caps["max_level"], [*capped, "P7"])
            tc_capped[row.evidence_id] = why
    levels = {row.evidence_id: level for row, level, _ in leveled}
    informing = [row for row, level, _ in leveled if informs_level(row, level, res)]
    # T493 (decisions 58 and 59, row A08): an eggNOG-mapper KEGG ortholog specific to one pathway or compound (R1-R4) that no
    # KofamScan row supports informs no level; the row stays evidence, and the summary says why.
    assert res.ko_rule is not None and res.ko_specificity is not None
    ko_assessments = ko_ev.assess(
        rows,
        res.ko_rule,
        res.ko_specificity,
        min_ratio=float(values[res.ko_rule.min_ratio_key]),
        support_ran=res.ko_rule.support_annotator in tools_done,
    )
    ko_withheld = {evidence_id for evidence_id, assessment in ko_assessments.items() if assessment.withheld}
    informing = [row for row in informing if row.evidence_id not in ko_withheld]
    notes: list[str] = []
    flags: dict[str, AnnotationFlag] = {}
    conflicts: list[AnnotationConflict] = []
    evidence: set[str] = set()

    # T340 (decision 42): the summary says why a MEROPS family counts at most E4 (its row keeps its E3 hint).
    for row, _level, capped in leveled:
        if MEROPS_FLOOR_CAP in capped:
            notes.append(
                f"MEROPS family {row.feature_id} counts at most E4: its best hit covers {100 * (row.t_coverage or 0.0):.1f} % "
                f"of its MEROPS unit, under the floor of {float(values['reconcile_merops_min_unit_coverage']):g}."
            )

    for evidence_id in sorted(ko_withheld, key=lambda i: (ko_assessments[i].ko, i)):
        notes.append(f"{ko_assessments[evidence_id].words()}; it informs no level and is not read by the orthology vote or the naming.")

    # T485: the summary says why a TC family counts at most E4 (its row keeps its E3 hint).
    subfamilies = sorted({row.feature_id for row in rows if row.feature_type == p7["feature_type"] and row.qualifiers.get("tc_level") == "subfamily"})
    for row, _level, capped in leveled:
        if "P7" in capped and row.evidence_id in tc_capped:
            reasons = {
                "putative": f"TCDB class {row.qualifiers.get('tc_class')} holds incompletely characterized transport systems and "
                + (f"only the TC subfamily {_and(subfamilies)} is not capped" if subfamilies else "no TC subfamily is reached"),
            }
            if "unchecked" in tc_capped[row.evidence_id]:
                reasons["unchecked"] = f"{_tm_unchecked_cause(rows, res, tool_runs_done)}, so the membrane transport could not be checked"
            notes.append(
                f"TC family {row.feature_id} counts at most {p7_caps['max_level']}: {'; '.join(reasons[w] for w in tc_capped[row.evidence_id])} (P7)."
            )

    # T539 (option B): a TC family that only the waiver of the coverage floors gave, and whose hit is no transport call, is no evidence here.
    for row in waived_ignored:
        if row.qualifiers.get("tc_level") == "family":
            notes.append(
                f"TC family {row.feature_id} rests only on the identity waiver of the coverage floors (identity {100 * (row.identity or 0.0):.1f} %, query coverage "
                f"{100 * (row.q_coverage or 0.0):.1f} %, target coverage {100 * (row.t_coverage or 0.0):.1f} %) and gives no transport vote, so it is not evidence "
                f"(P7): {row.qualifiers.get(tcdb_tr.REASON_QUALIFIER)}."
            )
    # T539 (the user's decision of 2026-10-29): the summary says which TC family gives no transport class or vote (its row stays evidence).
    membrane_classes = set(p7.get("membrane_tc_classes") or ())
    for row in rows:
        if (
            row.feature_type == p7["feature_type"]
            and row.qualifiers.get("tc_level") == "family"
            and str(row.qualifiers.get("tc_class")) in membrane_classes
            and not _casts_transport_vote(row)
        ):
            notes.append(f"TC family {row.feature_id} gives no transport class or vote: {row.qualifiers.get(tcdb_tr.REASON_QUALIFIER)}; the row stays evidence (P7).")

    # T477 (annotation pack, comparison row B11): a MEROPS family that T340's floor capped at E4 names no class when the
    # switch is off (decision of the pack's board 58): it stays a row of the level, and the gene's class comes from the others.
    class_from_capped = bool(values.get("reconcile_class_from_capped_rows"))
    capped_ids = {row.evidence_id for row, _level, capped in leveled if MEROPS_FLOOR_CAP in capped} if not class_from_capped else set()
    # T477: a MEROPS non-peptidase homologue (a protein of a peptidase family that lacks catalytic residues) is family
    # evidence at E4; the class map gives it no peptidase class, and the summary says so.
    for row in rows:
        if row.feature_type == "peptidase_family" and row.qualifiers.get("non_peptidase_homologue") is True:
            notes.append(
                f"MEROPS {row.qualifiers.get('merops_id') or row.feature_id} ({row.qualifiers.get('name') or row.feature_id}) is a "
                f"non-peptidase homologue of family {row.feature_id}: it counts as family evidence at E4 and names no peptidase class."
            )

    # T483: the GO terms the summary does not count on. It says how many, never which: a tagged term is evidence, and is cited as
    # no product evidence (go_product_evidence).
    notes.extend(_go_notes(rows, res))

    leveled_informing = [(row, levels[row.evidence_id]) for row in informing]
    class_input = [(row, level) for row, level in leveled_informing if row.evidence_id not in capped_ids and row.feature_type != STRUCTURE_HIT]
    matches = class_matches(class_input, res, ignored_members)
    # The CAZy consensus (P8, decision 45, card T395): a family at least two of dbCAN, CUPP and eggNOG-mapper name gives
    # its class. It adds classes and removes none (dbCAN's own row still matches by its feature identifier), and a class
    # it would add while dbCAN's own family already gives the gene a CAZy class of another kind is held back: the class
    # dbCAN's family gives stands, and the disagreement is a P8 conflict (nothing is overridden silently, §4.5).
    consensus = cazy_consensus([row for row, level in leveled_informing if _rank(level) <= _rank("E4")], res)
    cazy_added: list[str] = []
    cazy_held_back: set[str] = set()
    if consensus:
        by_row = {row.evidence_id: found.family for found in consensus.values() for row in found.rows}
        without = {match.klass.id for match in matches}
        with_consensus = class_matches(class_input, res, ignored_members, by_row)
        added = [match for match in with_consensus if match.klass.id not in without]
        given = [match for match in matches if match.klass.any.cazy_consensus]
        if added and given:
            cazy_held_back = {match.klass.id for match in added}
            for match in added:
                conflicts.append(
                    _conflict(
                        "P8",
                        [*match.rows, *given[0].rows],
                        f"the CAZy consensus {', '.join(sorted({found.family for found in consensus.values() if cazy_class_of(found.family, res) is match.klass}))} "
                        f"would give the class {match.klass.label}; dbCAN's own family gives the class {given[0].klass.label}, which stands "
                        "(the consensus adds classes and takes none away)",
                    )
                )
        matches = [match for match in with_consensus if match.klass.id not in cazy_held_back]
        cazy_added = [match.klass.id for match in matches if match.klass.id not in without]

    # P7: the TC rows, the TM count and the ABC domain order. With T342's switch (on since decision 42) family rows are
    # checked too, and a class that the mismatched TC rows alone name is dropped (so a TCDB family gives no transport role
    # on a protein with no transmembrane segment); a mismatched TC subfamily is a conflict either way.
    tm_count, tm_rows = _tm_count(rows, res, tool_runs_done)
    p7 = res.policy("P7")
    family_switch = bool(values.get(p7["family_level_switch"]))
    tc_levels = set(p7.get("levels_checked") or ()) | ({"family"} if family_switch else set())
    tc_rows = [row for row in rows if row.feature_type == p7["feature_type"] and row.qualifiers.get("tc_level") in tc_levels]
    mismatched = [row for row in tc_rows if tm_count == 0 and _casts_transport_vote(row)]
    for row in mismatched:
        conflicts.append(
            _conflict(
                "P7",
                [row],
                f"TC {row.qualifiers.get('tc_level')} {row.feature_id} (class {row.qualifiers.get('tc_class')}) is a "
                "membrane transport system; the protein has no transmembrane segment",
            )
        )
    order, order_rows = _abc_order(rows, p7)
    for row in tc_rows:
        expected = (p7.get("abc_domain_order") or {}).get(row.feature_id)
        if expected and order and expected != order:
            conflicts.append(
                _conflict(
                    "P7",
                    [row, *order_rows],
                    f"TC subfamily {row.feature_id} has the domain order {expected}; the protein's is {order} (its first "
                    f"NBD {order_rows[0].feature_id} at {order_rows[0].q_start}, first TMD {order_rows[1].feature_id} at "
                    f"{order_rows[1].q_start})",
                )
            )
    if unchecked_rows:
        flags[p7_caps["unchecked_flag"]] = _flag(
            p7_caps["unchecked_flag"],
            unchecked_rows,
            f"{_tm_unchecked_cause(rows, res, tool_runs_done)}, so "
            + _and(sorted({f"TC {row.qualifiers.get('tc_level')} {row.feature_id}" for row in unchecked_rows}))
            + " could not be checked against a membrane segment (P7)",
        )
    # T501: the protein's transmembrane segments are not assessed (DeepTMHMM2 gave no full-length topology and no other source
    # answered): the flag, never a count of zero. When the next source answered, the summary says whose count it is.
    tm_skipped = _tm_skipped_rows(rows, res, tool_runs_done)
    if tm_skipped:
        problems = _and(sorted({str(row.qualifiers.get("problem") or "no reason recorded") for row in tm_skipped}))
        partial = _tm_partial_rows(rows, res, tool_runs_done)
        if tm_count is None:
            flags[p7["not_assessed_flag"]] = _flag(
                p7["not_assessed_flag"],
                [*tm_skipped, *partial],
                f"{_and(_tm_skipped_tools(rows, res, tool_runs_done))} gave the protein no full-length topology ({problems}) and no "
                "other transmembrane source answered, so its transmembrane segments are not assessed"
                + (f" (the {len(partial)} segment(s) of its partial prediction are a lower bound)" if partial else "")
                + " (P7)",
            )
        else:
            notes.append(
                f"{_and(_tm_skipped_tools(rows, res, tool_runs_done))} gave the protein no full-length topology ({problems}); its "
                "transmembrane count is the next source's (P7)."
            )
        evidence.update(row.evidence_id for row in [*tm_skipped, *partial])
    # The summary says which TC rows give no transport role, at this place among the notes, once the role is known: a
    # protein another class makes a transporter (an MFS_1 domain) keeps the role, and then only the conflict says it.
    p7_note = (len(notes), sorted(mismatched, key=lambda r: r.feature_id)) if family_switch and mismatched else None
    if p7_note is not None:
        dropped = {row.evidence_id for row in mismatched}
        matches = [m for m in matches if not all(r.evidence_id in dropped for r in m.rows)]

    # P12 (card T825, the orchestrator's recommendation): a transcription-factor call that rests on the fungal-specific TF domains alone, with no DNA-binding domain found, yields to an enzyme class the gene
    # also matches with a role at E3 or stronger. The TF match stays in ``matches`` (the summary names it among the other classes) and is a P12 conflict; the review flag stays.
    passed_over = _tf_yields(matches, res)
    if passed_over and _choose_class(matches).klass.id not in passed_over:  # type: ignore[union-attr]
        passed_over = frozenset()  # an enzyme class already wins by its level or its place in the class map: nothing yields, nothing is recorded
    chosen = _choose_class(matches, passed_over)
    klass = chosen.klass if chosen else None
    if passed_over and chosen is not None:
        tf_match = next(m for m in matches if m.klass.id in passed_over)
        conflicts.append(
            _conflict(
                "P12",
                [*tf_match.rows, *chosen.rows],
                f"the transcription-factor call rests on the fungal-specific TF domain(s) alone (no DNA-binding domain was found); the class {chosen.klass.label} ({chosen.level}) is an enzyme family "
                "and decides, so the gene is not called a transcription factor",
            )
        )

    # Integrity (§4.4, T820): the label and the kind of the check that gave it (catalytic or domain); None when catalytic_integrity did not run on the gene
    # and nothing else gave a verdict (T534: antiSMASH's active-site finder writes integrity rows too; T820: so does the state of a Starship component).
    _, by_pfam, integrity_rows, asf_left_out = _integrity(rows, res)
    # T821: the copies of a best-copy model that did not give its verdict, said in the summary and kept as evidence
    other_copies = [row for row in asf_left_out if row.annotator == INTEGRITY_ANNOTATOR]
    asf_left_out = [row for row in asf_left_out if row.annotator != INTEGRITY_ANNOTATOR]
    if other_copies:
        evidence.update(row.evidence_id for row in other_copies)
        for pfam in sorted({row.feature_id.split(":", 1)[0] for row in other_copies}):
            others = sorted(row.feature_id.split(":", 1)[1] for row in other_copies if row.feature_id.startswith(pfam + ":"))
            notes.append(
                f"{pfam}: the best of its copies is {by_pfam[pfam]}, which the rule reads as the protein's (one intact copy suffices for the family); "
                f"{len(others)} other cop{'y' if len(others) == 1 else 'ies'} {'is' if len(others) == 1 else 'are'} {_and(others)}."
            )
    component_label, component_rows = _component_integrity(rows, res)
    integrity_ran = INTEGRITY_ANNOTATOR in tools_done
    integrity_call = _integrity_call(integrity_rows, component_label, klass, integrity_ran, res)
    integrity, integrity_kind = integrity_call.label, integrity_call.kind
    evidence.update(row.evidence_id for row in [*integrity_rows, *component_rows])
    # T534: a domain of antiSMASH's active-site finder that lost its catalytic residues and that P16 does not count (a KR, a DH) is said, never a label of the gene.
    lost_domains = [row for row in asf_left_out if row.feature_id.split(":", 1)[1] == "degraded"]
    if lost_domains:
        named = _and(sorted({row.feature_id.split(":", 1)[0] for row in lost_domains}))
        found = sorted({site for row in lost_domains for site in (row.qualifiers.get("lost_essential_sites") or ())})
        sites = _and(found) if found else "a catalytic residue"
        notes.append(
            f"antiSMASH's active-site finder reads the {named} domain(s) of the gene as degraded ({sites} not found); P16 counts only "
            f"{_and(list(res.policy('P16')['asf']['integrity_domains']))} toward the gene's integrity and E1."
        )
        evidence.update(row.evidence_id for row in lost_domains)

    # P12 (T484, comparison rows B23 and B27): review flags on a transcription-factor call. They change no role, level or class.
    flags.update(_tf_review_flags(rows, by_pfam, integrity_rows, INTEGRITY_ANNOTATOR in tools_done, res))
    # §6.1 rule 3 (T484, row B21): two enzyme or transport classes on domains that do not overlap may be a merged gene model.
    fused = _fused_gene_model_flag(matches, res)
    if fused is not None:
        flags[fused.flag] = fused

    # E1 (P1, P16): a characterized reference, class-consistent, at the P450 identity on a P450, and no destroyed catalytic site (T438: an
    # integrity nothing assessed does not block it).
    p1 = res.policy("P1")
    e1_gate = _e1_integrity_gate(
        by_pfam,
        integrity_rows,
        res,
        # what the label not_applicable said until T820: the class is no enzyme family and no residue row read the gene
        no_residue_check_applies=integrity_ran and not by_pfam and klass is not None and not klass.enzyme,
        component_label=component_label,
        component_rows=component_rows,
    )
    is_p450 = any(match.klass.id == p1["p450_class"] for match in matches)
    e1_rows: list[Row] = []
    not_e1: dict[str, list[str]] = {}
    for row in rows:
        if row.feature_type != p1["feature_type"] or row.level_hint != "E1" or row.qualifiers.get(p1["e1_candidate_qualifier"]) is not True:
            continue
        reasons = []
        if is_p450 and (
            (row.identity or 0.0) < float(values[p1["p450_min_identity"]])
            or (row.q_coverage or 0.0) < float(values[p1["p450_min_coverage"]])
            or (row.t_coverage or 0.0) < float(values[p1["p450_min_coverage"]])
        ):
            reasons.append(f"a P450 reference needs identity >= {values[p1['p450_min_identity']]:g} (P1)")
        consistent, why = _consistent(row, klass)
        if not consistent:
            reasons.append(why or "class-inconsistent")
            conflicts.append(_conflict("P1", [row, *(chosen.rows if chosen else [])], f"{why}: it counts as family evidence, not E1"))
        # T820: a degraded domain does not block a reference that the domain's rule lists as lacking the same residue itself
        blocked = e1_gate.blocked_for(row, res.policy("P16")["e1_degraded_as_reference"]["qualifier"])
        if blocked:
            reasons.append(blocked)
        if reasons:
            not_e1.setdefault("; ".join(reasons), []).append(_row_name(row))
        else:
            e1_rows.append(row)
            levels[row.evidence_id] = "E1"

    for reason, names in sorted(not_e1.items()):
        shown = ", ".join(sorted(names)[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        notes.append(f"Characterized reference{'s' if len(names) > 1 else ''} {shown} not E1: {reason}.")

    # T468 (board decision 61): the level and the function that transfers. A reference with experimental evidence of any kind gave the
    # level E1 above; a reaction class, an EC number and a reference name transfer only from a shown activity, so a gene whose E1
    # references show none says why in its summary.
    function_rows = [row for row in e1_rows if _transfers(row, res)]
    function_withheld = _function_withheld(e1_rows, res) if e1_rows and not function_rows else None
    if function_withheld:
        shown = ", ".join(sorted(_row_name(row) for row in e1_rows)[:3]) + (f" and {len(e1_rows) - 3} more" if len(e1_rows) > 3 else "")
        several = len(e1_rows) > 1
        notes.append(
            f"Characterized reference{'s' if several else ''} {shown} {'give' if several else 'gives'} the level E1 and "
            f"{'transfer' if several else 'transfers'} no function: {function_withheld}, so no reaction class, EC number or reference "
            f"name is transferred from {'them' if several else 'it'} (P1)."
        )

    # T534 (board decision 56 Q2): a gene with no class of its own takes the class of its confirmed E1 reference, by the EC group that defines a class or
    # by a signed row of the PI's table; the class gives its role like any class (T348's review of the class map applies).
    reference_class: refclass.ReferenceClass | None = None
    class_gap_references: tuple[Row, ...] = ()
    if not matches and e1_rows:
        reference_class, class_notes = class_from_reference(function_rows, e1_rows, res)
        notes.extend(class_notes)
        if reference_class is not None:
            matches.append(ClassMatch(res.klass(reference_class.class_id), "E1", [reference_class.reference]))
        else:
            class_gap_references = tuple(_by_identity(e1_rows))

    # T788 (the user's decisions of 2026-11-12, "Rank below functional" and "Also an E1 reference"): the identifiers a class lists as its ``fallback`` (the CCHC zinc knuckle and the RNase H domain
    # signatures, rows of kind te_fallback) give the class only for a gene with NO other class (none from a domain, a family, a TF call or the class of a reference above, at any level) AND no
    # confirmed E1 reference (``e1_rows`` above: the reference P1, T534 and T468 count as a characterized reference, whatever its function and whether or not it maps to a class). A gene that has
    # either keeps what it would have without them, and the summary says the signature was outranked; the other signatures of the class keep their rank in the class map's order.
    fallback_found = fallback_matches(class_input, res, ignored_members)
    if fallback_found:
        if not matches and not e1_rows:
            matches.extend(fallback_found)
        else:
            outranked = [m for m in fallback_found if all(m.klass.id != found.klass.id for found in matches)]
            if outranked:
                signatures = sorted(
                    {
                        row.feature_id if row.feature_id in (m.klass.fallback.pfam if m.klass.fallback else ()) else str(row.qualifiers.get("interpro") or row.feature_id)
                        for m in outranked
                        for row in m.rows
                    }
                )
                many = len(signatures) > 1
                if matches:
                    first = min(matches, key=lambda m: (_rank(m.level), m.klass.precedence))
                    by = f"the class {first.klass.label}"
                    below = "a functional class"
                else:
                    shown = sorted({_row_name(row) for row in e1_rows})
                    by = f"the characterized reference{'s' if len(shown) > 1 else ''} " + ", ".join(shown[:3]) + (f" and {len(shown) - 3} more" if len(shown) > 3 else "")
                    below = "a characterized (E1) reference"
                notes.append(
                    f"The signature{'s' if many else ''} {_and(signatures)} of the class {outranked[0].klass.label} rank{'' if many else 's'} below {below} and "
                    f"{'are' if many else 'is'} outranked by {by} (§6.1 rule 3)."
                )
                evidence.update(row.evidence_id for m in outranked for row in m.rows)
                if not matches:
                    evidence.update(row.evidence_id for row in e1_rows)

    # T287 split (b), P2 (gate G4, the user's decision of 2026-11-12): a structural neighbour (a structure_hit row, E4 at most) names a class only through the class map's own Pfam and InterPro identifiers
    # applied to the FAMILY units of its label, and only for a gene that has no sequence class at all (none from a domain, a family, a reference or the class of an E1 reference above). It never gives a role
    # (a role needs a class at E3 or better, and the row counts at E4), a reaction class or an EC number. A unit among the class map's ``fallback`` identifiers (T788) counts when no other class is found and no E1 reference is confirmed.
    if not matches:
        structure_rows = [(row, level) for row, level in leveled_informing if row.feature_type == STRUCTURE_HIT]
        structure_found = class_matches(structure_rows, res, ignored_members) or (fallback_matches(structure_rows, res, ignored_members) if not e1_rows else [])  # T788: a fallback unit yields to an E1 reference too
        if structure_found:
            matches.extend(structure_found)
            first = structure_found[0]
            named = _and(sorted({str(unit) for row in first.rows for unit in row.qualifiers.get("family_units") or ()}))
            notes.append(
                f"The class {first.klass.label} rests on a structural neighbour alone ({_and(sorted({_row_name(row) for row in first.rows}))}; family {named}): it counts at most E4 and gives no role (P2)."
            )

    # E2 (§5, P16): a specialized classifier's family whose domain, and the gene, are competent.
    e2_rows: list[Row] = []
    sources = res.policy("P16").get("e2_sources") or {}
    if integrity in tuple(res.policy("P16")["e2_integrity"]):
        for row in informing:
            rule = sources.get(row.feature_type)
            if rule is None or levels[row.evidence_id] != "E3":
                continue
            if rule.get("qualifier") and not _qualifier_matches(row, rule["qualifier"]):  # T477: never a non-peptidase homologue
                continue
            pfams: Sequence[str] = rule.get("integrity_pfams") or ()
            if rule.get("by_feature_id"):
                pfams = rule["by_feature_id"].get(row.feature_id) or ()
            if rule.get("tc_level"):
                if row.qualifiers.get("tc_level") != rule["tc_level"]:
                    continue
                pfams = next((p for prefix, p in (rule.get("by_prefix") or {}).items() if row.feature_id.startswith(prefix + ".")), ())
            if any(by_pfam.get(pfam) == "competent" for pfam in pfams):
                levels[row.evidence_id] = "E2"
                e2_rows.append(row)
                evidence.update(r.evidence_id for r in integrity_rows if r.feature_id.split(":", 1)[0] in pfams)

    # T621 (board decision 70, D-O5): the Starship captain role is E3 from one source (a Pfam captain-family call or starfish's YR profile) and E2 when both agree
    # on the gene (two independent searches of the same family: the one-source rows keep E3 in the evidence table).
    _captain_rows = [row for row in informing if row.feature_type in res.policy("P5")["feature_types"]]
    if {row.qualifiers.get("captain_source") or row.qualifiers.get("component_source") for row in _captain_rows} >= {"starfish", "pfam"}:
        for row in _captain_rows:
            levels[row.evidence_id] = "E2"
    level = _stronger(*(levels[row.evidence_id] for row in informing)) if informing else "E5"
    level_rows = [row for row in informing if levels[row.evidence_id] == level] if informing else []
    # A class's level may have risen (E2): read the matches' levels again from the rows' confirmed levels. An ``all``
    # class keeps the weakest of its groups (no E2 source is a multi-domain class, so its level cannot rise).
    for match in matches:
        if not match.klass.all:
            match.level = _stronger(*(levels[r.evidence_id] for r in match.rows))
    chosen = _choose_class(matches, passed_over)
    klass = chosen.klass if chosen else None
    # T820: a gene with no verdict takes its integrity label and kind from its final class, the one a fallback signature, a structural neighbour or a
    # characterized reference may have given since the verdict was read (a verdict is the rows' and does not move; the E1 rule above read the class it had).
    integrity_call = _integrity_call(integrity_rows, component_label, klass, integrity_ran, res)
    integrity, integrity_kind = integrity_call.label, integrity_call.kind
    if integrity_call.source == res.policies["integrity"]["positive_only"]["value"]:
        named = _and(sorted({row.feature_id.split(":", 1)[0] for row in integrity_rows}))
        notes.append(f"Catalytic integrity from InterProScan's PIRSR rule {named}: its active-site or metal group holds its residues; this source reports no loss.")
    notes.extend(_pirsr_and_rules(rows, integrity_rows, integrity_call, res))

    # Role votes (§6.1 rule 3, P1, P5, P6, P10, P12).
    role_max = res.policies["role_giving_max_level"]
    votes: list[Vote] = []
    # T522 (decision 61), T540: a vote for the role transport (a reference's category, a class) needs a membrane segment and one of the votes
    # of P7's transport_role (TCDB, ConTP, a Pfam transporter family); without either it is not cast, and the gene carries the flag (below).
    # The class stays the gene's.
    gate = _transport_gate(rows, res, values, tools_done, tool_runs_done, tm_count, tm_rows)
    withheld_votes: list[Vote] = []
    p5 = res.policy("P5")
    p5_expected_classes = frozenset(p5["expected_class_overrides"]["classes"])
    captain_rows = [row for row in informing if row.feature_type in p5["feature_types"]]
    reference_votes: list[Vote] = []
    for row in informing:
        if row.feature_type != p1["feature_type"] or _rank(levels[row.evidence_id]) > _rank(role_max):
            continue
        if p1.get("role_only_from_e1_candidates") and not (
            row.level_hint == "E1" and row.qualifiers.get(p1["e1_candidate_qualifier"]) is True
        ):
            continue
        role, what = _reference_role(row, res)
        if role is None:
            continue
        if role == res.policy("P6")["role"] and row not in e1_rows:
            notes.append(f"Reference {_row_name(row)} names {role}, which only a confirmed E1 reference gives (P6).")
            continue
        if role == res.policy("P12")["role"] and not any(m.klass.id == res.policy("P12")["class"] for m in matches):
            notes.append(f"Reference {_row_name(row)} names regulation, which only a transcription-factor call gives (P12).")
            continue
        if _is_curated_reference_role(row, res) and row not in e1_rows:
            notes.append(f"Reference {_row_name(row)} is a curated reference of {role}, which only a confirmed E1 reference gives (P1 curated_roles).")
            continue
        vote = Vote("reference", role, levels[row.evidence_id], [row], f"the characterized reference {_row_name(row)} ({what})")
        if role == gate.role and gate.withholds:
            withheld_votes.append(vote)
            continue
        reference_votes.append(vote)
    if reference_votes:
        votes.append(
            min(
                reference_votes,
                key=lambda v: (_rank(v.level), -(v.rows[0].identity or 0.0), -(v.rows[0].score or 0.0), v.rows[0].evidence_id),
            )
        )
    # T605 (board decision 68): the role MIBiG curates for the reference gene a pair of an S1 or S2 match pairs this protein with, through the vocabulary's role table, where the
    # entry records evidence for the function. One vote, of kind "syntenic": it ranks below a class and a core call at the same level and never contradicts a core call.
    syntenic_vote, syntenic_notes = _syntenic_role_vote(syntenic, informing, levels, matches, e1_rows, gate, withheld_votes, res, values)
    notes.extend(syntenic_notes)
    if syntenic_vote is not None:
        votes.append(syntenic_vote)
    p10 = res.policy("P10")
    core_rows = [row for row in rows if row.feature_type == p10["feature_type"]]
    rule_core = [row for row in core_rows if core_call_kind(row.feature_id, p10) == "rule_based"]
    ml_core = [row for row in core_rows if core_call_kind(row.feature_id, p10) == "ml"]
    corefinder = [row for row in rows if row.feature_type == p10["corefinder_feature_type"]]
    corefinder_core = [row for row in corefinder if row.feature_id == p10["corefinder_core_label"]]
    corefinder_other = [row for row in corefinder if row.feature_id != p10["corefinder_core_label"]]
    # A rule-based call whose label asks for no domain of a scaffold enzyme (no_role_labels) casts no role vote; the gene
    # stays the detector's anchor (core_rows), so it is no edge gene and an ML vote on it is not "alone".
    role_core = [row for row in rule_core if not core_call_gives_no_role(row.feature_id, p10)]
    no_role_core = [row for row in rule_core if core_call_gives_no_role(row.feature_id, p10)]
    core_level = _stronger(*(levels[row.evidence_id] for row in role_core)) if role_core else "E5"
    # A core call that prevails gives the role at any level (the role of the gene the BGC Mining detectors named its
    # core); one that does not prevails only from role_giving_max_level (E3), as every vote.
    core_prevails = False
    ml_alone = False
    informing_ids = frozenset(row.evidence_id for row in informing)
    if role_core and (p10["core_call_prevails"] or _rank(core_level) <= _rank(role_max)):
        votes.append(Vote("core_call", p10["role"], core_level, role_core, f"the core call {', '.join(sorted(r.feature_id for r in role_core))}"))
        core_prevails = bool(p10["core_call_prevails"])
    elif not rule_core and p10["ml_core_vote_prevails"] and (
        ml_rows := [row for row in (*ml_core, *corefinder_core) if row.evidence_id in informing_ids]
    ):
        # only a vote that informs the level (a CoreFinder label the policies never let inform one gives no role)
        votes.append(
            Vote(
                "core_call",
                p10["role"],
                _stronger(*(levels[row.evidence_id] for row in ml_rows)),
                ml_rows,
                f"the ML core vote {', '.join(sorted({_core_vote_name(r, p10) for r in ml_rows}))}",
            )
        )
        core_prevails = True
        ml_alone = True
    if no_role_core:
        named = ", ".join(sorted({row.feature_id for row in no_role_core}))
        notes.append(f"The core call {named} casts no role vote: its label asks for no domain of a scaffold enzyme (P10 no_role_labels).")
    class_vote = None
    if chosen and chosen.klass.role and _rank(chosen.level) <= _rank(role_max):
        what = f"the class {chosen.klass.label}"
        if reference_class is not None and chosen.klass.id == reference_class.class_id:
            what += f" (named by the characterized reference {_row_name(reference_class.reference)})"
        cast = Vote("class", chosen.klass.role, chosen.level, chosen.rows, what)
        if cast.role == gate.role and gate.withholds:
            withheld_votes.append(cast)
        else:
            class_vote = cast
            votes.append(class_vote)
    kind_order = {"reference": 0, "core_call": 1, "class": 2, "syntenic": 3}

    role_source: str
    forced: Vote | None = None  # the core vote that prevails (P10), which decides the role
    if captain_rows:
        role = str(p5["role"])
        first = captain_rows[0]
        role_source = f"the Starship {'captain' if first.feature_type == p5['feature_type'] else 'family-gene'} row {first.feature_id} (P5)"
        # every role-giving vote of another role it takes precedence over: references, core calls and classes
        # T826: a class of P5's expected_class_overrides is starfish's own family under another name: outranking it records no conflict
        overridden = [vote for vote in votes if vote.role != role and vote.kind != "class"] + [
            Vote("class", match.klass.role, match.level, match.rows, f"the class {match.klass.label}")
            for match in matches
            if match.klass.role and match.klass.role != role and _rank(match.level) <= _rank(role_max) and match.klass.id not in p5_expected_classes
        ]
        evidence.update(row.evidence_id for row in captain_rows)
        # T628 (board decision 72, D5): a Starship component that is disrupted or truncated keeps its name and its role; its state and the evidence are a note of the gene's summary (so of the
        # exports' /note and Note), once for each component (the captain's two sources share one)
        said: set[str] = set()
        for row in captain_rows:
            state, component = row.qualifiers.get("component_state"), str(row.qualifiers.get("component_id") or "")
            if state in ("disrupted", "truncated") and component not in said:
                said.add(component)
                reasons = "; ".join(str(r) for r in row.qualifiers.get("component_reasons") or [])
                notes.append(f"Starship component {row.qualifiers.get('component_family')} ({component or 'no id'}) is {state}" + (f": {reasons}." if reasons else "."))
        if overridden:
            conflicts.append(
                _conflict(
                    "P5",
                    [*captain_rows, *(r for vote in overridden for r in vote.rows)],
                    f"the {res.captain_words.possessive} role starship_machinery takes precedence over "
                    + ", ".join(f"{vote.role} from {vote.what}" for vote in overridden),
                )
            )
    else:
        # P10: a core call that prevails decides over the gene's class; it gives way to a core_compatible class, to the
        # reference P10 lets outrank it, and (an ML vote alone) to any class or reference vote. One that does not prevail is
        # contradicted by a reference or a class (not core_compatible) of another role at the same or a stronger level.
        core_vote = next((vote for vote in votes if vote.kind == "core_call"), None)
        gave_way = False
        if core_vote is not None and core_prevails:
            cast_class = next((vote for vote in votes if vote.kind == "class"), None)
            outranking_rule = p10["outranking_reference"]
            outranking = [
                vote
                for vote in reference_votes
                if _rank(vote.level) <= _rank(outranking_rule["level"]) and str(vote.rows[0].qualifiers.get("database") or "") in outranking_rule["databases"]
            ]
            decides = min(outranking, key=lambda v: (_rank(v.level), -(v.rows[0].identity or 0.0), -(v.rows[0].score or 0.0), v.rows[0].evidence_id)) if outranking else None
            if (
                p10["core_compatible_class_keeps_role"]
                and cast_class is not None
                and chosen is not None
                and chosen.klass.core_compatible
                and cast_class.role != core_vote.role
            ):
                # a family the detectors anchor on that is no scaffold enzyme: the class keeps its role, and the call is no contradiction
                votes = [vote for vote in votes if vote is not core_vote]
                notes.append(f"{core_vote.what[0].upper()}{core_vote.what[1:]} names the gene an anchor of its cluster; {cast_class.what} keeps its role {cast_class.role} (P10).")
                gave_way = True
            elif decides is not None and decides.role != core_vote.role:
                # the function a curated database records with evidence for a confirmed reference outranks a detector's call
                votes = [vote for vote in votes if vote is not core_vote and vote.kind != "reference"] + [decides]
                conflicts.append(
                    _conflict(
                        "P10",
                        [*core_vote.rows, *decides.rows],
                        f"{core_vote.what} would make the gene scaffold_biosynthesis; {decides.what} gives {decides.role} "
                        f"(a function recorded with evidence for a reference confirmed at {outranking_rule['level']} decides over a core call)",
                    )
                )
                gave_way = True
            elif ml_alone and p10["ml_vote_yields"]:
                stronger = [vote for vote in votes if vote.kind in ("reference", "class") and vote.role != core_vote.role]
                if stronger:
                    votes = [vote for vote in votes if vote is not core_vote]
                    conflicts.append(
                        _conflict(
                            "P10",
                            [*core_vote.rows, *(r for vote in stronger for r in vote.rows)],
                            f"{core_vote.what} would make the gene scaffold_biosynthesis; "
                            + ", ".join(f"{vote.what} gives {vote.role}" for vote in stronger)
                            + " (an ML vote with no rule-based call gives way to a class or a reference)",
                        )
                    )
                    gave_way = True
        if gave_way:
            pass
        elif core_vote is not None and core_prevails:
            # the core call of the BGC Mining detectors decides; every vote of another role is kept as a P10 conflict
            others = [
                vote
                for vote in votes
                if vote.kind not in ("core_call", "syntenic")
                and vote.role != core_vote.role
                and not (vote.kind == "class" and chosen is not None and chosen.klass.core_compatible)  # a core-compatible class is no contradiction
            ]
            if others:
                conflicts.append(
                    _conflict(
                        "P10",
                        [*core_vote.rows, *(r for vote in others for r in vote.rows)],
                        f"{core_vote.what} makes the gene scaffold_biosynthesis, which prevails over "
                        + ", ".join(f"{vote.role} from {vote.what}" for vote in others)
                        + " (a BGC Mining core call prevails)",
                    )
                )
            forced = core_vote
        elif core_vote is not None:
            contradicting = [
                vote
                for vote in votes
                if vote.kind not in ("core_call", "syntenic")
                and vote.role != core_vote.role
                and _rank(vote.level) <= _rank(core_vote.level)
                and not (vote.kind == "class" and chosen is not None and chosen.klass.core_compatible)
            ]
            if contradicting:
                votes = [vote for vote in votes if vote is not core_vote]
                conflicts.append(
                    _conflict(
                        "P10",
                        [*core_vote.rows, *(r for vote in contradicting for r in vote.rows)],
                        f"{core_vote.what} would make the gene scaffold_biosynthesis; "
                        + ", ".join(f"{vote.what} gives {vote.role}" for vote in contradicting),
                    )
                )
        if votes:
            winner = forced if forced is not None else min(votes, key=lambda v: (_rank(v.level), kind_order[v.kind]))
            role, role_source = winner.role, winner.what
            evidence.update(row.evidence_id for row in winner.rows)
            reference = next((vote for vote in votes if vote.kind == "reference"), None)
            class_vote = next((vote for vote in votes if vote.kind == "class"), None)
            if forced is None and reference is not None and class_vote is not None and reference.role != class_vote.role:
                conflicts.append(
                    _conflict(
                        "P1",
                        [*reference.rows, *class_vote.rows],
                        f"{reference.what} gives {reference.role}; {class_vote.what} gives {class_vote.role}; "
                        f"{'the reference' if winner is reference else 'the class'} decides at {winner.level}",
                    )
                )
            if syntenic_vote is not None and winner is not syntenic_vote:
                if syntenic_vote.role != winner.role:
                    conflicts.append(
                        _conflict(
                            "P1",
                            [*syntenic_vote.rows, *winner.rows],
                            f"{syntenic_vote.what} gives {syntenic_vote.role}; {winner.what} gives {winner.role}; {winner.what} decides at {winner.level}",
                        )
                    )
        elif level != "E5":
            role = "unknown_conserved"
            role_source = "no role-giving class: " + (
                f"{_and(sorted({vote.what for vote in withheld_votes}))} would give {gate.role}, withheld ({gate.reason()}; P7)"
                if withheld_votes
                else f"the class {klass.label} gives no role"
                if klass is not None and klass.role is None
                else "family, orthology or support evidence only"
            )
        else:
            role = "unknown"
            role_source = "no informative evidence"

    # T522: the role transport that a class or a reference would give is withheld: the flag names the missing half, the rows are unchanged.
    if withheld_votes and not captain_rows:
        what = _and(sorted({vote.what for vote in withheld_votes}))
        flags[p7["transport_role"]["flag"]] = _flag(
            p7["transport_role"]["flag"],
            [row for vote in withheld_votes for row in vote.rows] + gate.cast_rows + gate.tm_rows,
            f"{what} would give the role {gate.role}, which needs a transmembrane segment and one of {gate.needs}: {gate.reason()} (P7)",
        )
        notes.append(f"The role {gate.role} that {what} would give is withheld: {gate.reason()} (P7).")
    # T540: the role transport rests on ConTP or on a Pfam transporter family where no TCDB call covers the protein; the summary says so and
    # the rows that cast the vote are the gene's evidence.
    if gate.enforced and not gate.withholds and role == gate.role and not captain_rows and gate.votes and "tcdb" not in gate.votes:
        evidence.update(row.evidence_id for row in gate.cast_rows)
        notes.append(
            f"The role {gate.role} rests on {_and(_transport_vote_words(gate))}"
            + ("" if gate.topology_unknown else " and a transmembrane segment")
            + ": no TCDB call covers the protein (P7)."
        )

    if p7_note is not None and role != "transport":
        at, tc_named = p7_note
        named = " and ".join(f"TC {row.qualifiers.get('tc_level')} {row.feature_id}" for row in tc_named)
        verb = "gives" if len(tc_named) == 1 else "give"
        notes.insert(at, f"{named} {verb} no transport role: the protein has no transmembrane segment (P7).")

    # P10 flags: an ML core vote with no rule-based call; a rule-based core CoreFinder labels otherwise.
    if (ml_core or corefinder_core) and not rule_core:
        flags["core_ml_only"] = _flag("core_ml_only", [*ml_core, *corefinder_core], "a core gene called by an ML predictor only (P10, P3)")
    if rule_core and corefinder_other:
        flags["core_disagreement"] = _flag(
            "core_disagreement",
            [*rule_core, *corefinder_other],
            f"CoreFinder labels the core gene {', '.join(sorted({r.feature_id for r in corefinder_other}))} (P10)",
        )
    if rule_core and corefinder_core:
        notes.append("CoreFinder's biosynthetic label agrees with the core call (P10 support).")

    # P8: CAZy AA1/AA3/AA4/AA7 never override an SM oxidoreductase class. A label is dbCAN's own row or a family of the
    # consensus (decision 45, card T395), which names the annotators that agreed.
    p8 = set(res.policy("P8")["cazy_families"])
    aa_rows = {row.evidence_id: row for row in rows if row.feature_type == "cazy_family" and row.feature_id in p8}
    aa_families = {row.feature_id for row in aa_rows.values()}
    for family, found in consensus.items():
        if family in p8:
            aa_families.add(family)
            aa_rows.update({row.evidence_id: row for row in found.rows})
    sm_classes = [match for match in matches if match.klass.sm_oxidoreductase]
    if aa_rows and sm_classes:
        conflicts.append(
            _conflict(
                "P8",
                [*aa_rows.values(), *sm_classes[0].rows],
                f"the CAZy label {', '.join(sorted(aa_families))} does not override the class {sm_classes[0].klass.label}",
            )
        )
    rule = res.cazy
    for family, found in consensus.items():
        gives = cazy_class_of(family, res)
        if gives is not None and gives.id not in cazy_held_back and rule is not None:
            notes.append(
                f"CAZy family {family} is named by {_and([rule.label(annotator) for annotator in found.annotators])} "
                f"(at least {rule.min_annotators} of {', '.join(source.label for source in rule.sources)} agree), which gives "
                f"the class {gives.label} (P8)."
            )
            # T399 (decision 46): an annotator whose vote is its candidate row says so, so a reader never takes it for the
            # annotator's own recommendation.
            for annotator in found.annotators:
                if any(row.annotator == annotator and rule.is_candidate(row) for row in found.rows) and not any(
                    row.annotator == annotator and not rule.is_candidate(row) for row in found.rows
                ):
                    notes.append(
                        f"{rule.label(annotator)}'s vote for {family} is its candidate row: a family one of its methods names, "
                        f"for which its own agreement rule kept no family row (E4)."
                    )
            evidence.update(row.evidence_id for row in found.rows)

    # The values the summary carries.
    reaction_class = None
    e1_reference = None
    if level == "E1" and e1_rows:
        e1_reference = max(function_rows or e1_rows, key=lambda r: (r.identity or 0.0, r.score or 0.0, r.evidence_id))
        if function_rows:
            reaction_class, cut_note = _reaction_class(e1_reference, res, values)
            if cut_note:
                notes.append(cut_note)
        evidence.add(e1_reference.evidence_id)
        # An E1 enzyme no residue rule read says so (below, once the EC number and the role are known), and one whose truncated domain still reaches its
        # essential sites warns.
        p16 = res.policy("P16")
        if e1_gate.degraded_rows:
            # T820: E1 beside a degraded domain: every E1 reference is a characterized protein the domain's rule lists without the residue
            as_reference = p16["e1_degraded_as_reference"]
            flags[as_reference["flag"]] = _flag(
                as_reference["flag"],
                [*e1_rows, *e1_gate.degraded_rows],
                "a domain lacks an essential residue ("
                + _and(sorted({row.feature_id.split(":", 1)[0] for row in e1_gate.degraded_rows}))
                + ") and so does the characterized reference "
                + _and(sorted({row.feature_id.rsplit(":", 1)[-1] for row in e1_rows}))
                + ", which the rule lists among the reviewed proteins without it, so E1 stays (P16)",
            )
        if e1_gate.warned:
            flags[p16["e1_truncated_flag"]] = _flag(
                p16["e1_truncated_flag"],
                [*e1_rows, *e1_gate.warned],
                "a domain is truncated ("
                + _and(sorted({f"{row.feature_id.split(':', 1)[0]}, alignment {row.qualifiers.get('coverage') or 0:.0%} of the model's extent" for row in e1_gate.warned}))
                + ") but "
                + (
                    "no essential site is shown lost ("
                    + _and(sorted({str(site) for row in e1_gate.warned for site in (row.qualifiers.get("unread_essential_sites") or ())}))
                    + " not read)"
                    if any(row.qualifiers.get("unread_essential_sites") for row in e1_gate.warned)
                    else "the alignment reaches every essential site"
                )
                + ", so E1 stays (P16)",
            )
    # P17 (card T474): the EC consensus, on the classes and integrity decided above.
    assert res.ec_rule is not None
    ec_decision = ec_con.decide(
        rows,
        res.ec_rule,
        values,
        classes=[
            ec_con.ClassView(
                id=m.klass.id,
                label=m.klass.label,
                enzyme=m.klass.enzyme,
                ec_prefixes=m.klass.ec_prefixes,
                level=m.level,
                pfams=frozenset(r.feature_id for r in m.rows if r.feature_id in by_pfam),
                evidence_ids=tuple(r.evidence_id for r in m.rows),
            )
            for m in matches
            if not (captain_rows and m.klass.id in p5_expected_classes)  # T826: the NLR, HET and kinase classes of a gene P5 gave the role are starfish's own family, not a class that allows or vetoes an EC
        ],
        integrity_by_pfam=by_pfam,
        ko_assessments=ko_assessments,
        ko_table=res.ko_specificity,
        nomenclature=nomenclature,
    )
    notes.extend(ec_decision.words)
    conflicts.extend(ec_decision.conflicts)
    # P20 (cards T825 and T826, the user's decisions of 2026-11-20): what a gene with no role vote is, in four steps (the first that applies gives the role): 4a a transcription-factor NAME gives regulation,
    # 4b a protein-kinase GO term gives signaling, 4c the enzyme signs give other_enzymatic, 4d a known function that is no enzyme's gives other_cellular. The signs read the EC consensus and the reaction
    # class decided above, so the rule decides last. Nothing else of the call changes.
    enzyme_call: enz.EnzymeCall | None = None
    if role == "unknown_conserved" and not captain_rows and res.enzyme_role is not None:
        enzyme_call = enz.assess(
            res.enzyme_role,
            rows,
            ec=ec_decision.ec,
            reaction_class=reaction_class,
            e1_rows=e1_rows,
            reference_name=_row_name,
            ontology=ontology,
            go_source_ran=res.enzyme_role.go_annotator in tools_done,
            informative=lambda text: res.uninformative.judge(text).informative,
            transport_withheld=bool(withheld_votes),
        )
        if enzyme_call.moves:
            role, role_source = str(enzyme_call.role), enzyme_call.words()
            evidence.update(row.evidence_id for row in enzyme_call.evidence_rows())
    # P16: an E1 gene no residue check read says so, unless it is no enzyme. A gene with no enzyme class, no accepted EC number, no reaction class and no enzymatic role has
    # no residue to check: it carries no flag and its integrity_checked stays null. That is read from the final class, EC number and role, so it comes after P17 and P20.
    integrity_checked = e1_gate.checked
    if integrity_checked is False and integrity_ran and not by_pfam and not _is_enzyme(klass, ec_decision.ec, reaction_class, role, res):
        integrity_checked = None
    if level == "E1" and e1_rows and integrity_checked is False:
        unchecked = res.policy("P16")["e1_unchecked_flag"]
        flags[unchecked] = _flag(
            unchecked,
            e1_rows,
            (
                "no residue check of the integrity check read the gene ("
                + ("no residue rule covers its domains" if integrity_ran else "catalytic_integrity did not run")
                + "), so E1 rests on the characterized reference alone (P16)"
            ),
        )
    loc = _localization(rows, res, values)
    secretion = _secretion(rows, res, values, tool_runs_done)
    if loc.partial:
        notes.append(
            f"Localisation from {100 * (loc.fraction_read or 0.0):.0f}% of the sequence: DeepLoc 2.1's Fast model reads at most 1,022 "
            "residues (the first and last 511 of a longer protein)."
        )
    if secretion.klass not in (None, "not_secreted"):
        notes.append(
            f"Secretion class {secretion.klass}"
            + (f" ({', '.join(secretion.reasons)})" if secretion.reasons else "")
            + f" ({SECRETION_METHOD}, hint {SECRETION_LEVEL_HINT}; it sets no role)."
        )
    evidence.update(ec_decision.evidence_ids)
    evidence.update(row.evidence_id for row in [*loc.rows, *tm_rows, *secretion.rows, *e2_rows])
    evidence.update(ko_withheld)
    subclass = _subclass([row for row in rows if row.evidence_id not in capped_ids], klass, consensus)
    cazy_list = _cazy_families([row for row in rows if row.evidence_id not in capped_ids], consensus, CAZY_FAMILY_ANNOTATOR in tools_done)
    if chosen is not None:
        evidence.update(row.evidence_id for row in chosen.rows)
    # T483: a GO row tagged as over-propagated is evidence and may inform the level, but a summary does not cite it as the row that
    # decides a gene's level while an untagged row of that level exists.
    deciding = _deciding_rows([row for row in level_rows if not go_tags(row, res)] or level_rows, chosen, e1_reference, e2_rows)
    evidence.update(row.evidence_id for row in deciding)
    for flag in flags.values():
        evidence.update(flag.evidence_ids)
    for conflict in conflicts:
        evidence.update(conflict.evidence_ids)
    other = sorted({m.klass.label for m in matches if klass is not None and m.klass.id != klass.id and m.klass.role is not None})
    biosynthetic = role in set(res.policy("P4")["biosynthetic_roles"]) and _rank(level) <= _rank(res.policy("P4")["biosynthetic_max_level"])
    return ProteinCall(
        level=level,
        role=role,
        role_source=role_source,
        klass=klass,
        subclass=subclass,
        other_classes=other,
        integrity=integrity,
        integrity_kind=integrity_kind,
        integrity_source=integrity_call.source,
        integrity_by_pfam=by_pfam,
        reaction_class=reaction_class,
        ec=ec_decision.ec,
        localization=loc.value,
        tm_count=tm_count,
        flags=flags,
        conflicts=conflicts,
        evidence_ids=evidence,
        level_rows=deciding,
        notes=notes,
        support_items=support_items(informing, res),
        informing_rows=len(informing),
        core_rows=core_rows,
        core_prevailed=forced is not None,
        core_ml_alone=forced is not None and ml_alone,
        role_referenced=any(vote.role == role for vote in (*reference_votes, *((syntenic_vote,) if syntenic_vote is not None else ()))),
        class_matches=matches,
        e1_reference=e1_reference,
        biosynthetic=biosynthetic,
        class_vote=class_vote,
        cazy_consensus=consensus,
        cazy_added_classes=cazy_added,
        cazy_families=cazy_list,
        ko_assessments=ko_assessments,
        localization_top=loc.top,
        localization_set=loc.label_set,
        localization_fraction_read=loc.fraction_read,
        localization_partial=loc.partial,
        plastid_only=loc.plastid_only,
        gpi_proxy=secretion.gpi_proxy,
        gpi_usability=secretion.usability,
        secretion_class=secretion.klass,
        secretion_reasons=secretion.reasons,
        ec_votes=ec_decision.votes,
        ec_below_min_depth=ec_decision.below_min_depth,
        ec_orth_withheld=ec_decision.orth_withheld,
        ec_not_an_ec=ec_decision.not_an_ec,
        ec_rejection_kinds=ec_decision.rejection_kinds,
        rows=rows,
        e1_rows=e1_rows,
        function_withheld=function_withheld if level == "E1" else None,
        integrity_checked=integrity_checked if level == "E1" and e1_rows else None,
        reference_class=reference_class,
        class_gap_references=class_gap_references,
        enzyme=enzyme_call,
        tf_yielded=bool(passed_over and chosen is not None),
    )


def _tf_review_flags(
    rows: Sequence[Row], by_pfam: Mapping[str, str], integrity_rows: Sequence[Row], integrity_ran: bool, res: Resources
) -> dict[str, AnnotationFlag]:
    """P12's review flags of a protein whose ``transcription_factors`` rows hold a ``tf`` call (T484, comparison rows B23 and B27;
    decision 58 U7: they flag and change no role, level or class).

    * ``tf_without_dbd_check_gene_model`` (B23): the call rests on the fungal-specific TF domains alone (PF04082, PF11951: the
      list flags them TF-specific and not DNA-binding) and no DNA-binding domain was found. In the *R. edulis* verification of 15
      such models 6 had a gene-model or assembly problem, so the gene model is the first thing to check.
    * ``dbd_motif_noncanonical`` (B27): the only DNA-binding domain is the Zn(2)Cys(6) one, the annotator found its six cysteines
      with a spacing other than C-X2-C-X6-C-X5-12-C-X2-C-X6-8-C, and the integrity of its Pfam domain (``catalytic_integrity``'s
      rule ``zn2cys6_zinc_cluster``) is not ``competent``. A missing verdict counts as not competent, as P16 reads it: the rule is
      one of the Pfam domain PF00172, so a protein whose Zn(2)Cys(6) domain only a non-Pfam signature (CDD, PROSITE) matches has none.
    """
    review = res.policy("P12")["review"]
    candidate = next(
        (r for r in rows if r.feature_type == review["candidate_feature_type"] and r.feature_id == review["candidate_id"]), None
    )
    if candidate is None:
        return {}
    families = {r.feature_id: r for r in rows if r.feature_type == review["family_feature_type"]}
    own = [candidate, *(families[key] for key in candidate.qualifiers.get("dbd_families") or () if key in families)]
    flags: dict[str, AnnotationFlag] = {}
    if candidate.qualifiers.get(review["basis_qualifier"]) == review["non_dbd_basis"]:
        named = _and([str(key) for key in candidate.qualifiers.get("dbd_families") or ()])
        flags[review["without_dbd_flag"]] = _flag(
            review["without_dbd_flag"],
            own,
            f"the transcription-factor call rests on the fungal-specific TF domain {named} alone, which is TF-specific and not "
            "DNA-binding, and no DNA-binding domain of the list was found: check the gene model for a truncated 5' end, a split "
            "gene, a frame error or an assembly break (P12)",
        )
    if candidate.qualifiers.get(review["zn2cys6_only_qualifier"]) is True:
        subtype = next((r for r in rows if r.feature_type == review["subtype_feature_type"]), None)
        spacing = subtype.qualifiers.get(review["spacing_qualifier"]) if subtype is not None else None
        pfam = review["zn2cys6_integrity_pfam"]
        status = by_pfam.get(pfam)
        if isinstance(spacing, Mapping) and spacing.get(review["canonical_key"]) is False and status != "competent":
            flags[review["zn2cys6_flag"]] = _flag(
                review["zn2cys6_flag"],
                [candidate, subtype, *(r for r in integrity_rows if r.feature_id.split(":", 1)[0] == pfam)],
                "the Zn(2)Cys(6) domain is the only DNA-binding domain, its six cysteines do not have the spacing "
                f"{spacing.get('pattern')} and the integrity of the domain ({pfam}) is "
                + (
                    status
                    if status
                    else "not recorded: "
                    + (f"catalytic_integrity assessed no {pfam} domain of this protein" if integrity_ran else "catalytic_integrity did not run")
                )
                + "; check the DNA-binding domain (P12)",
            )
    return flags


def _bgc_neighbours(gene: GeneInput, bgcs: Sequence[BgcContext]) -> list[tuple[str, str]]:
    """``(side, locus tag)`` of the previous and next gene of each BGC that lists ``gene``, in the BGC's gene list (a genome input: the scope holds the genes of the BGCs alone, so the
    adjacency it can know is the BGC's)."""
    found: list[tuple[str, str]] = []
    for bgc in bgcs:
        order = list(dict.fromkeys(bgc.locus_tags))
        if gene.locus_tag not in order:
            continue
        index = order.index(gene.locus_tag)
        found.extend((side, order[index + step]) for step, side in ((-1, "preceding"), (1, "following")) if 0 <= index + step < len(order))
    return found


def sequence_neighbours(genes: Sequence[GeneInput]) -> dict[str, list[tuple[str, str]]]:
    """``locus tag -> [(side, neighbour's locus tag)]``: the previous and next gene of each gene on the same record of the input, by position (T823, D2). Only for a gene whose place the
    scope records. Read over a Gene Prediction input, whose scope holds every gene Gene Prediction kept, in a BGC or not, so the neighbour is the sequence's; a genome's scope holds the genes of the
    BGCs alone, so its adjacency is the BGC's (:func:`_bgc_neighbours`)."""
    by_record: dict[str, list[GeneInput]] = {}
    for gene in genes:
        if gene.scaffold is not None and gene.start is not None:
            by_record.setdefault(gene.scaffold, []).append(gene)
    found: dict[str, list[tuple[str, str]]] = {}
    for placed in by_record.values():
        order = sorted(placed, key=lambda g: (g.start or 0, g.end or 0, g.locus_tag))
        for index, gene in enumerate(order):
            found[gene.locus_tag] = [
                (side, order[index + step].locus_tag) for step, side in ((-1, "preceding"), (1, "following")) if 0 <= index + step < len(order)
            ]
    return found


def _split_tf_flag(
    gene: GeneInput,
    neighbours: Sequence[tuple[str, str]],
    by_tag: Mapping[str, GeneInput],
    gene_rows: Mapping[str, Sequence[AnnotationEvidence]],
    tools_done: frozenset[str],
    own_rows: Sequence[Row],
    res: Resources,
) -> AnnotationFlag | None:
    """``possible_split_tf`` (P12, T484, comparison row B23): the gene's call rests on a fungal-specific TF domain alone and an
    adjacent gene, on the same strand, holds a Zn(2)Cys(6) domain and no fungal-specific TF domain, so the two
    may be one gene split by the gene model (the *R. edulis* pair REDUTMP_056730/056740). ``neighbours`` are the genes next to it, as ``(side, locus tag)``: on the sequence for a gene of a
    Gene Prediction input, in a BGC or not (:func:`sequence_neighbours`, T823), else in the gene list of each BGC that lists it (:func:`_bgc_neighbours`). A strand that is not recorded is
    never the same strand. Returns ``None`` when no neighbour qualifies. The words name the neighbouring gene and no BGC."""
    review = res.policy("P12")["review"]
    if gene.strand not in (1, -1):
        return None
    candidate = next(
        (r for r in own_rows if r.feature_type == review["candidate_feature_type"] and r.feature_id == review["candidate_id"]), None
    )
    for side, neighbour_tag in neighbours:
        neighbour = by_tag.get(neighbour_tag)
        if neighbour is None or neighbour.seq_key is None or neighbour.strand != gene.strand:
            continue
        subtype = next(
            (
                row
                for row in (Row.of(e) for e in gene_rows.get(neighbour.seq_key, ()) if e.annotator in tools_done)
                if row.feature_type == review["subtype_feature_type"]
            ),
            None,
        )
        if subtype is None or subtype.qualifiers.get(review["fungal_specific_qualifier"]):
            continue
        return _flag(
            review["split_flag"],
            [*([candidate] if candidate is not None else []), subtype],
            f"the {side} gene {neighbour.locus_tag} is on the same strand and holds a Zn(2)Cys(6) DNA-binding "
            "domain and no fungal-specific TF domain: the two genes may be one gene split by the gene model (P12)",
        )
    return None


def _overlaps(a: Row, b: Row) -> bool:
    """Whether two rows with a position share a residue (``min(ends) - max(starts) + 1 > 0``, the project's overlap)."""
    return min(a.q_end or 0, b.q_end or 0) - max(a.q_start or 0, b.q_start or 0) + 1 > 0


def _class_span(klass: ProteinClass, domains: Sequence[Row]) -> str:
    """``cytochrome P450 (PF00067 38-504)``: a class with the domains that give its span."""
    return f"{klass.label} ({', '.join(sorted({f'{d.feature_id} {d.q_start}-{d.q_end}' for d in domains}))})"


def _fused_gene_model_flag(matches: Sequence[ClassMatch], res: Resources) -> AnnotationFlag | None:
    """``possible_fused_gene_model`` (T484, comparison row B21; policies ``fused_gene_models``): two classes of enzymes or transporters
    whose InterProScan ``domain`` rows do not overlap, none of them a domain of a cited natural fusion. The class order keeps only
    the first class of a merged gene model (a P450 merged with an MFS transporter stays a P450); the flag says there may be two."""
    section = res.policies["fused_gene_models"]
    roles, partners = set(section["roles"]), set(section["cited_partner_pfams"])
    if any(match.klass.role in set(section["exempt_roles"]) for match in matches):
        return None
    spans: list[tuple[ProteinClass, list[Row]]] = []
    for match in sorted(matches, key=lambda m: m.klass.precedence):
        if match.klass.role not in roles:
            continue
        domains = [
            row
            for row in match.rows
            if row.feature_type == section["span_feature_type"]
            and row.q_start is not None
            and row.q_end is not None
            and not (row.qualifiers.get("member") == "Pfam" and row.feature_id in partners)
        ]
        if domains:
            spans.append((match.klass, domains))
    words: list[str] = []
    rows: list[Row] = []
    for i, (first, first_rows) in enumerate(spans):
        for second, second_rows in spans[i + 1 :]:
            if any(_overlaps(a, b) for a in first_rows for b in second_rows):
                continue
            words.append(f"{_class_span(first, first_rows)} and {_class_span(second, second_rows)}")
            rows.extend([*first_rows, *second_rows])
    if not words:
        return None
    return _flag(
        section["flag"],
        rows,
        "two enzyme or transport classes on domains that do not overlap, " + "; ".join(words) + ": the gene model may merge two genes "
        "(the class order keeps the first as the gene's class; P450-reductase and P450-peroxidase fusions are cited natural fusions "
        "and are not flagged) (§6.1)",
    )


def _go_notes(rows: Sequence[Row], res: Resources) -> list[str]:
    """The note a gene's summary carries about its GO terms (T483): how many distinct terms (by ``go_primary_id``) are excluded
    from the level (obsolete or do-not-annotate) and how many of the others carry each over-propagation tag. Empty when the
    gene has none of either, and for a GO row the runner did not stamp."""
    go = res.policies["go_hygiene"]
    excluded: set[str] = set()
    tagged: dict[str, set[str]] = {}
    for row in rows:
        if row.feature_type != go["feature_type"]:
            continue
        term = row.qualifiers.get(go["primary_id_qualifier"])
        term = term if isinstance(term, str) and term else row.feature_id
        if go_excluded(row, res):
            excluded.add(term)
            continue  # counted once, as excluded: whatever tag it also has
        for tag in go_tags(row, res):
            tagged.setdefault(tag, set()).add(term)
    words: list[str] = []
    if excluded:
        words.append(f"{len(excluded)} obsolete or do-not-annotate (they inform no level)")
    if tagged:
        counted = ", ".join(f"{len(tagged[tag])} {tag}" for tag in GO_TAGS if tag in tagged)
        words.append(f"{len(set().union(*tagged.values()))} tagged as over-propagated ({counted}; evidence rows, not product evidence)")
    if not words:
        return []
    return [f"GO terms: {' and '.join(words)}."]


def _deciding_rows(level_rows: Sequence[Row], chosen: ClassMatch | None, e1: Row | None, e2: Sequence[Row]) -> list[Row]:
    """The rows that reach the gene's level: the confirmed reference (E1), the verified family (E2), else the class's rows
    at that level, else the rows at that level of one feature type (the first in order), so the list stays short."""
    if e1 is not None:
        return [e1]
    if e2:
        return list(e2)
    if not level_rows:
        return []
    level_ids = {row.evidence_id for row in level_rows}
    if chosen is not None:
        rows = [row for row in chosen.rows if row.evidence_id in level_ids]
        if rows:
            return rows
    first = min(level_rows, key=lambda r: (r.feature_type, r.evidence_id)).feature_type
    return [row for row in level_rows if row.feature_type == first]


def _not_assessed_rows(source: Mapping[str, Any], rows: Sequence[Row]) -> list[Row]:
    """The rows that say a TM source did not assess the protein (T501): the rows of the source's ``not_assessed_feature_type``
    (DeepTMHMM2: ``tm_topology_check``, T482's full-length check). DeepTMHMM2 writes a record only for the proteins it calls
    membrane proteins, so without such a row a protein it never predicted reads as one with no helix."""
    feature_type = source.get("not_assessed_feature_type")
    return [row for row in rows if feature_type and row.feature_type == feature_type]


def _tm_source(
    res: Resources, tool_runs_done: frozenset[tuple[str, str]], rows: Sequence[Row] | None = None
) -> Mapping[str, Any] | None:
    """The first TM source of ``tm_count_sources`` whose tool run is done (T275), or ``None`` when none is. With the protein's
    ``rows`` (T501) a source that did not assess the protein (:func:`_not_assessed_rows`) is skipped for it: the next source
    counts, and when none does the protein's transmembrane segments are not assessed."""
    for source in res.policies.get("tm_count_sources") or ():
        if (LOCALIZATION_ANNOTATOR, source["tool"]) not in tool_runs_done:
            continue
        if rows is not None and _not_assessed_rows(source, rows):
            continue
        return source
    return None


def _tm_skipped_rows(rows: Sequence[Row], res: Resources, tool_runs_done: frozenset[tuple[str, str]]) -> list[Row]:
    """The rows of the TM sources whose tool run is done and that did not assess the protein (T501), in the sources' order."""
    return [
        row
        for source in res.policies.get("tm_count_sources") or ()
        if (LOCALIZATION_ANNOTATOR, source["tool"]) in tool_runs_done
        for row in _not_assessed_rows(source, rows)
    ]


def _tm_skipped_tools(rows: Sequence[Row], res: Resources, tool_runs_done: frozenset[tuple[str, str]]) -> list[str]:
    """The TM sources (by tool) whose tool run is done and that did not assess the protein (T501), sorted."""
    return sorted(
        {
            source["tool"]
            for source in res.policies.get("tm_count_sources") or ()
            if (LOCALIZATION_ANNOTATOR, source["tool"]) in tool_runs_done and _not_assessed_rows(source, rows)
        }
    )


def _tm_partial_rows(rows: Sequence[Row], res: Resources, tool_runs_done: frozenset[tuple[str, str]]) -> list[Row]:
    """The transmembrane segments a TM source gave a protein it did not assess (T501): a prediction that is not full-length can
    still hold segments. They are evidence that the protein has a membrane segment, never its count (the segments after the
    prediction ends are unknown), so P7 and the classical-secretion class read them and ``tm_count`` does not."""
    return [
        row
        for source in res.policies.get("tm_count_sources") or ()
        if (LOCALIZATION_ANNOTATOR, source["tool"]) in tool_runs_done and _not_assessed_rows(source, rows)
        for row in rows
        if row.feature_type == "tm_topology" and row.feature_id in set(source["feature_ids"])
    ]


def _tm_count(rows: Sequence[Row], res: Resources, tool_runs_done: frozenset[tuple[str, str]]) -> tuple[int | None, list[Row]]:
    """The transmembrane segments of the first TM source that assessed the protein (T275, T501): ``None`` is not assessed (no TM
    source ran, or the ones that ran did not assess this protein), never ``0``."""
    source = _tm_source(res, tool_runs_done, rows)
    if source is None:
        return None, []
    found = [row for row in rows if row.feature_type == "tm_topology" and row.feature_id in set(source["feature_ids"])]
    return len(found), found


def _tm_unchecked_cause(rows: Sequence[Row], res: Resources, tool_runs_done: frozenset[tuple[str, str]]) -> str:
    """Why a TC family row of a membrane class could not be checked against a membrane segment (T485, T501): no TM source ran,
    or the TM source that ran gave this protein no full-length topology and no other answered."""
    if _tm_source(res, tool_runs_done) is None:
        return "no transmembrane source (DeepTMHMM2, Phobius) ran"
    return f"{_and(_tm_skipped_tools(rows, res, tool_runs_done))} gave the protein no full-length topology and no other transmembrane source answered"


@dataclass(frozen=True)
class TransportGate:
    """Whether the role ``transport`` may be given to one protein (T522, decision 61, the user's rule "transporters must be covered by
    TCDB AND contain transmembrane"; T540, the user's answers of 2026-10-29: the votes are data and ConTP and a Pfam transporter family
    join TCDB). ``votes`` are the rows that cast each vote of P7's ``transport_role.votes`` (a vote that no row casts is not a key);
    ``tm_rows`` the segments that satisfy the membrane half. ``votes_missing`` and ``tm_missing`` say, in words, which half fails
    (``None``: that half holds). ``topology_unknown`` is set when no TM source assessed the protein and the role is kept (a TC subfamily
    row, or a ConTP call and a TCDB call together: P7's ``tm_unchecked`` flag says so). ``enforced`` is the switch; ``needs`` is what the
    rule asks for, in words."""

    role: str
    enforced: bool
    votes: dict[str, list[Row]] = field(default_factory=dict)
    tm_rows: list[Row] = field(default_factory=list)
    votes_missing: str | None = None
    tm_missing: str | None = None
    topology_unknown: bool = False
    needs: str = ""

    @property
    def withholds(self) -> bool:
        return self.enforced and (self.votes_missing is not None or self.tm_missing is not None)

    @property
    def tcdb_rows(self) -> list[Row]:
        return self.votes.get("tcdb", [])

    @property
    def cast_rows(self) -> list[Row]:
        return [row for rows in self.votes.values() for row in rows]

    def reason(self) -> str:
        return "; ".join(part for part in (self.votes_missing, self.tm_missing) if part)


def _transport_vote_words(gate: TransportGate) -> list[str]:
    """The votes that carried the role transport, in words with the figures of each (ConTP's prototype and distance, a Pfam family)."""
    words = []
    for vote_id, rows in gate.votes.items():
        if vote_id == "contp":
            first = min(rows, key=lambda row: float(row.score if row.score is not None else 9.0))
            words.append(f"ConTP's nearest TC prototype {first.feature_id} at distance {float(first.score or 0.0):g}")
        elif vote_id == "pfam_family":
            words.append("the Pfam family " + _and(sorted({row.feature_id for row in rows})))
        else:
            words.append(f"{vote_id} {_and(sorted({row.feature_id for row in rows}))}")
    return words


def _vote_rows(vote: Mapping[str, Any], rows: Sequence[Row], membrane: set[str]) -> list[Row]:
    """The rows that cast one vote of P7's ``transport_role.votes`` (data, T540): the annotator's rows of the feature type whose qualifiers,
    TC levels, TC classes (``tc_classes_from: membrane_tc_classes``, or a list) and accessions the vote names all match."""
    classes = membrane if vote.get("tc_classes_from") == "membrane_tc_classes" else vote.get("tc_classes")
    found = []
    for row in rows:
        qualifiers = row.qualifiers
        if row.feature_type != vote["feature_type"] or row.annotator != vote["annotator"]:
            continue
        if any(qualifiers.get(key) != value for key, value in (vote.get("qualifier") or {}).items()):
            continue
        if vote.get("tc_levels") and qualifiers.get("tc_level") not in vote["tc_levels"]:
            continue
        if classes is not None and str(qualifiers.get("tc_class")) not in classes:
            continue
        if vote.get("accessions") is not None and row.feature_id not in vote["accessions"]:
            continue
        found.append(row)
    return found


def _vote_absence(vote: Mapping[str, Any], rows: Sequence[Row], tools_done: frozenset[str]) -> str:
    """Why one vote is not cast, in words: its annotator did not run, did not assess the protein (ConTP's ``not_assessed`` row, never read
    as "no vote"), or no row meets the vote."""
    annotator = vote["annotator"]
    if annotator not in tools_done:
        return f"{annotator} did not run, so {vote['absent']}"
    for row in rows:
        if row.annotator == annotator and row.feature_type == vote["feature_type"] and row.qualifiers.get("status") == "not_assessed":
            return f"{vote['name']} did not assess the protein ({row.qualifiers.get('reason')}), so {vote['absent']}"
    return f"{vote['absent']} ({vote['absent_detail']})"


def _transport_gate(
    rows: Sequence[Row],
    res: Resources,
    values: Mapping[str, Any],
    tools_done: frozenset[str],
    tool_runs_done: frozenset[tuple[str, str]],
    tm_count: int | None,
    tm_rows: Sequence[Row],
) -> TransportGate:
    """P7's transport requirement (T522, decision 61; T540, the user's answers of 2026-10-29): a transmembrane segment (``tm_count`` of at
    least 1 from the TM source that assessed the protein, or a segment of the partial DeepTMHMM2 prediction: a lower bound that proves a
    membrane segment, T501) **and** at least ``with_segment.min_votes`` of the votes of ``transport_role.votes``: a TCDB call (a TC family or
    subfamily row of a membrane transport class), a ConTP call (its nearest TC prototype within the cut-off, of a solute-transport subclass not on T539's list) or a Pfam
    transporter family (a ``domain`` row of the listed accessions; ``curation_status: proposed``). A TM source that assessed the protein and
    found none withholds the role (P7's mismatch), whatever the votes. When no TM source assessed the protein (none ran, or DeepTMHMM2 gave no
    full-length topology and nothing else answered) the role is kept, flagged, for a TC *subfamily* row (the user's answer "keep the role,
    flagged", T522) and for a ConTP call and a TCDB call together (decision 3 of T540: both call it a transporter and the topology is not
    known); a TC family row alone stays under T485's cap and nothing else keeps it. The rows are unchanged; the gate decides only whether a
    class or a reference may give the role."""
    p7 = res.policy("P7")
    rule = p7["transport_role"]
    if not values.get(rule["switch"]):
        return TransportGate(role=rule["role"], enforced=False)
    membrane = set(p7.get("membrane_tc_classes") or ())
    defined = list(rule["votes"])
    cast = {vote["id"]: found for vote in defined if (found := _vote_rows(vote, rows, membrane))}
    needs = " or ".join(vote["label"] for vote in defined)
    min_votes = int(rule["with_segment"]["min_votes"])
    votes_missing = None
    if len(cast) < min_votes:
        votes_missing = "; ".join(_vote_absence(vote, rows, tools_done) for vote in defined if vote["id"] not in cast)
    segments: list[Row] = []
    tm_missing = None
    unknown = rule["unknown_topology"]
    if tm_count is not None and tm_count >= 1:
        segments = list(tm_rows)
    elif tm_count == 0:
        tm_missing = "the protein has no transmembrane segment"
    elif partial := _tm_partial_rows(rows, res, tool_runs_done):
        segments = partial
    elif any(row.qualifiers.get("tc_level") == "subfamily" for row in cast.get(unknown["subfamily_of"], ())) or all(
        vote_id in cast for vote_id in unknown["all_of"]
    ):
        return TransportGate(rule["role"], True, cast, segments, None, None, topology_unknown=True, needs=needs)
    else:
        tm_missing = (
            f"{_tm_unchecked_cause(rows, res, tool_runs_done)}, so its transmembrane segments are not assessed, "
            "and only a TC subfamily, or a ConTP call and a TCDB call together, keep the role while they are"
        )
    return TransportGate(rule["role"], True, cast, segments, votes_missing, tm_missing, needs=needs)


def _p7_unchecked_rows(rows: Sequence[Row], res: Resources, values: Mapping[str, Any], tool_runs_done: frozenset[tuple[str, str]]) -> list[Row]:
    """The TC rows of a membrane class that P7 would check against a membrane segment and could not (T485, comparison row B16):
    none unless ``reconcile_p7_require_tm_source`` asks for a TM source and no TM source assessed the protein (:func:`_tm_source`:
    none ran, or, since T501, the one that ran gave this protein no full-length topology). A segment of such a partial
    prediction (:func:`_tm_partial_rows`) is a membrane segment, so the row is checked and consistent."""
    p7 = res.policy("P7")
    if (
        not values.get(p7["family_caps"]["unchecked_switch"])
        or _tm_source(res, tool_runs_done, rows) is not None
        or _tm_partial_rows(rows, res, tool_runs_done)
    ):
        return []
    levels = set(p7.get("levels_checked") or ()) | ({"family"} if values.get(p7["family_level_switch"]) else set())
    return [row for row in rows if row.feature_type == p7["feature_type"] and row.qualifiers.get("tc_level") in levels and _casts_transport_vote(row)]


def _p7_family_caps(row: Row, res: Resources, unchecked: frozenset[str]) -> list[str]:
    """Why a TC family row counts at most ``family_caps.max_level`` (T485, P7): ``putative`` (TCDB class 9, comparison row B17)
    and/or ``unchecked`` (its evidence id is in ``unchecked``: no TM source ran, row B16); empty for any other row, and for a
    subfamily row (the level that lifts both caps)."""
    caps = res.policy("P7")["family_caps"]
    if row.feature_type != res.policy("P7")["feature_type"] or row.qualifiers.get("tc_level") not in set(caps["levels"]):
        return []
    why = ["putative"] if str(row.qualifiers.get("tc_class")) in set(caps["putative_tc_classes"]) else []
    return [*why, *(["unchecked"] if row.evidence_id in unchecked else [])]


@dataclass(frozen=True)
class LocalizationCall:
    """What DeepLoc 2.1's localization rows of one protein say (T275, T481): the value (``localization``), its rows, the label
    of the highest probability and the labels sorted alphabetically, and how much of the protein DeepLoc's Fast model read."""

    value: str | None = None
    rows: list[Row] = field(default_factory=list)
    top: str | None = None
    label_set: str | None = None
    fraction_read: float | None = None
    partial: bool | None = None
    plastid_only: bool = False


def _label(row: Row) -> str:
    return row.feature_label or row.feature_id.split(":", 1)[-1]


def _localization(rows: Sequence[Row], res: Resources, values: Mapping[str, Any]) -> LocalizationCall:
    """DeepLoc 2.1's called localizations that apply to a fungal cell (its rows at the level ``localization.max_level`` or
    better; a Plastid call is hinted E5), joined by ``; `` in order of probability (``localization``), the label of the highest
    probability (``localization_top``) and the labels sorted alphabetically (``localization_set``: the same labels give the same
    string whatever their probabilities, comparison row C10). A call whose every label does not apply to a fungus is not "no
    call": ``localization`` then says ``none applicable (Plastid only)``, so an empty value means DeepLoc did not run (C09). The
    share of the protein the Fast model read (``residues_read / sequence_length``) and whether it is under
    ``localization_partial_min_fraction`` come from the same rows (C04)."""
    rule = res.policies["localization"]
    made = [
        row
        for row in rows
        if row.feature_type == rule["feature_type"]
        and row.tool == rule["tool"]
        and row.qualifiers.get(rule["call_qualifier"]) == rule["call_value"]
    ]
    if not made:
        return LocalizationCall()
    length, read = made[0].qualifiers.get(rule["length_qualifier"]), made[0].qualifiers.get(rule["residues_qualifier"])
    fraction = round(read / length, 3) if isinstance(length, int) and length > 0 and isinstance(read, int) else None
    partial = None if fraction is None else fraction < float(values[rule["partial_min_fraction"]])
    called = [row for row in made if _rank(row.level_hint) <= _rank(rule["max_level"])]
    if not called:
        inapplicable = [row for row in made if row.qualifiers.get(rule["not_applicable_qualifier"])]
        if not inapplicable:
            return LocalizationCall(fraction_read=fraction, partial=partial)
        labels = sorted({_label(row) for row in inapplicable})
        return LocalizationCall(
            value=rule["none_applicable"].format(labels=", ".join(labels)),
            rows=inapplicable,
            fraction_read=fraction,
            partial=partial,
            plastid_only=True,
        )
    ordered = sorted(called, key=lambda r: (-(r.score or 0.0), r.feature_label or r.feature_id))
    labels = [_label(row) for row in ordered]
    return LocalizationCall(
        value="; ".join(labels),
        rows=called,
        top=labels[0],
        label_set="; ".join(sorted(labels, key=lambda label: (label.casefold(), label))),
        fraction_read=fraction,
        partial=partial,
    )


@dataclass(frozen=True)
class SecretionCall:
    """The classical-secretion class of one protein (T481): ``klass`` (``None``: SignalP did not run), the reasons, the GPI proxy's
    reading, whether the proxy was usable for this protein with the sentence that says why, and the rows the class rests on."""

    klass: str | None = None
    reasons: list[str] = field(default_factory=list)
    gpi_proxy: str | None = None
    usability: tuple[bool, str] | None = None
    rows: list[Row] = field(default_factory=list)


def _secretion(
    rows: Sequence[Row], res: Resources, values: Mapping[str, Any], tool_runs_done: frozenset[tuple[str, str]]
) -> SecretionCall:
    """The classical-secretion class of a protein from its rows (``funsuite-heuristic:classical-secretion``, spec §14.10), a hint
    at E4 that never sets a role: SignalP Sec/SPI, no transmembrane helix starting after the signal peptide, no ER-retention
    ``[HKR]DEL`` and no GPI anchor. The GPI anchor is read by a proxy, SignalP's signal peptide with DeepLoc's membrane type
    "Lipid anchor", which decides only while its measured PPV reaches ``gpi_proxy_min_ppv`` under the DeepLoc model and release
    that wrote the rows; a proxy that fails is recorded on the gene and not used, and a protein that would be classical is then
    ``gpi_not_assessed``. A protein whose transmembrane topology was not assessed (DeepTMHMM2 gave it no full-length topology and
    no other TM source answered, or no TM source ran; the source is the protein's own, as for ``tm_count``, T501) and has no reason
    against is ``topology_not_assessed``. A protein with no SignalP signal peptide is
    ``deeploc_extracellular_only`` when DeepLoc called Extracellular (definition B, reported and never merged), else
    ``not_secreted``; with SignalP not run, the class is ``None``.

    **TargetP 2.0 as a second opinion (T681, decision 79).** When the user chose TargetP and it ran, it is read beside SignalP and never in its place:
    a protein with no SignalP signal peptide that TargetP calls ``SP`` is ``targetp_only`` (the reason ``targetp_disagrees_with_signalp``, the TargetP
    row as its evidence; no transmembrane, ER-retention or GPI check is made of a signal peptide SignalP did not find, so it is never ``classical``), and a protein
    with a SignalP signal peptide that TargetP does not call ``SP`` (``mTP`` or ``noTP``) keeps the class the SignalP rules give it and carries the same reason.
    TargetP not run (not chosen, or SignalP not run): nothing here changes, and every class and reason is what it was before the card."""
    policy = res.policies["secretion"]
    sp_cfg = policy["signal_peptide"]
    if (LOCALIZATION_ANNOTATOR, sp_cfg["tool"]) not in tool_runs_done:
        return SecretionCall()
    targetp = policy["targetp"]
    targetp_ran = (LOCALIZATION_ANNOTATOR, targetp["tool"]) in tool_runs_done
    targetp_signal_peptides = (
        [
            row
            for row in rows
            if row.feature_type == targetp["signal_peptide"]["feature_type"]
            and row.tool == targetp["tool"]
            and row.feature_id in set(targetp["signal_peptide"]["feature_ids"])
        ]
        if targetp_ran
        else []
    )
    disagreement = [targetp["disagreement_reason"]] if targetp_ran and not targetp_signal_peptides else []
    deeploc = policy["deeploc"]
    loc_rule = res.policies["localization"]
    deeploc_ran = (LOCALIZATION_ANNOTATOR, deeploc["tool"]) in tool_runs_done
    deeploc_rows = [row for row in rows if row.tool == deeploc["tool"] and row.feature_type == loc_rule["feature_type"]]
    extracellular = [
        row
        for row in deeploc_rows
        if row.qualifiers.get(loc_rule["call_qualifier"]) == loc_rule["call_value"]
        and _label(row) == deeploc["extracellular_label"]
        and _rank(row.level_hint) <= _rank(loc_rule["max_level"])
    ]
    signal_peptides = [
        row
        for row in rows
        if row.feature_type == sp_cfg["feature_type"] and row.tool == sp_cfg["tool"] and row.feature_id in set(sp_cfg["feature_ids"])
    ]
    if not signal_peptides:
        if targetp_signal_peptides:
            return SecretionCall(targetp["only_class"], [targetp["disagreement_reason"]], None, None, targetp_signal_peptides)
        return SecretionCall("deeploc_extracellular_only" if extracellular else "not_secreted", [], None, None, extracellular)
    signal_end = max(row.q_end or 0 for row in signal_peptides)
    evidence: list[Row] = list(signal_peptides)

    # T501: the same per-protein source as tm_count, so a protein DeepTMHMM2 gave no full-length topology is read from the next
    # source (Phobius) when it ran, and is not assessed when none did
    tm_source = _tm_source(res, tool_runs_done, rows)
    topology_checks = _tm_skipped_rows(rows, res, tool_runs_done) if tm_source is None else []
    helix_sources = [
        source
        for source in res.policies.get("tm_count_sources") or ()
        if source is tm_source or ((LOCALIZATION_ANNOTATOR, source["tool"]) in tool_runs_done and _not_assessed_rows(source, rows))
    ]  # a partial prediction still shows its helices (a helix after the signal peptide is a reason, whatever the rest says)
    wanted = {feature_id for source in helix_sources for feature_id in policy["tm_helix_feature_ids"][source["tool"]]}
    helices = [row for row in rows if row.feature_type == "tm_topology" and row.feature_id in wanted and (row.q_start or 0) > signal_end]
    er_cfg = policy["er_retention"]
    er_rows = [
        row
        for row in rows
        if row.feature_type == er_cfg["feature_type"] and row.qualifiers.get(er_cfg["qualifier"]) == er_cfg["value"]
    ]

    # The GPI proxy: read whenever DeepLoc ran on a protein with a signal peptide, used only while it is calibrated.
    lipid_id = f"{deeploc['tool']}:{deeploc['membrane_call']}:{'_'.join(deeploc['membrane_type'].split())}"
    lipid_rows = [row for row in deeploc_rows if row.feature_id == lipid_id and row.qualifiers.get(loc_rule["call_qualifier"]) == deeploc["membrane_call"]]
    reading: str | None = None
    usability: tuple[bool, str] | None = None
    if deeploc_ran and deeploc_rows:
        reading = "positive" if lipid_rows else "negative"
        first = deeploc_rows[0]
        usability = proxy_usability(
            res.gpi_calibration, float(values[policy["gpi_proxy_min_ppv"]]), first.qualifiers.get("model"), first.tool_version
        )
    elif deeploc_ran:
        usability = (False, "DeepLoc made no row for this protein")

    reasons: list[str] = []
    if helices:
        reasons.append("tm_helix_after_signal_peptide")
        evidence.extend(helices)
    if er_rows:
        reasons.append("er_retention_signal")
        evidence.extend(er_rows)
    if reading == "positive" and usability is not None and usability[0]:
        reasons.append("gpi_anchor_proxy")
        evidence.extend(lipid_rows)
    if reasons:
        return SecretionCall("sp_retained", [*reasons, *disagreement], reading, usability, evidence)

    unassessed: list[str] = []
    if topology_checks:
        unassessed.append("deeptmhmm2_no_full_length_topology")
        evidence.extend(topology_checks)
    elif tm_source is None:
        unassessed.append("no_tm_source_run")
    if reading is None:
        unassessed.append("deeploc_not_run")
    elif usability is not None and not usability[0]:
        unassessed.append("gpi_proxy_not_used")
        evidence.extend(lipid_rows)
    if not unassessed:
        return SecretionCall("classical", disagreement, reading, usability, evidence)
    topology = {"no_tm_source_run", "deeptmhmm2_no_full_length_topology"} & set(unassessed)
    return SecretionCall(
        "topology_not_assessed" if topology else "gpi_not_assessed", [*unassessed, *disagreement], reading, usability, evidence
    )


def _abc_order(rows: Sequence[Row], p7: Mapping[str, Any]) -> tuple[str | None, list[Row]]:
    """The protein's ABC domain order (``NBD-TMD`` or ``TMD-NBD``) from its first NBD and first TMD Pfam match, with those
    two rows (the evidence of a P7 order conflict); ``(None, [])`` without both."""

    def first(accessions: Iterable[str]) -> Row | None:
        wanted = set(accessions)
        found = [
            row
            for row in rows
            if row.feature_type == "domain" and row.qualifiers.get("member") == "Pfam" and row.feature_id in wanted and row.q_start
        ]
        return min(found, key=lambda row: (row.q_start, row.evidence_id)) if found else None

    nbd, tmd = first(p7["abc_nbd_pfam"]), first(p7["abc_tmd_pfam"])
    if nbd is None or tmd is None:
        return None, []
    return ("NBD-TMD" if nbd.q_start < tmd.q_start else "TMD-NBD"), [nbd, tmd]


def _subclass(rows: Sequence[Row], klass: ProteinClass | None, consensus: Mapping[str, CazyConsensus] | None = None) -> str | None:
    """The most specific feature id of the class's ``subclass_from`` type (the longest, then the first in order). A CAZy
    class (``subclass_from`` ``cazy_family``) also takes the families of the CAZy consensus that give it (T395): a class
    that CUPP and eggNOG-mapper gave has no dbCAN row to read its family from. A class with ``subclass_prefer`` (T779: the
    transcription factor, whose ``tf_dbd_family`` rows say ``homologous_superfamily_only``) chooses among the rows that carry the
    preferred qualifiers when there is one, and among all of them otherwise; the rule above breaks the tie within each kind. A class with
    ``subclass_prefixes`` (T791: the glycosyltransferase, whose subclass is the ``GT`` family dbCAN recorded; T810: the two CAZyme classes, whose
    subclass is their catalytic family) reads only the rows whose feature id starts with one of them, and the families of the consensus that do; when it
    has none the class's ``subclass_fallback_prefixes`` are read the same way (T810: the carbohydrate-binding module of a gene that has no catalytic family)."""
    if klass is None or not klass.subclass_from:
        return None
    of_type = [
        row
        for row in rows
        if row.feature_type == klass.subclass_from and all(row.qualifiers.get(key) in values for key, values in klass.subclass_qualifier)
    ]

    def choose(candidates: Sequence[Row], named: Iterable[str]) -> str | None:
        preferred = [row for row in candidates if all(row.qualifiers.get(key) in values for key, values in klass.subclass_prefer)]
        found = {row.feature_id for row in (preferred or candidates)} | set(named)
        ids = sorted(found, key=lambda value: (-len(value), value))
        return ids[0] if ids else None

    families = [family for family in consensus or () if klass.subclass_from == "cazy_family"]  # the families of the CAZy consensus (T395)
    if not klass.subclass_prefixes:
        return choose(of_type, [family for family in families if klass.any.cazy_consensus and family.startswith(klass.any.cazy_consensus)])
    for prefixes in (klass.subclass_prefixes, klass.subclass_fallback_prefixes):
        if prefixes and (found := choose([row for row in of_type if row.feature_id.startswith(prefixes)], [f for f in families if f.startswith(prefixes)])):
            return found
    return None


def _cazy_families(rows: Sequence[Row], consensus: Mapping[str, CazyConsensus] | None, dbcan_ran: bool) -> tuple[str, ...] | None:
    """``GeneAnnotation.cazy_families`` (T810): every CAZy family the gene carries, from dbCAN's ``cazy_family`` rows and the families of the CAZy consensus (P8), each once, the catalytic
    families first and the carbohydrate-binding modules after them (:func:`.cazy_families.ordered_families`). Whatever the gene's class: an auxiliary-activity family on an
    SM oxidoreductase is listed too (P8 keeps the class). ``None``: not assessed, dbCAN did not run on the run and no family reached the consensus; ``()``: assessed, none."""
    families = {row.feature_id for row in rows if row.feature_type == CAZY_FAMILY_FEATURE} | set(consensus or ())
    if not families and not dbcan_ran:
        return None
    return tuple(ordered_families(families))


# --------------------------------------------------------------------------- the step


@dataclass(frozen=True)
class GeneInput:
    """A gene of the scope as reconciliation needs it: its identity, its BGCs, its sequence key or why it has none."""

    locus_tag: str
    protein_id: str | None
    bgc_ids: tuple[str, ...]
    seq_key: str | None
    no_key_reason: str | None
    #: The input file's labels as the consolidation recorded them (``GeneFeature.gene_name`` / ``product``): identity, never
    #: evidence (decisions 34 and 38). Only :func:`.naming.decide_product` reads them (card T475); nothing else in
    #: reconciliation does.
    gene_name: str | None = None
    product: str | None = None
    #: The residues of the gene's translation (``None``: not known): rung N6 of the predicted names asks what share of the protein an
    #: InterPro entry covers (policy P18, card T476). A fact of the sequence, not of the input's annotation.
    protein_length: int | None = None
    #: The gene's strand as the consolidation recorded it: ``1``, ``-1`` or ``None`` / ``0`` for a strand that is not recorded. Read by
    #: P12's ``possible_split_tf`` (card T484) alone, which never takes an unrecorded strand for the same strand.
    strand: int | None = None
    #: Where the gene lies on the input: the record's id and the 1-based inclusive span (``None``: not recorded). P12's ``possible_split_tf`` reads the neighbour on the sequence for a gene of a
    #: Gene Prediction input (T823, D2: the adjacency is the sequence's, in a BGC or not).
    scaffold: str | None = None
    start: int | None = None
    end: int | None = None


@dataclass(frozen=True)
class BgcContext:
    """A BGC of the scope: its genes in their order and the captain proximity consolidation recorded."""

    bgc_id: str
    locus_tags: tuple[str, ...]
    nearest_captain: CaptainProximity | None = None


@dataclass
class ReconcileResult:
    genes: list[GeneAnnotation]
    bgcs: list[BgcAnnotationSummary]
    version: str
    summary: dict[str, Any]
    keys_summarised: int
    keys_with_evidence: int


def _edge(tag: str, bgc: BgcContext, anchored: set[str]) -> bool:
    """P4's edge: no gene with a core call or an E1-E3 biosynthetic role lies between ``tag`` and one end of the BGC."""
    order = list(bgc.locus_tags)
    index = order.index(tag)
    before = any(other in anchored for other in order[:index])
    after = any(other in anchored for other in order[index + 1 :])
    return not before or not after


@dataclass(frozen=True)
class _Placed:
    """The role a gene takes in its place (card T825): the call's own, or the one that where the gene lies decides. ``rule`` is ``"B"`` (P1's cluster membership: a gene the enzyme rule moves, inside a
    BGC, whose confirmed E1 Swiss-Prot Fungi reference states the membership experimentally, is ``tailoring``) or ``"C"`` (P20's ``outside_cluster``: ``tailoring`` on a gene that lies in no
    BGC is ``other_enzymatic``); ``None``: the call's role stands (a gene inside a BGC whose reference states the membership and denies a role of its own protein in the biosynthesis keeps the
    enzyme rule's role, and ``source`` says why the membership was not read). ``source`` is the words of the role's source and ``rows`` the reference that gave it."""

    role: str
    source: str | None = None
    rule: str | None = None
    rows: tuple[Row, ...] = ()


def _placed_role(call: ProteinCall, in_bgc: bool, res: Resources) -> _Placed:
    """What the gene's place does to the role ``call`` decided from its rows. A gene lies in a cluster when a BGC lists it, and a BGC exists only because a BGC Mining detector called it (T823)."""
    rule = res.enzyme_role
    if rule is None:
        return _Placed(call.role)
    enzyme = call.enzyme
    if enzyme is not None and enzyme.moves and enzyme.membership is not None and in_bgc and call.role == rule.role:
        hit = enzyme.membership
        return _Placed(
            rule.membership.role,
            f"the characterized reference {_row_name(hit.row)} ({rule.membership.database}), whose entry states experimentally that the protein is part of a biosynthetic gene cluster "
            f"(\"{hit.matched}\"), on an enzyme with no role-giving class (P1, P20)",
            "B",
            (hit.row,),
        )
    if enzyme is not None and enzyme.moves and enzyme.denied is not None and in_bgc and call.role == rule.role:
        # P1: the reference states the membership and, of its own protein, no role in the biosynthesis: rule B does not apply, the role stays the enzyme rule's and the summary says why
        denied = enzyme.denied
        return _Placed(
            call.role,
            f"{call.role_source}; the characterized reference {_row_name(denied.row)} states that the protein is part of a biosynthetic gene cluster "
            f"(\"{denied.matched}\") and also, of the protein itself, that it plays no role in the biosynthesis (\"{denied.denial}\"), so its cluster membership is not read (P1)",
            None,
            (denied.row,),
        )
    if call.role == rule.outside_from_role and not in_bgc:
        return _Placed(
            rule.outside_to_role,
            f"{call.role_source}, which gives {call.role} only inside a BGC; the gene lies in none, so its role is {ROLE_WORDS[rule.outside_to_role].lower()} (P20)",
            "C",
        )
    return _Placed(call.role)


def _edge_in(tag: str, clusters: Sequence[BgcContext], anchored: set[str], is_core: bool) -> bool:
    """P4's and P13's edge over ``clusters`` (the BGCs that list the gene): the gene lies in at least one, no miner calls it a core gene (``is_core``) and, in every one of them, it is an edge gene (:func:`_edge`)."""
    return bool(clusters) and not is_core and all(_edge(tag, bgc, anchored - {tag}) for bgc in clusters)


def _ko_words(rows: Sequence[Row], res: Resources) -> str:
    """P4's KEGG orthologs of a gene with the listed maps that hold each: ``K00002 (map00010, map00561, map00620)``."""
    kos = sorted({row.feature_id for row in rows})
    return "; ".join(f"{ko} ({', '.join(res.ko_maps[ko])})" if res.ko_maps.get(ko) else ko for ko in kos)


def _ko_supported(call: ProteinCall, row: Row) -> bool:
    """Whether a KofamScan row supports the KEGG ortholog row of the gene (card T493: what P4 requires before a role moves); a
    row reconciliation did not assess (one of an ignored annotator) is supported by nothing."""
    assessed = call.ko_assessments.get(row.evidence_id)
    return assessed is not None and assessed.supported


def _ko_reason(call: ProteinCall, row: Row) -> str:
    assessed = call.ko_assessments.get(row.evidence_id)
    return (assessed.reason if assessed is not None else None) or "reconciliation ignores this row's annotator"


def _summary_text(
    call: ProteinCall | None,
    gene: GeneInput,
    role: str,
    flags: Sequence[AnnotationFlag],
    conflicts: Sequence[AnnotationConflict],
    tools_run: Sequence[str],
    p4: str | None = None,
    role_source: str | None = None,
) -> str:
    """The template text of one gene (§6.1 rule 4): the decided values, in words, never generated. ``p4`` is what P4 did at a
    BGC edge (the role it gave, or the role it kept, card T392), said after the role's source. ``role_source`` is the source of a role that
    the gene's place decided (card T825: P1's cluster membership, P20's outside_cluster) in place of the call's own."""
    if call is None:
        if gene.seq_key is None:
            return f"{ROLE_WORDS['unknown']} (E5): no usable translation ({gene.no_key_reason}), so no annotator ran on it (§1.5)."
        return f"{ROLE_WORDS['unknown']} (E5): no annotator ran on this gene."
    if role == "unknown":
        return (
            f"{ROLE_WORDS['unknown']} (E5): no row of the {len(tools_run)} annotator(s) that ran informs a role or a level"
            + (f"; {len(flags)} flag(s): {', '.join(flag.flag for flag in flags)}" if flags else "")
            + "."
            + "".join(f" {note}" for note in call.notes)  # a note says what was set aside (card T493: a withheld KEGG ortholog)
        )
    words = [f"{ROLE_WORDS[role]} ({call.level})."]
    if call.klass is not None:
        named = call.subclass
        if call.klass.subclass_from == CAZY_FAMILY_FEATURE and call.klass.subclass_prefixes and call.cazy_families:
            # T810: a CAZyme class names the families of its own kind and the carbohydrate-binding modules, the catalytic family first ("Class: carbohydrate-active enzyme (GH55, CBM50)."); a
            # family of another kind is in cazy_families and, as a class, in "Other classes in its evidence"
            own = [f for f in call.cazy_families if f.startswith(call.klass.subclass_prefixes) or class_of_family(f) == CAZY_MODULE_CLASS]
            named = ", ".join(own) or call.subclass
        words.append(f"Class: {call.klass.label}" + (f" ({named})" if named else "") + ".")
    if role == "housekeeping_likely" and p4:
        words.append(p4)
    else:
        words.append(f"Role from {role_source or call.role_source}.")
        if p4:
            words.append(p4)
    if call.e1_reference is not None:
        ref = call.e1_reference
        words.append(
            f"Level E1 from the characterized reference {_row_name(ref)} ({ref.qualifiers.get('database')}, identity {ref.identity:.2f})."
        )
    words.append(f"{call.support_items} support item(s) in {call.informing_rows} informative row(s) from {len(tools_run)} annotator(s).")
    if call.integrity is not None:
        # T820: the sentence names the kind of integrity check the label is of ("Catalytic integrity competent.", "Domain integrity degraded."); a gene no check applies to has no kind
        words.append(f"{vocabulary().integrity_kinds.get(call.integrity_kind or '', 'Integrity')} {call.integrity}.")
    if call.reaction_class:
        words.append(f"Reaction class {call.reaction_class}.")
    if call.other_classes:
        words.append(f"Other classes in its evidence: {', '.join(call.other_classes)}.")
    words.extend(call.notes)
    if flags:
        words.append(f"Flags: {', '.join(flag.flag for flag in flags)}.")
    if conflicts:
        words.append(f"Conflicts: {', '.join(conflict.policy for conflict in conflicts)}.")
    return " ".join(words)


def _non_independent_donor(row: Row) -> bool:
    """A reference hit to a protein of the same strain or the same species as the genome (T437: the row's ``non_independent`` qualifier)."""
    return row.feature_type == "ref_hit" and row.qualifiers.get("non_independent") is True


def donor_independent_call(
    rows: Sequence[Row],
    call: ProteinCall,
    res: Resources,
    values: Mapping[str, Any],
    tools_done: frozenset[str],
    tool_runs_done: frozenset[tuple[str, str]],
    nomenclature: Nomenclature | None = None,
    ontology: GoOntology | None = None,
) -> ProteinCall | None:
    """What reconciliation decides from the protein's rows without the hits to same-strain and same-species donors (T437), for
    ``GeneAnnotation.level_independent``. ``call`` itself when the gene rests on no such hit; ``None`` (not assessed) when the reference
    search did not run, or when a hit that can inform a level (its hint is not E4) has a relation that was not assessed (the genome
    records no taxon, the reference's taxon does not resolve, or the row was written before T437): such a hit may be a same-species
    donor, so the gene is not called independent."""
    if REFERENCE_ANNOTATOR not in tools_done:
        return None
    refs = [row for row in rows if row.feature_type == "ref_hit"]
    if any(row.level_hint != "E4" and row.qualifiers.get("taxon_relation") not in taxrel.RELATIONS for row in refs):
        return None
    donors = {row.evidence_id for row in refs if _non_independent_donor(row)}
    if not donors:
        return call
    return call_protein([row for row in rows if row.evidence_id not in donors], res, values, tools_done, tool_runs_done, nomenclature, ontology=ontology)


def reconcile(
    genes: Sequence[GeneInput],
    bgcs: Sequence[BgcContext],
    gene_rows: Mapping[str, Sequence[AnnotationEvidence]],
    bgc_rows: Mapping[str, Sequence[AnnotationEvidence]],
    tool_runs: Sequence[AnnotationToolRun],
    *,
    bgc_searchers: Iterable[str] = (),
    res: Resources | None = None,
    nomenclature: Nomenclature | None = None,
    mibig_below_floor: Mapping[str, int] | None = None,
    funbgcs_below_floor: Mapping[str, int] | None = None,
    funbgcs_derived: bool = False,
    step_0: bool = False,
    host_context: str = DEFAULT_HOST_CONTEXT,
    ontology: GoOntology | None = None,
) -> ReconcileResult:
    """Every gene's and every BGC's summary (spec §2.2, §5, §6) from the rows of the annotators that are done.

    ``gene_rows`` are the gene rows by sequence key (one locus tag stands for every tag of the key), ``bgc_rows`` the BGC
    rows by ``bgc_id``; ``tool_runs`` the step's tool runs (an annotator is done when one of its runs is); ``bgc_searchers``
    the done annotators that search BGCs (their BGC rows). ``nomenclature`` is the pinned ENZYME release that names the ECs of
    the EC consensus (P17). ``mibig_below_floor`` (T523) is, by ``bgc_id``, how many MIBiG 5 entries ``reference_homology`` judged and left
    out below its floor on matched genes: the BGC's analogue counts them (``MibigAnalogue.judged_below_floor``); ``None``: not recorded. ``funbgcs_below_floor`` (T598) is the same
    count for the FunBGCs entries (``None``: none left out), and ``funbgcs_derived`` says ``reference_homology`` derived the FunBGCs rows in this run (the third source of the analogue ran).
    ``step_0`` (T634, board decision 74) says the run's input was Gene Prediction's output, a Starship sequence: the class label and the sentences then call a starfish YR call a ``captain`` and
    not a ``candidate captain`` (:meth:`Resources.for_input`; only words change, never a role, level or the reconciliation version).
    ``host_context`` (T677 D2, T686) is the run's declared host (``plant`` | ``animal`` | ``both`` | ``unknown``): the virulence axis (policy P19) copies it onto each gene's block as ``host_track``
    and reads it for the plant-only ``effector_candidate`` and for T688's release gate; it changes no role, class or level.
    ``ontology`` (card T825) is the pinned Gene Ontology: P20's GO sign (InterPro2GO catalytic-activity terms) and its kinase check read it and are **not assessed** without it
    (``metadata.reconciliation.enzyme_role`` says so).
    Raises nothing for a gene: a gene with no row is E5/unknown."""
    res = (res or load_resources()).for_input(step_0)
    if ontology is not None and res.enzyme_role is not None:
        problems = enz.ontology_problems(res.enzyme_role, ontology)
        if problems:
            raise ReconciliationResourceError(f"{POLICIES_FILE}: P20 names GO terms the pinned Gene Ontology does not hold: {'; '.join(problems)}")
    values = thresholds()
    version = reconciliation_version(res, values)
    vocab = vocabulary()
    reconciliation = vocab.reconciliation_annotators
    done_runs = [run for run in tool_runs if run.status == "done" and run.annotator not in reconciliation]
    tools_done = frozenset(run.annotator for run in done_runs)
    tool_runs_done = frozenset((run.annotator, run.tool) for run in done_runs)
    tools_run = sorted(tools_done)

    # T605: the pairs of S1 and S2 curated matches (syntenic orthologs) by locus tag, and by sequence key for the role vote of a protein (a key shared by several loci takes the pairs of all).
    syntenic_by_locus: dict[str, list[Any]] = {}
    if CURATED_MATCH_ANNOTATOR in tools_done:
        pair_floor = float(values["syntenic_min_pair_identity"])
        for bgc in bgcs:
            bgc_level_rows = [row for annotator, annotator_rows in bgc_rows.items() if annotator in tools_done for row in annotator_rows if row.bgc_id == bgc.bgc_id]
            for pair in syntenic_genes(bgc_level_rows, bgc.bgc_id, min_identity=pair_floor):
                syntenic_by_locus.setdefault(pair.locus_tag, []).append(pair)
    syntenic_by_key: dict[str, list[Any]] = {}
    for gene in genes:
        if gene.seq_key is not None:
            for pair in syntenic_by_locus.get(gene.locus_tag, ()):
                syntenic_by_key.setdefault(gene.seq_key, []).append(pair)

    calls: dict[str, ProteinCall] = {}
    independent_calls: dict[str, ProteinCall | None] = {}
    for key in sorted({gene.seq_key for gene in genes if gene.seq_key is not None}):
        rows = [Row.of(evidence) for evidence in gene_rows.get(key, ()) if evidence.annotator in tools_done]
        calls[key] = call_protein(rows, res, values, tools_done, tool_runs_done, nomenclature, syntenic_by_key.get(key, ()), ontology)
        independent_calls[key] = donor_independent_call(rows, calls[key], res, values, tools_done, tool_runs_done, nomenclature, ontology)  # T437

    by_tag = {gene.locus_tag: gene for gene in genes}
    bgc_of = {bgc.bgc_id: bgc for bgc in bgcs}
    # P12's possible_split_tf reads the neighbour on the sequence for a gene of a Gene Prediction input, in a BGC or not (T823, D2); a genome's scope holds the genes of the BGCs alone, so it reads the BGC's list
    near_on_sequence = sequence_neighbours(genes) if step_0 else None

    def call_of(tag: str) -> ProteinCall | None:
        gene = by_tag.get(tag)
        if gene is None or gene.seq_key is None or not tools_done:
            return None
        return calls[gene.seq_key]

    def independent_level_of(tag: str) -> str | None:
        """The gene's level without the same-strain and same-species donors (T437), or ``None``: not assessed."""
        gene = by_tag.get(tag)
        found = independent_calls.get(gene.seq_key) if gene is not None and gene.seq_key is not None and tools_done else None
        return found.level if found is not None else None

    # P4, P9, P13: the BGC-level policies, on the roles decided above.
    p4 = res.policy("P4")
    # A gene anchors its BGC by what its own rows say (a core call, or an E1-E3 biosynthetic role the call decides): the role its place gives it afterwards (T825: P1's cluster membership, P20's
    # outside_cluster) is not read here, so the edge of P4 and P13 is what it was for every gene the place does not concern.
    anchored = {
        tag
        for tag in by_tag
        if (call := call_of(tag)) is not None and (call.core_rows or call.biosynthetic)
    }
    tally = enz.Tally()
    role_moves: list[tuple[str, str]] = []  # (the role before, the role after) of every gene P6's candidate_role or P19's role_move moved (T826)
    tf_yielded = 0
    kos = res.kos
    axis_rule = res.virulence  # P19 (T686): the virulence axis, a property beside the role that this function never lets touch role, class, reaction class, EC or level
    axis_decisions: dict[str, vax.AxisDecision] = {}
    # P6 (T694): the resistance track's rows are recorded beside the role in the gene's and the BGC's blocks; nothing below lets them touch a role, class, reaction class, EC or level
    resistance_rule = res.resistance
    resistance_state = rb.run_state(resistance_rule, tool_runs) if resistance_rule is not None else None
    resistance_facts: dict[str, rb.GeneFacts] = {}
    #: T831: the gene's host-localization block by locus tag, for the BGC roll-up below. ``None`` for a gene the annotator wrote no row for.
    host_localization_blocks: dict[str, HostLocalizationAnnotation | None] = {}

    def axis_cap(row: Any, level: str) -> str:
        return _apply_caps(level, row, res)[0]

    gene_summaries: list[GeneAnnotation] = []
    role_of: dict[str, str] = {}
    level_of: dict[str, str] = {}
    level_independent_of: dict[str, str | None] = {}
    integrity_of: dict[str, str | None] = {}
    class_of: dict[str, str | None] = {}
    decisions: dict[str, naming.ProductDecision] = {}
    signature_audits: dict[str, pn.SignatureOutcome] = {}
    for gene in sorted(genes, key=lambda g: g.locus_tag):
        call = call_of(gene.locus_tag)
        # T475: the product (the input's verbatim when informative, else FunSuite's predicted name, else "hypothetical protein").
        # It reads the input labels and the name P18 predicts (T476); it feeds no role, class, level, flag or conflict.
        decision = naming.decide_product(
            locus_tag=gene.locus_tag,
            protein_id=gene.protein_id,
            input_product=gene.product,
            input_gene_name=gene.gene_name,
            table=res.uninformative,
            predicted=naming.predict_product(call, gene, res, values, syntenic_by_locus.get(gene.locus_tag, ())),
            characterization=pn.characterization_of(call, res, values, syntenic_by_locus.get(gene.locus_tag, ())),  # T782: the gene symbol and the references of a characterized gene, beside the product
        )
        decisions[gene.locus_tag] = decision
        if decision.product_source == naming.PRODUCT_SOURCE_NONE:  # T778: a gene that ends 'hypothetical protein' says whether it carries a protein signature that could have named it
            audit = pn.signature_audit(call, gene, res, values)
            if audit is not None:
                signature_audits[gene.locus_tag] = audit
        if call is None:
            reason = gene.no_key_reason if gene.seq_key is None else None
            flags = [AnnotationFlag(flag="no_usable_translation", reason=reason)] if gene.seq_key is None else []
            summary = GeneAnnotation(
                locus_tag=gene.locus_tag,
                protein_id=gene.protein_id,
                bgc_ids=sorted(gene.bgc_ids),
                role="unknown",
                level="E5",
                flags=flags,
                tools_run=[] if gene.seq_key is None else tools_run,
                summary=_summary_text(None, gene, "unknown", flags, [], []),
                method=ANNOTATION_RECONCILE_METHOD,
                integrity=None,
                **decision.fields(),
            )
            gene_summaries.append(summary)
            role_of[gene.locus_tag], level_of[gene.locus_tag] = "unknown", "E5"
            level_independent_of[gene.locus_tag] = None
            integrity_of[gene.locus_tag], class_of[gene.locus_tag] = None, None
            continue
        flags = dict(call.flags)
        gene_bgcs = [bgc_of[b] for b in gene.bgc_ids if b in bgc_of]
        placed = _placed_role(call, bool(gene_bgcs), res)  # T825: where the gene lies decides P20's outside_cluster and P1's cluster_membership
        role = placed.role
        role_words = placed.source  # the words of a role the gene's place, P4's collision or a move decided in place of the call's own (``None``: the call's role_source)
        extra_conflicts: list[AnnotationConflict] = []  # the conflicts of this GENE (the call's are its protein's, shared by every gene with the same sequence)
        if placed.rule == "C":
            tally.tailoring_outside_cluster += 1
        if call.tf_yielded:
            tf_yielded += 1
        # P12 (T484, row B23): a call that rests on a fungal-specific TF domain alone, beside a Zn2Cys6 gene on the same strand
        p12_review = res.policy("P12")["review"]
        if p12_review["without_dbd_flag"] in flags:
            split = _split_tf_flag(
                gene,
                near_on_sequence.get(gene.locus_tag) if near_on_sequence is not None and gene.locus_tag in near_on_sequence else _bgc_neighbours(gene, gene_bgcs),
                by_tag,
                gene_rows,
                tools_done,
                [Row.of(evidence) for evidence in gene_rows.get(gene.seq_key or "", ()) if evidence.annotator in tools_done],
                res,
            )
            if split is not None:
                flags[split.flag] = split
        # P4's and P13's edge, in every BGC that lists the gene (a BGC exists only because a BGC Mining detector called it, T823); a gene a miner calls a core gene anchors its BGC and is no edge gene
        is_edge = _edge_in(gene.locus_tag, gene_bgcs, anchored, bool(call.core_rows))
        rows = [Row.of(evidence) for evidence in gene_rows.get(gene.seq_key or "", ()) if evidence.annotator in tools_done]
        # P4: a listed KEGG ortholog on a gene no miner calls a core gene is flagged with its orthologs and their maps; at a
        # BGC edge the gene becomes housekeeping_likely unless the candidate captain's role (P5) or a role its own class
        # gives at E3 or stronger holds (decision 44, card T392): then P4 keeps the role and only flags.
        ko_rows = [row for row in rows if row.feature_type == p4["feature_type"] and row.feature_id in kos and not call.core_rows]
        p4_words = None
        if ko_rows:
            orthologs = _ko_words(ko_rows, res)
            # T493 (decisions 58 and 59, row A09): a KO that no KofamScan row supports does not move a role (require_ko_support).
            unsupported = [row for row in ko_rows if p4["require_ko_support"] and not _ko_supported(call, row)]
            unsupported_ids = {row.evidence_id for row in unsupported}
            corroborated = [row for row in ko_rows if row.evidence_id not in unsupported_ids]
            reason = f"a primary-metabolism KEGG ortholog (P4): {orthologs}"
            if unsupported:
                reason += "; uncorroborated eggNOG KO: " + "; ".join(f"{row.feature_id} ({_ko_reason(call, row)})" for row in unsupported)
            flags["housekeeping_candidate"] = _flag("housekeeping_candidate", ko_rows, reason)
            if role == res.policy("P5")["role"]:
                # T621 (D-O5): a captain-family gene with a primary-metabolism KO is a recorded contradiction, never a housekeeping call on its own
                captain_evidence = [row for row in rows if row.feature_type in res.policy("P5")["feature_types"]]
                call.conflicts.append(
                    _conflict(
                        "P5",
                        [*captain_evidence, *ko_rows],
                        f"the Starship captain-family call gives starship_machinery; the primary-metabolism KEGG ortholog {orthologs} points the other way: both are kept, "
                        "the role stays the captain's (P5)",
                    )
                )
            if is_edge and call.core_prevailed and role == res.policy("P10")["role"] and not (call.core_ml_alone and res.policy("P10")["ml_vote_yields"]):
                # a BGC Mining core vote prevails over P4 too (a core call of a miner never reaches here: its KO rows are not read), unless it is an ML
                # vote alone and P10's ml_vote_yields is on: P4 then reads the gene as any other edge gene
                p4_words = f"P4 keeps the role: a BGC Mining core vote gives {role} (P10), at a BGC edge with the primary-metabolism KEGG ortholog {orthologs}."
            elif is_edge and role == res.policy("P5")["role"]:
                p4_words = f"P4 keeps the {res.captain_words.possessive} role (P5) at a BGC edge with the primary-metabolism KEGG ortholog {orthologs}."
            elif is_edge and call.class_vote is not None and p4["class_role_kept"]:
                vote = call.class_vote
                p4_words = (
                    f"P4 keeps the role: {vote.what} gives {vote.role} at {vote.level}, at a BGC edge with the "
                    f"primary-metabolism KEGG ortholog {orthologs}."
                )
            elif is_edge and placed.rule == "B" and res.enzyme_role is not None and corroborated and res.enzyme_role.membership.p4_collision_role not in (placed.role, "housekeeping_likely"):
                # T826 (the user's decision of 2026-11-20): rule B would give the cluster-membership role to a gene that P4's own conditions would make housekeeping_likely (an edge gene with a corroborated
                # primary-metabolism KEGG ortholog). Neither claim is right for a catabolic primary-metabolism enzyme, so the gene takes the role the enzyme evidence gives (``p4_collision.role``) and a P1
                # conflict records both claims. A gene that merely carries the flag while P4 does not move its role (below) keeps rule B's role.
                member = res.enzyme_role.membership
                role = member.p4_collision_role
                role_words = None  # the role's source is the enzyme evidence the call states
                extra_conflicts.append(
                    _conflict(
                        "P1",
                        [*placed.rows, *corroborated],
                        f"{placed.source} gives {placed.role} (P1 cluster_membership); the primary-metabolism KEGG ortholog {_ko_words(corroborated, res)} gives housekeeping_likely at a BGC edge (P4); "
                        f"the gene is a catabolic enzyme of primary metabolism, so neither role is given and the enzyme evidence gives {role}",
                    )
                )
                tally.p4_collisions += 1
                p4_words = (
                    f"P4 does not take the role: the reference {_row_name(placed.rows[0])} states the protein is part of a biosynthetic gene cluster, and the primary-metabolism KEGG ortholog {orthologs} "
                    f"at the cluster edge says it is a primary-metabolism enzyme; both claims are recorded as a P1 conflict and the enzyme evidence gives {role}."
                )
            elif is_edge and placed.rule == "B" and res.enzyme_role is not None and res.enzyme_role.membership.p4_collision_role != "housekeeping_likely" and (
                not corroborated or res.enzyme_role.membership.p4_collision_role == placed.role
            ):
                # T825: a reference that states, experimentally, that the protein is part of a biosynthetic gene cluster holds its role like a class's does where P4 would not move it anyway (an uncorroborated
                # eggNOG KO), or in every case when the data says so (``p4_collision.role`` is the role itself)
                p4_words = (
                    f"P4 keeps the role: {placed.source} gives {placed.role} at {call.level} (P1), at a BGC edge with the "
                    f"primary-metabolism KEGG ortholog {orthologs}."
                )
            elif is_edge and not corroborated:
                p4_words = (
                    f"P4 keeps the role at a BGC edge with the primary-metabolism KEGG ortholog {orthologs}: it is an "
                    "uncorroborated eggNOG KO, which no KofamScan row supports."
                )
            elif is_edge:
                role = "housekeeping_likely"
                p4_words = f"Role from P4: a primary-metabolism KEGG ortholog at a BGC edge, {_ko_words(corroborated, res)}."
        # The virulence axis (P19) and the resistance track (P6) are computed here, after the role the class, the votes, P20 and P4 decided, because two of their results give a role (T826, the user's decisions of
        # 2026-11-20): a self-resistance candidate whose documented-target panel matched takes resistance_immunity over every role but three (P6 candidate_role: it NARROWS the guarantee that no row of the track gives the
        # role), then a gene whose virulence association is supported takes virulence over the roles of P19's role_move (it REVERSES the rule that the axis changes no role). Resistance comes first, so a gene that is
        # both is resistance_immunity, a role virulence never replaces. Nothing else the two read changes any field of the gene.
        axis = (
            vax.assess_gene(
                axis_rule,
                call.rows,
                locus_tag=gene.locus_tag,
                host=host_context,
                secretion_class=call.secretion_class,
                tools_done=tools_done,
                cap=axis_cap,
            )
            if axis_rule is not None
            else None
        )
        if axis is not None:
            axis_decisions[gene.locus_tag] = axis
        resistance_block = None
        if resistance_rule is not None:
            facts = rb.gene_facts(resistance_rule, call.rows, gene.locus_tag)
            resistance_facts[gene.locus_tag] = facts
            resistance_block = rb.gene_block(resistance_rule, facts, locus_tag=gene.locus_tag, in_bgc=bool(gene.bgc_ids), state=resistance_state)
        # T831: where LOCALIZER predicts the protein would go inside a plant cell, copied from its rows. A property beside the role: nothing of the gene
        # but this block depends on it, and no policy reads it.
        host_block = hlb.gene_block(call.rows)
        host_localization_blocks[gene.locus_tag] = host_block
        moved_to = rb.resistance_role(resistance_rule, role, resistance_block) if resistance_rule is not None else None
        if moved_to is not None:
            family = resistance_block.target_family if resistance_block is not None else None  # type: ignore[union-attr]
            role_words = (
                f"the self-resistance candidate rows ({resistance_block.busco_model}: a duplicated conserved gene of the cluster) whose protein belongs to the documented target family {family} (P6)"  # type: ignore[union-attr]
            )
            role_moves.append((role, moved_to))
            role = moved_to
        moved_to = vax.moved_role(axis_rule, role, axis.block if axis is not None else None) if axis_rule is not None else None
        if moved_to is not None:
            assert axis is not None
            role_words = f"the virulence axis: association {axis.block.association} at {axis.block.association_level}, {axis.block.summary.split(': ', 1)[-1].rstrip('.')} (P19)"
            role_moves.append((role, moved_to))
            role = moved_to
        if p4_words and p4_words.startswith("Role from P4") and role != "housekeeping_likely":
            p4_words = f"P4 flags the primary-metabolism KEGG ortholog at a BGC edge; the role is {role}, which P4 does not take."  # a role the resistance or virulence rules gave stands over P4's
        if is_edge:
            # P13: an edge gene P4 flags (whether P4 gave its role or kept one, card T392) that CoreFinder also calls other (T829: both; either before it)
            p13 = res.policy("P13")
            weak = [row for row in rows if row.feature_type == res.policy("P10")["corefinder_feature_type"] and row.feature_id == p13["corefinder_label"]]
            coevolution = [row for row in rows if row.feature_type == p13["coevolution_feature_type"]]
            both = p13["require_both_signals"]  # T829: both signals, or either (the rule before it)
            if ((ko_rows and weak) if both else (ko_rows or weak)) and not coevolution:
                flags["membership_support_weak"] = _flag(
                    "membership_support_weak",
                    [*weak, *ko_rows],
                    (
                        "an edge gene with a primary-metabolism KEGG ortholog (P4) that CoreFinder also calls other, with no "
                        "co-evolution support (P13)"
                        if both
                        else "an edge gene with a primary-metabolism KEGG ortholog (P4) or that CoreFinder calls other, with no "
                        "co-evolution support (P13)"
                    ),
                )
        p9 = res.policy("P9")
        if call.klass is not None and any(m.klass.id == p9["hydrolase_class"] for m in call.class_matches):
            degraded = [pfam for pfam in p9["hydrolase_integrity_pfams"] if call.integrity_by_pfam.get(pfam) == "degraded"]
            partners = [
                (other, match)
                for bgc in gene_bgcs
                for other in bgc.locus_tags
                if other != gene.locus_tag and (other_call := call_of(other)) is not None
                for match in other_call.class_matches
                if match.klass.id == p9["partner_class"]
            ]
            if degraded and partners:
                hydrolase_rows = [row for row in rows if row.feature_type == "integrity_status" and row.feature_id.split(":", 1)[0] in degraded]
                flags["dirigent_like_candidate"] = _flag(
                    "dirigent_like_candidate",
                    [*hydrolase_rows, *partners[0][1].rows],
                    f"a degraded alpha/beta-hydrolase in a BGC with the multicopper oxidase {partners[0][0]} (P9)",
                )
        # P10 core_or_tailoring: a gene of a scaffold class whose enzyme is the scaffold enzyme of some clusters and a tailoring enzyme of others (a DMATS-type prenyltransferase) keeps the role and is
        # flagged when a BGC that lists it also lists a scaffold gene of another scaffold class, unless a characterized reference gives the gene the role it has. It reads the role the gene ends with and
        # the partner's own call (as P9 does), and changes nothing but the flag.
        ambiguous = res.policy("P10")["core_or_tailoring"]
        scaffold_role = res.policy("P10")["role"]
        if call.klass is not None and call.klass.id in ambiguous["classes"] and role == scaffold_role and not call.role_referenced:
            scaffold_partners: dict[str, ProteinCall] = {}
            for bgc in gene_bgcs:
                for other in bgc.locus_tags:
                    other_call = call_of(other) if other != gene.locus_tag else None
                    if (
                        other_call is not None
                        and other_call.role == scaffold_role
                        and other_call.klass is not None
                        and other_call.klass.role == scaffold_role
                        and other_call.klass.id != call.klass.id
                    ):
                        scaffold_partners.setdefault(other, other_call)
            if scaffold_partners:
                own_rows = [row for match in call.class_matches if match.klass.id == call.klass.id for row in match.rows]
                partner_rows = [row for other_call in scaffold_partners.values() for match in other_call.class_matches if match.klass.id == other_call.klass.id for row in match.rows]  # type: ignore[union-attr]
                named = ", ".join(f"{other} ({other_call.klass.label})" for other, other_call in sorted(scaffold_partners.items()))  # type: ignore[union-attr]
                flags[ambiguous["flag"]] = _flag(
                    ambiguous["flag"],
                    [*own_rows, *call.core_rows, *partner_rows],
                    f"a {call.klass.label} is the scaffold enzyme of some clusters and a tailoring enzyme of others: its BGC also holds the scaffold gene {named}, "
                    "and no characterized reference gives this gene its role (P10)",
                )
        # P2 (T785, option A): a dark gene (its FINAL role is unknown or unknown_conserved) whose structural neighbour is a listed transposon unit or target name carries a review flag. It is set here, after the
        # role and the product name are decided, and changes neither: no role, class, level, reaction class, EC or name reads it (the user, 2026-11-12: names are important even for transposon proteins).
        te_like = res.policy("P2")["te_like"]
        if role in te_like["roles"]:
            hit_rows = [row for row in rows if row.feature_type == te_like["feature_type"]]
            te_call = ste.assess_gene(res.structure_te, [row.qualifiers for row in hit_rows]) if hit_rows else None
            if te_call:
                flags[ste.FLAG] = _flag(ste.FLAG, [hit_rows[index] for index, _ in te_call.rows], ste.reason(te_call, [row.feature_id for row in hit_rows], res.structure_te))
        if call.enzyme is not None:
            tally.add(call.enzyme, role)  # T825: P20's record counts the role the gene ended with, after its place and P4
        flag_list = [flags[name] for name in res.policies["flags"] if name in flags]
        evidence_ids = set(call.evidence_ids)
        evidence_ids.update(row.evidence_id for row in placed.rows)  # T825: the reference that places the gene in a cluster
        for flag in flag_list:
            evidence_ids.update(flag.evidence_ids)
        summary = GeneAnnotation(
            locus_tag=gene.locus_tag,
            protein_id=gene.protein_id,
            bgc_ids=sorted(gene.bgc_ids),
            role=role,
            protein_class=call.klass.id if call.klass else None,
            subclass=call.subclass if call.klass else None,
            cazy_families=list(call.cazy_families) if call.cazy_families is not None else None,
            reaction_class=call.reaction_class,
            function_withheld=call.function_withheld,
            integrity_checked=call.integrity_checked,
            ec=call.ec,
            ec_votes=call.ec_votes,
            ec_rule_version=res.ec_rule.rule_version if res.ec_rule is not None else None,
            level=call.level,
            level_independent=independent_level_of(gene.locus_tag),
            integrity=call.integrity,
            integrity_kind=call.integrity_kind,
            integrity_source=call.integrity_source,
            localization=call.localization if LOCALIZATION_ANNOTATOR in tools_done else None,
            tm_count=call.tm_count if LOCALIZATION_ANNOTATOR in tools_done else None,
            localization_top=call.localization_top,
            localization_set=call.localization_set,
            localization_fraction_read=call.localization_fraction_read,
            localization_partial_sequence=call.localization_partial,
            gpi_proxy=call.gpi_proxy,
            secretion_class=call.secretion_class,
            secretion_reasons=call.secretion_reasons,
            flags=flag_list,
            conflicts=sorted([*call.conflicts, *extra_conflicts], key=lambda c: (int(c.policy[1:]), c.evidence_ids, c.note)),
            evidence_ids=sorted(evidence_ids),
            tools_run=tools_run,
            virulence=axis.block if axis is not None else None,
            self_resistance=resistance_block,  # T694 (P6): a property beside the role; the summary text below is the function's, unchanged
            host_localization=host_block,  # T831: where the protein would go inside a plant cell; a property beside the role, read by no policy
            # T686: the conjunction of T685 (a cargo row and a virulence claim) is the one sentence the axis adds to the gene's summary; every other gene's summary is what it was
            summary=_summary_text(call, gene, role, flag_list, [*call.conflicts, *extra_conflicts], tools_run, p4_words, role_words)
            + (f" {axis.starship_sentence}" if axis is not None and axis.starship_sentence else ""),
            method=ANNOTATION_RECONCILE_METHOD,
            **decision.fields(),
        )
        gene_summaries.append(summary)
        role_of[gene.locus_tag], level_of[gene.locus_tag] = role, call.level
        level_independent_of[gene.locus_tag] = independent_level_of(gene.locus_tag)
        integrity_of[gene.locus_tag] = call.integrity
        class_of[gene.locus_tag] = call.klass.id if call.klass else None

    # Per BGC (§2.2).
    searchers = sorted(set(bgc_searchers) & tools_done)
    bgc_summaries: list[BgcAnnotationSummary] = []
    for bgc in sorted(bgcs, key=lambda b: b.bgc_id):
        tags = list(dict.fromkeys(bgc.locus_tags))
        roles = [role_of[tag] for tag in tags]
        levels = [level_of[tag] for tag in tags]
        independent_levels = [level_independent_of[tag] for tag in tags]
        tailoring: dict[str, int] = {}
        for tag in tags:
            if role_of[tag] == "tailoring" and class_of[tag]:
                tailoring[class_of[tag]] = tailoring.get(class_of[tag], 0) + 1  # type: ignore[index]
        tf_families: set[str] = set()
        tc_families: set[str] = set()
        for tag in tags:
            gene = by_tag[tag]
            for evidence in gene_rows.get(gene.seq_key or "", ()):
                if evidence.annotator not in tools_done:
                    continue
                if role_of[tag] == "regulation" and evidence.feature_type == "tf_dbd_family" and evidence.level_hint == "E3":
                    tf_families.add(evidence.feature_id)
                if (
                    role_of[tag] == "transport"
                    and evidence.feature_type == "transporter_tc"
                    and evidence.qualifiers.get("tc_family")
                    and res.tc_calls.verdict(evidence.qualifiers).vote  # T539: a TC family that is no transport call is not the BGC's transport family
                ):
                    tc_families.add(str(evidence.qualifiers["tc_family"]))
        assessed = [integrity_of[tag] for tag in tags if integrity_of[tag] in ("competent", "degraded", "truncated_model")]
        context = {
            row.evidence_id: row
            for annotator, rows in sorted(bgc_rows.items())
            if annotator in tools_done
            for row in rows
            if row.bgc_id == bgc.bgc_id
        }
        ran = set(searchers)
        for tag in tags:
            gene = by_tag[tag]
            if gene.seq_key is not None:
                ran.update(tools_run)
        analogue = choose_mibig_analogue(
            context.values(),
            {
                "knownclusterblast": "context_ingest" in searchers,
                "reference_homology": "reference_homology" in searchers,
                "funbgcs_entry": funbgcs_derived and "reference_homology" in searchers,  # T598: made by reference_homology from its own rows and the curated table
            },
            None
            if mibig_below_floor is None
            else {
                "knownclusterblast": 0,
                "reference_homology": mibig_below_floor.get(bgc.bgc_id, 0) if "reference_homology" in searchers else 0,
                "funbgcs_entry": (funbgcs_below_floor or {}).get(bgc.bgc_id, 0) if funbgcs_derived and "reference_homology" in searchers else 0,
            },
        )
        # T600 (decision 52): was the curated match looked up for this BGC, and what is it. The curated_match annotator's tool run says whether it finished; the inputs that ran are the
        # analogue's own sources (the MIBiG and FunBGCs entry rows of reference_homology, the mibig_hit rows of context_ingest).
        curated_run = next((run for run in tool_runs if run.annotator == CURATED_MATCH_ANNOTATOR), None)
        below = (mibig_below_floor or {}).get(bgc.bgc_id, 0) + ((funbgcs_below_floor or {}).get(bgc.bgc_id, 0) if funbgcs_derived else 0)
        curated_lookup, curated_match = reconcile_curated_match(
            context.values(),
            run=None if curated_run is None else (curated_run.status, curated_run.reason),
            inputs={
                "mibig": "reference_homology" in searchers,
                "funbgcs": funbgcs_derived and "reference_homology" in searchers,
                "knownclusterblast": "context_ingest" in searchers,
            },
            entries_judged=analogue.judged.get("reference_homology", 0) + analogue.judged.get("funbgcs_entry", 0),
            below_floor=below if "reference_homology" in searchers else 0,
            hits_judged=any(analogue.judged.values()),
        )
        bgc_summaries.append(
            BgcAnnotationSummary(
                bgc_id=bgc.bgc_id,
                locus_tags=tags,
                role_counts={role: roles.count(role) for role in vocab.roles},
                level_counts={level: levels.count(level) for level in vocab.levels},
                level_counts_independent=(
                    {level: independent_levels.count(level) for level in vocab.levels}
                    if tags and None not in independent_levels
                    else None
                ),
                tailoring_profile=dict(sorted(tailoring.items())),
                tf_families=sorted(tf_families),
                tc_families=sorted(tc_families),
                integrity_fraction=(assessed.count("competent") / len(assessed)) if assessed else None,
                unknown_fraction=((roles.count("unknown") + roles.count("unknown_conserved")) / len(tags)) if tags else None,
                context_rows=dict(sorted(context.items())),
                nearest_captain=bgc.nearest_captain,
                tools_run=sorted(ran),
                # T480: the BGC's MIBiG analogue across the curated sources, from the BGC rows of the annotators that finished
                mibig_analogue=analogue,
                curated_match_lookup=curated_lookup,
                curated_match=curated_match,
                starship_cargo=vax.bgc_cargo(context.values()),  # T686: T685's position of the BGC in its Starship element, copied; it changes no class, tier, detector or role
                # T694 (P6): the BGC's resistance-candidate block, copied from the rows of the resistance track; it changes no class, tier, detector, role or level
                resistance_candidates=rb.bgc_block(resistance_rule, bgc.bgc_id, tags, resistance_facts, resistance_state) if resistance_rule is not None else None,
                # T831: what LOCALIZER found among the BGC's secreted proteins, inside a plant cell; copied from the gene blocks, it changes no class, tier, detector, role or level
                host_localization=hlb.bgc_block([(tag, host_localization_blocks.get(tag)) for tag in tags]),
                method=ANNOTATION_RECONCILE_METHOD,
            )
        )

    summary = _run_summary(
        gene_summaries, res, values, version, [(gene, call_of(gene.locus_tag)) for gene in genes], tools_done, decisions, tool_runs_done, signature_audits
    )
    summary["enzyme_role"] = _enzyme_summary(res, ontology, tools_done, tally, tf_yielded, role_moves)
    if axis_rule is not None:
        summary["virulence"] = vax.run_summary(axis_rule, gene_summaries, bgc_summaries, axis_decisions, tool_runs, host_context)
    if resistance_rule is not None:
        summary["resistance"] = rb.run_summary(
            resistance_rule,
            resistance_state,
            tool_runs,
            gene_summaries,
            bgc_summaries,
            (res.policies.get("never_informs_level") or {}).get("feature_types") or (),
            res.policies.get("caps") or (),
        )
    keys = {gene.seq_key for gene in genes if gene.seq_key is not None}
    with_evidence = {by_tag[s.locus_tag].seq_key for s in gene_summaries if s.evidence_ids}
    return ReconcileResult(gene_summaries, bgc_summaries, version, summary, len(keys), len(with_evidence - {None}))


def _enzyme_summary(
    res: Resources,
    ontology: GoOntology | None,
    tools_done: frozenset[str],
    tally: enz.Tally,
    tf_yielded: int,
    role_moves: Sequence[tuple[str, str]],
) -> dict[str, Any]:
    """``metadata.reconciliation.enzyme_role`` (cards T825 and T826): P20's fallbacks as applied and what they found: the genes each step (4a transcription-factor name, 4b protein-kinase GO term, 4c enzyme signs, 4d
    known cellular function) gave a role, with the role they ended with and the signs of step 4c, the genes P1's cluster membership gave ``tailoring`` and P20's ``outside_cluster`` took it from, the genes where
    rule B and P4 collided (T826), the roles P6's ``candidate_role`` and P19's ``role_move`` moved, and a transcription-factor call that yielded to an enzyme class. **Whether the GO sign could be read**: without the pinned ontology, or with no InterProScan run, A4 and step 4b are not
    assessed and the other signs decided alone; this record says so."""
    rule = res.enzyme_role
    if rule is None:
        return {"status": "not_stated", "note": "the policies state no enzyme rule"}
    if ontology is None:
        go: dict[str, Any] = {"assessed": False, "reason": "the pinned Gene Ontology was not handed to reconciliation"}
    elif rule.go_annotator not in tools_done:
        go = {"assessed": False, "reason": f"{rule.go_annotator} did not finish in this run"}
    else:
        go = {"assessed": True, "release": ontology.release, "sha256": ontology.sha256, "data_version": ontology.data_version}
    moved: dict[str, dict[str, int]] = {}
    for before, after in role_moves:
        moved.setdefault(after, {})
        moved[after][before] = moved[after].get(before, 0) + 1
    return {
        "method": enz.METHOD,
        "rule_version": rule.rule_version,
        "role": rule.role,
        "go_sign": go,
        "genes_moved": tally.moved,
        "by_step": {step: tally.by_step.get(step, 0) for step in enz.STEP_IDS},
        "by_final_role": dict(sorted(tally.by_final_role.items())),
        "by_sign": {sign: tally.by_sign.get(sign, 0) for sign in enz.SIGN_IDS},
        "tailoring_outside_detected_cluster": tally.tailoring_outside_cluster,
        "p4_collision_cluster_membership_and_housekeeping": tally.p4_collisions,
        "role_moves": {after: dict(sorted(before.items())) for after, before in sorted(moved.items())},
        "tf_call_yielded_to_enzyme_class": tf_yielded,
        "note": (
            "a gene with no role vote takes, in this order, regulation (a transcription-factor name), signaling (a protein-kinase GO term), other_enzymatic (an accepted EC, a confirmed E1 reference with a reaction "
            f"class, a KofamScan KO whose definition names an EC or an InterPro2GO catalytic-activity term) or {rule.cellular_role} (a known function that is no enzyme's); P1 and P20 say where a tailoring role needs a BGC"
        ),
    }


def _cazy_summary(res: Resources, calls: Sequence[tuple[GeneInput, ProteinCall | None]]) -> dict[str, Any]:
    """``metadata.reconciliation.cazy_consensus`` (card T395): P8's consensus rule as applied, and what it found: the
    genes with a family at least ``min_annotators`` annotators name, per family and per combination of the annotators
    that agreed, and the classes it added to the ones the rows give without it (the genes it changed)."""
    rule = res.cazy
    if rule is None:
        return {"status": "not_stated", "note": "P8 states no CAZy consensus"}
    by_family: dict[str, int] = {}
    by_annotators: dict[str, int] = {}
    added: dict[str, int] = {}
    with_consensus = 0
    for _gene, call in calls:
        if call is None or not call.cazy_consensus:
            continue
        with_consensus += 1
        for family, found in call.cazy_consensus.items():
            by_family[family] = by_family.get(family, 0) + 1
            combination = "+".join(found.annotators)
            by_annotators[combination] = by_annotators.get(combination, 0) + 1
        for class_id in call.cazy_added_classes:
            added[class_id] = added.get(class_id, 0) + 1
    return {
        "min_annotators": rule.min_annotators,
        "sources": [
            {
                "annotator": s.annotator,
                "label": s.label,
                "feature_types": list(s.feature_types),
                "family_qualifier": s.family_qualifier,
                "candidate_feature_type": s.candidate_feature_type,
            }
            for s in rule.sources
        ],
        "family_rule": rule.family_rule,
        "genes_with_consensus": with_consensus,
        "genes_by_family": dict(sorted(by_family.items())),
        "families_by_annotators": dict(sorted(by_annotators.items())),
        "classes_added": dict(sorted(added.items())),
        "note": (
            "a CAZy family at least "
            f"{rule.min_annotators} of {', '.join(source.label for source in rule.sources)} name gives its class; dbCAN's own "
            "family row still gives it alone; a family only CUPP or only eggNOG-mapper names gives none"
        ),
    }


def _secretion_summary(
    res: Resources,
    values: Mapping[str, Any],
    genes: Sequence[GeneAnnotation],
    calls: Sequence[tuple[GeneInput, ProteinCall | None]],
    tool_runs_done: frozenset[tuple[str, str]] = frozenset(),
) -> dict[str, Any]:
    """``metadata.reconciliation.secretion`` (T481): how the classical-secretion class was decided and what it found: its method and
    hint, the GPI proxy's calibration and whether it was usable (one sentence for each distinct case among the genes), the
    genes per class, per reason and per proxy reading, and the genes whose DeepLoc call rests on under
    ``localization_partial_min_fraction`` of the sequence or on a Plastid call only. ``targetp`` (T681) is the recall penalty made visible: whether TargetP 2.0 ran,
    and how many genes it disagreed with SignalP 6 on, in each direction (a gene with a SignalP signal peptide TargetP does not call ``SP``; a gene TargetP
    calls ``SP`` that SignalP does not), and how many it agreed on."""
    policy = res.policies["secretion"]
    loc_rule = res.policies["localization"]
    classes = {name: sum(1 for gene in genes if gene.secretion_class == name) for name in policy["classes"]}
    reasons: dict[str, int] = {}
    for gene in genes:
        for reason in gene.secretion_reasons:
            reasons[reason] = reasons.get(reason, 0) + 1
    usability: dict[str, int] = {}
    for _gene, call in calls:
        if call is not None and call.gpi_usability is not None:
            key = ("used: " if call.gpi_usability[0] else "not used: ") + call.gpi_usability[1]
            usability[key] = usability.get(key, 0) + 1
    calibration = res.gpi_calibration
    minimum = float(values[policy["gpi_proxy_min_ppv"]])
    return {
        "method": SECRETION_METHOD,
        "level_hint": SECRETION_LEVEL_HINT,
        "sets_role": False,
        "genes_by_class": classes,
        "genes_without_class": sum(1 for gene in genes if gene.secretion_class is None),
        "genes_by_reason": dict(sorted(reasons.items())),
        "targetp": _targetp_secretion_summary(policy, genes, tool_runs_done),
        "gpi_proxy": {
            "method": GPI_PROXY_METHOD,
            "rule": "a SignalP Sec/SPI signal peptide and DeepLoc 2.1's membrane type 'Lipid anchor'",
            "minimum_ppv": minimum,
            "calibration": (
                {
                    "sha256": calibration.sha256,
                    "deeploc_model": calibration.deeploc_model,
                    "deeploc_version": calibration.deeploc_version,
                    "measured_on": calibration.record.get("measured_on"),
                    "set": calibration.gate_set,
                    "positives": calibration.positives,
                    "negatives": calibration.negatives,
                    "sensitivity": calibration.sensitivity,
                    "ppv": calibration.ppv,
                }
                if calibration is not None
                else None
            ),
            "genes_by_usability": dict(sorted(usability.items())),
            "readings": {
                name: sum(1 for gene in genes if gene.gpi_proxy == name) for name in ("positive", "negative")
            },
            "note": (
                "read whenever SignalP found a signal peptide and DeepLoc ran; it decides a secretion class only while the calibration "
                "(tests/benchmark/gpi_proxy_calibration.py) was made under the DeepLoc model and release of the rows and its PPV "
                "reaches the minimum; otherwise it is recorded and not used, and a protein that would be classical is gpi_not_assessed"
            ),
        },
        "localization": {
            "partial_sequence_min_fraction": float(values[loc_rule["partial_min_fraction"]]),
            "partial_sequence_genes": sum(1 for gene in genes if gene.localization_partial_sequence),
            "plastid_only_genes": sum(1 for _gene, call in calls if call is not None and call.plastid_only),
        },
    }


def _targetp_secretion_summary(
    policy: Mapping[str, Any], genes: Sequence[GeneAnnotation], tool_runs_done: frozenset[tuple[str, str]]
) -> dict[str, Any]:
    """``metadata.reconciliation.secretion.targetp`` (T681): whether TargetP 2.0 ran in this step run, and, over the genes that have a secretion class,
    how many it agreed with SignalP 6 on (both call a signal peptide, or neither) and how many it disagreed on, by direction. A gene's disagreement is the
    reason ``targetp_disagrees_with_signalp`` of its ``secretion_reasons``. With TargetP not run every count is ``None``: not assessed, never zero."""
    cfg = policy["targetp"]
    ran = (LOCALIZATION_ANNOTATOR, cfg["tool"]) in tool_runs_done
    reason, only = cfg["disagreement_reason"], cfg["only_class"]
    base: dict[str, Any] = {
        "tool": cfg["tool"],
        "ran": ran,
        "reason": reason,
        "class": only,
        "rule": (
            "TargetP 2.0 is a second opinion beside SignalP 6: a gene SignalP finds no signal peptide for that TargetP calls SP is targetp_only; "
            "a gene SignalP gives a signal peptide that TargetP does not call SP keeps its class and carries the reason (docs/bgc_annotate.md §14.12)"
        ),
    }
    if not ran:
        return {**base, "genes_compared": None, "agree_signal_peptide": None, "agree_none": None, "signalp_only": None, "targetp_only": None, "genes_in_disagreement": None}
    compared = [gene for gene in genes if gene.secretion_class is not None]
    targetp_only = [gene for gene in compared if gene.secretion_class == only]
    signalp_only = [gene for gene in compared if gene.secretion_class != only and reason in gene.secretion_reasons]
    signal_peptide_classes = {name for name in policy["classes"] if name not in (only, "deeploc_extracellular_only", "not_secreted")}
    agree_sp = [gene for gene in compared if gene.secretion_class in signal_peptide_classes and reason not in gene.secretion_reasons]
    agree_none = [gene for gene in compared if gene.secretion_class in ("deeploc_extracellular_only", "not_secreted")]
    return {
        **base,
        "genes_compared": len(compared),
        "agree_signal_peptide": len(agree_sp),
        "agree_none": len(agree_none),
        "signalp_only": len(signalp_only),
        "targetp_only": len(targetp_only),
        "genes_in_disagreement": len(signalp_only) + len(targetp_only),
        "signalp_only_locus_tags": sorted(gene.locus_tag for gene in signalp_only),
        "targetp_only_locus_tags": sorted(gene.locus_tag for gene in targetp_only),
    }


def _ko_summary(
    res: Resources, values: Mapping[str, Any], genes: Sequence[GeneAnnotation], calls: Sequence[tuple[GeneInput, ProteinCall | None]]
) -> dict[str, Any]:
    """``metadata.reconciliation.ko_evidence`` (card T493): the specificity table in force, the support rule, and what they
    did to the genes' ``kegg_ko`` rows (counted per gene row): the rows flagged, the eggNOG-mapper rows by KofamScan support,
    the rows withheld from the level (and the KOs with the genes they sit on), and the genes P4 flagged without moving."""
    rule, table = res.ko_rule, res.ko_specificity
    assert rule is not None and table is not None
    rows = flagged = checked = withheld = 0
    by_support = {value: 0 for value in ko_ev.SUPPORT_VALUES}
    by_flag = {flag: 0 for flag in ko_ev.FLAGS}
    withheld_genes: dict[str, set[str]] = {}
    for gene, call in calls:
        if call is None:
            continue
        for assessment in call.ko_assessments.values():
            rows += 1
            flagged += 1 if assessment.flags else 0
            for flag in assessment.flags:
                by_flag[flag] += 1
            if assessment.support is None:
                continue
            checked += 1
            by_support[assessment.support] += 1
            if assessment.withheld:
                withheld += 1
                withheld_genes.setdefault(assessment.ko, set()).add(gene.locus_tag)
    uncorroborated = sum(
        1 for gene in genes if any(f.flag == "housekeeping_candidate" and "uncorroborated eggNOG KO" in (f.reason or "") for f in gene.flags)
    )
    # T520: the seed identity of the eggNOG-mapper KO rows on the genes P4 flagged or moved and of the rows T493 withheld
    # (comparison row A21: a median of 1.0 says the KO came from the protein's own record); summary only, nothing moves.
    from .eggnog import identity_distribution  # local: the annotator module is not imported by reconciliation at load time

    summaries = {gene.locus_tag: gene for gene in genes}
    seed: dict[str, list[float | None]] = {"housekeeping_candidate": [], "housekeeping_likely": [], "withheld": []}
    for gene, call in calls:
        summary = summaries.get(gene.locus_tag)
        if call is None or summary is None:
            continue
        egg = [row for row in call.rows if row.annotator == "eggnog_mapper" and row.feature_type == "kegg_ko"]
        if not egg:
            continue
        if any(flag.flag == "housekeeping_candidate" for flag in summary.flags):
            seed["housekeeping_candidate"].extend(row.identity for row in egg)
        if summary.role == "housekeeping_likely":
            seed["housekeeping_likely"].extend(row.identity for row in egg)
        held = {evidence_id for evidence_id, assessment in call.ko_assessments.items() if assessment.withheld}
        seed["withheld"].extend(row.identity for row in egg if row.evidence_id in held)
    edges = list(TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"])
    header = table.header
    release = header.get("release")
    return {
        "specificity_table": {
            "file": KO_SPECIFICITY_FILE,
            "version": table.version,
            "sha256": table.sha256,
            "curation_status": header.get("curation_status"),
            "kegg_release": release.get("kegg") if isinstance(release, Mapping) else None,
            "kos_flagged": len(table.flags),
        },
        "support": {
            "annotator": rule.support_annotator,
            "min_score_ratio": float(values[rule.min_ratio_key]),
            "withhold_unsupported_flagged": rule.withhold_unsupported_flagged,
            "p4_requires_support": bool(res.policy("P4")["require_ko_support"]),
        },
        "ko_rows_on_genes": rows,
        "ko_rows_flagged": flagged,
        "ko_rows_flagged_by": by_flag,
        "ko_rows_checked": checked,
        "ko_rows_by_support": by_support,
        "ko_rows_withheld": withheld,
        "genes_with_withheld_ko": len({tag for found in withheld_genes.values() for tag in found}),
        "withheld_kos": {ko: len(found) for ko, found in sorted(withheld_genes.items())},
        "genes_p4_flagged_uncorroborated": uncorroborated,
        "seed_identity": {
            "method": "funsuite-heuristic:seed-identity-distribution",
            "edges": edges,
            "rows_on_housekeeping_candidate_genes": identity_distribution(seed["housekeeping_candidate"], edges),
            "rows_on_housekeeping_likely_genes": identity_distribution(seed["housekeeping_likely"], edges),
            "rows_withheld": identity_distribution(seed["withheld"], edges),
        },
        "note": (
            f"an eggNOG-mapper KEGG ortholog that the specificity table ({KO_SPECIFICITY_FILE}, {table.version}) flags and that "
            f"no {rule.support_annotator} row supports informs no level; P4 moves a role only for a supported KO"
        ),
    }


def _ec_summary(
    res: Resources,
    values: Mapping[str, Any],
    calls: Sequence[tuple[GeneInput, ProteinCall | None]],
    tools_done: frozenset[str],
) -> dict[str, Any]:
    """``metadata.reconciliation.ec_consensus`` (card T474): P17's rule as applied and what it found, as *R. edulis* Table S-F3
    tabulated it: the accepted ECs by the combination of families that support them, the single-family ECs by family, the
    rejected ECs by the reason, the ECs the orthology vote left out, and which families could vote in this step run."""
    rule = res.ec_rule
    if rule is None:
        return {"status": "not_stated", "note": "the policies state no EC consensus"}
    minimum = int(values[rule.min_families_key])
    families = [
        {
            "id": family.id,
            "label": family.label,
            "kind": family.kind,
            "annotators": sorted({member.annotator for member in family.members}),
            "ran": sorted({member.annotator for member in family.members} & tools_done),
        }
        for family in rule.families
    ]
    able = [entry["id"] for entry in families if entry["ran"]]
    accepted: dict[str, int] = {}
    single: dict[str, int] = {}
    rejected: dict[str, int] = {}
    genes_with_votes = genes_with_ec = genes_single_only = below = not_an_ec = 0
    distinct_accepted: set[str] = set()
    withheld: dict[tuple[str, str], set[str]] = {}
    for gene, call in calls:
        if call is None:
            continue
        below += call.ec_below_min_depth
        not_an_ec += call.ec_not_an_ec
        for ec, ko in call.ec_orth_withheld:
            withheld.setdefault((ec, ko), set()).add(gene.locus_tag)
        if not call.ec_votes:
            continue
        genes_with_votes += 1
        genes_with_ec += 1 if call.ec else 0
        if not call.ec and any(v.status == "single_family" for v in call.ec_votes):
            genes_single_only += 1
        for vote in call.ec_votes:
            if vote.status == "accepted":
                accepted[ec_con.family_pattern(vote)] = accepted.get(ec_con.family_pattern(vote), 0) + 1
                distinct_accepted.add(vote.ec)
            elif vote.status == "single_family":
                single[vote.families[0]] = single.get(vote.families[0], 0) + 1
            else:
                kind = call.ec_rejection_kinds.get(vote.ec, "enzyme")
                rejected[kind] = rejected.get(kind, 0) + 1
    note = (
        f"{len(able)} of {len(rule.families)} method families could vote in this step run ({', '.join(able) or 'none'}): "
        f"at least {minimum} are needed, so no EC can be accepted"
        if len(able) < minimum
        else f"an EC is reported when at least {minimum} of {len(rule.families)} independent method families support it"
    )
    return {
        "method": rule.method,
        "rule_version": rule.rule_version,
        "min_families": minimum,
        "min_depth": int(values[rule.min_depth_key]),
        "block_on_degraded": bool(values[rule.block_on_degraded_key]),
        "ml_min_probability": float(values["ec_ml_min_probability"]),
        "ref_min_coverage": float(values[rule.ref_min_coverage_key]),
        "taxon_relation": (
            f"{ec_con.RELATION_NOT_ASSESSED} (the genome's taxon is not recorded, the reference's does not resolve, or the row predates the taxon relation) takes the "
            f"{values[rule.default_relation_key]} row of the depth table; every other hit takes the row of its taxon relation"
        ),
        "depth_by_relation": {relation: [list(row) for row in rows] for relation, rows in values[rule.depth_table_key].items()},
        "families": families,
        "genes_with_votes": genes_with_votes,
        "genes_with_ec": genes_with_ec,
        "genes_with_single_family_votes_only": genes_single_only,
        "accepted_votes": sum(accepted.values()),
        "accepted_distinct_ecs": len(distinct_accepted),
        "accepted_by_families": dict(sorted(accepted.items(), key=lambda item: (-item[1], item[0]))),
        "single_family_by_family": dict(sorted(single.items())),
        "rejected_by_reason": dict(sorted(rejected.items())),
        "orthology_ecs_left_out_for_withheld_ko": sorted(
            ({"ec": ec, "ko": ko, "genes": len(tags)} for (ec, ko), tags in withheld.items()), key=lambda item: (item["ko"], item["ec"])
        ),
        "proposals_under_min_depth": below,
        "not_an_ec_number": not_an_ec,
        "note": note,
    }


def _reference_class_summary(res: Resources, calls: Sequence[tuple[GeneInput, ProteinCall | None]]) -> dict[str, Any]:
    """``metadata.reconciliation.reference_class`` (card T534): the genes a characterized reference gave a class, by route and class, and the unmapped
    entries, the E1 references of a gene with no class that neither route named one for (:func:`.reference_class.reference_summary`)."""
    facts: list[dict[str, Any]] = []
    for gene, call in calls:
        if call is None:
            continue
        if call.reference_class is not None:
            facts.append({"locus_tag": gene.locus_tag, "given": True, "route": call.reference_class.route, "class_id": call.reference_class.class_id, "reference": None})
        elif call.class_gap_references:
            # the entry the PI would sign: the closest reference the table lists, else the closest one
            row = next(
                (r for r in call.class_gap_references if (str(r.qualifiers.get("database") or ""), str(r.qualifiers.get("accession") or "")) in res.reference_names.by_key),
                call.class_gap_references[0],
            )
            q = row.qualifiers
            facts.append(
                {
                    "locus_tag": gene.locus_tag,
                    "given": False,
                    "reference": {
                        "database": str(q.get("database") or ""),
                        "accession": str(q.get("accession") or row.feature_id),
                        "name": str(q.get("name") or row.feature_id),
                        "organism": q.get("organism"),
                        "ec": [str(ec) for ec in q.get("ec") or ()],
                        "shown_activity": bool(q.get(res.policy("P1")["activity_qualifier"])),
                        "identity": row.identity,
                    },
                }
            )
    return refclass.reference_summary(res.reference_names, facts, res.ec_defining)


def _signature_summary(res: Resources, decisions: Mapping[str, naming.ProductDecision], audits: Mapping[str, pn.SignatureOutcome]) -> dict[str, Any]:
    """``metadata.reconciliation.product_names.signatures`` (T778, the guarantee of P18): the genes that end as ``hypothetical protein`` although their rows hold a protein signature
    that could name them, by the rule that refused each; the genes that wait for the PI's signature of a table row (and which rows); the genes a signed ``none`` leaves unnamed (the PI's
    decision); and the names made from an identifier, with the signature's release (the Guidelines' 3.B: identifiers are not stable)."""
    refused: dict[str, int] = {}
    carrying = 0
    waiting: dict[tuple[str, str, str, str], set[str]] = {}
    decided: set[str] = set()
    for tag, audit in audits.items():
        if audit.carries:
            carrying += 1
            code = audit.refusals[0].code.split(":")[0] if audit.refusals else "unrecorded"
            refused[code] = refused.get(code, 0) + 1
        for item in audit.awaiting:
            if item.state == pn.AWAIT_SIGNED_NONE:
                decided.add(tag)
            else:
                waiting.setdefault((item.table, item.key, item.label, item.state), set()).add(tag)
    identifiers: dict[tuple[str, str, str | None], int] = {}
    for decision in decisions.values():
        predicted = decision.predicted
        if predicted is not None and predicted.signature is not None and decision.product_source == predicted.source:
            identifiers[predicted.signature] = identifiers.get(predicted.signature, 0) + 1
    awaiting_genes = set().union(*waiting.values()) if waiting else set()
    return {
        "method": pn.SIGNATURE_NAME_METHOD,
        "rule": (
            "a gene whose rows hold an InterPro Family, Domain or Repeat entry, or a superfamily, CDD or PANTHER signature a SIGNED row of the maintainers' tables names, is never 'hypothetical protein'; "
            "this counts the genes that are, with the rule that refused each"
        ),
        "genes_unnamed_with_a_signature": carrying,
        "unnamed_by_refusal": dict(sorted(refused.items(), key=lambda item: (-item[1], item[0]))),
        "genes_awaiting_signature": len(awaiting_genes),
        "awaiting": [
            {"table": table, "key": key, "label": label, "state": state, "genes": len(tags)}
            for (table, key, label, state), tags in sorted(waiting.items(), key=lambda item: (-len(item[1]), item[0]))
        ],
        "genes_unnamed_by_a_signed_none": len(decided),
        "identifier_names": [
            {"database": database, "signature": signature, "release": release, "genes": count}
            for (database, signature, release), count in sorted(identifiers.items(), key=lambda item: (-item[1], item[0][1]))
        ],
        "tables": {
            name: {"version": version, "curation_status": status, **table.counts()}
            for (name, version, _digest, status), table in zip(res.product_names.tables()[-2:], (res.product_names.superfamilies, res.product_names.members), strict=True)
        },
    }


def _product_summary(
    res: Resources,
    genes: Sequence[GeneAnnotation],
    decisions: Mapping[str, naming.ProductDecision],
    signature_audits: Mapping[str, pn.SignatureOutcome] | None = None,
) -> dict[str, Any]:
    """``metadata.reconciliation.product_names`` (card T475): how many genes keep the input's product, how many the input left
    unnamed (and why: missing, blank, a locus tag, or which listed name) and what they got, and how many have an input gene
    name. The input product is counted, never read for function."""
    by_source: dict[str, int] = {}
    reasons: dict[str, int] = {}
    listed: dict[str, int] = {}
    with_gene_name = predicted = characterized = 0
    symbol_by_source: dict[str, int] = {}
    for gene in genes:
        by_source[naming.source_kind(gene.product_source)] = by_source.get(naming.source_kind(gene.product_source), 0) + 1
        with_gene_name += 1 if gene.gene_name else 0
        predicted += 1 if gene.predicted_product else 0
        characterized += 1 if gene.characterized_references else 0  # T782
        if gene.gene_symbol_source:
            kind = gene.gene_symbol_source.partition(":")[0]
            symbol_by_source[kind] = symbol_by_source.get(kind, 0) + 1
        decision = decisions.get(gene.locus_tag)
        if decision is None:
            continue
        judgement = decision.judgement
        reasons[judgement.reason] = reasons.get(judgement.reason, 0) + 1
        if judgement.matched:
            listed[judgement.matched] = listed.get(judgement.matched, 0) + 1
    table = res.uninformative
    by_rung: dict[str, int] = {}
    for gene in genes:
        if gene.predicted_product_source:
            rung = gene.predicted_product_source.removeprefix(naming.PRODUCT_SOURCE_FUNSUITE_PREFIX)
            by_rung[rung] = by_rung.get(rung, 0) + 1
    policy = res.product_policy
    return {
        "method": naming.UNINFORMATIVE_PRODUCT_METHOD,
        "list_version": table.version,
        "list_curation_status": table.curation_status,
        "genes": len(genes),
        "informative_input": reasons.get(naming.REASON_INFORMATIVE, 0),
        "uninformative_input": sum(count for reason, count in reasons.items() if reason != naming.REASON_INFORMATIVE),
        "uninformative_by_reason": dict(sorted((r, c) for r, c in reasons.items() if r != naming.REASON_INFORMATIVE)),
        "uninformative_by_listed_name": dict(sorted(listed.items())),
        "by_product_source": dict(sorted(by_source.items())),
        "genes_with_predicted_product": predicted,
        # P18 (T476): the rung that named each gene (the predicted name, whatever the input product is), in the ladder's order
        "predicted_product_by_rung": {rung_id: by_rung[rung_id] for rung_id, _label in (policy.rungs if policy else ()) if rung_id in by_rung},
        "predicted_product_method": policy.method if policy else None,
        "predicted_product_rule_version": policy.rule_version if policy else None,
        "predicted_product_tables": {
            name: {"version": version, "curation_status": status, "sha256": digest}
            for name, version, digest, status in res.product_names.tables()
        },
        "genes_with_input_gene_name": with_gene_name,
        # T782: the genes that are the same protein as a characterized gene of the same species (rung N0b, policy P18) and the symbols they took, by source
        "genes_with_characterized_reference": characterized,
        "genes_with_gene_symbol": sum(symbol_by_source.values()),
        "gene_symbol_by_source": dict(sorted(symbol_by_source.items())),
        "signatures": _signature_summary(res, decisions, signature_audits or {}),
        "note": (
            "an input product that is not on the list is kept verbatim; FunSuite names only the rest: the first rung of policy P18 "
            "that yields a name that passes the cleaning rules (ENZYME names first), else 'hypothetical protein'. The predicted name "
            "is computed for every gene and never replaces an input product. The naming tables are curation_status "
            + "/".join(sorted({status for _n, _v, _d, status in res.product_names.tables()}))
            + f" and the classes' generic names (the class map's product_name) are {res.class_product_name_status}: a table that says auto or proposed has not been reviewed."
        ),
    }


def _independence_summary(genes: Sequence[GeneAnnotation], tools_done: frozenset[str]) -> dict[str, Any]:
    """``metadata.reconciliation.donor_independence`` (T437, decision 56: count them, show both): the genes' levels with every reference hit
    counted and without the hits to same-strain and same-species donors. Only genes whose relations were all assessed (``level_independent`` set)
    are compared; the others are counted apart, and the block says plainly when none could be."""
    levels = vocabulary().levels
    assessed = [gene for gene in genes if gene.level_independent is not None]
    out: dict[str, Any] = {
        "rule": (
            "A reference hit to a protein of the same strain or the same species as the genome is flagged non_independent (R0, R1, R2 of the taxon relation): "
            "it counts, and the gene's rows are read a second time without those hits to give level_independent."
        ),
        "assessed": bool(assessed),
        "genes_assessed": len(assessed),
        "genes_not_assessed": len(genes) - len(assessed),
    }
    if REFERENCE_ANNOTATOR not in tools_done:
        out["reason"] = f"the {REFERENCE_ANNOTATOR} annotator did not run in this step run: no reference hit, no donor."
    elif not assessed:
        out["reason"] = (
            "no gene could be assessed: the genome records no NCBI taxid or organism, or the references' taxa do not resolve, or the rows were "
            "written before the taxon relation. Re-run reference_homology on a genome with a recorded taxon."
        )
    else:
        out["reason"] = None
    lowered = sorted(gene.locus_tag for gene in assessed if levels.index(gene.level_independent) > levels.index(gene.level))  # type: ignore[arg-type]
    out["by_level"] = {level: sum(1 for gene in assessed if gene.level == level) for level in levels}
    out["by_level_independent"] = {level: sum(1 for gene in assessed if gene.level_independent == level) for level in levels}
    out["genes_with_lower_level_without_donors"] = len(lowered)
    out["lower_level_locus_tags"] = lowered
    # The E1 genes of the whole run, and, since T731 item 2, the same four counts for the genes of the BGCs and for the genes no BGC lists (a Gene Prediction input
    # annotates every protein it kept, T614): the web's line sits beside the lists of the clusters' genes, so it reads ``in_bgcs``; for a genome input every
    # gene is in a BGC and ``outside_bgcs`` is all zeros; a report written before this split has neither key and is read as the whole run.
    inside = [gene for gene in genes if gene.bgc_ids]
    outside = [gene for gene in genes if not gene.bgc_ids]
    out["e1"] = {**_e1_counts(genes), "in_bgcs": _e1_counts(inside), "outside_bgcs": _e1_counts(outside)}
    return out


def _e1_counts(genes: Sequence[GeneAnnotation]) -> dict[str, int]:
    """The four E1 counts of ``donor_independence.e1`` for ``genes``: every E1 gene, those whose relations were all assessed, those not, and
    those that stay E1 without the hits to same-strain and same-species donors (only the assessed ones are compared)."""
    assessed = [gene for gene in genes if gene.level_independent is not None]
    return {
        "all_genes": sum(1 for gene in genes if gene.level == "E1"),
        "assessed_genes": sum(1 for gene in assessed if gene.level == "E1"),
        "not_assessed_genes": sum(1 for gene in genes if gene.level == "E1" and gene.level_independent is None),
        "without_same_strain_or_species_donors": sum(1 for gene in assessed if gene.level_independent == "E1"),
    }


def _run_summary(
    genes: Sequence[GeneAnnotation],
    res: Resources,
    values: Mapping[str, Any],
    version: str,
    calls: Sequence[tuple[GeneInput, ProteinCall | None]] = (),
    tools_done: frozenset[str] = frozenset(),
    decisions: Mapping[str, naming.ProductDecision] | None = None,
    tool_runs_done: frozenset[tuple[str, str]] = frozenset(),
    signature_audits: Mapping[str, pn.SignatureOutcome] | None = None,
) -> dict[str, Any]:
    """``metadata.reconciliation`` of the report: the version, the resources, the switches in force, the counts, P4's KO
    list (its size, maps and KEGG release, card T346; said plainly when it is empty), P7's ABC domain order table
    (card T347), P8's CAZy consensus (card T395) and the product names (card T475)."""
    vocab = vocabulary()
    flags = {name: sum(1 for gene in genes if name in gene.flag_names) for name in vocab.flags}
    conflicts: dict[str, int] = {}
    for gene in genes:
        for conflict in gene.conflicts:
            conflicts[conflict.policy] = conflicts.get(conflict.policy, 0) + 1
    classes: dict[str, int] = {}
    for gene in genes:
        if gene.protein_class:
            classes[gene.protein_class] = classes.get(gene.protein_class, 0) + 1
    p7_table = res.policy("P7").get("abc_domain_order") or {}
    ko_maps = res.ko_document.get("maps") or []
    ko_release = res.ko_document.get("release")
    kegg_release = ko_release.get("kegg") if isinstance(ko_release, Mapping) else None
    summary: dict[str, Any] = {
        "version": version,
        "method": ANNOTATION_RECONCILE_METHOD,
        "resources": {
            POLICIES_FILE: {"version": res.versions["policies"], "sha256": res.policies_sha256},
            CLASS_MAP_FILE: {
                "version": res.versions["class_map"],
                "sha256": res.class_map_sha256,
                "curation_status": res.class_map_status,
                "product_name_curation_status": res.class_product_name_status,
            },
            KO_FILE: {"version": res.versions["primary_metabolism_kos"], "sha256": res.ko_sha256},
            KO_SPECIFICITY_FILE: {
                "version": res.ko_specificity.version if res.ko_specificity is not None else None,
                "sha256": res.ko_specificity.sha256 if res.ko_specificity is not None else None,
                "curation_status": "proposed",
            },
            NAMING_FILE: {"version": res.uninformative.version, "sha256": res.uninformative.sha256, "curation_status": res.uninformative.curation_status},
            TC_CALLS_NAME: {"version": res.tc_calls.version, "sha256": res.tc_calls.sha256, "curation_status": res.tc_calls.curation_status},
            **(
                {ste.TABLE_NAME: {"version": res.structure_te.version, "sha256": res.structure_te.sha256, "curation_status": res.structure_te.curation_status}}
                if res.structure_te.version
                else {}
            ),
            refclass.TABLE_NAME: {"version": res.reference_names.version, "sha256": res.reference_names.sha256, "curation_status": res.reference_names.curation_status},
            **{
                name: {"version": version, "sha256": digest, "curation_status": status}
                for name, version, digest, status in res.product_names.tables()
            },
        },
        "thresholds": dict(values),
        "switches": {key: {"value": values[key]} for key in SWITCHES},
        "genes": len(genes),
        "by_role": {role: sum(1 for gene in genes if gene.role == role) for role in vocab.roles},
        "by_level": {level: sum(1 for gene in genes if gene.level == level) for level in vocab.levels},
        "by_class": dict(sorted(classes.items())),
        "flags": flags,
        "conflicts": dict(sorted(conflicts.items(), key=lambda item: int(item[0][1:]))),
        "with_reaction_class": sum(1 for gene in genes if gene.reaction_class),
        "with_function_withheld": sum(1 for gene in genes if gene.function_withheld),
        "donor_independence": _independence_summary(genes, tools_done),
        "p4": {
            "kos": len(res.kos),
            "maps": len(ko_maps),
            "kegg_release": kegg_release,
            "status": res.ko_document.get("status") or ("listed" if res.kos else "empty"),
            "curation_status": res.ko_document.get("curation_status"),
            "note": (
                "the primary-metabolism KO list is empty: P4 flags no gene"
                if not res.kos
                else f"{len(res.kos)} KEGG ortholog(s) of {len(ko_maps)} KEGG primary-metabolism map(s)"
                + (f" ({kegg_release})" if kegg_release else "")
            ),
        },
        "cazy_consensus": _cazy_summary(res, calls),
        "secretion": _secretion_summary(res, values, genes, calls, tool_runs_done),
        "ko_evidence": _ko_summary(res, values, genes, calls),
        "ec_consensus": _ec_summary(res, values, calls, tools_done),
        "reference_class": _reference_class_summary(res, calls),
        "product_names": _product_summary(res, genes, decisions or {}, signature_audits or {}),
        "p7_abc_domain_order": {
            "subfamilies_recorded": len(p7_table),
            "orders": dict(sorted(p7_table.items())),
            "note": "no TC subfamily's ABC domain order is recorded: P7 compares the TM count only"
            if not p7_table
            else (
                f"{len(p7_table)} TC subfamily order(s), each with its source in {POLICIES_FILE}: a protein "
                "with a TC subfamily row among them is compared by its first NBD and first TMD Pfam match"
            ),
        },
    }
    outside = [gene for gene in genes if not gene.bgc_ids]
    if outside:
        # With Gene Prediction BGC Annotate annotates every protein Gene Prediction kept (T614): ``genes``, ``by_role`` and ``by_level`` above count them all, and this block
        # tells the genes of the BGCs from the genes no BGC lists; the policies that read a BGC's context (P4's edge, P9's partners, P12's adjacent gene) see
        # "no BGC" for the second kind and decide it on its own rows.
        inside = [gene for gene in genes if gene.bgc_ids]
        summary["scope"] = {
            "genes_in_bgcs": len(inside),
            "genes_outside_bgcs": len(outside),
            "in_bgcs": {
                "by_role": {role: sum(1 for gene in inside if gene.role == role) for role in vocab.roles},
                "by_level": {level: sum(1 for gene in inside if gene.level == level) for level in vocab.levels},
            },
            "outside_bgcs": {
                "by_role": {role: sum(1 for gene in outside if gene.role == role) for role in vocab.roles},
                "by_level": {level: sum(1 for gene in outside if gene.level == level) for level in vocab.levels},
            },
            "note": "a gene no BGC lists has no BGC context: no BGC edge, no partner gene of a BGC, no detector vote of a BGC; its role and level rest on its own evidence rows",
        }
    return summary


def reconciliation_line(report: Any) -> str:
    """One line of what reconciliation decided in a ``BgcAnnotateReport`` (the CLI's log and the web job's card): the genes
    and BGCs summarised, the genes per level and per role, the flags and conflicts, and P4's KO list when it is empty."""
    summary = (report.metadata or {}).get("reconciliation") or {}
    if not report.genes and not report.bgcs:
        return f"Reconciliation: no summary ({summary.get('reason') or 'reconciliation did not run'})."
    levels = summary.get("by_level") or {}
    roles = {role: count for role, count in (summary.get("by_role") or {}).items() if count}
    flags = {flag: count for flag, count in (summary.get("flags") or {}).items() if count}
    conflicts = summary.get("conflicts") or {}
    line = (
        f"Reconciliation: {len(report.genes)} gene(s) and {len(report.bgcs)} BGC(s) summarised; levels "
        + ", ".join(f"{level} {count}" for level, count in levels.items())
        + "; roles "
        + ", ".join(f"{role} {count}" for role, count in roles.items())
    )
    if flags:
        line += "; flags " + ", ".join(f"{flag} {count}" for flag, count in flags.items())
    if conflicts:
        line += "; conflicts " + ", ".join(f"{policy} {count}" for policy, count in conflicts.items())
    donors = summary.get("donor_independence") or {}
    if donors.get("assessed"):
        e1 = donors["e1"]
        line += (
            f"; E1 {e1['assessed_genes']} of {e1['all_genes']} gene(s) assessed, {e1['without_same_strain_or_species_donors']} "
            f"without same-strain or same-species donors (both are shown)"
        )
    ko_evidence = summary.get("ko_evidence") or {}
    if ko_evidence.get("ko_rows_withheld"):
        line += f"; KO evidence: {ko_evidence['ko_rows_withheld']} unsupported pathway-specific eggNOG KO row(s) withheld from the level"
    p4 = summary.get("p4") or {}
    if not p4.get("kos"):
        line += f"; P4: {p4.get('note', 'no primary-metabolism KO list')}"
    return line + "."
