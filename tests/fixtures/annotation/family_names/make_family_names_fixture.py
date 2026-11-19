"""Replay BGC Annotate's reconciliation on a kept results tree and keep the names of the families its summaries cite (T791).

``PYTHONPATH=src python tests/fixtures/annotation/family_names/make_family_names_fixture.py <results tree> <out.json>`` reads, read-only, ``<tree>/c_step1_bgc_mining/bgc_mining.json`` (layout 2)
and ``<tree>/d_step2_bgc_annotate/`` (``bgc_annotate.json`` for the tool runs and the evidence tables ``evidence/*.tsv`` for the rows), runs the package's own ``runner._reconcile`` on them (no annotator
runs: the rows are the kept ones, so no tool searches and nothing is downloaded) and writes the record ``metadata.reconciliation.family_names`` with the counts of the ids the summaries cite
(``cited``), which is what ``web/src/tests/familyNames.records.json`` holds. The enzyme nomenclature the run reads is the installed release: set ``FUNSUITE_ENZYME_DIR`` to a directory made by
``funsuite setup --tools enzyme`` (no asset is read otherwise). Run it with ``PYTHONPATH=src`` so the code under test is the checkout's (the script asserts it).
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

#: The classes whose subclass is a family the record names, by the kind of family (the class map's ``subclass_from``).
SUBCLASS_KINDS = {"tf_dbd_family": "tf_family", "transporter_tc": "tc_family", "cyp_clade": "panther_family", "peptidase_family": "merops_family", "cazy_family": "cazy_family"}


def replay(tree: Path):
    """Run ``runner._reconcile`` on the kept tree, read-only; returns ``(scope, result)`` (``make_cazy_families_fixture.py`` reuses it, T810)."""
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
    return scope, reconciled.result


def main(tree: Path, out: Path) -> None:
    scope, result = replay(tree)
    subclass_from = {entry.id: entry.subclass_from for entry in runner.load_reconcile_resources().classes if entry.subclass_from}
    cited: dict[str, dict[str, dict[str, int]]] = {}
    for gene in result.genes:
        kind = SUBCLASS_KINDS.get(subclass_from.get(gene.protein_class or "", ""))
        if kind and gene.subclass:
            by_class = cited.setdefault("genes", {}).setdefault(gene.protein_class, {})
            by_class[gene.subclass] = by_class.get(gene.subclass, 0) + 1
    cited["bgcs"] = {
        "tf_families": sorted({family for bgc in result.bgcs for family in bgc.tf_families}),
        "tc_families": sorted({family for bgc in result.bgcs for family in bgc.tc_families}),
    }
    out.write_text(
        json.dumps(
            {
                "sample": scope.sample_id,
                "made_by": "tests/fixtures/annotation/family_names/make_family_names_fixture.py: runner._reconcile on the kept evidence tables of the sample (no tool, no search)",
                "reconciliation_version": result.version,
                "cited": cited,
                "family_names": result.summary["family_names"],
            },
            indent=1,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{out}: {len(result.summary['family_names']['families'])} entries for {len(result.genes)} genes and {len(result.bgcs)} BGCs")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
