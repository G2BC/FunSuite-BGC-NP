"""Unit tests for the web worker ``run_pipeline_worker``.

The worker must fail the job when consolidation fails, and must only carry the
consolidated JSON this job wrote into Steps 2-4: never an older run's dataset for
the same sample, nor another sample's newer one. Its Step 2-4 files carry the names
the CLI and the Snakemake rules write (T84). Step 2 runs as ``funsuite structure``
with the interpreter of ``FUNSUITE_RAICHU_ENV``, pre-flighted with that interpreter,
and Steps 3 and 4 read the Step 2 and Step 3 reports, as the CLI and Snakemake do (T87).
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
REAL_PREFLIGHT = pipeline_runner._preflight
REAL_STREAM_COMMAND = pipeline_runner.JobPipelineReporter.stream_command

#: A Step 2 report as `funsuite structure` writes it: three BGCs, two routed to Tier A (one
#: NRPS whose three A domains are two Stachelhaus-NN tries and one antiSMASH call, one RiPP the
#: hunter searched without a core peptide), one bypassed; RAIChU drew one structure, BGC-MAP
#: scored it.
STEP2_REPORT = {
    "sample_id": SAMPLE,
    "created_at": "2026-09-28T00:00:00+00:00",
    "total_bgcs": 3,
    "tier_a_eligible_count": 2,
    "tier_a_bypassed_count": 1,
    "predictions": [
        {
            "bgc_id": "BGC_1",
            "consensus_class": "NRPS",
            "status": "Eligible - Processed",
            "a_domains": [
                {"domain_id": "A1", "locus_tag": "g1", "tool": "Stachelhaus-NN", "predicted_substrate": "Val"},
                {"domain_id": "A2", "locus_tag": "g1", "tool": "Stachelhaus-NN", "predicted_substrate": None},
                {"domain_id": "A3", "locus_tag": "g1", "tool": "antiSMASH_NRPSPredictor", "predicted_substrate": "Leu"},
                {"domain_id": "AT1", "locus_tag": "g2", "domain_type": "AT", "tool": "antiSMASH_PKSPredictor"},
            ],
            "predicted_structure_smiles": "CC(C)C(N)C(=O)O",
            "raichu_product_svg": "/r/BGC_1_raichu_product.svg",
            "bgc_map_match_score": 0.42,
            "metadata": {"engine": "ensemble"},
        },
        {"bgc_id": "BGC_2", "consensus_class": "RiPP", "status": "Eligible - RiPP", "metadata": {"engine": "ripp_hunter_raichu"}},
        {"bgc_id": "BGC_3", "consensus_class": "terpene", "tractability_tier": "Bypassed", "status": "Bypassed"},
    ],
    "metadata": {"bgc_map_scored": 1, "bgc_map_skipped": False, "bgc_map_warnings": []},
}


class Step2Reached(Exception):
    """Raised by the Step 2 stub: the worker accepted a Step 1 dataset."""


class Step3Reached(Exception):
    """Raised by the Step 3 stub: Step 2 completed."""


def _step2_preflight_only(jm, jid, rep, step, tools, python=None, hint=None):
    """The real pre-flight for Step 2 only (Step 1 would check this host's mining tools)."""
    if step == 2:
        REAL_PREFLIGHT(jm, jid, rep, step, tools, python=python, hint=hint)


def _fake_raichu_env(root: Path, *, exit_code: int = 0) -> Path:
    """A stand-in for conda env funsuite-raichu: its ``bin/python`` answers the health probe
    (every tool ready) and, run as ``-m funsuite_bgc_np.cli structure``, records its argv and
    environment, prints two lines and writes :data:`STEP2_REPORT` to ``--output`` (or fails)."""
    prefix = root / "funsuite-raichu"
    (prefix / "bin").mkdir(parents=True)
    run = (
        'echo "Traceback (most recent call last):"\necho "RuntimeError: boom"\nexit ' + str(exit_code)
        if exit_code
        else 'mkdir -p "$(dirname "$out")"\ncat > "$out" <<\'JSON\'\n' + json.dumps(STEP2_REPORT) + "\nJSON"
    )
    script = prefix / "bin" / "python"
    script.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then\n'
        "  shift 2\n"
        '  for tool in "$@"; do echo "FUNSUITE_HEALTH {\\"name\\": \\"$tool\\", \\"ready\\": true, \\"errors\\": []}"; done\n'
        "  exit 0\n"
        "fi\n"
        f'printf "%s\\n" "$@" > "{prefix}/argv.txt"\n'
        f'env > "{prefix}/env.txt"\n'
        'out=""\n'
        'while [ $# -gt 0 ]; do\n  [ "$1" = "--output" ] && out="$2"\n  shift\ndone\n'
        'echo "stand-in structure: evaluating the Tractability Gate"\n'
        f"{run}\n"
        'echo "stand-in structure: report written"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    return prefix


@pytest.fixture
def worker(tmp_path, monkeypatch):
    """A job ready to run, with an older dataset of this sample and another sample's."""
    monkeypatch.chdir(tmp_path)  # JobPipelineReporter writes logs/ under the cwd
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda *args, **kwargs: None)

    def fake_antismash_run(self, genome, output_dir, **kwargs):
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        return out

    def step2_stub(self, command, **kwargs):
        raise Step2Reached("Step 2 started")

    monkeypatch.setattr(AntiSMASHTool, "run", fake_antismash_run)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", step2_stub)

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
    final enrichment reads them back into the consolidated JSON. Step 3 reads the Step 2 report
    and Step 4 the Step 3 report, as the CLI and Snakemake chain them: the consolidated JSON
    holds no Step 2 SMILES before that enrichment (T87)."""
    run, results = worker
    sample_dir = results / SAMPLE

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(
            json.dumps({"sample_id": SAMPLE, "bgcs": [{"consolidated_id": "BGC_1"}], "metadata": {}})
        )

    def step2(self, command, **kwargs):
        out = Path(command[command.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(STEP2_REPORT))

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", step2)
    written: dict[int, tuple[Path, Path, Path]] = {}

    def stub(step, key, record, report):
        class Stub:
            def process_sample(self, input_path, output_path, **kwargs):
                written[step] = (Path(input_path), Path(output_path), Path(kwargs["output_tsv"]))
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text(json.dumps({key: [record]}))
                return report

        return Stub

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
    step2_json = sample_dir / "structures" / "step2_predictions.json"
    step3_json = sample_dir / "classification" / "step3_classification.json"
    assert written[3] == (step2_json, step3_json, sample_dir / "classification" / "chemical_classification.tsv")
    assert written[4] == (
        step3_json,
        sample_dir / "bioactivity" / "step4_bioactivity.json",
        sample_dir / "bioactivity" / "bioactivity_predictions.tsv",
    )
    bgc = json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]
    assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(C)C(N)C(=O)O"
    assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "NRP"
    assert bgc["bioactivity_properties"]["molecular_weight"] == 146.15


@pytest.fixture
def step2_job(worker, monkeypatch):
    """A job whose Step 1 writes a dataset and whose Step 3 stops the run: Step 2 runs for real,
    against the environment ``FUNSUITE_RAICHU_ENV`` names."""
    run, results = worker

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(
            json.dumps({"sample_id": SAMPLE, "bgcs": [{"consolidated_id": "BGC_1"}], "metadata": {}})
        )

    class Step3Stub:
        def process_sample(self, **kwargs):
            raise Step3Reached("Step 3 started")

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    monkeypatch.setattr(pipeline_runner, "_preflight", _step2_preflight_only)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", REAL_STREAM_COMMAND)
    monkeypatch.setattr(pipeline_runner, "Step3ChemicalClassifier", Step3Stub)
    monkeypatch.setenv("PYTHONPATH", "/root-env/only")
    return run, results


def _cards(job) -> dict[str, tuple[str, str, str]]:
    return {
        t: (job.tools[t].status, job.tools[t].log_snippet, job.tools[t].output_artifact)
        for t in pipeline_runner.STEP2_TOOL_CARDS
    }


def test_step2_runs_funsuite_structure_with_the_raichu_env_interpreter(step2_job, tmp_path, monkeypatch):
    run, results = step2_job
    sample_dir = results / SAMPLE
    prefix = _fake_raichu_env(tmp_path)
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(prefix))
    python = prefix.resolve() / "bin" / "python"

    job = run()

    assert job.status == "failed" and job.error_message == "Step 3 started"  # Step 2 completed
    argv = (prefix / "argv.txt").read_text(encoding="utf-8").splitlines()
    log_dir = Path(argv[argv.index("--log-dir") + 1])
    assert argv == [
        "-m", "funsuite_bgc_np.cli", "structure", str(sample_dir / CONSOLIDATED),
        "--output", str(sample_dir / "structures" / "step2_predictions.json"),
        "--output-tsv", str(sample_dir / "structures" / "stachelhaus_nn_predictions.tsv"),
        "--engine", "ensemble",
        "--antismash-dir", str(sample_dir / "antismash"),
        "--svg-dir", str(sample_dir / "structures" / "raichu"),
        "--log-dir", str(log_dir),
    ]
    assert log_dir.name == "step_02_structure_prediction"
    env = dict(line.split("=", 1) for line in (prefix / "env.txt").read_text().splitlines() if "=" in line)
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent)
    assert "PYTHONPATH" not in env and env["PYTHONUNBUFFERED"] == "1"
    # The pre-flight ran with that interpreter, and the output reached the job log line by line.
    assert any(
        "Pre-flight verification (Step 2/4): stachelhaus_nn, raichu, bgc_mac_map" in line and str(python) in line
        for line in job.logs
    )
    assert any(line.endswith("[Step 2] stand-in structure: evaluating the Tractability Gate") for line in job.logs)
    assert any(line.endswith("[Step 2] stand-in structure: report written") for line in job.logs)
    # Every card is counted from the report the subprocess wrote.
    report_json = sample_dir / "structures" / "step2_predictions.json"
    assert _cards(job) == {
        "tractability": ("completed", "2 of 3 BGC(s) routed to Tier A, 1 bypassed", str(report_json)),
        "stachelhaus_nn": (
            "completed",
            (
                "1 of the 2 A domain(s) antiSMASH left unassigned called from the reference table "
                "(3 A domain(s) in Tier A BGCs)"
            ),
            "",
        ),
        "ripp": ("completed", "0 of 1 RiPP BGC(s) searched gave a core peptide hypothesis", ""),
        "raichu": (
            "completed",
            "1 SMILES and 1 product SVG(s) for 2 Tier A BGC(s)",
            str(sample_dir / "structures" / "raichu"),
        ),
        "bgcmap": ("completed", "1 of 1 structure(s) scored", ""),
    }


def test_a_failing_step2_fails_the_job_with_its_output(step2_job, tmp_path, monkeypatch):
    run, _results = step2_job
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, exit_code=2)))

    job = run()

    assert job.status == "failed"
    assert "exited with 2" in job.error_message and "RuntimeError: boom" in job.error_message
    assert {status for status, _, _ in _cards(job).values()} == {"failed"}


def test_step2_preflight_fails_without_the_raichu_interpreter(step2_job, tmp_path, monkeypatch):
    run, _results = step2_job
    empty = tmp_path / "not-an-env"
    empty.mkdir()
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(empty))
    streamed = []
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", lambda *a, **k: streamed.append(a))

    job = run()

    assert job.status == "failed" and streamed == []
    message = job.error_message
    assert f"Tool 'raichu' failed pre-flight verification with {empty.resolve() / 'python'}" in message
    assert "does not exist" in message
    assert f"FUNSUITE_RAICHU_ENV names {empty.resolve()}" in message
    assert "funsuite setup --tools raichu" in message
    assert {status for status, _, _ in _cards(job).values()} == {"pending"}


def test_step2_cards_say_what_did_not_run():
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    report = pipeline_runner.Step2StructureReport.model_validate(
        {
            "sample_id": SAMPLE,
            "created_at": "2026-09-28T00:00:00+00:00",
            "total_bgcs": 1,
            "tier_a_eligible_count": 0,
            "tier_a_bypassed_count": 1,
            "predictions": [{"bgc_id": "B", "consensus_class": "terpene", "tractability_tier": "Bypassed", "status": "Bypassed"}],
            "metadata": {"bgc_map_scored": 0, "bgc_map_skipped": False, "bgc_map_warnings": []},
        }
    )
    pipeline_runner._report_step2_status(jm, "j", report, Path("r.json"), Path("t.tsv"), Path("svg"))
    cards = _cards(jm.get_job("j"))
    assert cards["stachelhaus_nn"][:2] == ("bypassed", "No A domain in a Tier A BGC")
    assert cards["ripp"][0] == "bypassed" and cards["bgcmap"][:2] == ("bypassed", "No RAIChU SMILES to score")
    assert cards["raichu"][:2] == ("completed", "0 SMILES and 0 product SVG(s) for 0 Tier A BGC(s)")


def test_step2_cards_are_the_job_manager_step2_stages():
    """The runner fills exactly the Step 2 cards a job has, and the matcher's card carries its own
    tool id, never the name of the upstream MASPR wrapper (T68)."""
    from funsuite_bgc_np.server.job_manager import ALL_PIPELINE_TOOLS

    step2 = {t["id"]: t["name"] for t in ALL_PIPELINE_TOOLS if t["step"] == 2}
    assert pipeline_runner.STEP2_TOOL_CARDS == ("tractability", "stachelhaus_nn", "ripp", "raichu", "bgcmap")
    assert set(pipeline_runner.STEP2_TOOL_CARDS) == set(step2)
    assert step2["stachelhaus_nn"].startswith("Stachelhaus-NN")
    assert "maspr" not in {t["id"] for t in ALL_PIPELINE_TOOLS}


def test_runner_file_names_are_the_snakemake_rule_paths():
    """One set of Step 2-4 names: every file the runner writes is a path the Snakemake rules declare."""
    rules = "".join(
        p.read_text(encoding="utf-8")
        for p in (Path(__file__).resolve().parent.parent / "workflow" / "rules").glob("step_0[234]_*.smk")
    )
    for rel in (
        pipeline_runner.STEP2_PREDICTIONS_JSON,
        pipeline_runner.STEP2_STACHELHAUS_TSV,
        pipeline_runner.STEP3_CLASSIFICATION_JSON,
        pipeline_runner.STEP3_CLASSIFICATION_TSV,
        pipeline_runner.STEP4_BIOACTIVITY_JSON,
        pipeline_runner.STEP4_BIOACTIVITY_TSV,
    ):
        assert f'"results/{{sample}}/{rel.as_posix()}"' in rules, rel
