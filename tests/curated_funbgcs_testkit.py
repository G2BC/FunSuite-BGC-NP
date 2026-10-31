"""A small SYNTHETIC curated FunBGCs table for the unit tier (T598): the entries and genes of the real ``refhits`` fixture of ``tests/fixtures/annotation/reference_homology/``
(``refs/funbgcs.refs.tsv``: the FunBGCs proteins the nine Af293 chromosome 6 proteins hit, trimmed from the pinned database), written as the ``funbgcs_clusters.jsonl`` that
``funsuite setup --tools curated_bgc`` installs (T596), in an asset root a test points ``FUNSUITE_CURATED_BGC_DIR`` at (as ``taxon_testkit`` does for the taxonomy).

Each entry of the fixture's references is a cluster whose genes are the fixture's proteins of that entry, in the order of their ids, with ``position_basis`` ``proteins_csv_order`` (the
entries are trimmed: a real entry has more genes, and positions where it has a GenBank record: ``tests/fixtures/funbgcs_entry/`` holds real ones). An ``FPROT`` entry is no cluster, as in
the real table. No manifest is written: ``funbgcs_entry_similarity.tables_provenance`` then records none, which is how a test's root differs from an installation.
"""

from __future__ import annotations

import json
from pathlib import Path

from funsuite_bgc_np.curated_bgc import POSITION_PROTEINS_CSV_ORDER, FunbgcsCluster, FunbgcsGene

REFS = Path(__file__).parent / "fixtures" / "annotation" / "reference_homology" / "refs" / "funbgcs.refs.tsv"
FILE = "funbgcs_clusters.jsonl"
MIBIG_REFS = REFS.parent / "mibig.refs.tsv"
MIBIG_FILE = "mibig_entries.jsonl"


def mibig_records_from_refs(refs: Path = MIBIG_REFS) -> list[dict]:
    """The MIBiG entries of a ``mibig.refs.tsv`` as the minimal ``mibig_entries.jsonl`` records T615 reads (``accession``, ``proteins`` in the file's order, no gene annotation)."""
    by_entry: dict[str, list[str]] = {}
    for line in refs.read_text(encoding="utf-8").splitlines():
        reference, _, _ = line.partition("\t")
        by_entry.setdefault(reference.partition(":")[0], []).append(reference)
    return [{"accession": entry, "proteins": proteins, "gene_annotations": []} for entry, proteins in sorted(by_entry.items())]


def clusters_from_refs(refs: Path = REFS) -> dict[str, FunbgcsCluster]:
    """The FBGC entries of a ``funbgcs.refs.tsv`` as :class:`FunbgcsCluster` (an ``FPROT`` entry is left out, as in the real table)."""
    by_entry: dict[str, list[dict]] = {}
    for line in refs.read_text(encoding="utf-8").splitlines():
        prot_id, _, text = line.partition("\t")
        meta = json.loads(text)
        entry = meta["source_details"]["funbgcs_entry"]
        if entry.startswith("FBGC"):
            by_entry.setdefault(entry, []).append({"prot_id": prot_id, **meta})
    clusters: dict[str, FunbgcsCluster] = {}
    for entry, members in sorted(by_entry.items()):
        members.sort(key=lambda meta: meta["prot_id"])
        genes = tuple(
            FunbgcsGene(order=index, prot_id=meta["prot_id"], name=meta.get("name"), position_basis=POSITION_PROTEINS_CSV_ORDER, sequence_key=f"synthetic-{meta['prot_id']}")
            for index, meta in enumerate(members, start=1)
        )
        clusters[entry] = FunbgcsCluster(
            fbgc_id=entry,
            organism=members[0].get("organism"),
            metabolite=members[0]["source_details"].get("metabolite"),
            position_basis=POSITION_PROTEINS_CSV_ORDER,
            genes=genes,
            gene_count=len(genes),
        )
    return clusters


def write_table(root: Path, clusters: dict[str, FunbgcsCluster] | None = None) -> Path:
    """Write ``funbgcs_clusters.jsonl`` and the minimal ``mibig_entries.jsonl`` (T615; one record a line, in id order) in ``root`` and return the root."""
    root.mkdir(parents=True, exist_ok=True)
    clusters = clusters if clusters is not None else clusters_from_refs()
    with (root / FILE).open("w", encoding="utf-8") as handle:
        for entry in sorted(clusters):
            handle.write(json.dumps(clusters[entry].to_dict(), sort_keys=True) + "\n")
    with (root / MIBIG_FILE).open("w", encoding="utf-8") as handle:
        for record in mibig_records_from_refs():
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    return root
