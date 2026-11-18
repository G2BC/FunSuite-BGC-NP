"""Snapshot of two more real answers of the server, for the Starship dashboard's Gene Prediction and BGC Annotation sections.

1. The Gene Prediction report as the web can already download it (GET /api/results/gene-prediction-files?sample=<key>&file=report):
   per kept gene the predictors that proposed its model, the two support counts, the curation and the flags; and the counts
   MetaEuk and miniprot record in their run records. Written to mockups/data/support_<tag>.json.

   The flag ``weak_gene_model`` is the package's own reading of those counts (funsuite_bgc_np.weak_gene_model, one function).
   A report written before the flag does not list it; the package derives it by the same function (``flags_of_gene``), and this
   script calls that function, so it must run in the project's environment. Nothing is decided here.

2. The evidence rows behind the genes of each detected cluster (GET /api/results/annotation-evidence?sample=<key>&bgc=<id>):
   the InterPro and Pfam entries of the cluster's regulators and of its tailoring enzymes, with the description each row records.
   Written to mockups/data/families_<tag>.json, with what the same rows say of the P450s' PANTHER families (their names), of the
   MEROPS families (catalytic type and clan) and of the CAZy families dbCAN recorded for a gene.

Usage: conda run -n funsuite-bgc-np python docs/redesign/tools/snapshot_support_data.py [server base URL] [tags, comma separated]
(default http://127.0.0.1:8791, a server started for the proposal, never the one on port 8080; every sample). Read-only.
"""
import csv
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from funsuite_bgc_np.weak_gene_model import WEAK_GENE_MODEL_FLAG, WEAK_GENE_MODEL_KEY, flags_of_gene, weak_gene_model
except ImportError as error:   # the flag is the package's reading: never a copy of the rule here
    sys.exit(f"Run this in the project's environment (conda run -n funsuite-bgc-np python ...): {error}")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
OUT = Path(__file__).resolve().parents[1] / "mockups" / "data"
FOLDER = "ab5f1d891200"
STARSHIPS = {"starship_example": f"{FOLDER}/SSB002279.1", "starship_typical": f"{FOLDER}/SSB000683.1"}
SAMPLES = {"genome": "Redulis_v2.2.1_nuclear_v6_final", "genome_fusarium": "GCA_012959155.1", **STARSHIPS}
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
EVIDENCE_COUNTS = {   # the counts of the two protein-evidence tools, as their run records name them
    "metaeuk": ("predictions", "calls", "targets_light_set", "targets_orthodb", "preselected_orthodb_proteins"),
    "miniprot": ("candidates", "alignments", "proteins_aligned", "complete_intact_alignments", "alignments_by_class"),
}


def get(path, **query):
    url = f"{BASE}{path}?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)
    with urllib.request.urlopen(url, timeout=300) as response:
        return json.loads(response.read())


def support(tag, key):
    report = get("/api/results/gene-prediction-files", sample=key, file="report")
    runs = report.get("predictors") or []
    stamped = WEAK_GENE_MODEL_KEY in (report.get("metadata") or {})
    genes = []
    for g in report.get("genes") or []:
        counts = g.get("support") or {}
        genes.append({
            "locus_tag": g.get("locus_tag"), "start": g.get("start"), "end": g.get("end"), "strand": g.get("strand"),
            "sources": [s.get("tool") for s in g.get("sources") or []],
            "predictors_agreeing": counts.get("predictors_agreeing"), "protein_alignments_intact": counts.get("protein_alignments_intact"),
            "protein_alignments_lesion": counts.get("protein_alignments_lesion"),
            "curation": g.get("curation"), "host_source": g.get("host_source") is not None, "projected": g.get("projected_from") is not None,
            "flags_recorded": list(g.get("flags") or []), "flags": flags_of_gene(g),
            "weak": weak_gene_model(g.get("support"), g.get("curation"), g.get("host_source")),
        })
    out = {
        "tag": tag, "sample": key, "policy_version": report.get("policy_version"),
        "weak_flag": {"flag": WEAK_GENE_MODEL_FLAG, "recorded_by_the_report": stamped,
                      "source": "the report's own flags" if stamped else "funsuite_bgc_np.weak_gene_model.flags_of_gene, from the counts of a report written before the flag"},
        "predictors": [{"tool": r.get("tool"), "label": r.get("label")} for r in runs if r.get("role") == "predictor"],
        "evidence_tools": {tool: {k: (r.get("parameters") or {}).get(k) for k in keys} for tool, keys in EVIDENCE_COUNTS.items() for r in runs if r.get("tool") == tool},
        "host_models_status": (report.get("host_models") or {}).get("status"),
        "genes": genes,
    }
    (OUT / f"support_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    weak = [g["weak"] for g in genes]
    print(f"support_{tag}.json: {len(genes)} kept genes; weak {weak.count(True)}, not weak {weak.count(False)}, not assessed {weak.count(None)}; flag {out['weak_flag']['source']}")


def family_list():
    """The package's list of transcription-factor families: accession -> the name a row of the annotator carries (tf.py: ``current_name or name_user``)."""
    path = Path(__file__).resolve().parents[3] / "src" / "funsuite_bgc_np" / "resources" / "tf" / "tf_domains.tsv"
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["accession"]: {"name": row["current_name"] or row["name_user"], "status": row["status"], "interpro_release": row["interpro_release"]}
                for row in csv.DictReader(handle, delimiter="\t")}


def families(tag, key):
    report = get("/api/results", sample=key)
    listed = family_list()
    served = {}   # family id -> the label of a row the server gave
    transporters = {}   # TCDB family -> the name a served row of a transporter gives it
    panther, merops, cazy = {}, {}, {}   # what the served rows say of a P450's PANTHER family, of a MEROPS family and of a gene's CAZy families
    out = {"tag": tag, "sample": key, "clusters": {}}

    def enzyme_families(rows):
        for locus_tag, by_id in rows.items():
            for row in by_id.values():
                q = row.get("qualifiers") or {}
                if row.get("feature_type") == "cyp_clade" and q.get("family") and q.get("family_name"):
                    panther[q["family"]] = {"name": q["family_name"], "release": q.get("panther_release")}
                if row.get("feature_type") == "peptidase_family" and row.get("feature_id"):
                    merops[row["feature_id"]] = {"catalytic_type": q.get("catalytic_type"), "clan": q.get("clan"), "inhibitor": q.get("inhibitor"), "release": row.get("db_version")}
                if row.get("feature_type") == "cazy_family" and row.get("feature_id") and row["feature_id"] not in cazy.setdefault(locus_tag, []):
                    cazy[locus_tag].append(row["feature_id"])
    for b in report.get("bgcs") or []:
        summary = b.get("annotation") or {}
        if b.get("whole_sequence") or not summary:
            if b.get("whole_sequence"):   # the genes no detector placed in a cluster: their rows are served under the whole-sequence cluster's id
                try:
                    enzyme_families(get("/api/results/annotation-evidence", sample=key, bgc=b["consolidated_id"]).get("gene_rows") or {})
                except urllib.error.HTTPError:
                    pass
            continue
        role = {g.get("locus_tag"): (g.get("annotation") or {}).get("role") for g in b.get("genes") or []}
        klass = {g.get("locus_tag"): (g.get("annotation") or {}).get("protein_class") for g in b.get("genes") or []}
        try:
            rows = get("/api/results/annotation-evidence", sample=key, bgc=b["consolidated_id"]).get("gene_rows") or {}
        except urllib.error.HTTPError as error:
            out["clusters"][b["consolidated_id"]] = {"error": f"HTTP {error.code}"}
            continue
        enzyme_families(rows)
        regulators, tailoring = {}, {}
        for locus_tag, by_id in rows.items():
            for row in by_id.values():
                q = row.get("qualifiers") or {}
                if role.get(locus_tag) == "regulation" and row.get("feature_type") == "tf_dbd_family" and row.get("feature_id") in (summary.get("tf_families") or []):
                    served[row["feature_id"]] = row.get("feature_label")
                    entry = regulators.setdefault(row["feature_id"], {"id": row["feature_id"], "description": row.get("feature_label"), "genes": []})
                    if locus_tag not in entry["genes"]:
                        entry["genes"].append(locus_tag)
                if row.get("feature_type") == "transporter_tc" and q.get("tc_family") and q.get("tc_family_name"):
                    transporters[q["tc_family"]] = q["tc_family_name"]
                if role.get(locus_tag) == "tailoring" and row.get("feature_type") == "domain" and q.get("interpro") and q.get("interpro_type") == "Family":
                    entry = tailoring.setdefault((klass.get(locus_tag), q["interpro"]), {"class": klass.get(locus_tag), "id": q["interpro"], "description": q.get("interpro_description"), "genes": []})
                    if locus_tag not in entry["genes"]:
                        entry["genes"].append(locus_tag)
        out["clusters"][b["consolidated_id"]] = {
            "tf_families": summary.get("tf_families") or [], "tailoring_profile": summary.get("tailoring_profile") or {},
            "regulators": sorted(regulators.values(), key=lambda e: (-len(e["genes"]), e["id"])),
            "tailoring": sorted(tailoring.values(), key=lambda e: (str(e["class"]), e["id"])),
        }
    # Every family id the dataset names: the clusters' tf_families and the family each regulator records (GeneAnnotation.subclass).
    genes = [g for b in report.get("bgcs") or [] for g in b.get("genes") or []] + list(report.get("genes_outside_bgcs") or [])
    ids = {f for c in out["clusters"].values() for f in c.get("tf_families") or []}
    ids |= {(g.get("annotation") or {}).get("subclass") for g in genes if (g.get("annotation") or {}).get("protein_class") == "transcription_factor"}
    out["names"] = {}
    for family in sorted(i for i in ids if i):
        entry = listed.get(family) or {}
        if family in served:
            out["names"][family] = {"description": served[family], "source": "evidence row served for a gene of a cluster"}
        elif entry:
            out["names"][family] = {"description": entry["name"], "source": "the package's list of transcription-factor families (resources/tf/tf_domains.tsv)"}
        if family in out["names"] and entry:   # what the list says of the accession itself: InterPro has deleted some since the list was made
            out["names"][family].update(status=entry["status"], interpro_release=entry["interpro_release"])
    if report.get("genes_outside_bgcs"):   # a Gene Prediction input: the genes outside every cluster have rows too
        try:
            enzyme_families(get("/api/results/annotation-evidence", sample=key, bgc="outside-bgcs").get("gene_rows") or {})
        except urllib.error.HTTPError:
            pass
    out["tc_names"] = dict(sorted(transporters.items()))
    out["panther_names"] = dict(sorted(panther.items()))
    out["merops_families"] = dict(sorted(merops.items()))
    out["cazy_families"] = dict(sorted(cazy.items()))
    differ = sorted(f for f in served if f in listed and served[f] != listed[f]["name"])
    out["served_labels_compared"] = sorted(f for f in served if f in listed)
    (OUT / f"families_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"families_{tag}.json: {len(out['clusters'])} clusters; {len(ids - {None})} regulator families named in the dataset, {len(served)} with a served row, "
          f"{len(out['names'])} with a description; served label differs from the list for {differ or 'none'}; "
          f"{sum(len(c.get('tailoring') or []) for c in out['clusters'].values())} InterPro families on tailoring genes")


def main():
    for tag, key in STARSHIPS.items():
        if ONLY is None or tag in ONLY:
            support(tag, key)
    for tag, key in SAMPLES.items():
        if ONLY is None or tag in ONLY:
            families(tag, key)


if __name__ == "__main__":
    main()
