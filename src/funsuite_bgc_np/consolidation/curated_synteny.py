"""The synteny of a curated match, one pair schema for MIBiG and FunBGCs, and its collinearity (T599; curated pack 2026-10-30, board decision 68).

A BGC's match to a curated reference (a MIBiG entry, a FunBGCs entry) is a set of *pairs*, a gene of the BGC and the reference gene it matches. KnownClusterBlast records
them on ``MibigHit.synteny_genes`` (T164: ``source_locus``, ``target_locus``, ``identity``, ``target_start``, ``target_end``, ``target_strand``, the reference gene's place in
the reference cluster's own frame) and, since T598, ``reference_homology`` records them on each ``funbgcs_entry_similarity`` row. This module is the one place that says what a
pair is (:class:`~funsuite_bgc_np.consolidation.models.CuratedSyntenyPair`, :data:`PAIR_SCHEMA`) and how well a match's pairs keep the gene order of the BGC
(:func:`collinearity`, ``funsuite-heuristic:curated-collinearity``). The functions are pure: no file, no database, no tool.

**The pair** (``funsuite-curated-synteny-pair/1``): ``source_locus`` (the BGC's gene, by locus tag), ``target_locus`` (the reference gene: for FunBGCs its NCBI protein id, else
its ``PROT######`` id; for KnownClusterBlast upstream's own locus tag), ``target_name`` (the curated protein name, FunBGCs), ``identity`` (DIAMOND's percent identity, 0 to 100),
``target_start`` / ``target_end`` / ``target_strand`` (the reference gene's place, 1-based inclusive, strand ``1`` / ``-1``; ``null`` where there is none) and ``position_basis``
(where that place comes from: ``genbank``, the entry's own GenBank record; ``kcb_data``, the KnownClusterBlast database, whose frame rebases each reference cluster to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211); ``proteins_csv_order``, **no position at all, only the gene's order in the entry**, FunBGCs entries FBGC00801 onward; ``mibig_protein_order`` (T615), the same for a MIBiG 5.0rc1 entry, whose genes the curated table lists in order and never places). A pair of FunBGCs adds the
entry's gene order (``target_order``), the symbol (``target_gene``), the database's own id (``target_id``), the NCBI protein id, the place of the BGC's gene in the BGC
(``query_index``, ``query_start``, ``query_end``, ``query_strand``) and DIAMOND's two coverages and bit score. A KnownClusterBlast pair keeps exactly the fields it was stored
with (nothing is rewritten): it reads as a pair of this schema with ``position_basis`` ``kcb_data``, which :func:`kcb_pair_view` says.

**Collinearity** (:func:`collinearity`): the matched pairs, taken in the order of the BGC's genes, against the order of their reference genes. The reference order is the
reference gene's start where the pair has one, else its order in the entry; a pair with no reference place is not positioned. Over the positioned pairs, and only with at
least ``curated_collinearity_min_pairs`` (3) of them:

* ``kendall_tau`` (tau-b of the BGC order and the reference order; ``kendall_tau_abs`` is its absolute value): +1 the reference runs the way the BGC does, -1 the whole
  reference lies the other way round (stored on the other strand: one cluster, reversed), 0 no order in common. The absolute value is what tells an orthologous cluster from
  scattered best hits;
* ``inversions``: the pairs of genes whose order differs from the dominant direction, the smaller of the concordant and the discordant pairs of the permutation (a
  reference stored on the other strand is not penalised, a gene that jumped is);
* ``collinear_blocks``: the maximal runs of consecutive pairs (in BGC order) that keep one direction in the reference and one relative orientation (the product of the BGC
  gene's strand and the reference gene's strand, when both are recorded); ``block_sizes`` lists them in BGC order, ``largest_block_pairs`` is the biggest;
* ``reference_direction``: ``same`` or ``reverse`` (the sign of ``kendall_tau``), ``null`` when it is 0.

``query_extra_genes`` needs no reference place: the genes of the BGC that lie between the first and the last paired gene and have no pair. ``reason`` says why the order metrics
are ``null``. Nothing here is a claim of orthology or of identity of the clusters: it is how well the matched genes keep their order.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .models import CURATED_POSITION_BASES, CURATED_SYNTENY_PAIR_SCHEMA, heuristic_method

#: The shape of a synteny pair of a curated match (:class:`~funsuite_bgc_np.consolidation.models.CuratedSyntenyPair`), which T598 first recorded as
#: ``funsuite-curated-synteny-pair/0-t598-draft`` and T599 defined for both databases.
PAIR_SCHEMA = CURATED_SYNTENY_PAIR_SCHEMA
POSITION_GENBANK = "genbank"
POSITION_PROTEINS_CSV_ORDER = "proteins_csv_order"
POSITION_KCB_DATA = "kcb_data"
POSITION_MIBIG_PROTEIN_ORDER = "mibig_protein_order"
POSITION_BASES = CURATED_POSITION_BASES
#: What each position basis says of a reference gene's place, in the words the data dictionary and the web use.
POSITION_BASIS_MEANS = {
    POSITION_GENBANK: "the gene's place in the entry's own GenBank record (1-based inclusive)",
    POSITION_KCB_DATA: "the gene's place in the KnownClusterBlast database, in the reference cluster's own frame (position 1 is the MIBiG locus start, where the first gene starts in most entries, not all; 1-based inclusive)",
    POSITION_PROTEINS_CSV_ORDER: "no position: the entry has no GenBank record, only the order of its genes in FunBGCs' proteins.csv",
    POSITION_MIBIG_PROTEIN_ORDER: (
        "no position: the order of the MIBiG 5.0rc1 entry's proteins in the pinned refhits MIBiG database (MIBiG's own FASTA, or the NCBI record's CDS, in record order); "
        "the curated MIBiG table holds no gene position"
    ),
}

COLLINEARITY_METHOD = heuristic_method("curated-collinearity")
#: The version of the rule below; it changes with the rule, never with a number (the number is ``TOOL_DEFAULTS["bgc_annotate"]["curated_collinearity_min_pairs"]``).
COLLINEARITY_RULE_VERSION = "1"

#: The reference order of a pair is its start where it has one, else its order in the entry (``collinearity``'s ``reference_order_basis``).
ORDER_BASIS_START = "target_start"
ORDER_BASIS_ORDER = "target_order"

#: The keys a ``collinearity`` record holds, in the order they are written.
COLLINEARITY_KEYS = (
    "method",
    "rule_version",
    "min_pairs",
    "pairs",
    "pairs_positioned",
    "reference_order_basis",
    "kendall_tau",
    "kendall_tau_abs",
    "reference_direction",
    "inversions",
    "collinear_blocks",
    "largest_block_pairs",
    "block_sizes",
    "query_extra_genes",
    "query_span_genes",
    "reason",
)


def min_pairs() -> int:
    """``curated_collinearity_min_pairs`` of ``TOOL_DEFAULTS["bgc_annotate"]``: the positioned pairs a match needs for its order metrics."""
    value = TOOL_DEFAULTS["bgc_annotate"]["curated_collinearity_min_pairs"]
    if isinstance(value, bool) or not isinstance(value, int) or value < 2:
        raise ValueError(f"TOOL_DEFAULTS['bgc_annotate']['curated_collinearity_min_pairs'] is {value!r}: a whole number of at least 2")
    return value


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _strand(value: Any) -> int | None:
    """``1`` or ``-1``; anything else (``0``, ``None``, a string) is a strand that is not recorded."""
    return value if value in (1, -1) and not isinstance(value, bool) else None


def kcb_pair_view(pair: Mapping[str, Any]) -> dict[str, Any]:
    """A KnownClusterBlast pair (``MibigHit.synteny_genes``) read as a pair of :data:`PAIR_SCHEMA`: its own fields, unchanged, and ``position_basis`` ``kcb_data``.

    The stored pair is never rewritten (T164's fields stay what upstream gave): this is the view every reader uses, so a MIBiG ladder and a FunBGCs ladder are read by
    the same code. ``target_start`` / ``target_end`` / ``target_strand`` are ``None`` where upstream gave none.
    """
    return {
        "source_locus": pair.get("source_locus"),
        "target_locus": pair.get("target_locus"),
        "identity": pair.get("identity"),
        "target_start": pair.get("target_start"),
        "target_end": pair.get("target_end"),
        "target_strand": pair.get("target_strand"),
        "position_basis": POSITION_KCB_DATA,
    }


def reference_key(pair: Mapping[str, Any]) -> tuple[float | None, str | None]:
    """``(the pair's reference order key, its basis)``: its reference start where it has a complete and possible one (both ends, ``1 <= start <= end``), else its order in the entry, else ``(None, None)``."""
    start, end = _integer(pair.get("target_start")), _integer(pair.get("target_end"))
    if start is not None and end is not None and 1 <= start <= end:
        return float(start), ORDER_BASIS_START
    order = _integer(pair.get("target_order"))
    if order is not None and order >= 1:
        return float(order), ORDER_BASIS_ORDER
    return None, None


def _tau_b(queries: Sequence[float], references: Sequence[float]) -> tuple[float | None, int, int]:
    """``(tau-b, concordant pairs, discordant pairs)`` of two equally long sequences; ``tau-b`` is ``None`` when every pair is tied on one side."""
    n = len(queries)
    concordant = discordant = tied_q = tied_r = 0
    for i in range(n):
        for j in range(i + 1, n):
            dq, dr = queries[j] - queries[i], references[j] - references[i]
            if dq == 0 and dr == 0:
                tied_q += 1
                tied_r += 1
            elif dq == 0:
                tied_q += 1
            elif dr == 0:
                tied_r += 1
            elif (dq > 0) == (dr > 0):
                concordant += 1
            else:
                discordant += 1
    total = n * (n - 1) // 2
    denominator = math.sqrt((total - tied_q) * (total - tied_r))
    return (None if denominator == 0 else (concordant - discordant) / denominator), concordant, discordant


def _blocks(rows: Sequence[tuple[float, int | None]]) -> list[int]:
    """The sizes of the maximal runs of consecutive rows ``(reference key, relative orientation)`` (in BGC order) that keep one direction of the reference key and one relative
    orientation. A run's orientation is the first recorded one in it: a row with none recorded can neither join nor break a run on orientation alone; a tie in the reference
    key breaks it."""
    if not rows:
        return []
    sizes: list[int] = []
    size = 1
    direction = 0
    orientation = rows[0][1]
    for (previous, _), (key, rel) in zip(rows, rows[1:], strict=False):
        step = _sign(key - previous)
        compatible = step != 0 and (direction == 0 or step == direction) and (orientation is None or rel is None or rel == orientation)
        if compatible:
            size += 1
            direction = direction or step
            orientation = orientation if orientation is not None else rel
        else:
            sizes.append(size)
            size, direction, orientation = 1, 0, rel
    sizes.append(size)
    return sizes


def collinearity(
    pairs: Sequence[Mapping[str, Any]],
    query_genes: Sequence[tuple[str, Any]],
    *,
    minimum: int | None = None,
) -> dict[str, Any]:
    """The collinearity of one match (:data:`COLLINEARITY_METHOD`, the module's docstring), from its matched pairs and the BGC's genes.

    ``pairs`` are the matched pairs (one gene of the BGC to one reference gene each: the caller passes a one-to-one matching), each a mapping with ``source_locus`` and, where
    it has them, ``target_start`` / ``target_end`` / ``target_strand`` or ``target_order`` (:func:`reference_key`); ``query_genes`` are the BGC's genes ``(locus tag, strand)``
    in the BGC's order (a strand that is not ``1`` or ``-1`` is not recorded). A pair whose ``source_locus`` is not among ``query_genes`` is counted in ``pairs`` and in no
    other metric. ``minimum`` is the positioned pairs the order metrics need (default :func:`min_pairs`); below it they are ``None`` and ``reason`` says so.
    """
    floor = min_pairs() if minimum is None else minimum
    place = {tag: index for index, (tag, _) in enumerate(query_genes)}
    strand_of = {tag: _strand(strand) for tag, strand in query_genes}
    seen: set[str] = set()
    placed: list[tuple[int, Mapping[str, Any]]] = []
    for pair in pairs:
        tag = pair.get("source_locus")
        if isinstance(tag, str) and tag in place and tag not in seen:
            seen.add(tag)
            placed.append((place[tag], pair))
    placed.sort(key=lambda item: item[0])
    record: dict[str, Any] = {
        "method": COLLINEARITY_METHOD,
        "rule_version": COLLINEARITY_RULE_VERSION,
        "min_pairs": floor,
        "pairs": len(pairs),
        "pairs_positioned": 0,
        "reference_order_basis": None,
        "kendall_tau": None,
        "kendall_tau_abs": None,
        "reference_direction": None,
        "inversions": None,
        "collinear_blocks": None,
        "largest_block_pairs": None,
        "block_sizes": None,
        "query_extra_genes": None,
        "query_span_genes": None,
        "reason": None,
    }
    if placed:
        low, high = placed[0][0], placed[-1][0]
        record["query_span_genes"] = high - low + 1
        record["query_extra_genes"] = (high - low + 1) - len(placed)
    keyed = [(index, pair, *reference_key(pair)) for index, pair in placed]
    positioned = [(index, pair, key, basis) for index, pair, key, basis in keyed if key is not None]
    record["pairs_positioned"] = len(positioned)
    bases = {basis for _, _, _, basis in positioned}
    record["reference_order_basis"] = next(iter(bases)) if len(bases) == 1 else None
    if len(bases) > 1:
        record["reason"] = "the pairs' reference places are of two kinds (a start and an order): no order metric is made over a mixture"
        return record
    if len(positioned) < floor:
        record["reason"] = (
            f"{len(positioned)} of the {len(pairs)} pairs have a place in the BGC and a place in the reference; the order metrics need at least {floor}"
        )
        return record
    queries = [float(index) for index, _, _, _ in positioned]
    references = [key for _, _, key, _ in positioned]
    tau, concordant, discordant = _tau_b(queries, references)
    if tau is None:
        record["reason"] = "every pair is tied on the BGC side or the reference side: no order to compare"
        return record
    rows: list[tuple[float, int | None]] = []
    for index, pair, key, _ in positioned:
        query_strand, reference_strand = strand_of[query_genes[index][0]], _strand(pair.get("target_strand"))
        rows.append((key, None if query_strand is None or reference_strand is None else query_strand * reference_strand))
    sizes = _blocks(rows)
    record.update(
        {
            "kendall_tau": round(tau, 4),
            "kendall_tau_abs": round(abs(tau), 4),
            "reference_direction": None if tau == 0 else "same" if tau > 0 else "reverse",
            "inversions": min(concordant, discordant),
            "collinear_blocks": len(sizes),
            "largest_block_pairs": max(sizes),
            "block_sizes": sizes,
        }
    )
    return record


__all__ = [
    "COLLINEARITY_KEYS",
    "COLLINEARITY_METHOD",
    "COLLINEARITY_RULE_VERSION",
    "ORDER_BASIS_ORDER",
    "ORDER_BASIS_START",
    "PAIR_SCHEMA",
    "POSITION_BASES",
    "POSITION_BASIS_MEANS",
    "POSITION_GENBANK",
    "POSITION_KCB_DATA",
    "POSITION_MIBIG_PROTEIN_ORDER",
    "POSITION_PROTEINS_CSV_ORDER",
    "collinearity",
    "kcb_pair_view",
    "min_pairs",
    "reference_key",
]
