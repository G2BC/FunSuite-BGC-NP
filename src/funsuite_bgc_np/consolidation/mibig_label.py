"""KnownClusterBlast coverage metrics, one-to-one similarity and the eligibility of a hit to name its BGC (T479).

KnownClusterBlast's ``similarity`` (antiSMASH 8.0.4 ``core.py:518-540``, and FunSuite's port in ``mibig_blast``) is
``int(100 * |reference genes hit by ANY query| / |reference genes|)``: one reference gene hit by two query genes counts once,
but two reference genes hit by the same query gene count twice, and a reference of one or two genes reads "100 %" from a
single hit. Board decisions 56 and 58 (the *R. edulis* comparison) therefore keep antiSMASH's number and score unchanged and
add, beside them, what decides whether a hit may NAME a BGC (an analogue, a class, a product):

* the coverage metrics (``funsuite-heuristic:kcb-coverage``): ``ref_genes_total``, ``ref_genes_hit``,
  ``query_genes_hit`` / ``query_genes_in_bgc`` and ``core_gene_hit``;
* the one-to-one similarity (``funsuite-heuristic:mibig-one-to-one``): a maximum bipartite matching of the recorded
  (query gene, reference gene) pairs (``scipy.sparse.csgraph.maximum_bipartite_matching``, Hopcroft and Karp, SIAM J.
  Comput. 2: 225-231, 1973, doi:10.1137/0202019), so no query gene and no reference gene is counted twice;
* the label eligibility (``funsuite-heuristic:mibig-label-eligibility``): ``label_eligible`` ``true`` | ``false`` |
  ``"borderline"`` (a one-to-one similarity exactly at the floor) with a ``label_reason`` and the checks that failed.

**The query-coverage denominator** (T503, board decision 61): the paired query genes are read over the genes of the BGC's **core
extent** (``ConsolidatedBGC.core``, T443 part b: the genes the detectors agree on), not over the envelope (the union of the tools'
spans, 26 to 38 genes on *A. fumigatus* Af293, which vetoed nidulanin A, fumiquinazoline A, hancockinone A and sartorypyrone A);
the number stays ``mibig_label_min_query_coverage`` and the basis is ``mibig_label_query_coverage_basis``. A hit records both
counts (``query_genes_in_bgc`` and ``query_genes_in_core``) and the basis its floor was judged on (``query_coverage_basis``).

Every pair is one of the hit's own ``synteny_genes`` (the scored pairings of antiSMASH's JSON, or of FunSuite's search):
nothing here searches, scores or reads a database. A pair counts for a BGC only when its query gene is a gene of that BGC, so
the two parts of a split consensus BGC (T443 part c) are each judged on their own genes. A hit with no recorded size
(``ref_genes_total``, a report written before T479) is not assessable: ``label_eligible`` is ``None``, never inferred.

``label_eligible`` is read by Chemical Structure (``structure_routing.analog_hits``) from the consolidated report, so the
rule runs in BGC Mining (``merger``) and BGC Annotate's ``antismash_harvest`` applies the same functions to every ranked
reference of an antiSMASH region.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .curated_synteny import COLLINEARITY_METHOD, collinearity

#: The version of the rule below; it changes with the rule, never with a number (the numbers are in ``TOOL_DEFAULTS``).
#: 2 (T503): the query-coverage floor is judged on the core extent of the BGC (``mibig_label_query_coverage_basis``).
MIBIG_LABEL_RULE_VERSION = "2"
COVERAGE_METHOD = "funsuite-heuristic:kcb-coverage"
ONE_TO_ONE_METHOD = "funsuite-heuristic:mibig-one-to-one"
ELIGIBILITY_METHOD = "funsuite-heuristic:mibig-label-eligibility"

#: ``label_eligible`` of a hit exactly at the one-to-one floor: it passes, and the record says it sits on the floor.
BORDERLINE = "borderline"
#: The checks a hit can fail, in the order they are made (``label_failed``).
CHECK_REFERENCE_SIZE = "reference_below_min_genes"
CHECK_CORE_GENE = "core_gene_not_hit"
CHECK_QUERY_COVERAGE = "query_coverage_below_min"
CHECK_ONE_TO_ONE = "one_to_one_similarity_below_floor"
#: ``label_reason`` values. ``weak_small_reference`` is decision 56's name for a hit that fails the size, backbone or
#: query-coverage check; ``below_one_to_one_floor`` is decision 58's floor on its own.
REASON_ELIGIBLE = "eligible"
REASON_BORDERLINE = "eligible_at_the_one_to_one_floor"
REASON_WEAK_SMALL_REFERENCE = "weak_small_reference"
REASON_BELOW_FLOOR = "below_one_to_one_floor"
REASON_NOT_ASSESSABLE = "not_assessable"
#: ``label_flags``: the core-gene check does not apply to a RiPP reference whose precursor or DUF3328 gene no query matched.
FLAG_RIPP_EXEMPT = "ripp_core_rule_exempt"

#: ``known_cluster`` (decision 56): what a BGC's best hit says. There is no novelty claim anywhere.
KNOWN_CLUSTER_CURATED = "curated_match"
KNOWN_CLUSTER_WEAK = "weak_similarity"
KNOWN_CLUSTER_NONE = "no_reference_match"
KNOWN_CLUSTER_STATUSES = (KNOWN_CLUSTER_CURATED, KNOWN_CLUSTER_WEAK, KNOWN_CLUSTER_NONE)
KNOWN_CLUSTER_NOTE = (
    "Absence of a match is not evidence of novelty: the reference sets hold only the clusters curated so far, and "
    "KnownClusterBlast compares gene content, not chemistry."
)

#: The denominators of the query-coverage floor (``mibig_label_query_coverage_basis``) and what each one counts.
ENVELOPE_BASIS = "envelope"
CORE_BASIS = "core"
COVERAGE_BASES = {
    ENVELOPE_BASIS: "the genes of the consolidated BGC, the union of the BGC Mining tools' spans (its envelope)",
    CORE_BASIS: "the genes of the BGC's core extent (T443 part b: the genes the detectors agree on)",
}

#: The keys this module writes into a hit record (the data dictionary §5 lists them).
METRIC_KEYS = (
    "ref_genes_total",
    "ref_genes_hit",
    "ref_genes_matched",
    "similarity_one_to_one",
    "overcount",
    "query_genes_hit",
    "query_genes_in_bgc",
    "query_gene_coverage",
    "query_genes_hit_in_core",
    "query_genes_in_core",
    "query_gene_coverage_core",
    "query_coverage_basis",
    "core_gene_hit",
    "pairs_outside_bgc",
)
LABEL_KEYS = (
    "label_eligible",
    "label_reason",
    "label_failed",
    "label_flags",
    "known_cluster",
)


@dataclass(frozen=True)
class LabelRule:
    """The numbers of the rule (``TOOL_DEFAULTS["bgc_annotate"]``, ``mibig_label_*``; provisional, decisions 56, 58 and 61)."""

    min_ref_genes: int
    require_core_match: bool
    min_query_coverage: float
    min_similarity_one_to_one: float
    #: The denominator of the query-coverage floor: ``core`` (the genes of the BGC's core extent) or ``envelope`` (all its genes).
    query_coverage_basis: str = CORE_BASIS

    def __post_init__(self) -> None:
        if self.query_coverage_basis not in COVERAGE_BASES:
            raise ValueError(
                f"mibig_label_query_coverage_basis is {self.query_coverage_basis!r}: one of {', '.join(COVERAGE_BASES)}"
            )

    @classmethod
    def from_defaults(cls) -> LabelRule:
        section = TOOL_DEFAULTS["bgc_annotate"]
        return cls(
            min_ref_genes=int(section["mibig_label_min_ref_genes"]),
            require_core_match=bool(section["mibig_label_require_core_match"]),
            min_query_coverage=float(section["mibig_label_min_query_coverage"]),
            min_similarity_one_to_one=float(section["mibig_label_min_similarity_one_to_one"]),
            query_coverage_basis=str(section["mibig_label_query_coverage_basis"]),
        )

    def as_record(self) -> dict[str, Any]:
        """``metadata["mibig_label_rule"]`` of a consolidated report: the rule's version and the numbers it ran with."""
        return {
            "rule_version": MIBIG_LABEL_RULE_VERSION,
            "method": ELIGIBILITY_METHOD,
            "mibig_label_min_ref_genes": self.min_ref_genes,
            "mibig_label_require_core_match": self.require_core_match,
            "mibig_label_min_query_coverage": self.min_query_coverage,
            "mibig_label_query_coverage_basis": self.query_coverage_basis,
            "mibig_label_min_similarity_one_to_one": self.min_similarity_one_to_one,
            "metrics_method": COVERAGE_METHOD,
            "one_to_one_method": ONE_TO_ONE_METHOD,
        }


def mibig_label_rule_metadata() -> dict[str, Any]:
    """The record a consolidated report keeps as ``metadata["mibig_label_rule"]`` (the numbers are read at the call)."""
    return LabelRule.from_defaults().as_record()


# ------------------------------------------------------------------------------------------------------------------------
# One-to-one similarity
# ------------------------------------------------------------------------------------------------------------------------


def one_to_one_matching(pairs: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """A maximum matching of ``(query gene, reference gene)`` pairs, as the pairs it keeps (sorted): each gene is used at most once.

    A maximum bipartite matching by ``scipy.sparse.csgraph.maximum_bipartite_matching`` (Hopcroft-Karp) over the pairs sorted
    by query and by reference, so the same pairs always give the same matching (when several maximum matchings exist, the one
    scipy's algorithm finds on that order). scipy is imported here, so a module that only reads a hit's fields never needs it.
    """
    edges = sorted(set(pairs))
    if not edges:
        return []
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import maximum_bipartite_matching

    query_names = sorted({query for query, _ in edges})
    reference_names = sorted({reference for _, reference in edges})
    queries = {query: i for i, query in enumerate(query_names)}
    references = {reference: i for i, reference in enumerate(reference_names)}
    graph = csr_matrix(
        (
            np.ones(len(edges), dtype=np.int8),
            ([queries[query] for query, _ in edges], [references[reference] for _, reference in edges]),
        ),
        shape=(len(queries), len(references)),
    )
    matched = maximum_bipartite_matching(graph, perm_type="column")  # for each query (row), the reference (column) matched, or -1
    return sorted((query_names[row], reference_names[int(column)]) for row, column in enumerate(matched) if column >= 0)


def one_to_one_size(pairs: Iterable[tuple[str, str]]) -> int:
    """The size of a maximum matching of ``(query gene, reference gene)`` pairs: each gene is used at most once
    (:func:`one_to_one_matching`)."""
    return len(one_to_one_matching(pairs))


def _percent(numerator: int, denominator: int) -> int:
    """``int(100 * n / d)``, KnownClusterBlast's own rounding (it truncates)."""
    return int(100 * numerator / denominator)


# ------------------------------------------------------------------------------------------------------------------------
# Metrics
# ------------------------------------------------------------------------------------------------------------------------


def hit_pairs(hit: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The ``(query gene, reference gene)`` pairs a hit records (``synteny_genes``: ``source_locus``, ``target_locus``)."""
    pairs: list[tuple[str, str]] = []
    for pair in hit.get("synteny_genes") or []:
        if isinstance(pair, Mapping) and pair.get("source_locus") and pair.get("target_locus"):
            pairs.append((str(pair["source_locus"]), str(pair["target_locus"])))
    return pairs


def _whole_number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def kcb_metrics(
    hit: Mapping[str, Any],
    *,
    bgc_genes: Collection[str] | None,
    core_genes: Collection[str] | None,
    core_extent_genes: Collection[str] | None = None,
    coverage_basis: str = ENVELOPE_BASIS,
) -> dict[str, Any]:
    """Decision 56's metrics and the one-to-one similarity of one hit for one BGC (every pair from the hit's own record).

    ``bgc_genes`` are the locus tags of the BGC the hit is judged for: only a pair whose query gene is one of them counts
    (``None``: every recorded pair, and ``query_genes_in_bgc`` is unknown). ``core_genes`` are the BGC's backbone genes
    (``None``: ``core_gene_hit`` is upstream's own ``core_gene_hits`` > 0, which is region-wide).

    ``core_extent_genes`` are the locus tags of the BGC's **core extent** (T443 part b; ``None``: the BGC records no core, a
    report written before part b): ``query_genes_in_core`` is their number, ``query_genes_hit_in_core`` the paired genes
    among them and ``query_gene_coverage_core`` their ratio. An **empty** core is ``0`` genes and no coverage, never the
    envelope. ``coverage_basis`` (``core`` or ``envelope``, ``mibig_label_query_coverage_basis``) is recorded as
    ``query_coverage_basis``: the pair :func:`label_decision` reads the query-coverage floor on. Both pairs are always
    written, so a reader sees what the floor was judged on and what it would have been on the other basis.

    ``ref_genes_hit`` is the any-hit count KnownClusterBlast's similarity is built on; ``ref_genes_matched`` the
    one-to-one count; ``overcount`` the percentage points the any-hit similarity of these pairs gains over the one-to-one
    one (it equals ``similarity`` minus ``similarity_one_to_one`` whenever every pair of the hit belongs to the BGC).
    ``ref_genes_total`` comes from the record (the reference cluster's gene count); without it there is no similarity to
    compute and every ratio is ``None``.
    """
    pairs = hit_pairs(hit)
    gene_set = set(bgc_genes) if bgc_genes is not None else None
    kept = [(q, r) for q, r in pairs if gene_set is None or q in gene_set]
    outside = len(set(pairs)) - len(set(kept))
    total = _whole_number(hit.get("ref_genes_total")) or None
    hit_queries = {q for q, _ in kept}
    hit_references = {r for _, r in kept}
    matched = one_to_one_size(kept)
    in_bgc = (len(gene_set) or None) if gene_set is not None else None  # a BGC with no gene record has no coverage
    core_set = set(core_extent_genes) if core_extent_genes is not None else None
    in_core = (len(core_set) or None) if core_set is not None else None  # an empty core has no coverage: it is never the envelope
    hit_in_core = len(hit_queries & core_set) if core_set is not None else None
    if core_genes is not None:
        core_hit: bool | None = bool(hit_queries & set(core_genes))
    else:
        cores = _whole_number(hit.get("core_gene_hits"))
        core_hit = None if cores is None else cores > 0
    any_pct = _percent(len(hit_references), total) if total else None
    one_pct = _percent(matched, total) if total else None
    return {
        "ref_genes_total": total,
        "ref_genes_hit": len(hit_references),
        "ref_genes_matched": matched,
        "similarity_one_to_one": one_pct,
        "overcount": None if any_pct is None or one_pct is None else any_pct - one_pct,
        "query_genes_hit": len(hit_queries),
        "query_genes_in_bgc": in_bgc,
        "query_gene_coverage": round(len(hit_queries) / in_bgc, 4) if in_bgc else None,
        "query_genes_hit_in_core": hit_in_core,
        "query_genes_in_core": in_core,
        "query_gene_coverage_core": round(hit_in_core / in_core, 4) if in_core and hit_in_core is not None else None,
        "query_coverage_basis": coverage_basis,
        "core_gene_hit": core_hit,
        "pairs_outside_bgc": outside,
    }


def is_ripp_reference(cluster_type: Any) -> bool:
    """Whether the reference cluster's MIBiG class is a RiPP: KnownClusterBlast's ``cluster_type`` (a string such as ``RiPP:Fungal RiPP``) or the classes of a MIBiG 5.0rc1 entry
    (``biosynthesis.classes[].class``, a list such as ``["ribosomal"]``; T510: a hybrid entry is a RiPP when any of its classes is)."""
    if isinstance(cluster_type, (list, tuple, set, frozenset)):
        return any(is_ripp_reference(item) for item in cluster_type)
    text = str(cluster_type or "").lower()
    return "ripp" in text or text.startswith("ribosomal")


# ------------------------------------------------------------------------------------------------------------------------
# Eligibility
# ------------------------------------------------------------------------------------------------------------------------


def label_decision(metrics: Mapping[str, Any], cluster_type: Any, rule: LabelRule | None = None) -> dict[str, Any]:
    """``label_eligible`` and its reason for one hit, from :func:`kcb_metrics` (decisions 56 and 58).

    A hit may name its BGC when the reference holds at least ``mibig_label_min_ref_genes`` genes, a core gene of the BGC is
    among the paired queries (``mibig_label_require_core_match``), the paired queries are at least
    ``mibig_label_min_query_coverage`` of the BGC's genes on the basis the metrics were made for (``query_coverage_basis``:
    the genes of the core extent, or all of them; T503) and the one-to-one similarity is at least
    ``mibig_label_min_similarity_one_to_one``; exactly at the floor it is ``"borderline"``. For a RiPP reference the core
    check does not apply when no core gene was matched (the precursor of a fungal RiPP is a short peptide that
    KnownClusterBlast rarely pairs): the hit then carries ``ripp_core_rule_exempt``. Any check the record cannot answer
    makes the hit not assessable (``label_eligible`` ``None``): nothing is inferred (a BGC that records no core, or an empty
    one, cannot be judged on its core).
    """
    rule = rule or LabelRule.from_defaults()
    total, matched = metrics.get("ref_genes_total"), metrics.get("ref_genes_matched")
    if metrics.get("query_coverage_basis") == CORE_BASIS:
        hit_queries, in_bgc = metrics.get("query_genes_hit_in_core"), metrics.get("query_genes_in_core")
        genes_name = "the BGC's core extent (query_genes_in_core; a BGC that records no core, or an empty one, cannot be judged on it)"
    else:
        hit_queries, in_bgc = metrics.get("query_genes_hit"), metrics.get("query_genes_in_bgc")
        genes_name = "the BGC's gene count (query_genes_in_bgc)"
    core_hit = metrics.get("core_gene_hit")
    missing = [
        name
        for name, value in (
            ("the reference's gene count (ref_genes_total)", total),
            (genes_name, in_bgc),
            ("whether a core gene was hit (core_gene_hit)", core_hit if rule.require_core_match else True),
        )
        if value is None
    ]
    if missing:
        return {
            "label_eligible": None,
            "label_reason": REASON_NOT_ASSESSABLE,
            "label_failed": [],
            "label_flags": [],
            "label_detail": "not recorded: " + "; ".join(missing),
        }
    failed: list[str] = []
    flags: list[str] = []
    if total < rule.min_ref_genes:
        failed.append(CHECK_REFERENCE_SIZE)
    if rule.require_core_match and not core_hit:
        if is_ripp_reference(cluster_type):
            flags.append(FLAG_RIPP_EXEMPT)
        else:
            failed.append(CHECK_CORE_GENE)
    if Fraction(hit_queries, in_bgc) < Fraction(str(rule.min_query_coverage)):
        failed.append(CHECK_QUERY_COVERAGE)
    floor = Fraction(str(rule.min_similarity_one_to_one))
    ratio = Fraction(matched, total)
    if ratio < floor:
        failed.append(CHECK_ONE_TO_ONE)
    if failed:
        weak = [check for check in failed if check != CHECK_ONE_TO_ONE]
        reason = REASON_WEAK_SMALL_REFERENCE if weak else REASON_BELOW_FLOOR
        return {"label_eligible": False, "label_reason": reason, "label_failed": failed, "label_flags": flags}
    if ratio == floor:
        return {"label_eligible": BORDERLINE, "label_reason": REASON_BORDERLINE, "label_failed": [], "label_flags": flags}
    return {"label_eligible": True, "label_reason": REASON_ELIGIBLE, "label_failed": [], "label_flags": flags}


def known_cluster_status(label_eligible: Any) -> str | None:
    """``known_cluster`` of a hit: ``curated_match`` when it may name the BGC, else ``weak_similarity`` (``None``: not recorded)."""
    if label_eligible is True or label_eligible == BORDERLINE:
        return KNOWN_CLUSTER_CURATED
    if label_eligible is False:
        return KNOWN_CLUSTER_WEAK
    return None


def hit_collinearity(hit: Mapping[str, Any], query_genes: Sequence[tuple[str, Any]]) -> dict[str, Any]:
    """The collinearity (T599, ``funsuite-heuristic:curated-collinearity``) of one KnownClusterBlast hit for one BGC: its pairs on genes of the BGC, reduced to the maximum one-to-one
    matching :func:`kcb_metrics` judges (so a gene is in the order once), against the BGC's genes ``query_genes`` ``(locus tag, strand)`` in the BGC's order. The pairs are the
    hit's own ``synteny_genes``; their reference place is upstream's (``position_basis`` ``kcb_data``), absent in a report written before T164 (the order metrics are then ``null``)."""
    genes = {tag for tag, _ in query_genes}
    kept = [
        pair
        for pair in hit.get("synteny_genes") or []
        if isinstance(pair, Mapping) and pair.get("source_locus") in genes and pair.get("target_locus")
    ]
    matched = set(one_to_one_matching((str(pair["source_locus"]), str(pair["target_locus"])) for pair in kept))
    pairs: list[Mapping[str, Any]] = []
    for pair in kept:
        key = (str(pair["source_locus"]), str(pair["target_locus"]))
        if key in matched:
            matched.discard(key)  # a pair recorded twice counts once
            pairs.append(pair)
    return collinearity(pairs, query_genes)


def annotate_hit(
    hit: Mapping[str, Any],
    *,
    bgc_genes: Collection[str] | None,
    core_genes: Collection[str] | None,
    core_extent_genes: Collection[str] | None = None,
    rule: LabelRule | None = None,
    query_genes: Sequence[tuple[str, Any]] | None = None,
) -> dict[str, Any]:
    """A copy of ``hit`` with the metrics, the one-to-one similarity and the eligibility written beside antiSMASH's own fields.

    Nothing of the hit is changed or removed (``similarity``, ``score`` and ``method`` stay upstream's); the keys added are
    :data:`METRIC_KEYS` and :data:`LABEL_KEYS`, with the methods that made them in ``derived_by``. The query-coverage floor
    is judged on the basis the rule names (``rule.query_coverage_basis``) over ``core_extent_genes`` (the core extent of the
    BGC, ``None`` when it records none) or ``bgc_genes``. With ``query_genes`` (the BGC's genes ``(locus tag, strand)`` in the BGC's order, T599) the hit also gets
    ``collinearity`` (:func:`hit_collinearity`, ``funsuite-heuristic:curated-collinearity``, also named in ``derived_by``); without them it has none ("not recorded").
    """
    rule = rule or LabelRule.from_defaults()
    metrics = kcb_metrics(
        hit,
        bgc_genes=bgc_genes,
        core_genes=core_genes,
        core_extent_genes=core_extent_genes,
        coverage_basis=rule.query_coverage_basis,
    )
    decision = label_decision(metrics, hit.get("cluster_type"), rule)
    detail = decision.pop("label_detail", None)
    out = dict(hit)
    out.update(metrics)
    out.update(decision)
    out["known_cluster"] = known_cluster_status(decision["label_eligible"])
    if detail:
        out["label_detail"] = detail
    out["derived_by"] = {
        "coverage": COVERAGE_METHOD,
        "one_to_one": ONE_TO_ONE_METHOD,
        "eligibility": ELIGIBILITY_METHOD,
    }
    if query_genes is not None:
        out["collinearity"] = hit_collinearity(hit, query_genes)
        out["derived_by"]["collinearity"] = COLLINEARITY_METHOD
    return out


# ------------------------------------------------------------------------------------------------------------------------
# Reading a hit's label, and the choice of the analogue
# ------------------------------------------------------------------------------------------------------------------------


def pairs_no_gene_of_bgc(hit: Mapping[str, Any] | None) -> bool:
    """Whether a judged hit records pairs and none of them is a gene of the BGC it was judged for.

    That is the hit of a prediction that spans the parts of a split BGC (T443 part c) seen from the part that holds none of
    the paired genes: it is no hit of this BGC, so it is neither the BGC's analogue nor one of its ``mibig_hit`` rows (it stays
    in the evidence of the prediction). A hit that records no pairs, and a BGC with no gene record, are not this case.
    """
    return (
        bool(hit)
        and hit.get("query_genes_in_bgc") is not None  # a BGC with no gene record cannot say a pair lies elsewhere
        and hit.get("query_genes_hit") == 0
        and bool(hit.get("pairs_outside_bgc"))
    )


def label_allows(hit: Mapping[str, Any] | None) -> bool | None:
    """Whether a hit may name its BGC: ``True`` (``true`` or ``"borderline"``), ``False``, or ``None`` when it records no
    eligibility (a report written before T479, or a hit that could not be assessed): the caller then does what it always did.
    """
    if not hit:
        return None
    value = hit.get("label_eligible")
    if value is True or value == BORDERLINE:
        return True
    if value is False:
        return False
    return None


#: What each check a hit can fail says in a sentence (``label_failed``), for the readers that give a reason (Chemical Classification).
CHECK_WORDS = {
    CHECK_REFERENCE_SIZE: "the reference cluster has too few genes",
    CHECK_CORE_GENE: "no core gene of the BGC is among the paired genes",
    CHECK_QUERY_COVERAGE: "the paired genes are too small a share of the BGC's genes",
    CHECK_ONE_TO_ONE: "too small a share of the reference's genes is matched one-to-one",
}
#: The wording of a check that depends on the basis the floor was read on: over the core extent (T503) or all the BGC's genes (T479 as first built).
CHECK_WORDS_CORE = {CHECK_QUERY_COVERAGE: "the paired genes are too small a share of the genes of the BGC's core extent"}


def check_words(check: str, basis: Any = None) -> str:
    """A failed check in a sentence; ``basis`` is the hit's ``query_coverage_basis`` (absent in a hit written before T503: all the genes)."""
    if basis == CORE_BASIS and check in CHECK_WORDS_CORE:
        return CHECK_WORDS_CORE[check]
    return CHECK_WORDS.get(check, check)


def label_refusal(hit: Mapping[str, Any] | None) -> str | None:
    """Why a hit may not name its BGC, in the rule's own words (the ``label_reason`` and each check of ``label_failed``), or
    ``None`` when the hit may, or records no eligibility (a report written before T479, a hit that could not be assessed):
    nothing is inferred for it. Decision 56: a hit that may not name the BGC propagates no class and no product."""
    if not hit or label_allows(hit) is not False:
        return None
    reason = str(hit.get("label_reason") or REASON_WEAK_SMALL_REFERENCE)
    failed = [str(check) for check in hit.get("label_failed") or []]
    checks = "; ".join(f"{check_words(check, hit.get('query_coverage_basis'))} ({check})" for check in failed)
    return f"{reason}: {checks}" if checks else reason


#: The name of the export column / GFF3 attribute / GenBank qualifier that says whether the MIBiG hit named beside it may name the BGC (T503).
KNOWN_CLUSTER_EXPORT_FIELD = "mibig_known_cluster"


def hit_known_cluster(hit: Mapping[str, Any] | None) -> str | None:
    """The ``known_cluster`` status a hit records (``curated_match`` or ``weak_similarity``), or ``None`` when the hit is absent or
    records none (a report written before T479, a hit that could not be assessed): the exports then write nothing, never a guess."""
    status = (hit or {}).get("known_cluster")
    return status if status in (KNOWN_CLUSTER_CURATED, KNOWN_CLUSTER_WEAK) else None


def kcb_order(hit: Mapping[str, Any]) -> tuple[float, float]:
    """antiSMASH's own ranking key: ``(score, blast_score)``."""
    score, blast = hit.get("score"), hit.get("blast_score")
    return (
        float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else float("-inf"),
        float(blast) if isinstance(blast, (int, float)) and not isinstance(blast, bool) else 0.0,
    )


def choose_analogue(hits: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """The BGC's analogue among the rank-1 hit of each of its tool predictions (T479, comparison row C16).

    A hit that may name the BGC (:func:`label_allows` ``True``) is preferred, and among those the highest KnownClusterBlast
    score (``score``, then ``blast_score``), the first prediction winning a tie. When no hit may, the best hit by the same
    key still stands as the BGC's top hit **as evidence**, with ``label_eligible`` ``false`` so that no reader promotes it.
    A hit that records no eligibility (a report written before T479, or a hit that could not be assessed) is chosen after the
    ones that may and before the ones that may not: nothing is inferred for it.
    """
    if not hits:
        return None
    pools = (
        [hit for hit in hits if label_allows(hit) is True],
        [hit for hit in hits if label_allows(hit) is None],
        list(hits),
    )
    for pool in pools:
        if pool:
            return max(pool, key=kcb_order)  # max keeps the first of equal keys
    return None


def known_cluster_wording(status: str, *, data_version: str | None = None, funbgcs_release: str | None = None) -> str:
    """The sentence a ``known_cluster`` status is worded with (decision 56): never a claim that a BGC is novel."""
    mibig = f"MIBiG {data_version}" if data_version else "MIBiG (release not recorded)"
    if status == KNOWN_CLUSTER_NONE:
        funbgcs = f"FunBGCs ({funbgcs_release})" if funbgcs_release else "FunBGCs"
        return f"No qualifying match in {mibig} or {funbgcs}. {KNOWN_CLUSTER_NOTE}"
    if status == KNOWN_CLUSTER_WEAK:
        return (
            f"The best {mibig} hit is weak similarity: it does not meet the rule that lets a hit name this BGC (reference "
            f"size, matched core gene, query coverage, one-to-one similarity), so it is kept as evidence and names nothing. "
            f"{KNOWN_CLUSTER_NOTE}"
        )
    return f"A {mibig} reference matches this BGC's genes (one-to-one, with a core gene and enough of the genes of the BGC's core extent)."
