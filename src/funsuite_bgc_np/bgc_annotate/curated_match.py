"""BGC Annotate: the curated-match decision, S1 to S4, across MIBiG 5.0rc1 and FunBGCs (T600; curated retrieval pack of 2026-10-30; board decisions 56 and 68,
D-C2, D-C3 and D-C7; spec ``docs/bgc_annotate.md`` §31).

**What this decides.** ``reference_homology`` already says how well a BGC matches each entry of the two curated databases (T480: ``mibig_entry_similarity``; T598:
``funbgcs_entry_similarity``; T599: the pairs' order). This module says what such a match may CLAIM. Decision 56 fixed four labels and the 2026-10-30 measurements
corrected four details of them; the rule is :func:`label_of`, the numbers are ``TOOL_DEFAULTS["curated_match"]`` (provisional until T607 measures them under
leave-own-species-out) and every record carries ``TOOL_DEFAULTS["curated_match"]["rule_version"]``:

* **S1 ``same_cluster``**: the reference's organism is of the genome's strain or species (T437's R0 to R2, by NCBI taxid: a name decides nothing, "Neosartorya fischeri"
  being *Aspergillus fischeri*); the one-to-one matching covers 0.90 of the reference's genes at a mean identity of 0.95; no backbone gene and no tailoring gene of the
  reference is missing (an ``unknown``-role gene counts as tailoring); over at least three positioned pairs the match keeps the gene order (|Kendall tau| of at least 0.80,
  T599: FBGC00592 is eligible by T479's rule and has |tau| 0.17). A missing transporter or regulator does not cost the label.
* **S2 ``orthologous_cluster``**: up to the same genus, coverage 0.80, backbone identity 0.80, no missing backbone gene, at most one missing tailoring gene. What it may claim is
  ``s2_claim``: ``curated_analogue`` (the reference compound, not claimed identical: D-C2) or ``analog_of`` (the reversion D-C2 names if T607 measures an S2 precision under 0.80).
* **S3 ``related_partial``**: the backbone is matched and its identity or the coverage reaches 0.50; name, class and ``analog_of`` only.
* **S4 ``weak``**: listed, nothing propagated.

**Gene roles** (``funsuite-heuristic:reference-gene-role``, ``resources/curated_match/reference_gene_roles.yaml``, ``curation_status: proposed``): a missing reference gene costs
what its role says. MIBiG's own function category where the entry has one, else the genes the biosynthesis section names (modules, terpene synthases), else a keyword rule on
the curated protein name; unknown counts as tailoring. Every missing gene is listed with its role and the basis of the role.

**Locus evidence and quality are recorded, never decide** (D-C7): MIBiG records ``quality: questionable`` for 451 of 451 fungal entries and no locus-evidence method for 276 of them
(pyripyropene A, helvolic acid, fumigaclavine C, trypacidin among them), so a gate on either would block every fungal transfer. **A retired entry never decides** (D-C3): it is a
compound and structure dictionary and corroboration (the compound set lists the retired entry that names it), never the only basis of a label.

**Superclusters.** FBGC00287 is one 21-gene fumagillin and pseurotin entry; after T443c each Af293 part misses the other pathway's backbone, so a whole-entry rule would give both
parts S4, while MIBiG keeps BGC0001067 and BGC0001037 apart. A FunBGCs entry the crosswalk shows overlapping at least two MIBiG entries (``supercluster_min_mibig_partners``), or one no
MIBiG entry covers whose name joins several compounds (T597's ``slash_separated`` and ``several_compounds`` rules), is a ``supercluster_reference``: the finer MIBiG entries decide, and the
entry itself is judged on the contiguous sub-span of its genes the BGC matches, with a label of at most S3.

**A supercluster is cut along its MIBiG entries (T750; the user's rule of 2026-11-07, board decision 84).** An entry the crosswalk puts over two or more active MIBiG entries is split:
each ``part`` is the entry's genes that pair, through the BGC's own genes, with ONE of those MIBiG entries (:func:`split_supercluster`), judged as its own reference by the same rule
(S1 under the own-strain rule when near-identical, else the thresholds) with NO cap, attached to that MIBiG entry's record, and its compounds are that MIBiG entry's (the joined name of
the supercluster is no compound). What cannot be cut keeps the cap of S3 and says why in ``supercluster.split``: an entry whose name joins compounds no MIBiG entry covers
(``not_split``), one none of whose MIBiG entries pairs a gene of the BGC (``not_split``) and the genes of an entry that none of its MIBiG entries pairs, when there are at least the
reference floor's (``remainder``). The three-gene reference floor and the matched-backbone check stand for a part like for any entry.

**One consolidated record per locus.** A MIBiG entry and the FunBGCs entry the crosswalk puts at the same locus (``same_locus`` or ``overlapping_locus``) are ONE record with both
``source_records``, never two votes: the databases share literature and f-BGM was trained on FunBGCs. Its label is the better of the DECIDING sources' labels and both labels are
kept; the compound sets are merged by InChIKey (T597); a compound-name difference between the two is the flag ``compound_name_disagreement``.

The module is pure but for :func:`load_catalog` (it reads the curated tables ``funsuite setup --tools curated_bgc`` installed and nothing else). Nothing here runs a tool.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

import yaml

from .. import __version__ as FUNSUITE_VERSION
from .. import taxon_relation as taxrel
from ..consolidation.curated_synteny import COLLINEARITY_METHOD, collinearity as make_collinearity, kcb_pair_view, min_pairs
from ..consolidation.mibig_label import is_ripp_reference
from ..consolidation.models import (
    CURATED_MATCH_LABEL_NAMES,
    CURATED_MATCH_LABELS,
    CuratedMatch,
    CuratedMatchBackbone,
    CuratedMatchBrief,
    CuratedMatchCompound,
    CuratedMatchLookup,
    CuratedMatchRecord,
    CuratedMatchSourceRecord,
    CuratedMatchTaxon,
    CuratedReferenceGene,
    heuristic_method,
)
from ..curated_bgc import (
    RELATION_OVERLAPPING_LOCUS,
    RELATION_SAME_LOCUS,
    STATUS_ACTIVE,
    CrosswalkRow,
    CuratedCompound,
    FunbgcsCluster,
    MibigEntry,
    crosswalk_partners,
    load_compounds,
    load_crosswalk,
    load_funbgcs_clusters,
    load_manifest,
    name_key,
    read_mibig_entry_index,
)
from ..curated_bgc.compounds import NameRules
from ..defaults import TOOL_DEFAULTS
from .annotator import BgcInput
from .curated_match_facts import build_facts, compound_of, entries_of_compound, merge_into, shape_compounds, thin_compounds

ANNOTATOR = "curated_match"
FEATURE_TYPE = "curated_match"
MATCH_METHOD = heuristic_method("curated-match")
ROLE_METHOD = heuristic_method("reference-gene-role")
#: ``score_kind`` of a BGC row: the deciding source's one-to-one reference coverage as a whole percent.
SCORE_KIND = "curated_match_reference_coverage_percent"
LEVEL_HINT = "E4"
ROLES_FILE = "reference_gene_roles.yaml"
MIBIG_ENTRY_ROWS = "mibig_entry_similarity"
FUNBGCS_ENTRY_ROWS = "funbgcs_entry_similarity"
KCB_ROWS = "mibig_hit"
#: The crosswalk relations that put a FunBGCs entry and a MIBiG entry at the same locus (``partial_overlap`` does not).
LOCUS_RELATIONS = (RELATION_SAME_LOCUS, RELATION_OVERLAPPING_LOCUS)
#: The names of the two supercluster reasons.
SUPERCLUSTER_CROSSWALK = "crosswalk_overlaps_several_mibig_entries"
SUPERCLUSTER_NAME = "name_joins_several_compounds"
#: ``supercluster.split.state`` (T750): a ``part`` (the genes of the entry that pair with one of its MIBiG entries: judged uncapped), a ``remainder`` (its genes that none of its MIBiG entries
#: pairs: capped) or ``not_split`` (the entry could not be cut along MIBiG entries: capped, with the reason).
SPLIT_PART = "part"
SPLIT_REMAINDER = "remainder"
SPLIT_NOT_SPLIT = "not_split"
#: How a part's genes are known (``supercluster.split.basis``): the BGC's gene paired with the entry's gene is also paired with a gene of the MIBiG entry (the crosswalk's tables record how many
#: genes two entries share and not which, so the pairs of the BGC, which are recorded, say which).
SPLIT_BASIS = "entry_genes_paired_with_the_mibig_entry_through_the_bgc_genes"
#: T597's name rules that say a name joins several compounds.
JOINED_NAME_RULES = ("slash_separated", "several_compounds")
NOT_ASSESSED = taxrel.NOT_ASSESSED
#: What a label lets a later step take (``CuratedMatchRecord.propagates``).
PROPAGATES = {
    "S1": ["compound_set", "name", "class"],
    "S2": ["name", "class"],
    "S3": ["name", "class", "analog_of"],
    "S4": [],
}
_LABEL_RANK = {label: index for index, label in enumerate(CURATED_MATCH_LABELS)}


class CuratedMatchError(RuntimeError):
    """The inputs of the decision are not what it reads (a rule table that breaks its own rules, a row naming an entry in a shape it cannot read)."""


def rank(label: str) -> int:
    """The place of a label (S1 is 0): a smaller number is a stronger claim."""
    return _LABEL_RANK[label]


def worse(label: str, cap: str) -> str:
    """``label``, or ``cap`` when ``label`` is stronger than the cap (a cap at S3 turns S1 and S2 into S3)."""
    return cap if rank(label) < rank(cap) else label


# ---------------------------------------------------------------------------------------------------------------------
# The rule (TOOL_DEFAULTS["curated_match"])
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MatchRule:
    """``TOOL_DEFAULTS["curated_match"]`` checked, and the numbers it reads from elsewhere (T479's reference floor, T599's minimum of positioned pairs)."""

    rule_version: str
    s1_taxon_relations: frozenset[str]
    s1_min_reference_coverage: float
    s1_min_mean_identity: float
    s1_max_missing_backbone: int
    s1_max_missing_tailoring: int
    s1_min_abs_tau: float
    s1_own_strain_relations: frozenset[str]
    s1_own_strain_min_mean_identity: float
    s1_own_strain_requires_backbone_hit: bool
    s2_taxon_relations: frozenset[str]
    s2_min_reference_coverage: float
    s2_min_backbone_identity: float
    s2_max_missing_backbone: int
    s2_max_missing_tailoring: int
    s2_claim: str
    s3_min_backbone_identity: float
    s3_min_reference_coverage: float
    backbone_identity: str
    missing_counts_as_tailoring: frozenset[str]
    supercluster_min_mibig_partners: int
    supercluster_max_label: str
    supercluster_split: bool
    s4_listed_max: int
    min_reference_genes: int
    tau_min_pairs: int

    @classmethod
    def from_defaults(cls, section: Mapping[str, Any] | None = None) -> MatchRule:
        c = dict(TOOL_DEFAULTS["curated_match"] if section is None else section)

        def number(key: str, low: float = 0.0, high: float = 1.0) -> float:
            value = c[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"TOOL_DEFAULTS['curated_match']['{key}'] is {value!r}: a number from {low} to {high}")
            return float(value)

        def whole(key: str, low: int = 0) -> int:
            value = c[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < low:
                raise ValueError(f"TOOL_DEFAULTS['curated_match']['{key}'] is {value!r}: a whole number of at least {low}")
            return value

        def relations(key: str) -> frozenset[str]:
            value = c[key]
            if not isinstance(value, (list, tuple)) or not value or not set(value) <= set(taxrel.RELATIONS):
                raise ValueError(f"TOOL_DEFAULTS['curated_match']['{key}'] is {value!r}: a non-empty list of {', '.join(taxrel.RELATIONS)}")
            return frozenset(value)

        def switch(key: str) -> bool:
            value = c[key]
            if not isinstance(value, bool):
                raise ValueError(f"TOOL_DEFAULTS['curated_match']['{key}'] is {value!r}: true or false")
            return value

        def label(key: str) -> str:
            value = c[key]
            if value not in CURATED_MATCH_LABELS:
                raise ValueError(f"TOOL_DEFAULTS['curated_match']['{key}'] is {value!r}: one of {', '.join(CURATED_MATCH_LABELS)}")
            return str(value)

        claim = c["s2_claim"]
        if claim not in ("curated_analogue", "analog_of"):
            raise ValueError(f"TOOL_DEFAULTS['curated_match']['s2_claim'] is {claim!r}: curated_analogue (board decision 68 D-C2) or analog_of (the reversion it names)")
        identity = c["backbone_identity"]
        if identity not in ("min", "mean"):
            raise ValueError(f"TOOL_DEFAULTS['curated_match']['backbone_identity'] is {identity!r}: min or mean")
        counted = c["missing_counts_as_tailoring"]
        if not isinstance(counted, (list, tuple)) or not set(counted) <= {"tailoring", "unknown", "transport", "regulation"}:
            raise ValueError(f"TOOL_DEFAULTS['curated_match']['missing_counts_as_tailoring'] is {counted!r}: roles of tailoring, unknown, transport, regulation")
        reference_floor = TOOL_DEFAULTS["bgc_annotate"]["mibig_label_min_ref_genes"]  # T479's number, read and never retyped
        return cls(
            rule_version=str(c["rule_version"]),
            s1_taxon_relations=relations("s1_taxon_relations"),
            s1_min_reference_coverage=number("s1_min_reference_coverage"),
            s1_min_mean_identity=number("s1_min_mean_identity"),
            s1_max_missing_backbone=whole("s1_max_missing_backbone"),
            s1_max_missing_tailoring=whole("s1_max_missing_tailoring"),
            s1_min_abs_tau=number("s1_min_abs_tau"),
            s1_own_strain_relations=relations("s1_own_strain_relations"),
            s1_own_strain_min_mean_identity=number("s1_own_strain_min_mean_identity"),
            s1_own_strain_requires_backbone_hit=switch("s1_own_strain_requires_backbone_hit"),
            s2_taxon_relations=relations("s2_taxon_relations"),
            s2_min_reference_coverage=number("s2_min_reference_coverage"),
            s2_min_backbone_identity=number("s2_min_backbone_identity"),
            s2_max_missing_backbone=whole("s2_max_missing_backbone"),
            s2_max_missing_tailoring=whole("s2_max_missing_tailoring"),
            s2_claim=str(claim),
            s3_min_backbone_identity=number("s3_min_backbone_identity"),
            s3_min_reference_coverage=number("s3_min_reference_coverage"),
            backbone_identity=str(identity),
            missing_counts_as_tailoring=frozenset(counted),
            supercluster_min_mibig_partners=whole("supercluster_min_mibig_partners", 2),
            supercluster_max_label=label("supercluster_max_label"),
            supercluster_split=switch("supercluster_split"),
            s4_listed_max=whole("s4_listed_max"),
            min_reference_genes=int(reference_floor),
            tau_min_pairs=min_pairs(),
        )

    def as_record(self) -> dict[str, Any]:
        """The rule as the annotator's summary and its cache key record it (every number, so a record can be re-judged from its summary)."""
        return {
            "method": MATCH_METHOD,
            "rule_version": self.rule_version,
            "labels": dict(CURATED_MATCH_LABEL_NAMES),
            "s1": {
                "taxon_relations": sorted(self.s1_taxon_relations),
                "min_reference_coverage": self.s1_min_reference_coverage,
                "min_mean_identity": self.s1_min_mean_identity,
                "max_missing_backbone": self.s1_max_missing_backbone,
                "max_missing_tailoring": self.s1_max_missing_tailoring,
                "min_abs_tau": self.s1_min_abs_tau,
                "tau_applies_from_positioned_pairs": self.tau_min_pairs,
                # T737: the own-strain rule, which labels S1 an entry of the genome's own strain whose matched genes are near-identical
                "own_strain": {
                    "taxon_relations": sorted(self.s1_own_strain_relations),
                    "min_mean_identity": self.s1_own_strain_min_mean_identity,
                    "requires_backbone_hit": self.s1_own_strain_requires_backbone_hit,
                    "waives": list(OWN_STRAIN_WAIVES),
                    "keeps": ["reference_genes_below_minimum", *(["backbone_not_matched"] if self.s1_own_strain_requires_backbone_hit else [])],
                },
            },
            "s2": {
                "taxon_relations": sorted(self.s2_taxon_relations),
                "min_reference_coverage": self.s2_min_reference_coverage,
                "min_backbone_identity": self.s2_min_backbone_identity,
                "max_missing_backbone": self.s2_max_missing_backbone,
                "max_missing_tailoring": self.s2_max_missing_tailoring,
                "claim": self.s2_claim,
            },
            "s3": {"min_backbone_identity": self.s3_min_backbone_identity, "min_reference_coverage": self.s3_min_reference_coverage},
            "backbone_identity": self.backbone_identity,
            "min_reference_genes": self.min_reference_genes,
            "missing_counts_as_tailoring": sorted(self.missing_counts_as_tailoring),
            "supercluster": {
                "min_mibig_partners": self.supercluster_min_mibig_partners,
                "max_label": self.supercluster_max_label,
                # T750: the cut along the MIBiG entries; the cap applies to what is not cut
                "split_along_mibig_entries": self.supercluster_split,
                "split_basis": SPLIT_BASIS,
                "split_keeps": ["reference_genes_below_minimum", "backbone_not_matched"],
            },
            "s4_listed_max": self.s4_listed_max,
            "locus_evidence_and_quality": "recorded and shown, never change the label (board decision 68 D-C7)",
            "retired_entries": "never decide a label (board decision 68 D-C3)",
        }


# ---------------------------------------------------------------------------------------------------------------------
# Gene roles of the reference
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NameRule:
    id: str
    role: str
    pattern: re.Pattern[str]
    description: str = ""
    examples: tuple[str, ...] = ()
    counter_examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class RoleRules:
    """``resources/curated_match/reference_gene_roles.yaml``: how a gene of a curated reference gets its role (see the file)."""

    version: str
    curation_status: str
    roles: tuple[str, ...]
    precedence: tuple[str, ...]
    function_categories: Mapping[str, str]
    module_genes_role: str
    class_synthases_role: str
    name_rules: tuple[NameRule, ...]
    sha256: str

    @classmethod
    def load(cls, path: Path | None = None) -> RoleRules:
        import hashlib
        from importlib import resources

        target = Path(path) if path else Path(str(resources.files("funsuite_bgc_np") / "resources" / "curated_match" / ROLES_FILE))
        raw = target.read_bytes()
        data = yaml.safe_load(raw)
        roles = tuple(data["roles"])
        for key in ("precedence",):
            if not set(data[key]) <= set(roles):
                raise CuratedMatchError(f"{ROLES_FILE}: {key} names a role that is not in roles")
        categories = dict(data["mibig_function_categories"])
        if not set(categories.values()) <= set(roles):
            raise CuratedMatchError(f"{ROLES_FILE}: mibig_function_categories maps to a role that is not in roles")
        biosynthesis = data["mibig_biosynthesis"]
        if not {biosynthesis["module_genes"], biosynthesis["class_synthases"]} <= set(roles):
            raise CuratedMatchError(f"{ROLES_FILE}: mibig_biosynthesis names a role that is not in roles")
        rules = []
        for item in data["name_keywords"]:
            if item["role"] not in roles:
                raise CuratedMatchError(f"{ROLES_FILE}: the rule {item['id']!r} names a role that is not in roles")
            rules.append(
                NameRule(
                    item["id"],
                    item["role"],
                    re.compile(item["pattern"], re.IGNORECASE),
                    " ".join(str(item.get("description", "")).split()),
                    tuple(item.get("examples") or ()),
                    tuple(item.get("counter_examples") or ()),
                )
            )
        if len({rule.id for rule in rules}) != len(rules):
            raise CuratedMatchError(f"{ROLES_FILE} lists a rule id twice")
        if data.get("method") != ROLE_METHOD:
            raise CuratedMatchError(f"{ROLES_FILE}: method is {data.get('method')!r}, not {ROLE_METHOD}")
        return cls(
            str(data["version"]),
            str(data["curation_status"]),
            roles,
            tuple(data["precedence"]),
            categories,
            str(biosynthesis["module_genes"]),
            str(biosynthesis["class_synthases"]),
            tuple(rules),
            hashlib.sha256(raw).hexdigest(),
        )

    def of_name(self, *texts: str | None) -> tuple[str, str | None]:
        """``(role, rule id)`` of the first text a keyword rule matches (a text is tried whole, in the order given: a product, then a name); ``("unknown", None)`` when none does."""
        for text in texts:
            if not text or not text.strip():
                continue
            for rule in self.name_rules:
                if rule.pattern.search(text):
                    return rule.role, rule.id
        return "unknown", None

    def of_categories(self, categories: Iterable[str]) -> tuple[str, str] | None:
        """``(role, category)`` from MIBiG's function categories of a gene: the first role of ``precedence`` it has; ``None`` when no category is mapped."""
        mapped = [(self.function_categories[name], name) for name in categories if name in self.function_categories]
        for role in self.precedence:
            for found, name in mapped:
                if found == role:
                    return found, name
        return None

    def record(self) -> dict[str, Any]:
        return {
            "method": ROLE_METHOD,
            "version": self.version,
            "curation_status": self.curation_status,
            "sha256": self.sha256,
            "name_rules": [rule.id for rule in self.name_rules],
        }


def gene_roles_version() -> str:
    """The version of the gene-role table (``resources/curated_match/reference_gene_roles.yaml``), for the job's parameter record."""
    return RoleRules.load().version


def _bare_protein(protein_id: str) -> str:
    """``AAW03299.1`` of ``BGC0003307:AAW03299.1`` (MIBiG's reference ids carry the entry)."""
    return protein_id.partition(":")[2] or protein_id


def mibig_gene_roles(entry: MibigEntry, rules: RoleRules) -> list[CuratedReferenceGene]:
    """The genes of a MIBiG entry (its proteins in the reference table, in the entry's order) with their roles: MIBiG's function category, else the biosynthesis section's genes, else the
    curated name (``product``, then the gene's ``name``), else ``unknown``."""
    annotations = {a.id: a for a in entry.gene_annotations}
    module_genes = {str(g) for module in entry.biosynthesis.modules for g in (module.get("genes") or [])}
    synthases = {str(g) for cls in entry.biosynthesis.classes for g in (cls.get("synthases") or [])}
    genes: list[CuratedReferenceGene] = []
    for order, protein in enumerate(entry.proteins, start=1):
        bare = _bare_protein(protein)
        annotation = annotations.get(bare)
        name = (annotation.product or annotation.name) if annotation is not None else None
        role: str | None = None
        basis = "none"
        rule: str | None = None
        if annotation is not None:
            found = rules.of_categories(f.name for f in annotation.functions)
            if found is not None:
                role, rule = found
                basis = "mibig_function"
        if role is None and bare in module_genes:
            role, basis, rule = rules.module_genes_role, "mibig_biosynthesis", "biosynthesis.modules.genes"
        if role is None and bare in synthases:
            role, basis, rule = rules.class_synthases_role, "mibig_biosynthesis", "biosynthesis.classes.synthases"
        if role is None:
            role, found_rule = rules.of_name(annotation.product if annotation is not None else None, annotation.name if annotation is not None else None)
            basis, rule = ("name_keyword", found_rule) if found_rule else ("none", None)
        genes.append(CuratedReferenceGene(reference=protein, name=name, role=role, role_basis=basis, rule=rule, order=order, searchable=True))  # type: ignore[arg-type]
    return genes


def funbgcs_gene_roles(cluster: FunbgcsCluster, rules: RoleRules) -> list[CuratedReferenceGene]:
    """The genes of a FunBGCs entry (``proteins.csv``'s protein names are descriptive: "nonribosomal peptide synthetase GliP") with their roles from the curated protein name."""
    genes: list[CuratedReferenceGene] = []
    for gene in cluster.genes:
        role, rule = rules.of_name(gene.name, gene.genbank_product)
        genes.append(
            CuratedReferenceGene(
                reference=gene.prot_id,
                name=gene.name or gene.gene or gene.label,
                role=role,  # type: ignore[arg-type]
                role_basis="name_keyword" if rule else "none",
                rule=rule,
                order=gene.order,
                searchable=gene.sequence_key is not None,
            )
        )
    return genes


# ---------------------------------------------------------------------------------------------------------------------
# The curated catalog (the tables of ``funsuite setup --tools curated_bgc``)
# ---------------------------------------------------------------------------------------------------------------------


class _LazyEntries(Mapping[str, MibigEntry]):
    """The entries of ``mibig_entries.jsonl`` by accession, read as JSON once and turned into :class:`MibigEntry` only for the entries a run asks for (3,173 entries, 6 MB)."""

    def __init__(self, raw: Mapping[str, Mapping[str, Any]]) -> None:
        self._raw = raw
        self._built: dict[str, MibigEntry] = {}

    def __getitem__(self, accession: str) -> MibigEntry:
        if accession not in self._built:
            self._built[accession] = MibigEntry.from_dict(dict(self._raw[accession]))
        return self._built[accession]

    def __iter__(self):
        return iter(self._raw)

    def __len__(self) -> int:
        return len(self._raw)


@dataclass
class ReferenceCatalog:
    """The curated tables a decision reads: the MIBiG entries, the FunBGCs entries, the crosswalk between them, T597's compound table, the gene-role rules and T597's name rules.

    ``provenance`` is what the run records of the tables (the manifest's versions and the files' sha256). Built by :func:`load_catalog`; a test builds its own from synthetic entries."""

    mibig: Mapping[str, MibigEntry]
    funbgcs: Mapping[str, FunbgcsCluster]
    crosswalk: Sequence[CrosswalkRow]
    compounds: Mapping[str, CuratedCompound]
    roles: RoleRules
    names: NameRules
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._by_funbgcs = crosswalk_partners(list(self.crosswalk))
        self._by_mibig: dict[str, list[CrosswalkRow]] = defaultdict(list)
        for row in self.crosswalk:
            self._by_mibig[row.mibig_entry].append(row)
        self._compounds_by_source: dict[str, list[CuratedCompound]] = defaultdict(list)
        for compound in self.compounds.values():
            for source in compound.sources:
                self._compounds_by_source[source].append(compound)
        self._gene_cache: dict[tuple[str, str], list[CuratedReferenceGene]] = {}

    def partners_of_funbgcs(self, fbgc_id: str) -> list[CrosswalkRow]:
        return list(self._by_funbgcs.get(fbgc_id, ()))

    def locus_partners_of_funbgcs(self, fbgc_id: str) -> list[CrosswalkRow]:
        """The crosswalk rows that put ``fbgc_id`` at the same locus as an ACTIVE MIBiG entry (``same_locus`` or ``overlapping_locus``), best first. A retired entry's rows (T609) are a
        dictionary and corroboration only (board decision 68, D-C3): they never attach a record, never make a supercluster and never decide a label."""
        return [row for row in self.partners_of_funbgcs(fbgc_id) if row.relation in LOCUS_RELATIONS and row.mibig_status == STATUS_ACTIVE]

    def reference_genes(self, source: str, accession: str) -> list[CuratedReferenceGene] | None:
        """The genes of an entry with their roles, in the entry's order; ``None`` for an entry the table does not hold."""
        key = (source, accession)
        if key not in self._gene_cache:
            if source == "mibig":
                entry = self.mibig.get(accession)
                found = mibig_gene_roles(entry, self.roles) if entry is not None else None
            else:
                cluster = self.funbgcs.get(accession)
                found = funbgcs_gene_roles(cluster, self.roles) if cluster is not None else None
            if found is None:
                return None
            self._gene_cache[key] = found
        return list(self._gene_cache[key])

    def compounds_of(self, source: str, accession: str) -> list[CuratedCompound]:
        """The compounds an entry names (T597): MIBiG's through ``mibig:<acc>`` and ``mibig_retired:<acc>`` (``sources`` of the compound row), FunBGCs' through ``funbgcs:<id>``."""
        wanted = [f"funbgcs:{accession}"] if source == "funbgcs" else [f"mibig:{accession}", f"mibig_retired:{accession}"]
        seen: dict[str, CuratedCompound] = {}
        for tag in wanted:
            for compound in self._compounds_by_source.get(tag, ()):
                seen.setdefault(compound.compound_key, compound)
        return [seen[key] for key in sorted(seen)]


def load_catalog(root: Path | None = None) -> ReferenceCatalog:
    """The curated tables of ``funsuite setup --tools curated_bgc`` (a missing table is :class:`~funsuite_bgc_np.curated_bgc.CuratedBgcNotInstalled` naming the setup command: the
    pre-flight asks for it first, nothing is built or downloaded here) with the gene-role and name rules."""
    raw = read_mibig_entry_index(root)
    try:
        manifest = load_manifest(root)
    except Exception:  # the pre-flight's finding; the run records what it could not read
        manifest = {}
    outputs = manifest.get("outputs") or {}
    sources = manifest.get("sources") or {}
    provenance = {
        "manifest": "manifest.json" if manifest else None,
        "builder_version": manifest.get("builder_version"),
        "schema_version": manifest.get("schema_version"),
        "sha256": {name: (outputs.get(name) or {}).get("sha256") for name in ("mibig_entries.jsonl", "funbgcs_clusters.jsonl", "crosswalk.tsv", "compounds.tsv")},
        "mibig_release": ((sources.get("mibig") or {}).get("release")),
        "funbgcs_data_repository_commit": ((sources.get("funbgcs") or {}).get("data_repo") or {}).get("commit"),
    }
    return ReferenceCatalog(
        mibig=_LazyEntries(raw),
        funbgcs=load_funbgcs_clusters(root),
        crosswalk=load_crosswalk(root),
        compounds=load_compounds(root),
        roles=RoleRules.load(),
        names=NameRules.load(),
        provenance=provenance,
    )


# ---------------------------------------------------------------------------------------------------------------------
# The taxon relation of an entry's organism (NCBI taxids only)
# ---------------------------------------------------------------------------------------------------------------------


class TaxonRelations(Protocol):
    """What the decision asks of the taxonomy: the relation of an entry's organism, by NCBI taxid, to the genome."""

    def relation(self, taxid: int | None, name: str | None) -> CuratedMatchTaxon: ...


@dataclass
class TaxonomyRelations:
    """:class:`TaxonRelations` over the pinned NCBI taxonomy (T437, :class:`~funsuite_bgc_np.taxon_relation.RelationContext`). A taxid the entry does not record, or that does not resolve in
    the taxonomy, or a genome with no taxon, is ``not_assessed`` with the reason: a name never stands in for it."""

    context: taxrel.RelationContext

    def relation(self, taxid: int | None, name: str | None) -> CuratedMatchTaxon:
        if taxid is None:
            return CuratedMatchTaxon(taxid=None, name=name, relation=NOT_ASSESSED, relation_name=NOT_ASSESSED, basis="entry_records_no_taxid", non_independent=None)
        reference = self.context.resolver.from_taxid(taxid)
        found = taxrel.relate(self.context.sample, reference, self.context.rules, self.context.resolver.synonyms)
        return CuratedMatchTaxon(
            taxid=taxid,
            name=reference.name or name,
            relation=found.code,
            relation_name=found.name,
            basis=found.basis,
            non_independent=found.non_independent if found.code != NOT_ASSESSED else None,
        )


# ---------------------------------------------------------------------------------------------------------------------
# What the rows give: the judged entries of a BGC
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MatchedPair:
    """A gene of the BGC and the reference gene the one-to-one matching paired it with; ``identity`` is a fraction (0 to 1)."""

    query: str
    reference: str
    identity: float | None


@dataclass(frozen=True)
class EntryCandidate:
    """One (BGC, entry) row of ``reference_homology`` as the decision reads it."""

    source: str
    accession: str
    evidence_id: str
    entry_label: str | None
    release: str | None
    reference_genes: int | None
    pairs: tuple[MatchedPair, ...]
    collinearity: Mapping[str, Any] | None
    t479_label_eligible: bool | str | None
    rank: int | None
    row_taxid: int | None
    unmatched: tuple[str, ...] = ()
    #: The entry's biosynthetic classes as the row records them (T510, ``entry_class``: MIBiG's ``biosynthesis.classes[].class``); ``()``: the row records none (a FunBGCs entry, or a row written before T510).
    entry_classes: tuple[str, ...] = ()
    #: T750: a FunBGCs row's pairs in the shared synteny pair schema (T599: the BGC's gene and the entry's gene with its place), kept so that a part of a supercluster entry has an order of its own.
    pair_records: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True)
class KcbHit:
    """A ``mibig_hit`` row (KnownClusterBlast, T479): kept to corroborate a MIBiG entry and to give it the order of its pairs (positions in the reference cluster's own frame, T599)."""

    accession: str
    bare_accession: str
    evidence_id: str
    label_eligible: bool | str | None
    similarity_one_to_one: int | None
    collinearity: Mapping[str, Any] | None
    pairs: tuple[Mapping[str, Any], ...]
    release: str | None


def _fraction(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _classes(value: Any) -> tuple[str, ...]:
    """The entry classes a ``mibig_entry_similarity`` row records (a list, or one string), ``()`` when it records none."""
    if isinstance(value, str):
        return (value,) if value else ()
    return tuple(str(item) for item in value) if isinstance(value, (list, tuple)) else ()


def _taxid(value: Any) -> int | None:
    try:
        return int(str(value)) if value not in (None, "") else None
    except ValueError:
        return None


def _get(row: Any, name: str) -> Any:
    return row.get(name) if isinstance(row, Mapping) else getattr(row, name, None)


def _percent_as_fraction(value: Any) -> float | None:
    """A percent identity of the one pair schema (0 to 100) as the fraction the decision reads (T615)."""
    number = _fraction(value)
    return None if number is None else number / 100.0


def entry_candidates(rows: Iterable[Any]) -> list[EntryCandidate]:
    """The entry rows of a BGC (``mibig_entry_similarity``, ``funbgcs_entry_similarity``) as candidates; every other row is left to :func:`kcb_hits`."""
    found: list[EntryCandidate] = []
    for row in rows:
        kind = _get(row, "feature_type")
        q = _get(row, "qualifiers") or {}
        if kind == MIBIG_ENTRY_ROWS:
            # T615: a row written since the one pair schema has ``source_locus`` / ``target_id`` and an identity in percent; one written by T480 has
            # ``locus_tag`` / ``reference`` and a fraction: both are read, never converted in the report
            pairs = tuple(
                MatchedPair(str(p["source_locus"]), str(p["target_id"]), _percent_as_fraction(p.get("identity")))
                if "source_locus" in p
                else MatchedPair(str(p["locus_tag"]), str(p["reference"]), _fraction(p.get("identity")))
                for p in q.get("pairs") or []
                if (p.get("source_locus") and p.get("target_id")) or (p.get("locus_tag") and p.get("reference"))
            )
            found.append(
                EntryCandidate(
                    source="mibig",
                    accession=str(q.get("mibig_accession") or ""),
                    evidence_id=str(_get(row, "evidence_id")),
                    entry_label=_get(row, "feature_label"),
                    release=_get(row, "db_version"),
                    reference_genes=_integer(q.get("ref_genes_total")),
                    pairs=pairs,
                    collinearity=q.get("collinearity") if isinstance(q.get("collinearity"), Mapping) else None,
                    t479_label_eligible=q.get("label_eligible"),
                    rank=_integer(q.get("rank")),
                    row_taxid=_taxid(q.get("entry_taxid") if q.get("entry_taxid") is not None else q.get("entry_taxon_id")),
                    entry_classes=_classes(q.get("entry_class")),
                )
            )
        elif kind == FUNBGCS_ENTRY_ROWS:
            pairs = tuple(
                MatchedPair(
                    str(p["source_locus"]),
                    str(p.get("target_id") or p["target_locus"]),
                    (_fraction(p.get("identity")) / 100.0) if _fraction(p.get("identity")) is not None else None,
                )
                for p in q.get("pairs") or []
                if p.get("source_locus") and (p.get("target_id") or p.get("target_locus"))
            )
            found.append(
                EntryCandidate(
                    source="funbgcs",
                    accession=str(q.get("funbgcs_accession") or ""),
                    evidence_id=str(_get(row, "evidence_id")),
                    entry_label=_get(row, "feature_label"),
                    release=_get(row, "db_version"),
                    reference_genes=_integer(q.get("ref_genes_total")),
                    pairs=pairs,
                    collinearity=q.get("collinearity") if isinstance(q.get("collinearity"), Mapping) else None,
                    t479_label_eligible=q.get("label_eligible"),
                    rank=_integer(q.get("rank")),
                    row_taxid=_taxid(q.get("entry_taxid_genbank_current") if q.get("entry_taxid_genbank_current") is not None else q.get("entry_taxid_genbank")),
                    unmatched=tuple(str(g.get("reference")) for g in q.get("ref_genes_unmatched") or [] if isinstance(g, Mapping) and g.get("reference")),
                    pair_records=tuple(p for p in q.get("pairs") or [] if isinstance(p, Mapping) and p.get("source_locus") and (p.get("target_id") or p.get("target_locus"))),
                )
            )
    return [candidate for candidate in found if candidate.accession]


def kcb_hits(rows: Iterable[Any]) -> list[KcbHit]:
    """The KnownClusterBlast hits of a BGC (``mibig_hit`` rows), by bare accession (the version suffix ``.5`` of ``BGC0000355.5`` taken off)."""
    hits: list[KcbHit] = []
    for row in rows:
        if _get(row, "feature_type") != KCB_ROWS:
            continue
        q = _get(row, "qualifiers") or {}
        accession = str(q.get("accession") or "")
        if not accession:
            continue
        hits.append(
            KcbHit(
                accession=accession,
                bare_accession=accession.partition(".")[0],
                evidence_id=str(_get(row, "evidence_id")),
                label_eligible=q.get("label_eligible"),
                similarity_one_to_one=_integer(q.get("similarity_one_to_one")),
                collinearity=q.get("collinearity") if isinstance(q.get("collinearity"), Mapping) else None,
                pairs=tuple(p for p in q.get("synteny_genes") or [] if isinstance(p, Mapping)),
                release=_get(row, "db_version"),
            )
        )
    return hits


# ---------------------------------------------------------------------------------------------------------------------
# The label
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Measures:
    """What the label rule reads of one source's match (all of it recorded in the source record)."""

    reference_genes: int
    coverage: float | None
    mean_identity: float | None
    taxon_relation: str
    backbone_hit: bool
    backbone_missing: int
    backbone_identity: float | None
    missing_tailoring: int
    abs_tau: float | None
    cap: str | None = None
    reference_list_complete: bool = True
    #: T510: a RiPP reference whose backbone (its precursor) no gene of the BGC paired: ``backbone_not_matched`` is waived, as T479 waives its core-gene check (``ripp_core_rule_exempt``).
    backbone_exempt: bool = False


#: ``label_basis`` of a source record: the ordinary thresholds labelled it, or the own-strain rule (T737) did.
BASIS_THRESHOLDS = "thresholds"
BASIS_OWN_STRAIN = "own_strain_near_identical"
#: The S1 checks the own-strain rule waives (the checks that make a match of ANOTHER strain a claim about the same cluster): ``taxon_relation`` and ``mean_identity`` are replaced by the rule's own
#: relations and floor, the rest are not asked.
OWN_STRAIN_WAIVES = ("taxon_relation", "reference_coverage", "mean_identity", "backbone_missing", "tailoring_missing", "collinearity", "reference_gene_list_incomplete")


@dataclass(frozen=True)
class LabelDecision:
    """What :func:`decide_label` found: the ``label``, the checks each of S1 to S3 failed (``failed``, :func:`label_of`'s), which rule labelled it (``basis``) and, for the own-strain rule, the S1
    checks the thresholds would have failed and the rule waived (``waived``, in the checks' own words)."""

    label: str
    failed: dict[str, list[str]]
    basis: str = BASIS_THRESHOLDS
    waived: tuple[str, ...] = ()


def label_of(m: Measures, rule: MatchRule) -> tuple[str, dict[str, list[str]]]:
    """``(label, label_failed)`` of a match, :func:`decide_label` without the rule that labelled it: the strongest of S1 to S3 whose every check holds, else S4; ``label_failed`` lists, for S1, S2 and S3, the checks that did not hold (the
    reason a better label was not reached: ``taxon_relation``, ``reference_coverage``, ``mean_identity``, ``backbone_missing``, ``tailoring_missing``, ``collinearity``, ``backbone_identity``,
    ``backbone_not_matched``, ``reference_genes_below_minimum``, ``reference_gene_list_incomplete``). A cap (``Measures.cap``: a supercluster reference, a taxon that is not assessed)
    lowers the label to the cap and is listed under ``cap``."""
    decision = decide_label(m, rule)
    return decision.label, decision.failed


def decide_label(m: Measures, rule: MatchRule) -> LabelDecision:
    """The label of a match and the rule that gave it (T737, the user's rule of 2026-11-07, board decision 83).

    **The thresholds** (S1 to S4) are as :func:`label_of` says. **The own-strain rule**: an entry of the genome's own strain (``rule.s1_own_strain_relations``: R0, R1) whose matched genes are
    near-identical (a mean identity over its matched pairs of at least ``rule.s1_own_strain_min_mean_identity``) is S1 whatever the coverage, the missing genes and the gene order: the entry's genes
    are the genome's genes, so the identity says it is the same locus, and the paralog guard is the mean over THAT entry's pairs. It keeps the two checks every label from S1 to S3 needs (a reference
    of at least the floor's genes; a matched backbone, unless ``rule.s1_own_strain_requires_backbone_hit`` is off or the RiPP exemption holds) and the cap of a supercluster reference. Where the
    thresholds already give S1 the thresholds labelled it; ``waived`` is what the own-strain rule did not ask (the S1 checks the thresholds failed, less the two it keeps)."""
    failed: dict[str, list[str]] = {}
    # what every label from S1 to S3 needs: a reference of at least the floor's genes (T479) and a matched backbone (decision 56: a hit propagates only when the backbone is hit)
    common: list[str] = []
    if m.reference_genes < rule.min_reference_genes:
        common.append("reference_genes_below_minimum")
    if not m.backbone_hit and not m.backbone_exempt:
        common.append("backbone_not_matched")
    s1 = list(common)
    if m.taxon_relation not in rule.s1_taxon_relations:
        s1.append("taxon_relation")
    if m.coverage is None or m.coverage < rule.s1_min_reference_coverage:
        s1.append("reference_coverage")
    if m.mean_identity is None or m.mean_identity < rule.s1_min_mean_identity:
        s1.append("mean_identity")
    if m.backbone_missing > rule.s1_max_missing_backbone:
        s1.append("backbone_missing")
    if m.missing_tailoring > rule.s1_max_missing_tailoring:
        s1.append("tailoring_missing")
    if m.abs_tau is not None and m.abs_tau < rule.s1_min_abs_tau:
        s1.append("collinearity")
    if not m.reference_list_complete:
        s1.append("reference_gene_list_incomplete")
    s2 = list(common)
    if m.taxon_relation not in rule.s2_taxon_relations:
        s2.append("taxon_relation")
    if m.coverage is None or m.coverage < rule.s2_min_reference_coverage:
        s2.append("reference_coverage")
    if m.backbone_identity is None or m.backbone_identity < rule.s2_min_backbone_identity:
        s2.append("backbone_identity")
    if m.backbone_missing > rule.s2_max_missing_backbone:
        s2.append("backbone_missing")
    if m.missing_tailoring > rule.s2_max_missing_tailoring:
        s2.append("tailoring_missing")
    if not m.reference_list_complete:
        s2.append("reference_gene_list_incomplete")
    s3 = list(common)
    if not ((m.backbone_identity is not None and m.backbone_identity >= rule.s3_min_backbone_identity) or (m.coverage is not None and m.coverage >= rule.s3_min_reference_coverage)):
        s3.append("backbone_identity_and_reference_coverage")
    for name, reasons in (("S1", s1), ("S2", s2), ("S3", s3)):
        if reasons:
            failed[name] = reasons
    label = "S1" if not s1 else "S2" if not s2 else "S3" if not s3 else "S4"
    basis, waived = BASIS_THRESHOLDS, ()
    if s1:
        own = [check for check in common if check != "backbone_not_matched" or rule.s1_own_strain_requires_backbone_hit]
        if m.taxon_relation not in rule.s1_own_strain_relations:
            own.append("taxon_relation")
        if m.mean_identity is None or m.mean_identity < rule.s1_own_strain_min_mean_identity:
            own.append("mean_identity")
        if not own:
            label, basis, waived = "S1", BASIS_OWN_STRAIN, tuple(check for check in s1 if check not in common)
            failed.pop("S1", None)  # S1 is reached: nothing stopped it
    if m.cap is not None and rank(label) < rank(m.cap):
        failed["cap"] = [f"the label is capped at {m.cap}"]
        label, basis, waived = m.cap, BASIS_THRESHOLDS, ()
    return LabelDecision(label, failed, basis, waived)


# ---------------------------------------------------------------------------------------------------------------------
# Judging one source's entry
# ---------------------------------------------------------------------------------------------------------------------


def is_joined_name(name: str | None, names: NameRules) -> bool:
    """Whether a metabolite name joins several compounds ("fumagillin/pseurotin": T597's ``slash_separated`` and ``several_compounds`` rules)."""
    if not name:
        return False
    rule = names.match(name)
    return rule is not None and rule.id in JOINED_NAME_RULES


def supercluster_of(catalog: ReferenceCatalog, rule: MatchRule, fbgc_id: str) -> dict[str, Any] | None:
    """Why a FunBGCs entry is a supercluster reference, or ``None``: the crosswalk shows it at the locus of at least ``supercluster_min_mibig_partners`` MIBiG entries (the finer
    entries decide), or no MIBiG entry covers it and its metabolite name joins several compounds."""
    partners = catalog.locus_partners_of_funbgcs(fbgc_id)
    entries = sorted({row.mibig_entry for row in partners})
    if len(entries) >= rule.supercluster_min_mibig_partners:
        return {"reason": SUPERCLUSTER_CROSSWALK, "mibig_entries": entries, "max_label": rule.supercluster_max_label}
    cluster = catalog.funbgcs.get(fbgc_id)
    if not entries and cluster is not None and is_joined_name(cluster.metabolite or cluster.representative_metabolite, catalog.names):
        return {"reason": SUPERCLUSTER_NAME, "name": cluster.metabolite or cluster.representative_metabolite, "max_label": rule.supercluster_max_label}
    return None


@dataclass(frozen=True)
class SuperclusterPiece:
    """One piece of a supercluster FunBGCs entry as one BGC meets it (T750): ``candidate`` is the entry's row restricted to the piece's pairs, ``split`` what
    ``CuratedMatchSourceRecord.supercluster["split"]`` records (``state`` ``part``, ``remainder`` or ``not_split``, and why), ``foreign`` the entry's genes that the OTHER parts match
    (they are not this piece's missing genes)."""

    candidate: EntryCandidate
    split: dict[str, Any]
    foreign: frozenset[str] = frozenset()


def _pair_key(pair: MatchedPair) -> tuple[str, str]:
    return pair.query, pair.reference


def restricted(candidate: EntryCandidate, pairs: Sequence[MatchedPair]) -> EntryCandidate:
    """``candidate`` with only ``pairs`` (and the matching records of the shared pair schema)."""
    keep = {_pair_key(pair) for pair in pairs}
    records = tuple(r for r in candidate.pair_records if (str(r.get("source_locus")), str(r.get("target_id") or r.get("target_locus"))) in keep)
    return replace(candidate, pairs=tuple(pairs), pair_records=records)


def split_supercluster(candidate: EntryCandidate, supercluster: Mapping[str, Any], mibig: Mapping[str, EntryCandidate], rule: MatchRule) -> list[SuperclusterPiece]:
    """The pieces a supercluster FunBGCs entry is judged as in one BGC (T750; the user's rule of 2026-11-07, board decision 84): **cut along the MIBiG entries the crosswalk puts inside it**.

    A **part** is the entry's pairs whose gene of the BGC is also paired with a gene of ONE of those MIBiG entries (``mibig``: the BGC's judged MIBiG entries by accession), judged as its own
    reference with no cap and attached to that MIBiG entry's record. The parts are a PARTITION of the entry's pairs: a gene that pairs with several of those MIBiG entries (MIBiG describing one
    locus more than once, as it does the aflatoxin cluster) goes to the entry that pairs most of the entry's genes (then the accession), so such an entry is ONE part, the entry it is one cluster
    with, and not several clusters. The entry's pairs that no part holds are a **remainder** when
    there are at least ``rule.min_reference_genes`` of them (capped like the whole entry was: no MIBiG entry the crosswalk puts inside it pairs them, so their compound has none), else they are
    listed on the parts and judged by nobody. An entry that cannot be cut is ONE ``not_split`` piece, capped, with the reason: its name joins compounds no MIBiG entry covers, the cut is turned
    off (``rule.supercluster_split``), or none of its MIBiG entries pairs a gene of the BGC."""
    if supercluster.get("reason") != SUPERCLUSTER_CROSSWALK:
        return [SuperclusterPiece(candidate, {"state": SPLIT_NOT_SPLIT, "reason": "no MIBiG entry covers a compound of this entry, so it cannot be cut along MIBiG entries and stays capped"})]
    if not rule.supercluster_split:
        return [SuperclusterPiece(candidate, {"state": SPLIT_NOT_SPLIT, "reason": "cutting a supercluster along its MIBiG entries is turned off (TOOL_DEFAULTS['curated_match']['supercluster_split'])"})]
    partners = [str(entry) for entry in supercluster.get("mibig_entries") or []]
    reach: dict[str, list[MatchedPair]] = {}
    for entry in partners:
        held = mibig.get(entry)
        if held is not None:
            queries = {pair.query for pair in held.pairs}
            reach[entry] = [pair for pair in candidate.pairs if pair.query in queries]
    parts: list[tuple[str, list[MatchedPair]]] = []
    taken: set[tuple[str, str]] = set()
    for entry in sorted(reach, key=lambda e: (-len(reach[e]), e)):  # the MIBiG entry that pairs most of the entry's genes takes the genes it shares with the others
        pairs = [pair for pair in reach[entry] if _pair_key(pair) not in taken]
        if pairs:
            parts.append((entry, pairs))
            taken |= {_pair_key(pair) for pair in pairs}
    if not parts:
        return [
            SuperclusterPiece(
                candidate,
                {"state": SPLIT_NOT_SPLIT, "reason": f"none of the MIBiG entries the crosswalk puts inside it ({', '.join(partners)}) shares a paired gene of this cluster with the entry, so there is nothing to cut it along; it stays capped"},
            )
        ]
    claimed = {_pair_key(pair) for _, pairs in parts for pair in pairs}
    rest = [pair for pair in candidate.pairs if _pair_key(pair) not in claimed]
    outside = sorted({pair.reference for pair in rest})
    pieces: list[SuperclusterPiece] = []
    for entry, pairs in parts:
        mine = {pair.reference for pair in pairs}
        foreign = frozenset(pair.reference for _, other in parts for pair in other) - mine
        split = {
            "state": SPLIT_PART,
            "mibig_entry": entry,
            "mibig_entries": partners,
            "basis": SPLIT_BASIS,
            "pairs": len(pairs),
            "entry_genes_outside_parts": outside,
        }
        pieces.append(SuperclusterPiece(restricted(candidate, pairs), split, foreign))
    if len(rest) >= rule.min_reference_genes:
        why = (
            f"{len(rest)} genes of the entry are paired in this cluster and none of its MIBiG entries ({', '.join(partners)}) pairs them, so their compound has no MIBiG entry here: "
            f"they stay capped at {rule.supercluster_max_label}"
        )
        pieces.append(SuperclusterPiece(restricted(candidate, rest), {"state": SPLIT_REMAINDER, "reason": why, "mibig_entries": partners, "pairs": len(rest)}))
    return pieces


def _role_counts(genes: Iterable[CuratedReferenceGene]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for gene in genes:
        counts[gene.role] = counts.get(gene.role, 0) + 1
    return dict(sorted(counts.items()))


def _identity(values: Sequence[float], how: str) -> float | None:
    if not values:
        return None
    return min(values) if how == "min" else sum(values) / len(values)


def curated_facts(source: str, accession: str, catalog: ReferenceCatalog) -> dict[str, Any]:
    """What the curated table records of an entry, recorded and shown and never used to decide (D-C7)."""
    if source == "mibig":
        entry = catalog.mibig.get(accession)
        if entry is None:
            return {}
        methods = sorted({e.method for locus in entry.loci for e in locus.evidence if e.method})
        return {
            "quality": entry.quality,
            "quality_note": "MIBiG records 'questionable' for every fungal entry: it carries no information for fungi",
            "completeness": entry.completeness,
            "locus_evidence_methods": methods,
            "locus_evidence_recorded": bool(methods),
            "retirement_reasons": list(entry.retirement_reasons),
            "organism": entry.taxon.name,
            "mibig_entry_version": entry.version,
        }
    cluster = catalog.funbgcs.get(accession)
    if cluster is None:
        return {}
    return {
        "organism": cluster.organism,
        "taxid_genbank": cluster.taxid,
        "pmid": cluster.pmid,
        "doi": cluster.doi,
        "position_basis": cluster.position_basis,
    }


@dataclass(frozen=True)
class Judged:
    """A source record and the candidate it was made from (the consolidation needs both)."""

    record: CuratedMatchSourceRecord
    candidate: EntryCandidate


def judge_source(
    candidate: EntryCandidate,
    *,
    bgc: BgcInput,
    catalog: ReferenceCatalog,
    rule: MatchRule,
    relations: TaxonRelations,
    kcb: Sequence[KcbHit] = (),
    split: Mapping[str, Any] | None = None,
    foreign: frozenset[str] = frozenset(),
) -> Judged:
    """The :class:`CuratedMatchSourceRecord` of one entry: its status, taxon, coverage, identity, backbone, missing genes with roles, order, and the label it earns alone.

    ``split`` (T750) is what :func:`split_supercluster` decided of a supercluster entry (``state`` ``part``, ``remainder`` or ``not_split``), written into ``supercluster["split"]``; a **part** is judged as
    its own reference with no cap, over the contiguous sub-span of the entry's genes that its pairs reach less the genes in ``foreign`` (the genes the entry's other parts match: they are not
    this part's missing genes), with an order made from the part's own pairs. Without ``split`` a supercluster entry is judged whole on its sub-span and capped, as before T750."""
    source, accession = candidate.source, candidate.accession
    state = (split or {}).get("state")
    genes = catalog.reference_genes(source, accession)
    status, decides, not_deciding = _entry_status(source, accession, catalog)
    listed = genes if genes is not None else []
    by_reference = {gene.reference: gene for gene in listed}
    matched_references = {pair.reference for pair in candidate.pairs}
    matched_genes = [by_reference.get(pair.reference) for pair in candidate.pairs]
    # the genes judged: the whole entry, or for a supercluster reference the contiguous sub-span the BGC matches
    supercluster = supercluster_of(catalog, rule, accession) if source == "funbgcs" else None
    scope = listed
    note = None
    if supercluster is not None:
        orders = [gene.order for gene in matched_genes if gene is not None and gene.order is not None]
        if orders:
            low, high = min(orders), max(orders)
            scope = [gene for gene in listed if gene.order is not None and low <= gene.order <= high and gene.reference not in foreign]
            note = {"sub_span_orders": [low, high], "sub_span_genes": len(scope), "entry_genes": len(listed)}
        supercluster = {**supercluster, **(note or {"sub_span_orders": None})}
        if split is not None:
            supercluster["split"] = dict(split)
            if state == SPLIT_PART:
                supercluster["max_label"] = None  # a part is judged as its own reference: no cap applies
    total = len(scope) if supercluster is not None and scope else candidate.reference_genes
    list_complete = genes is not None and (supercluster is not None or candidate.reference_genes is None or len(listed) == candidate.reference_genes)
    scope_references = {gene.reference for gene in scope}
    in_scope_pairs = [pair for pair in candidate.pairs if supercluster is None or not scope or pair.reference in scope_references]
    matched_in_scope = {pair.reference for pair in in_scope_pairs}
    missing = [gene for gene in scope if gene.reference not in matched_references]
    assessable_missing = [gene for gene in missing if gene.searchable]
    unlisted = max(0, (total or 0) - len(matched_in_scope) - len(missing)) if not list_complete else 0
    identities = [pair.identity for pair in in_scope_pairs if pair.identity is not None]
    mean_identity = sum(identities) / len(identities) if identities else None
    coverage = (len(matched_in_scope) / total) if total else None

    # the backbone: the reference's own backbone genes by role; where it records none, the genes the BGC Mining tools call core and a pair reaches
    backbone_genes = [gene for gene in scope if gene.role == "backbone"]
    core = set(bgc.core_locus_tags)
    if backbone_genes:
        matched_backbone = [pair for pair in in_scope_pairs if by_reference.get(pair.reference) is not None and by_reference[pair.reference].role == "backbone"]
        basis = "reference_role"
        missing_backbone = sum(1 for gene in assessable_missing if gene.role == "backbone")
        hit = bool(matched_backbone)
    else:
        matched_backbone = [pair for pair in in_scope_pairs if pair.query in core]
        basis = "query_core_gene" if matched_backbone else "none"
        missing_backbone = 0 if matched_backbone else 1
        hit = bool(matched_backbone)
    # T510: T479's RiPP adaptation. The precursor of a fungal RiPP is a short peptide that a search rarely pairs, so a MIBiG entry of a ribosomal class whose backbone no pair reached is not
    # judged on it (not a miss, not a hit: `backbone.ripp_exempt`); every other check holds, and without a backbone identity S2 stays out of reach
    ripp_exempt = not hit and is_ripp_reference(candidate.entry_classes)
    if ripp_exempt:
        missing_backbone = 0
    backbone_identities = [pair.identity for pair in matched_backbone if pair.identity is not None]
    backbone = CuratedMatchBackbone(
        basis=basis,  # type: ignore[arg-type]
        reference_genes=len(backbone_genes),
        matched=len(matched_backbone),
        missing=missing_backbone,
        hit=hit,
        ripp_exempt=ripp_exempt,
        identity_min=min(backbone_identities) if backbone_identities else None,
        identity_mean=(sum(backbone_identities) / len(backbone_identities)) if backbone_identities else None,
    )
    missing_tailoring = sum(1 for gene in assessable_missing if gene.role in rule.missing_counts_as_tailoring and gene.role != "backbone")

    # the order of the match: FunBGCs' own pairs, else KnownClusterBlast's for the same MIBiG entry
    query_genes = [(tag, (bgc.gene_coordinates.get(tag) or (None, None, None))[2]) for tag in bgc.locus_tags]
    order_record: Mapping[str, Any] | None = None
    order_basis = "not_available"
    if source == "funbgcs" and state in (SPLIT_PART, SPLIT_REMAINDER) and candidate.pair_records:
        order_record, order_basis = make_collinearity(candidate.pair_records, query_genes), "funbgcs_pairs"  # T750: the order of the piece's own pairs, not of the whole entry's
    elif source == "funbgcs" and candidate.collinearity is not None:
        order_record, order_basis = candidate.collinearity, "funbgcs_pairs"
    elif source == "mibig":
        hit_kcb = next((h for h in kcb if h.bare_accession == accession), None)
        if hit_kcb is not None:
            if hit_kcb.collinearity is not None:
                order_record = hit_kcb.collinearity
            elif hit_kcb.pairs:
                order_record = make_collinearity([kcb_pair_view(p) for p in hit_kcb.pairs], query_genes)
            if order_record is not None:
                order_basis = "knownclusterblast_pairs"
    tau = _fraction(order_record.get("kendall_tau_abs")) if order_record is not None else None
    taxon = relations.relation(_entry_taxid(source, accession, catalog, candidate), _entry_organism(source, accession, catalog))

    cap = rule.supercluster_max_label if supercluster is not None and state != SPLIT_PART else None
    measures = Measures(
        reference_genes=total or 0,
        coverage=coverage,
        mean_identity=mean_identity,
        taxon_relation=taxon.relation,
        backbone_hit=hit,
        backbone_missing=missing_backbone,
        backbone_identity=_identity(backbone_identities, rule.backbone_identity),
        missing_tailoring=missing_tailoring,
        abs_tau=tau,
        cap=cap,
        reference_list_complete=list_complete and unlisted == 0,
        backbone_exempt=ripp_exempt,
    )
    decision = decide_label(measures, rule)
    label, failed = decision.label, decision.failed
    paired_queries = sorted({pair.query for pair in in_scope_pairs}, key=lambda tag: bgc.locus_tags.index(tag) if tag in bgc.locus_tags else 10**9)
    unpaired = [tag for tag in bgc.locus_tags if tag not in {pair.query for pair in candidate.pairs}]
    corroboration = [
        {
            "source": "knownclusterblast",
            "accession": h.accession,
            "label_eligible": h.label_eligible,
            "similarity_one_to_one": h.similarity_one_to_one,
            "release": h.release,
            "evidence_id": h.evidence_id,
        }
        for h in kcb
        if source == "mibig" and h.bare_accession == accession
    ]
    record = CuratedMatchSourceRecord(
        source=source,  # type: ignore[arg-type]
        accession=accession,
        entry_label=candidate.entry_label,
        release=candidate.release,
        entry_status=status,  # type: ignore[arg-type]
        decides=decides,
        not_deciding_reason=not_deciding,
        label=label,  # type: ignore[arg-type]
        label_failed=failed,
        label_basis=decision.basis,  # type: ignore[arg-type]
        label_waived=list(decision.waived),
        supercluster=supercluster,
        taxon=taxon,
        reference_genes=total,
        reference_genes_matched=len(matched_in_scope),
        reference_coverage=round(coverage, 4) if coverage is not None else None,
        mean_identity=round(mean_identity, 4) if mean_identity is not None else None,
        backbone=backbone,
        missing_genes=missing,
        missing_by_role=_role_counts(missing),
        query_genes_paired=paired_queries,
        query_genes_unpaired=unpaired,
        collinearity=dict(order_record) if order_record is not None else None,
        collinearity_basis=order_basis,  # type: ignore[arg-type]
        curated=curated_facts(source, accession, catalog),
        corroboration=corroboration,
        t479_label_eligible=candidate.t479_label_eligible,  # type: ignore[arg-type]
        evidence_ids=[candidate.evidence_id, *[c["evidence_id"] for c in corroboration]],
    )
    return Judged(record, candidate)


def _entry_status(source: str, accession: str, catalog: ReferenceCatalog) -> tuple[str, bool, str | None]:
    """``(status, decides, why not)``: a MIBiG entry decides only when the curated table holds it as active (D-C3); a FunBGCs entry only when the table holds it."""
    if source == "mibig":
        entry = catalog.mibig.get(accession)
        if entry is None:
            return "not_in_table", False, "the curated MIBiG table does not hold this entry, so its status is not known"
        if entry.status != STATUS_ACTIVE:
            reason = f"the entry is {entry.status} in MIBiG 5.0rc1" + (f" ({'; '.join(entry.retirement_reasons)})" if entry.retirement_reasons else "")
            return entry.status, False, reason + ": a retired or pending entry is a compound dictionary and corroboration, never the basis of a label (board decision 68 D-C3)"
        return "active", True, None
    if accession not in catalog.funbgcs:
        return "not_in_table", False, "the curated FunBGCs table does not hold this entry"
    return "active", True, None


def _entry_taxid(source: str, accession: str, catalog: ReferenceCatalog, candidate: EntryCandidate) -> int | None:
    if source == "mibig":
        entry = catalog.mibig.get(accession)
        if entry is not None:
            return entry.taxon.taxid_current or entry.taxon.taxid
        return candidate.row_taxid
    cluster = catalog.funbgcs.get(accession)
    if cluster is not None:
        return cluster.taxid_current or cluster.taxid
    return candidate.row_taxid


def _entry_organism(source: str, accession: str, catalog: ReferenceCatalog) -> str | None:
    if source == "mibig":
        entry = catalog.mibig.get(accession)
        return entry.taxon.name if entry is not None else None
    cluster = catalog.funbgcs.get(accession)
    return (cluster.taxon_organism or cluster.organism) if cluster is not None else None


# ---------------------------------------------------------------------------------------------------------------------
# One consolidated record per locus
# ---------------------------------------------------------------------------------------------------------------------


def split_state_of(record: CuratedMatchSourceRecord) -> str | None:
    """``supercluster.split.state`` of a source record (``part``, ``remainder``, ``not_split``), ``None`` for a record that is no supercluster reference or was made before T750."""
    split = (record.supercluster or {}).get("split")
    return str(split.get("state")) if isinstance(split, Mapping) and split.get("state") else None


def merge_compounds(sources: Sequence[CuratedMatchSourceRecord], catalog: ReferenceCatalog) -> tuple[list[CuratedMatchCompound], str]:
    """``(compounds, name agreement)``: the compounds the entries name merged by InChIKey (T597; a compound with no structure by its ``compound_key``), each with every curated field
    (T601: :func:`~funsuite_bgc_np.bgc_annotate.curated_match_facts.compound_of`; the label's :func:`shape_compounds` decides what a record stores), and how the two sources' names
    compare: ``agree`` (a compound both name, by InChIKey or by name), ``substring`` (a name of one contains a name of the other), ``differ``, ``one_source`` (the locus has an entry in one
    database only) or ``no_name`` (a source names no compound)."""
    merged: dict[str, CuratedMatchCompound] = {}
    names: dict[str, set[str]] = {"mibig": set(), "funbgcs": set()}
    keys: dict[str, set[str]] = {"mibig": set(), "funbgcs": set()}
    for record in sources:
        part = split_state_of(record) == SPLIT_PART
        for compound in catalog.compounds_of(record.source, record.accession):
            identity = compound.inchikey or f"name:{compound.compound_key}"
            names[record.source].add(name_key(compound.name))
            if part:
                continue  # T750: the compounds of a part are its MIBiG entry's; the supercluster's joined name ("fumagillin/pseurotin") is no compound of this locus, only a name to compare
            built = compound_of(compound, entries_of_compound(compound, catalog))
            entry = merged.get(identity)
            merged[identity] = built if entry is None else merge_into(entry, built)
            keys[record.source].add(identity)
    present = {record.source for record in sources}
    if present != {"mibig", "funbgcs"}:
        agreement = "one_source"
    elif not names["mibig"] or not names["funbgcs"]:
        agreement = "no_name"
    elif keys["mibig"] & keys["funbgcs"] or names["mibig"] & names["funbgcs"]:
        agreement = "agree"
    elif any(a in b or b in a for a in names["mibig"] for b in names["funbgcs"]):
        agreement = "substring"
    else:
        agreement = "differ"
    return [merged[key] for key in sorted(merged, key=lambda k: (merged[k].name.casefold(), k))], agreement


def consolidate(judged: Sequence[Judged], catalog: ReferenceCatalog, rule: MatchRule, roles_version: str) -> list[CuratedMatchRecord]:
    """The records of one BGC: a MIBiG entry and the FunBGCs entry the crosswalk puts at its locus are ONE record; every other entry has a record of its own.

    A FunBGCs entry attaches to the MIBiG entry among the BGC's own that shares most genes with it in the crosswalk (``same_locus`` or ``overlapping_locus``; a supercluster reference
    that is not cut attaches to one only), so no whole entry is in two records. **A part of a supercluster entry (T750) attaches to the MIBiG entry it was cut along**, so one entry is in
    as many records as it has parts, once in each; the remainder of a supercluster entry is a record of its own.
    """
    mibig = {j.record.accession: j for j in judged if j.record.source == "mibig"}
    funbgcs = sorted((j for j in judged if j.record.source == "funbgcs"), key=lambda j: (j.record.accession, (j.record.supercluster or {}).get("split", {}).get("mibig_entry") or ""))
    attached: dict[int, tuple[str, CrosswalkRow]] = {}
    for index, item in enumerate(funbgcs):
        fbgc = item.record.accession
        split = (item.record.supercluster or {}).get("split") or {}
        state = split.get("state")
        if state == SPLIT_REMAINDER:
            continue  # the genes no MIBiG entry pairs: a record of their own
        if state == SPLIT_PART:
            row = next((r for r in catalog.locus_partners_of_funbgcs(fbgc) if r.mibig_entry == split.get("mibig_entry")), None)
            if row is not None and row.mibig_entry in mibig:
                attached[index] = (row.mibig_entry, row)
                continue
        options = [row for row in catalog.locus_partners_of_funbgcs(fbgc) if row.mibig_entry in mibig]
        if options:
            best = sorted(options, key=lambda row: (-row.shared_genes, -row.fraction_of_mibig, row.mibig_entry))[0]
            attached[index] = (best.mibig_entry, best)
    records: list[CuratedMatchRecord] = []
    by_mibig: dict[str, list[tuple[Judged, CrosswalkRow]]] = defaultdict(list)
    for index, (m_acc, row) in attached.items():
        by_mibig[m_acc].append((funbgcs[index], row))
    for m_acc, item in sorted(mibig.items()):
        partners = by_mibig.get(m_acc, [])
        records.append(_record([item, *[p for p, _ in partners]], [row for _, row in partners], catalog, rule, roles_version))
    for index, item in enumerate(funbgcs):
        if index not in attached:
            records.append(_record([item], [], catalog, rule, roles_version))
    records.sort(key=_record_order)
    return records


def _best_decider(records: Sequence[CuratedMatchSourceRecord]) -> CuratedMatchSourceRecord | None:
    deciding = [r for r in records if r.decides]
    if not deciding:
        return None
    return sorted(deciding, key=lambda r: (rank(r.label), -(r.reference_coverage or 0.0), -(r.mean_identity or 0.0), r.source))[0]


def _record_order(record: CuratedMatchRecord) -> tuple[Any, ...]:
    best = _best_decider(record.source_records) or record.source_records[0]
    return (rank(record.label), -(best.reference_coverage or 0.0), -(best.mean_identity or 0.0), -(best.reference_genes or 0), record.record_id)


def _record(items: Sequence[Judged], crosswalk: Sequence[CrosswalkRow], catalog: ReferenceCatalog, rule: MatchRule, roles_version: str) -> CuratedMatchRecord:
    sources = [j.record for j in items]
    by_source = {s: next((r for r in sources if r.source == s), None) for s in ("mibig", "funbgcs")}
    source_labels = {s: (r.label if r is not None else None) for s, r in by_source.items()}
    deciding = [r for r in sources if r.decides]
    best_rank = min((rank(r.label) for r in deciding), default=None)
    if best_rank is None:
        label, label_source = "S4", "none"
    else:
        label = CURATED_MATCH_LABELS[best_rank]
        winners = sorted({r.source for r in deciding if rank(r.label) == best_rank})
        label_source = "both" if len(winners) == 2 else winners[0]
    decider = _best_decider(sources)
    # T737: which rule labelled the record: the thresholds when any winning source reached the label by them, else the own-strain rule
    winning = [r for r in deciding if best_rank is not None and rank(r.label) == best_rank]
    label_basis = BASIS_OWN_STRAIN if winning and all(r.label_basis == BASIS_OWN_STRAIN for r in winning) else BASIS_THRESHOLDS
    claim = {"S1": "curated_compound_set", "S2": rule.s2_claim, "S3": "analog_of", "S4": "none"}[label]
    propagates = list(PROPAGATES[label])
    if label == "S2":
        propagates = ["curated_analogue" if rule.s2_claim == "curated_analogue" else "analog_of", *PROPAGATES["S2"]]
    compounds, agreement = merge_compounds(sources, catalog)
    flags: list[str] = []
    if agreement == "differ":
        flags.append("compound_name_disagreement")
    states = [split_state_of(r) for r in sources if r.supercluster is not None]
    if any(state != SPLIT_PART for state in states):
        flags.append("supercluster_reference")
    if any(state == SPLIT_PART for state in states):
        flags.append("supercluster_part")
    if decider is not None:
        if decider.taxon.non_independent:
            flags.append("non_independent")
        if decider.taxon.relation == NOT_ASSESSED:
            flags.append("taxon_not_assessed")
        tau = _fraction((decider.collinearity or {}).get("kendall_tau_abs"))
        if tau is not None and tau < rule.s1_min_abs_tau:
            flags.append("collinearity_low")
        if decider.collinearity is None or decider.collinearity.get("kendall_tau_abs") is None:
            flags.append("collinearity_not_assessed")
    if any(not r.decides for r in sources):
        flags.append("non_deciding_entry_listed")
    if any(tag.startswith("mibig_retired:") for compound in compounds for tag in compound.sources):
        flags.append("retired_entry_corroborates")
    if label_source == "none":
        flags.append("no_deciding_source")
    record_id = "+".join(r.accession for r in sorted(sources, key=lambda r: (r.source != "mibig", r.accession)))
    row = crosswalk[0] if crosswalk else None
    return CuratedMatchRecord(
        record_id=record_id,
        mibig=by_source["mibig"].accession if by_source["mibig"] else None,
        funbgcs=by_source["funbgcs"].accession if by_source["funbgcs"] else None,
        crosswalk=(
            {
                "relation": row.relation,
                "shared_genes": row.shared_genes,
                "fraction_of_funbgcs": row.fraction_of_funbgcs,
                "fraction_of_mibig": row.fraction_of_mibig,
                "mean_identity": row.mean_identity,
                "basis": row.basis,
            }
            if row is not None
            else None
        ),
        label=label,  # type: ignore[arg-type]
        label_name=CURATED_MATCH_LABEL_NAMES[label],  # type: ignore[arg-type]
        label_source=label_source,  # type: ignore[arg-type]
        label_basis=label_basis,  # type: ignore[arg-type]
        source_labels=source_labels,
        deciding_sources=[r.source for r in sources if r.decides],
        claim=claim,  # type: ignore[arg-type]
        propagates=propagates,
        source_records=sources,
        compounds=shape_compounds(compounds, label),
        facts=build_facts(items, catalog, label),
        name_agreement=agreement,  # type: ignore[arg-type]
        flags=flags,
        non_independent=decider.taxon.non_independent if decider is not None else None,
        rule_version=rule.rule_version,
        roles_version=roles_version,
        method=MATCH_METHOD,
    )


# ---------------------------------------------------------------------------------------------------------------------
# One BGC
# ---------------------------------------------------------------------------------------------------------------------


def decide_bgc(
    bgc: BgcInput,
    rows: Sequence[Any],
    *,
    catalog: ReferenceCatalog,
    rule: MatchRule,
    relations: TaxonRelations,
    excluded_relations: frozenset[str] = frozenset(),
) -> list[CuratedMatchRecord]:
    """The curated-match records of one BGC (best first) from its BGC-level rows: every (BGC, entry) row of ``reference_homology`` is judged alone, then the entries of one locus are one
    record. The ``mibig_hit`` rows (KnownClusterBlast) only corroborate and give the order of a MIBiG entry's pairs.

    ``excluded_relations`` is the hold-out of T607 (:mod:`~funsuite_bgc_np.bgc_annotate.curated_holdout`): an entry whose organism has one of these taxon relations to the genome is left out
    of the decision, its KnownClusterBlast row too. The production default is the empty set: nothing is left out."""
    kcb = kcb_hits(rows)
    candidates = entry_candidates(rows)
    if excluded_relations:
        left_out = {
            (c.source, c.accession)
            for c in candidates
            if relations.relation(_entry_taxid(c.source, c.accession, catalog, c), _entry_organism(c.source, c.accession, catalog)).relation in excluded_relations
        }
        candidates = [c for c in candidates if (c.source, c.accession) not in left_out]
        kcb = [k for k in kcb if ("mibig", k.bare_accession) not in left_out]
    mibig = {c.accession: c for c in candidates if c.source == "mibig"}
    judged: list[Judged] = []
    for candidate in candidates:
        supercluster = supercluster_of(catalog, rule, candidate.accession) if candidate.source == "funbgcs" else None
        if supercluster is None:
            judged.append(judge_source(candidate, bgc=bgc, catalog=catalog, rule=rule, relations=relations, kcb=kcb))
            continue
        # T750: a supercluster entry is judged in the pieces split_supercluster cuts it into
        for piece in split_supercluster(candidate, supercluster, mibig, rule):
            judged.append(judge_source(piece.candidate, bgc=bgc, catalog=catalog, rule=rule, relations=relations, kcb=kcb, split=piece.split, foreign=piece.foreign))
    return consolidate(judged, catalog, rule, catalog.roles.version)


def listed_records(records: Sequence[CuratedMatchRecord], rule: MatchRule) -> tuple[list[CuratedMatchRecord], int]:
    """``(the records the BGC-level rows list, the S4 records left out)``: every S1 to S3 record and the first ``s4_listed_max`` S4 records (the order of :func:`consolidate`)."""
    kept: list[CuratedMatchRecord] = []
    weak = 0
    for record in records:
        if record.label != "S4":
            kept.append(record)
        elif weak < rule.s4_listed_max:
            kept.append(record)
            weak += 1
    return kept, len(records) - len(kept)


def known_cluster_of(label: str | None, *, searched: bool, hits_judged: bool) -> str | None:
    """``known_cluster`` (T503) that follows the label: S1 and S2 ``curated_match``, S3 and S4 ``weak_similarity``; a BGC that was searched and has no record is
    ``weak_similarity`` when a hit was judged and left below a floor (it is a hit that may not name the BGC), else ``no_reference_match``; a BGC that was not searched has none."""
    if not searched:
        return None
    if label in ("S1", "S2"):
        return "curated_match"
    if label in ("S3", "S4") or hits_judged:
        return "weak_similarity"
    return "no_reference_match"


def lookup_of(
    *,
    searched: bool,
    reason: str,
    inputs: Mapping[str, bool],
    entries_judged: int = 0,
    entries_below_floor: int = 0,
) -> CuratedMatchLookup:
    return CuratedMatchLookup(state="searched" if searched else "not_searched", reason=reason, inputs=dict(inputs), entries_judged=entries_judged, entries_below_floor=entries_below_floor)


def summary_of(
    records: Sequence[CuratedMatchRecord],
    rule: MatchRule,
    *,
    lookup: CuratedMatchLookup,
    hits_judged: bool = False,
    evidence_ids: Mapping[str, str] | None = None,
    listing: Mapping[str, Any] | None = None,
) -> CuratedMatch:
    """The BGC's :class:`~funsuite_bgc_np.consolidation.models.CuratedMatch` from its records (best first) and its lookup.

    ``hits_judged``: a hit was judged and may not name the BGC (below a floor, or an ineligible KnownClusterBlast hit): a BGC with no record is then ``weak_similarity``, not
    ``no_reference_match``. ``listing`` is the BGC's whole list as its rows record it (the records counted by label and the S4 records left out of the rows); without it the records
    given are the whole list."""
    kept, weak_left_out = listed_records(records, rule)
    best = records[0] if records else None
    ids = evidence_ids or {}

    def brief(record: CuratedMatchRecord) -> CuratedMatchBrief:
        decider = _best_decider(record.source_records) or record.source_records[0]
        return CuratedMatchBrief(
            record_id=record.record_id,
            mibig=record.mibig,
            funbgcs=record.funbgcs,
            label=record.label,
            reference_coverage=decider.reference_coverage,
            names=[c.name for c in record.compounds][:6],
            evidence_id=ids.get(record.record_id),
        )

    if listing is not None:
        by_label = {label: int((listing.get("records_by_label") or {}).get(label, 0)) for label in CURATED_MATCH_LABELS}
        weak_left_out = int(listing.get("weak_not_listed") or 0)
    else:
        by_label = {label: sum(1 for r in records if r.label == label) for label in CURATED_MATCH_LABELS}
    searched = lookup.state == "searched"
    return CuratedMatch(
        label=best.label if best else None,
        label_name=best.label_name if best else None,
        known_cluster=known_cluster_of(best.label if best else None, searched=searched, hits_judged=hits_judged),
        best=summary_copy(best) if best is not None else None,
        best_evidence_id=ids.get(best.record_id) if best is not None else None,
        others=[brief(r) for r in kept if best is not None and r.record_id != best.record_id],
        records_by_label=by_label,
        weak_not_listed=weak_left_out,
        rule_version=best.rule_version if best is not None else rule.rule_version,
        method=MATCH_METHOD,
    )


def summary_copy(record: CuratedMatchRecord) -> CuratedMatchRecord:
    """The copy of the best record a BGC's summary carries (T601): the identity of each compound and no curated facts (``detail`` ``summary``); the whole record, with the compounds'
    structures and evidence, the modules, the gene functions and the references, is the BGC-level row ``curated_match:<record id>`` (``CuratedMatch.best_evidence_id``), which the server
    fetches for one BGC and keeps out of the dataset (a record with facts is 5 to 40 KB, and a BGC lists up to a dozen)."""
    if record.detail == "summary" or (record.facts is None and not record.compounds):
        return record
    return record.model_copy(update={"facts": None, "compounds": thin_compounds(record.compounds), "detail": "summary"})


def records_of_rows(rows: Iterable[Any]) -> tuple[list[CuratedMatchRecord], dict[str, str], Mapping[str, Any] | None]:
    """``(records best first, evidence id by record id, the BGC's listing)`` of a BGC's ``curated_match`` rows (the rows :func:`row_of` writes)."""
    records: list[CuratedMatchRecord] = []
    ids: dict[str, str] = {}
    listing: Mapping[str, Any] | None = None
    for row in rows:
        if _get(row, "feature_type") != FEATURE_TYPE:
            continue
        q = _get(row, "qualifiers") or {}
        record = CuratedMatchRecord.model_validate(q["record"])
        records.append(record)
        ids[record.record_id] = str(_get(row, "evidence_id"))
        listing = q.get("listing") if isinstance(q.get("listing"), Mapping) else listing
    records.sort(key=_record_order)
    return records, ids, listing


def reconcile_curated_match(
    rows: Iterable[Any],
    *,
    run: tuple[str, str | None] | None,
    inputs: Mapping[str, bool],
    entries_judged: int,
    below_floor: int,
    hits_judged: bool,
    rule: MatchRule | None = None,
) -> tuple[CuratedMatchLookup | None, CuratedMatch | None]:
    """A BGC's ``(curated_match_lookup, curated_match)`` for its summary (T600, decision 52): ``run`` is the status and reason of the annotator's tool run (``None``: the report has none,
    as one written before the card, and nothing is said: ``(None, None)``), ``inputs`` which inputs ran (``mibig`` and ``funbgcs``: ``reference_homology``'s entry rows; ``knownclusterblast``: ``context_ingest``'s rows), ``below_floor`` how many
    hits the two entry searches judged and left below their floor, ``hits_judged`` whether any hit was judged that may not name the BGC.

    A BGC is **searched** when the annotator finished and at least one of the two entry sources ran; otherwise it is ``not_searched`` with the reason, and the summary has NO curated match:
    never ``no_reference_match`` for a lookup that did not happen."""
    rule = rule or MatchRule.from_defaults()
    if run is None:
        return None, None
    status, reason = run
    if status != "done":
        why = f"the curated_match annotator {'failed' if status == 'failed' else 'did not run'}: {reason or 'no reason recorded'}"
        return lookup_of(searched=False, reason=why, inputs=inputs), None
    if not (inputs.get("mibig") or inputs.get("funbgcs")):
        why = "reference_homology made no MIBiG or FunBGCs entry rows in this run (it failed, was not requested or ran in benchmark mode): there is nothing to match against"
        return lookup_of(searched=False, reason=why, inputs=inputs), None
    sources = [name for name, label in (("MIBiG 5.0rc1", "mibig"), ("FunBGCs", "funbgcs")) if inputs.get(label)]
    lookup = lookup_of(
        searched=True,
        reason=f"the entries of {' and '.join(sources)} were judged from reference_homology's rows (rule version {rule.rule_version})",
        inputs=inputs,
        entries_judged=entries_judged,
        entries_below_floor=below_floor,
    )
    records, ids, listing = records_of_rows(rows)
    return lookup, summary_of(records, rule, lookup=lookup, hits_judged=hits_judged or below_floor > 0, evidence_ids=ids, listing=listing)



#: The annotators whose BGC rows the decision reads (``Annotator.reads_bgc_rows``): ``reference_homology`` (the MIBiG and FunBGCs entry rows) and ``context_ingest`` (the KnownClusterBlast
#: ``mibig_hit`` rows). Each is optional: an input that did not run in the step run is said in the lookup, never read from an earlier run.
INPUT_ANNOTATORS = ("reference_homology", "context_ingest")


def listing_of(records: Sequence[CuratedMatchRecord], rule: MatchRule) -> dict[str, Any]:
    """What a BGC's rows say of the BGC's whole list of records (repeated in the qualifiers of each row, so a reader of one row knows the others): every record counted by label and
    the S4 records left out of the rows."""
    kept, weak_left_out = listed_records(records, rule)
    return {
        "records": len(records),
        "records_by_label": {label: sum(1 for r in records if r.label == label) for label in CURATED_MATCH_LABELS},
        "rows": len(kept),
        "weak_not_listed": weak_left_out,
        "s4_listed_max": rule.s4_listed_max,
    }


def row_of(record: CuratedMatchRecord, listing: Mapping[str, Any], *, evidence_class: str) -> dict[str, Any]:
    """The BGC-level row (the fields of ``annotator.ROW_FIELDS``) of one record: the record whole in ``qualifiers.record`` and the BGC's ``listing``."""
    decider = _best_decider(record.source_records) or record.source_records[0]
    names = [c.name for c in record.compounds][:4]
    percent = round(100 * decider.reference_coverage) if decider.reference_coverage is not None else None
    releases = "; ".join(f"{'MIBiG' if r.source == 'mibig' else 'FunBGCs'} {r.release}" for r in record.source_records if r.release)
    return {
        "tool": "funsuite",
        "tool_version": FUNSUITE_VERSION,
        "method": MATCH_METHOD,
        "db_name": "curated_bgc",
        "db_version": releases or "not recorded",
        "feature_type": FEATURE_TYPE,
        "feature_id": f"{FEATURE_TYPE}:{record.record_id}",
        "feature_label": f"{', '.join(names) if names else record.record_id} ({record.label} {record.label_name})",
        "score": float(percent) if percent is not None else None,
        "score_kind": SCORE_KIND if percent is not None else None,
        "evidence_class": evidence_class,
        "level_hint": LEVEL_HINT,
        "qualifiers": {"record": record.model_dump(mode="json"), "listing": dict(listing)},
    }


__all__ = [
    "ANNOTATOR",
    "INPUT_ANNOTATORS",
    "listing_of",
    "reconcile_curated_match",
    "records_of_rows",
    "row_of",
    "FEATURE_TYPE",
    "COLLINEARITY_METHOD",
    "CuratedMatchError",
    "EntryCandidate",
    "Judged",
    "KcbHit",
    "SPLIT_NOT_SPLIT",
    "SPLIT_PART",
    "SPLIT_REMAINDER",
    "SuperclusterPiece",
    "MATCH_METHOD",
    "MatchRule",
    "MatchedPair",
    "Measures",
    "ReferenceCatalog",
    "RoleRules",
    "TaxonRelations",
    "TaxonomyRelations",
    "consolidate",
    "decide_bgc",
    "entry_candidates",
    "funbgcs_gene_roles",
    "gene_roles_version",
    "judge_source",
    "kcb_hits",
    "known_cluster_of",
    "label_of",
    "listed_records",
    "load_catalog",
    "lookup_of",
    "mibig_gene_roles",
    "split_state_of",
    "split_supercluster",
    "summary_of",
    "supercluster_of",
]
