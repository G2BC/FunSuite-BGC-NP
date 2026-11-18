"""Replay BGC Annotate's reconciliation on kept results trees and keep the record of the GO terms of their genes (T792).

``PYTHONPATH=src python tests/fixtures/annotation/go_terms/make_go_terms_fixture.py <out.json> <tag>=<results tree> [<tag>=<results tree> ...]`` reads, read-only, each tree's
``c_step1_bgc_mining/bgc_mining.json`` (layout 2) and ``d_step2_bgc_annotate/`` (``bgc_annotate.json`` for the tool runs and the evidence tables ``evidence/*.tsv`` for the rows), runs the package's
own ``runner._reconcile`` on them (no annotator runs: the rows are the kept ones, so no tool searches and nothing is downloaded) and writes ``metadata.reconciliation.go_terms`` of each, which is what
``web/src/tests/goTerms.records.json`` holds. The installed Gene Ontology and enzyme nomenclature are read: set ``FUNSUITE_GO_DIR`` and ``FUNSUITE_ENZYME_DIR`` to the directories
``funsuite setup --tools go,enzyme`` made (no asset is read otherwise). Run it with ``PYTHONPATH=src`` so the code under test is the checkout's (the script asserts it).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import funsuite_bgc_np

csv.field_size_limit(1 << 30)
REPO = Path(__file__).resolve().parents[4]
assert Path(funsuite_bgc_np.__file__).resolve().is_relative_to(REPO), f"run with PYTHONPATH=src: {funsuite_bgc_np.__file__}"

from funsuite_bgc_np.bgc_annotate import runner  # noqa: E402
from funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity import summary_derived, summary_floor_by_bgc  # noqa: E402
from funsuite_bgc_np.bgc_annotate.mibig_entry_similarity import below_floor_by_bgc  # noqa: E402
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, AnnotationToolRun  # noqa: E402


def replay(tree: Path):
    """``(scope, runs, reconciliation result)`` of the kept tree: the package's own ``runner._reconcile`` on its kept evidence rows."""
    scope = runner.load_scope(tree / "c_step1_bgc_mining" / "bgc_mining.json")
    report = json.loads((tree / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    runs = [AnnotationToolRun.model_validate(run) for run in report["tool_runs"] if run["annotator"] != "annotation_reconcile"]
    rows_by_key: dict[str, dict[str, AnnotationEvidence]] = {}
    bgc_rows: dict[str, list[AnnotationEvidence]] = {}
    for table in sorted((tree / "d_step2_bgc_annotate" / "evidence").glob("*.tsv")):
        is_bgc = table.name.endswith(".bgc.tsv")
        annotator = table.name.removesuffix(".bgc.tsv" if is_bgc else ".tsv")
        with table.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t")
            next(reader)
            parsed = [AnnotationEvidence.from_tsv_values(cells, bgc=is_bgc) for cells in reader]
        if is_bgc:
            bgc_rows[annotator] = parsed
        else:
            for row in parsed:
                rows_by_key.setdefault(str(row.seq_key), {}).setdefault(row.evidence_id, row)
    reference = report["metadata"]["annotator_summaries"].get("reference_homology", {})
    funbgcs = reference.get("funbgcs_entry_similarity")
    reconciled = runner._reconcile(
        scope, runs, rows_by_key, bgc_rows, set(bgc_rows), print,
        below_floor_by_bgc(reference.get("mibig_entry_similarity")), summary_floor_by_bgc(funbgcs), summary_derived(funbgcs), report["metadata"].get("host_context", "unknown"),
    )
    assert reconciled.result is not None, reconciled.warning
    return scope, runs, reconciled.result


def main(out: Path, trees: dict[str, Path]) -> None:
    records: dict[str, str] = {}
    for tag, tree in trees.items():
        scope, _, result = replay(tree)
        record = result.summary["go_terms"]
        records[tag] = json.dumps(
            {"sample": scope.sample_id, "reconciliation_version": result.version, "go_terms": record}, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        print(f"{tag}: {record['status']}, {record.get('annotated_genes')} of {record.get('genes')} genes carry a term, {len(record['tests'])} groups tested")
    made_by = "tests/fixtures/annotation/go_terms/make_go_terms_fixture.py: runner._reconcile on the kept evidence tables of each sample (no tool, no search)"
    body = ",\n".join(f"  {json.dumps(tag)}: {text}" for tag, text in records.items())
    out.write_text('{\n "made_by": ' + json.dumps(made_by) + ',\n "records": {\n' + body + "\n }\n}\n", encoding="utf-8")


if __name__ == "__main__":
    pairs = [argument.partition("=") for argument in sys.argv[2:]]
    if len(sys.argv) < 3 or any(not tag or not tree for tag, _, tree in pairs):
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve(), {tag: Path(tree).resolve() for tag, _, tree in pairs})
