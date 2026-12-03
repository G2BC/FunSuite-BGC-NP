"""T600 maintainer script (not a test): the labels of the 21 characterised Af293 clusters from the KEPT DIAMOND tables of a real Af293 whole-genome tree, by the PURE functions.

No tool and no search is run: T480's and T598's entry rows are computed over each ground-truth locus (``tests/fixtures/af293/``: the literature gene sets, as the curated pack's
assessment used them, not FunSuite's consolidated parts) from ``<tree>/bgc_annotate/raw/reference_homology/*/diamond_{mibig,funbgcs}.tsv``, then ``curated_match.decide_bgc`` decides.
The environment names the installed assets (``FUNSUITE_REFHITS_DIR``, ``FUNSUITE_TAXDUMP_DIR``, ``FUNSUITE_CURATED_BGC_DIR``, ``FUNSUITE_MIBIG_BLAST_ENV``).

usage: python tests/benchmark/curated_match_af293_labels.py <expected code root (the src dir)> <tree (sample dir)> tests/fixtures/af293/af293_ground_truth.csv <out json>
"""
import csv, json, sys
from collections import defaultdict
from pathlib import Path

root, sample, truth, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]), Path(sys.argv[4])
import funsuite_bgc_np
assert Path(funsuite_bgc_np.__file__).resolve().is_relative_to(root)
from funsuite_bgc_np import refhits_db as refdb, step_reports, taxon_relation as taxrel
from funsuite_bgc_np.bgc_annotate import curated_match as cm, funbgcs_entry_similarity as fes, mibig_entry_similarity as mes
from funsuite_bgc_np.bgc_annotate import load_scope
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.results_layout import locate
from funsuite_bgc_np.taxonomy import Taxonomy

scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
key_of = {tag: key for key, p in scope.proteins.items() for tag in p.locus_tags}
curated = fes.load_curated_funbgcs()
mibig_refs = refdb.read_references(refdb.refhits_root() / "mibig.refs.tsv")
counts = mes.reference_gene_counts()
raw = locate(sample, step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology")
mibig_rows, funbgcs_rows = defaultdict(list), defaultdict(list)
for table in sorted(raw.glob("*/diamond_mibig.tsv")):
    for line in table.read_text().splitlines():
        f = line.split("\t"); q, s = f[0], f[1]
        meta = mibig_refs.get(s)
        if meta is None: continue
        mibig_rows[q].append({"feature_type": "ref_hit", "db_name": "mibig", "db_version": "5.0rc1 (pre-release)", "method": "upstream:diamond@2.2.8", "feature_id": f"mibig:{s}",
            "identity": float(f[2]) / 100, "q_coverage": float(f[12]) / 100, "t_coverage": float(f[13]) / 100, "score": float(f[11]),
            "qualifiers": {"reference_id": s, "name": meta.get("name"), "mibig_accession": meta.get("mibig_accession"), "organism": meta.get("organism"), "taxon_id": meta.get("taxon_id"),
                           "source_details": meta.get("source_details") or {}}})
for table in sorted(raw.glob("*/diamond_funbgcs.tsv")):
    for line in table.read_text().splitlines():
        f = line.split("\t"); q, s = f[0], f[1]
        entry = curated.owner.get(s)
        funbgcs_rows[q].append({"feature_type": "ref_hit", "db_name": "funbgcs", "db_version": "2026-10-02+654b43f", "method": "upstream:diamond@2.2.8", "feature_id": f"funbgcs:{s}",
            "identity": float(f[2]) / 100, "q_coverage": float(f[12]) / 100, "t_coverage": float(f[13]) / 100, "score": float(f[11]),
            "qualifiers": {"reference_id": s, "name": None, "source_details": {"funbgcs_entry": entry or "FPROT00000"}}})

taxonomy = Taxonomy.open_installed()
relations = cm.TaxonomyRelations(taxrel.RelationContext.build(taxonomy, {"tax_id": 330879}))
catalog = cm.load_catalog()
rule = cm.MatchRule.from_defaults()
mrule, frule = mes.EntryRule.from_defaults(), fes.FunbgcsRule.from_defaults()

class Row:  # what decide_bgc reads of a BGC row
    def __init__(self, d): self.feature_type, self.qualifiers, self.feature_label, self.db_version, self.evidence_id = d["feature_type"], d["qualifiers"], d["feature_label"], d["db_version"], d["feature_id"]

result = {}
for r in csv.DictReader(open(truth)):
    tags = tuple(r["locus_tags"].split(";"))
    backbone = tuple(t for t in tags if t in r["backbone_genes"])
    bgc = BgcInput(bgc_id=r["cluster"], scaffold=r["contig"], start=int(r["start"]), end=int(r["end"]), locus_tags=tags, core_locus_tags=backbone, core_extent_locus_tags=tags)
    tag_to_key = {t: key_of[t] for t in tags if t in key_of}
    mrows = mes.entry_rows(bgc, tag_to_key, mibig_rows, counts, mrule)
    frows = fes.entry_rows(bgc, tag_to_key, funbgcs_rows, curated, frule)
    records = cm.decide_bgc(bgc, [Row(x) for x in [*mrows, *frows]], catalog=catalog, rule=rule, relations=relations)
    best = records[0] if records else None
    entry = {"genes_in_scope": len(tag_to_key), "genes": len(tags), "records": len(records), "counts": {l: sum(1 for x in records if x.label == l) for l in ("S1", "S2", "S3", "S4")}}
    if best:
        entry["best"] = {"id": best.record_id, "label": best.label, "source_labels": best.source_labels, "flags": best.flags, "compounds": [c.name for c in best.compounds][:4],
            "sources": [{"source": s.source, "acc": s.accession, "label": s.label, "taxon": s.taxon.relation, "cov": s.reference_coverage, "idn": s.mean_identity,
                         "missing": [(g.name or g.reference, g.role) for g in s.missing_genes][:8], "failed": s.label_failed, "tau": (s.collinearity or {}).get("kendall_tau_abs"),
                         "super": (s.supercluster or {}).get("reason")} for s in best.source_records]}
    result[r["cluster"]] = entry
out.write_text(json.dumps(result, indent=1, default=str))
for k, v in result.items():
    b = v.get("best")
    print(f"{k:28s} genes {v['genes_in_scope']}/{v['genes']:<3d} records {v['records']:3d} best {b['label'] if b else '-':2s} {b['id'] if b else '':32s} src {b['source_labels'] if b else ''}")
