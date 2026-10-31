"""Rebuild ``web/src/tests/curatedSynteny.records.json`` (T599): the real BGCs of Af293 chromosome 6 whose Synteny tab draws a MIBiG hit and FunBGCs entries.

usage (python, standard library only)::

    python tests/fixtures/curated_synteny/build_web_records.py <results>/NC_007199.1 web/src/tests/curatedSynteny.records.json

``<results>/NC_007199.1`` is a COPY of the NC_007199.1 tree whose BGC Annotate run was re-derived on the T599 branch from its cached reference_homology rows (no search:
``funbgcs_entry_similarity`` rows with the pairs of ``funsuite-curated-synteny-pair/1`` and their collinearity) and whose consolidated report got the ``collinearity`` of
each stored KnownClusterBlast top hit from ``consolidation.mibig_label.hit_collinearity``, the function the merger now calls (a real re-consolidation runs BGC Mining's tools).
Each record is what the server would serve for that BGC (its genes with their coordinates and strands, the consolidation's ``mibig_top_hit``, BGC Annotate's summary with the
few BGC-level rows the Synteny tab reads) and the body ``GET /api/results/annotation-context`` answers for it, unchanged. The rows kept are the best ``KEEP_ROWS`` FunBGCs
entries of each BGC, in the server's own row shape.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

KEEP_ROWS = 3
BGCS = {
    "gliotoxin_both_sources": "BGC_007a_NC_007199.1",  # KnownClusterBlast BGC0003307.1 (12 pairs, |tau| 1.0) and FBGC00058 (12 pairs, |tau| 1.0); FBGC00592 is an eligible entry with |tau| 0.17
    "fumisoquin_funbgcs_and_a_two_pair_hit": "BGC_003_NC_007199.1",  # FBGC00189 7 of 7 collinear; the MIBiG hit has 2 pairs: no order metric
    "terpene_part_two_genes": "BGC_007b_NC_007199.1",  # no MIBiG hit; FunBGCs entries of 2 matched genes: no order metric
}
GENE_KEYS = ("locus_tag", "start", "end", "strand", "function", "is_core", "gene_name", "product")


def main(sample: Path, out: Path) -> None:
    annotate = json.loads((sample / "bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    consolidated = json.loads((sample / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
    summaries = {b["bgc_id"]: b for b in annotate["bgcs"]}
    bgcs = {b["consolidated_id"]: b for b in consolidated["bgcs"]}
    records = {}
    for name, bgc_id in BGCS.items():
        summary, bgc = summaries[bgc_id], bgcs[bgc_id]
        rows = [row for row in summary["context_rows"].values() if row["feature_type"] == "funbgcs_entry_similarity"]
        rows.sort(key=lambda row: row["qualifiers"]["rank"])
        kept = {row["evidence_id"]: row for row in rows[:KEEP_ROWS]}
        records[name] = {
            "consolidated_id": bgc_id,
            "consensus_class": bgc["consensus_class"],
            "genes": [{key: gene.get(key) for key in GENE_KEYS} for gene in bgc["genes"]],
            "mibig_top_hit": bgc.get("mibig_top_hit"),
            "funbgcs_similar_bgc": bgc.get("funbgcs_similar_bgc"),
            "annotation": {key: summary[key] for key in ("bgc_id", "locus_tags", "tools_run", "mibig_analogue", "method")},
            "context_rows_response": {"sample": "NC_007199.1", "bgc_id": bgc_id, "count": len(kept), "context_rows": kept, "source": "bgc_annotate/bgc_annotate.json"},
        }
    record = {
        "source": "Af293 chromosome 6 (RefSeq NC_007199.1): a copy of the NC_007199.1 tree of 2026-10-29 with BGC Annotate re-derived from its cached rows on the T599 branch; built by "
        "tests/fixtures/curated_synteny/build_web_records.py",
        "records": records,
    }
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
