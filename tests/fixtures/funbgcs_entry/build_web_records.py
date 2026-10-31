"""Rebuild ``web/src/tests/funbgcsAnalogue.records.json`` (T598): the real BGC Annotate summaries of four BGCs of Af293 chromosome 6 whose analogue reads the FunBGCs entries.

usage (python, standard library only)::

    python tests/fixtures/funbgcs_entry/build_web_records.py <results>/NC_007199.1 web/src/tests/funbgcsAnalogue.records.json

``<results>/NC_007199.1`` is a BGC Annotate run of the NC_007199.1 tree re-derived on the T598 branch (``antismash_harvest``, ``context_ingest`` and ``reference_homology`` served from the
cache: no search; the curated FunBGCs table of builder version 2). Each record is what the server would serve for that BGC: the consolidation's ``mibig_top_hit`` and
``funbgcs_similar_bgc`` and BGC Annotate's summary (``bgc_id``, ``locus_tags``, ``tools_run``, ``mibig_analogue``: the rest of the summary and the BGC-level rows are not carried
by the dataset, T350, or are not read by the readers under test), unchanged.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BGCS = {
    "fumisoquin_funbgcs": "BGC_003_NC_007199.1",  # the analogue is an entry of FunBGCs (FBGC00189, 7 of 7): KnownClusterBlast's hit (imizoquin, 20 %) may not name it
    "gliotoxin_kcb_with_funbgcs_alternatives": "BGC_007a_NC_007199.1",  # KnownClusterBlast stays the analogue; FBGC00058 qualifies beside it
    "terpene_part_mibig_with_funbgcs_judged": "BGC_007b_NC_007199.1",  # a MIBiG 5 entry (borderline); FBGC00426 is judged and may not name it (2 genes)
    "weak_three_sources": "BGC_005_NC_007199.1",  # no hit of any source may name it; entries below the floor are counted for three sources
}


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
            "mibig_top_hit": bgc.get("mibig_top_hit"),
            "funbgcs_similar_bgc": bgc.get("funbgcs_similar_bgc"),
            "annotation": {key: summary[key] for key in ("bgc_id", "locus_tags", "tools_run", "mibig_analogue", "method")},
        }
    record = {
        "source": "Af293 chromosome 6 (RefSeq NC_007199.1), the BGC Annotate summaries of this branch re-derived from the cached reference_homology rows of the run of 2026-10-29; built by "
        "tests/fixtures/funbgcs_entry/build_web_records.py",
        "records": records,
    }
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
