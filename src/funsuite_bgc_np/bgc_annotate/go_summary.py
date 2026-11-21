"""The GO terms of the genes of a report, counted by GO slim and tested for over-representation (T792, ``docs/bgc_annotate.md`` §6.4; data dictionary §8.Q; rule BA-48).

The dataset the web loads holds no GO term, and the evidence endpoint serves a row only where a gene's summary cites it (18 of the 11,109 GO rows of the kept *Fusarium avenaceum*
run). The web also computes no statistic. So the run computes the summary once, after reconciliation, from the stamped ``go_term`` rows of the annotators that finished
(eggNOG-mapper and InterProScan: ``Annotator.go_terms``) and the pinned Gene Ontology release, and writes it as ``metadata.reconciliation.go_terms``.

What it does, and nothing else:

1. **A gene's terms.** The rows whose id the pinned release holds as current (``go_status``), without the rows the over-propagation rules tagged (``go_tags``), each by its primary id
   (``go_primary_id``), with every ancestor by ``is_a`` and ``part_of`` and without the three roots.
2. **The reference set.** The genes of the scope that carry at least one such term. On a genome the scope is the genes of the clusters (BGC Annotate annotates no other gene of a genome); on a
   Gene Prediction input it is every gene of the element.
3. **The test.** For each group of genes (the clusters of one consensus class of a genome; each cluster a detector called on a Gene Prediction input; one with no cluster has no group) and each term at least
   ``min_genes`` genes of the group carry: the one-sided hypergeometric test (Fisher's exact test, upper tail: ``scipy.stats.hypergeom.sf``) against the reference set, corrected by Benjamini and
   Hochberg within the group and the aspect. Every term below ``alpha`` is kept with its counts and both p-values; ``lead`` marks, in the order of the p-value, the first term of each line of
   descent.
4. **The GO slim counts.** The genes by term of one GO slim of the same ontology file, in the clusters and outside them.

It is pure: the runner hands it the rows by gene, the groups, the ontology and the settings; it reads no file, runs no tool and asks no server. **It informs nothing** (no role, class, level, EC, flag,
conflict or product reads the block), is derived on every run and is never cached. An enrichment of the clusters against the whole genome needs GO terms for every gene, which BGC Annotate does not
produce for a genome, and a single Starship is compared with nothing outside itself.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from ..consolidation.models import (
    GoGroupKind,
    GoGroupTest,
    GoInputKind,
    GoReferenceSet,
    GoRowCounts,
    GoSlimCounts,
    GoSlimTerm,
    GoTermsParameters,
    GoTermsRecord,
    GoTermTest,
)
from ..defaults import TOOL_DEFAULTS
from ..go_ontology import CURRENT, PRIMARY_QUALIFIER, STATUS_QUALIFIER, TAGS_QUALIFIER, GoOntology

#: The key of ``metadata.reconciliation`` that holds the record (BGC Annotate's report, and the dataset after the server's merge).
GO_TERMS_SUMMARY_KEY = "go_terms"

#: The feature type of a GO row (the annotators that carry them declare it in ``Annotator.go_terms``).
GO_TERM_FEATURE = "go_term"

#: The three root terms (molecular function, biological process, cellular component): every term is below one, so none says anything.
ROOTS: frozenset[str] = frozenset({"GO:0003674", "GO:0008150", "GO:0005575"})

#: What a block that was not assessed says when no annotator that carries GO terms finished in the run.
NO_SOURCE_REASON = "no annotator that carries GO terms (eggNOG-mapper, InterProScan) finished in this run"

#: ``reference_set`` of each kind of input.
REFERENCE_SET_OF_KIND: Mapping[GoInputKind, GoReferenceSet] = {"genome": "cluster_genes", "starship": "element_genes"}


class _Row(Protocol):
    annotator: str
    feature_type: str
    feature_id: str
    qualifiers: dict[str, Any]


class _Bgc(Protocol):
    bgc_id: str
    locus_tags: Sequence[str]
    consensus_class: str | None


@dataclass(frozen=True)
class GoSettings:
    """``TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]`` as read (a test passes its own)."""

    alpha: float
    min_genes_genome: int
    min_genes_sequence: int
    slim_subset: str
    lowest_listed: int

    @classmethod
    def from_defaults(cls) -> GoSettings:
        values = TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]
        return cls(
            alpha=float(values["alpha"]),
            min_genes_genome=int(values["min_genes_genome"]),
            min_genes_sequence=int(values["min_genes_sequence"]),
            slim_subset=str(values["slim_subset"]),
            lowest_listed=int(values["lowest_listed"]),
        )

    def min_genes(self, kind: GoInputKind) -> int:
        return self.min_genes_genome if kind == "genome" else self.min_genes_sequence

    def parameters(self, kind: GoInputKind) -> GoTermsParameters:
        return GoTermsParameters(alpha=self.alpha, min_genes=self.min_genes(kind), slim_subset=self.slim_subset, lowest_listed=self.lowest_listed)


@dataclass(frozen=True)
class GoGroup:
    """A group of genes to test: ``name`` (a consensus class, or a BGC id), what it is, how many clusters it holds and its locus tags."""

    name: str
    kind: GoGroupKind
    clusters: int
    locus_tags: frozenset[str]


def groups_of(kind: GoInputKind, bgcs: Iterable[_Bgc]) -> list[GoGroup]:
    """The groups the test is made for: **a genome**, the genes of the clusters of each consensus class, in the order the classes first appear; **a Gene Prediction input**, the genes of each
    cluster a detector called. A Gene Prediction input no detector called has no BGC (T823), so it has no group: the record then holds no test, and says so (``tests`` is empty), which is no
    finding of "nothing enriched" (no group was tested)."""
    detected = list(bgcs)
    if kind == "starship":
        return [GoGroup(bgc.bgc_id, "cluster", 1, frozenset(bgc.locus_tags)) for bgc in detected]
    by_class: dict[str, list[_Bgc]] = {}
    for bgc in detected:
        by_class.setdefault(bgc.consensus_class or "unclassified", []).append(bgc)
    return [GoGroup(name, "class", len(members), frozenset(tag for bgc in members for tag in bgc.locus_tags)) for name, members in by_class.items()]


def not_assessed(kind: GoInputKind, reason: str, settings: GoSettings, sources: Sequence[str] = ()) -> GoTermsRecord:
    """The record of a run that could not count or test (no GO source finished; the ontology cannot be read): the reason and nothing else."""
    return GoTermsRecord(status="not_assessed", reason=reason, kind=kind, reference_set=REFERENCE_SET_OF_KIND[kind], sources=sorted(sources), parameters=settings.parameters(kind))


def gene_terms(rows_by_gene: Mapping[str, Iterable[_Row]], ontology: GoOntology) -> tuple[dict[str, frozenset[str]], GoRowCounts]:
    """``(locus tag -> the terms of the gene, the rows read and left out)``. A gene's terms are its usable direct terms and every ancestor of them by ``is_a`` and ``part_of``, the three roots
    left out. A row is left out when the release does not hold its id as a current term (``not_current``: ``go_status`` is not ``current``, or the primary id is not a term of the release) or
    when the over-propagation rules tagged it (``tagged``); every other row is used. A gene whose every row is left out is not in the mapping."""
    direct: dict[str, set[str]] = {}
    read: Counter[str] = Counter()
    not_current = tagged = used = 0
    for locus_tag in sorted(rows_by_gene):
        for row in rows_by_gene[locus_tag]:
            if row.feature_type != GO_TERM_FEATURE:
                continue
            qualifiers = row.qualifiers or {}
            read[row.annotator] += 1
            primary = qualifiers.get(PRIMARY_QUALIFIER) or row.feature_id
            if qualifiers.get(STATUS_QUALIFIER) != CURRENT or primary not in ontology.terms:
                not_current += 1
            elif qualifiers.get(TAGS_QUALIFIER):
                tagged += 1
            else:
                direct.setdefault(locus_tag, set()).add(primary)
                used += 1
    terms: dict[str, frozenset[str]] = {}
    for locus_tag, own in direct.items():
        every = set(own)
        for term in own:
            every |= ontology.ancestors(term)
        terms[locus_tag] = frozenset(term for term in every - ROOTS if term in ontology.terms)  # an ancestor the release does not hold as a term (a truncated file) says nothing
    return terms, GoRowCounts(read=dict(sorted(read.items())), not_current=not_current, tagged=tagged, used=used)


def adjusted(p_values: Sequence[float]) -> list[float]:
    """Benjamini and Hochberg's adjusted p-values, in the order of ``p_values`` (the step-up procedure: from the largest p-value down, each adjusted value is the smaller of the one above it and
    ``p * n / rank``, starting at 1)."""
    n = len(p_values)
    order = sorted(range(n), key=lambda index: p_values[index])
    out, previous = [0.0] * n, 1.0
    for rank in range(n, 0, -1):
        index = order[rank - 1]
        previous = min(previous, p_values[index] * n / rank)
        out[index] = previous
    return out


def tally_group(
    terms_by_gene: Mapping[str, frozenset[str]],
    members: Collection[str],
    universe: Collection[str],
    in_universe: Mapping[str, int],
    ontology: GoOntology,
    min_genes: int,
) -> tuple[list[GoTermTest], int]:
    """Every term at least ``min_genes`` genes of the group carry: its counts, its p-value and its adjusted p-value (within the aspect), by p-value then id, and the number of the group's genes
    that carry a term. ``in_universe`` is the number of genes of ``universe`` that carry each term."""
    from scipy.stats import hypergeom  # here, not at the top: scipy is in the root environment (environment.yml) and is read only by a run that has GO terms to test

    inside = sorted(set(members) & set(universe))
    in_group: Counter[str] = Counter(term for gene in inside for term in terms_by_gene[gene])
    by_namespace: dict[str, list[tuple[str, int, float]]] = {}
    for term, count in sorted(in_group.items()):
        if count >= min_genes:
            p = min(1.0, float(hypergeom.sf(count - 1, len(universe), in_universe[term], len(inside))))
            by_namespace.setdefault(ontology.terms[term].namespace, []).append((term, count, p))
    tested: list[GoTermTest] = []
    for namespace, items in by_namespace.items():
        for (term, count, p), q in zip(items, adjusted([item[2] for item in items]), strict=True):
            tested.append(
                GoTermTest(
                    id=term,
                    name=ontology.terms[term].name,
                    namespace=namespace,  # type: ignore[arg-type]  # the three aspects of the Gene Ontology; the model refuses any other
                    group_genes=count,
                    group_size=len(inside),
                    set_genes=in_universe[term],
                    set_size=len(universe),
                    p=p,
                    p_adjusted=min(1.0, q),
                )
            )
    return sorted(tested, key=lambda row: (row.p, row.id)), len(inside)


def lead_terms(ontology: GoOntology, rows: Sequence[GoTermTest]) -> set[str]:
    """Of the terms of one test, in the order given, those that are neither an ancestor nor a descendant of a term kept before them (the first term of each line of descent)."""
    kept: list[str] = []
    for row in rows:
        if not any(row.id in ontology.ancestors(other) or other in ontology.ancestors(row.id) for other in kept):
            kept.append(row.id)
    return set(kept)


def build_go_terms(
    ontology: GoOntology,
    kind: GoInputKind,
    sources: Sequence[str],
    rows_by_gene: Mapping[str, Iterable[_Row]],
    gene_tags: Collection[str],
    groups: Sequence[GoGroup],
    settings: GoSettings,
) -> GoTermsRecord:
    """The record of ``metadata.reconciliation.go_terms`` (module docstring).

    ``rows_by_gene`` holds the ``go_term`` rows of each gene (every locus tag that carries the protein, the same rows each), ``gene_tags`` every gene of the scope, ``groups`` the groups to test
    (:func:`groups_of`) and ``sources`` the annotators that carry GO terms and finished in the run. The GO slim is counted over the annotated genes, ``cluster`` for those in a group and ``rest`` for
    the others; a pinned release with no term in ``settings.slim_subset`` is a block that was not assessed, never a slim of nothing.
    """
    slim_terms = ontology.subset_terms(settings.slim_subset) - ROOTS
    if not slim_terms:
        return not_assessed(kind, f"the pinned Gene Ontology release {ontology.release or ontology.data_version} holds no term of the GO slim {settings.slim_subset}", settings, sources)
    terms_by_gene, counts = gene_terms(rows_by_gene, ontology)
    everyone = set(gene_tags)
    universe = sorted(set(terms_by_gene) & everyone)
    in_universe: Counter[str] = Counter(term for gene in universe for term in terms_by_gene[gene])
    min_genes = settings.min_genes(kind)
    tests: list[GoGroupTest] = []
    for group in groups:
        rows, annotated = tally_group(terms_by_gene, group.locus_tags, universe, in_universe, ontology, min_genes)
        significant = [row for row in rows if row.p_adjusted < settings.alpha]
        leads = lead_terms(ontology, significant)
        kept = [row.model_copy(update={"lead": row.id in leads}) for row in significant]
        lowest = rows[: settings.lowest_listed] if not significant else []
        tests.append(
            GoGroupTest(
                group=group.name,
                group_kind=group.kind,
                clusters=group.clusters,
                genes=len(group.locus_tags & everyone),
                annotated=annotated,
                terms_tested=len(rows),
                significant=len(significant),
                terms=kept,
                lowest=lowest,
            )
        )
    in_cluster: set[str] = set().union(*(group.locus_tags for group in groups)) if groups else set()
    slim: dict[str, dict[Literal["cluster", "rest"], int]] = {}
    for gene in universe:
        side: Literal["cluster", "rest"] = "cluster" if gene in in_cluster else "rest"
        for term in terms_by_gene[gene] & slim_terms:
            slim.setdefault(term, {"cluster": 0, "rest": 0})[side] += 1
    slim_rows = sorted(
        (
            GoSlimTerm(id=term, name=ontology.terms[term].name, namespace=ontology.terms[term].namespace, **sides)  # type: ignore[arg-type]
            for term, sides in slim.items()
        ),
        key=lambda row: (row.namespace, -(row.cluster + row.rest), row.id),
    )
    return GoTermsRecord(
        status="assessed",
        kind=kind,
        reference_set=REFERENCE_SET_OF_KIND[kind],
        go_release=ontology.release,
        go_data_version=ontology.data_version,
        ontology_sha256=ontology.sha256,
        sources=sorted(sources),
        rows=counts,
        genes=len(everyone),
        annotated_genes=len(universe),
        parameters=settings.parameters(kind),
        tests=tests,
        slim=GoSlimCounts(subset=settings.slim_subset, terms=slim_rows),
    )
