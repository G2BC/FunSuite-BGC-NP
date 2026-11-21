"""BGC Annotate: ingest the BGC Mining context the consolidated report records (T269; ``docs/bgc_annotate.md`` §3, §4.1, §5,
§7 and §13, "The context ingest").

The annotator ``context_ingest`` runs no tool and reads the consolidated report alone. These tests read a trimmed real
report of *A. fumigatus* Af293 chromosome 6 (``tests/fixtures/annotation/context_ingest/``, README there: CoreFinder
labels from both ways the report records them, BiG-SCAPE families, MIBiG and FunBGCs hits, f-BGM's core enzymes,
FunBGCeX's per-gene core calls (T327) and the starfish captains) inside a synthetic results tree, and check: one row per
fact with the ``method`` its source recorded,
CoreFinder's labels at E4, the miners' core calls of the miners no other annotator reads, the BiG-SCAPE families with
their other BGCs and edges, MIBiG and FunBGCs names only, the starfish rows captain-only (decision 36), a source the run
did not have said and not invented, a value without a method giving no row, a re-ingest that adds nothing, the BGC Mining
fix that carries CoreFinder's method onto the gene origins, and the workflow and web wiring.
"""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotators_for_bgc_mining, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.context_ingest import (
    ANNOTATOR,
    CORE_CALLS_READ_ELSEWHERE,
    LEVELS,
    ContextIngest,
    core_call_level,
    split_method,
)
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.mibig_label import LabelRule, annotate_hit
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.consolidation.parsers.corefinder import CoreFinderParser

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "context_ingest"
GENE_TYPES = {"corefinder_gene_role", "miner_core_call", "starship_captain"}
BGC_TYPES = {"corefinder_product_class", "gcf_membership", "mibig_hit", "funbgcs_similar_bgc", "captain_proximity"}


def _report() -> dict[str, Any]:
    return json.loads((FIXTURE / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.fasta"), "fasta")}


def _tree(root: Path, report: dict[str, Any] | None = None) -> Path:
    """A results tree with the fixture's report (or ``report``) and a GenBank of its genes' translations. The genes are
    moved to synthetic coordinates, in the report and the GenBank alike (``load_scope`` ties them by locus tag, scaffold
    and position): the ingest reads no gene coordinate."""
    report = copy.deepcopy(report if report is not None else _report())
    sample = root / report["sample_id"]
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    proteins = _proteins()
    where: dict[str, tuple[int, int]] = {}
    for number, tag in enumerate(sorted(proteins)):
        where[tag] = (100 * number + 1, 100 * number + 30)
    for bgc in report["bgcs"]:
        for gene in bgc["genes"]:
            if gene["locus_tag"] in where:
                gene["start"], gene["end"] = where[gene["locus_tag"]]
    features = [
        SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        for tag, (start, end) in where.items()
    ]
    scaffold = report["bgcs"][0]["scaffold"]
    record = SeqRecord(Seq("N" * (100 * len(where) + 50)), id=scaffold, name=scaffold.split(".")[0], description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)


def _table(sample: Path, bgc: bool = False) -> list[dict[str, Any]]:
    path = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=bgc)
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    for row in rows:
        row["qualifiers"] = json.loads(row["qualifiers"])
    return rows


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _run_of(report: BgcAnnotateReport):
    return next(run for run in report.tool_runs if run.annotator == ANNOTATOR)


@pytest.fixture
def fixture_run(tmp_path):
    sample = _tree(tmp_path)
    report = _run(sample)
    assert _run_of(report).status == "done", _run_of(report).reason
    return sample, report


# --------------------------------------------------------------------------- the fixture is what the README says


class TestTheFixture:
    def test_it_holds_every_source(self):
        report = _report()
        origins = [o for b in report["bgcs"] for g in b["genes"] for o in g["origins"]]
        assert any(o["tool_name"] == "CoreFinder" and "function" in o["metadata"] and o["method"] for o in origins)
        assert any(p["tool_name"] == "CoreFinder" for b in report["bgcs"] for p in b["tool_predictions"])
        assert any(g.get("annotations", {}).get("corefinder_function") for b in report["bgcs"] for g in b["genes"])
        assert report["metadata"]["bigscape"]["status"] == "completed"
        assert any(b["mibig_top_hit"] for b in report["bgcs"]) and any(b["funbgcs_similar_bgc"] for b in report["bgcs"])
        assert any(b["mobilome"]["nearest_captain"] for b in report["bgcs"]) and report["starfish_captains"]
        assert any(p["tool_name"] == "f-BGM" for b in report["bgcs"] for p in b["tool_predictions"])
        # FunBGCeX's per-gene core calls (T327): genes of the BGC, with their classes, a RiPP precursor among them
        genes = {g["locus_tag"] for b in report["bgcs"] for g in b["genes"]}
        funbgcex = [p for b in report["bgcs"] for p in b["tool_predictions"] if p["tool_name"] == "FunBGCeX"]
        assert funbgcex and all(set(p["metadata"]["core_labels"]) == set(p["metadata"]["core_genes"]) <= genes for p in funbgcex)
        assert any(["RiPP PP"] in p["metadata"]["core_labels"].values() for p in funbgcex)
        # every gene of the kept BGCs has its translation
        assert {g["locus_tag"] for b in report["bgcs"] for g in b["genes"]} == set(_proteins())


# --------------------------------------------------------------------------- the rows


class TestTheRows:
    def test_every_row_is_a_valid_evidence_row_of_the_vocabulary(self, fixture_run):
        sample, _report_ = fixture_run
        genes, bgcs = _table(sample), _table(sample, bgc=True)
        assert {row["feature_type"] for row in genes} <= GENE_TYPES
        assert {row["feature_type"] for row in bgcs} <= BGC_TYPES
        for row in genes + bgcs:
            assert row["annotator"] == ANNOTATOR
            assert row["evidence_class"] == next(
                e.evidence_class for e in vocabulary().feature_types[row["feature_type"]].emitters if e.annotator == ANNOTATOR
            )
            parts = split_method(row["method"])
            assert parts is not None and parts[1] == row["tool_version"] and parts[0] == row["tool"]

    def test_every_source_gives_rows_with_the_method_the_report_records(self, fixture_run):
        sample, _report_ = fixture_run
        report = _report()
        genes, bgcs = _table(sample), _table(sample, bgc=True)
        by_type: dict[str, list[dict[str, Any]]] = {}
        for row in genes + bgcs:
            by_type.setdefault(row["feature_type"], []).append(row)
        assert set(by_type) >= {"corefinder_gene_role", "miner_core_call", "corefinder_product_class", "gcf_membership",
                                "mibig_hit", "funbgcs_similar_bgc", "captain_proximity"}
        for bgc in report["bgcs"]:
            hit = bgc["mibig_top_hit"]
            rows = [r for r in by_type["mibig_hit"] if r["bgc_id"] == bgc["consolidated_id"]]
            if hit:
                # the BGC's top hit is one row (top_hit), and since T479 each accession a tool prediction ranked first is another
                top = [r for r in rows if r["qualifiers"]["top_hit"]]
                assert [r["method"] for r in top] == [hit["method"]] and top[0]["feature_id"] == f"MIBiG:{hit['accession']}"
                assert top[0]["db_name"] == "MIBiG" and top[0]["db_version"] == hit["data_version"]
                ranked = {p["metadata"]["mibig_hits"][0]["accession"] for p in bgc["tool_predictions"] if p["metadata"].get("mibig_hits")}
                assert {r["feature_id"] for r in rows} == {f"MIBiG:{a}" for a in ranked | {hit["accession"]}}
            else:
                assert rows == []
            entry = bgc["funbgcs_similar_bgc"]
            rows = [r for r in by_type["funbgcs_similar_bgc"] if r["bgc_id"] == bgc["consolidated_id"]]
            assert [r["method"] for r in rows] == ([entry["method"]] if entry else [])
            captain = bgc["mobilome"]["nearest_captain"]
            rows = [r for r in by_type["captain_proximity"] if r["bgc_id"] == bgc["consolidated_id"]]
            assert [r["method"] for r in rows] == ([captain["method"]] if captain else [])
        assert {r["method"] for r in by_type["gcf_membership"]} == {report["metadata"]["bigscape"]["method"]}
        corefinder = {o["method"] for b in report["bgcs"] for g in b["genes"] for o in g["origins"] if o["tool_name"] == "CoreFinder"}
        corefinder |= {p["method"] for b in report["bgcs"] for p in b["tool_predictions"] if p["tool_name"] == "CoreFinder"}
        assert {r["method"] for r in by_type["corefinder_gene_role"]} <= corefinder
        assert {r["method"] for r in by_type["corefinder_product_class"]} <= corefinder

    def test_the_level_hints_follow_spec_section_5(self, fixture_run):
        sample, _report_ = fixture_run
        for row in _table(sample) + _table(sample, bgc=True):
            kind = row["feature_type"]
            if kind == "miner_core_call":
                tool, label = row["feature_id"].split(":", 1)
                assert row["level_hint"] == core_call_level(tool, label), row
            else:
                assert row["level_hint"] == LEVELS[kind], row
        assert LEVELS["corefinder_gene_role"] == "E4" and LEVELS["captain_proximity"] == "E5"

    def test_a_hit_of_consolidations_mibig_search_keeps_its_method_and_names_its_records(self, tmp_path):
        report = _report()
        # In these tests only: the top hit of a BGC as consolidation's MIBiG search writes it (every top hit of the
        # fixture is antiSMASH's own KnownClusterBlast), ranked first for one of its tool predictions.
        bgc = next(b for b in report["bgcs"] if b["mibig_top_hit"])
        hit = {**bgc["mibig_top_hit"], "method": "upstream:antismash-kcb-algorithm@8.0.4"}
        bgc["mibig_top_hit"] = hit
        prediction = next(p for p in bgc["tool_predictions"] if p["tool_name"] == "FunBGCeX")
        prediction["metadata"]["mibig_hits"] = [hit]
        # the search ranked the hit first for this prediction, and for every other one of the BGC whose first hit it is
        # (since T327 the search scores FunBGCeX's core genes, so the gliotoxin locus's BGC8 ranks it first too)
        ranked_first = sorted(
            p["original_id"]
            for p in bgc["tool_predictions"]
            if (p["metadata"].get("mibig_hits") or [{}])[0].get("accession") == hit["accession"]
        )
        assert prediction["original_id"] in ranked_first
        sample = _tree(tmp_path, report)
        result = _run(sample)
        (row,) = [
            r for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_hit" and r["bgc_id"] == bgc["consolidated_id"] and r["feature_id"] == f"MIBiG:{hit['accession']}"
        ]
        assert (row["method"], row["tool"], row["tool_version"]) == (hit["method"], "antismash-kcb-algorithm", "8.0.4")
        assert row["qualifiers"]["source"].startswith("consolidation's MIBiG search")
        assert row["qualifiers"]["tool_predictions_ranked_first"] == ranked_first
        assert any(source.startswith("consolidation's") for source in _summary(result)["sources"]["mibig"]["by_source"])

    def test_no_row_names_a_structure(self, fixture_run):
        sample, _report_ = fixture_run
        text = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=True)).read_text(encoding="utf-8").lower()
        assert "smiles" not in text  # MIBiG and FunBGCs hits are names only (D4)


# --------------------------------------------------------------------------- MIBiG hits: eligibility and known_cluster (T479)

#: Gene counts of the references of the fixture's rank-1 hits (MIBiG 4.0's KnownClusterBlast set: ``len(tags)``; a hit ranked
#: after the first is given 8 here).
REFERENCE_SIZES = {"BGC0002162.3": 2, "BGC0002272.2": 6, "BGC0001609.4": 8, "BGC0000355.5": 5}


#: The fixture's BGCs hold 27 and 37 genes (the fixture records no core extent, so the floor is read over all of them, the
#: ``envelope`` basis: BGC Annotate copies whatever the consolidation recorded); a floor of 0.10 lets the 5-of-5 fumiquinazoline hit
#: name its BGC (5 of 27 = 0.19).
TEST_RULE = LabelRule(3, True, 0.10, 0.50, "envelope")


def _as_judged_by_the_consolidation(report: dict[str, Any], rule: LabelRule = TEST_RULE) -> dict[str, Any]:
    """The fixture's report as BGC Mining writes it since T479: each rank-1 hit and each top hit judged for its BGC."""
    report = copy.deepcopy(report)
    report["metadata"]["mibig_blast"] = {
        "status": "completed",
        "method": "upstream:antismash-kcb-algorithm@8.0.4",
        "summary": "MIBiG search: 3 candidate BGC(s) ranked by antiSMASH KnownClusterBlast scoring",
        "outcome": "ranked",
        "bgcs_ranked": 3,
    }
    for bgc in report["bgcs"]:
        genes = {g["locus_tag"] for g in bgc["genes"]}
        core = {g["locus_tag"] for g in bgc["genes"] if g["is_core"]}

        def judge(hit: dict[str, Any], genes: set[str] = genes, core: set[str] = core) -> dict[str, Any]:
            return annotate_hit({**hit, "ref_genes_total": REFERENCE_SIZES.get(hit["accession"], 8)}, bgc_genes=genes, core_genes=core, rule=rule)

        for prediction in bgc["tool_predictions"]:
            prediction["metadata"]["mibig_hits"] = [judge(h) for h in prediction["metadata"].get("mibig_hits") or []]
        if bgc["mibig_top_hit"]:
            bgc["mibig_top_hit"] = judge(bgc["mibig_top_hit"])
    return report


class TestMibigLabel:
    def _mibig(self, tmp_path, report):
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert _run_of(result).status == "done"
        rows = [r for r in _table(sample, bgc=True) if r["feature_type"] == "mibig_hit"]
        return rows, _summary(result)["sources"]["mibig"]

    def test_a_report_written_before_t479_records_no_eligibility_and_none_is_inferred(self, tmp_path):
        rows, summary = self._mibig(tmp_path, _report())
        assert rows and not any("label_eligible" in r["qualifiers"] for r in rows)
        known = summary["known_cluster"]
        assert set(known) == {"not_recorded", "not_assessed"}  # the report records no MIBiG search either (before T431)
        assert known["not_recorded"]["bgcs"] == ["BGC_007_NC_007199.1", "BGC_008_NC_007199.1"]
        assert summary["top_hit_label_eligible"] == {"not_recorded": 2} and summary["mibig_search"] == "not_recorded"

    def test_each_tool_predictions_first_hit_is_a_row_and_the_top_hit_is_marked(self, tmp_path):
        rows, summary = self._mibig(tmp_path, _as_judged_by_the_consolidation(_report()))
        gliotoxin = {r["feature_id"]: r["qualifiers"] for r in rows if r["bgc_id"] == "BGC_007_NC_007199.1"}
        assert set(gliotoxin) == {"MIBiG:BGC0002162.3", "MIBiG:BGC0002272.2", "MIBiG:BGC0001609.4"}
        assert [a for a, q in gliotoxin.items() if q["top_hit"]] == ["MIBiG:BGC0002162.3"]
        assert gliotoxin["MIBiG:BGC0002272.2"]["tool_predictions_ranked_first"] == ["BGC7"]
        assert summary["mibig_hit_rows"] == len(rows) == 4 and summary["bgcs_with_a_hit"] == 2
        # the metrics and the verdict are the consolidation's, copied unchanged beside antiSMASH's score
        sesterfisherol = gliotoxin["MIBiG:BGC0002162.3"]
        assert sesterfisherol["similarity"] == 100 and sesterfisherol["ref_genes_total"] == 2
        assert sesterfisherol["label_eligible"] is False and sesterfisherol["label_reason"] == "weak_small_reference"

    def test_known_cluster_is_curated_weak_or_no_reference_match_and_never_novel(self, tmp_path):
        rows, summary = self._mibig(tmp_path, _as_judged_by_the_consolidation(_report()))
        known = summary["known_cluster"]
        assert known["weak_similarity"]["bgcs"] == ["BGC_007_NC_007199.1"]  # the gliotoxin BGC's best hit is a 2-gene reference
        assert known["curated_match"]["bgcs"] == ["BGC_008_NC_007199.1"]  # fumiquinazoline: 5 of 5 genes, 5 of 27 of the BGC's
        assert known["no_reference_match"]["bgcs"] == ["BGC_002_NC_007199.1"]
        assert summary["top_hit_label_eligible"] == {"false": 1, "true": 1}
        for status, entry in known.items():
            assert "novel" not in entry["wording"].lower().replace("not evidence of novelty", ""), status
        assert "Absence of a match is not evidence of novelty" in known["no_reference_match"]["wording"]
        assert "MIBiG 4.0" in known["no_reference_match"]["wording"]

    def test_a_bgc_without_a_hit_is_not_told_no_match_when_the_search_was_skipped(self, tmp_path):
        report = _as_judged_by_the_consolidation(_report())
        report["metadata"]["mibig_blast"] = {"status": "skipped", "reason": "the MIBiG search was skipped on request (--skip-mibig-blast)"}
        _rows, summary = self._mibig(tmp_path, report)
        known = summary["known_cluster"]
        assert "no_reference_match" not in known and known["not_assessed"]["bgcs"] == ["BGC_002_NC_007199.1"]
        assert "--skip-mibig-blast" in known["not_assessed"]["why"] and summary["mibig_search"] == "skipped"

    def test_a_bgc_with_a_funbgcs_entry_and_no_mibig_hit_is_not_told_there_is_no_match_in_funbgcs(self, tmp_path):
        report = _as_judged_by_the_consolidation(_report())
        bgc = next(b for b in report["bgcs"] if b["consolidated_id"] == "BGC_008_NC_007199.1")
        bgc["mibig_top_hit"] = None
        for prediction in bgc["tool_predictions"]:
            prediction["metadata"].pop("mibig_hits", None)
        _rows, summary = self._mibig(tmp_path, report)
        known = summary["known_cluster"]
        assert known["funbgcs_entry_only"]["bgcs"] == ["BGC_008_NC_007199.1"]
        assert known["no_reference_match"]["bgcs"] == ["BGC_002_NC_007199.1"]

    def test_a_first_hit_that_pairs_no_gene_of_the_bgc_gives_no_row(self, tmp_path):
        """The other part of a split BGC: the prediction spans both, its hit pairs the genes of the first only."""
        report = _as_judged_by_the_consolidation(_report())
        bgc = next(b for b in report["bgcs"] if b["consolidated_id"] == "BGC_007_NC_007199.1")
        foreign = {**bgc["mibig_top_hit"], "accession": "BGC0001609.4"}
        foreign["query_genes_hit"], foreign["pairs_outside_bgc"] = 0, 3
        for prediction in bgc["tool_predictions"]:
            if prediction["tool_name"] == "f-BGM":
                prediction["metadata"]["mibig_hits"] = [foreign]
        rows, _summary_ = self._mibig(tmp_path, report)
        assert "MIBiG:BGC0001609.4" not in {r["feature_id"] for r in rows if r["bgc_id"] == "BGC_007_NC_007199.1"}


class TestCoreFinder:
    def test_each_label_is_an_ml_row_on_the_gene_both_ways_merge(self, fixture_run):
        sample, _report_ = fixture_run
        report = _report()
        rows = [r for r in _table(sample) if r["feature_type"] == "corefinder_gene_role"]
        assert rows and all(r["evidence_class"] == "ml_prediction" and r["level_hint"] == "E4" for r in rows)
        labels = {(r["locus_tag"], r["feature_id"]) for r in rows}
        for bgc in report["bgcs"]:
            for gene in bgc["genes"]:
                for origin in gene["origins"]:
                    if origin["tool_name"] == "CoreFinder" and "function" in origin["metadata"]:
                        assert (gene["locus_tag"], origin["metadata"]["function"]) in labels
                label = (gene.get("annotations") or {}).get("corefinder_function")
                if label:
                    assert (gene["locus_tag"], label) in labels
        vias = {s["via"] for r in rows for s in r["qualifiers"]["sources"]}
        assert vias == {"corefinder_annotation", "consolidation --run-corefinder"}
        # a gene both runs labelled alike is one row naming both
        assert any(len({s["via"] for s in r["qualifiers"]["sources"]}) == 2 for r in rows)

    def test_the_product_class_is_a_bgc_row(self, fixture_run):
        sample, _report_ = fixture_run
        rows = [r for r in _table(sample, bgc=True) if r["feature_type"] == "corefinder_product_class"]
        assert rows and all(r["level_hint"] == "E4" and r["evidence_class"] == "ml_prediction" for r in rows)
        assert all(r["qualifiers"]["sources"] for r in rows)

    def test_a_label_without_a_method_gives_no_row_and_a_warning(self, tmp_path):
        report = _report()
        stripped = None
        for bgc in report["bgcs"]:
            for gene in bgc["genes"]:
                for origin in gene["origins"]:
                    if origin["tool_name"] == "CoreFinder" and "function" in origin["metadata"] and stripped is None:
                        origin["method"] = None
                        gene["annotations"] = {}
                        stripped = gene["locus_tag"]
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert _run_of(result).status == "done"
        assert stripped not in {r["locus_tag"] for r in _table(sample) if r["feature_type"] == "corefinder_gene_role"}
        assert stripped in _summary(result)["sources"]["not_written_without_a_method"]["corefinder_gene_role"]
        assert any("without a method" in w.message for w in result.bgc_annotate_warnings)

    def test_an_evidence_only_answer_is_read_like_a_prediction_and_says_so(self, tmp_path):
        """T611: for a BGC no detector called, consolidation keeps CoreFinder's answer as ``metadata.corefinder_evidence`` and no tool
        prediction. The labels of its genes and its product class give the same rows as the prediction did, their source marked
        ``evidence_only``; the BGCs it did not touch are read exactly as before."""
        target = "BGC_007_NC_007199.1"
        kept_report = _report()
        bgc = next(b for b in kept_report["bgcs"] if b["consolidated_id"] == target)
        (prediction,) = [p for p in bgc["tool_predictions"] if p["tool_name"] == "CoreFinder"]
        bgc["tool_predictions"] = [p for p in bgc["tool_predictions"] if p["tool_name"] != "CoreFinder"]
        bgc["metadata"]["corefinder_evidence"] = {
            "tool_name": "CoreFinder", "role": "evidence_only", "bgc_id": target, "original_id": prediction["original_id"],
            "raw_class": prediction["raw_class"], "mapped_class": "NRPS", "start": prediction["start"], "end": prediction["end"],
            "core_genes": prediction["metadata"]["core_genes"], "tailoring_genes": prediction["metadata"]["tailoring_genes"],
            "method": prediction["method"], "rule": "funsuite-heuristic:corefinder-evidence-only", "rule_version": "1", "reason": "no detector called it",
        }
        before, after = tmp_path / "before", tmp_path / "after"
        base_sample, kept_sample = _tree(before), _tree(after, kept_report)
        assert _run_of(_run(base_sample)).status == "done" and _run_of(_run(kept_sample)).status == "done"

        tags_of = {b["consolidated_id"]: {g["locus_tag"] for g in b["genes"]} for b in _report()["bgcs"]}

        def rows(sample: Path, bgc_level: bool, feature_type: str, bgc_id: str):
            if bgc_level:
                return [r for r in _table(sample, bgc=True) if r["feature_type"] == feature_type and r["bgc_id"] == bgc_id]
            return [r for r in _table(sample) if r["feature_type"] == feature_type and r["locus_tag"] in tags_of[bgc_id]]

        def without_flag(row: dict[str, Any]) -> dict[str, Any]:
            row = copy.deepcopy(row)
            for source in row["qualifiers"]["sources"]:
                source.pop("evidence_only", None)
            row.pop("evidence_id", None)
            return row

        genes_before, genes_after = rows(base_sample, False, "corefinder_gene_role", target), rows(kept_sample, False, "corefinder_gene_role", target)
        assert genes_before and len(genes_before) == len(genes_after)
        assert [without_flag(r) for r in genes_before] == [without_flag(r) for r in genes_after]
        (product,) = rows(kept_sample, True, "corefinder_product_class", target)
        assert product["feature_id"] == "NRP" and product["method"] == prediction["method"] and product["level_hint"] == "E4"
        assert all(s.get("evidence_only") is True for r in [product, *genes_after] for s in r["qualifiers"]["sources"] if s["via"] == "consolidation --run-corefinder")
        assert without_flag(product) == without_flag(rows(base_sample, True, "corefinder_product_class", target)[0])
        for other in ("BGC_002_NC_007199.1", "BGC_008_NC_007199.1"):  # the untouched BGCs are read exactly as before, flag and all
            assert rows(base_sample, False, "corefinder_gene_role", other) == rows(kept_sample, False, "corefinder_gene_role", other)
            assert rows(base_sample, True, "corefinder_product_class", other) == rows(kept_sample, True, "corefinder_product_class", other)
        assert not any(s.get("evidence_only") for r in rows(base_sample, True, "corefinder_product_class", target) for s in r["qualifiers"]["sources"])


class TestCoreCalls:
    def test_f_bgm_core_enzymes_are_e4_core_calls_with_its_method(self, fixture_run):
        sample, _report_ = fixture_run
        report = _report()
        rows = [r for r in _table(sample) if r["feature_type"] == "miner_core_call" and r["feature_id"].startswith("f-BGM:")]
        expected = {
            (gene, f"f-BGM:{label}", p["method"])
            for b in report["bgcs"]
            for p in b["tool_predictions"]
            if p["tool_name"] == "f-BGM"
            for gene, labels in p["metadata"]["putative_core_enzyme"].items()
            for label in labels
        }
        assert {(r["locus_tag"], r["feature_id"], r["method"]) for r in rows} == expected
        assert all(r["level_hint"] == "E4" for r in rows)

    def test_the_other_miners_core_genes_are_said_not_written(self, fixture_run):
        _sample, report = fixture_run
        calls = _summary(report)["sources"]["core_calls"]
        assert set(calls["read_by_another_annotator_or_not_a_call"]) <= set(CORE_CALLS_READ_ELSEWHERE)
        assert "antiSMASH_8" in calls["read_by_another_annotator_or_not_a_call"]
        # FunBGCeX's core genes are genes since T327: this annotator's rows, not a class label to explain away
        assert "FunBGCeX" not in calls["read_by_another_annotator_or_not_a_call"]
        assert "FunBGCeX" not in CORE_CALLS_READ_ELSEWHERE

    def test_funbgcex_core_calls_are_rows_e3_and_a_ripp_precursor_e4(self, fixture_run):
        """T327: one row per gene and class of a FunBGCeX prediction's ``core_genes`` / ``core_labels``, with FunBGCeX's
        method; E3 (its core-enzyme profiles and domain rules), E4 for ``RiPP PP`` (a signal-peptide model and a repeat
        search, ``BGfinder.RiPPppFinder`` of funbgcex 1.0.1)."""
        sample, report = fixture_run
        fixture = _report()
        expected = {
            (gene, f"FunBGCeX:{label}", p["method"], "E4" if label == "RiPP PP" else "E3")
            for b in fixture["bgcs"]
            for p in b["tool_predictions"]
            if p["tool_name"] == "FunBGCeX"
            for gene in p["metadata"]["core_genes"]
            for label in p["metadata"]["core_labels"][gene]
        }
        rows = [r for r in _table(sample) if r["feature_type"] == "miner_core_call" and r["feature_id"].startswith("FunBGCeX:")]
        assert {(r["locus_tag"], r["feature_id"], r["method"], r["level_hint"]) for r in rows} == expected
        assert any(level == "E4" for *_rest, level in expected) and any(level == "E3" for *_rest, level in expected)
        assert all(r["evidence_class"] == "imported_tool_output" for r in rows)
        sources = [s for r in rows for s in r["qualifiers"]["sources"]]
        assert all(s["tool_prediction"].startswith("BGC") and s["raw_class"] and s["labels"] for s in sources)
        calls = _summary(report)["sources"]["core_calls"]
        assert set(calls["ingested"]["FunBGCeX"]) == {gene for gene, *_rest in expected}
        assert "funbgcex_core_calls_not_recorded" not in calls

    def test_a_report_written_before_t327_gives_no_funbgcex_row_and_says_why(self, tmp_path):
        """Before T327 FunBGCeX's ``core_genes`` held its class label and the prediction had no ``core_labels``: no row
        is made from the label, and the summary and a warning name the predictions and the way to their core calls."""
        report = _report()
        stale = []
        for bgc in report["bgcs"]:
            for p in bgc["tool_predictions"]:
                if p["tool_name"] == "FunBGCeX":
                    p["metadata"]["core_genes"] = [p["raw_class"]]
                    del p["metadata"]["core_labels"]
                    stale.append(f"{p['original_id']} ({bgc['consolidated_id']})")
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert not [r for r in _table(sample) if r["feature_id"].startswith("FunBGCeX:")]
        calls = _summary(result)["sources"]["core_calls"]
        assert "FunBGCeX" not in calls["ingested"] and calls["funbgcex_core_calls_not_recorded"] == sorted(stale)
        assert any("before FunBGCeX's per-gene calls were read" in w.message and "T327" not in w.message and "re-run the consolidation" in w.message for w in result.bgc_annotate_warnings)

    def test_a_funbgcex_call_without_a_method_gives_no_row(self, tmp_path):
        report = _report()
        prediction = next(p for b in report["bgcs"] for p in b["tool_predictions"] if p["tool_name"] == "FunBGCeX")
        prediction["method"] = None
        sample = _tree(tmp_path, report)
        result = _run(sample)
        only_here = set(prediction["metadata"]["core_genes"]) - _other_funbgcex_core_genes(report, prediction)
        assert only_here, "the fixture's first FunBGCeX prediction calls a gene no other one calls"
        assert not only_here & {r["locus_tag"] for r in _table(sample) if r["feature_id"].startswith("FunBGCeX:")}
        skipped = _summary(result)["sources"]["not_written_without_a_method"]["miner_core_call:FunBGCeX"]
        assert set(prediction["metadata"]["core_genes"]) <= set(skipped)
        assert any("miner_core_call:FunBGCeX" in w.message and "without a method" in w.message for w in result.bgc_annotate_warnings)

    def test_icsbgc_anchors_are_e3_with_the_anchor_scans_method(self, tmp_path):
        report = _report()
        bgc = report["bgcs"][0]
        anchor, co_anchor = bgc["genes"][0]["locus_tag"], bgc["genes"][1]["locus_tag"]
        bgc["tool_predictions"].append(
            {
                "tool_name": "icsbgc", "original_id": "ics_1", "raw_class": "Isocyanide", "start": 1, "end": 2,
                "method": "upstream:cassis@abc1234", "metadata": {
                    "core_genes": [anchor, co_anchor], "co_anchor_locus_tags": [co_anchor],
                    "anchor_method": "upstream:pyhmmer-PF05141@0.11.1", "anchor_evalue": 1e-50,
                },
            }
        )
        sample = _tree(tmp_path, report)
        _run(sample)
        rows = [r for r in _table(sample) if r["feature_id"] == "icsbgc:Isocyanide"]
        assert {r["locus_tag"] for r in rows} == {anchor, co_anchor}
        assert {r["method"] for r in rows} == {"upstream:pyhmmer-PF05141@0.11.1"} and {r["level_hint"] for r in rows} == {"E3"}
        by_tag = {r["locus_tag"]: r["qualifiers"]["sources"][0] for r in rows}
        assert by_tag[anchor]["anchor"] is True and by_tag[co_anchor]["anchor"] is False

    def test_an_unknown_miners_core_genes_are_a_warning_never_a_guess(self, tmp_path):
        report = _report()
        tag = report["bgcs"][0]["genes"][0]["locus_tag"]
        report["bgcs"][0]["tool_predictions"].append(
            {"tool_name": "NewMiner", "original_id": "n1", "raw_class": "NRPS", "start": 1, "end": 2,
             "method": "upstream:newminer@1", "metadata": {"core_genes": [tag]}}
        )
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert not [r for r in _table(sample) if r["feature_id"].startswith("NewMiner")]
        assert _summary(result)["sources"]["core_calls"]["not_read"] == {"NewMiner": [tag]}
        assert any("NewMiner" in w.message for w in result.bgc_annotate_warnings)


def _other_funbgcex_core_genes(report: dict[str, Any], prediction: dict[str, Any]) -> set[str]:
    """The core genes of the report's other FunBGCeX predictions (a gene two predictions call keeps the other's row)."""
    return {
        gene
        for b in report["bgcs"]
        for p in b["tool_predictions"]
        if p["tool_name"] == "FunBGCeX" and p is not prediction
        for gene in p["metadata"]["core_genes"]
    }


class TestBigscape:
    def test_each_family_of_a_bgcs_records_is_a_row(self, fixture_run):
        sample, _report_ = fixture_run
        report = _report()
        rows = [r for r in _table(sample, bgc=True) if r["feature_type"] == "gcf_membership"]
        expected = {
            (b["consolidated_id"], p["metadata"]["gcf_id"])
            for b in report["bgcs"]
            for p in b["tool_predictions"]
            if p["metadata"].get("gcf_id")
        }
        assert {(r["bgc_id"], r["feature_id"]) for r in rows} == expected and rows
        for row in rows:
            q = row["qualifiers"]
            assert q["cutoff"] == report["metadata"]["bigscape"]["cutoff"] and q["records"]
            assert row["bgc_id"] not in q["family_bgcs"]
            stems = {rec["record"] for rec in q["records"]}
            assert all(e["source"] in stems or e["target"] in stems for e in q["edges_below_cutoff"])

    def test_a_run_of_one_genome_gives_no_gcf_membership_row_and_says_why(self, tmp_path):
        """T451: BiG-SCAPE's families of one genome are not gene cluster families (the consolidation wrote no gcf_id)."""
        report = _report()
        report["metadata"]["bigscape"].update({"genomes": 1, "gcf_reported": False, "gcf_reason": "One genome: no gcf_id is reported."})
        for bgc in report["bgcs"]:
            bgc["gcf_id"] = None
            for prediction in bgc["tool_predictions"]:
                prediction["metadata"].pop("gcf_id", None)
                prediction["metadata"].pop("bigscape_family", None)
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert not [r for r in _table(sample, bgc=True) if r["feature_type"] == "gcf_membership"]
        bigscape = _summary(result)["sources"]["bigscape"]
        assert bigscape["status"] == "completed" and bigscape["why"] == "One genome: no gcf_id is reported."

    def test_no_bigscape_run_is_said(self, tmp_path):
        report = _report()
        del report["metadata"]["bigscape"]
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert not [r for r in _table(sample, bgc=True) if r["feature_type"] == "gcf_membership"]
        assert _summary(result)["sources"]["bigscape"]["status"] == "not_run"

    def test_a_skipped_run_says_why(self, tmp_path):
        report = _report()
        report["metadata"]["bigscape"] = {"status": "skipped", "reason": "no candidate BGCs to cluster"}
        sample = _tree(tmp_path, report)
        bigscape = _summary(_run(sample))["sources"]["bigscape"]
        assert bigscape == {"status": "skipped", "why": "no candidate BGCs to cluster"}


class TestStarfish:
    def test_proximity_is_read_never_recomputed_and_never_a_role(self, fixture_run):
        sample, _report_ = fixture_run
        report = _report()
        rows = {r["bgc_id"]: r for r in _table(sample, bgc=True) if r["feature_type"] == "captain_proximity"}
        for bgc in report["bgcs"]:
            captain = bgc["mobilome"]["nearest_captain"]
            if captain is None:
                assert bgc["consolidated_id"] not in rows
                continue
            q = rows[bgc["consolidated_id"]]["qualifiers"]
            for key in ("distance_bp", "bgc_side", "captain_strand", "first_gene_id", "strand_relation"):
                assert q[key] == captain[key]
            assert q["boundary_method"] == "not_computed" and q["policy"].startswith("P5")
            assert rows[bgc["consolidated_id"]]["level_hint"] == "E5"

    def test_only_a_captain_that_is_a_gene_of_a_bgc_gets_a_row_and_nothing_of_an_element(self, tmp_path):
        report = _report()
        tag = report["bgcs"][0]["genes"][0]["locus_tag"]
        captain = copy.deepcopy(next(c for c in report["starfish_captains"] if c["gene_origin"] == "existing"))
        captain["gene_id"] = tag  # in these tests only: a captain that is a gene of a BGC
        captain["contig"] = report["bgcs"][0]["scaffold"]
        report["starfish_captains"].append(captain)
        sample = _tree(tmp_path, report)
        result = _run(sample)
        rows = [r for r in _table(sample) if r["feature_type"] == "starship_captain"]
        assert [r["locus_tag"] for r in rows] == [tag]
        row = rows[0]
        assert row["feature_id"] == f"captain:{captain['captain_family']}" and row["level_hint"] == "E3"
        assert row["method"] == captain["method"] and row["db_name"] == "YRsuperfams.p1-512.hmm"
        # decision 36: the captain gene and its family, and nothing of an element, its cargo or the sketch neighbourhood
        assert set(row["qualifiers"]) == {
            "captain_gene", "contig", "start", "end", "strand", "coord_source", "gene_origin", "captain_family", "scope",
            "boundary_method", "policy", "locus_tags", "db_version_source", "captain_source",
        }
        assert row["qualifiers"]["boundary_method"] == "not_computed" and row["qualifiers"]["policy"].startswith("P5")
        summary = _summary(result)["sources"]["starfish"]
        assert summary["captains_on_scope_genes"] == [tag]
        assert set(summary["captains_predicted_by_metaeuk"]) == {
            c["gene_id"] for c in report["starfish_captains"] if c["gene_origin"] == "predicted"
        }

    def test_a_captain_of_step_0s_starfish_run_is_step_0s_own_gene_model(self, tmp_path):
        """T569: BGC Mining skipped starfish because Gene Prediction ran it (`metadata.starfish_from_step`). The `existing` captain is then the Gene Prediction gene itself: its
        coordinates are the gene's own and no metaeuk model was renamed. A report without that record keeps the older words."""
        words = {}
        for from_step in (False, True):
            report = _report()
            tag = report["bgcs"][0]["genes"][0]["locus_tag"]
            captain = copy.deepcopy(next(c for c in report["starfish_captains"] if c["gene_origin"] == "existing"))
            captain["gene_id"], captain["contig"] = tag, report["bgcs"][0]["scaffold"]
            report["starfish_captains"].append(captain)
            if from_step:
                report["metadata"]["starfish_from_step"] = "gene_prediction"
            sample = _tree(tmp_path / str(from_step), report)
            _run(sample)
            (row,) = [r for r in _table(sample) if r["feature_type"] == "starship_captain"]
            words[from_step] = row["qualifiers"]["coord_source"]
        assert words[True] == "Gene Prediction gene model"
        assert words[False].startswith("starfish (metaeuk's gene model, renamed to the input gene it overlaps)")

    @pytest.mark.parametrize("coverage,rows_expected", [(0.82, 1), (0.30, 0), (None, 0)])
    def test_a_step_0_pfam_captain_candidate_gives_a_row_only_at_the_coverage_floor(self, tmp_path, coverage, rows_expected):
        """T621 (decision 70, D-O5): a Pfam captain-family call is a starship_captain row (captain_source pfam, E3) when its domain coverage reaches the floor."""
        report = _report()
        gene = report["bgcs"][0]["genes"][0]
        report["starship_captain_candidates"] = [{
            "locus_tag": gene["locus_tag"], "start": gene["start"], "end": gene["end"], "strand": 1, "source": "family_domain",
            "label": "captain-family domain (Pfam DUF3435), not a captain call", "profile": "DUF3435", "domain_coverage": coverage,
            "split_across_frames": True, "pfam_release": "38.2", "method": "upstream:pyhmmer@0.11.0",
            "pfam_hits": [{"accession": "PF11917.14", "name": "DUF3435", "frame": "+1", "start": 1, "end": 30, "bit_score": 31.0, "i_evalue": "1e-5", "c_evalue": "1e-5"}],
        }]
        sample = _tree(tmp_path, report)
        _run(sample)
        rows = [r for r in _table(sample) if r["feature_type"] == "starship_captain" and r["qualifiers"].get("captain_source") == "pfam"]
        assert len(rows) == rows_expected
        if rows:
            assert rows[0]["level_hint"] == "E3" and rows[0]["qualifiers"]["domain_coverage_floor"] == 0.5


class TestAbsentSources:
    def test_a_sample_without_these_tools_ingests_what_exists_and_says_what_was_absent(self, tmp_path):
        report = _report()
        report["starfish_captains"] = []
        report["tools_detected"] = [t for t in report["tools_detected"] if t not in ("CoreFinder", "starfish", "FunBGCeX")]
        report["metadata"].pop("bigscape", None)
        report["metadata"].pop("corefinder", None)
        report["metadata"]["tool_runs"] = {k: v for k, v in report["metadata"]["tool_runs"].items() if k not in ("starfish", "FunBGCeX")}
        for bgc in report["bgcs"]:
            bgc["mobilome"] = {"nearest_captain": None}
            bgc["funbgcs_similar_bgc"] = None
            bgc["tool_predictions"] = [p for p in bgc["tool_predictions"] if p["tool_name"] not in ("CoreFinder", "FunBGCeX")]
            for gene in bgc["genes"]:
                gene["origins"] = [o for o in gene["origins"] if o["tool_name"] != "CoreFinder"]
                gene["annotations"] = {}
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert _run_of(result).status == "done"
        sources = _summary(result)["sources"]
        for name in ("corefinder", "bigscape", "funbgcs", "starfish"):
            assert sources[name]["status"] == "not_run" and sources[name]["why"], name
        kinds = {r["feature_type"] for r in _table(sample) + _table(sample, bgc=True)}
        assert kinds == {"miner_core_call", "mibig_hit"}

    def test_an_empty_scope_writes_valid_empty_tables(self, tmp_path):
        report = _report()
        report["bgcs"] = report["bgcs"][:1]
        report["bgcs"][0]["genes"] = []
        sample = _tree(tmp_path, report)
        assert _run_of(_run(sample)).status == "done"

    def test_a_failed_corefinder_run_is_a_warning(self, tmp_path):
        report = _report()
        report["metadata"]["corefinder"] = {"status": "failed", "output_dir": "x", "error": "the driver crashed"}
        sample = _tree(tmp_path, report)
        result = _run(sample)
        assert any("failed CoreFinder run: the driver crashed" in w.message for w in result.bgc_annotate_warnings)


class TestTheRun:
    def test_the_tool_run_names_the_report_and_this_funsuite(self, fixture_run):
        _sample, report = fixture_run
        run = _run_of(report)
        assert run.tool == "funsuite" and run.version_source == "live" and run.command == []
        assert run.inputs == ["consolidated/fungi_bgc_consolidated.json"]
        names = {database.name for database in run.databases}
        assert "MIBiG" in names and "FunBGCs" in names

    def test_a_re_ingest_reads_the_cache_and_writes_the_same_bytes(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample)
        tables = [sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=b) for b in (False, True)]
        first = [t.read_bytes() for t in tables]
        again = _run(sample)
        assert [t.read_bytes() for t in tables] == first
        assert again.metadata["cache"][ANNOTATOR]["chunks_run"] == 0

    def test_a_changed_report_is_ingested_again(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        next(b for b in report["bgcs"] if b["funbgcs_similar_bgc"])["funbgcs_similar_bgc"] = None
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report))
        assert _run(sample).metadata["cache"][ANNOTATOR]["cache_key"] != first


# --------------------------------------------------------------------------- BGC Mining carries CoreFinder's method


class TestCoreFinderMethodInTheReport:
    def test_the_json_summary_method_reaches_the_gene_origins(self, tmp_path):
        method = "upstream:bgc-finder@873bd128d8defe0efbdf5eabd07101fe1f76f6f4"
        cf_dir = tmp_path / "corefinder"
        cf_dir.mkdir()
        (cf_dir / "s1_corefinder_summary.json").write_text(json.dumps({
            "method": method,
            "regions": {"s1.region001": {"product": "NRPS", "core_genes": ["G1"], "tailoring_genes": [],
                                         "genes": [{"locus_tag": "G1", "gene_function": "biosynthetic", "is_core": True,
                                                    "is_tailoring": False}]}},
        }))
        (record,) = CoreFinderParser().parse(cf_dir, "s1", {"s1"})
        assert record.method == method
        sequence = SeqRecord(Seq("a" * 2000), id="s1", name="s1")
        sequence.annotations["molecule_type"] = "DNA"
        sequence.features = [SeqFeature(FeatureLocation(99, 400, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"]})]
        placed = RawBGC(tool_name="antiSMASH_8", original_id="r1", scaffold="s1", start=1, end=1000, raw_class="NRPS",
                        method="upstream:antiSMASH@8.0.4", core_genes=["G1"])
        (bgc,) = ConsensusMerger().merge([placed], sequence, annotations=[record])
        origins = {(o.tool_name, o.metadata.get("function") or o.metadata.get("role")): o.method for o in bgc.genes[0].origins}
        assert origins[("CoreFinder", "biosynthetic")] == method
        assert origins[("antiSMASH_8", "core_enzyme")] == "upstream:antiSMASH@8.0.4"

    def test_a_label_outside_the_vocabulary_is_no_method(self, tmp_path):
        cf_dir = tmp_path / "corefinder"
        cf_dir.mkdir()
        (cf_dir / "s1_corefinder_summary.json").write_text(json.dumps({"method": "bgc-finder", "regions": {"r": {"genes": []}}}))
        (record,) = CoreFinderParser().parse(cf_dir, "s1", {"s1"})
        assert record.method is None


# --------------------------------------------------------------------------- wiring


class TestTheWiring:
    def test_it_is_built_default_and_needs_no_bgc_mining_tool(self):
        assert ANNOTATORS[ANNOTATOR] is ContextIngest and ANNOTATOR in default_annotator_names()
        assert ContextIngest.required_tools == () and ContextIngest.reads_bgc_mining_tools == () and ContextIngest.bgc_rows
        for tools in ([], ["funbgcex"], ["antismash", "interproscan"]):
            assert ANNOTATOR in annotators_for_bgc_mining(tools)

    def test_common_smk_lists_it_and_declares_no_extra_input(self):
        from types import SimpleNamespace

        from test_annotation_runner import _parse_common

        common = _parse_common({})
        assert ANNOTATOR in common["BGC_ANNOTATE_ANNOTATORS"] and ANNOTATOR in common["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]
        assert ANNOTATOR not in common["BGC_ANNOTATE_READS_BGC_MINING"]
        listed = _parse_common({"tools": {"bgc_mining": ["funbgcex", "consolidate"], "bgc_annotate": [ANNOTATOR]}})
        assert listed["get_bgc_annotate_bgc_mining_inputs"](SimpleNamespace(sample="s1")) == []

    def test_the_command_runs_it(self, tmp_path):
        from funsuite_bgc_np.cli import main

        sample = _tree(tmp_path)
        assert main(["bgc-annotate", str(sample), "--annotators", ANNOTATOR, "--cpus", "1", "--log-dir", str(tmp_path / "logs")]) == 0
        report = BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text())
        assert _run_of(report).status == "done"
