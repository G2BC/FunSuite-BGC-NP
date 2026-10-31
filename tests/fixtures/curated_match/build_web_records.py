"""Rebuild ``web/src/tests/curatedMatch.records.json`` (T600): the real BGC summaries of Af293 chromosome 6 whose BGC Annotate tab words a curated match.

usage (python, standard library only)::

    python tests/fixtures/curated_match/build_web_records.py <results>/NC_007199.1 web/src/tests/curatedMatch.records.json

``<results>/NC_007199.1`` is a COPY of the NC_007199.1 tree of 2026-10-29 whose BGC Annotate run was re-derived on the T600 branch from its cached reference_homology rows
(no search, no tool: ``antismash_harvest``, ``context_ingest``, ``reference_homology`` and ``curated_match`` over the user's installed curated tables). Each record is what the
server would serve for that BGC: its genes with their coordinates, the consolidation's ``mibig_top_hit`` and ``funbgcs_similar_bgc``, and BGC Annotate's summary as the dataset
carries it (the summary of the report without its BGC-level rows, which the server gives apart).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BGCS = {
    "gliotoxin_both_sources_s1": "BGC_007a_NC_007199.1",  # BGC0003307 (MIBiG 5.0rc1) and FBGC00058 (FunBGCs), one record, S1 from both
    "fumisoquin_funbgcs_only_s1": "BGC_003_NC_007199.1",  # FBGC00189 S1; the MIBiG hit of KnownClusterBlast (imizoquin, 20 %) is no curated match
    "terpene_part_s3": "BGC_007b_NC_007199.1",  # the 6-gene terpene part of the gliotoxin locus: terpestacin S3, not gliotoxin
    "no_entry_pairs_two_genes": "BGC_001_NC_007199.1",  # searched, no record: no_reference_match is never a novelty claim
}
GENE_KEYS = ("locus_tag", "start", "end", "strand", "function", "is_core", "gene_name", "product")
SUMMARY_KEYS = ("bgc_id", "locus_tags", "role_counts", "level_counts", "tailoring_profile", "tf_families", "tc_families", "integrity_fraction", "unknown_fraction", "nearest_captain", "tools_run", "mibig_analogue", "curated_match_lookup", "curated_match", "method")


def main(sample: Path, out: Path) -> None:
    annotate = json.loads((sample / "bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    consolidated = json.loads((sample / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
    summaries = {b["bgc_id"]: b for b in annotate["bgcs"]}
    bgcs = {b["consolidated_id"]: b for b in consolidated["bgcs"]}
    records = {}
    for name, bgc_id in BGCS.items():
        summary, bgc = summaries[bgc_id], bgcs[bgc_id]
        records[name] = {
            "consolidated_id": bgc_id,
            "consensus_class": bgc["consensus_class"],
            "genes": [{key: gene.get(key) for key in GENE_KEYS} for gene in bgc["genes"]],
            "mibig_top_hit": bgc.get("mibig_top_hit"),
            "funbgcs_similar_bgc": bgc.get("funbgcs_similar_bgc"),
            "annotation": {key: summary.get(key) for key in SUMMARY_KEYS},
        }
    record = {
        "source": "Af293 chromosome 6 (RefSeq NC_007199.1): a copy of the NC_007199.1 tree of 2026-10-29 with BGC Annotate re-derived from its cached rows on the T600 branch "
        "(rule version 1); built by tests/fixtures/curated_match/build_web_records.py",
        "records": records,
    }
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
