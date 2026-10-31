"""Where the genes of a MIBiG 5.0rc1 entry lie (T625): a pinned column of the curated MIBiG table, built at setup from the KnownClusterBlast 5.0 build.

``curated_bgc`` keeps, for each entry that has proteins in the ``refhits`` database ``mibig``, the proteins' reference ids (``<accession>:<protein id>``) in the
order of that database. MIBiG's JSON holds no gene position, but the KnownClusterBlast 5.0 build that ``funsuite setup --tools kcb_mibig5`` installs does: its
``proteins.fasta`` has one record per gene of each entry, with this header (verified on the installed file, 42,928 records)::

    >BGC0003307.1|c1|1211-2273|-|AAW03299.1|GliT|AAW03299.1
     accession.version | cluster | start-end | strand | id | name | id

``start`` and ``end`` are 1-based inclusive in the reference cluster's own frame (what antiSMASH's ``kcb_data`` pairs carry), ``strand`` is ``+`` or ``-``. The id of
field 5 is the NCBI protein id for most entries and the locus tag for 223 of 451 (``PENPOL_c002G07872``), while the reference id of ``refhits`` carries the protein id
of MIBiG 4.0's FASTA or of the NCBI record, so the genes are tied **by the protein sequence** within the entry (451 of 451 entries tie every protein; ties among
identical sequences go to the same id first, then to the earlier gene), never by the id alone. An entry that cannot be tied completely, has no KnownClusterBlast
record, or has several clusters (their frames would overlap) gets no positions and the reason is in the manifest: its pairs keep ``mibig_protein_order``.

Nothing here is computed from the genome: the numbers are KnownClusterBlast's own (``position_basis`` ``kcb_data``).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: ``position_basis`` of a pair whose entry has positions (:data:`~funsuite_bgc_np.consolidation.curated_synteny.POSITION_KCB_DATA`).
POSITION_BASIS = "kcb_data"

_HEADER = re.compile(r"^(?P<accession>BGC\d{7})\.(?P<version>\d+)\|(?P<cluster>c\d+)\|(?P<start>\d+)-(?P<end>\d+)\|(?P<strand>[+-])\|(?P<id>[^|]+)\|(?P<name>[^|]*)\|(?P<id2>[^|]+)$")

REASON_NO_RECORD = "no_kcb_record"
REASON_NOT_TIED = "protein_not_tied"
REASON_SEVERAL_CLUSTERS = "several_clusters"


class KcbHeaderError(ValueError):
    """A header of ``proteins.fasta`` that is not the format above: the build stops, nothing is guessed."""


@dataclass(frozen=True)
class KcbGene:
    cluster: str
    start: int
    end: int
    strand: int
    protein_id: str
    name: str
    sequence: str


def read_kcb_proteins(path: Path) -> dict[str, list[KcbGene]]:
    """The genes of every entry of a KnownClusterBlast ``proteins.fasta`` by accession (no version), in file order."""
    genes: dict[str, list[KcbGene]] = defaultdict(list)
    header: re.Match[str] | None = None
    lines: list[str] = []

    def flush() -> None:
        if header is not None:
            genes[header["accession"]].append(
                KcbGene(header["cluster"], int(header["start"]), int(header["end"]), 1 if header["strand"] == "+" else -1, header["id"], header["name"], "".join(lines).rstrip("*"))
            )

    with path.open(encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            line = raw.rstrip("\n")
            if line.startswith(">"):
                flush()
                header = _HEADER.match(line[1:])
                if header is None:
                    raise KcbHeaderError(f"{path}:{number}: not a KnownClusterBlast protein header: {line[:120]!r}")
                if int(header["start"]) < 1 or int(header["end"]) < int(header["start"]):
                    raise KcbHeaderError(f"{path}:{number}: not a span of bases: {header['start']}-{header['end']}")
                lines = []
            elif header is not None:
                lines.append(line.strip())
    flush()
    return dict(genes)


def read_reference_proteins(path: Path) -> dict[str, list[tuple[str, str]]]:
    """From the ``refhits`` FASTA of ``mibig``: for each entry, ``(reference id, sequence)`` in file order (the ids are ``<accession>:<protein id>``)."""
    out: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for name, sequence in _fasta(path):
        reference = name.split()[0]
        out[reference.partition(":")[0]].append((reference, sequence.rstrip("*")))
    return dict(out)


def _fasta(path: Path) -> Iterator[tuple[str, str]]:
    name: str | None = None
    parts: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    yield name, "".join(parts)
                name, parts = line[1:], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        yield name, "".join(parts)


def tie_entry(references: Sequence[tuple[str, str]], genes: Sequence[KcbGene]) -> list[KcbGene] | None:
    """The KnownClusterBlast gene of each reference protein (same order as ``references``), or ``None`` when a protein has no gene with its sequence. A gene is used once."""
    by_sequence: dict[str, list[int]] = defaultdict(list)
    for index, gene in enumerate(genes):
        by_sequence[gene.sequence].append(index)
    used: set[int] = set()
    tied: list[KcbGene] = []
    for reference, sequence in references:
        protein_id = reference.partition(":")[2]
        free = [i for i in by_sequence.get(sequence, ()) if i not in used]
        if not free:
            return None
        chosen = next((i for i in free if genes[i].protein_id == protein_id), free[0])
        used.add(chosen)
        tied.append(genes[chosen])
    return tied


def entry_positions(references: Sequence[tuple[str, str]], genes: Sequence[KcbGene]) -> tuple[list[dict[str, Any]] | None, str | None]:
    """``(positions, reason)`` of one entry: one ``{"id", "start", "end", "strand", "order"}`` for each reference protein, ``order`` the 1-based place of the gene by start in the
    entry's cluster, or ``(None, reason)``."""
    if not genes:
        return None, REASON_NO_RECORD
    if len({gene.cluster for gene in genes}) > 1:
        return None, REASON_SEVERAL_CLUSTERS
    tied = tie_entry(references, genes)
    if tied is None:
        return None, REASON_NOT_TIED
    ranked = sorted(range(len(tied)), key=lambda i: (tied[i].start, tied[i].end, i))
    order = {index: place for place, index in enumerate(ranked, start=1)}
    return [
        {"id": reference, "start": gene.start, "end": gene.end, "strand": gene.strand, "order": order[index]}
        for index, ((reference, _), gene) in enumerate(zip(references, tied, strict=True))
    ], None


def build_positions(
    references: Mapping[str, Sequence[tuple[str, str]]], kcb: Mapping[str, Sequence[KcbGene]], wanted: Sequence[str]
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """The positions of every entry in ``wanted`` that has proteins, and the summary the manifest records (entries with and without positions, the reasons, and the entries
    whose order in the ``refhits`` database is not the order of their genes in the cluster)."""
    positions: dict[str, list[dict[str, Any]]] = {}
    reasons: dict[str, str] = {}
    for accession in sorted(wanted):
        refs = references.get(accession)
        if not refs:
            continue
        found, reason = entry_positions(refs, kcb.get(accession, ()))
        if found is None:
            reasons[accession] = str(reason)
        else:
            positions[accession] = found
    reorder = sorted(a for a, rows in positions.items() if [row["order"] for row in rows] != sorted(row["order"] for row in rows))
    summary = {
        "entries_with_positions": len(positions),
        "entries_without_positions": len(reasons),
        "genes_with_positions": sum(len(rows) for rows in positions.values()),
        "without_by_reason": {reason: sorted(a for a, r in reasons.items() if r == reason) for reason in sorted(set(reasons.values()))},
        "entries_whose_refhits_order_is_not_the_cluster_order": len(reorder),
        "basis": POSITION_BASIS,
    }
    return positions, summary
