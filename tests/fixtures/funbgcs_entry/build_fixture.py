"""Rebuild ``nc_007199_1_inputs.json`` and ``funbgcs_clusters.jsonl`` of this directory (T598).

usage (with the funsuite package importable)::

    python tests/fixtures/funbgcs_entry/build_fixture.py <results>/NC_007199.1 <curated_bgc asset root> tests/fixtures/funbgcs_entry

``<results>/NC_007199.1`` is a BGC Annotate run of *A. fumigatus* Af293 chromosome 6 (RefSeq NC_007199.1; the BGC Mining report, its GenBank and the kept DIAMOND table
``bgc_annotate/raw/reference_homology/<chunk>/diamond_funbgcs.tsv`` of the ``reference_homology`` run); ``<curated_bgc asset root>`` an installation of ``funsuite setup --tools
curated_bgc`` (T596, builder version 2). The scope is the one ``bgc_annotate.load_scope`` reads (the genes of the ten BGCs, their sequence keys, core genes and core extents,
FunBGCeX's calls); the hits are DIAMOND's own FunBGCs rows for those proteins (``--ultra-sensitive --max-target-seqs 25 --query-cover 50 --subject-cover 50``), unchanged; the
clusters are the entries of the curated table that at least two genes of one BGC hit at the default rule's numbers (identity 0.30, query coverage 0.25), as the T596 records
(positions and all; the exon lists, the GenBank translation's key and product, the translation check and the length dropped: nothing reads them here). Nothing is invented; the same inputs give the same bytes.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from collections import defaultdict
from pathlib import Path

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import load_scope
from funsuite_bgc_np.curated_bgc import load_funbgcs_clusters, load_manifest
from funsuite_bgc_np.defaults import TOOL_DEFAULTS


def main(sample: Path, curated_root: Path, out: Path) -> None:
    section = TOOL_DEFAULTS["bgc_annotate"]
    min_identity, min_coverage = float(section["funbgcs_entry_min_identity"]), float(section["funbgcs_entry_min_query_coverage"])
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    clusters = load_funbgcs_clusters(curated_root)
    owner = {gene.prot_id: entry for entry, cluster in clusters.items() for gene in cluster.genes}
    (table,) = sorted((sample / "bgc_annotate" / "raw" / "reference_homology").glob("*/diamond_funbgcs.tsv"))
    by_key: dict[str, list[dict]] = defaultdict(list)
    for line in table.read_text(encoding="utf-8").splitlines():
        qseqid, sseqid, pident, _length, _qlen, _slen, *_rest = line.split("\t")
        fields = line.split("\t")
        # qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp (refhits_db.OUTPUT_FORMAT)
        by_key[qseqid].append(
            {
                "reference": sseqid,
                "identity": round(float(pident) / 100.0, 6),
                "q_coverage": round(float(fields[12]) / 100.0, 6),
                "t_coverage": round(float(fields[13]) / 100.0, 6),
                "bitscore": float(fields[11]),
            }
        )
    hits: dict[str, list[dict]] = {}
    for key, protein in scope.proteins.items():
        for tag in protein.locus_tags:
            hits[tag] = sorted(by_key.get(key, []), key=lambda hit: (-hit["bitscore"], hit["reference"]))
    kept: set[str] = set()
    for bgc in scope.bgcs:
        genes_by_entry: dict[str, set[str]] = defaultdict(set)
        for tag in bgc.locus_tags:
            for hit in hits.get(tag, []):
                entry = owner.get(hit["reference"])
                if entry is not None and hit["identity"] >= min_identity and hit["q_coverage"] >= min_coverage:
                    genes_by_entry[entry].add(tag)
        kept.update(entry for entry, genes in genes_by_entry.items() if len(genes) >= 2)
    bgcs = []
    for bgc in scope.bgcs:
        bgcs.append(
            {
                "bgc_id": bgc.bgc_id,
                "scaffold": bgc.scaffold,
                "start": bgc.start,
                "end": bgc.end,
                "locus_tags": list(bgc.locus_tags),
                "core_locus_tags": list(bgc.core_locus_tags),
                "core_extent_locus_tags": None if bgc.core_extent_locus_tags is None else list(bgc.core_extent_locus_tags),
                "gene_coordinates": {tag: list(coordinates) for tag, coordinates in bgc.gene_coordinates.items()},
                "funbgcex_similar_bgc": dict(bgc.funbgcex_similar_bgc) if bgc.funbgcex_similar_bgc else None,
            }
        )
    manifest = load_manifest(curated_root)
    record = {
        "source": "Af293 chromosome 6 (RefSeq NC_007199.1), a BGC Annotate run of 2026-10-29 (reference_homology's kept DIAMOND table against FunBGCs 2026-10-02+654b43f) and the curated FunBGCs table of builder version "
        f"{manifest['builder_version']} (T596); built by tests/fixtures/funbgcs_entry/build_fixture.py",
        "release": "2026-10-02+654b43f",
        "diamond_options": "blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50",
        "entries_kept_because": f"two or more genes of one BGC hit them at identity >= {min_identity} and query coverage >= {min_coverage}",
        "bgcs": bgcs,
        "hits": {tag: [hit for hit in rows if owner.get(hit["reference"]) in kept] for tag, rows in sorted(hits.items())},
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "nc_007199_1_inputs.json").write_text(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    with (out / "funbgcs_clusters.jsonl").open("w", encoding="utf-8") as handle:
        for entry in sorted(kept):
            cluster = clusters[entry]
            trimmed = dataclasses.replace(cluster, genes=tuple(dataclasses.replace(gene, exons=(), genbank_sequence_key=None, genbank_product=None, translation_agrees=None, length=None) for gene in cluster.genes))
            handle.write(json.dumps(trimmed.to_dict(), sort_keys=True, separators=(",", ":")) + "\n")
    print(f"{len(kept)} entries, {sum(len(rows) for rows in record['hits'].values())} hits, {len(bgcs)} BGCs")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
