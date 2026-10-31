"""T603: Chemical Classification classifies each curated compound; the BGC class follows the curated set (board decision 68 D-C1, D-C5).

Synthetic records only: NP-Classifier is the real driver class with its process launch scripted (``ScriptedDriver``) and ClassyFire a client that records what it is asked and answers
nothing (no network, no TensorFlow). The join is written by ``write_join_tree`` of ``test_curated_join``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_chemical_classification import (
    ASPIRIN,
    ASPIRIN_ANSWER,
    PEPTIDE_ANSWER,
    CYCLIC_DIPEPTIDE,
    ScriptedDriver,
    _RecordingClassyFire,
)
from test_curated_join import _as, _s1, _summary, write_join_tree

from funsuite_bgc_np import curated_classification as cc
from funsuite_bgc_np import curated_join as cj
from funsuite_bgc_np.chemical_classification import ChemicalClassifier
from funsuite_bgc_np.consolidation.models import (
    PREDICTED_BENCHMARK_NOTE,
    CuratedCompoundClassification,
    CuratedStructure,
    StructureOfRecordReport,
)
from funsuite_bgc_np.step_reports import STRUCTURE_OF_RECORD_REPORT

ETHANOL = "CCO"
ETHANOL_ANSWER = {"class_results": ["Alcohols"], "superclass_results": ["Small alcohols"], "pathway_results": ["Fatty acids"], "isglycoside": False}
PREDICTION = "CCN"
PREDICTION_ANSWER = {"class_results": ["Amines"], "superclass_results": ["Small amines"], "pathway_results": ["Alkaloids"], "isglycoside": False}


def _structure(key: str, smiles: str, classes: list[str] | None = None) -> CuratedStructure:
    return CuratedStructure(
        key=key, name=key, smiles=smiles, structure_source="mibig", structure_origin="curated:mibig:BGC9000001", record_id="R1", label="S1", claim="curated_compound_set",
        curated_classes=classes or [],
    )


def _np(answer: dict[str, Any], smiles: str) -> Any:
    from funsuite_bgc_np.npclassifier import NPClassifierResult

    return NPClassifierResult(
        smiles=smiles, pathway_results=tuple(answer["pathway_results"]), superclass_results=tuple(answer["superclass_results"]),
        class_results=tuple(answer["class_results"]), isglycoside=False,
    )


class TestTheClassSetOfACuratedBgc:
    def _compound(self, key: str, smiles: str, answer: dict[str, Any], classes: list[str]) -> CuratedCompoundClassification:
        return cc.compound_record(_structure(key, smiles, classes), completeness=None, np_result=_np(answer, smiles), cf_result=None, rule_class="NRP")

    def test_each_compound_keeps_its_own_answers_and_mibigs_classes_beside_them(self) -> None:
        record = self._compound("gliotoxin", ASPIRIN, ASPIRIN_ANSWER, ["alkaloid"])
        assert record.npclassifier_pathway == "Shikimates and Phenylpropanoids" and record.curated_classes == ["alkaloid"]
        assert record.classyfire_class is None and "classyfire" not in record.metadata and record.funsuite_rule_based_class == "NRP"
        assert record.structure_origin == "curated:mibig:BGC9000001" and record.method == "funsuite-heuristic:curated-compound-classification"

    def test_compounds_that_differ_are_a_set_with_a_disagreement_and_no_headline(self) -> None:
        a = self._compound("a", ASPIRIN, ASPIRIN_ANSWER, ["alkaloid"])
        b = self._compound("b", CYCLIC_DIPEPTIDE, PEPTIDE_ANSWER, ["alkaloid"])
        class_set = cc.class_set_of("curated", [a, b])
        assert class_set.classes["npclassifier_pathway"] == ["Amino acids and Peptides", "Shikimates and Phenylpropanoids"]
        assert class_set.class_disagreement is True and "npclassifier_pathway" in class_set.disagreement_in
        assert class_set.classes["curated_class"] == ["alkaloid"] and "curated_class" not in class_set.disagreement_in, "equal sets are no disagreement"
        assert class_set.compounds == 2 and class_set.compounds_answered["npclassifier_pathway"] == 2 and "classyfire_class" not in class_set.classes

    def test_one_compound_or_equal_compounds_do_not_disagree(self) -> None:
        a = self._compound("a", ASPIRIN, ASPIRIN_ANSWER, [])
        assert cc.class_set_of("curated", [a]).class_disagreement is False
        assert cc.class_set_of("curated", [a, a.model_copy(update={"key": "b"})]).class_disagreement is False

    def test_a_compound_with_no_answer_is_not_a_disagreement(self) -> None:
        a = self._compound("a", ASPIRIN, ASPIRIN_ANSWER, [])
        bare = cc.compound_record(_structure("b", ETHANOL), completeness=None, np_result=None, cf_result=None, rule_class=None, np_error="no answer")
        class_set = cc.class_set_of("curated_analogue", [a, bare])
        assert class_set.class_disagreement is False and class_set.compounds_answered["npclassifier_pathway"] == 1 and bare.metadata["npclassifier_error"] == "no answer"

    def test_the_benchmark_block_says_it_is_a_benchmark(self) -> None:
        block = cc.predicted_benchmark(PREDICTION, None, _np(PREDICTION_ANSWER, PREDICTION), {"classyfire": "never sent", "other": "x"})
        assert block.npclassifier_pathway == "Alkaloids" and block.note == PREDICTED_BENCHMARK_NOTE and block.withheld == {"classyfire": "never sent"}


class TestTheMibigClassOfTheDonor:
    def test_an_s1_donor_gives_class_and_subclass_of_its_mibig_entry(self) -> None:
        donor = cj.mibig_class_of_record(_summary(_s1()))
        assert donor.classes == ["NRPS:Type I"] and donor.entry == "BGC9000001" and donor.label == "S1" and donor.reason is None

    def test_an_s2_donor_gives_it_too(self) -> None:
        assert cj.mibig_class_of_record(_summary(_as(_s1(), "S2", "curated_analogue"))).classes == ["NRPS:Type I"]

    def test_an_s3_donor_gives_none_and_says_why(self) -> None:
        donor = cj.mibig_class_of_record(_summary(_as(_s1(), "S3", "analog_of")))
        assert donor.classes == [] and donor.label == "S3" and "only an S1 or S2 donor" in str(donor.reason)

    def test_a_funbgcs_only_donor_gives_none_and_says_why(self) -> None:
        funbgcs_only = _s1().model_copy(update={"mibig": None})
        donor = cj.mibig_class_of_record(_summary(funbgcs_only))
        assert donor.classes == [] and "FunBGCs only" in str(donor.reason)

    def test_a_bgc_that_was_not_looked_up_says_so(self) -> None:
        assert "no summary" in str(cj.mibig_class_of_record(None).reason)
        assert "found no reference" in str(cj.mibig_class_of_record(_summary()).reason)

    def test_a_class_with_no_subclass_is_the_class_alone(self) -> None:
        assert cj.class_label({"class": "Polyketide"}) == "Polyketide" and cj.class_label({"subclass": "x"}) is None


def _tree(tmp_path: Path, bases: dict[str, str], hits: dict[str, str | None]) -> Path:
    sample = write_join_tree(tmp_path / "S1", bases, smiles=PREDICTION)
    # two curated compounds on the curated BGCs, and the MIBiG class of their donor (a join the way T603 writes it)
    join_path = sample / STRUCTURE_OF_RECORD_REPORT
    report = StructureOfRecordReport.model_validate_json(join_path.read_text(encoding="utf-8"))
    for entry in report.entries:
        if entry.superseded_by_curated:
            entry.curated_structures = [_structure("gliotoxin", ASPIRIN, ["alkaloid"]), _structure("analogue", ETHANOL, ["NRP"])]
            entry.structure_of_record.compound_keys = ["gliotoxin", "analogue"]
        entry.mibig_class = cj.mibig_class_of_record(_summary(_s1() if entry.superseded_by_curated else _as(_s1(), "S3", "analog_of")))
    join_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    consolidated = sample / "consolidated"
    consolidated.mkdir()
    bgcs = [
        {"consolidated_id": bgc, "consensus_class": "NRPS", **({"mibig_top_hit": {"accession": "BGC0000001.5", "cluster_type": ctype}} if ctype else {})} for bgc, ctype in hits.items()
    ]
    (consolidated / "fungi_bgc_consolidated.json").write_text(json.dumps({"sample_id": "S1", "bgcs": bgcs}), encoding="utf-8")
    return sample


class TestStep4ClassifiesEachCuratedCompound:
    ANSWERS = {ASPIRIN: ASPIRIN_ANSWER, ETHANOL: ETHANOL_ANSWER, PREDICTION: PREDICTION_ANSWER}

    def _run(self, tmp_path: Path, bases: dict[str, str]) -> tuple[Any, _RecordingClassyFire, ScriptedDriver]:
        sample = _tree(tmp_path, bases, {"BGC_A": "NRPS", "BGC_B": "NRPS:Type I"})
        classyfire, driver = _RecordingClassyFire(tmp_path), ScriptedDriver(dict(self.ANSWERS))
        report = ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, npclassifier_driver=driver, classyfire_client=classyfire)
        return report, classyfire, driver

    def test_a_curated_bgc_has_one_record_per_compound_and_a_class_set(self, tmp_path: Path) -> None:
        report, _, _ = self._run(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        curated, predicted = report.classifications
        assert [c.key for c in curated.curated_compounds or []] == ["gliotoxin", "analogue"]
        assert [c.npclassifier_pathway for c in curated.curated_compounds or []] == ["Shikimates and Phenylpropanoids", "Fatty acids"]
        assert curated.class_set is not None and curated.class_set.class_disagreement and curated.class_set.basis == "curated"
        assert predicted.curated_compounds is None and predicted.class_set is None and predicted.predicted_benchmark is None
        assert report.metadata["curated_compounds"]["compounds"] == 2 and report.metadata["curated_compounds"]["class_disagreement"] == 1

    def test_the_superseded_predictions_class_is_only_in_the_benchmark_block(self, tmp_path: Path) -> None:
        report, classyfire, driver = self._run(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        curated, predicted = report.classifications
        assert curated.npclassifier_pathway is None and curated.npclassifier_class is None and "npclassifier" not in curated.metadata
        assert "benchmark only" in curated.metadata["withheld"]["npclassifier"] and "never sent to an external service" in curated.metadata["withheld"]["classyfire"]
        assert curated.predicted_benchmark is not None and curated.predicted_benchmark.npclassifier_pathway == "Alkaloids"
        assert curated.predicted_benchmark.note == PREDICTED_BENCHMARK_NOTE and curated.predicted_structure_smiles == PREDICTION
        assert predicted.npclassifier_pathway == "Alkaloids", "a BGC whose structure of record is predicted keeps its prediction's class"
        assert driver.calls == [[PREDICTION, ASPIRIN, ETHANOL]], "one local run: the predictions first, then the curated compounds, each once"
        assert classyfire.asked == [[PREDICTION, ASPIRIN, ETHANOL]], "the predicted BGC's own structure, then the curated compounds"

    def test_classyfire_is_asked_about_the_curated_compounds_and_never_the_superseded_prediction(self, tmp_path: Path) -> None:
        _, classyfire, _ = self._run(tmp_path, {"BGC_A": "curated", "BGC_B": "curated_analogue"})
        assert classyfire.asked == [[ASPIRIN, ETHANOL]]

    def test_the_donors_mibig_class_replaces_the_kcb_class_which_is_kept_apart(self, tmp_path: Path) -> None:
        report, _, _ = self._run(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        curated, predicted = report.classifications
        assert curated.mibig_chemical_class == "NRPS:Type I" and curated.kcb_cluster_type == "NRPS"
        assert curated.metadata["mibig_chemical_class_source"] == "mibig_biosynthesis_classes" and curated.metadata["mibig_chemical_class_entry"] == "BGC9000001"
        assert predicted.mibig_chemical_class is None and predicted.kcb_cluster_type == "NRPS:Type I", "an S3 donor leaves the class empty; KnownClusterBlast's stays evidence"
        assert "only an S1 or S2 donor" in predicted.metadata["mibig_chemical_class_reason"]

    def test_the_step_status_counts_the_curated_compounds_each_tool_was_asked_about(self, tmp_path: Path) -> None:
        report, _, _ = self._run(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        tools = {t.tool: t for t in report.step_status.tools}
        assert (tools["npclassifier_curated"].eligible, tools["npclassifier_curated"].answered) == (2, 2)
        assert (tools["classyfire_curated"].eligible, tools["classyfire_curated"].answered) == (2, 0), "ClassyFire (stubbed) answered nothing: said, not hidden"
        assert report.step_status.level == "degraded"

    def test_a_run_with_no_join_keeps_the_kcb_class_and_names_it(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path, {"BGC_A": "predicted", "BGC_B": "predicted"}, {"BGC_A": "NRPS", "BGC_B": None})
        (sample / STRUCTURE_OF_RECORD_REPORT).unlink()
        (sample / "bgc_annotate" / "bgc_annotate.json").unlink()
        report = ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        first = report.classifications[0]
        assert first.mibig_chemical_class == "NRPS" and first.kcb_cluster_type == "NRPS" and first.metadata["mibig_chemical_class_source"] == "kcb_cluster_type"
        assert first.curated_compounds is None and first.class_set is None

    def test_a_fragment_among_the_curated_compounds_is_listed_and_never_scored(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"}, {"BGC_A": None, "BGC_B": None})
        join_path = sample / STRUCTURE_OF_RECORD_REPORT
        report = StructureOfRecordReport.model_validate_json(join_path.read_text(encoding="utf-8"))
        report.entries[0].curated_structures[1] = _structure("analogue", "C[*]")
        join_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        classyfire, driver = _RecordingClassyFire(tmp_path), ScriptedDriver(dict(self.ANSWERS))
        out = ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, npclassifier_driver=driver, classyfire_client=classyfire)
        fragment = out.classifications[0].curated_compounds[1]  # type: ignore[index]
        assert fragment.npclassifier_pathway is None and fragment.structure_completeness is not None and fragment.structure_completeness.status == "partial"
        assert set(fragment.metadata["withheld"]) == {"npclassifier", "classyfire"} and "C[*]" not in [s for call in driver.calls for s in call]

    def test_an_old_report_without_the_new_fields_loads(self) -> None:
        from funsuite_bgc_np.consolidation.models import ChemicalClassification

        old = ChemicalClassification.model_validate({"bgc_id": "BGC_1", "mibig_chemical_class": "PKS", "metadata": {}})
        assert old.kcb_cluster_type is None and old.curated_compounds is None and old.class_set is None and old.predicted_benchmark is None

    def test_a_join_of_an_older_rule_version_is_made_again(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path, {"BGC_A": "curated"}, {"BGC_A": None})
        path = sample / STRUCTURE_OF_RECORD_REPORT
        data = json.loads(path.read_text(encoding="utf-8"))
        data["rule_version"] = "1"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(cj.StaleJoinError, match="rule version 1"):
            cj.read_join(sample)
