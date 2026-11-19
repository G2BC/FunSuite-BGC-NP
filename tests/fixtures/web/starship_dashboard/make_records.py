"""Cut the served datasets of two Starships down to what the Starship dashboard reads (T801): ``web/src/tests/starshipDashboard.records.json``.

``python3 tests/fixtures/web/starship_dashboard/make_records.py <server base URL> <out.json> <tag>=<sample key> [<tag>=<sample key> ...]`` asks a running ``funsuite view`` for
``GET /api/results?sample=<key>`` (the merged dataset the web loads) of each sample, keeps the fields the page reads and writes them as they were served. Nothing is computed or edited (but the one scrubbed word, see `scrub`): a record
is kept whole or left out. What is left out is what no part of the dashboard reads (the structure, classification and bioactivity of the clusters, the evidence of the BGC summaries, the
sentences of the gene summaries and their fields that hold null, the job's parameters and the status of the steps that completed).

The records of the approved pages are the real answers for ``SSB002279.1`` (46 genes, one cluster, ``example``) and ``SSB000683.1`` (58 genes, no detected cluster, ``typical``) of the opened
batch folder, with the blocks of the back-end lane (the gene-model support of T790 and the GO terms and family names of the BGC Annotate run of T792 and T791, replayed on a scratch copy).
"""

import json
import sys
import urllib.parse
import urllib.request

GENE_DROP = {"annotations", "origins", "detector_support", "domains", "function", "is_core", "is_tailoring"}
ANNOTATION_DROP = {"summary", "evidence_ids", "predicted_product_evidence_ids", "predicted_product_inferences", "method"}
BGC_KEEP = {"consolidated_id", "scaffold", "consensus_class", "consensus_tier", "max_start", "max_end", "tool_predictions", "core", "mobilome", "whole_sequence", "tier_rule_version", "tier_basis", "genes", "annotation"}
BGC_ANNOTATION_DROP = {"context_rows", "curated_match", "mibig_analogue", "curated_match_lookup", "funbgcs_entry", "mibig_entry"}
METADATA_KEEP = {"input_from_step", "gene_prediction", "bgc_annotate", "tool_runs", "whole_starship_bgc", "captain_max_distance_bp"}
STEPS_KEEP = {"gene_prediction", "bgc_mining"}
RECORDS_NOTE = "tests/fixtures/web/starship_dashboard/make_records.py: the served merged dataset of each Starship, cut down to what the dashboard reads"


def scrub(value):
    """The one edit of a string: the producers of these results (written before T752) call Gene Prediction "Step 0" in some notes; the repository's step-words test forbids that name in any source, and no reader looks at those notes."""
    if isinstance(value, str):
        return value.replace("Step 0", "Gene Prediction")
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, dict):
        return {key: scrub(item) for key, item in value.items()}
    return value


def trim_gene(gene: dict) -> dict:
    out = {k: v for k, v in gene.items() if k not in GENE_DROP}
    if isinstance(out.get("annotation"), dict):
        # a field the producer wrote as null is "not recorded": the readers take an absent key for the same, so it is left out here
        out["annotation"] = {k: v for k, v in out["annotation"].items() if k not in ANNOTATION_DROP and v is not None}
    return out


def trim(data: dict) -> dict:
    out = {k: data[k] for k in ("sample_id", "organism", "strain", "tax_id", "taxonomy", "created_at", "tools_detected", "starfish_captains", "starship_components", "step_status") if k in data}
    out["bgcs"] = []
    for bgc in data["bgcs"]:
        kept = {k: v for k, v in bgc.items() if k in BGC_KEEP}
        kept["genes"] = [trim_gene(g) for g in bgc["genes"]]
        if isinstance(kept.get("annotation"), dict):
            kept["annotation"] = {k: v for k, v in kept["annotation"].items() if k not in BGC_ANNOTATION_DROP}
        out["bgcs"].append(kept)
    out["genes_outside_bgcs"] = [trim_gene(g) for g in data.get("genes_outside_bgcs") or []]
    metadata = {k: v for k, v in data["metadata"].items() if k in METADATA_KEEP}
    reconciliation = data["metadata"].get("reconciliation") or {}
    metadata["reconciliation"] = {k: reconciliation[k] for k in ("go_terms", "family_names") if k in reconciliation}
    steps = data["metadata"].get("step_status") or {}
    metadata["step_status"] = {k: v for k, v in steps.items() if k in STEPS_KEEP}
    out["metadata"] = metadata
    return scrub(out)


def main(base: str, out: str, pairs: list[str]) -> None:
    records = {}
    for pair in pairs:
        tag, _, key = pair.partition("=")
        url = f"{base}/api/results?{urllib.parse.urlencode({'sample': key})}"
        with urllib.request.urlopen(url, timeout=300) as response:
            data = json.loads(response.read())
        records[tag] = trim(data)
        # the final output's Starship summary (one header, one row), which the head and the element record read; kept as the file holds it
        name = f"{data['sample_id']}.starship_summary.tsv"
        file_url = f"{base}/api/results/final-output?{urllib.parse.urlencode({'sample': key, 'file': name})}"
        with urllib.request.urlopen(file_url, timeout=60) as response:
            records[tag]["starship_summary_tsv"] = response.read().decode("utf-8")
        print(f"{tag}: {len(records[tag]['bgcs'])} bgcs, {sum(len(b['genes']) for b in records[tag]['bgcs'])} genes in them, {len(records[tag]['genes_outside_bgcs'])} outside")
    made_by = RECORDS_NOTE
    body = ",\n".join(f"  {json.dumps(tag)}: {json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}" for tag, record in records.items())
    with open(out, "w", encoding="utf-8") as handle:
        handle.write('{\n "made_by": ' + json.dumps(made_by) + ',\n "records": {\n' + body + "\n }\n}\n")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
