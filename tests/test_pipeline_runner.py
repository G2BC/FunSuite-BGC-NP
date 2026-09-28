"""Unit tests for the web worker ``run_pipeline_worker``.

The worker must fail the job when consolidation fails, and must only carry the
consolidated JSON this job wrote into Steps 2-4: never an older run's dataset for
the same sample, nor another sample's newer one. Its Step 2-4 files carry the names
the CLI and the Snakemake rules write (T84).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.mining import AntiSMASHTool
from funsuite_bgc_np.server import JobManager, pipeline_runner

SAMPLE = "NC_007194.1"
JOB_ID = "job-t75"
CONSOLIDATED = Path("consolidated") / "fungi_bgc_consolidated.json"
OLD_MTIME = 1_600_000_000  # an earlier run, well before any job starts


class Step2Reached(Exception):
    """Raised by the Step 2 stub: the worker accepted a Step 1 dataset."""


@pytest.fixture
def worker(tmp_path, monkeypatch):
    """A job ready to run, with an older dataset of this sample and another sample's."""
    monkeypatch.chdir(tmp_path)  # JobPipelineReporter writes logs/ under the cwd
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda *args, **kwargs: None)

    def fake_antismash_run(self, genome, output_dir, **kwargs):
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        return out

    def step2_stub(*args, **kwargs):
        raise Step2Reached("Step 2 started")

    monkeypatch.setattr(AntiSMASHTool, "run", fake_antismash_run)
    monkeypatch.setattr(pipeline_runner, "Step2StructurePredictor", step2_stub)

    upload = tmp_path / "uploads" / f"{SAMPLE}_sequence"
    upload.mkdir(parents=True)
    (upload / "sample.gbk").write_text("LOCUS test 100 bp DNA linear\n//\n")

    results = tmp_path / "results"
    for name in (SAMPLE, "other_sample"):
        stale = results / name / CONSOLIDATED
        stale.parent.mkdir(parents=True)
        stale.write_text(json.dumps({"sample_id": name, "bgcs": []}))
    os.utime(results / SAMPLE / CONSOLIDATED, (OLD_MTIME, OLD_MTIME))

    jm = JobManager()
    jm.create_job(job_id=JOB_ID, sample_name=SAMPLE, input_path=str(upload), output_dir=str(results))

    def run():
        pipeline_runner.run_pipeline_worker(
            job_id=JOB_ID,
            sample_name=SAMPLE,
            input_folder=upload,
            output_root=results,
            tools="antismash",
            cpus=1,
            job_manager=jm,
        )
        return jm.get_job(JOB_ID)

    return run, results


def test_consolidation_failure_fails_the_job_despite_older_datasets(worker, monkeypatch):
    run, _results = worker

    def fail(sample_dir, **kwargs):
        raise RuntimeError("BiG-SCAPE exited with status 1")

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", fail)

    job = run()

    assert job.status == "failed"
    assert "BiG-SCAPE exited with status 1" in job.error_message
    assert job.results_path is None


def test_job_fails_when_consolidation_writes_nothing(worker, monkeypatch):
    run, results = worker
    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", lambda sample_dir, **kwargs: None)

    job = run()

    assert job.status == "failed"
    assert f"did not write {results / SAMPLE / CONSOLIDATED}" in job.error_message
    assert job.sample_name == SAMPLE


def test_dataset_written_by_this_job_is_accepted(worker, monkeypatch):
    run, results = worker
    written = []

    def consolidate(sample_dir, **kwargs):
        out = Path(sample_dir) / CONSOLIDATED
        out.write_text(json.dumps({"sample_id": SAMPLE, "bgcs": [], "metadata": {}}))
        written.append(out)

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)

    job = run()

    assert written == [results / SAMPLE / CONSOLIDATED]
    assert job.status == "failed"
    assert job.error_message == "Step 2 started"


def test_steps_3_and_4_write_and_enrich_from_the_output_contract_names(worker, monkeypatch):
    """The web runner writes `funsuite classify` / `funsuite bioactivity`'s file names and the
    final enrichment reads them back into the consolidated JSON."""
    run, results = worker
    sample_dir = results / SAMPLE

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(
            json.dumps({"sample_id": SAMPLE, "bgcs": [{"consolidated_id": "BGC_1"}], "metadata": {}})
        )

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    written: dict[int, tuple[Path, Path]] = {}

    def stub(step, key, record, report):
        class Stub:
            def process_sample(self, input_path, output_path, **kwargs):
                tsv = kwargs.get("output_tsv") or kwargs.get("output_tsv_path")
                written[step] = (Path(output_path), Path(tsv))
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text(json.dumps({key: [record]}))
                return report

        return Stub

    monkeypatch.setattr(pipeline_runner, "Step2StructurePredictor", stub(
        2, "predictions", {"bgc_id": "BGC_1"}, SimpleNamespace(tier_a_eligible_count=0, predictions=[])
    ))
    monkeypatch.setattr(pipeline_runner, "Step3ChemicalClassifier", stub(
        3, "classifications", {"bgc_id": "BGC_1", "funsuite_rule_based_class": "NRP"},
        SimpleNamespace(classifications=[], metadata={}),
    ))
    monkeypatch.setattr(pipeline_runner, "Step4BioactivityPropertiesPredictor", stub(
        4, "predictions", {"bgc_id": "BGC_1", "molecular_weight": 146.15},
        SimpleNamespace(predictions=[], metadata={}),
    ))

    job = run()

    assert job.status == "completed", job.error_message
    assert written[3] == (
        sample_dir / "classification" / "step3_classification.json",
        sample_dir / "classification" / "chemical_classification.tsv",
    )
    assert written[4] == (
        sample_dir / "bioactivity" / "step4_bioactivity.json",
        sample_dir / "bioactivity" / "bioactivity_predictions.tsv",
    )
    bgc = json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]
    assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "NRP"
    assert bgc["bioactivity_properties"]["molecular_weight"] == 146.15


def test_runner_file_names_are_the_snakemake_rule_paths():
    """One set of Step 2-4 names: every file the runner writes is a path the Snakemake rules declare."""
    rules = "".join(
        p.read_text(encoding="utf-8")
        for p in (Path(__file__).resolve().parent.parent / "workflow" / "rules").glob("step_0[234]_*.smk")
    )
    for rel in (
        pipeline_runner.STEP2_PREDICTIONS_JSON,
        pipeline_runner.STEP3_CLASSIFICATION_JSON,
        pipeline_runner.STEP3_CLASSIFICATION_TSV,
        pipeline_runner.STEP4_BIOACTIVITY_JSON,
        pipeline_runner.STEP4_BIOACTIVITY_TSV,
    ):
        assert f'"results/{{sample}}/{rel.as_posix()}"' in rules, rel
