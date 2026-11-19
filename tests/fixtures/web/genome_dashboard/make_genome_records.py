"""Cut the served dataset of a genome down to what the genome dashboard reads (T804, T805): ``web/src/tests/genomeDashboard.records.json.gz``.

``python3 tests/fixtures/web/genome_dashboard/make_genome_records.py <server base URL> <out.json.gz> <tag>=<sample key> [<tag>=<sample key> ...]`` asks a running ``funsuite view`` for
``GET /api/results?sample=<key>`` (the merged dataset the web loads) of each sample, keeps the fields the page reads and writes them, gzipped, as they were served. Nothing is computed or
edited (but the one scrubbed word of ``make_records.scrub``): a record is kept whole or left out. What is left out is what no part of the genome dashboard reads: the evidence of the BGC
summaries, the sentences of the gene summaries and their fields that hold null, the CASSIS evidence, the MIBiG search, the job's parameters and the status of the steps that completed. Since
T805 the three chemistry sections read the structure, classification and bioactivity blocks of every cluster, so those are kept whole (the structure record, the curated structures with their
drawings, the cores and their A-domain calls, antiSMASH's core structures, the classes, the profiles), but for what no reader of the web reads: the raw bodies of the two REST services
(ClassyFire's and Deep-PK's ``response``) and RAIChU's pathway drawing and the copy of its product drawing.

The record of the approved page ``f1`` is the real answer for ``GCA_012959155.1`` (*Fusarium avenaceum* KA13: 81 clusters, 1,685 genes), with the blocks of the back-end lane (the family
names, the GO terms and the CAZy families of the BGC Annotate run replayed on a scratch copy of the kept tree: ``tests/fixtures/annotation/family_names``, ``.../go_terms``). The file is
gzipped because the gene summaries of 1,685 genes are 2.6 MB as text; ``genomeDashboard.test.mjs`` reads it with ``zlib``.
"""

import gzip
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starship_dashboard"))
import make_records as base  # noqa: E402

BGC_KEEP = {
    "consolidated_id",
    "scaffold",
    "consensus_class",
    "consensus_tier",
    "max_start",
    "max_end",
    "tool_predictions",
    "core",
    "mobilome",
    "tier_rule_version",
    "tier_basis",
    "genes",
    "annotation",
    "structure_prediction",
    "mibig_top_hit",
    "funbgcs_similar_bgc",
    "whole_sequence",
    "envelope",
    "split_from",
    "chemical_classification",
    "bioactivity_properties",
}
RAW_BODIES = {"response"}
UNREAD_DRAWINGS = {"raichu_pathway_svg_content", "raichu_svg"}
TOOL_PREDICTION_KEEP = {"tool_name", "start", "end", "raw_class", "score"}
METADATA_KEEP = {"tool_runs", "captain_max_distance_bp", "bgc_annotate", "gene_support"}
RECONCILIATION_KEEP = ("secretion", "go_terms", "family_names", "virulence", "resistance")
RECORDS_NOTE = "tests/fixtures/web/genome_dashboard/make_genome_records.py: the served merged dataset of the genome, cut down to what the genome dashboard reads"


def without_raw_bodies(value):
    """The raw answer of a REST service is no reader's: ``response`` of a ClassyFire or Deep-PK record."""
    if isinstance(value, dict):
        return {k: without_raw_bodies(v) for k, v in value.items() if k not in RAW_BODIES}
    if isinstance(value, list):
        return [without_raw_bodies(item) for item in value]
    return value


def trim(data: dict) -> dict:
    out = {k: data[k] for k in ("sample_id", "organism", "strain", "tax_id", "taxonomy", "created_at", "tools_detected", "starfish_captains", "step_status") if k in data}
    out["bgcs"] = []
    for bgc in data["bgcs"]:
        kept = {k: v for k, v in bgc.items() if k in BGC_KEEP}
        kept["genes"] = [base.trim_gene(g) for g in bgc["genes"]]
        kept["tool_predictions"] = [{k: v for k, v in p.items() if k in TOOL_PREDICTION_KEEP} for p in bgc.get("tool_predictions") or []]
        if isinstance(kept.get("annotation"), dict):
            kept["annotation"] = {k: v for k, v in kept["annotation"].items() if k != "context_rows"}
        for key in ("structure_prediction", "chemical_classification", "bioactivity_properties"):
            if isinstance(kept.get(key), dict):
                kept[key] = without_raw_bodies({k: v for k, v in kept[key].items() if k not in UNREAD_DRAWINGS})
        out["bgcs"].append(kept)
    metadata = {k: v for k, v in data["metadata"].items() if k in METADATA_KEEP}
    reconciliation = data["metadata"].get("reconciliation") or {}
    metadata["reconciliation"] = {k: reconciliation[k] for k in RECONCILIATION_KEEP if k in reconciliation}
    steps = data["metadata"].get("step_status") or {}
    metadata["step_status"] = {k: v for k, v in steps.items() if (v or {}).get("level") not in (None, "complete")}
    out["metadata"] = metadata
    return base.scrub(out)


def main(server: str, out: str, pairs: list[str]) -> None:
    records = {}
    for pair in pairs:
        tag, _, key = pair.partition("=")
        url = f"{server}/api/results?{urllib.parse.urlencode({'sample': key})}"
        with urllib.request.urlopen(url, timeout=600) as response:
            data = json.loads(response.read())
        records[tag] = trim(data)
        print(f"{tag}: {len(records[tag]['bgcs'])} bgcs, {sum(len(b['genes']) for b in records[tag]['bgcs'])} genes in them")
    document = {"made_by": RECORDS_NOTE, "records": records}
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with open(out, "wb") as handle:
        handle.write(gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0))
    print(f"{out}: {len(text):,} bytes as text")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
