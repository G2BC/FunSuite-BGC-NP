"""What the pipeline recorded on the whole-sequence BGC of every Starship of the opened folder.

The proposal gives a Starship on which no detector called a cluster no cluster level: its dashboard, its gene table and
its Gene Prediction view are everything. This scan answers what that would hide: for each sample whose only BGC is the
whole-sequence one (a FunSuite rule, not a detection), it reads the curated-match label, the structure of record, the
structure route, the curated compounds and the classifications that the later steps wrote on that BGC.

Usage: python3 docs/redesign/tools/scan_whole_sequence_bgcs.py [server base URL]
Default base URL: http://127.0.0.1:8791 (a server started for the proposal, never the one on port 8080). Read-only:
one GET /api/samples and one GET /api/results?sample=<key> per sample, the requests the web app itself makes.
Writes docs/redesign/mockups/data/starship_whole_sequence_scan.json.
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
OUT = Path(__file__).resolve().parents[1] / "mockups" / "data" / "starship_whole_sequence_scan.json"
FOLDER = "ab5f1d891200"   # the id the server gives the opened results folder of the 368 Starships


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=300) as response:
        return json.loads(response.read())


def tally(values):
    out = {}
    for value in values:
        key = "not recorded" if value is None else str(value)
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda item: (-item[1], item[0])))


def main():
    listing = get("/api/samples")
    samples = listing.get("samples", listing) if isinstance(listing, dict) else listing
    keys = sorted(s["id"] for s in samples if str(s.get("id", "")).startswith(FOLDER + "/"))
    rows, failed = [], []
    for index, key in enumerate(keys, 1):
        try:
            report = get("/api/results?sample=" + urllib.parse.quote(key, safe=""))
        except Exception as error:   # a sample the server cannot load is counted, never skipped silently
            failed.append({"sample": key, "error": str(error)[:200]})
            continue
        bgcs = report.get("bgcs") or []
        whole = [b for b in bgcs if b.get("whole_sequence")]
        if not whole:
            continue
        b = whole[0]
        annotation = b.get("annotation") or {}
        match = annotation.get("curated_match") or {}
        prediction = b.get("structure_prediction") or {}
        record = prediction.get("structure_of_record") or {}
        classification = b.get("chemical_classification") or {}
        rows.append({
            "sample": key.split("/", 1)[1],
            "bgcs_in_sample": len(bgcs),
            "curated_label": match.get("label"),
            "known_cluster": match.get("known_cluster") or annotation.get("known_cluster"),
            "curated_lookup": (annotation.get("curated_match_lookup") or {}).get("state"),
            "analogue_status": (annotation.get("mibig_analogue") or {}).get("status"),
            "structure_basis": record.get("basis"),
            "structure_route": prediction.get("structure_route"),
            "predicted_smiles": bool(prediction.get("predicted_structure_smiles")),
            "curated_structures": len(prediction.get("curated_structures") or []),
            "rule_based_class": classification.get("funsuite_rule_based_class"),
            "npclassifier_pathway": classification.get("npclassifier_pathway"),
            "chamois_classes": len(((classification.get("chamois") or {}).get("classes")) or []),
            "mibig_top_hit": bool(b.get("mibig_top_hit")),
            "funbgcs_similar_bgc": bool(b.get("funbgcs_similar_bgc")),
            "consensus_class": b.get("consensus_class"),
        })
        if index % 50 == 0:
            print(f"{index} of {len(keys)} read", flush=True)
    summary = {
        "folder": FOLDER, "samples_in_folder": len(keys), "samples_that_failed_to_load": failed,
        "samples_with_a_whole_sequence_bgc": len(rows),
        "curated_label": tally(r["curated_label"] for r in rows),
        "known_cluster": tally(r["known_cluster"] for r in rows),
        "analogue_status": tally(r["analogue_status"] for r in rows),
        "structure_basis": tally(r["structure_basis"] for r in rows),
        "structure_route": tally(r["structure_route"] for r in rows),
        "with_a_predicted_smiles": sum(1 for r in rows if r["predicted_smiles"]),
        "with_curated_structures": sum(1 for r in rows if r["curated_structures"]),
        "rule_based_class": tally(r["rule_based_class"] for r in rows),
        "with_an_npclassifier_pathway": sum(1 for r in rows if r["npclassifier_pathway"]),
        "with_chamois_classes": sum(1 for r in rows if r["chamois_classes"]),
        "with_a_mibig_top_hit": sum(1 for r in rows if r["mibig_top_hit"]),
        "with_a_funbgcs_similar_bgc": sum(1 for r in rows if r["funbgcs_similar_bgc"]),
        "consensus_class": tally(r["consensus_class"] for r in rows),
        "labelled_s1_to_s3": [r for r in rows if r["curated_label"] in ("S1", "S2", "S3")],
    }
    OUT.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "labelled_s1_to_s3"}, indent=1))
    print("labelled S1 to S3:", [(r["sample"], r["curated_label"]) for r in summary["labelled_s1_to_s3"]])


if __name__ == "__main__":
    main()
