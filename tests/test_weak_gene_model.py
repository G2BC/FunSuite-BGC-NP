"""Gene Prediction: the gene flag ``weak_gene_model`` and its journey to the final output (T783, ``funsuite-heuristic:weak-gene-model``).

The rule is ``funsuite_bgc_np/weak_gene_model.py``: no intact protein alignment (``support.protein_alignments_intact`` is 0), exactly one predictor
(``support.predictors_agreeing`` is 1), both recorded, and no host-genome model behind the gene (``curation``). This file checks it over a table of support values and of every
``curation`` value, over the 80 kept genes of the real report of the Starbase Starship SSB000429.1
(``tests/fixtures/gene_prediction/real/ssb000429_1_tool_genes.json``, cut down from ``gene_prediction.json``; the tallies are plain counters over its own fields), over real genes of the
kept batch for each host curation (``host_curation_genes.json``), through
``finish_step`` (the producer stamps the flag and the report says so), through the consolidation (every gene of a Gene Prediction input carries Gene Prediction's flags, a genome
input's keep their bytes), through BGC Annotate's scope (the genes are counted apart, no annotator reads them) and through the final output (the ``genes.tsv`` column and the two
summaries' count), and against mutants of the rule.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import weak_gene_model as wgm
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import load_scope
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.etl import attach_gene_prediction_flags
from funsuite_bgc_np.consolidation.models import (
    GENE_PREDICTION_GENE_FLAGS,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GenePredictionMember,
    GenePredictionReport,
    GenePredictorRun,
    GeneFeature,
    MobilomeContext,
    OutsideBgcGene,
    PredictedGeneSource,
    PredictedGeneSupport,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.final_genes import weak_gene_model_cell, weak_gene_model_cells
from funsuite_bgc_np.final_output import GENE_COLUMNS, GENOME_SUMMARY_COLUMNS, STARSHIP_SUMMARY_COLUMNS, export_final_output, gene_rows
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary
from funsuite_bgc_np.gene_prediction.step import CombinationRecord, GeneExtra, finish_step
from funsuite_bgc_np.weak_gene_model import (
    HOST_SUPPORTED_CURATIONS,
    WEAK_GENE_MODEL_FLAG,
    WEAK_GENE_MODEL_KEY,
    flags_by_locus_tag,
    flags_of_gene,
    flagged_gene_tags,
    host_supports,
    weak_gene_model,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from final_genes_testkit import TAGS, report as merged_report, tree  # noqa: E402
from gene_prediction_gate_testkit import SEQID, Genome, orf  # noqa: E402
from test_bgc_mining_from_gene_prediction import step_record_id  # noqa: E402
from test_step0_every_protein import annotate, consolidated, two_gene_sample  # noqa: E402
from test_a_bgc_needs_a_detector import OPTIONS  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gene_prediction" / "real" / "ssb000429_1_tool_genes.json"
HOST_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gene_prediction" / "real" / "host_curation_genes.json"


def support(agreeing: int | None, intact: int | None) -> PredictedGeneSupport:
    return PredictedGeneSupport(predictors_agreeing=agreeing, protein_alignments_intact=intact)


# --------------------------------------------------------------------------- the rule


class TestTheRule:
    @pytest.mark.parametrize(
        ("agreeing", "intact", "expected"),
        [
            (1, 0, True),  # one predictor, no intact protein alignment: the flag
            (1, 1, False),  # one intact alignment is support
            (1, 12, False),
            (2, 0, False),  # two predictors agree: support
            (5, 0, False),
            (0, 0, False),  # no predictor proposed it (a host-genome model or a projection): not a single-predictor model
            (0, 3, False),
            (None, 0, None),  # a count the step did not make is not assessed, never zero
            (1, None, None),  # miniprot did not answer, or a single-predictor strategy
            (None, None, None),
        ],
    )
    def test_the_two_counts_read_together(self, agreeing: int | None, intact: int | None, expected: bool | None) -> None:
        assert weak_gene_model(support(agreeing, intact)) is expected
        assert weak_gene_model({"predictors_agreeing": agreeing, "protein_alignments_intact": intact}) is expected  # the report's JSON dict says the same

    @pytest.mark.parametrize(
        ("curation", "host_source", "expected"),
        [
            (None, None, True),  # a consensus gene: no host model is involved
            ("single_source", None, True),  # the rescue's adoptions, no host model
            ("supported_rescue", None, True),
            ("homology_projected", None, True),  # (a projection has an alignment in practice; by the counts alone it is not host-backed)
            ("family_domain_choice", None, True),  # the family choice chose a predictor's model
            ("host_confirmed", "refseq", False),  # an intact host model has exactly this CDS structure
            ("host_recovered", "genbank", False),  # the gene IS the host model, adopted where the consensus had none
            ("host_corrected", "genbank", False),  # the gene IS the host model, put in place of a differently structured prediction
            ("family_domain_choice", "refseq", False),  # the family-domain choice chose the host's model
            ("host_model_conflict", "refseq", True),  # the host model has another structure and contradicts the prediction: no support
            ("host_model_conflict", None, True),
            ("host_model_defect", None, True),  # a record of a host model that failed the gate, never the curation of a kept gene: no support
        ],
    )
    def test_a_host_genome_model_that_backs_the_gene_removes_the_flag(self, curation: str | None, host_source: str | None, expected: bool) -> None:
        one_predictor_no_alignment = support(1, 0)
        assert weak_gene_model(one_predictor_no_alignment, curation, host_source) is expected
        assert host_supports(curation, host_source) is (not expected)
        # the same answer from the report's JSON, stored flags absent (a report written before the flag)
        record = {"locus_tag": "T_g1", "curation": curation, "host_source": host_source, "support": {"predictors_agreeing": 1, "protein_alignments_intact": 0}}
        assert (WEAK_GENE_MODEL_FLAG in flags_of_gene(record)) is expected

    def test_a_host_model_changes_nothing_for_a_gene_that_is_not_weak_or_not_assessed(self) -> None:
        for curation in (None, "host_confirmed", "host_model_conflict"):
            assert weak_gene_model(support(2, 0), curation, "refseq") is False and weak_gene_model(support(1, 3), curation, "refseq") is False
            assert weak_gene_model(support(1, None), curation, "refseq") is None and weak_gene_model(support(None, 0), curation, "refseq") is None

    def test_the_host_curations_are_the_ones_the_rest_of_gene_prediction_counts_as_a_host_model(self) -> None:
        from funsuite_bgc_np.gene_prediction import genes_per_tool as gpt

        assert set(HOST_SUPPORTED_CURATIONS) == {*gpt.HOST_MODEL_CURATIONS, gpt.HOST_AGREES_CURATION}
        assert "host_model_conflict" not in HOST_SUPPORTED_CURATIONS and "host_model_defect" not in HOST_SUPPORTED_CURATIONS

    def test_a_gene_with_no_support_record_is_not_assessed(self) -> None:
        assert weak_gene_model(None) is None and weak_gene_model({}) is None

    def test_a_boolean_is_no_count(self) -> None:
        assert weak_gene_model({"predictors_agreeing": True, "protein_alignments_intact": 0}) is None

    def test_the_flag_is_one_word_of_the_vocabulary_and_the_rule_is_recorded(self) -> None:
        assert WEAK_GENE_MODEL_FLAG == "weak_gene_model" and WEAK_GENE_MODEL_FLAG in GENE_PREDICTION_GENE_FLAGS
        assert "single_source" in GENE_PREDICTION_GENE_FLAGS and WEAK_GENE_MODEL_FLAG != "single_source"  # the rescue's flag is another word
        assert wgm.rule_record() == {"method": "funsuite-heuristic:weak-gene-model", "rule_version": 1}

    def test_the_policy_version_moved(self) -> None:
        major, minor, _patch = (int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split("."))
        assert (major, minor) >= (1, 21)

    def test_an_older_report_gets_the_flag_derived_and_a_current_one_is_not_doubled(self) -> None:
        older = {"locus_tag": "T_g1", "flags": ["boundary_partial"], "support": {"predictors_agreeing": 1, "protein_alignments_intact": 0}}
        assert flags_of_gene(older) == ["boundary_partial", WEAK_GENE_MODEL_FLAG]
        current = {**older, "flags": ["boundary_partial", WEAK_GENE_MODEL_FLAG]}
        assert flags_of_gene(current) == ["boundary_partial", WEAK_GENE_MODEL_FLAG]
        assert flags_of_gene({"locus_tag": "T_g2", "support": {"predictors_agreeing": 2, "protein_alignments_intact": 0}}) == []
        assert flags_of_gene({"locus_tag": "T_g3"}) == [] and flags_of_gene({"locus_tag": "T_g4", "flags": None}) == []
        assert flags_of_gene({"locus_tag": "T_g5", "flags": ["single_source"], "support": {"predictors_agreeing": 1, "protein_alignments_intact": 4}}) == ["single_source"]


# --------------------------------------------------------------------------- the real records of SSB000429.1


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def host_genes() -> list[dict[str, Any]]:
    return json.loads(HOST_FIXTURE.read_text(encoding="utf-8"))["genes"]


class TestRealGenesOfEachHostCuration:
    """Nine real genes of the kept batch (``host_curation_genes.json``): the rule tells the genes a host model backs from the genes it does not, whatever their counts say."""

    def test_the_fixture_holds_a_gene_of_each_host_curation_the_batch_has(self, host_genes: list[dict[str, Any]]) -> None:
        assert Counter(g["curation"] for g in host_genes) == Counter({"host_confirmed": 2, "host_recovered": 2, "host_corrected": 2, "host_model_conflict": 1, "family_domain_choice": 2})
        assert all(g["host_source"] in ("refseq", "genbank") for g in host_genes if g["curation"].startswith("host_"))
        assert all(g["host_source"] is None for g in host_genes if g["curation"] == "family_domain_choice")

    def test_a_gene_a_host_model_backs_is_not_flagged_with_one_predictor_and_no_alignment(self, host_genes: list[dict[str, Any]]) -> None:
        backed = [g for g in host_genes if g["curation"] in HOST_SUPPORTED_CURATIONS and (g["support"]["predictors_agreeing"], g["support"]["protein_alignments_intact"]) == (1, 0)]
        assert Counter(g["curation"] for g in backed) == Counter({"host_confirmed": 1, "host_recovered": 1, "host_corrected": 1})  # the counts alone say weak
        for gene in backed:
            assert weak_gene_model(gene["support"]) is True, gene["locus_tag"]  # without the curation the counts would flag it
            assert weak_gene_model(gene["support"], gene["curation"], gene["host_source"]) is False, gene["locus_tag"]
            assert WEAK_GENE_MODEL_FLAG not in flags_of_gene(gene), gene["locus_tag"]

    def test_a_host_model_with_no_predictor_is_not_flagged_either_way(self, host_genes: list[dict[str, Any]]) -> None:
        no_predictor = [g for g in host_genes if g["support"]["predictors_agreeing"] == 0 and g["curation"].startswith("host_")]
        assert {g["curation"] for g in no_predictor} == {"host_recovered", "host_corrected"}
        assert all(weak_gene_model(g["support"]) is False and WEAK_GENE_MODEL_FLAG not in flags_of_gene(g) for g in no_predictor)

    def test_a_confirmed_gene_with_an_intact_alignment_is_supported_twice_and_not_flagged(self, host_genes: list[dict[str, Any]]) -> None:
        (gene,) = [g for g in host_genes if g["curation"] == "host_confirmed" and g["support"]["protein_alignments_intact"] == 1]
        assert WEAK_GENE_MODEL_FLAG not in flags_of_gene(gene)

    def test_a_conflict_gene_is_no_host_support_it_keeps_the_flag_its_counts_give(self, host_genes: list[dict[str, Any]]) -> None:
        """The batch holds only conflict genes with an intact alignment (the prediction stays only when the protein evidence favours it), so the real record is not flagged by its counts; the same
        record with no alignment is DERIVED to show the host model does not remove the flag: its ``host_source`` is set and it is still weak."""
        (gene,) = [g for g in host_genes if g["curation"] == "host_model_conflict"]
        assert gene["host_source"] is not None and gene["support"]["protein_alignments_intact"] > 0 and WEAK_GENE_MODEL_FLAG not in flags_of_gene(gene)
        derived = {**gene, "support": {**gene["support"], "predictors_agreeing": 1, "protein_alignments_intact": 0}}
        assert WEAK_GENE_MODEL_FLAG in flags_of_gene(derived)

    def test_a_family_choice_gene_is_host_backed_only_when_it_chose_the_host_model(self, host_genes: list[dict[str, Any]]) -> None:
        """The batch holds no family-choice gene with a ``host_source``; the two real ones record no alignment count (a report from before policy 1.20.0) and are not assessed. Both are
        DERIVED with a count of 0 to show the rule: no ``host_source`` flags it, a ``host_source`` removes the flag."""
        choices = [g for g in host_genes if g["curation"] == "family_domain_choice"]
        assert len(choices) == 2 and all(g["support"]["protein_alignments_intact"] is None and WEAK_GENE_MODEL_FLAG not in flags_of_gene(g) for g in choices)
        (one_predictor,) = [g for g in choices if g["support"]["predictors_agreeing"] == 1]
        counted = {**one_predictor, "support": {**one_predictor["support"], "protein_alignments_intact": 0}}
        assert WEAK_GENE_MODEL_FLAG in flags_of_gene(counted)
        assert WEAK_GENE_MODEL_FLAG not in flags_of_gene({**counted, "host_source": "refseq"})


class TestTheRealReport:
    """The 80 kept genes of the Starship SSB000429.1 (run by ``funsuite gene-prediction``, strategy ``combined``, on the EBC workstation, 2026-11-07), cut to what the rule reads."""

    def test_the_flag_agrees_with_a_plain_counter_over_the_reports_own_fields(self, real: dict[str, Any]) -> None:
        pairs = Counter((gene["support"]["predictors_agreeing"], gene["support"]["protein_alignments_intact"]) for gene in real["genes"])
        by_hand = sum(count for (agreeing, intact), count in pairs.items() if agreeing == 1 and intact == 0)
        flagged = [gene["locus_tag"] for gene in real["genes"] if WEAK_GENE_MODEL_FLAG in flags_of_gene(gene)]
        assert len(real["genes"]) == 80 and by_hand == 22 == len(flagged)
        assert pairs[(1, 0)] == 22 and pairs[(2, 0)] == 2 and pairs[(0, 1)] == 14 and pairs[(2, None)] == 1  # the cases the rule tells apart are all in this report

    def test_a_flagged_gene_and_a_gene_that_is_not(self, real: dict[str, Any]) -> None:
        flagged = next(g for g in real["genes"] if g["support"] == {"method": "funsuite-heuristic:gene-prediction-support", "predictors_agreeing": 1, "protein_alignments_intact": 0, "protein_alignments_lesion": g["support"]["protein_alignments_lesion"]})
        assert WEAK_GENE_MODEL_FLAG in flags_of_gene(flagged)
        supported = next(g for g in real["genes"] if g["support"]["protein_alignments_intact"] == 3 and g["support"]["predictors_agreeing"] == 1)
        assert flags_of_gene(supported) == []

    def test_the_rescues_flag_is_not_this_flag(self, real: dict[str, Any]) -> None:
        """Of the 7 genes the relaxed rescue kept ``single_source`` (one predictor, no overlap), 6 have no intact alignment and one has 4: only those 6 are weak gene models."""
        rescued = [g for g in real["genes"] if g["curation"] == "single_source"]
        assert len(rescued) == 7
        assert sorted(g["support"]["protein_alignments_intact"] for g in rescued) == [0, 0, 0, 0, 0, 0, 4]
        assert sum(WEAK_GENE_MODEL_FLAG in flags_of_gene(g) for g in rescued) == 6
        # and a flagged gene need not be one the rescue kept: 14 consensus genes with one predictor and no alignment, 2 supported-rescue ones
        others = [g for g in real["genes"] if g["curation"] != "single_source" and WEAK_GENE_MODEL_FLAG in flags_of_gene(g)]
        assert Counter(g["curation"] for g in others) == Counter({None: 14, "supported_rescue": 2})

    def test_a_projected_gene_proposed_by_no_predictor_is_not_flagged(self, real: dict[str, Any]) -> None:
        projected = [g for g in real["genes"] if g["curation"] == "homology_projected"]
        assert len(projected) == 16 and all(g["support"]["predictors_agreeing"] == 0 for g in projected)
        assert not any(WEAK_GENE_MODEL_FLAG in flags_of_gene(g) for g in projected)

    def test_a_gene_whose_alignment_count_was_not_made_is_not_flagged(self, real: dict[str, Any]) -> None:
        unassessed = [g for g in real["genes"] if g["support"]["protein_alignments_intact"] is None]
        assert len(unassessed) == 1 and unassessed[0]["curation"] == "family_domain_choice"
        assert flags_of_gene(unassessed[0]) == []


# --------------------------------------------------------------------------- the producer


def written_report(tmp_path: Path, supports: list[PredictedGeneSupport | None], curations: list[tuple[str | None, str | None]] | None = None) -> GenePredictionReport:
    """``finish_step`` over one synthetic gene for each support (a combining strategy's extras, each with the ``(curation, host_source)`` of ``curations`` when given); the genes are kept, tagged and written."""
    genome = Genome(1000 + 600 * len(supports))
    placed = [genome.gene(100 + 600 * index, orf(40, seed=3 + index), gene_id=f"G{index}", candidate_id=f"geneml:G{index}") for index in range(len(supports))]
    genome_file = tmp_path / "in" / f"{SEQID}.fasta"
    genome_file.parent.mkdir()
    genome_file.write_text(f">{SEQID} a synthetic record\n{genome.sequence}\n", encoding="utf-8")
    guard = check_single_sequence_input(genome_file, 1_192_580)
    candidates = [item.candidate for item in placed]
    extras = {
        (candidate.tool, candidate.candidate_id): GeneExtra(
            sources=(PredictedGeneSource(tool="geneml", method=candidate.method),), support=found, curation=hosted[0], host_source=hosted[1]  # type: ignore[arg-type]
        )
        for candidate, found, hosted in zip(candidates, supports, curations or [(None, None)] * len(supports), strict=True)
        if found is not None
    }
    outcome = finish_step(
        guard, tmp_path / "out", sample_id="S", strategy="combined",
        members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
        runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=len(candidates))],
        candidates=candidates, labels={"geneml": "geneML"}, combination=CombinationRecord(extras=extras),
    )
    return GenePredictionReport.model_validate_json(outcome.files["report"].read_text(encoding="utf-8"))


class TestTheProducerStampsTheFlag:
    def test_finish_step_flags_exactly_the_genes_the_rule_selects_and_the_report_says_so(self, tmp_path: Path) -> None:
        report = written_report(tmp_path, [support(1, 0), support(1, 2), support(2, 0), support(0, 0), support(1, None)])
        assert [WEAK_GENE_MODEL_FLAG in gene.flags for gene in report.genes] == [True, False, False, False, False]
        assert report.metadata[WEAK_GENE_MODEL_KEY] == {"method": "funsuite-heuristic:weak-gene-model", "rule_version": 1}
        assert report.policy_version == TOOL_DEFAULTS["gene_prediction"]["policy_version"]
        summary = gene_prediction_summary(report)
        assert summary.gene_flags == {WEAK_GENE_MODEL_FLAG: 1}  # the dataset counts it with the other flags
        # the stored flag and the derived one are the same answer for every gene of a report the producer wrote
        assert [flags_of_gene(gene.model_dump(mode="json")) for gene in report.genes] == [list(gene.flags) for gene in report.genes]

    def test_a_gene_a_host_genome_model_backs_is_not_flagged_by_the_step(self, tmp_path: Path) -> None:
        """The same support (one predictor, no intact alignment) with each curation the step writes: only the genes no host model backs carry the flag."""
        curations = [(None, None), ("host_confirmed", "refseq"), ("host_recovered", "genbank"), ("host_corrected", "genbank"), ("host_model_conflict", "refseq"), ("single_source", None)]
        report = written_report(tmp_path, [support(1, 0)] * len(curations), curations)
        assert [(gene.curation, WEAK_GENE_MODEL_FLAG in gene.flags) for gene in report.genes] == [
            (None, True), ("host_confirmed", False), ("host_recovered", False), ("host_corrected", False), ("host_model_conflict", True), ("single_source", True)
        ]
        assert gene_prediction_summary(report).gene_flags[WEAK_GENE_MODEL_FLAG] == 3
        assert [flags_of_gene(gene.model_dump(mode="json")) for gene in report.genes] == [list(gene.flags) for gene in report.genes]

    def test_a_single_predictor_strategy_runs_no_miniprot_so_no_gene_is_flagged(self, tmp_path: Path) -> None:
        report = written_report(tmp_path, [None, None])  # no extras: support is predictors_agreeing=1 and no alignment count
        assert all(gene.support is not None and gene.support.protein_alignments_intact is None for gene in report.genes)
        assert all(WEAK_GENE_MODEL_FLAG not in gene.flags for gene in report.genes)
        assert gene_prediction_summary(report).gene_flags == {}


# --------------------------------------------------------------------------- the consolidation and BGC Annotate's scope


def report_with_flags(flags: dict[str, list[str]] | None) -> ConsolidatedSampleReport:
    inside = GeneFeature(locus_tag="S_g1", start=1, end=30, strand=1)
    outside = OutsideBgcGene(locus_tag="S_g2", start=41, end=70, strand=1, scaffold="S")
    bgc = ConsolidatedBGC(consolidated_id="BGC_001", scaffold="S", consensus_class="Terpene", consensus_tier="Low", max_start=1, max_end=30, mobilome=MobilomeContext(), genes=[inside])
    report = ConsolidatedSampleReport(sample_id="S", created_at="2026-11-12T00:00:00Z", bgcs=[bgc], genes_outside_bgcs=[outside])
    attach_gene_prediction_flags(report, flags)
    return report


class TestTheConsolidationCarriesTheFlags:
    def test_every_gene_of_a_gene_prediction_input_gets_its_flags_in_a_bgc_or_not(self) -> None:
        report = report_with_flags({"S_g1": [WEAK_GENE_MODEL_FLAG, "boundary_partial"], "S_g2": []})
        assert report.bgcs[0].genes[0].gene_prediction_flags == [WEAK_GENE_MODEL_FLAG, "boundary_partial"]
        assert (report.genes_outside_bgcs or [])[0].gene_prediction_flags == []  # recorded, no flag
        data = report.model_dump(mode="json")
        assert data["bgcs"][0]["genes"][0]["gene_prediction_flags"] == [WEAK_GENE_MODEL_FLAG, "boundary_partial"] and data["genes_outside_bgcs"][0]["gene_prediction_flags"] == []

    def test_a_gene_the_report_does_not_list_and_a_missing_report_are_not_recorded_never_no_flag(self) -> None:
        report = report_with_flags({"S_g1": [WEAK_GENE_MODEL_FLAG]})  # S_g2 is not in Gene Prediction's report
        assert (report.genes_outside_bgcs or [])[0].gene_prediction_flags is None
        absent = report_with_flags(None)  # no gene_prediction.json in the tree
        assert absent.bgcs[0].genes[0].gene_prediction_flags is None and (absent.genes_outside_bgcs or [])[0].gene_prediction_flags is None

    def test_a_report_with_no_flags_keeps_its_bytes_and_an_older_one_loads(self) -> None:
        absent = report_with_flags(None)
        assert "gene_prediction_flags" not in absent.model_dump(mode="json")["bgcs"][0]["genes"][0]
        assert "gene_prediction_flags" not in json.loads(absent.model_dump_json())["genes_outside_bgcs"][0]
        loaded = ConsolidatedSampleReport.model_validate(json.loads(absent.model_dump_json()))
        assert loaded.bgcs[0].genes[0].gene_prediction_flags is None

    def test_a_flag_this_build_does_not_know_is_refused(self) -> None:
        with pytest.raises(ValueError):
            GeneFeature.model_validate({"locus_tag": "x", "start": 1, "end": 3, "strand": 1, "gene_prediction_flags": ["weak_model"]})

    def test_the_flags_are_read_from_a_trees_gene_prediction_report(self, tmp_path: Path) -> None:
        root = tree(tmp_path)  # the tiny Gene Prediction tree of the final output's tests: three kept genes, no support
        assert flags_by_locus_tag(root) == {tag: [] for tag in TAGS}
        report = root / "gene_prediction" / "gene_prediction.json"
        document = json.loads(report.read_text(encoding="utf-8"))
        document["genes"][0]["support"] = {"predictors_agreeing": 1, "protein_alignments_intact": 0}  # a report written before the flag: derived
        document["genes"][1].update(flags=[WEAK_GENE_MODEL_FLAG], support={"predictors_agreeing": 1, "protein_alignments_intact": 0})  # a current one: stored
        document["genes"][2]["support"] = {"predictors_agreeing": 3, "protein_alignments_intact": 0}
        report.write_text(json.dumps(document), encoding="utf-8")
        assert flags_by_locus_tag(root) == {"S_g1": [WEAK_GENE_MODEL_FLAG], "S_g2": [WEAK_GENE_MODEL_FLAG], "S_g3": []}
        report.write_text("not json", encoding="utf-8")
        assert flags_by_locus_tag(root) is None  # unreadable: not recorded
        report.unlink()
        assert flags_by_locus_tag(root) is None
        assert flags_by_locus_tag(tmp_path / "nowhere") is None


def step0_with_supports(tmp_path: Path, supports: dict[str, dict[str, Any]]):
    """The Gene Prediction sample of the BGC Mining tests, its report edited so that each named gene records the given support (and, as the step writes them, its flags)."""
    step, in_bgc, outside = two_gene_sample(tmp_path)
    document = json.loads(step.report.read_text(encoding="utf-8"))
    for gene in document["genes"]:
        gene["support"] = supports[gene["locus_tag"]]
    step.report.write_text(json.dumps(document), encoding="utf-8")
    return step, in_bgc, outside


@pytest.mark.usefixtures("corefinder_stand_in")
class TestTheRealConsolidationAndTheScope:
    SUPPORTS = {
        "one": {"predictors_agreeing": 1, "protein_alignments_intact": 0},
        "two": {"predictors_agreeing": 2, "protein_alignments_intact": 0},
    }

    def test_a_gene_prediction_input_is_flagged_in_the_bgc_and_outside_it_and_bgc_annotate_counts_the_flagged_genes_apart(self, tmp_path: Path) -> None:
        step, in_bgc, outside = step0_with_supports(tmp_path, {f"{step_record_id()}_g00010": self.SUPPORTS["one"], f"{step_record_id()}_g00020": self.SUPPORTS["one"]})
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        (gene,) = report.genes_outside_bgcs or []
        assert (bgc.genes[0].locus_tag, gene.locus_tag) == (in_bgc, outside)
        assert bgc.genes[0].gene_prediction_flags == [WEAK_GENE_MODEL_FLAG] == gene.gene_prediction_flags  # derived from the support of a report written before the flag
        on_disk = json.loads((step.sample_dir / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        assert on_disk["bgcs"][0]["genes"][0]["gene_prediction_flags"] == [WEAK_GENE_MODEL_FLAG] == on_disk["genes_outside_bgcs"][0]["gene_prediction_flags"]
        scope = load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT)
        assert scope.genes[in_bgc].gene_prediction_flags == (WEAK_GENE_MODEL_FLAG,) == scope.genes[outside].gene_prediction_flags
        description = scope.description()
        assert description["genes_weak_gene_model"] == 2 and description["genes_in_bgcs"] == 1 and description["genes_outside_bgcs"] == 1
        # the dataset the web loads (the server's merge of BGC Mining and BGC Annotate) keeps the flags beside each gene's summary, and no gene's role, level or product depends on them
        annotate(step)
        data = pipeline_runner.load_merged_dataset(step.sample_dir / step_reports.BGC_MINING_REPORT).data
        inside, (outer,) = data["bgcs"][0]["genes"][0], data["genes_outside_bgcs"]
        assert inside["gene_prediction_flags"] == [WEAK_GENE_MODEL_FLAG] == outer["gene_prediction_flags"]
        assert inside["annotation"]["locus_tag"] == in_bgc and outer["annotation"]["locus_tag"] == outside
        # the same sample with every gene supported by two predictors (no flag): BGC Annotate gives each gene the very same role, level, class, product and flags
        other, _, _ = step0_with_supports(tmp_path / "unflagged", {f"{step_record_id()}_g00010": self.SUPPORTS["two"], f"{step_record_id()}_g00020": self.SUPPORTS["two"]})
        consolidated(other, asked_tools=["fbgm"])
        annotate(other)
        plain = pipeline_runner.load_merged_dataset(other.sample_dir / step_reports.BGC_MINING_REPORT).data
        assert plain["bgcs"][0]["genes"][0]["gene_prediction_flags"] == [] == plain["genes_outside_bgcs"][0]["gene_prediction_flags"]
        for flagged, unflagged in ((inside, plain["bgcs"][0]["genes"][0]), (outer, plain["genes_outside_bgcs"][0])):
            keep = ("role", "level", "protein_class", "product", "product_source", "flags", "conflicts", "integrity", "summary")
            assert {key: flagged["annotation"][key] for key in keep} == {key: unflagged["annotation"][key] for key in keep}

    def test_a_supported_gene_is_not_flagged_zero_is_a_count_and_a_genome_input_says_nothing(self, tmp_path: Path) -> None:
        step, _in_bgc, _outside = step0_with_supports(tmp_path, {f"{step_record_id()}_g00010": self.SUPPORTS["two"], f"{step_record_id()}_g00020": self.SUPPORTS["two"]})
        report = consolidated(step, asked_tools=["fbgm"])
        assert report.bgcs[0].genes[0].gene_prediction_flags == [] == (report.genes_outside_bgcs or [])[0].gene_prediction_flags  # recorded, no flag
        assert load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT).description()["genes_weak_gene_model"] == 0
        # the same sample consolidated as a genome (no hand-off): no gene records Gene Prediction's flags and the scope's record has no such key
        genome = consolidate_sample(sample_dir=step.sample_dir, assembly_path=step.genbank, **OPTIONS, asked_tools=["fbgm"])
        assert all(gene.gene_prediction_flags is None for bgc in genome.bgcs for gene in bgc.genes) and genome.genes_outside_bgcs is None
        assert "genes_weak_gene_model" not in load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT).description()


# --------------------------------------------------------------------------- the final output


def rows_of(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


class TestTheFinalOutputCountsTheFlaggedGenesApart:
    def test_the_gene_cell_is_yes_no_or_empty(self) -> None:
        assert weak_gene_model_cell({"gene_prediction_flags": [WEAK_GENE_MODEL_FLAG]}) == "yes"
        assert weak_gene_model_cell({"gene_prediction_flags": ["boundary_partial"]}) == "no"
        assert weak_gene_model_cell({"gene_prediction_flags": []}) == "no"
        assert weak_gene_model_cell({"gene_prediction_flags": None}) == "" and weak_gene_model_cell({}) == ""

    def test_genes_tsv_and_both_summaries_carry_the_flag_and_the_count(self, tmp_path: Path) -> None:
        data = merged_report(gp_flags={"S_g1": [], "S_g2": [WEAK_GENE_MODEL_FLAG], "S_g3": [WEAK_GENE_MODEL_FLAG, "boundary_partial"]})
        root = tree(tmp_path, data, starbase=True)
        export_final_output(root)
        out = root / "h_final_output"
        genes = rows_of(out / "S.genes.tsv")
        assert tuple(genes[0]) == GENE_COLUMNS and GENE_COLUMNS[GENE_COLUMNS.index("flags") + 1] == "weak_gene_model"
        assert {r["locus_tag"]: r["weak_gene_model"] for r in genes} == {"S_g1": "no", "S_g2": "yes", "S_g3": "yes"}
        assert {r["role"] for r in genes} == {"unknown"} and {r["level"] for r in genes} == {"E5"}  # nothing else about the genes moved
        (genome,) = rows_of(out / "S.genome_summary.tsv")
        (starship,) = rows_of(out / "S.starship_summary.tsv")
        assert tuple(genome) == GENOME_SUMMARY_COLUMNS and tuple(starship) == STARSHIP_SUMMARY_COLUMNS
        assert genome["genes_weak_gene_model"] == starship["genes_weak_gene_model"] == "2"
        assert "weak_gene_model (genes.tsv" in (out / "README.txt").read_text(encoding="utf-8")

    def test_a_gene_two_bgcs_list_counts_once(self) -> None:
        data = merged_report(gp_flags={"S_g1": [WEAK_GENE_MODEL_FLAG], "S_g2": [], "S_g3": []})
        again = dict(data["bgcs"][0]["genes"][0])
        data["bgcs"].append({**data["bgcs"][0], "consolidated_id": "BGC_002", "genes": [again]})
        assert len([r for r in gene_rows(data) if r["locus_tag"] == "S_g1"]) == 2  # a row in each BGC
        assert weak_gene_model_cells(data) == {"genes_weak_gene_model": 1}  # one gene
        assert flagged_gene_tags(data["bgcs"][0]["genes"]) == ({"S_g1"}, {"S_g1"})

    def test_no_recorded_flags_leave_the_cells_empty_and_zero_is_a_count(self, tmp_path: Path) -> None:
        none_recorded = merged_report()
        assert weak_gene_model_cells(none_recorded) == {"genes_weak_gene_model": None}
        assert {r["weak_gene_model"] for r in gene_rows(none_recorded)} == {""}
        root = tree(tmp_path, none_recorded)
        export_final_output(root)
        (genome,) = rows_of(root / "h_final_output" / "S.genome_summary.tsv")
        assert genome["genes_weak_gene_model"] == ""
        zero = merged_report(gp_flags={tag: [] for tag in TAGS})
        assert weak_gene_model_cells(zero) == {"genes_weak_gene_model": 0}


# --------------------------------------------------------------------------- the batch script


def test_the_batch_script_counts_the_flagged_genes_of_each_starship_and_what_the_study_counts_apart(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("weak_gene_model_batch", Path(__file__).resolve().parent / "benchmark" / "weak_gene_model_batch.py")
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    supports = [(1, 0), (2, 0), (0, 0), (1, None), (1, 3)]  # flagged, two predictors, a host model, not assessed, supported
    for name, rows in (("A", supports), ("B", supports[1:2])):
        root = tree(tmp_path / name, step0_genes=None)
        (root / "gene_prediction").mkdir()
        genes = [{"locus_tag": f"{name}_g{i}", "support": {"predictors_agreeing": a, "protein_alignments_intact": b}, "curation": None} for i, (a, b) in enumerate(rows)]
        (root / "gene_prediction" / "gene_prediction.json").write_text(json.dumps({"genes": genes}), encoding="utf-8")
        (tmp_path / "batch").mkdir(exist_ok=True)
        root.rename(tmp_path / "batch" / name)
    out = tmp_path / "out.tsv"
    assert script.main([str(tmp_path / "batch"), "--tsv", str(out)]) == 0
    assert rows_of_tsv(out) == [
        {"sample": "A", "genes_kept": "5", "weak_gene_model": "1", "share": "0.2000", "study_weak": "3"},  # the study also counts the host model and the gene not assessed
        {"sample": "B", "genes_kept": "1", "weak_gene_model": "0", "share": "0.0000", "study_weak": "0"},
    ]
    printed = capsys.readouterr().out
    assert "2 Starships, 6 kept genes" in printed and "flagged weak_gene_model: 1" in printed and "Starships with a flagged gene 1, without 1" in printed
    assert "(0, 0, None): 1" in printed and "(1, None, None): 1" in printed


def rows_of_tsv(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


# --------------------------------------------------------------------------- mutants


MUTANTS = [
    ("intact == 0 and agreeing == 1 and not host_supports(curation, host_source)", "intact == 0 and agreeing <= 1 and not host_supports(curation, host_source)"),  # the study's "at most one" would flag the host and projected models
    ("intact == 0 and agreeing == 1 and not host_supports(curation, host_source)", "intact <= 1 and agreeing == 1 and not host_supports(curation, host_source)"),
    ("intact == 0 and agreeing == 1 and not host_supports(curation, host_source)", "intact == 0 and agreeing >= 1 and not host_supports(curation, host_source)"),
    ("intact == 0 and agreeing == 1 and not host_supports(curation, host_source)", "intact == 0 and agreeing == 1"),  # a host model backs nothing
    ("if intact is None or agreeing is None:", "if intact is None and agreeing is None:"),
    ('HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered", "host_corrected")', 'HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected")'),
    ('HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered", "host_corrected")', 'HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered")'),
    ('HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered", "host_corrected")', 'HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered", "host_corrected", "host_model_conflict")'),
    (" or (curation == FAMILY_CHOICE_CURATION and host_source is not None)", " or curation == FAMILY_CHOICE_CURATION"),
    (" or (curation == FAMILY_CHOICE_CURATION and host_source is not None)", ""),
    ('weak_gene_model(gene.get("support"), gene.get("curation"), gene.get("host_source")) is True', 'weak_gene_model(gene.get("support")) is True'),
    ('weak_gene_model(gene.get("support"), gene.get("curation"), gene.get("host_source")) is True', 'weak_gene_model(gene.get("support"), gene.get("curation"), gene.get("host_source")) is not False'),
]

CASES = [  # (agreeing, intact, curation, host_source)
    (a, i, c, h)
    for a, i in [(1, 0), (1, 1), (2, 0), (0, 0), (0, 3), (None, 0), (1, None), (None, None)]
    for c, h in [(None, None), ("host_confirmed", "refseq"), ("host_recovered", "genbank"), ("host_corrected", "genbank"), ("host_model_conflict", "refseq"), ("family_domain_choice", None), ("family_domain_choice", "refseq")]
]


def observed(module: Any) -> list[object]:
    out: list[object] = []
    for a, i, c, h in CASES:
        record = {"locus_tag": "x", "curation": c, "host_source": h, "support": {"predictors_agreeing": a, "protein_alignments_intact": i}}
        out.append((module.weak_gene_model(record["support"], c, h), tuple(module.flags_of_gene(record))))
    return out


@pytest.mark.parametrize(("old", "new"), MUTANTS)
def test_a_changed_rule_is_noticed(old: str, new: str) -> None:
    from types import ModuleType

    source = Path(wgm.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, old
    module = ModuleType("funsuite_bgc_np._wgm_mutant")
    module.__package__ = "funsuite_bgc_np"
    module.__file__ = wgm.__file__
    exec(compile(source.replace(old, new), wgm.__file__, "exec"), module.__dict__)
    assert observed(module) != observed(wgm), old
