"""``crosswalk.tsv``: which FunBGCs entry is which MIBiG entry (T596).

The two protein sets are the ones ``refhits`` installed (its ``funbgcs`` and ``mibig`` databases): the proteins of the FBGC entries
of FunBGCs are searched with DIAMOND against the ``mibig`` database (the fungal active entries of MIBiG 5.0rc1), keeping the hits
at an identity of at least 95 % with both coverages of at least 90 % (:data:`~funsuite_bgc_np.defaults.TOOL_DEFAULTS`
``curated_bgc``), every hit (``--max-target-seqs 0``: a protein that MIBiG holds in several entries must reach every one of them).
For each pair of entries the hits are matched one to one (``scipy.sparse.csgraph.maximum_bipartite_matching``: no protein is
counted twice, the rule of the one-to-one similarity of T479), and the pair has ``shared_genes`` matched proteins. The relation
is ``same_locus`` when the shared genes are at least 0.80 of both entries' genes, ``overlapping_locus`` at least 0.50 of either,
``partial_overlap`` below. Nothing here is a FunSuite heuristic about biology beyond those two thresholds: the numbers of genes
are the entries' protein counts in the two databases.

Retired fungal MIBiG entries (T609): their proteins are translated from NCBI at setup (:mod:`.retired`) and indexed in a database of
the ``curated_bgc`` root, ``mibig_retired``, never in ``refhits``' ``mibig`` (which feeds BGC Annotate's donors; every retired entry is
``donor: false``). The same proteins are searched against it with the same parameters, and its pairs are rows with ``mibig_status:
retired``, ranked beside the active partners of the same FunBGCs entry. A retired partner is a dictionary and corroboration partner
only (board decision 68, D-C3). A retired entry with no protein (its locus could not be translated: the reason is in
``mibig_entries.jsonl`` and the content manifest) has no row, which says nothing about a counterpart.
"""

from __future__ import annotations

import csv
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import refhits_db
from ..reporting import TimeLimit, run_process
from .records import (
    BASIS_PROTEIN_SEARCH,
    CROSSWALK_COLUMNS,
    RELATION_OVERLAPPING_LOCUS,
    RELATION_PARTIAL_OVERLAP,
    RELATION_SAME_LOCUS,
    STATUS_ACTIVE,
    STATUS_RETIRED,
    CrosswalkRow,
)

#: The DIAMOND columns the crosswalk reads (the ones ``refhits`` reads, so :func:`refhits_db.parse_hits` types them).
HIT_COLUMNS = refhits_db.DIAMOND_COLUMNS


def search_options(parameters: Mapping[str, Any]) -> tuple[str, ...]:
    """The DIAMOND options of the crosswalk search from ``TOOL_DEFAULTS['curated_bgc']``: default sensitivity (a 95 % identity
    hit is found by the fast mode), one HSP per pair, every target."""
    return (
        "--id",
        _number(parameters["crosswalk_min_identity"]),
        "--query-cover",
        _number(parameters["crosswalk_min_query_coverage"]),
        "--subject-cover",
        _number(parameters["crosswalk_min_subject_coverage"]),
        "--max-target-seqs",
        "0",
        "--max-hsps",
        "1",
    )


def _number(value: float) -> str:
    return f"{value:g}"


def iter_fasta(path: Path) -> Iterator[tuple[str, str]]:
    """``(id, sequence)`` of each record of a FASTA file (the id is the first word of the header), in file order."""
    header: str | None = None
    chunks: list[str] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n").rstrip("\r")
            if line.startswith(">"):
                if header is not None:
                    yield header, "".join(chunks)
                header, chunks = line[1:].split()[0], []
            elif header is not None and line.strip():
                chunks.append(line.strip())
    if header is not None:
        yield header, "".join(chunks)


def run_search(database: Path, query: Path, parameters: Mapping[str, Any], threads: int, limit: TimeLimit) -> list[dict[str, Any]]:
    """DIAMOND blastp of ``query`` against the installed ``database`` (a DIAMOND database prefix). The hits are sorted (DIAMOND's
    order depends on its threads) so that the matching below does not."""
    binary = refhits_db.diamond_binary()
    with tempfile.TemporaryDirectory() as work:
        out = Path(work) / "hits.tsv"
        command = refhits_db.blastp_command(binary, database, query, out, Path(work), threads, search_options(parameters))
        result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"DIAMOND blastp on {database.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
        hits = refhits_db.parse_hits(out.read_text(encoding="utf-8") if out.is_file() else "")
    hits.sort(key=lambda hit: (hit["qseqid"], hit["sseqid"], -hit["bitscore"]))
    return hits


@dataclass(frozen=True)
class PairMatch:
    """The one-to-one match of a pair of entries: the matched proteins and the sum of their identities."""

    shared: int
    identity_sum: float


def match_pair(edges: Sequence[tuple[str, str, float]]) -> PairMatch:
    """The maximum one-to-one matching of the proteins of two entries from their hits ``(query, subject, percent identity)``:
    ``scipy``'s Hopcroft-Karp over the distinct proteins (deterministic for sorted input). A protein pair seen twice keeps its
    highest identity."""
    import numpy as np  # scipy is in the root environment (T479); imported here so that reading the tables needs neither
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import maximum_bipartite_matching

    best: dict[tuple[str, str], float] = {}
    for query, subject, identity in edges:
        best[(query, subject)] = max(identity, best.get((query, subject), 0.0))
    queries = sorted({q for q, _ in best})
    subjects = sorted({s for _, s in best})
    q_index = {name: i for i, name in enumerate(queries)}
    s_index = {name: i for i, name in enumerate(subjects)}
    rows = [q_index[q] for q, _ in best]
    columns = [s_index[s] for _, s in best]
    graph = csr_matrix((np.ones(len(best)), (rows, columns)), shape=(len(queries), len(subjects)))
    matched = maximum_bipartite_matching(graph, perm_type="column")  # per query: the subject index, -1 when unmatched
    pairs = [(queries[i], subjects[j]) for i, j in enumerate(matched) if j >= 0]
    return PairMatch(len(pairs), sum(best[pair] for pair in pairs))


def relation_of(shared: int, funbgcs_genes: int, mibig_genes: int, parameters: Mapping[str, Any]) -> str:
    """``same_locus`` (the shared genes are at least ``crosswalk_same_locus_min_fraction`` of both entries' genes),
    ``overlapping_locus`` (at least ``crosswalk_overlapping_min_fraction`` of either) or ``partial_overlap``."""
    of_funbgcs, of_mibig = shared / funbgcs_genes, shared / mibig_genes
    same = float(parameters["crosswalk_same_locus_min_fraction"])
    overlap = float(parameters["crosswalk_overlapping_min_fraction"])
    if of_funbgcs >= same and of_mibig >= same:
        return RELATION_SAME_LOCUS
    if of_funbgcs >= overlap or of_mibig >= overlap:
        return RELATION_OVERLAPPING_LOCUS
    return RELATION_PARTIAL_OVERLAP


def build_rows(
    hits: Sequence[Mapping[str, Any]],
    funbgcs_entry_of: Mapping[str, str],
    mibig_entry_of: Mapping[str, str],
    funbgcs_genes: Mapping[str, int],
    mibig_genes: Mapping[str, int],
    parameters: Mapping[str, Any],
    mibig_status_of: Mapping[str, str] | None = None,
) -> list[CrosswalkRow]:
    """The crosswalk rows of ``hits`` (query: a FunBGCs protein id, subject: a MIBiG reference id of an active or, with ``mibig_status_of``
    (entry -> status; an entry it lacks is active), a retired entry): one per pair of entries with
    at least ``crosswalk_min_shared_genes`` matched proteins, ranked within each FunBGCs entry (the most shared genes, then the
    larger smaller-fraction, then the accession), sorted by FunBGCs entry and rank."""
    edges: dict[tuple[str, str], list[tuple[str, str, float]]] = {}
    for hit in hits:
        pair = (funbgcs_entry_of[hit["qseqid"]], mibig_entry_of[hit["sseqid"]])
        edges.setdefault(pair, []).append((hit["qseqid"], hit["sseqid"], float(hit["pident"])))
    minimum = int(parameters["crosswalk_min_shared_genes"])
    scored: list[tuple[str, str, int, float, int, int]] = []
    for (funbgcs, mibig), pair_edges in sorted(edges.items()):
        match = match_pair(pair_edges)
        if match.shared >= minimum:
            scored.append((funbgcs, mibig, match.shared, match.identity_sum / match.shared, funbgcs_genes[funbgcs], mibig_genes[mibig]))
    rows: list[CrosswalkRow] = []
    for funbgcs in sorted({item[0] for item in scored}):
        partners = [item for item in scored if item[0] == funbgcs]
        partners.sort(key=lambda p: (-p[2], -min(p[2] / p[4], p[2] / p[5]), p[1]))
        for rank, (_, mibig, shared, identity, n_funbgcs, n_mibig) in enumerate(partners, start=1):
            rows.append(
                CrosswalkRow(
                    funbgcs_entry=funbgcs,
                    mibig_entry=mibig,
                    mibig_status=(mibig_status_of or {}).get(mibig, STATUS_ACTIVE),
                    rank=rank,
                    relation=relation_of(shared, n_funbgcs, n_mibig, parameters),
                    shared_genes=shared,
                    funbgcs_genes=n_funbgcs,
                    mibig_genes=n_mibig,
                    fraction_of_funbgcs=shared / n_funbgcs,
                    fraction_of_mibig=shared / n_mibig,
                    mean_identity=identity,
                    basis=BASIS_PROTEIN_SEARCH,
                )
            )
    return rows


def crosswalk_summary(rows: Sequence[CrosswalkRow], funbgcs_entries: int, mibig_entries_with_proteins: int) -> dict[str, Any]:
    """The counts the manifest records: the pairs by relation and, for each FunBGCs entry, its best partner (rank 1)."""
    best = [row for row in rows if row.rank == 1]
    by_relation = {relation: sum(1 for row in best if row.relation == relation) for relation in (RELATION_SAME_LOCUS, RELATION_OVERLAPPING_LOCUS, RELATION_PARTIAL_OVERLAP)}
    close = {RELATION_SAME_LOCUS, RELATION_OVERLAPPING_LOCUS}
    return {
        "pairs": len(rows),
        "pairs_by_relation": {relation: sum(1 for row in rows if row.relation == relation) for relation in by_relation},
        "funbgcs_entries": funbgcs_entries,
        "funbgcs_entries_with_a_partner": len({row.funbgcs_entry for row in rows}),
        "funbgcs_entries_without_a_partner": funbgcs_entries - len({row.funbgcs_entry for row in rows}),
        "best_partner_by_relation": by_relation,
        "pairs_by_status": {status: sum(1 for row in rows if row.mibig_status == status) for status in (STATUS_ACTIVE, STATUS_RETIRED)},
        "mibig_entries_with_proteins": mibig_entries_with_proteins,
        "mibig_entries_with_a_same_locus_or_overlapping_partner": len({row.mibig_entry for row in rows if row.relation in close and row.mibig_status == STATUS_ACTIVE}),
        "mibig_entries_with_any_partner": len({row.mibig_entry for row in rows if row.mibig_status == STATUS_ACTIVE}),
        "retired_entries_with_any_partner": len({row.mibig_entry for row in rows if row.mibig_status == STATUS_RETIRED}),
    }


def read_crosswalk(path: Path) -> list[CrosswalkRow]:
    """The rows of ``crosswalk.tsv``."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != CROSSWALK_COLUMNS:
            raise ValueError(f"{Path(path).name} does not have the columns {', '.join(CROSSWALK_COLUMNS)}")
        return [CrosswalkRow.from_row(row) for row in reader]


def crosswalk_text(rows: Sequence[CrosswalkRow]) -> str:
    """The text of ``crosswalk.tsv``: the header and one line per row, in the order given."""
    lines = ["\t".join(CROSSWALK_COLUMNS)]
    for row in rows:
        values = row.to_row()
        lines.append("\t".join(values[column] for column in CROSSWALK_COLUMNS))
    return "\n".join(lines) + "\n"

