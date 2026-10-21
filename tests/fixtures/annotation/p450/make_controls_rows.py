"""Write ``controls_rows.json``: the rows ``reference_homology`` and ``eggnog_mapper`` make for the gold set's housekeeping
controls (T264: CYP51 cyp51B E9QY26, CYP61 erg5 Q4WK25, and cyp51A Q4WNT5, which the CYP51 control's query returned) and
one secondary-metabolism P450 (GliC, AFUA_6G09670), from real runs of the two tools on them (T278).

Usage (from the repository root, with the funsuite package importable and the installed characterized references of
``funsuite setup --tools refhits`` named by FUNSUITE_REFHITS_DIR, and the eggNOG 7 data of ``funsuite setup --tools eggnog``
by FUNSUITE_EGGNOG_DIR, both read for the references' metadata and the labels only)::

    funsuite refhits --fasta controls.faa --output <out>/refhits_full
    funsuite refhits --fasta controls.faa --output <out>/refhits_benchmark --benchmark
    funsuite eggnog --fasta controls.faa --output <out>/eggnog
    python tests/fixtures/annotation/p450/make_controls_rows.py <out> tests/fixtures/annotation/p450

``controls.faa`` holds the four proteins under their UniProtKB accession (UniSave, at the entry versions
``resources/p450/housekeeping.yaml`` pins) and GliC under its locus tag. The rows are made from the tools' own raw tables
by the annotators' own functions (``refhits.hit_rows``, ``eggnog.rows_from_run``), so they are what the annotators write.
Kept: by protein and by mode (``full``, ``benchmark``: the benchmark databases without the gold set's leakage proteins,
spec §5 rule 5), the ``ref_hit`` rows at identity >= 0.70 or of rank <= 2, and the ``kegg_ko`` rows.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from funsuite_bgc_np import eggnog as eg
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.bgc_annotate import refhits
from funsuite_bgc_np.bgc_annotate.eggnog import rows_from_run


def _ref_rows(out: Path, benchmark: bool) -> dict[str, list[dict]]:
    raw = out / ("refhits_benchmark" if benchmark else "refhits_full") / "raw"
    record = json.loads((raw.parent / "refhits.json").read_text(encoding="utf-8"))
    search = refdb.ReferenceSearch(benchmark=benchmark)
    databases = search.databases()
    hits = {db.key: refdb.parse_hits((raw / f"diamond_{db.key}.tsv").read_text(encoding="utf-8")) for db in databases}
    references = {db.key: search.references(db.key, {str(h["sseqid"]) for h in hits[db.key]}) for db in databases}
    rows = refhits.hit_rows(hits, references, databases, record["tool_version"], refhits.ref_hit_thresholds())
    return {
        query: [r for r in found if float(r["identity"]) >= 0.70 or int(r["qualifiers"]["rank"]) <= 2]
        for query, found in sorted(rows.items())
    }


def _eggnog_rows(out: Path) -> dict[str, list[dict]]:
    raw = out / "eggnog" / "raw"
    record = json.loads((raw.parent / "eggnog.json").read_text(encoding="utf-8"))
    run = eg.EmapperRun(
        annotations=eg.read_annotations(raw / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}"),
        seeds=eg.read_seed_orthologs(raw / f"{eg.OUTPUT_PREFIX}{eg.SEED_ORTHOLOGS_SUFFIX}"),
        dropped=eg.read_dropped(raw / f"{eg.OUTPUT_PREFIX}{eg.DROPPED_SUFFIX}"),
        command=[],
    )
    rows = rows_from_run(run, record["tool_version"], record["database_release"], eg.eggnog_root())
    return {query: [r for r in found if r["feature_type"] == "kegg_ko"] for query, found in sorted(rows.items())}


def main(out: Path, fixture: Path) -> None:
    document = {
        "reference_homology": {"full": _ref_rows(out, False), "benchmark": _ref_rows(out, True)},
        "eggnog_mapper": _eggnog_rows(out),
    }
    (fixture / "controls_rows.json").write_text(json.dumps(document, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
