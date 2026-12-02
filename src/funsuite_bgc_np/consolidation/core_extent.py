"""The core extent of a consensus BGC: the genes the detectors agree on, inside today's envelope (T443 part b).

The consensus envelope (:func:`~funsuite_bgc_np.consolidation.consolidator.calculate_boundary_span`) is the union of every
overlapping prediction, so a BGC holds every gene any detector put inside any prediction: on Af293 its gene-level Jaccard
against the 19 boundary-defined clusters equals antiSMASH's (median 0.259; ``docs/remediation/audit_2026-10-23``, C02). The
core is the smaller set the steps that need a gene set read (Chemical Structure, Chemical Classification, Bioactivity &
Properties; BGC Annotate keeps annotating the envelope). It is a FunSuite heuristic (``method``
``funsuite-heuristic:core-extent``) over the tools' own predictions; nothing here moves the envelope, a tier or a gene.

Board decisions 56 (the numbers are provisional, versioned and calibrated on the held-out genomes; the principal
investigator may revise a number in ``TOOL_DEFAULTS["core_extent"]``) and 57 (2026-10-28: for the "2 or more detector
types" antiSMASH's own CASSIS subregions are folded into antiSMASH, as the tier folds them; CASSIS still refines the core
through the clause "the tightest prediction that holds a backbone gene").

**The rule (version** :data:`CORE_RULE_VERSION` **).** A gene of the BGC is in the core when any of these holds:

1. ``detector_types``: it has at least ``min_detector_types`` (2) distinct detector types, counted as a *tier* counts them
   (``GeneSupport.tier_types``: ``promoter`` folded into ``rule_hmm``, decision 57). On Af293 that is 422 genes, not the 709
   that count CASSIS apart.
2. ``funbgcex_prediction`` / ``antismash_cassis`` / ``cassis_pl``: it lies inside the tightest prediction that holds a
   *backbone gene*. A backbone gene is a gene one detector calls a core gene (``core_genes`` of a detector's prediction or a
   ``gene_annotations`` entry with ``is_core``: antiSMASH's ``biosynthetic`` gene kind, FunBGCeX's core enzymes, f-BGM's
   putative core enzymes, icsbgc's anchors, a CASSIS anchor), read from what the consolidation already holds and never
   guessed; an annotator (CoreFinder) is no detector and its calls are not read. For each backbone gene the sources are
   tried in this order and the first that holds it wins: the tightest FunBGCeX prediction (fewest genes of the BGC, ties to
   the shorter span) that contains the gene; else the CASSIS prediction antiSMASH kept around the gene as its anchor
   (``in_antismash_region``; of several, antiSMASH's own best: the highest abundance, then the lowest motif score); else the
   best ``cassis.pl`` prediction around it as upstream's ``CassisToClusters.py`` reads it (the **first row** of
   ``<anchor>_all_predictions.csv``, its first and last gene reduced to the outer gene of a shared promoter ``A+B``; verified
   on 2026-10-28 against ``ReproducipleScripts.md`` of ``gnick18/Fungal_ICSBGCs`` at ``a03dc79``, lines 1188-1189), never the
   widest or the narrowest prediction of the anchor. An icsbgc locus that ``cassis.pl`` delimited is that same prediction
   (icsbgc takes the first row as upstream does).
3. ``backbone_gene``: it is a backbone gene (``backbone_in_core``, on by default). The decision's text names clauses 1 and 2
   only; without clause 3 a BGC whose only evidence is one detector with no prediction around the backbone gene (an
   antiSMASH-only run without CASSIS, an f-BGM-only BGC) has an empty core. It changes no gene of Af293, where every backbone
   gene is already in the core through clause 1 or 2; the principal investigator can switch it off in ``TOOL_DEFAULTS``.

Then the rule is applied **per contiguous run**: take the genes of the BGC in coordinate order; a gene that meets none of the
rules above is *unsupported*; two core genes with no more than ``run_gap_genes`` (2) unsupported genes between them are one
run and those genes join the core (basis ``gap_bridge``); a larger gap starts a new run. ``CoreExtent.runs`` lists the runs;
a BGC with several runs stays one BGC (splitting is part (c)).

A BGC with no gene that meets a rule has an **empty** core with its reason (``status`` ``empty``): never the envelope. How a
step reads an empty or missing core is the step's own rule (:func:`gene_scope_loci`).

Starship captains are flagged (``CoreExtent.starship_captain_genes``: the genes of the BGC starfish called candidate
captains) and never excluded by any rule above.

``in_core`` and ``core_basis`` are written on every gene's :class:`~funsuite_bgc_np.consolidation.models.GeneSupport`.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .detector_support import detector_type_of, membership_ways
from .models import (
    CORE_BASES,
    CORE_EXTENT_METHOD,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    CoreBasis,
    CoreBoundarySource,
    CoreExtent,
    CoreExtentMetadata,
    CoreRun,
    CoreSource,
    EnvelopeExtent,
    GeneFeature,
    GeneScope,
    GeneSupport,
    is_annotator_tool,
    tool_key,
)
from .parsers.base import RawBGC

#: The version of the core rule: the three clauses, the order of the sources, the backbone definition, the gap rule and what a
#: bridged gene is (the module docstring). The one place the value lives; :func:`core_rule_version` adds the constants of
#: ``TOOL_DEFAULTS["core_extent"]`` to it, so changing a number moves the version recorded with every core. Change this with
#: any change to the rule.
CORE_RULE_VERSION = "1"

#: The genes a step reads when nobody chooses (board decision 56, the user's answer to Q1: "Steps 3-5 consume the core, with a
#: config switch back to the envelope"): the core. BGC Annotate reads the envelope whatever this says.
DEFAULT_GENE_SCOPE: GeneScope = "core"

#: The sources a core is extended from, in the order they are tried.
SOURCE_ORDER: tuple[CoreSource, ...] = ("funbgcex_prediction", "antismash_cassis", "cassis_pl")

#: What each ``core_basis`` word means, written to ``metadata.core_extent.bases`` so a reader of a report never has to know the code.
CORE_BASIS_MEANINGS: dict[str, str] = {
    "detector_types": (
        "the gene has at least min_detector_types distinct detector types, counted as a tier counts them (CASSIS folded into "
        "antiSMASH's rule_hmm)"
    ),
    "funbgcex_prediction": "the gene lies inside the tightest FunBGCeX prediction that holds a backbone gene",
    "antismash_cassis": (
        "the gene lies inside the CASSIS prediction antiSMASH kept around a backbone gene (the anchor); of several, antiSMASH's "
        "best (highest abundance, then lowest motif score)"
    ),
    "cassis_pl": (
        "the gene lies inside the best cassis.pl prediction around a backbone gene (the anchor), the first row of its prediction "
        "table as upstream's CassisToClusters.py reads it"
    ),
    "backbone_gene": "a detector calls the gene a core gene",
    "gap_bridge": (
        "the gene meets no other rule and lies between two core genes of one run with no more than run_gap_genes unsupported "
        "genes between them"
    ),
}
if tuple(CORE_BASIS_MEANINGS) != CORE_BASES:  # the words and their meanings are one list
    raise RuntimeError("CORE_BASIS_MEANINGS must list the words of models.CoreBasis in order")

#: The rule in words (``metadata.core_extent.rule``).
CORE_RULE_TEXT = (
    "A gene is in the core when it has at least min_detector_types distinct detector types (CASSIS folded into antiSMASH), "
    "when it lies inside the tightest prediction that holds a backbone gene (a detector's core-gene call): FunBGCeX's, else "
    "antiSMASH's kept CASSIS prediction around the gene, else the first row of cassis.pl's prediction table around it, or "
    "when it is a backbone gene; the rule is applied per contiguous run, two core genes with no more than run_gap_genes "
    "unsupported genes between them being one run and those genes joining the core. A BGC that meets no rule has an empty "
    "core with its reason, never the envelope."
)

#: Why a BGC with genes has an empty core (``CoreExtent.reason``).
_UNSUPPORTED_REASON = (
    "no gene of the BGC has {k} or more detector types (as a tier counts them), no detector calls a core gene of it and no "
    "prediction holds one"
)


@dataclass(frozen=True)
class CoreParameters:
    """The constants of ``TOOL_DEFAULTS["core_extent"]`` a core is made with (board decision 56: provisional)."""

    min_detector_types: int
    run_gap_genes: int
    backbone_in_core: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.backbone_in_core, bool):
            raise ValueError(f"core_extent.backbone_in_core must be true or false, got {self.backbone_in_core!r}")
        if isinstance(self.min_detector_types, bool) or not isinstance(self.min_detector_types, int) or self.min_detector_types < 1:
            raise ValueError(f"core_extent.min_detector_types must be a whole number, 1 or more, got {self.min_detector_types!r}")
        if isinstance(self.run_gap_genes, bool) or not isinstance(self.run_gap_genes, int) or self.run_gap_genes < 0:
            raise ValueError(f"core_extent.run_gap_genes must be a whole number, 0 or more, got {self.run_gap_genes!r}")

    @classmethod
    def from_defaults(cls) -> CoreParameters:
        section = TOOL_DEFAULTS["core_extent"]
        return cls(
            min_detector_types=section["min_detector_types"],
            run_gap_genes=section["run_gap_genes"],
            backbone_in_core=section["backbone_in_core"],
        )

    def as_dict(self) -> dict[str, int | bool]:
        return {
            "min_detector_types": self.min_detector_types,
            "run_gap_genes": self.run_gap_genes,
            "backbone_in_core": self.backbone_in_core,
        }


def core_rule_version(parameters: CoreParameters | None = None) -> str:
    """``<CORE_RULE_VERSION>:k<min_detector_types>g<run_gap_genes>b<1|0>`` (``1:k2g2b1``): the rule and the numbers it runs with, so
    a revised number is a revised version without touching the code."""
    p = parameters or CoreParameters.from_defaults()
    return f"{CORE_RULE_VERSION}:k{p.min_detector_types}g{p.run_gap_genes}b{int(p.backbone_in_core)}"


def core_extent_metadata(parameters: CoreParameters | None = None) -> CoreExtentMetadata:
    """``metadata["core_extent"]`` of a report: the rule version, the numbers and what every ``core_basis`` word means."""
    p = parameters or CoreParameters.from_defaults()
    return CoreExtentMetadata(
        rule_version=core_rule_version(p),
        method=CORE_EXTENT_METHOD,
        parameters=p.as_dict(),
        source_order=list(SOURCE_ORDER),
        bases=dict(CORE_BASIS_MEANINGS),
        rule=CORE_RULE_TEXT,
    )


def contig_edge(start: int, end: int, contig_length: int | None) -> bool | None:
    """Whether ``start``-``end`` (1-based inclusive) touches an end of its contig: ``True`` when it starts at base 1 or ends at the
    contig's last base, ``False`` when the contig's length is known and it touches neither, ``None`` when it starts after base 1
    and the length is not known (never guessed)."""
    if start <= 1:
        return True
    if contig_length is None:
        return None
    return end >= contig_length


def _any_edge(edges: Sequence[bool | None]) -> bool | None:
    """``True`` when any extent touches a contig end, else ``None`` when one is not known, else ``False``."""
    if any(edge is True for edge in edges):
        return True
    return None if any(edge is None for edge in edges) else False


def envelope_extent(start: int, end: int, gene_count: int, contig_length: int | None) -> EnvelopeExtent:
    """The envelope of a BGC as an extent (``ConsolidatedBGC.envelope``)."""
    return EnvelopeExtent(start=start, end=end, gene_count=gene_count, contig_edge=contig_edge(start, end, contig_length))


# ------------------------------------------------------------------------------------------------------------------------
# Backbone genes and the predictions around them
# ------------------------------------------------------------------------------------------------------------------------


def backbone_calls(predictions: Iterable[RawBGC]) -> dict[str, list[str]]:
    """``{locus tag: the detectors that call it a core gene}`` over the detector predictions merged into one BGC.

    A core-gene call is what the consolidation already records for a gene (``GeneFeature.is_core``'s source): the
    prediction's ``core_genes``, or a ``gene_annotations`` entry with ``is_core``. An annotator's record (CoreFinder) is no
    detector and is not read. The detector names are sorted and distinct.
    """
    calls: dict[str, set[str]] = {}
    for prediction in predictions:
        if is_annotator_tool(prediction.tool_name):
            continue
        loci = set(prediction.core_genes)
        loci.update(locus for locus, annotation in prediction.gene_annotations.items() if annotation.get("is_core"))
        for locus in loci:
            calls.setdefault(locus, set()).add(prediction.tool_name)
    return {locus: sorted(tools) for locus, tools in calls.items()}


@dataclass(frozen=True)
class _Candidate:
    """A prediction a core can be extended to: its source, identity, span, the genes of the BGC inside it and how it ranks."""

    basis: CoreSource
    tool_name: str
    prediction_id: str
    start: int
    end: int
    genes: frozenset[str]
    method: str | None
    #: The locus tag the prediction is anchored on (a CASSIS prediction is around one anchor gene), else ``None``.
    anchors: frozenset[str]
    #: Orders predictions of one source: the smallest key is the one used.
    rank: tuple[Any, ...]


def _tightness(start: int, end: int, genes: Collection[str], prediction_id: str) -> tuple[int, int, int, str]:
    """Fewest genes of the BGC, then the shorter span, then the earlier start, then the id: the order of "tightest"."""
    return (len(genes), end - start, start, prediction_id)


def _genes_inside(genes: Sequence[GeneFeature], listed: Iterable[str], start: int, end: int) -> frozenset[str]:
    """The locus tags of the BGC's genes a prediction holds: those it lists or that lie wholly inside its span (the membership
    rule of :mod:`~funsuite_bgc_np.consolidation.detector_support`)."""
    names = set(listed)
    return frozenset(gene.locus_tag for gene in genes if membership_ways(gene.locus_tag, gene.start, gene.end, names, start, end))


def _antismash_rank(evidence: CassisBoundaryEvidence) -> tuple[float, float, int, int]:
    """antiSMASH's own order of the CASSIS predictions of one anchor: the highest abundance first, then the lowest motif score
    (its ``cluster_prediction.py``). A prediction that records neither sorts after one that does."""
    abundance = evidence.metadata.get("abundance")
    abundance = abundance[0] if isinstance(abundance, list) and abundance else abundance
    score = evidence.metadata.get("motif_score")
    try:
        abundance_key = -float(abundance)
    except (TypeError, ValueError):
        abundance_key = float("inf")
    try:
        score_key = float(score)
    except (TypeError, ValueError):
        score_key = float("inf")
    return (abundance_key, score_key, evidence.start, evidence.end)


def _outer_gene(name: Any, first: bool) -> str | None:
    """The outer gene of a CASSIS border: ``A+B`` is ``A`` for the first border and ``B`` for the last (upstream's
    ``split('+')[0]`` / ``split('+')[-1]``, cassis.pl lines 2027-2028; ``CassisToClusters.py``)."""
    if not isinstance(name, str) or not name.strip():
        return None
    parts = [part for part in name.strip().split("+") if part]
    if not parts:
        return None
    return parts[0] if first else parts[-1]


def _candidates(
    genes: Sequence[GeneFeature], predictions: Sequence[RawBGC], notes: list[str]
) -> dict[CoreSource, list[_Candidate]]:
    """Every prediction of the three sources the core can be extended to, with the genes of the BGC inside it."""
    by_tag = {gene.locus_tag: gene for gene in genes}
    found: dict[CoreSource, list[_Candidate]] = {source: [] for source in SOURCE_ORDER}
    for prediction in predictions:
        if is_annotator_tool(prediction.tool_name):
            continue
        kind = detector_type_of(prediction.tool_name)
        key = tool_key(prediction.tool_name)
        listed = {*prediction.all_genes, *prediction.core_genes}
        if kind == "curated_homology":
            inside = _genes_inside(genes, listed, prediction.start, prediction.end)
            found["funbgcex_prediction"].append(
                _Candidate(
                    "funbgcex_prediction", prediction.tool_name, prediction.original_id, prediction.start, prediction.end,
                    inside, prediction.method, frozenset(), _tightness(prediction.start, prediction.end, inside, prediction.original_id),
                )
            )
        elif kind == "rule_hmm":
            for evidence in prediction.cassis_boundary_evidence:
                if evidence.in_antismash_region is not True:
                    continue  # a subregion antiSMASH's containment filter dropped is boundary evidence only
                inside = _genes_inside(genes, (evidence.first_gene, evidence.last_gene), evidence.start, evidence.end)
                found["antismash_cassis"].append(
                    _Candidate(
                        "antismash_cassis", prediction.tool_name, f"{evidence.source_id}:cassis:{evidence.anchor}",
                        evidence.start, evidence.end, inside, evidence.method, frozenset({evidence.anchor}),
                        _antismash_rank(evidence),
                    )
                )
        elif key == "cassis":
            # cassis.pl: the anchor's one CASSIS record is the cluster with the most genes (T369); the core reads upstream's
            # best prediction instead, the first row of the anchor's prediction table (CassisToClusters.py).
            anchor = prediction.metadata.get("anchor") or (prediction.core_genes[0] if prediction.core_genes else None)
            rows = prediction.metadata.get("predictions")
            if not anchor or not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
                notes.append(
                    f"CASSIS prediction {prediction.original_id} records no prediction table: its best (first-row) prediction "
                    "could not be read, so cassis.pl does not extend the core around it"
                )
                continue
            first = _outer_gene(rows[0].get("first_gene"), True)
            last = _outer_gene(rows[0].get("last_gene"), False)
            if first not in by_tag or last not in by_tag:
                notes.append(
                    f"cassis.pl's best prediction for anchor {anchor} runs {first} to {last}; "
                    f"{' and '.join(str(g) for g in (first, last) if g not in by_tag)} is not a gene of this BGC, so the prediction "
                    "was not placed and does not extend the core"
                )
                continue
            start = min(by_tag[first].start, by_tag[last].start)
            end = max(by_tag[first].end, by_tag[last].end)
            inside = _genes_inside(genes, (first, last), start, end)
            identity = f"{anchor}:{first}_to_{last}"
            found["cassis_pl"].append(
                _Candidate(
                    "cassis_pl", prediction.tool_name, identity, start, end, inside, prediction.method, frozenset({str(anchor)}),
                    _tightness(start, end, inside, identity),
                )
            )
        elif kind == "anchor" and str(prediction.metadata.get("boundary_method") or "").startswith("upstream:cassis@"):
            # An icsbgc locus cassis.pl delimited: its span is the first row of the table (Fungal_ICSBGCs' rule), the same
            # prediction, around the anchor and its co-anchors.
            inside = _genes_inside(genes, listed, prediction.start, prediction.end)
            found["cassis_pl"].append(
                _Candidate(
                    "cassis_pl", prediction.tool_name, prediction.original_id, prediction.start, prediction.end, inside,
                    prediction.metadata.get("boundary_method"), frozenset(prediction.core_genes),
                    _tightness(prediction.start, prediction.end, inside, prediction.original_id),
                )
            )
    return found


def _extension_for(backbone: str, found: Mapping[CoreSource, Sequence[_Candidate]]) -> tuple[_Candidate, int] | None:
    """The prediction that extends the core around ``backbone``: the first source, in :data:`SOURCE_ORDER`, with a prediction
    that holds the gene (a CASSIS prediction must also be anchored on it), and the best of that source's (the tightest
    FunBGCeX one; antiSMASH's best-ranked kept CASSIS one; the tightest ``cassis.pl`` one). ``None`` when no source holds it."""
    for source in SOURCE_ORDER:
        held = [c for c in found[source] if backbone in c.genes and (source == "funbgcex_prediction" or backbone in c.anchors)]
        if held:
            return min(held, key=lambda c: c.rank), len(held)
    return None


# ------------------------------------------------------------------------------------------------------------------------
# The core
# ------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CoreResult:
    """The core of one BGC and the reason each of its genes is in it: ``bases`` maps a locus tag to its ``core_basis`` (``()`` for
    a gene outside the core), in the canonical order of :data:`~funsuite_bgc_np.consolidation.models.CORE_BASES`."""

    core: CoreExtent
    bases: dict[str, tuple[CoreBasis, ...]]


def compute_core_extent(
    genes: Sequence[GeneFeature],
    predictions: Sequence[RawBGC],
    *,
    contig_length: int | None = None,
    captain_gene_ids: Collection[str] = (),
    parameters: CoreParameters | None = None,
) -> CoreResult:
    """The core extent of the BGC made of ``genes`` (its envelope's genes, each with its ``detector_support``) and the
    detector ``predictions`` merged into it. Pure: it reads the arguments and :data:`CORE_RULE_VERSION`, writes nothing, and the
    result does not depend on the order of ``predictions``. See the module docstring for the rule."""
    p = parameters or CoreParameters.from_defaults()
    ordered = sorted(genes, key=lambda gene: (gene.start, gene.end, gene.locus_tag))
    version = core_rule_version(p)
    captain_ids = set(captain_gene_ids)
    captains = [gene.locus_tag for gene in ordered if gene.locus_tag in captain_ids]
    in_bgc = {gene.locus_tag for gene in ordered}
    notes: list[str] = []

    basis: dict[str, set[CoreBasis]] = {gene.locus_tag: set() for gene in ordered}
    detector_predictions = [pred for pred in predictions if not is_annotator_tool(pred.tool_name)]

    # 1. Genes with enough detector types, counted as a tier counts them (CASSIS folded into antiSMASH, decision 57).
    for gene in ordered:
        support = gene.detector_support
        if support is not None and len(support.tier_types) >= p.min_detector_types:
            basis[gene.locus_tag].add("detector_types")

    # 2./3. Backbone genes and the tightest prediction that holds each of them.
    calls = {locus: tools for locus, tools in backbone_calls(detector_predictions).items() if locus in in_bgc}
    found = _candidates(ordered, detector_predictions, notes)
    sources: list[CoreBoundarySource] = []
    for backbone in sorted(calls, key=lambda tag: next(g.start for g in ordered if g.locus_tag == tag)):
        if p.backbone_in_core:
            basis[backbone].add("backbone_gene")
        extension = _extension_for(backbone, found)
        if extension is None:
            continue
        chosen, held = extension
        for locus in chosen.genes:
            basis[locus].add(chosen.basis)
        sources.append(
            CoreBoundarySource(
                backbone_gene=backbone, basis=chosen.basis, tool_name=chosen.tool_name, prediction_id=chosen.prediction_id,
                start=chosen.start, end=chosen.end, gene_count=len(chosen.genes), candidates=held, method=chosen.method,
            )
        )

    # 4. Runs: two core genes with no more than the run gap of unsupported genes between them are one run, and those genes
    #    join the core. Positions are indexes into the genes in coordinate order.
    core_positions = [i for i, gene in enumerate(ordered) if basis[gene.locus_tag]]
    runs: list[list[int]] = []
    for position in core_positions:
        if runs and position - runs[-1][-1] - 1 <= p.run_gap_genes:
            for between in range(runs[-1][-1] + 1, position):
                basis[ordered[between].locus_tag].add("gap_bridge")
            runs[-1].append(position)
        else:
            runs.append([position])

    run_records: list[CoreRun] = []
    for positions in runs:
        members = ordered[positions[0] : positions[-1] + 1]
        start = min(gene.start for gene in members)
        end = max(gene.end for gene in members)
        run_records.append(
            CoreRun(start=start, end=end, genes=[gene.locus_tag for gene in members], contig_edge=contig_edge(start, end, contig_length))
        )

    bases = {tag: tuple(word for word in CORE_BASES if word in words) for tag, words in basis.items()}
    if not run_records:
        core = CoreExtent(
            rule_version=version, status="empty", reason=_UNSUPPORTED_REASON.format(k=p.min_detector_types) if ordered
            else "the BGC has no gene records (no assembly gave its genes), so no gene can be in a core",
            backbone_genes=[], boundary_sources=[], starship_captain_genes=captains, notes=notes,
        )
        return CoreResult(core, bases)
    start = min(run.start for run in run_records)
    end = max(run.end for run in run_records)
    core = CoreExtent(
        rule_version=version,
        status="defined",
        start=start,
        end=end,
        gene_count=sum(len(run.genes) for run in run_records),
        contig_edge=_any_edge([run.contig_edge for run in run_records]),
        runs=run_records,
        backbone_genes=sorted(calls, key=lambda tag: next(g.start for g in ordered if g.locus_tag == tag)),
        boundary_sources=sources,
        starship_captain_genes=captains,
        notes=notes,
    )
    return CoreResult(core, bases)


def apply_core_to_genes(genes: Sequence[GeneFeature], bases: Mapping[str, Sequence[CoreBasis]]) -> None:
    """Write ``in_core`` and ``core_basis`` on every gene's ``detector_support`` (a gene with no support record gets an empty one:
    no detector put it inside a prediction, the same words a gene no detector predicts carries)."""
    for gene in genes:
        words = list(bases.get(gene.locus_tag, ()))
        support = gene.detector_support if gene.detector_support is not None else GeneSupport()
        gene.detector_support = support.model_copy(update={"in_core": bool(words), "core_basis": words})


# ------------------------------------------------------------------------------------------------------------------------
# What a step reads
# ------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GeneScopeView:
    """The genes of a BGC a step reads, and why: ``requested`` is what the step was asked for (``core`` or ``envelope``),
    ``used`` what it read, ``loci`` the locus tags it reads (``None``: every gene of the envelope, no restriction) and ``reason`` the
    sentence that says why ``used`` is not ``requested`` (``None`` when it is)."""

    requested: GeneScope
    used: GeneScope
    loci: frozenset[str] | None
    reason: str | None


#: Why a step asked for the core read the envelope: the BGC records no core (a report written before part (b)).
SCOPE_NO_CORE_RECORDED = (
    "this BGC records no core extent (its report was written by an earlier version), so the envelope was read, as before"
)


def gene_scope_view(bgc: ConsolidatedBGC, scope: GeneScope) -> GeneScopeView:
    """The genes ``bgc`` offers a step asked for ``scope``.

    ``envelope``: every gene (``loci`` ``None``; the genes of the BGC when it is a part of a split BGC, which shares its region with the
    others). ``core``: the genes of the core extent, or, for a BGC that records no core (a report written
    before part (b)), the whole envelope with ``used`` ``envelope`` and the reason, never a core inferred from the genes. An
    **empty** core (no gene met a rule) is read as it is: no gene, so the step finds no core protein for it and says so.
    """
    if scope == "envelope":
        # A part of a split BGC (T443 part c) lies in a region the other parts share, so a step that reads the region's files must be told
        # which genes are the part's: the BGC's own. A whole BGC keeps ``None`` (every gene, as before).
        loci = frozenset(gene.locus_tag for gene in bgc.genes) if bgc.split_from else None
        return GeneScopeView("envelope", "envelope", loci, None)
    if scope != "core":
        raise ValueError(f"gene scope must be one of 'core', 'envelope', not {scope!r}")
    core = bgc.core
    if core is None:
        return GeneScopeView("core", "envelope", None, SCOPE_NO_CORE_RECORDED)
    return GeneScopeView("core", "core", frozenset(tag for run in core.runs for tag in run.genes), None)


def gene_scope_loci(bgc: ConsolidatedBGC, scope: GeneScope) -> frozenset[str] | None:
    """The locus tags a step asked for ``scope`` reads, or ``None`` for every gene of the envelope
    (:func:`gene_scope_view`)."""
    return gene_scope_view(bgc, scope).loci

