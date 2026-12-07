"""T607 maintainer script (not a test): leave-own-strain / -species / -genus-out evaluation of curated matching on Af293, from KEPT DIAMOND tables. No tool, no search, no download.

AF293-ONLY, RETRIEVAL-HEAVY: Af293 is the source organism of its own references, so the mode ``none`` measures retrieval and the three hold-out modes (T607 task 1,
``bgc_annotate/curated_holdout.py``) remove the entries the genome could have contributed. This is NOT a measurement on the held-out genomes: their truth sets are in
``tests/benchmark/truth_sets/`` and are read with the optional arguments below.

Truth (a stated PROXY, no PI truth set): the compounds of the cluster's own MIBiG accession in ``tests/fixtures/af293/af293_ground_truth.csv`` (T459) as T597's compound table holds them
(active or retired entry), by InChIKey skeleton (first block). A cluster with no accession or no structured compound has no truth compound. A congener (S2 only): the best record has a
recorded missing-gene explanation and shares a MIBiG compound class with a truth compound (NPClassifier is not run: a class proxy). The S2 check of board decision 68 D-C2 is only REPORTED.

Writes <out dir>/holdout.json (every number, with the run id and input hashes) and <out dir>/curated_vs_predicted.tsv (T602's benchmark columns, built from the tree's Chemical Structure
report because no join report exists for that older tree: the same RDKit comparisons as ``curated_join.benchmark_rows``).

usage: python tests/benchmark/curated_holdout_af293.py <expected code root (the src dir)> <tree (sample dir)> tests/fixtures/af293/af293_ground_truth.csv <out dir> [<genome taxid> [<genome label>]]
The two optional arguments (default 330879 and af293) read another genome's truth file, for example ``tests/benchmark/truth_sets/<assembly>/clusters.csv`` (the file's ``cluster``,
``contig``, ``start``, ``end``, ``locus_tags``, ``backbone_genes`` and ``mibig_accession`` columns are the ones read here); the tree must be that genome's. A row whose
``curation_status`` is ``auto`` has not been read in the review of the sets: it is left out of every number, and the count of such rows is printed and written to holdout.json.
environment: FUNSUITE_REFHITS_DIR FUNSUITE_TAXDUMP_DIR FUNSUITE_CURATED_BGC_DIR FUNSUITE_MIBIG_BLAST_ENV (the installed assets, as for curated_match_af293_labels.py)
"""
import csv, hashlib, json, re, sys, datetime
from collections import defaultdict
from pathlib import Path

root, sample, truth, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]), Path(sys.argv[4])
import funsuite_bgc_np
assert Path(funsuite_bgc_np.__file__).resolve().is_relative_to(root), funsuite_bgc_np.__file__
from funsuite_bgc_np import curated_join, refhits_db as refdb, step_reports, taxon_relation as taxrel
from funsuite_bgc_np.results_layout import locate
from funsuite_bgc_np.bgc_annotate import curated_holdout as ho, curated_match as cm, funbgcs_entry_similarity as fes, mibig_entry_similarity as mes
from funsuite_bgc_np.bgc_annotate import load_scope
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.bgc_annotate.curated_match_facts import compound_of, entries_of_compound
from funsuite_bgc_np.taxonomy import Taxonomy

out.mkdir(parents=True, exist_ok=True)
GENOME_TAXID = int(sys.argv[5]) if len(sys.argv) > 5 else 330879  # default: Aspergillus fumigatus Af293 (strain level), as curated_match_af293_labels.py
GENOME_LABEL = sys.argv[6] if len(sys.argv) > 6 else "af293"
raw = locate(sample, step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology")
tables = sorted([*raw.glob("*/diamond_mibig.tsv"), *raw.glob("*/diamond_funbgcs.tsv")])
digest = hashlib.sha256()
for t in tables:
    digest.update(t.read_bytes())
run_id = f"curated-holdout-{GENOME_LABEL}-{sample.name}-{datetime.date.today().isoformat()}-diamond{digest.hexdigest()[:10]}"

scope = load_scope(locate(sample, step_reports.BGC_MINING_REPORT))
key_of = {tag: key for key, p in scope.proteins.items() for tag in p.locus_tags}
curated = fes.load_curated_funbgcs()
mibig_refs = refdb.read_references(refdb.refhits_root() / "mibig.refs.tsv")
counts = mes.reference_gene_counts()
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
relations = cm.TaxonomyRelations(taxrel.RelationContext.build(taxonomy, {"tax_id": GENOME_TAXID}))
catalog = cm.load_catalog()
rule = cm.MatchRule.from_defaults()
mrule, frule = mes.EntryRule.from_defaults(), fes.FunbgcsRule.from_defaults()

class Row:
    def __init__(self, d): self.feature_type, self.qualifiers, self.feature_label, self.db_version, self.evidence_id = d["feature_type"], d["qualifiers"], d["feature_label"], d["db_version"], d["feature_id"]

def truth_of(accessions):
    skeletons, classes, names = set(), set(), []
    for acc in accessions:
        for compound in catalog.compounds_of("mibig", acc):
            key = ho.skeleton(compound.inchikey)
            if key:
                skeletons.add(key)
            names.append(compound.name)
            classes.update(compound_of(compound, entries_of_compound(compound, catalog)).classes)
    return frozenset(skeletons), frozenset(classes), names

def outcome(cluster, best, truth_skeletons, truth_classes):
    if best is None:
        return ho.ClusterOutcome(cluster, None, frozenset(), truth_skeletons)
    attached = frozenset(k for k in (ho.skeleton(c.inchikey) for c in best.compounds) if k) if best.label in ("S1", "S2") else frozenset()
    congener = False
    if best.label == "S2" and not (attached & truth_skeletons):
        explained = any(s.missing_genes for s in best.source_records)
        shared = {cl for c in best.compounds for cl in (c.classes or [])} & truth_classes
        congener = bool(explained and shared)
    return ho.ClusterOutcome(cluster, best.label, attached, truth_skeletons, congener)

per_mode, per_cluster, records_none = {m: [] for m in ho.HOLDOUT_MODES}, {m: {} for m in ho.HOLDOUT_MODES}, {}
rows_read = list(csv.DictReader(open(truth)))
rows_truth = [r for r in rows_read if r.get("curation_status") != "auto"]  # a row not yet read in the review gives no number
not_reviewed = sorted(r["cluster"] for r in rows_read if r.get("curation_status") == "auto")
if not_reviewed:
    print(f"left out, curation_status auto ({len(not_reviewed)}): {', '.join(not_reviewed)}")
for r in rows_truth:
    tags = tuple(r["locus_tags"].split(";"))
    backbone = tuple(t for t in tags if t in r["backbone_genes"])
    bgc = BgcInput(bgc_id=r["cluster"], scaffold=r["contig"], start=int(r["start"]), end=int(r["end"]), locus_tags=tags, core_locus_tags=backbone, core_extent_locus_tags=tags)
    tag_to_key = {t: key_of[t] for t in tags if t in key_of}
    rows = [Row(x) for x in [*mes.entry_rows(bgc, tag_to_key, mibig_rows, counts, mrule), *fes.entry_rows(bgc, tag_to_key, funbgcs_rows, curated, frule)]]
    accessions = re.findall(r"BGC\d{7}", r["mibig_accession"])
    skeletons, classes, names = truth_of(accessions)
    for mode in ho.HOLDOUT_MODES:
        records = cm.decide_bgc(bgc, rows, catalog=catalog, rule=rule, relations=relations, excluded_relations=ho.excluded_relations(mode))
        best = records[0] if records else None
        per_mode[mode].append(outcome(r["cluster"], best, skeletons, classes))
        per_cluster[mode][r["cluster"]] = {"label": best.label if best else None, "compounds": [c.name for c in best.compounds][:4] if best else [], "truth_compounds": names[:4],
                                           "source": [(s.source, s.accession, s.taxon.relation, s.label) for s in best.source_records][:3] if best else []}
        if mode == "none":
            records_none[r["cluster"]] = best

scores = {m: ho.score_mode(per_mode[m]) for m in ho.HOLDOUT_MODES}
check = ho.s2_claim_check(scores["exclude_species"])

# --- curated_vs_predicted.tsv (T602's columns) from the tree's Chemical Structure report ---
structure = json.load(open(locate(sample, step_reports.CHEMICAL_STRUCTURE_REPORT)))
consolidated = json.load(open(locate(sample, step_reports.BGC_MINING_REPORT)))
predicted = {p["bgc_id"]: p for p in structure["predictions"]}
bgcs = [(b["consolidated_id"], b["scaffold"], int(b["max_start"]), int(b["max_end"])) for b in consolidated["bgcs"]]
Chem, DataStructs, fpgen, descriptors, Murcko = curated_join._rdkit()
gen = fpgen.GetMorganGenerator(radius=int(curated_join.TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"]), fpSize=int(curated_join.TOOL_DEFAULTS["curated_bgc"]["compound_morgan_bits"]))
vs_rows, vs_summary = [], defaultdict(int)
for r in rows_truth:
    best = records_none.get(r["cluster"])
    start, end = int(r["start"]), int(r["end"])
    overlaps = [(min(e, end) - max(s, start) + 1, bid) for bid, sc, s, e in bgcs if sc == r["contig"] and min(e, end) >= max(s, start)]
    if not overlaps or best is None or best.label not in ("S1", "S2"):
        vs_summary["no_curated_structure_or_no_overlapping_bgc"] += 1
        continue
    bid = max(overlaps)[1]
    pred = predicted[bid]
    smiles = (pred.get("predicted_structure_smiles") or "").strip()
    if not smiles:
        vs_summary["no_predicted_structure"] += 1
        continue
    fragment = bool(pred.get("structure_completeness") and pred["structure_completeness"].get("status") == "partial")
    pm = Chem.MolFromSmiles(smiles)
    for c in best.compounds:
        cm_ = Chem.MolFromSmiles(c.smiles) if c.smiles else None
        note = formula = skel = tan = ""
        if fragment: note = "predicted structure is a fragment: not measured"
        elif pm is None or cm_ is None: note = "no parseable pair: not measured"
        else:
            formula = str(descriptors.CalcMolFormula(pm) == descriptors.CalcMolFormula(cm_)).lower()
            a, b = curated_join._generic_scaffold(pm, Chem, Murcko), curated_join._generic_scaffold(cm_, Chem, Murcko)
            skel = "" if a is None or b is None else str(a == b).lower()
            tan = f"{DataStructs.TanimotoSimilarity(gen.GetFingerprint(pm), gen.GetFingerprint(cm_)):.3f}"
            vs_summary["measured"] += 1; vs_summary["formula_agrees"] += formula == "true"; vs_summary["skeleton_agrees"] += skel == "true"
        vs_rows.append((r["cluster"], bid, best.label, pred.get("structure_route") or "", c.name, formula, skel, tan, note))
with open(out / "curated_vs_predicted.tsv", "w", newline="") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow(("truth_cluster", "consolidated_bgc", "curated_label", "structure_route", "curated_compound", "formula_agrees", "skeleton_agrees", "tanimoto_morgan", "note"))
    w.writerows(vs_rows)

def plain(v): return {"k": v.k, "n": v.n, "rate": v.rate, "low": v.low, "high": v.high, "text": v.text()} if isinstance(v, ho.Interval) else v
result = {"run_id": run_id, "scope": ("Af293 only; retrieval-heavy; not the PI's held-out set" if GENOME_LABEL == "af293" else f"{GENOME_LABEL}; retrieval-heavy unless the genome is held out of the references"), "tree": str(sample), "diamond_tables": len(tables), "diamond_sha256": digest.hexdigest(),
          "curated_provenance": catalog.provenance, "match_rule_version": rule.rule_version, "genome_taxid": GENOME_TAXID,
          "truth_rows": len(rows_truth), "truth_rows_left_out_not_reviewed": not_reviewed,
          "holdouts": {m: ho.holdout_record(m, run_id=run_id) for m in ho.HOLDOUT_MODES},
          "scores": {m: {k: plain(v) for k, v in s.items()} for m, s in scores.items()}, "d_c2": check, "per_cluster": per_cluster, "curated_vs_predicted": dict(vs_summary)}
(out / "holdout.json").write_text(json.dumps(result, indent=1, default=str))
print(run_id)
for m, s in scores.items():
    print(f"{m:16s} truth {s['clusters_with_truth']:2d} S1 {s['s1_precision'].text()} | S2 {s['s2_precision'].text()} (strict {s['s2_precision_strict'].text()}) | recall {s['recall'].text()} | S3/S4 {s['s3_s4_rate'].text()} | labels {s['labels']}")
print("D-C2:", check)
print("vs predicted:", dict(vs_summary))
