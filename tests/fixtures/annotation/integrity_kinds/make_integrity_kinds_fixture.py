"""Make the integrity rows of a kept results tree again and keep the gene summaries that show each state of the integrity check (T820).

``PYTHONPATH=src python tests/fixtures/annotation/integrity_kinds/make_integrity_kinds_fixture.py rows <tree copy> <InterProScan run dir>``
    writes ``<tree copy>/d_step2_bgc_annotate/evidence/catalytic_integrity.tsv`` again with the annotator's own functions (``catalytic.read_run``, ``domains_of``,
    ``align_to_model``, ``assess``, ``domain_rows``, ``pirsr_rows``) on the kept InterProScan run of the tree: no tool runs, nothing is searched. It needs the Pfam models of the
    rules (``FUNSUITE_CATALYTIC_INTEGRITY_DIR``, made by ``funsuite setup --tools catalytic_integrity``). ``<tree copy>`` is a scratch copy: the kept tree is never written.

``PYTHONPATH=src python tests/fixtures/annotation/integrity_kinds/make_integrity_kinds_fixture.py records <out.json> <tag>=<tree copy> [<tag>=<tree copy> ...]``
    replays ``runner._reconcile`` on each tree (``make_family_names_fixture.replay``) and writes, for each, one gene summary for every pair of integrity label and
    kind its genes show, the first gene of each source of a verdict (T824), the first gene that carries each flag of P16's integrity rule, and the genes of the role ``starship_machinery``:
    ``web/src/tests/integrityKinds.records.json``. A record is a gene summary as reconciliation wrote it (``GeneAnnotation.model_dump``), nothing edited.

Both need ``FUNSUITE_ENZYME_DIR`` (``funsuite setup --tools enzyme``); run with ``PYTHONPATH=src`` so the code under test is the checkout's (asserted).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import funsuite_bgc_np

REPO = Path(__file__).resolve().parents[4]
assert Path(funsuite_bgc_np.__file__).resolve().is_relative_to(REPO), f"run with PYTHONPATH=src: {funsuite_bgc_np.__file__}"

from funsuite_bgc_np import catalytic_rules as cr  # noqa: E402
from funsuite_bgc_np.bgc_annotate import catalytic, runner  # noqa: E402
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import load_interproscan_run  # noqa: E402
from funsuite_bgc_np.consolidation.models import AnnotationEvidence  # noqa: E402

P16_FLAGS = ("e1_without_integrity_check", "e1_truncated_integrity", "e1_degraded_as_reference")


def integrity_rows(tree: Path, run_dir: Path) -> int:
    """Write the tree's ``catalytic_integrity.tsv`` again from its kept InterProScan run; the number of rows written."""
    scope = runner.load_scope(tree / "c_step1_bgc_mining" / "bgc_mining.json")
    rule_set = cr.load_rules()
    problems, _ = cr.installed_models_problems(rule_set=rule_set)
    assert not problems, problems
    active = rule_set.active_models()
    record = load_interproscan_run(run_dir)
    assert record is not None, f"{run_dir} holds no InterProScan run record"
    reading = catalytic.read_run(run_dir, record, scope.proteins, active)
    models = cr.load_models(accessions=list(active))
    threshold = catalytic.min_model_coverage()
    table = tree / "d_step2_bgc_annotate" / "evidence" / "catalytic_integrity.tsv"
    lines = [table.read_text(encoding="utf-8").splitlines()[0]]
    for key, protein in scope.proteins.items():
        found = reading.by_key.get(key)
        if found is None:
            continue
        rows = []
        for accession in sorted(found.locations):
            rule, model = active[accession]
            for domain in catalytic.domains_of(accession, found.locations[accession], len(protein.translation)):
                begin, finish = domain.region
                alignment = catalytic.align_to_model(models[accession], protein.translation[begin - 1 : finish], begin, f"{key}/{begin}-{finish}")
                assessment = catalytic.assess(model, alignment, threshold)
                if assessment.outside:  # a domain outside the rule makes no row (as CatalyticIntegrity.annotate does)
                    continue
                aligned = alignment if assessment.status != catalytic.NOT_ASSESSED else None
                rows.extend(catalytic.domain_rows(rule, model, domain, aligned, assessment, found.sites, rule_set.pfam_release, threshold, protein.translation))
        rows.extend(catalytic.pirsr_rows(found.pirsr, reading.version))  # T824: InterProScan's PIRSR, positive only (as CatalyticIntegrity.annotate writes them)
        for tag in protein.locus_tags:
            gene = scope.genes[tag]
            identity = {"locus_tag": tag, "protein_id": gene.protein_id, "bgc_ids": list(gene.bgc_ids), "seq_key": key, "annotator": catalytic.ANNOTATOR}
            lines.extend("\t".join(AnnotationEvidence.create(**row, **identity).tsv_values()) for row in rows)
    table.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines) - 1


def _replay(tree: Path):
    spec = importlib.util.spec_from_file_location("family_names_maker", REPO / "tests" / "fixtures" / "annotation" / "family_names" / "make_family_names_fixture.py")
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
    return maker.replay(tree)


def records(out: Path, trees: dict[str, Path]) -> None:
    samples = {}
    for tag, tree in trees.items():
        scope, result = _replay(tree)
        kept: dict[str, dict] = {}
        seen: set[tuple[str | None, str | None]] = set()
        flags_seen: set[str] = set()
        counts: dict[str, int] = {}
        for gene in result.genes:
            pair = (gene.integrity, gene.integrity_kind)
            counts[f"{gene.integrity}/{gene.integrity_kind}"] = counts.get(f"{gene.integrity}/{gene.integrity_kind}", 0) + 1
            new_flags = {flag.flag for flag in gene.flags if flag.flag in P16_FLAGS} - flags_seen
            source = ("source", gene.integrity_source)  # T824: the first gene of each source of a verdict, InterProScan's PIRSR among them
            if pair not in seen or gene.role == "starship_machinery" or new_flags or source not in seen:
                seen.add(pair)
                seen.add(source)
                flags_seen |= new_flags
                kept[gene.locus_tag] = gene.model_dump(mode="json")
        samples[tag] = {
            "sample": scope.sample_id,
            "reconciliation_version": result.version,
            "genes_by_integrity_and_kind": dict(sorted(counts.items())),
            "genes": list(kept.values()),
        }
    out.write_text(
        json.dumps(
            {
                "made_by": "tests/fixtures/annotation/integrity_kinds/make_integrity_kinds_fixture.py: runner._reconcile on the kept evidence tables of each sample, "
                "the integrity rows made again from its kept InterProScan run (no tool, no search)",
                "samples": samples,
            },
            indent=1,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{out}: " + ", ".join(f"{tag} {len(sample['genes'])} genes" for tag, sample in samples.items()))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "rows":
        print(integrity_rows(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()), "rows")
    elif len(sys.argv) >= 4 and sys.argv[1] == "records":
        records(Path(sys.argv[2]).resolve(), {item.split("=", 1)[0]: Path(item.split("=", 1)[1]).resolve() for item in sys.argv[3:]})
    else:
        sys.exit(__doc__)
