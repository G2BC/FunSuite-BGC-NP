"""The GO terms of a sample's genes, counted and tested for over-representation, for the GO panel of the two dashboards.

THE SERVER DOES NOT SERVE THESE ROWS. A gene's GO terms are evidence rows of eggNOG-mapper and InterProScan in the results tree
(<sample>/<BGC Annotate folder>/evidence/eggnog_mapper.tsv and interproscan_ingest.tsv); the dataset the web loads holds none of
them and the evidence endpoint gives a row only when a gene's summary cites it. This script therefore reads the two tables on
disk, in the tree the server names for the sample. It is the one tool of the proposal that reads a results tree directly, and
the one that computes a statistic; the proposal says what the application would need to draw the same panel.

What it does, and nothing else:

1. A gene's terms: the rows whose GO id the pipeline's own check found current (``go_status``), without the rows its
   over-propagation rules tagged (``go_tags``), each by its primary id, with every ancestor by is_a and part_of (the package's
   own reader of the pinned ontology, funsuite_bgc_np.go_ontology) and without the three roots.
2. The reference set: the genes of the sample that have at least one such term. For a genome these are genes of the clusters
   only, because BGC Annotate annotates no other gene of a genome; for a Starship they are the genes of the element.
3. A test for each group of genes (a genome: the genes of the clusters of one class; a Starship: the genes of its cluster):
   the one-sided hypergeometric test (Fisher's exact test, upper tail) of each term at least MIN_GENES genes of the group
   carry, corrected by Benjamini and Hochberg within the group and the namespace.
4. The genes by term of a GO slim (the subset SLIM of the same ontology file), in the cluster and outside it.

Written to mockups/data/go_<tag>.json.

Usage: conda run -n funsuite-bgc-np python docs/redesign/tools/snapshot_go_data.py [server base URL] [tags, comma separated]
(default http://127.0.0.1:8791, a server started for the proposal, never the one on port 8080). Read-only.
"""
import collections
import csv
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from scipy.stats import hypergeom

    from funsuite_bgc_np.go_ontology import open_installed
except ImportError as error:
    sys.exit(f"Run this in the project's environment (conda run -n funsuite-bgc-np python ...): {error}")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
OUT = Path(__file__).resolve().parents[1] / "mockups" / "data"
FOLDER = "ab5f1d891200"
SAMPLES = {"genome_fusarium": "GCA_012959155.1", "starship_example": f"{FOLDER}/SSB002279.1", "starship_typical": f"{FOLDER}/SSB000683.1"}
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
TABLES = ("eggnog_mapper.tsv", "interproscan_ingest.tsv")
EVIDENCE_DIRS = ("d_step2_bgc_annotate/evidence", "bgc_annotate/evidence")   # layout 2, layout 1
ROOTS = {"GO:0003674", "GO:0008150", "GO:0005575"}
MIN_GENES = {"genome": 3, "starship": 2}
ALPHA = 0.05
SLIM = "goslim_yeast"   # the slim a fungal database maintains (SGD); the generic slim counts terms no fungus has (photosynthesis, plastid)
csv.field_size_limit(10 ** 9)


def get(path, **query):
    with urllib.request.urlopen(f"{BASE}{path}?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote), timeout=300) as response:
        return json.loads(response.read())


def tree_of(key):
    """The results tree of a sample: the folder at or above the path the server's own sample list gives that holds the evidence tables."""
    for row in get("/api/samples").get("samples") or []:
        if row.get("id") == key and row.get("path"):
            for folder in (Path(row["path"]), *Path(row["path"]).parents):
                if any((folder / d).is_dir() for d in EVIDENCE_DIRS):
                    return folder
    raise SystemExit(f"the server lists no results tree with BGC Annotate evidence tables for {key}")


def gene_terms(tree, ontology):
    """locus tag -> the set of its terms with their ancestors; and what was read and left out."""
    evidence = next((tree / d for d in EVIDENCE_DIRS if (tree / d).is_dir()), None)
    if evidence is None:
        raise SystemExit(f"{tree}: no BGC Annotate evidence folder")
    direct = collections.defaultdict(set)
    counts = collections.Counter()
    for name in TABLES:
        with (evidence / name).open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                if row["feature_type"] != "go_term":
                    continue
                q = json.loads(row["qualifiers"] or "{}")
                counts[f"{row['annotator']}: rows"] += 1
                if q.get("go_status") != "current":
                    counts["left out: id not current in the pinned release"] += 1
                elif q.get("go_tags"):
                    counts["left out: tagged by the over-propagation rules"] += 1
                else:
                    direct[row["locus_tag"]].add(q.get("go_primary_id") or row["feature_id"])
    full = {}
    for locus_tag, terms in direct.items():
        every = set(terms)
        for term in terms:
            every |= ontology.ancestors(term)
        full[locus_tag] = every - ROOTS
    return full, dict(counts)


def adjusted(p_values):
    """Benjamini and Hochberg."""
    n = len(p_values)
    order = sorted(range(n), key=lambda i: p_values[i])
    out, previous = [0.0] * n, 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        previous = min(previous, p_values[i] * n / rank)
        out[i] = previous
    return out


def test(full, group, universe, ontology, min_genes):
    """Every term at least ``min_genes`` genes of the group carry: its counts, its p-value and its adjusted p-value."""
    inside = group & universe
    in_universe = collections.Counter(t for g in universe for t in full[g])
    in_group = collections.Counter(t for g in inside for t in full[g])
    by_namespace = collections.defaultdict(list)
    for term, k in in_group.items():
        if k >= min_genes:
            p = float(hypergeom.sf(k - 1, len(universe), in_universe[term], len(inside)))
            by_namespace[ontology.terms[term].namespace].append({"id": term, "name": ontology.terms[term].name, "namespace": ontology.terms[term].namespace,
                                                                 "group_genes": k, "group_size": len(inside), "set_genes": in_universe[term], "set_size": len(universe), "p": p})
    rows = []
    for items in by_namespace.values():
        for item, q in zip(items, adjusted([item["p"] for item in items]), strict=True):
            item["p_adjusted"] = q
            rows.append(item)
    return sorted(rows, key=lambda r: (r["p"], r["id"])), len(inside)


def lineage(ontology, rows):
    """Of the terms of one test in the order given, those that are neither an ancestor nor a descendant of a term kept before them."""
    kept = []
    for row in rows:
        if not any(row["id"] in ontology.ancestors(k["id"]) or k["id"] in ontology.ancestors(row["id"]) for k in kept):
            kept.append(row)
    return kept


def snapshot(tag, key, ontology):
    report = get("/api/results", sample=key)
    kind = "starship" if (report.get("metadata") or {}).get("input_from_step") == "gene_prediction" else "genome"
    full, read = gene_terms(tree_of(key), ontology)
    clusters = [b for b in report.get("bgcs") or [] if not b.get("whole_sequence")]
    every = {g["locus_tag"] for b in report.get("bgcs") or [] for g in b.get("genes") or []} | {g["locus_tag"] for g in report.get("genes_outside_bgcs") or []}
    universe = set(full) & every
    groups = collections.OrderedDict()
    if kind == "genome":
        for b in clusters:
            groups.setdefault(b.get("consensus_class"), set()).update(g["locus_tag"] for g in b.get("genes") or [])
    else:
        for b in clusters:
            groups[b["consolidated_id"]] = {g["locus_tag"] for g in b.get("genes") or []}
    tests = []
    for name, members in groups.items():
        rows, annotated = test(full, members, universe, ontology, MIN_GENES[kind])
        significant = [r for r in rows if r["p_adjusted"] < ALPHA]
        leads = {r["id"] for r in lineage(ontology, significant)}
        tests.append({"group": name, "genes": len(members), "annotated": annotated, "terms_tested": len(rows), "significant": len(significant),
                      "terms": [{**r, "lead": r["id"] in leads} for r in significant], "lowest": rows[:6] if not significant else []})
    in_cluster = {g for members in groups.values() for g in members} if kind == "starship" else set()
    slim_terms = {t for t, term in ontology.terms.items() if SLIM in term.subsets and not term.obsolete} - ROOTS
    slim = collections.defaultdict(lambda: {"cluster": 0, "rest": 0})
    for g in universe:
        for t in full[g] & slim_terms:
            slim[t]["cluster" if g in in_cluster else "rest"] += 1
    out = {
        "tag": tag, "sample": key, "kind": kind, "go_release": ontology.release, "ontology_sha256": ontology.sha256,
        "source": "the evidence tables of the results tree (eggnog_mapper.tsv, interproscan_ingest.tsv): the server serves no GO rows",
        "rows": read, "genes": len(every), "annotated_genes": len(universe),
        "method": {"test": "one-sided hypergeometric test (Fisher's exact test, upper tail)", "correction": "Benjamini and Hochberg, within a group and a namespace", "alpha": ALPHA,
                   "min_genes": MIN_GENES[kind], "reference_set": "the genes of the clusters with at least one term" if kind == "genome" else "the genes of the element with at least one term",
                   "terms": "current ids, without the rows the over-propagation rules tagged, with every ancestor by is_a and part_of, without the three roots",
                   "redundancy": "lead: of the significant terms of a group, in the order of the p-value, the first of each line of descent"},
        "tests": tests,
        "slim": {"subset": SLIM, "terms": sorted(({"id": t, "name": ontology.terms[t].name, "namespace": ontology.terms[t].namespace, **parts} for t, parts in slim.items()),
                                                   key=lambda r: (r["namespace"], -(r["cluster"] + r["rest"]), r["id"]))},
    }
    (OUT / f"go_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"go_{tag}.json: {len(universe)} of {len(every)} genes with a term; " + "; ".join(f"{t['group']}: {t['significant']} of {t['terms_tested']} terms below {ALPHA}" for t in tests)
          + f"; {len(slim)} {SLIM} terms")


def main():
    ontology = open_installed()
    for tag, key in SAMPLES.items():
        if ONLY is None or tag in ONLY:
            snapshot(tag, key, ontology)


if __name__ == "__main__":
    main()
