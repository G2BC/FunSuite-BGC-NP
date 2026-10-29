"""Rebuild ``af293_top_hits.json`` and ``af293_kcb_rankings.json`` from a real *A. fumigatus* Af293 results tree (T479).

    python build_fixture.py <results/GCF_000002655.1 consolidated with the T479 code and the split switched off> <out dir>

``af293_kcb_rankings.json``: every ranked KnownClusterBlast entry of antiSMASH 8.0.4's JSON (``antismash/<sample>.json``,
``records[].modules["antismash.modules.clusterblast"].knowncluster.results[].ranking``), in the JSON's own shape (reference
cluster with its ``tags``, score parts with the ``pairings``) cut to the keys the parser reads. 123 entries.

``af293_top_hits.json``: the 27 BGCs of the consolidation made without the T443 part (c) split (53 BGCs, 27 with a MIBiG top
hit; the card's measurement), each with the locus tags of its genes, the genes of its core extent (T443 part b; ``null`` when
the report records none), the core genes of the prediction that made its top hit, and that hit exactly as the producer wrote it
(``mibig_top_hit``) minus the keys ``consolidation.mibig_label`` adds. Nothing is edited: a test applies the rule to these inputs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DERIVED = {
    "ref_genes_hit", "ref_genes_matched", "similarity_one_to_one", "overcount", "query_genes_hit", "query_genes_in_bgc",
    "query_gene_coverage", "query_genes_hit_in_core", "query_genes_in_core", "query_gene_coverage_core", "query_coverage_basis",
    "query_coverage", "core_gene_hit", "pairs_outside_bgc", "label_eligible", "label_reason", "label_failed", "label_flags",
    "label_detail", "known_cluster", "derived_by",
}


def main(tree: Path, out: Path) -> None:
    report = json.loads((tree / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
    antismash = json.loads((tree / "antismash" / f"{report['sample_id']}.json").read_text(encoding="utf-8"))
    rankings = []
    for record in antismash["records"]:
        module = record["modules"].get("antismash.modules.clusterblast")
        if not module:
            continue
        known = module["knowncluster"]
        for result in known["results"]:
            for reference, scoring in result["ranking"]:
                rankings.append(
                    {
                        "record": record["id"],
                        "region_number": result["region_number"],
                        "data_version": known["data_version"],
                        "reference": {k: reference[k] for k in ("accession", "cluster_label", "description", "cluster_type", "tags")},
                        "scoring": {
                            **{k: scoring[k] for k in ("hits", "core_gene_hits", "blast_score", "synteny_score", "core_bonus", "similarity")},
                            "pairings": [
                                [entry, index, {k: subject.get(k) for k in ("name", "perc_ident", "start", "end", "strand")}]
                                for entry, index, subject in scoring["pairings"]
                            ],
                        },
                    }
                )
    tops = []
    for bgc in report["bgcs"]:
        hit = bgc.get("mibig_top_hit")
        if not hit:
            continue
        core: set[str] = set()
        for prediction in bgc["tool_predictions"]:
            first = (prediction["metadata"].get("mibig_hits") or [None])[0]
            if first and first["accession"] == hit["accession"] and first["synteny_genes"] == hit["synteny_genes"]:
                core |= set(prediction["metadata"].get("core_genes") or [])
        extent = bgc.get("core")
        tops.append(
            {
                "bgc_id": bgc["consolidated_id"],
                "genes": [gene["locus_tag"] for gene in bgc["genes"]],
                "core_extent_genes": None if extent is None else [tag for run in extent["runs"] for tag in run["genes"]],
                "core_genes": sorted(core),
                "hit": {k: v for k, v in hit.items() if k not in DERIVED},
            }
        )
    (out / "af293_kcb_rankings.json").write_text(json.dumps(rankings, separators=(",", ":")) + "\n", encoding="utf-8")
    (out / "af293_top_hits.json").write_text(json.dumps(tops, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(rankings)} ranked entries, {len(tops)} BGCs with a top hit")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
