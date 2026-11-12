#!/usr/bin/env python
"""How many kept genes does Gene Prediction flag ``weak_gene_model`` in each Starship of a batch? (T783; docs/gene_prediction.md section 4.11, rule GP-18.) A maintainer script.

    python tests/benchmark/weak_gene_model_batch.py <results root> [--tsv OUT]

Reads a directory of results trees (a batch: ``<root>/<sample>/``) and **nothing else is touched**: no tool runs and no tree is written. For each sample it reads the Gene
Prediction report through ``ResultsLayout.locate`` and asks **the package's own function** (``funsuite_bgc_np.weak_gene_model.flags_by_locus_tag``: the flag a report
records, or, for a report written before the flag, the one the two support counts and the host curation give) which kept genes carry the flag. Run it with ``PYTHONPATH`` at the checkout whose
code you want to measure.

It prints the totals, the number of Starships with and without a flagged gene, the flagged genes per Starship (min, median, max), and, against the working definition of
T287's study (``weak``: no intact protein alignment, or none recorded, and at most one predictor agreeing, 0 or 1), the genes the study counts and the flag does not, by
what they are (predictors agreeing, alignment count, ``curation``: the genes no predictor proposed, the genes a host-genome model backs and the genes whose alignment count is not recorded). With ``--tsv`` it writes one line per sample: the genes kept, the genes flagged, their share and the genes
the study's definition counts.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from funsuite_bgc_np.results_layout import ResultsLayout
from funsuite_bgc_np.weak_gene_model import WEAK_GENE_MODEL_FLAG, flags_by_locus_tag
from funsuite_bgc_np.step_reports import GENE_PREDICTION_REPORT

COLUMNS = ("sample", "genes_kept", "weak_gene_model", "share", "study_weak")


def study_weak(support: dict | None) -> bool:
    """T287's working definition (its ``p2_census.py``): the alignment count is 0 or not recorded, and the predictors agreeing are 0 or 1."""
    support = support or {}
    return support.get("protein_alignments_intact") in (0, None) and support.get("predictors_agreeing") in (0, 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("root", type=Path, help="a directory of results trees, one per sample")
    parser.add_argument("--tsv", type=Path, default=None, help="write one line per sample here")
    args = parser.parse_args(argv)
    rows: list[dict[str, object]] = []
    only_study: Counter[tuple[object, ...]] = Counter()
    for sample_dir in sorted(path for path in args.root.iterdir() if path.is_dir()):
        report_path = ResultsLayout(sample_dir).locate(GENE_PREDICTION_REPORT)
        flags = flags_by_locus_tag(sample_dir)
        if flags is None:
            print(f"{sample_dir.name}: no readable Gene Prediction report at {report_path}", file=sys.stderr)
            continue
        genes = json.loads(report_path.read_text(encoding="utf-8"))["genes"]
        flagged = weak = 0
        for gene in genes:
            mine = WEAK_GENE_MODEL_FLAG in flags[gene["locus_tag"]]
            theirs = study_weak(gene.get("support"))
            flagged += mine
            weak += theirs
            if theirs and not mine:
                support = gene.get("support") or {}
                only_study[(support.get("predictors_agreeing"), support.get("protein_alignments_intact"), gene.get("curation"))] += 1
        rows.append({"sample": sample_dir.name, "genes_kept": len(genes), "weak_gene_model": flagged, "share": f"{flagged / len(genes) if genes else 0:.4f}", "study_weak": weak})
    if not rows:
        print("no sample with a Gene Prediction report", file=sys.stderr)
        return 1
    counts = sorted(int(row["weak_gene_model"]) for row in rows)  # type: ignore[call-overload]
    kept = sum(int(row["genes_kept"]) for row in rows)  # type: ignore[call-overload]
    print(f"{len(rows)} Starships, {kept} kept genes")
    print(f"flagged {WEAK_GENE_MODEL_FLAG}: {sum(counts)} ({sum(counts) / kept:.1%}); Starships with a flagged gene {sum(1 for n in counts if n)}, without {sum(1 for n in counts if not n)}")
    print(f"flagged per Starship: min {counts[0]}, median {statistics.median(counts):g}, max {counts[-1]}")
    print(f"T287's weak definition on the same reports: {sum(int(row['study_weak']) for row in rows)}")  # type: ignore[call-overload]
    print("counted by the study and not flagged (predictors agreeing, intact alignments, curation): genes")
    for key, count in sorted(only_study.items(), key=lambda item: (-item[1], str(item[0]))):
        print(f"  {key}: {count}")
    if args.tsv is not None:
        with args.tsv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
