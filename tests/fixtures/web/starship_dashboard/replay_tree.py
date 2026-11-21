"""Replay BGC Annotate's reconciliation on a COPY of a kept Starship tree whose BGC Mining was run again, and write it into the copy's BGC Annotate report (T823).

``PYTHONPATH=src python tests/fixtures/web/starship_dashboard/replay_tree.py <tree copy>`` is what makes a kept Starship (the EBC batch, v0.2.0: one whole-sequence BGC no detector called) servable as
a Starship of the code of T823 (a BGC exists only when a BGC Mining detector called it): ``funsuite consolidate --from-gene-prediction <tree copy>`` has already been run on the copy (zero BGCs, or the
detected clusters alone, CoreFinder over their GenBank files only), and this script re-reads the kept evidence tables of ``d_step2_bgc_annotate/evidence/`` through the package's own
``runner._reconcile`` (no annotator runs, no search, nothing is downloaded) over the new scope and writes the result into ``bgc_annotate.json`` of the copy: ``genes``, ``bgcs``,
``reconciliation_version``, ``vocabulary_version``, ``metadata.reconciliation`` and ``metadata.scope``; nothing else of the report changes. ``funsuite curated-join`` and the three steps after it are then run on the copy.

Two kinds of kept rows are left out because the code of T823 no longer writes them: the CoreFinder gene-role rows of a gene that no BGC lists (CoreFinder read the whole sequence until T823; ``INGEST_VERSION``
6 of ``context_ingest``) and the BGC rows of a BGC the new consolidation does not have (the whole-sequence BGC). The kept report was written by v0.2.0, which ran fewer annotators than today's default
set (no PHI-base, no virulence families, no self-resistance); a replay shows what today's reconciliation says of the kept rows, as every replay of the batch does. The enzyme nomenclature and the Gene Ontology
the run reads are the installed ones: set ``FUNSUITE_ENZYME_DIR`` and ``FUNSUITE_GO_DIR`` to directories made by ``funsuite setup --tools enzyme,go``. The script asserts that it runs the checkout's code.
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
from funsuite_bgc_np.annotation_contract import vocabulary  # noqa: E402
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, AnnotationToolRun  # noqa: E402

#: The gene rows the code of T823 does not write for a gene that no BGC lists.
CORE_FINDER_GENE_ROWS = {"corefinder_gene_role"}


def replay(tree: Path):
    """``(scope, reconciled)`` of the kept evidence of ``tree`` over the scope of its BGC Mining report as it is now."""
    scope = runner.load_scope(tree / "c_step1_bgc_mining" / "bgc_mining.json")
    report = json.loads((tree / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    runs = [AnnotationToolRun.model_validate(run) for run in report["tool_runs"] if run["annotator"] != "annotation_reconcile"]
    bgc_ids = {bgc.bgc_id for bgc in scope.bgcs}
    outside_keys = {gene.seq_key for gene in scope.genes.values() if not gene.bgc_ids and gene.seq_key is not None}
    inside_keys = {gene.seq_key for gene in scope.genes.values() if gene.bgc_ids and gene.seq_key is not None}
    left_out_keys = outside_keys - inside_keys
    rows_by_key: dict[str, dict[str, AnnotationEvidence]] = {}
    bgc_rows: dict[str, list[AnnotationEvidence]] = {}
    dropped = 0
    for table in sorted((tree / "d_step2_bgc_annotate" / "evidence").glob("*.tsv")):
        is_bgc = table.name.endswith(".bgc.tsv")
        annotator = table.name.removesuffix(".bgc.tsv" if is_bgc else ".tsv")
        with table.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t")
            next(reader)
            parsed = [AnnotationEvidence.from_tsv_values(cells, bgc=is_bgc) for cells in reader]
        if is_bgc:
            kept = [row for row in parsed if set(row.bgc_ids) & bgc_ids]
            dropped += len(parsed) - len(kept)
            bgc_rows[annotator] = kept
        else:
            for row in parsed:
                if annotator == "context_ingest" and row.feature_type in CORE_FINDER_GENE_ROWS and row.seq_key in left_out_keys:
                    dropped += 1
                    continue
                rows_by_key.setdefault(str(row.seq_key), {}).setdefault(row.evidence_id, row)
    reference = report["metadata"]["annotator_summaries"].get("reference_homology", {})
    funbgcs = reference.get("funbgcs_entry_similarity")
    reconciled = runner._reconcile(
        scope, runs, rows_by_key, bgc_rows, set(bgc_rows), print,
        below_floor_by_bgc(reference.get("mibig_entry_similarity")), summary_floor_by_bgc(funbgcs), summary_derived(funbgcs), report["metadata"].get("host_context", "unknown"),
    )
    assert reconciled.result is not None, reconciled.warning
    print(f"{scope.sample_id}: {len(scope.bgcs)} BGC(s), {len(scope.genes)} genes, {dropped} kept row(s) the code of T823 does not write left out")
    return scope, reconciled, report


def main(tree: Path) -> None:
    scope, reconciled, report = replay(tree)
    result = reconciled.result
    report["genes"] = [gene.model_dump(mode="json") for gene in result.genes]
    report["bgcs"] = [bgc.model_dump(mode="json") for bgc in result.bgcs]
    report["reconciliation_version"] = result.version
    report["vocabulary_version"] = vocabulary().version
    report["metadata"]["reconciliation"] = result.summary
    report["metadata"]["scope"] = scope.description()
    report["tool_runs"] = [run for run in report["tool_runs"] if run["annotator"] != "annotation_reconcile"] + [reconciled.run.model_dump(mode="json")]
    (tree / "d_step2_bgc_annotate" / "bgc_annotate.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
