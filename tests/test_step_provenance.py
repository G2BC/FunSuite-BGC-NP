"""Each step report records the FunSuite code that wrote it, and a tree whose steps ran at different commits says so (T651).

``provenance.current_provenance`` is patched (``tests/conftest.py`` makes it ``not_available``): no test reads the host's git. The trees are the smallest each writer
accepts: a two-row f-BGM table over the starfish fixture, the context-ingest tree of the annotation tests, an empty Chemical Structure input, one-row Classification
and Bioactivity inputs, and the Gene Prediction report the gene-prediction kit builds. Nothing starts a tool.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_testkit import zero_genes_report  # noqa: E402
from test_annotation_context import _run as run_annotate  # noqa: E402
from test_annotation_context import _tree as annotate_tree  # noqa: E402
from test_final_output import _report as final_report_dataset  # noqa: E402
from test_final_output import _tree as final_tree  # noqa: E402
from test_run_record import consolidated, sample_dir  # noqa: E402

from funsuite_bgc_np import __version__, provenance, run_record, step_reports  # noqa: E402
from funsuite_bgc_np.bioactivity_properties import BioactivityPropertiesPredictor  # noqa: E402
from funsuite_bgc_np.chemical_classification import ChemicalClassifier  # noqa: E402
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor  # noqa: E402
from funsuite_bgc_np.consolidation import consolidate_sample  # noqa: E402
from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport, StepProvenance, StructureOfRecordReport  # noqa: E402
from funsuite_bgc_np.curated_join import build_join  # noqa: E402
from funsuite_bgc_np.final_output import export_final_output, final_report_schema  # noqa: E402
from funsuite_bgc_np.json_schema_lite import validate  # noqa: E402
from funsuite_bgc_np.results_layout import MANIFEST_NAME, refresh_manifest  # noqa: E402
from funsuite_bgc_np.server.pipeline_runner import merge_step_reports  # noqa: E402

COMMIT_A, COMMIT_B = "a" * 40, "b" * 40
KEYS = provenance.STEP_PROVENANCE_KEYS


def at(monkeypatch, commit: str, dirty: bool | None = False, files: int | None = 0) -> provenance.Provenance:
    """The code a run is made by, as ``provenance.current_provenance`` answers it."""
    found = provenance.Provenance(commit, dirty, files, __version__, "git" if commit != provenance.NOT_AVAILABLE else provenance.NOT_AVAILABLE)
    monkeypatch.setattr(provenance, "current_provenance", lambda: found)
    return found


def recorded(metadata: dict) -> dict:
    return {key: metadata.get(key) for key in KEYS}


class TestTheHelpers:
    def test_a_step_records_the_commit_the_flag_and_the_count_and_nothing_else(self, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A, True, 3)
        assert provenance.step_record() == {"funsuite_commit": COMMIT_A, "funsuite_dirty": True, "funsuite_dirty_files": 3}
        metadata = {"cpus": 2}
        provenance.stamp_step(metadata)
        assert metadata == {"cpus": 2, "funsuite_commit": COMMIT_A, "funsuite_dirty": True, "funsuite_dirty_files": 3}

    def test_a_tree_without_git_records_not_available_and_unknowns(self) -> None:
        assert provenance.step_record() == {"funsuite_commit": "not_available", "funsuite_dirty": None, "funsuite_dirty_files": None}  # the conftest's answer

    def test_a_report_written_before_has_no_entry_never_a_guess(self) -> None:
        assert provenance.step_provenance_of({"cpus": 2}) is None and provenance.step_provenance_of(None) is None
        assert provenance.step_provenance_of({"funsuite_commit": COMMIT_A}) == {"funsuite_commit": COMMIT_A, "funsuite_dirty": None, "funsuite_dirty_files": None}

    @pytest.mark.parametrize(
        ("by_step", "commits", "mixed", "dirty"),
        [
            (None, [], None, []),
            ({}, [], None, []),
            ({"bgc_mining": {"funsuite_commit": "not_available"}}, [], None, []),  # nothing known: not "the same"
            ({"bgc_mining": {"funsuite_commit": COMMIT_A}, "bgc_annotate": {"funsuite_commit": COMMIT_A, "funsuite_dirty": False}}, [COMMIT_A], False, []),
            (
                {"chemical_structure": {"funsuite_commit": COMMIT_B}, "bgc_mining": {"funsuite_commit": COMMIT_A}, "bgc_annotate": {"funsuite_commit": "not_available"}},
                [COMMIT_A, COMMIT_B], True, [],  # in the order of the steps, and a step with no commit takes no part
            ),
            ({"bgc_mining": {"funsuite_commit": COMMIT_A}, "curated_join": {"funsuite_commit": COMMIT_A, "funsuite_dirty": True}, "chemical_structure": {"funsuite_commit": COMMIT_A, "funsuite_dirty": True}},
             [COMMIT_A], False, ["chemical_structure", "curated_join"]),
        ],
    )
    def test_the_summary_of_the_codes_of_a_tree(self, by_step, commits, mixed, dirty) -> None:
        assert provenance.commits_summary(by_step) == {"commits": commits, "mixed_commits": mixed, "dirty_steps": dirty}

    def test_the_readme_says_a_mixed_tree_and_a_dirty_step_and_is_silent_about_a_whole_one(self) -> None:
        assert provenance.steps_readme_text(None) == "" and provenance.steps_readme_text({"bgc_mining": {"funsuite_commit": COMMIT_A}, "bgc_annotate": {"funsuite_commit": COMMIT_A}}) == ""
        text = provenance.steps_readme_text(
            {"bgc_annotate": {"funsuite_commit": COMMIT_B}, "bgc_mining": {"funsuite_commit": COMMIT_A, "funsuite_dirty": True}, "chemical_structure": {"funsuite_commit": COMMIT_A, "funsuite_dirty": True}}
        )
        assert text.splitlines() == [
            "WARNING: the steps of this tree were written by different FunSuite commits (a resumed run, or a step run again alone):",
            f"  bgc_mining: {COMMIT_A}", f"  bgc_annotate: {COMMIT_B}", f"  chemical_structure: {COMMIT_A}",
            "WARNING: bgc_mining, chemical_structure were written with uncommitted changes in the FunSuite checkout: the commit alone does not identify the code that wrote it.",
        ]

    def test_the_model_the_merge_checks_it_against(self) -> None:
        assert StepProvenance.model_validate({"funsuite_commit": COMMIT_A}).funsuite_dirty is None
        with pytest.raises(ValueError):
            StepProvenance.model_validate({"funsuite_commit": COMMIT_A, "funsuite_dirty_files": -1})
        with pytest.raises(ValueError):
            StepProvenance.model_validate({"funsuite_commit": COMMIT_A, "other": 1})


class TestEveryStepStampsItsReport:
    """One test for each writer: the report the step wrote says which code wrote it. The CLI, Snakemake (whose adapters run the same commands) and the web job call these writers."""

    def test_bgc_mining(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A, True, 2)
        root = sample_dir(tmp_path)
        report = consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False)
        expected = {"funsuite_commit": COMMIT_A, "funsuite_dirty": True, "funsuite_dirty_files": 2}
        assert recorded(report.metadata) == recorded(consolidated(root)["metadata"]) == expected
        assert ConsolidatedSampleReport.model_validate(consolidated(root)).metadata["funsuite_commit"] == COMMIT_A

    def test_bgc_annotate(self, tmp_path, monkeypatch) -> None:
        sample = annotate_tree(tmp_path)
        at(monkeypatch, COMMIT_B)
        report = run_annotate(sample)
        written = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        assert recorded(report.metadata) == recorded(written["metadata"]) == {"funsuite_commit": COMMIT_B, "funsuite_dirty": False, "funsuite_dirty_files": 0}

    def test_chemical_structure(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A)
        source = tmp_path / "consolidated.json"
        source.write_text(ConsolidatedSampleReport(sample_id="S", created_at="2026-11-07T00:00:00Z", bgcs=[]).model_dump_json(), encoding="utf-8")
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        report = ChemicalStructurePredictor().process_sample(input_path=source, output_path=out, skip_raichu=True, skip_bgc_map=True)
        assert recorded(report.metadata) == recorded(json.loads(out.read_text(encoding="utf-8"))["metadata"]) == {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}

    def test_chemical_classification(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_B, True, 1)
        sample = tmp_path / "S"
        (sample / "chemical_structure").mkdir(parents=True)
        (sample / "chemical_structure" / "chemical_structure.json").write_text(json.dumps({"sample_id": "S", "predictions": [{"bgc_id": "B1", "consensus_class": "Terpene"}]}), encoding="utf-8")
        report = ChemicalClassifier().process_sample(sample, skip_npclassifier=True, skip_classyfire=True)
        assert recorded(report.metadata) == {"funsuite_commit": COMMIT_B, "funsuite_dirty": True, "funsuite_dirty_files": 1}
        assert recorded(json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))["metadata"]) == recorded(report.metadata)

    def test_bioactivity_and_properties(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A)
        sample = tmp_path / "S"
        (sample / "chemical_structure").mkdir(parents=True)
        (sample / "chemical_structure" / "chemical_structure.json").write_text(json.dumps({"sample_id": "S", "predictions": [{"bgc_id": "B1", "consensus_class": "Terpene"}]}), encoding="utf-8")
        report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample)
        assert recorded(report.metadata) == {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}
        assert recorded(json.loads((sample / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))["metadata"]) == recorded(report.metadata)

    def test_gene_prediction(self, monkeypatch) -> None:
        at(monkeypatch, COMMIT_B)
        assert recorded(zero_genes_report().metadata) == {"funsuite_commit": COMMIT_B, "funsuite_dirty": False, "funsuite_dirty_files": 0}

    def test_the_join(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A)
        sample = annotate_tree(tmp_path)
        run_annotate(sample)
        structure = sample / "chemical_structure" / "chemical_structure.json"
        structure.parent.mkdir()
        structure.write_text(json.dumps({"sample_id": sample.name, "created_at": "t", "predictions": []}), encoding="utf-8")
        joined, _ = build_join(structure, sample / step_reports.BGC_ANNOTATE_REPORT)
        assert recorded(joined.metadata) == {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}
        assert StructureOfRecordReport.model_validate_json(joined.model_dump_json()).metadata == joined.metadata

    def test_a_join_written_before_loads_with_no_metadata(self) -> None:
        old = dict(sample_id="S", created_at="t", structure_report_sha256="a", annotate_report_sha256="b", rule_version="5", method="funsuite-heuristic:curated-join")
        assert StructureOfRecordReport.model_validate(old).metadata == {}


class TestTheMergeCopiesThemIntoTheDataset:
    def tree(self, tmp_path: Path, monkeypatch) -> tuple[Path, dict]:
        """BGC Annotate at commit A; Chemical Structure at B and Chemical Classification at A (dirty), written by hand; BGC Mining's report and the fixture's report predate T651."""
        sample = annotate_tree(tmp_path)
        at(monkeypatch, COMMIT_A)
        run_annotate(sample)
        for step, name, commit, dirty in (("chemical_structure", "chemical_structure", COMMIT_B, False), ("chemical_classification", "chemical_classification", COMMIT_A, True)):
            path = sample / step / f"{name}.json"
            path.parent.mkdir(exist_ok=True)
            key = "predictions" if step == "chemical_structure" else "classifications"
            path.write_text(json.dumps({"sample_id": sample.name, key: [], "metadata": {"funsuite_commit": commit, "funsuite_dirty": dirty, "funsuite_dirty_files": 1 if dirty else 0}}), encoding="utf-8")
        return sample, json.loads((sample / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))

    def test_the_dataset_lists_the_code_of_each_step_that_recorded_it(self, tmp_path, monkeypatch) -> None:
        sample, data = self.tree(tmp_path, monkeypatch)
        enrichment = merge_step_reports(data, sample)
        assert enrichment.failures == [] and enrichment.warnings == []
        assert data["metadata"][provenance.STEP_PROVENANCE_KEY] == {
            "bgc_annotate": {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0},
            "chemical_structure": {"funsuite_commit": COMMIT_B, "funsuite_dirty": False, "funsuite_dirty_files": 0},
            "chemical_classification": {"funsuite_commit": COMMIT_A, "funsuite_dirty": True, "funsuite_dirty_files": 1},
        }  # BGC Mining's report (the fixture) predates T651 and has no entry: "not recorded"
        assert provenance.commits_summary(data["metadata"][provenance.STEP_PROVENANCE_KEY]) == {"commits": [COMMIT_A, COMMIT_B], "mixed_commits": True, "dirty_steps": ["chemical_classification"]}

    def test_a_dataset_whose_reports_predate_it_gets_no_key(self, tmp_path) -> None:
        sample = annotate_tree(tmp_path)  # the fixture report predates T651; no later step has run
        data = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        merge_step_reports(data, sample)
        assert provenance.STEP_PROVENANCE_KEY not in data["metadata"]

    def test_a_record_that_breaks_the_contract_is_a_warning_and_is_not_merged(self, tmp_path) -> None:
        sample = annotate_tree(tmp_path)
        data = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        data["metadata"].update(funsuite_commit=COMMIT_A, funsuite_dirty_files=-3)
        enrichment = merge_step_reports(data, sample)
        assert provenance.STEP_PROVENANCE_KEY not in data["metadata"] and any("does not follow the contract" in warning for warning in enrichment.warnings)


class TestTheFinalOutputAndTheManifestNameAMixedTree:
    CODE = {
        "bgc_mining": {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0},
        "bgc_annotate": {"funsuite_commit": COMMIT_B, "funsuite_dirty": True, "funsuite_dirty_files": 4},
    }

    def export(self, tmp_path: Path, step_provenance: dict | None) -> tuple[Path, dict]:
        dataset = final_report_dataset()
        if step_provenance is not None:
            dataset["metadata"][provenance.STEP_PROVENANCE_KEY] = step_provenance
        root = final_tree(tmp_path)
        (root / "merged" / "fungi_bgc_merged.json").write_text(json.dumps(dataset), encoding="utf-8")
        return root, export_final_output(root)

    def test_the_final_report_lists_the_commit_of_each_step_and_the_readme_says_it_when_they_differ(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_B)
        root, final = self.export(tmp_path, self.CODE)
        assert final["step_provenance"] == self.CODE and final["commits"] == [COMMIT_A, COMMIT_B] and final["mixed_commits"] is True and final["dirty_steps"] == ["bgc_annotate"]
        report = json.loads((root / "h_final_output" / "S.json").read_text(encoding="utf-8"))
        assert report["final_report"] == final and validate(report, final_report_schema()) == []
        readme = (root / "h_final_output" / "README.txt").read_text(encoding="utf-8").splitlines()
        assert readme[2].startswith("WARNING: the steps of this tree were written by different FunSuite commits") and f"  bgc_annotate: {COMMIT_B}" in readme
        assert any(line.startswith("WARNING: bgc_annotate was written with uncommitted changes") for line in readme)

    def test_a_tree_written_by_one_commit_says_so_without_a_warning_and_one_that_recorded_nothing_has_no_key(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_A)
        same = {step: {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0} for step in self.CODE}
        root, final = self.export(tmp_path / "same", same)
        assert final["mixed_commits"] is False and final["commits"] == [COMMIT_A] and final["dirty_steps"] == []
        assert "different FunSuite commits" not in (root / "h_final_output" / "README.txt").read_text(encoding="utf-8")
        root, final = self.export(tmp_path / "none", None)
        assert not {"step_provenance", "commits", "mixed_commits", "dirty_steps"} & set(final)  # "not recorded": the keys are absent, as for a report written before
        report = json.loads((root / "h_final_output" / "S.json").read_text(encoding="utf-8"))
        assert validate(report, final_report_schema()) == []

    def test_the_manifest_run_block_names_the_mixed_tree(self, tmp_path, monkeypatch) -> None:
        at(monkeypatch, COMMIT_B)
        root, _ = self.export(tmp_path, self.CODE)
        dataset = json.loads((root / "merged" / "fungi_bgc_merged.json").read_text(encoding="utf-8"))
        block = run_record.run_block(dataset)
        assert block["commits"] == [COMMIT_A, COMMIT_B] and block["mixed_commits"] is True and block["dirty_steps"] == ["bgc_annotate"]
        assert block["steps"]["bgc_annotate"] == {"level": None, "funsuite_commit": COMMIT_B, "funsuite_dirty": True, "funsuite_dirty_files": 4}
        assert block["steps"]["bgc_mining"]["level"] == "complete" and block["steps"]["bgc_mining"]["funsuite_commit"] == COMMIT_A

    def test_the_block_of_a_bgc_mining_report_alone_reads_the_code_from_its_metadata(self) -> None:
        block = run_record.run_block({"bgcs": [], "step_status": {"level": "complete"}, "metadata": {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}})
        assert block["steps"] == {"bgc_mining": {"level": "complete", "funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}}
        assert (block["commits"], block["mixed_commits"], block["dirty_steps"]) == ([COMMIT_A], False, [])
        empty = run_record.run_block({"bgcs": [], "metadata": {}})
        assert (empty["commits"], empty["mixed_commits"], empty["dirty_steps"]) == (None, None, None)  # not recorded, not "one commit"

    def test_the_end_of_a_layout_2_run_writes_it_into_the_manifest(self, tmp_path, monkeypatch) -> None:
        from funsuite_bgc_np.results_layout import FOLDERS

        at(monkeypatch, COMMIT_A)
        root = tmp_path / "S"
        (root / FOLDERS["bgc_mining"]).mkdir(parents=True)
        (root / FOLDERS["bgc_mining"] / "bgc_mining.json").write_text(
            json.dumps({"bgcs": [], "step_status": {"level": "complete"}, "metadata": {"funsuite_commit": COMMIT_A, "funsuite_dirty": False, "funsuite_dirty_files": 0}}), encoding="utf-8"
        )
        (root / MANIFEST_NAME).write_text(json.dumps({"layout_version": 2}), encoding="utf-8")
        refresh_manifest(root, {"bgcs": [], "metadata": {provenance.STEP_PROVENANCE_KEY: self.CODE}})
        run = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))["run"]
        assert run["mixed_commits"] is True and run["commits"] == [COMMIT_A, COMMIT_B] and run["dirty_steps"] == ["bgc_annotate"]
