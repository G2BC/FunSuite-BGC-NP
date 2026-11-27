"""Unit tests for the web worker ``run_pipeline_worker``.

The worker must fail the job when consolidation fails, and must only carry the
consolidated JSON this job wrote into Chemical Structure, Chemical Classification and Bioactivity & Properties: never an older run's dataset for
the same sample, nor another sample's newer one. Its Chemical Structure, Chemical Classification and Bioactivity & Properties files carry the names
the CLI and the Snakemake rules write (T84). Chemical Structure runs as ``funsuite chemical-structure``
with the interpreter of ``FUNSUITE_RAICHU_ENV``, pre-flighted with that interpreter,
and Chemical Classification and Bioactivity & Properties read the Chemical Structure and Chemical Classification reports, as the CLI and Snakemake do (T87).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from funsuite_bgc_np.icsbgc import ICSBGC_RUN_MANIFEST, ICSBGCTool, icsbgc_run_options
from funsuite_bgc_np.mining import AntiSMASHTool
from funsuite_bgc_np.pipeline_steps import STEP_IDS, step_heading, step_position, step_title
from funsuite_bgc_np.server import JobManager, pipeline_runner

SAMPLE = "NC_007194.1"
JOB_ID = "job-t75"
CONSOLIDATED = Path("consolidated") / "fungi_bgc_consolidated.json"
#: The merged dataset a job writes at its end (T368, board decision 51); `consolidated/` is never written after BGC Mining.
MERGED = Path("merged") / "fungi_bgc_merged.json"
OLD_MTIME = 1_600_000_000  # an earlier run, well before any job starts
REAL_PREFLIGHT = pipeline_runner._preflight
REAL_STREAM_COMMAND = pipeline_runner.JobPipelineReporter.stream_command

#: A Chemical Structure report as `funsuite chemical-structure` writes it: three BGCs, one Assembled (an NRPS whose
#: three A domains are two Stachelhaus-NN tries and one antiSMASH call), one Partial (a RiPP the
#: hunter searched without a core peptide) and one Class only (a terpene); RAIChU drew one
#: structure, BGC-MAP scored it.
CHEMICAL_STRUCTURE_ROUTE_COUNTS = {"A_ASSEMBLE": 1, "A_PARTIAL": 1, "B_HOMOLOGY": 0, "B_CLASS": 1, "REVIEW": 0, "SKIP": 0}
CHEMICAL_STRUCTURE_REPORT = {
    "sample_id": SAMPLE,
    "created_at": "2026-09-28T00:00:00+00:00",
    "total_bgcs": 3,
    "tier_a_eligible_count": 2,
    "tier_a_bypassed_count": 1,
    "route_counts": CHEMICAL_STRUCTURE_ROUTE_COUNTS,
    "predictions": [
        {
            "bgc_id": "BGC_1",
            "consensus_class": "NRPS",
            "structure_route": "A_ASSEMBLE",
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
        {
            "bgc_id": "BGC_2",
            "consensus_class": "RiPP",
            "structure_route": "A_PARTIAL",
            "status": "Eligible - RiPP",
            "metadata": {"engine": "ripp_hunter"},
        },
        {
            "bgc_id": "BGC_3",
            "consensus_class": "terpene",
            "structure_route": "B_CLASS",
            "tractability_tier": "Bypassed",
            "status": "Bypassed",
        },
    ],
    "metadata": {"bgc_map_scored": 1, "bgc_map_skipped": False, "bgc_map_warnings": []},
}


class ChemicalStructureReached(Exception):
    """Raised by the Chemical Structure stub: the worker accepted a BGC Mining dataset."""


class ChemicalClassificationReached(Exception):
    """Raised by the Chemical Classification stub: Chemical Structure completed."""


def _chemical_structure_preflight_only(jm, jid, rep, step, tools, python=None, hint=None):
    """The real pre-flight for Chemical Structure only (BGC Mining would check this host's mining tools)."""
    if step == "chemical_structure":
        REAL_PREFLIGHT(jm, jid, rep, step, tools, python=python, hint=hint)


def _fake_raichu_env(root: Path, *, exit_code: int = 0, hang_pid_file: Path | None = None, wait_for: Path | None = None) -> Path:
    """A stand-in for conda env funsuite-raichu: its ``bin/python`` answers the health probe
    (every tool ready) and, run as ``-m funsuite_bgc_np.cli chemical-structure``, records its argv and
    environment, prints two lines and writes :data:`CHEMICAL_STRUCTURE_REPORT` to ``--output`` (or fails).
    With ``hang_pid_file`` it starts a worker, writes the worker's pid there, prints ``stand-in worker <pid>`` and never
    ends. With ``wait_for`` it waits (at most 10 s) for that file to hold something before it does any of this."""
    prefix = root / "funsuite-raichu"
    (prefix / "bin").mkdir(parents=True)
    if hang_pid_file is not None:
        run = f'sleep 300 &\necho $! > "{hang_pid_file}"\necho "stand-in worker $!"\nwait'
    elif exit_code:
        run = 'echo "Traceback (most recent call last):"\necho "RuntimeError: boom"\nexit ' + str(exit_code)
    else:
        run = (
            'mkdir -p "$(dirname "$out")"\ncat > "$out" <<\'JSON\'\n'
            + json.dumps(CHEMICAL_STRUCTURE_REPORT)
            + "\nJSON\n"
            + 'printf "bgc_id\\tscope\\n" > "$(dirname "$out")/structure_routes.tsv"'  # beside the report, as the CLI writes it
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
        'echo "stand-in structure: routing the core enzymes"\n'
        + (f'n=0; while [ ! -s "{wait_for}" ] && [ $n -lt 200 ]; do sleep 0.05; n=$((n+1)); done\n' if wait_for else "")
        + f"{run}\n"
        'echo "stand-in structure: report written"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    return prefix


#: A BGC Annotate report as `funsuite bgc-annotate` writes it while no annotator is built (T265): status
#: `no_annotator_run`, no tool run, no summary.
NO_ANNOTATOR_REPORT = {
    "sample_id": SAMPLE,
    "created_at": "2026-10-19T00:00:00+00:00",
    "status": "no_annotator_run",
    "vocabulary_version": "1.0.0",
    "metadata": {"scope": {"bgcs": 1, "genes": 0, "distinct_sequence_keys": 0}},
}


def _bgc_annotate_writes_its_report(self, command, **kwargs):
    """Stand-in for the `funsuite bgc-annotate` subprocess of a web job (T266): writes :data:`NO_ANNOTATOR_REPORT`."""
    out = Path(command[command.index("--output") + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(NO_ANNOTATOR_REPORT), encoding="utf-8")


def _streams(chemical_structure, bgc_annotate=_bgc_annotate_writes_its_report):
    """A `JobPipelineReporter.stream_command` for the two subprocesses a web job starts after BGC Mining (T266): the
    `funsuite bgc-annotate` call goes to ``bgc_annotate``, any other (`funsuite chemical-structure`) to
    ``chemical_structure``. They run at the same time, in two threads."""

    def stream(self, command, **kwargs):
        if "bgc-annotate" in [str(part) for part in command]:
            return bgc_annotate(self, command, **kwargs)
        return chemical_structure(self, command, **kwargs)

    return stream


@pytest.fixture
def worker(tmp_path, monkeypatch):
    """A job ready to run, with an older dataset of this sample and another sample's."""
    monkeypatch.chdir(tmp_path)  # the server's working directory: a job leaves no logs/ here (T129)
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda *args, **kwargs: None)

    def fake_antismash_run(self, genome, output_dir, **kwargs):
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        return out

    def chemical_structure_stub(self, command, **kwargs):
        raise ChemicalStructureReached("Chemical Structure started")

    monkeypatch.setattr(AntiSMASHTool, "run", fake_antismash_run)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", _streams(chemical_structure_stub))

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

    def run(**overrides):
        # PARAS is on by default (T453); these jobs are about the other tools, so the fixture turns it off unless a test asks for it
        options = {"tools": "antismash", "cpus": 1, "paras": False, **overrides}
        pipeline_runner.run_pipeline_worker(
            job_id=JOB_ID,
            sample_name=SAMPLE,
            input_folder=upload,
            output_root=results,
            job_manager=jm,
            **options,
        )
        return jm.get_job(JOB_ID)

    return run, results


@pytest.mark.parametrize(
    ("host", "verified", "left_out"),
    [
        (None, [], ["effectorp", "funvfpred"]),
        ("unknown", [], ["effectorp", "funvfpred"]),
        ("plant", ["effectorp"], ["funvfpred"]),
        ("animal", ["funvfpred"], ["effectorp"]),
        ("both", ["effectorp", "funvfpred"], []),
    ],
)
def test_a_jobs_host_context_decides_which_host_gated_classifier_the_pre_flight_verifies(worker, monkeypatch, host, verified, left_out):
    """T683 (decision 79): the web job asks the one function the CLI and the Snakemake gate ask, with its own host context; a classifier that does not run under it is not
    verified and the log says so, so a job that declares no host needs neither EffectorP nor FunVFPred installed."""
    run, _results = worker
    checked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools))))
    job = run(**({} if host is None else {"host_context": host}))
    annotate = [tools for step, tools in checked if step == "bgc_annotate"]
    assert len(annotate) == 1
    assert [tool for tool in annotate[0] if tool in ("effectorp", "funvfpred")] == verified
    log = "\n".join(job.logs)
    for tool in left_out:
        assert f"{tool}: not verified, " in log and "does not run: host context" in log
    for tool in verified:
        assert f"{tool}: not verified" not in log


def test_the_log_does_not_say_the_preflight_passed_before_it_ran(worker, monkeypatch):
    """A job whose BGC Mining pre-flight refuses used to log "All pre-flight checks passed" first."""
    run, _results = worker

    def refuse(jm, jid, reporter, step, tools, **kwargs):
        jm.append_log(jid, f"Pre-flight verification ({step_position(step)}): {', '.join(tools)}")
        raise RuntimeError("Tool 'antismash' failed pre-flight verification: FUNSUITE_ANTISMASH_ENV is not set")

    monkeypatch.setattr(pipeline_runner, "_preflight", refuse)
    job = run()
    log = "\n".join(job.logs)
    assert job.status == "failed" and "failed pre-flight verification" in job.error_message
    assert "Pre-flight verification (Step 1/5)" in log
    assert "All pre-flight checks passed" not in log


def test_the_log_says_the_preflight_passed_after_it_ran_and_before_the_first_tool(worker, monkeypatch):
    run, _results = worker
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: jm.append_log(jid, "checked"))
    job = run()
    log = "\n".join(job.logs)
    assert log.count("All pre-flight checks passed") == 1
    assert log.index("checked") < log.index("All pre-flight checks passed") < log.index("Started Tool")


@pytest.mark.parametrize(
    ("options", "searches"),
    [
        ({}, ["mibig_blast", "bigscape"]),  # the default run: both searches, CoreFinder not asked for
        ({"skip_mibig_blast": True}, ["bigscape"]),
        ({"skip_bigscape": True}, ["mibig_blast"]),
        ({"skip_mibig_blast": True, "skip_bigscape": True}, []),
        ({"skip_corefinder": False}, ["mibig_blast", "bigscape", "corefinder"]),
    ],
)
def test_the_bgc_mining_preflight_verifies_the_searches_the_consolidation_makes(worker, monkeypatch, options, searches):
    """T118: the web runner lists the mining tools, `consolidate` and the searches from the shared
    helper (the one `funsuite consolidate`, `funsuite bgc-mining` and the Snakemake gate read); a skipped
    search is not verified."""
    from funsuite_bgc_np.setup_tools import required_tools_for_consolidation

    run, _results = worker
    asked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: asked.append((step, list(tools))))

    def stop(sample_dir, **kwargs):
        raise RuntimeError("stopped at the consolidation")

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", stop)
    run(**options)
    assert asked[0] == ("bgc_mining", ["antismash", "consolidate", *searches])
    assert searches == required_tools_for_consolidation(
        skip_mibig_blast=options.get("skip_mibig_blast", False),
        skip_bigscape=options.get("skip_bigscape", False),
        run_corefinder=not options.get("skip_corefinder", True),
    )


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
    assert job.error_message == "Chemical Structure started"


def _run_steps_3_and_4(
    worker,
    monkeypatch,
    bioactivity_properties_report,
    chemical_classification_report=None,
    *,
    chemical_structure_report=None,
    corrupt=None,
    bgc_annotate=_bgc_annotate_writes_its_report,
    hooks=None,
    **options,
):
    """Run a job through Chemical Classification and Bioactivity & Properties with stub classifier and predictor (BGC Mining and Chemical Structure stubbed).

    Returns ``(job, sample_dir, written, constructed, called)``: what each step read and wrote,
    the keyword arguments it was constructed with and the ones ``process_sample`` got.
    ``chemical_classification_report`` is what the stub classifier returns (default: a report of no BGC);
    ``chemical_structure_report`` is what the Chemical Structure stub writes (default: :data:`CHEMICAL_STRUCTURE_REPORT`); ``corrupt``
    maps a step (3 or 4) to the text its stub writes to its output file in place of the records; ``bgc_annotate`` stands
    in for the `funsuite bgc-annotate` subprocess that runs beside Chemical Structure (T266); ``hooks`` maps
    ``"chemical_structure"`` (called as the stub is: the reporter, the command, the keyword arguments) and a step (3 or 4)
    to what its stub calls first.
    """
    hooks = hooks or {}
    run, results = worker
    sample_dir = results / SAMPLE

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(
            json.dumps({"sample_id": SAMPLE, "bgcs": [{"consolidated_id": "BGC_1"}], "metadata": {}})
        )

    def chemical_structure(self, command, **kwargs):
        if "chemical_structure" in hooks:
            hooks["chemical_structure"](self, command, **kwargs)
        out = Path(command[command.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(chemical_structure_report or CHEMICAL_STRUCTURE_REPORT))

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", _streams(chemical_structure, bgc_annotate))
    written: dict[int, tuple[Path, Path, Path]] = {}
    constructed: dict[int, dict] = {}
    called: dict[Any, Any] = {}

    def join(joined_dir, **_kwargs):
        """T602: the join of Chemical Structure and BGC Annotate (its own tests are tests/test_curated_join.py); here only that it ran, on this sample."""
        from funsuite_bgc_np.consolidation.models import StructureOfRecordReport

        called["join"] = Path(joined_dir)
        return StructureOfRecordReport(
            sample_id=SAMPLE, created_at="t", structure_report_sha256="a", annotate_report_sha256="b", counts={"predicted": 1}, benchmark={"rows": 0},
            rule_version="1", method="funsuite-heuristic:structure-of-record",
        )

    monkeypatch.setattr(pipeline_runner, "run_curated_join", join)

    def stub(step, key, record, report):
        class Stub:
            def __init__(self, **kwargs):
                constructed[step] = kwargs

            def process_sample(self, input_path, output_path, **kwargs):
                if step in hooks:
                    hooks[step]()
                called[step] = kwargs
                written[step] = (Path(input_path), Path(output_path), Path(kwargs["output_tsv"]))
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text((corrupt or {}).get(step) or json.dumps({key: [record]}))
                if isinstance(report, Exception):
                    raise report
                if isinstance(report, SimpleNamespace) and not hasattr(report, "step_status"):
                    report.step_status = None  # T452: a stand-in report records no level, as a report written before it
                return report

        return Stub

    monkeypatch.setattr(pipeline_runner, "ChemicalClassifier", stub(
        3, "classifications", {"bgc_id": "BGC_1", "funsuite_rule_based_class": "NRP"},
        chemical_classification_report or SimpleNamespace(classifications=[], metadata={}),
    ))
    monkeypatch.setattr(pipeline_runner, "BioactivityPropertiesPredictor", stub(
        4, "predictions", {"bgc_id": "BGC_1", "molecular_weight": 146.15}, bioactivity_properties_report,
    ))
    return run(**options), sample_dir, written, constructed, called


def test_steps_3_and_4_write_and_enrich_from_the_output_contract_names(worker, monkeypatch):
    """The web runner writes `funsuite chemical-classification` / `funsuite bioactivity-properties`'s file names and the
    final enrichment reads them back into the consolidated JSON. Chemical Classification reads the Chemical Structure report
    and Bioactivity & Properties the Chemical Classification report, as the CLI and Snakemake chain them: the consolidated JSON
    holds no Chemical Structure SMILES before that enrichment (T87)."""
    job, sample_dir, written, constructed, called = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={})
    )

    assert job.status == "completed", job.error_message
    chemical_structure_json = sample_dir / "chemical_structure" / "chemical_structure.json"
    chemical_classification_json = sample_dir / "chemical_classification" / "chemical_classification.json"
    assert written[3] == (chemical_structure_json, chemical_classification_json, sample_dir / "chemical_classification" / "chemical_classification.tsv")
    assert written[4] == (
        chemical_classification_json,
        sample_dir / "bioactivity_properties" / "bioactivity_properties.json",
        sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv",
    )
    # Deep-PK is opt-in (decision 15, T95): a job that did not tick the launcher's box builds Bioactivity & Properties
    # with it off, so nothing leaves the machine. The job's cpus reach the classifier and the
    # predictor (T100): their BGC-MAC/CHAMOIS and ADMET-AI runs use that many threads.
    assert constructed[4] == {"deeppk": False, "cpus": 1}
    assert constructed[3] == {"cpus": 1}
    # Nor CHAMOIS (opt-in, decision 15, T101): a job that did not tick its box runs Chemical Classification without it.
    assert called[3]["chamois"] is False
    bgc = json.loads((sample_dir / MERGED).read_text())["bgcs"][0]
    assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(C)C(N)C(=O)O"
    assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "NRP"
    assert bgc["bioactivity_properties"]["molecular_weight"] == 146.15
    # BGC Mining's report is not written again (T368): it holds the thresholds record and no later step's payload
    assert not {"structure_prediction", "chemical_classification", "bioactivity_properties"} & set(
        json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]
    )
    assert job.results_path == str(sample_dir / MERGED)


def test_a_job_writes_its_dataset_twice_the_thresholds_after_bgc_mining_and_the_merged_one_at_the_end(worker, monkeypatch):
    """T151: opening a sample no longer writes the dataset (the server merges in memory), so the web
    job's two writes of it are the only ones: the thresholds record right after BGC Mining (T126) into the
    consolidated report, before any later step's payload exists, and (T368, board decision 51) the one final
    write, to the merged dataset beside it (`merged/fungi_bgc_merged.json`: `funsuite merge-reports` and the Snakemake
    rule write the same file), which embeds the other steps and keeps that record. `consolidated/` is not written again."""
    writes: list[tuple[Path, dict]] = []
    real = pipeline_runner._write_json_atomic

    def spy(path, data):
        writes.append((Path(path), json.loads(json.dumps(data))))
        return real(path, data)

    monkeypatch.setattr(pipeline_runner, "_write_json_atomic", spy)
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "completed", job.error_message
    assert [path for path, _ in writes] == [sample_dir / CONSOLIDATED, sample_dir / MERGED]
    after_bgc_mining, final = (data for _, data in writes)
    assert "parameters" in after_bgc_mining["metadata"]
    assert not {"structure_prediction", "chemical_classification", "bioactivity_properties"} & set(after_bgc_mining["bgcs"][0])
    assert {"structure_prediction", "chemical_classification", "bioactivity_properties"} <= set(final["bgcs"][0])
    assert final["metadata"]["parameters"] == after_bgc_mining["metadata"]["parameters"]


def test_a_jobs_merged_dataset_is_the_file_the_command_writes_for_the_same_tree(worker, monkeypatch, tmp_path):
    """T368 (board decision 51): a web job, `funsuite merge-reports` and the Snakemake rule write one file. The job's tree is merged
    again by the command into another path: the same bytes (one function, `write_merged_dataset`, called by both)."""
    from funsuite_bgc_np.cli import main

    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))
    assert job.status == "completed", job.error_message
    other = tmp_path / "from-the-command.json"
    try:
        main(["merge-reports", str(sample_dir), "-o", str(other), "--log-dir", str(tmp_path / "command-logs")])
    except SystemExit as stop:  # argparse's usage error is the only exit of a run that went wrong
        raise AssertionError(f"funsuite merge-reports refused the job's tree: exit {stop.code}") from stop
    assert other.read_bytes() == (sample_dir / MERGED).read_bytes()


def test_a_genome_with_no_bgc_runs_the_real_steps_3_and_4_and_completes_the_job(worker, monkeypatch):
    """T136: `funsuite chemical-classification` / `bioactivity-properties` now refuse a sample with no report, and the runner
    calls the same `process_sample` methods. A BGC Mining report of no BGC gives a Chemical Structure report of no
    prediction: Chemical Classification and Bioactivity & Properties (the real classes, nothing stubbed but the host checks) read it and the
    Chemical Classification report, write their empty reports and the job still completes, as before."""
    run, results = worker
    sample_dir = results / SAMPLE
    empty_chemical_structure = {
        **CHEMICAL_STRUCTURE_REPORT,
        "total_bgcs": 0,
        "tier_a_eligible_count": 0,
        "tier_a_bypassed_count": 0,
        "route_counts": dict.fromkeys(CHEMICAL_STRUCTURE_ROUTE_COUNTS, 0),
        "predictions": [],
    }

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps({"sample_id": SAMPLE, "bgcs": [], "metadata": {}}))

    def chemical_structure(self, command, **kwargs):
        out = Path(command[command.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(empty_chemical_structure))

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", _streams(chemical_structure))
    # No BGC-MAC run exists to start with no region; the host's readiness is not the test's subject.
    monkeypatch.setattr(
        "funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", lambda: {"ready": True, "errors": []}
    )

    job = run()

    assert job.status == "completed", job.error_message
    chemical_classification = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
    bioactivity_properties = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text())
    assert chemical_classification["total_classified_bgcs"] == 0 and chemical_classification["metadata"]["source_file"].endswith("chemical_structure.json")
    assert bioactivity_properties["total_evaluated_bgcs"] == 0 and bioactivity_properties["metadata"]["source_file"].endswith("chemical_classification.json")


# ------------------------------------------------------------------------------
# A job whose results did not reach the dataset is not "completed" (T116)
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("step", "report", "label"),
    [
        (3, "chemical_classification/chemical_classification.json", "Chemical Classification"),
        (4, "bioactivity_properties/bioactivity_properties.json", "Bioactivity & Properties"),
    ],
)
def test_a_step_output_that_cannot_be_merged_fails_the_job_and_never_says_completed(
    worker, monkeypatch, step, report, label
):
    """Chemical Classification or 4's report exists but is cut: the web app would show that step empty. The job used
    to log a warning to the server log, write the dataset and finish with "All 4 pipeline steps
    completed successfully!"."""
    job, sample_dir, *_ = _run_steps_3_and_4(
        worker,
        monkeypatch,
        SimpleNamespace(predictions=[], metadata={}),
        corrupt={step: '{"classifications": [{"bgc_id": ' if step == 3 else '{"predictions": ['},
    )

    assert job.status == "failed"
    assert job.results_path is None
    assert job.error_message.startswith("The steps of this job ran, but their results did not all reach the dataset")
    assert f"{label} report {sample_dir / report} exists but cannot be merged" in job.error_message
    log = "\n".join(job.logs)
    assert "completed successfully" not in log and "Pipeline successfully completed" not in log
    assert "ERROR: Pipeline execution failed" in log and report in log
    # No half-merged dataset: none is written (BGC Mining's report has no Chemical Structure, Chemical Classification and Bioactivity & Properties data either).
    bgc = json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]
    assert "structure_prediction" not in bgc and "chemical_classification" not in bgc
    assert not (sample_dir / MERGED).exists()
    assert job.warnings == []


def test_a_merge_that_cannot_be_saved_fails_the_job(worker, monkeypatch):
    real_replace = os.replace

    def refuse(src, dst):
        # Only the final merge (the file that holds the other steps' records): the thresholds record
        # of BGC Mining is written through the same call and has its own test.
        if "structure_prediction" not in Path(src).read_text(encoding="utf-8"):
            return real_replace(src, dst)
        raise PermissionError(13, "Permission denied", str(dst))

    monkeypatch.setattr(pipeline_runner.os, "replace", refuse)
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "failed"
    assert f"the merged dataset could not be saved to {sample_dir / MERGED}" in job.error_message
    assert "completed successfully" not in "\n".join(job.logs)


def test_a_dataset_that_cannot_be_read_at_the_final_merge_fails_the_job(worker, monkeypatch):
    real = pipeline_runner.write_merged_dataset

    def cut_then_merge(consolidated_json_path, **kwargs):
        Path(consolidated_json_path).write_text('{"sample_id": "NC_007194.1", "bgcs": [')
        return real(consolidated_json_path, **kwargs)

    monkeypatch.setattr(pipeline_runner, "write_merged_dataset", cut_then_merge)
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "failed"
    assert f"the consolidated dataset {sample_dir / CONSOLIDATED} cannot be read" in job.error_message
    assert "completed successfully" not in "\n".join(job.logs)


def test_a_dataset_bgc_mining_wrote_that_cannot_be_read_fails_the_job_before_chemical_structure(worker, monkeypatch):
    run, results = worker

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text('{"sample_id": "NC_007194.1", "bgcs": [')

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    job = run()

    assert job.status == "failed"
    assert f"BGC Mining wrote a consolidated dataset that cannot be read: {results / SAMPLE / CONSOLIDATED}" in job.error_message
    assert step_heading("bgc_annotate").upper() not in "\n".join(job.logs)  # no step after BGC Mining started


def test_a_diagram_that_cannot_be_read_is_a_job_warning_not_a_failure_and_not_a_clean_success(worker, monkeypatch, tmp_path):
    svg = tmp_path / "results" / SAMPLE / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg"  # inside the tree (T248)
    svg.parent.mkdir(parents=True)
    svg.write_bytes(b"\xff\xfe\x00<svg")  # exists, is not UTF-8
    chemical_structure_report = json.loads(json.dumps(CHEMICAL_STRUCTURE_REPORT))
    chemical_structure_report["predictions"][0]["raichu_product_svg"] = str(svg)

    job, sample_dir, *_ = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_structure_report=chemical_structure_report
    )

    assert job.status == "completed", job.error_message
    assert len(job.warnings) == 1 and str(svg) in job.warnings[0] and "its structure is kept" in job.warnings[0]
    assert job.to_dict()["warnings"] == job.warnings
    log = "\n".join(job.logs)
    assert f"WARNING: {job.warnings[0]}" in log
    assert "Pipeline completed with 1 warning(s)!" in log
    assert "completed successfully" not in log
    assert "Every step of this job ran and its results are in the dataset, with 1 warning(s)" in log
    bgc = json.loads((sample_dir / MERGED).read_text())["bgcs"][0]
    assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(C)C(N)C(=O)O"  # the structure is there
    assert "raichu_svg" not in bgc["structure_prediction"]


def test_run_logs_that_cannot_be_saved_are_a_job_warning_not_only_a_server_log_line(worker, monkeypatch):
    real_write_text = Path.write_text

    def refuse(self, *args, **kwargs):
        if self.name == "pipeline_execution.log":
            raise OSError(28, "disk full")
        return real_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", refuse)
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "completed", job.error_message
    assert len(job.warnings) == 1
    assert job.warnings[0].startswith(f"The run logs could not be saved to {sample_dir / 'logs'}") and "disk full" in job.warnings[0]
    assert "completed successfully" not in "\n".join(job.logs)


def test_a_jobs_logs_are_in_the_sample_from_the_start_and_the_servers_directory_gets_none(worker, monkeypatch, tmp_path):
    """T129: the reporter's run directory is `<results>/<sample>/logs/run-<second>-<pid>` (it was `logs/` of
    the server's working directory, copied into the sample at the end of a finished job), so a job
    that fails keeps its tool logs and the ZIP download, which packs the sample, carries them."""
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "completed", job.error_message
    assert not (tmp_path / "logs").exists()  # the working directory (the fixture's cwd) has no logs/
    (run_dir,) = (sample_dir / "logs").glob("run-*")
    assert (run_dir / "initialization.log").is_file()
    # the tool logs of every step are in the run directory, where the job's own lines point
    step_logs = sorted(path.relative_to(run_dir).parts[0] for path in run_dir.glob("*/tool_*.log"))
    # each step logs in a directory named after its id (T252)
    assert step_logs == sorted(set(step_logs)) and "chemical_structure" in step_logs and set(step_logs) <= set(STEP_IDS)
    saved = (sample_dir / "logs" / "pipeline_execution.log").read_text(encoding="utf-8").split("\n")
    assert saved and job.logs[: len(saved)] == saved  # the job's log up to the moment it is saved
    assert not (sample_dir / "logs" / "tool_logs").exists()  # the end-of-job copy is gone
    assert f"(log: {run_dir}" in "\n".join(job.logs)


def test_a_job_that_fails_before_its_first_tool_still_has_its_logs_in_the_sample(worker, monkeypatch, tmp_path):
    run, results = worker

    def refuse(jm, jid, reporter, step, tools, **kwargs):
        raise RuntimeError("Tool 'antismash' failed pre-flight verification: FUNSUITE_ANTISMASH_ENV is not set")

    monkeypatch.setattr(pipeline_runner, "_preflight", refuse)
    job = run()
    assert job.status == "failed"
    (run_dir,) = (results / SAMPLE / "logs").glob("run-*")
    assert (run_dir / "initialization.log").is_file()
    assert not (tmp_path / "logs").exists()


def test_the_servers_log_dir_variable_moves_the_jobs_tool_logs_but_not_the_zipped_job_log(worker, monkeypatch, tmp_path):
    """`FUNSUITE_LOG_DIR` (or `funsuite view --log-dir`) is the user's explicit choice, so it wins over the
    sample's logs/; the job's own log stays in `<sample>/logs/pipeline_execution.log` for the ZIP."""
    elsewhere = tmp_path / "all-logs"
    monkeypatch.setenv("FUNSUITE_LOG_DIR", str(elsewhere))
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "completed", job.error_message
    (run_dir,) = elsewhere.glob("run-*")
    assert (run_dir / "initialization.log").is_file()
    assert [path.name for path in (sample_dir / "logs").iterdir()] == ["pipeline_execution.log"]
    assert not (tmp_path / "logs").exists()


def test_a_run_directory_that_cannot_be_made_fails_the_job_instead_of_leaving_it_pending(worker, monkeypatch):
    """Two jobs started in the same second share `logs/run-<second>-<pid>`: the reporter raised before
    the try block, the thread died with a traceback on stderr and the job stayed "pending" for ever."""
    run, _results = worker

    def refuse(self, log_root="logs"):
        raise FileExistsError(17, "File exists", "logs/run-20260930T210216Z-1")

    monkeypatch.setattr(pipeline_runner.PipelineReporter, "__init__", refuse)
    job = run()

    assert job.status == "failed"
    assert "File exists" in job.error_message and "run-20260930T210216Z-1" in job.error_message


def test_a_clean_job_has_no_warning_and_says_so(worker, monkeypatch):
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))
    assert job.status == "completed" and job.warnings == []
    assert job.to_dict()["warnings"] == []
    assert "Every step of this job completed successfully!" in "\n".join(job.logs)


def _deeppk_card(job) -> tuple[str, str, str]:
    card = job.tools["deeppk"]
    return card.status, card.log_snippet, card.output_artifact


def test_deeppk_card_is_bypassed_as_not_requested_by_default(worker, monkeypatch):
    """The Deep-PK card exists in every job; unticked, it says nothing was sent (never "pending")."""
    report = SimpleNamespace(
        predictions=[],
        metadata={"deeppk": {"enabled": False, "reason": "not requested (opt-in ...)", "smiles_submitted": 0}},
    )
    job, _sample_dir, _written, constructed, _called = _run_steps_3_and_4(worker, monkeypatch, report)

    assert job.status == "completed", job.error_message
    assert constructed[4]["deeppk"] is False
    status, snippet, artifact = _deeppk_card(job)
    assert status == "bypassed" and snippet.startswith("Not requested") and "no SMILES was sent" in snippet
    assert artifact == ""
    assert not any("Deep-PK was requested" in line for line in job.logs)


def _bgc_annotate_tools() -> list[str]:
    """What a job's BGC Annotate pre-flight verifies: the tools of the default annotators (T316: InterProScan and SMIPS for
    interproscan_ingest, decision 41; DIAMOND's known regulators for transcription_factors)."""
    from funsuite_bgc_np.bgc_annotate import default_annotator_names
    from funsuite_bgc_np.setup_tools import required_tools_for_step

    # a job declares the host `unknown` unless its request names one: the two host-gated classifiers (EffectorP, FunVFPred) are then not verified (T683)
    return required_tools_for_step("bgc_annotate", annotators=default_annotator_names(), host_context="unknown")


def test_deeppk_ticked_runs_bioactivity_properties_with_it_and_reports_what_happened(worker, monkeypatch):
    report = SimpleNamespace(
        predictions=[],
        metadata={
            "deeppk": {
                "enabled": True,
                "smiles_submitted": 3,
                "smiles_predicted": 2,
                "cache_hits": 1,
                "jobs": [{"job_id": "admet_1790618056", "seconds": 127.5, "status": "done"}],
                "failures": [{"smiles": "not-a-smiles", "message": "refused"}],
            }
        },
    )
    checked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools)))
    )
    job, sample_dir, _written, constructed, _called = _run_steps_3_and_4(worker, monkeypatch, report, deeppk=True)

    assert job.status == "completed", job.error_message
    assert constructed[4] == {"deeppk": True, "cpus": 1}
    # Verified offline before BGC Mining starts (not after hours of mining), after BGC Annotate's annotators (InterProScan,
    # SMIPS and the known regulators since T316), and again with the tools of Bioactivity & Properties.
    assert _bgc_annotate_tools()[:2] == ["interproscan", "smips"]
    assert checked[0][0] == "bgc_mining" and checked[1] == ("bgc_annotate", _bgc_annotate_tools()) and checked[2] == ("bioactivity_properties", ["deeppk"])
    assert ("bioactivity_properties", ["bioactivity_properties", "admet_ai", "deeppk"]) in checked
    assert any("Deep-PK was requested" in line and "University of Queensland" in line for line in job.logs)
    status, snippet, artifact = _deeppk_card(job)
    assert status == "completed"
    assert snippet == (
        "2 of 3 SMILES predicted by Deep-PK, 1 cached, job admet_1790618056 in 128 s; "
        "1 refused by the service (metadata.deeppk.failures)"
    )
    # The artifact is the file the runner really wrote: the Bioactivity & Properties report that holds the answers.
    assert artifact == str(sample_dir / "bioactivity_properties" / "bioactivity_properties.json")
    assert Path(artifact).is_file()


def test_deeppk_card_says_when_every_answer_came_from_the_cache(worker, monkeypatch):
    report = SimpleNamespace(
        predictions=[],
        metadata={"deeppk": {"enabled": True, "smiles_submitted": 2, "smiles_predicted": 2, "cache_hits": 2, "jobs": [], "failures": []}},
    )
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, report, deeppk=True)

    status, snippet, _artifact = _deeppk_card(job)
    assert status == "completed"
    assert snippet == "2 of 2 SMILES predicted by Deep-PK, 2 cached, no request sent: every answer came from the cache"


def test_deeppk_ticked_without_smiles_sends_nothing_and_says_so(worker, monkeypatch):
    report = SimpleNamespace(
        predictions=[], metadata={"deeppk": {"enabled": True, "smiles_submitted": 0, "reason": "no predicted SMILES to submit"}}
    )
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, report, deeppk=True)

    assert job.status == "completed", job.error_message
    status, snippet, _artifact = _deeppk_card(job)
    assert status == "bypassed" and "No predicted SMILES" in snippet and "nothing was sent" in snippet


DEEPPK_DOWN = (
    "Deep-PK at https://biosig.lab.uq.edu.au/deeppk/api/predict gave no usable answer to the submission "
    "after 3 attempt(s): DeepPKUnavailableError: URLError: offline. Check that the service is up."
)


def test_an_unreachable_deeppk_service_fails_its_card_and_not_the_job(worker, monkeypatch):
    """T433 (decision 53): it failed the card AND the job (the step wrote no report, so PIKAChU and ADMET-AI were lost
    with it). The step now records the failure and writes its report; the card says `failed` with the recorded reason and
    the job completes, as it does when ClassyFire cannot answer."""
    report = SimpleNamespace(
        predictions=[SimpleNamespace(molecular_weight=146.15)],
        metadata={
            "admet_ai": {"enabled": True, "smiles_submitted": 1, "smiles_predicted": 1, "version": "2.0.1"},
            "deeppk": {
                "enabled": True, "smiles_submitted": 1, "smiles_predicted": 0, "cache_hits": 0,
                "jobs": [{"job_id": None, "status": "failed", "seconds": 5.0}],
                "failures": [{"smiles": "NCC(=O)O", "message": DEEPPK_DOWN}], "error": DEEPPK_DOWN,
            },
        },
    )
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, report, deeppk=True)

    assert job.status == "completed", job.error_message
    assert job.error_message is None and job.warnings == []
    status, snippet, artifact = _deeppk_card(job)
    assert status == "failed" and snippet == DEEPPK_DOWN
    assert artifact == str(sample_dir / "bioactivity_properties" / "bioactivity_properties.json")
    # the other tools of the step completed, and its report reached the dataset
    assert job.tools["pikachu"].status == "completed" and job.tools["admet_ai"].status == "completed"
    assert json.loads((sample_dir / MERGED).read_text())["bgcs"][0]["bioactivity_properties"]["molecular_weight"] == 146.15


def test_a_deeppk_failure_after_some_answers_says_what_was_predicted_first(worker, monkeypatch):
    report = SimpleNamespace(
        predictions=[],
        metadata={"deeppk": {"enabled": True, "smiles_submitted": 3, "smiles_predicted": 1, "cache_hits": 1, "jobs": [], "failures": [], "error": DEEPPK_DOWN}},
    )
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, report, deeppk=True)

    assert job.status == "completed", job.error_message
    status, snippet, _artifact = _deeppk_card(job)
    assert status == "failed"
    assert snippet == f"1 of 3 SMILES predicted by Deep-PK (1 cached) before it failed: {DEEPPK_DOWN}"


def _paras_card(job) -> tuple[str, str, str]:
    card = job.tools["paras"]
    return card.status, card.log_snippet, card.output_artifact


#: What `funsuite chemical-structure --paras` writes into the Chemical Structure report (T243), as the PARAS card reads it.
CHEMICAL_STRUCTURE_PARAS_METADATA = {
    "tool": "PARAS",
    "model": "paras",
    "method": "upstream:paras@2.0.2-zenodo-18682178",
    "score_kind": "vote_fraction",
    "proteins_asked": 6,
    "domains_found": 9,
    "domains_joined": 9,
    "domains_not_joined": 1,
    "calls_recorded": 6,
    "driver_runs": 1,
}


def _chemical_structure_commands(monkeypatch) -> list[list[str]]:
    """The `funsuite chemical-structure` commands a job runs (the Chemical Structure stub of `_run_steps_3_and_4` is wrapped)."""
    commands: list[list[str]] = []
    real = pipeline_runner.chemical_structure_command
    monkeypatch.setattr(pipeline_runner, "chemical_structure_command", lambda *a, **k: commands.append(real(*a, **k)) or commands[-1])
    return commands


def test_paras_is_on_by_default_and_turned_off_by_the_launchers_box(worker, monkeypatch):
    """T453, board decision 56: PARAS is ON unless the job says otherwise (the `paras` argument defaults to true, as the HTTP handler's
    default does); a job whose box was unticked passes --no-paras, verifies nothing of it, and its card says so."""
    import inspect

    assert inspect.signature(pipeline_runner.run_pipeline_worker).parameters["paras"].default is True
    assert inspect.signature(pipeline_runner.launch_pipeline_async).parameters["paras"].default is True
    assert inspect.signature(pipeline_runner.chemical_structure_command).parameters["paras"].default is True
    checked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools)))
    )
    commands = _chemical_structure_commands(monkeypatch)
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), paras=False)

    assert job.status == "completed", job.error_message
    assert [flag for flag in commands[0] if flag.startswith("--") and "paras" in flag] == ["--no-paras"]
    assert not any("paras" in tools for _step, tools in checked)
    status, snippet, artifact = _paras_card(job)
    assert (status, snippet, artifact) == ("bypassed", pipeline_runner.PARAS_NOT_REQUESTED, "")
    assert pipeline_runner.job_parameters(**_parameters_options(paras=False))["chemical_structure"]["paras"] == {"requested": False}


def test_paras_ticked_is_verified_before_bgc_mining_passed_to_chemical_structure_and_reported(worker, monkeypatch):
    checked: list[tuple[str, list[str], Any]] = []
    monkeypatch.setattr(
        pipeline_runner,
        "_preflight",
        lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools), kw.get("python"))),
    )
    commands = _chemical_structure_commands(monkeypatch)
    chemical_structure_report = {**CHEMICAL_STRUCTURE_REPORT, "metadata": {**CHEMICAL_STRUCTURE_REPORT.get("metadata", {}), "paras": CHEMICAL_STRUCTURE_PARAS_METADATA}}
    job, sample_dir, *_ = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_structure_report=chemical_structure_report, paras=True
    )

    assert job.status == "completed", job.error_message
    # verified before BGC Mining runs (after BGC Annotate's annotators' tools), with the interpreter Chemical Structure runs
    # in, and again with the Chemical Structure tools
    assert checked[0][0] == "bgc_mining" and checked[1] == ("bgc_annotate", _bgc_annotate_tools(), None)
    assert checked[2][:2] == ("chemical_structure", ["paras"]) and checked[2][2] == pipeline_runner.chemical_structure_python()
    assert any(step == "chemical_structure" and "paras" in tools and len(tools) > 1 for step, tools, _python in checked)
    assert any("PARAS was requested" in line and "nothing sent anywhere" in line for line in job.logs)
    # the standard model only: the web never asks another
    assert commands[0][-3:] == ["--paras", "--paras-model", "paras"]
    status, snippet, artifact = _paras_card(job)
    assert status == "completed"
    assert snippet == (
        "PARAS (paras, vote_fraction): 6 A-domain record(s) carry its call; 6 protein(s) asked in 1 driver run(s), "
        "9 A domain(s) found; 1 could not be joined (metadata.chemical_structure_warnings, stage paras)"
    )
    assert artifact == str(sample_dir / "chemical_structure" / "chemical_structure.json")
    recorded = json.loads((sample_dir / CONSOLIDATED).read_text())["metadata"]["parameters"]["chemical_structure"]["paras"]
    assert recorded == {
        "requested": True,
        "model": "paras",
        "tool": "PARAS",
        "method": "upstream:paras@2.0.2-zenodo-18682178",
        "upstream_version": "2.0.2",
        "model_record": "zenodo-18682178",
        "top_n": 5,
        "score_kind": "vote_fraction",
    }


def test_the_web_job_never_asks_the_all_substrates_model():
    """The all-substrates model (about 7.3 GB of memory) is a `--paras-model` / `chemical_structure.paras.model` choice only (T243)."""
    command = pipeline_runner.chemical_structure_command(Path("/py"), Path("c.json"), Path("out"), Path("logs"), 2, paras=True)
    assert command[command.index("--paras-model") + 1] == pipeline_runner.CHEMICAL_STRUCTURE_PARAS_MODEL == "paras"
    off = pipeline_runner.chemical_structure_command(Path("/py"), Path("c.json"), Path("out"), Path("logs"), 2, paras=False)
    assert "--paras" not in off and "--paras-model" not in off and off[-1] == "--no-paras"
    assert "--no-paras" not in command  # on by default (T453)


def _parameters_options(**overrides):
    return {
        "mining_tools": ALL_MINING_TOOLS,
        "cpus": 4,
        "skip_corefinder": True,
        "skip_bigscape": False,
        "skip_mibig_blast": False,
        "starfish_sketch_merge_bp": pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP,
        "icsbgc_skip_cassis": False,
        "deeppk": False,
        "chamois": False,
        **overrides,
    }


def _chamois_card(job) -> tuple[str, str, str]:
    card = job.tools["chamois"]
    return card.status, card.log_snippet, card.output_artifact


def _chemical_classification_report(**metadata):
    return SimpleNamespace(classifications=[], metadata=metadata)


def test_chamois_card_is_bypassed_as_not_requested_by_default(worker, monkeypatch):
    """The CHAMOIS card exists in every job; unticked, it says nothing ran (never "pending")."""
    report3 = _chemical_classification_report(chamois_skipped=True, chamois=None, chamois_classified=0, chamois_warnings=[])
    checked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools)))
    )
    job, _sample_dir, _written, _constructed, called = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_classification_report=report3
    )

    assert job.status == "completed", job.error_message
    assert called[3]["chamois"] is False
    status, snippet, artifact = _chamois_card(job)
    assert status == "bypassed" and snippet.startswith("Not requested") and "did not run" in snippet
    assert artifact == ""
    assert not any("CHAMOIS was requested" in line for line in job.logs)
    # Chemical Classification verifies its own tools without CHAMOIS, and nothing verifies it before BGC Mining. BGC-MAC is no web tool (decision 55,
    # T455): the job never asks for it, so its assets are not a pre-flight requirement of a web job either.
    assert ("chemical_classification", ["npclassifier", "classyfire"]) in checked
    assert called[3]["bgc_mac"] is False
    assert not any("chamois" in tools for _step, tools in checked)


def test_chamois_ticked_runs_chemical_classification_with_it_and_reports_what_happened(worker, monkeypatch):
    report3 = _chemical_classification_report(
        chamois_skipped=False,
        chamois={"version": "0.2.2", "records_submitted": 2, "records_predicted": 2},
        chamois_classified=3,
        chamois_warnings=[{"stage": "chamois", "bgc_id": "BGC_9", "message": "no region GenBank file located"}],
    )
    checked: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools, **kw: checked.append((step, list(tools)))
    )
    job, sample_dir, _written, constructed, called = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_classification_report=report3, chamois=True
    )

    assert job.status == "completed", job.error_message
    assert called[3]["chamois"] is True and constructed[3] == {"cpus": 1}
    # Verified before BGC Mining starts (not after hours of mining), after BGC Annotate's annotators (none built, T266), and
    # again with the tools of Chemical Classification.
    assert checked[0][0] == "bgc_mining" and checked[1] == ("bgc_annotate", _bgc_annotate_tools()) and checked[2] == ("chemical_classification", ["chamois"])
    assert ("chemical_classification", ["npclassifier", "classyfire", "chamois"]) in checked
    assert called[3]["bgc_mac"] is False
    assert any("CHAMOIS was requested" in line and "nothing is sent anywhere" in line for line in job.logs)
    status, snippet, artifact = _chamois_card(job)
    assert status == "completed"
    assert snippet == "3 BGC(s) predicted from 2 region file(s) by CHAMOIS 0.2.2; 1 miss(es), blocks left null (metadata.chamois_warnings)"
    # The artifact is the file the runner really wrote: the Chemical Classification report whose chamois blocks hold the answers.
    assert artifact == str(sample_dir / "chemical_classification" / "chemical_classification.json")
    assert Path(artifact).is_file()


def test_chamois_card_fails_when_a_requested_run_predicted_nothing(worker, monkeypatch):
    report3 = _chemical_classification_report(
        chamois_skipped=False,
        chamois=None,
        chamois_classified=0,
        chamois_warnings=[
            {"stage": "chamois", "bgc_id": "BGC_1", "message": "no region GenBank file located by its coordinates"},
            {"stage": "chamois", "bgc_id": None, "message": "CHAMOIS run failed: chamois predict exited with code 2"},
        ],
    )
    job, *_ = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_classification_report=report3, chamois=True
    )

    # The rest of the job is not thrown away (BGC-MAC and the REST classes were computed), but the
    # card is loud: it names the run-wide message, not the first per-BGC miss.
    assert job.status == "completed", job.error_message
    status, snippet, _artifact = _chamois_card(job)
    assert status == "failed"
    assert snippet == "Requested, but CHAMOIS predicted no BGC (2 miss(es)): CHAMOIS run failed: chamois predict exited with code 2"


def test_chamois_ticked_with_no_bgc_says_so(worker, monkeypatch):
    report3 = _chemical_classification_report(chamois_skipped=False, chamois=None, chamois_classified=0, chamois_warnings=[])
    job, *_ = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_classification_report=report3, chamois=True
    )

    status, snippet, _artifact = _chamois_card(job)
    assert status == "bypassed" and snippet == "No BGC to classify with CHAMOIS"


@pytest.fixture
def chemical_structure_job(worker, monkeypatch):
    """A job whose BGC Mining writes a dataset and whose Chemical Classification stops the run: Chemical Structure runs for real,
    against the environment ``FUNSUITE_RAICHU_ENV`` names."""
    run, results = worker

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(
            json.dumps({"sample_id": SAMPLE, "bgcs": [{"consolidated_id": "BGC_1"}], "metadata": {}})
        )

    class ChemicalClassificationStub:
        def __init__(self, **kwargs):
            pass

        def process_sample(self, **kwargs):
            raise ChemicalClassificationReached("Chemical Classification started")

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    monkeypatch.setattr(pipeline_runner, "_preflight", _chemical_structure_preflight_only)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", _streams(REAL_STREAM_COMMAND))
    monkeypatch.setattr(pipeline_runner, "ChemicalClassifier", ChemicalClassificationStub)
    monkeypatch.setenv("PYTHONPATH", "/root-env/only")
    return run, results


def _cards(job) -> dict[str, tuple[str, str, str]]:
    return {
        t: (job.tools[t].status, job.tools[t].log_snippet, job.tools[t].output_artifact)
        for t in pipeline_runner.CHEMICAL_STRUCTURE_TOOL_CARDS
    }


def test_chemical_structure_runs_funsuite_chemical_structure_with_the_raichu_env_interpreter(chemical_structure_job, tmp_path, monkeypatch):
    run, results = chemical_structure_job
    sample_dir = results / SAMPLE
    prefix = _fake_raichu_env(tmp_path)
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(prefix))
    python = prefix.resolve() / "bin" / "python"

    job = run()

    assert job.status == "failed" and job.error_message == "Chemical Classification started"  # Chemical Structure completed
    argv = (prefix / "argv.txt").read_text(encoding="utf-8").splitlines()
    log_dir = Path(argv[argv.index("--log-dir") + 1])
    assert argv == [
        "-m", "funsuite_bgc_np.cli", "chemical-structure", str(sample_dir / CONSOLIDATED),
        "--output", str(sample_dir / "chemical_structure" / "chemical_structure.json"),
        "--output-tsv", str(sample_dir / "chemical_structure" / "stachelhaus_nn_predictions.tsv"),
        "--engine", "ensemble",
        "--gene-scope", "core",  # T443 part b: the web job reads the core extent, the default (BGC Annotate keeps the envelope)
        "--antismash-dir", str(sample_dir / "antismash"),
        "--svg-dir", str(sample_dir / "chemical_structure" / "raichu"),
        "--cpus", "1",  # the job's allocation (T100): the `cpus` this job was started with
        "--log-dir", str(log_dir),
        "--no-paras",  # the fixture turns PARAS off (on by default since T453)
    ]
    assert log_dir.name == "chemical_structure"
    env = dict(line.split("=", 1) for line in (prefix / "env.txt").read_text().splitlines() if "=" in line)
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent)
    assert "PYTHONPATH" not in env and env["PYTHONUNBUFFERED"] == "1"
    # The OpenMP/BLAS pools of the Chemical Structure process follow the job's cpus (T100).
    assert env["OMP_NUM_THREADS"] == env["MKL_NUM_THREADS"] == env["OPENBLAS_NUM_THREADS"] == "1"
    # The pre-flight ran with that interpreter, and the output reached the job log line by line.
    assert any(
        "Pre-flight verification (Step 3/5): stachelhaus_nn, raichu, bgc_mac_map" in line and str(python) in line
        for line in job.logs
    )
    assert any(line.endswith("[Chemical Structure] stand-in structure: routing the core enzymes") for line in job.logs)
    assert any(line.endswith("[Chemical Structure] stand-in structure: report written") for line in job.logs)
    # Every card is counted from the report the subprocess wrote.
    report_json = sample_dir / "chemical_structure" / "chemical_structure.json"
    assert _cards(job) == {
        # The routing card says the routes in plain words (decision D3) and names the routes table, which the command passes no path
        # for: `funsuite chemical-structure` writes it beside the report.
        "tractability": (
            "completed",
            "3 BGC(s) routed: 1 Assembled, 1 Partial, 1 Class only; 1 of 3 carry a structure",
            str(sample_dir / "chemical_structure" / "structure_routes.tsv"),
        ),
        "stachelhaus_nn": (
            "completed",
            (
                "1 of the 2 A domain(s) antiSMASH left unassigned called from the reference table "
                "(3 A domain(s) kept in the report)"
            ),
            # The reference-table TSV was not written by this stand-in: the card names the report.
            str(report_json),
        ),
        "ripp": ("completed", "0 of 1 RiPP BGC(s) searched gave a core peptide hypothesis", str(report_json)),
        "raichu": (
            "completed",
            "1 SMILES and 1 product SVG(s) for 1 Assembled BGC(s)",
            str(sample_dir / "chemical_structure" / "raichu"),
        ),
        "bgcmap": ("completed", "1 of 1 structure(s) scored", str(report_json)),
    }
    # The five cards ran as ONE process: none carries a duration of its own (T122); the stage has it.
    assert {job.tools[t].duration for t in pipeline_runner.CHEMICAL_STRUCTURE_TOOL_CARDS} == {""}
    assert {"bgc-mining", "chemical-structure"} <= set(job.stage_durations), "BGC Mining and Chemical Structure finished, so each has its own time"


def test_a_failing_chemical_structure_fails_the_job_with_its_output(chemical_structure_job, tmp_path, monkeypatch):
    run, _results = chemical_structure_job
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, exit_code=2)))

    job = run()

    assert job.status == "failed"
    assert "exited with 2" in job.error_message and "RuntimeError: boom" in job.error_message
    assert {status for status, _, _ in _cards(job).values()} == {"failed"}


def test_a_chemical_structure_past_its_time_limit_fails_the_job_and_stops_its_processes(chemical_structure_job, tmp_path, monkeypatch):
    """T88: `funsuite chemical-structure` is bounded by TOOL_TIMEOUTS_MIN["chemical_structure"]; past it its whole
    process group is killed and the job fails naming the limit, never with a partial report."""
    from funsuite_bgc_np import defaults

    run, _results = chemical_structure_job
    pid_file = tmp_path / "step2-worker.pid"
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, hang_pid_file=pid_file)))
    monkeypatch.setitem(defaults.TOOL_TIMEOUTS_MIN, "chemical_structure", 0.02)

    job = run()

    assert job.status == "failed"
    assert "did not finish within its time limit of 1.2 s" in job.error_message
    assert "timeouts.chemical_structure" in job.error_message
    assert {status for status, _, _ in _cards(job).values()} == {"failed"}
    worker = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(worker, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("the Chemical Structure worker outlived the time limit")


def test_chemical_structure_preflight_fails_without_the_raichu_interpreter(chemical_structure_job, tmp_path, monkeypatch):
    run, _results = chemical_structure_job
    empty = tmp_path / "not-an-env"
    empty.mkdir()
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(empty))
    streamed = []
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", _streams(lambda *a, **k: streamed.append(a)))

    job = run()

    assert job.status == "failed" and streamed == []
    message = job.error_message
    assert f"Tool 'raichu' failed pre-flight verification with {empty.resolve() / 'python'}" in message
    assert "does not exist" in message
    assert f"FUNSUITE_RAICHU_ENV names {empty.resolve()}" in message
    assert "funsuite setup --tools raichu" in message
    assert {status for status, _, _ in _cards(job).values()} == {"pending"}


def test_chemical_structure_cards_say_what_did_not_run():
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    report = pipeline_runner.ChemicalStructureReport.model_validate(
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
    pipeline_runner._report_chemical_structure_status(jm, "j", report, Path("r.json"), Path("t.tsv"), Path("svg"))
    cards = _cards(jm.get_job("j"))
    assert cards["stachelhaus_nn"][:2] == ("bypassed", "No A domain kept in the report")
    assert cards["ripp"][0] == "bypassed" and cards["bgcmap"][:2] == ("bypassed", "No RAIChU SMILES to score")
    assert cards["raichu"][:2] == ("completed", "0 SMILES and 0 product SVG(s) for 0 BGC(s) (no route recorded)")
    assert cards["ripp"][1] == "No RiPP BGC with a region GenBank file reached the hunter"


def test_the_ripp_card_counts_the_hunts_that_had_no_region_genbank():
    """T355: a RiPP BGC the route sent to the hunter with no antiSMASH region has a `ripp-hunter` warning; the bypassed card
    counts it as the completed one does."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    report = pipeline_runner.ChemicalStructureReport.model_validate(
        {
            "sample_id": SAMPLE,
            "created_at": "2026-10-21T00:00:00+00:00",
            "total_bgcs": 1,
            "tier_a_eligible_count": 1,
            "tier_a_bypassed_count": 0,
            "predictions": [
                {
                    "bgc_id": "R",
                    "consensus_class": "RiPP",
                    "status": "ok",
                    "metadata": {"engine": "ensemble", "ripp_hunter_method": "not_computed"},
                }
            ],
            "metadata": {"bgc_map_skipped": True, "bgc_map_warnings": [], "chemical_structure_warnings_by_stage": {"ripp-hunter": 1}},
        }
    )
    pipeline_runner._report_chemical_structure_status(jm, "j", report, Path("r.json"), Path("t.tsv"), Path("svg"))
    assert _cards(jm.get_job("j"))["ripp"][:2] == (
        "bypassed",
        "No RiPP BGC with a region GenBank file reached the hunter; "
        "1 warning(s) in metadata.chemical_structure_warnings (ripp-hunter 1)",
    )


def test_the_routing_card_says_the_routes_in_plain_words_and_names_the_routes_table(tmp_path):
    """T235 (decision D3): the first Chemical Structure card says Assembled / Partial / ... and how many records carry a structure, never
    "Tier A" or a route code; its artifact is `structure_routes.tsv` once the run wrote it, else the report."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    routes = ["A_ASSEMBLE", "A_PARTIAL", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP", "SKIP"]
    counts = {route: routes.count(route) for route in ("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP")}
    predictions = [
        {"bgc_id": f"B{i}", "consensus_class": "x", "status": "x", "structure_route": route,
         **({"predicted_structure_smiles": "NCC(=O)O"} if route == "A_ASSEMBLE" else {})}
        for i, route in enumerate(routes)
    ]
    report = pipeline_runner.ChemicalStructureReport.model_validate(
        {
            "sample_id": SAMPLE, "created_at": "2026-10-09T00:00:00+00:00", "total_bgcs": len(routes),
            "tier_a_eligible_count": 3, "tier_a_bypassed_count": 5, "route_counts": counts, "predictions": predictions,
            "metadata": {"bgc_map_skipped": True, "bgc_map_warnings": []},
        }
    )
    report_json, routes_tsv = tmp_path / "chemical_structure.json", tmp_path / "structure_routes.tsv"
    pipeline_runner._report_chemical_structure_status(jm, "j", report, report_json, Path("t.tsv"), Path("svg"), routes_tsv)
    status, snippet, artifact = _cards(jm.get_job("j"))["tractability"]
    assert status == "completed"
    assert snippet == (
        "8 BGC(s) routed: 1 Assembled, 2 Partial, 1 Homology analog, 1 Class only, 1 Needs review, 2 Skipped; "
        "1 of 8 carry a structure"
    )
    assert "Tier" not in snippet and "bypassed" not in snippet and "A_" not in snippet
    assert artifact == str(report_json)  # the table was not written (a stand-in run): the card names the report
    routes_tsv.write_text("bgc_id\n", encoding="utf-8")
    pipeline_runner._report_chemical_structure_status(jm, "j", report, report_json, Path("t.tsv"), Path("svg"), routes_tsv)
    assert _cards(jm.get_job("j"))["tractability"][2] == str(routes_tsv)
    # the card keeps its id (the runner and the progress page key on it) and says what it is
    from funsuite_bgc_np.server.job_manager import ALL_PIPELINE_TOOLS

    card = next(t for t in ALL_PIPELINE_TOOLS if t["id"] == "tractability")
    assert card["name"] == "Structure routing (FunSuite rule)"
    assert pipeline_runner.CHEMICAL_STRUCTURE_ROUTES_TSV == Path("chemical_structure") / "structure_routes.tsv"


def test_chemical_structure_cards_name_the_partial_structures_and_do_not_count_them_as_scored_or_failed():
    """T113: a wildcard SMILES is flagged and not scored; the BGC-MAP card says so."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")

    def report(**metadata):
        return pipeline_runner.ChemicalStructureReport.model_validate(
            {
                "sample_id": SAMPLE,
                "created_at": "2026-09-30T00:00:00+00:00",
                "total_bgcs": 2,
                "tier_a_eligible_count": 2,
                "tier_a_bypassed_count": 0,
                "predictions": [
                    {"bgc_id": "A", "consensus_class": "NRPS", "status": "ok", "predicted_structure_smiles": "NCC(=O)O"},
                    {"bgc_id": "B", "consensus_class": "T1PKS", "status": "ok", "predicted_structure_smiles": "OC(=O)C[*]"},
                ],
                "metadata": {"bgc_map_skipped": False, "bgc_map_warnings": [], **metadata},
            }
        )

    pipeline_runner._report_chemical_structure_status(
        jm, "j", report(bgc_map_scored=1, raichu_structures_partial=1, bgc_map_withheld=1), Path("r.json"), Path("t.tsv"), Path("svg")
    )
    cards = _cards(jm.get_job("j"))
    assert cards["bgcmap"][:2] == ("completed", "1 of 1 structure(s) scored, 1 partial structure(s) withheld (wildcard atom)")
    assert "1 partial (a wildcard atom for an unassigned module: flagged, not scored)" in cards["raichu"][1]

    pipeline_runner._report_chemical_structure_status(
        jm, "j", report(bgc_map_scored=0, raichu_structures_partial=2, bgc_map_withheld=2), Path("r.json"), Path("t.tsv"), Path("svg")
    )
    assert _cards(jm.get_job("j"))["bgcmap"][:2] == (
        "bypassed",
        "No whole structure to score: 2 partial structure(s) withheld (wildcard atom)",
    )


def test_chemical_structure_cards_count_the_recorded_failures():
    """T115: the RAIChU and RiPP cards say how many failures the report recorded, and RAIChU failing on
    every BGC it was given is a failed card, not a completed one with 0 structures."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")

    def report(predictions, **metadata):
        return pipeline_runner.ChemicalStructureReport.model_validate(
            {
                "sample_id": SAMPLE,
                "created_at": "2026-09-30T00:00:00+00:00",
                "total_bgcs": len(predictions),
                "tier_a_eligible_count": len(predictions),
                "tier_a_bypassed_count": 0,
                "predictions": predictions,
                "metadata": {"bgc_map_skipped": True, "bgc_map_warnings": [], **metadata},
            }
        )

    ripp = {"bgc_id": "R", "consensus_class": "RiPP", "status": "ok", "metadata": {"engine": "ripp_hunter"}}
    drawn = {"bgc_id": "A", "consensus_class": "NRPS", "status": "ok", "predicted_structure_smiles": "NCC(=O)O"}
    pipeline_runner._report_chemical_structure_status(
        jm,
        "j",
        report(
            [drawn, ripp],
            raichu_structures_failed=1,
            chemical_structure_warnings_by_stage={"antismash-json": 1, "raichu-svg": 2, "ripp-hunter": 1},
        ),
        Path("r.json"),
        Path("t.tsv"),
        Path("svg"),
    )
    cards = _cards(jm.get_job("j"))
    assert cards["raichu"][0] == "completed"  # one structure was drawn
    assert "; RAIChU failed on 1 BGC(s)" in cards["raichu"][1]
    assert "3 warning(s) in metadata.chemical_structure_warnings (antismash-json 1, raichu-svg 2)" in cards["raichu"][1]
    assert cards["ripp"][:2] == (
        "completed",
        "0 of 1 RiPP BGC(s) searched gave a core peptide hypothesis; 1 warning(s) in metadata.chemical_structure_warnings (ripp-hunter 1)",
    )

    failed = {"bgc_id": "B", "consensus_class": "NRPS", "status": "ok", "raichu_details": {"error": "RuntimeError: boom"}}
    pipeline_runner._report_chemical_structure_status(
        jm, "j", report([failed], raichu_structures_failed=1), Path("r.json"), Path("t.tsv"), Path("svg")
    )
    assert _cards(jm.get_job("j"))["raichu"][:2] == (
        "failed",
        "0 SMILES and 0 product SVG(s) for 1 BGC(s) (no route recorded); RAIChU failed on 1 BGC(s)",
    )


def test_chemical_classification_and_bioactivity_properties_cards_say_a_fragment_was_withheld_and_nothing_was_sent():
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    meta3 = {
        "npclassifier_unique_smiles": 0, "npclassifier_withheld": 2, "npclassifier_warnings": [],
        "classyfire_unique_smiles": 3, "classyfire_classified": 3, "classyfire_withheld": 1, "classyfire_warnings": [],
    }
    pipeline_runner._report_npclassifier_status(jm, "j", meta3)
    pipeline_runner._report_classyfire_status(jm, "j", meta3)
    meta4 = {
        "admet_ai": {"enabled": True, "smiles_submitted": 0},
        "admet_ai_withheld": 2,
        "deeppk": {"enabled": True, "smiles_submitted": 0},
        "deeppk_withheld": 2,
    }
    pipeline_runner._report_admet_ai_status(jm, "j", meta4)
    pipeline_runner._report_deeppk_status(jm, "j", meta4, Path("s4.json"))
    tools = jm.get_job("j").tools
    assert (tools["npclassifier"].status, tools["npclassifier"].log_snippet) == (
        "bypassed",
        "No whole predicted SMILES to classify: 2 partial structure(s) withheld (wildcard atom, not classified)",
    )
    assert tools["classyfire"].status == "completed"
    assert tools["classyfire"].log_snippet.endswith(", 1 partial structure(s) withheld (wildcard atom, nothing sent)")
    assert tools["admet_ai"].status == "bypassed" and "2 partial structure(s) withheld (wildcard atom)" in tools["admet_ai"].log_snippet
    assert tools["deeppk"].status == "bypassed"
    assert "nothing was sent" in tools["deeppk"].log_snippet and "2 partial structure(s) withheld" in tools["deeppk"].log_snippet


def test_the_classyfire_card_says_how_many_classes_are_of_the_compound_without_stereochemistry():
    """T462: the card quotes the report's count; a run with none says nothing more than before."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    base = {"classyfire_unique_smiles": 4, "classyfire_classified": 2, "classyfire_warnings": [{"message": "no entity"}] * 2}
    pipeline_runner._report_classyfire_status(jm, "j", {**base, "classyfire_stereo_free": 2})
    card = jm.get_job("j").tools["classyfire"]
    assert card.status == "completed"
    assert card.log_snippet.startswith("2 BGC(s) classified (2 of them the class of the compound without stereochemistry), 2 SMILES unclassified/failed")
    pipeline_runner._report_classyfire_status(jm, "j", {**base, "classyfire_stereo_free": 0})
    assert "without stereochemistry" not in jm.get_job("j").tools["classyfire"].log_snippet
    pipeline_runner._report_classyfire_status(jm, "j", base)  # a report with no count (older)
    assert jm.get_job("j").tools["classyfire"].log_snippet.startswith("2 BGC(s) classified, 2 SMILES")


def test_chemical_structure_cards_are_the_job_manager_chemical_structure_stages():
    """The runner fills exactly the Chemical Structure cards a job has, and the matcher's card carries its own
    tool id, never the name of the upstream MASPR wrapper (T68)."""
    from funsuite_bgc_np.server.job_manager import ALL_PIPELINE_TOOLS

    chemical_structure = {t["id"]: t["name"] for t in ALL_PIPELINE_TOOLS if t["stage"] == "chemical-structure"}
    assert pipeline_runner.CHEMICAL_STRUCTURE_TOOL_CARDS == ("tractability", "stachelhaus_nn", "ripp", "raichu", "bgcmap")
    # The opt-in PARAS card (T243) is the one Chemical Structure card the runner fills only when the job asked for PARAS.
    assert pipeline_runner.CHEMICAL_STRUCTURE_PARAS_CARD == "paras"
    assert {*pipeline_runner.CHEMICAL_STRUCTURE_TOOL_CARDS, pipeline_runner.CHEMICAL_STRUCTURE_PARAS_CARD} == set(chemical_structure)
    assert chemical_structure["stachelhaus_nn"].startswith("Stachelhaus-NN")
    assert "maspr" not in {t["id"] for t in ALL_PIPELINE_TOOLS}


def test_every_card_that_ran_names_a_file_or_folder_the_runner_wrote():
    """T122: the artifact of a finished card is a real path (the stage's report, or the tool's own
    output), never an invented name. The Chemical Classification and 4 cards that call one in-process step all
    point at that step's report; bypassed cards name nothing."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    chemical_classification, bioactivity_properties = Path("results/S/chemical_classification/chemical_classification.json"), Path("results/S/bioactivity_properties/step4.json")
    meta3 = {
        "npclassifier_unique_smiles": 2, "npclassifier_classified": 2, "npclassifier_warnings": [],
        "classyfire_unique_smiles": 2, "classyfire_classified": 0, "classyfire_warnings": [{"x": 1}],
    }
    pipeline_runner._report_npclassifier_status(jm, "j", meta3, chemical_classification)
    pipeline_runner._report_classyfire_status(jm, "j", meta3, chemical_classification)
    pipeline_runner._report_admet_ai_status(
        jm, "j", {"admet_ai": {"enabled": True, "smiles_submitted": 2, "smiles_predicted": 2, "version": "2.0"}}, bioactivity_properties
    )
    tools = jm.get_job("j").tools
    assert (tools["npclassifier"].status, tools["npclassifier"].output_artifact) == ("completed", str(chemical_classification))
    assert (tools["classyfire"].status, tools["classyfire"].output_artifact) == ("failed", str(chemical_classification))
    # ADMET-AI's own CSV when the report names one, else the report that holds the profiles.
    assert tools["admet_ai"].output_artifact == str(bioactivity_properties)
    pipeline_runner._report_admet_ai_status(
        jm,
        "j",
        {"admet_ai": {"enabled": True, "smiles_submitted": 1, "smiles_predicted": 1, "output_csv": "bio/admet_ai/p.csv"}},
        bioactivity_properties,
    )
    assert tools["admet_ai"].output_artifact == "bio/admet_ai/p.csv"
    # A card of a tool that did not run has no artifact.
    pipeline_runner._report_npclassifier_status(jm, "j", {"npclassifier_skipped": True}, chemical_classification)
    assert jm.get_job("j").tools["npclassifier"].status == "bypassed"


def test_cards_of_what_the_job_will_not_run_are_bypassed_before_bgc_mining_starts(worker, monkeypatch):
    """T122: a card of a tool that is not selected, a skipped search or an opt-in tool that was not
    asked for says so from the start, instead of waiting as "pending" for the end of its stage; the
    tool that is running is `running`, and the ones that will run later stay `pending`."""
    run, _results = worker
    seen: dict[str, tuple[str, str]] = {}

    def look(self, genome, output_dir, **kwargs):
        job = kwargs["reporter"].job_manager.get_job(JOB_ID)
        seen.update({t: (card.status, card.log_snippet) for t, card in job.tools.items()})
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    monkeypatch.setattr(AntiSMASHTool, "run", look)
    run()  # the default launcher run: antiSMASH only, CoreFinder skipped, nothing opt-in
    assert seen["antismash"][0] == "running"
    for tool in ("fbgm", "funbgcex", "cassis", "starfish", "icsbgc"):
        assert seen[tool] == ("bypassed", f"{tool} not selected"), tool
    # InterProScan and SMIPS have no BGC Mining card any more (decision 41, T316)
    assert "smips" not in seen and "interproscan" not in seen
    assert seen["corefinder"] == ("bypassed", "CoreFinder skipped (optional tool)")
    assert seen["chamois"] == ("bypassed", pipeline_runner.CHAMOIS_NOT_REQUESTED)
    assert seen["deeppk"] == ("bypassed", pipeline_runner.DEEPPK_NOT_REQUESTED)
    # What will run later waits: pending, not running.
    for tool in ("consensus", "bigscape", "tractability", "npclassifier", "pikachu"):
        assert seen[tool][0] == "pending", tool
    assert "bgcmac" not in seen  # BGC-MAC is retired from the web (decision 55, T455): no card


def test_an_opt_in_tool_that_was_asked_for_is_not_bypassed_up_front(worker, monkeypatch):
    run, _results = worker
    seen: dict[str, str] = {}

    def look(self, genome, output_dir, **kwargs):
        job = kwargs["reporter"].job_manager.get_job(JOB_ID)
        seen.update({t: card.status for t, card in job.tools.items()})
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    monkeypatch.setattr(AntiSMASHTool, "run", look)
    run(chamois=True, deeppk=True, skip_bigscape=True)
    assert seen["chamois"] == "pending" and seen["deeppk"] == "pending"
    assert seen["bigscape"] == "bypassed"


def test_a_mining_card_keeps_the_time_its_own_tool_run_gave_it(worker, monkeypatch):
    """T122: every mining tool used to be marked running at once and re-marked completed at the end
    of BGC Mining, so each card showed the whole of BGC Mining as its own time. Now the card is timed by its
    tool's own start and end, and the runner's closing update of the card leaves that time alone."""
    run, _results = worker

    def timed(self, genome, output_dir, **kwargs):
        card = kwargs["reporter"].job_manager.get_job(JOB_ID).tools["antismash"]
        assert card.status == "running" and card.start_time is not None
        card.start_time -= 100  # this tool has been running for 100 s
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    monkeypatch.setattr(AntiSMASHTool, "run", timed)
    job = run()
    assert job.tools["antismash"].status == "completed"
    assert job.tools["antismash"].duration == "1m 40s"
    # The stage has its own time too, from the same clock.
    assert "bgc-mining" in job.stage_durations


def test_a_mining_card_shows_its_output_on_its_own_line_not_inside_the_summary(tmp_path):
    """T122: the reporter hands the tool's output path to the card as its artifact; the summary
    line is the plain "<tool> completed", which does not repeat the path."""
    jm = JobManager()
    jm.create_job(job_id="j", sample_name=SAMPLE, input_path="in", output_dir="out")
    reporter = pipeline_runner.JobPipelineReporter("j", jm, log_root=tmp_path / "logs")
    reporter.start_tool("bgc_mining", 1, 2, f"ANTISMASH ({SAMPLE})")
    assert jm.get_job("j").tools["antismash"].status == "running"
    reporter.complete_tool("bgc_mining", 1, 2, f"ANTISMASH ({SAMPLE})", details=str(tmp_path / "antismash"))
    card = jm.get_job("j").tools["antismash"]
    assert (card.status, card.log_snippet, card.output_artifact) == (
        "completed",
        f"ANTISMASH ({SAMPLE}) completed",
        str(tmp_path / "antismash"),
    )


# ------------------------------------------------------------------------------
# T153, T168: the consolidation's cards turn running and completed with their own stage
# ------------------------------------------------------------------------------

CONSOLIDATION_CARDS = ("consensus", "mibig_blast", "bigscape", "corefinder")


def _region_genbank(locus: str = "scaffold_1") -> str:
    """An antiSMASH-like region of one 1 kb scaffold with two CDS (the real consolidation reads it)."""
    from io import StringIO

    from Bio import SeqIO
    from Bio.Seq import Seq
    from Bio.SeqRecord import SeqRecord

    record = SeqRecord(Seq("a" * 1000), id=locus, name=locus, description=".", annotations={"molecule_type": "DNA"})
    out = StringIO()
    SeqIO.write([record], out, "genbank")
    features = (
        "     source          1..1000\n"
        "     region          1..1000\n"
        '                     /product="terpene"\n'
        "     CDS             100..400\n"
        '                     /locus_tag="GENE_A"\n'
        '                     /translation="MAAAAAAAA"\n'
        "     CDS             500..800\n"
        '                     /locus_tag="GENE_B"\n'
        '                     /translation="MEEEEEEEE"\n'
    )
    marker = "FEATURES             Location/Qualifiers\n"
    return out.getvalue().replace(marker, marker + features)


@pytest.fixture
def real_consolidation(worker, monkeypatch, tmp_path):
    """The web job with the REAL consolidation (extraction, staging, merge, exports and the stage
    reports of ``consolidate_sample``) over one antiSMASH region, and a stand-in for each program it
    runs: the MIBiG search, BiG-SCAPE and BGC-Finder. Each stand-in records what the four
    consolidation cards read while it runs, and spends the time a long run would (the card's clock
    is moved back, as the mining-card test does): 30 s for the MIBiG search, 100 s for BiG-SCAPE,
    125 s for CoreFinder.

    Returns ``(run, results, seen)``; ``seen[<program>]`` is ``{card: (status, duration)}``.
    """
    from funsuite_bgc_np import corefinder
    from funsuite_bgc_np.consolidation import etl

    run, results = worker
    (tmp_path / "uploads" / f"{SAMPLE}_sequence" / "sample.gbk").write_text(_region_genbank())
    seen: dict[str, dict[str, tuple[str, str]]] = {}

    def look(program, reporter, spend=0):
        job = reporter.job_manager.get_job(JOB_ID)
        seen[program] = {card: (job.tools[card].status, job.tools[card].duration) for card in CONSOLIDATION_CARDS}
        if spend:
            job.tools[program].start_time -= spend

    def antismash(self, genome, output_dir, **kwargs):
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        (Path(output_dir) / "scaffold_1.region001.gbk").write_text(_region_genbank())
        return Path(output_dir)

    def mibig(raw_bgcs, **kwargs):
        from funsuite_bgc_np.mibig_blast import mibig_summary_paths

        look("mibig_blast", kwargs["reporter"], spend=30)
        # The summary table the real search writes beside the consolidated dataset.
        table, _summary = mibig_summary_paths(kwargs["output_dir"], kwargs["sample_name"])
        table.parent.mkdir(parents=True, exist_ok=True)
        table.write_text("bgc_key\ttool\n")
        return len(raw_bgcs)

    def bigscape(**kwargs):
        look("bigscape", kwargs["reporter"], spend=100)
        return SimpleNamespace(
            output_dir=Path(kwargs["output_dir"]),
            run_label="funsuite_candidates_2026-10-01_00-00-00",
            cutoff=0.3,
            classify="category",
            mix=False,
            version="2.0.3",
            reused=False,
            mibig_version=None,
        )

    def corefinder_run(input_dir, output_dir, **kwargs):
        look("corefinder", kwargs["reporter"], spend=125)
        out = Path(output_dir) / "corefinder"
        out.mkdir(parents=True, exist_ok=True)
        (out / "manifest.tsv").write_text("input\toutput\n")
        region = next(Path(input_dir).glob("*.gbk")).stem
        (out / f"{SAMPLE}_corefinder_summary.json").write_text(
            json.dumps({"sample": SAMPLE, "regions": {region: {"product": "Terpene", "genes": []}}})
        )
        return out / "manifest.tsv"

    monkeypatch.setattr(AntiSMASHTool, "run", antismash)
    monkeypatch.setattr(etl, "annotate_raw_bgcs_with_mibig", mibig)
    monkeypatch.setattr(etl, "run_bigscape", bigscape)
    monkeypatch.setattr(etl, "parse_bigscape_results", lambda *args, **kwargs: ({}, []))
    monkeypatch.setattr(corefinder, "verify_corefinder_dependencies", lambda: None)
    monkeypatch.setattr(corefinder, "annotate_with_corefinder", corefinder_run)
    assets = tmp_path / "corefinder_assets"
    monkeypatch.setattr(corefinder, "corefinder_assets_dir", lambda: assets)
    (assets / "source").mkdir(parents=True)
    (assets / "source" / "main.py").touch()
    classifier = assets / "model" / "corefinder_model"
    classifier.mkdir(parents=True)
    for name in ("config.json", "pytorch_model.bin"):
        (classifier / name).touch()
    snapshot = corefinder.esm_snapshot_dir(assets)
    snapshot.mkdir(parents=True)
    for name in corefinder.ESM_FILES:
        (snapshot / name).touch()
    return run, results, seen


def test_the_consolidation_cards_run_one_after_another_and_keep_their_own_time(real_consolidation):
    """T153: the consensus merge, BiG-SCAPE and CoreFinder cards used to read "waiting" until BGC Mining ended
    (BiG-SCAPE and CoreFinder run for minutes to hours); T168: so did the MIBiG search, which had no card,
    so between the last mining tool and BiG-SCAPE no BGC Mining card was running. Each is `running` only while
    its stage runs, in the order the consolidation runs them, and is `completed` with the time of that stage."""
    run, _results, seen = real_consolidation
    job = run(skip_corefinder=False)

    # The MIBiG search is the card running while DIAMOND searches; the ones behind it wait.
    assert seen["mibig_blast"] == {
        "consensus": ("pending", ""),
        "mibig_blast": ("running", ""),
        "bigscape": ("pending", ""),
        "corefinder": ("pending", ""),
    }
    # BiG-SCAPE's own run: the search is completed with its own time, BiG-SCAPE is running, the ones behind it wait.
    assert seen["bigscape"] == {
        "consensus": ("pending", ""),
        "mibig_blast": ("completed", "30s"),
        "bigscape": ("running", ""),
        "corefinder": ("pending", ""),
    }
    # CoreFinder's run (after the merge, which BiG-SCAPE's results feed): the search, BiG-SCAPE and the merge
    # are completed with their own times, CoreFinder is the one running.
    assert seen["corefinder"]["mibig_blast"] == ("completed", "30s")
    assert seen["corefinder"]["bigscape"] == ("completed", "1m 40s")
    assert seen["corefinder"]["consensus"][0] == "completed" and seen["corefinder"]["consensus"][1] != ""
    assert seen["corefinder"]["corefinder"] == ("running", "")

    # The runner's closing summary of each card keeps the time its stage gave it.
    assert job.error_message == "Chemical Structure started"  # BGC Mining itself went through
    assert {c: job.tools[c].status for c in CONSOLIDATION_CARDS} == dict.fromkeys(CONSOLIDATION_CARDS, "completed")
    assert job.tools["mibig_blast"].duration == "30s"
    assert job.tools["bigscape"].duration == "1m 40s"
    assert job.tools["corefinder"].duration == "2m 05s"
    assert job.tools["consensus"].duration not in ("", "1m 40s")
    assert "candidate BGC(s)" in job.tools["bigscape"].log_snippet  # the runner's summary, not "<name> completed"
    assert job.tools["consensus"].output_artifact.endswith(str(CONSOLIDATED))
    # The search's card names the summary table the search wrote (the card's Output line).
    assert job.tools["mibig_blast"].output_artifact.endswith(f"consolidated/{SAMPLE}_mibig_blast.tsv")
    assert job.tools["mibig_blast"].log_snippet == "MIBiG DIAMOND search (KnownClusterBlast scoring) completed"
    # The log numbers the tools of BGC Mining continuously: the mining tool, then the consolidation's stages (T168).
    log = "\n".join(job.logs)
    assert "Started Tool: ANTISMASH (Step 1/5, Tool 1/1)" in log
    assert "Started Tool: MIBiG DIAMOND search (KnownClusterBlast scoring) (Step 1/5, Tool 2/5)" in log
    assert "Started Tool: BiG-SCAPE Clustering (Step 1/5, Tool 3/5)" in log
    assert "Started Tool: FunSuite consensus merge (Step 1/5, Tool 4/5)" in log
    assert "Started Tool: CoreFinder (Step 1/5, Tool 5/5)" in log


def test_a_skipped_search_stays_bypassed_from_the_start_and_is_never_running(real_consolidation, monkeypatch):
    from funsuite_bgc_np.server.job_manager import JobManager

    run, _results, seen = real_consolidation
    history: list[tuple[str, str]] = []
    update = JobManager.update_tool_status

    def spy(self, job_id, tool_id, status, snippet="", artifact=""):
        history.append((tool_id, status))
        return update(self, job_id, tool_id, status, snippet, artifact)

    monkeypatch.setattr(JobManager, "update_tool_status", spy)
    job = run(skip_bigscape=True, skip_corefinder=True)

    assert set(seen) == {"mibig_blast"}  # neither BiG-SCAPE nor BGC-Finder was run
    assert seen["mibig_blast"] == {
        "consensus": ("pending", ""),
        "mibig_blast": ("running", ""),
        "bigscape": ("bypassed", ""),
        "corefinder": ("bypassed", ""),
    }
    for card in ("bigscape", "corefinder"):
        assert {status for tool, status in history if tool == card} == {"bypassed"}
        assert job.tools[card].duration == ""
    # The merge is the one other consolidation stage that ran: running, completed, and the runner's summary.
    assert [status for tool, status in history if tool == "consensus"] == ["running", "completed", "completed"]
    # With only the search and the merge to run, the log counts the mining tool and those two (T168).
    log = "\n".join(job.logs)
    assert "(Step 1/5, Tool 2/3)" in log and "Started Tool: FunSuite consensus merge (Step 1/5, Tool 3/3)" in log


def test_a_skipped_mibig_search_has_its_card_bypassed_from_the_start_and_never_running(real_consolidation, monkeypatch):
    """T168: `skip_mibig_blast` turns the card `bypassed` before BGC Mining starts and nothing ever makes it
    `running` (the search is not made); the cards behind it still run."""
    from funsuite_bgc_np.server.job_manager import JobManager

    run, _results, seen = real_consolidation
    history: list[tuple[str, str]] = []
    update = JobManager.update_tool_status

    def spy(self, job_id, tool_id, status, snippet="", artifact=""):
        history.append((tool_id, status))
        return update(self, job_id, tool_id, status, snippet, artifact)

    monkeypatch.setattr(JobManager, "update_tool_status", spy)
    job = run(skip_mibig_blast=True)

    assert "mibig_blast" not in seen  # the search was not made
    assert seen["bigscape"]["mibig_blast"] == ("bypassed", "")
    assert {status for tool, status in history if tool == "mibig_blast"} == {"bypassed"}
    card = job.tools["mibig_blast"]
    assert (card.status, card.duration, card.log_snippet) == ("bypassed", "", pipeline_runner.MIBIG_SEARCH_SKIPPED)
    assert job.tools["bigscape"].status == "completed"  # the other cards of the stage are not affected


def test_a_consolidation_with_no_candidate_leaves_the_mibig_card_bypassed_with_the_reason(real_consolidation, monkeypatch):
    """T168: no candidate BGC means no search is planned; the card is `bypassed` with that reason after
    the consolidation, never `pending` for ever (BiG-SCAPE's card already said so)."""
    run, _results, seen = real_consolidation

    def finds_nothing(self, genome, output_dir, **kwargs):
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    monkeypatch.setattr(AntiSMASHTool, "run", finds_nothing)
    job = run()

    assert job.error_message == "Chemical Structure started" and seen == {}  # no program ran
    card = job.tools["mibig_blast"]
    assert (card.status, card.duration) == ("bypassed", "")
    assert card.log_snippet == f"{pipeline_runner.MIBIG_SEARCH_SKIPPED}: no candidate BGC to search"
    assert job.tools["bigscape"].status == "bypassed" and "no candidate BGCs" in job.tools["bigscape"].log_snippet


def test_a_failed_mibig_search_leaves_its_card_failed_not_running(real_consolidation, monkeypatch):
    """The search ends the consolidation with its error: its card is `failed` with the time it ran, the
    cards behind it never started."""
    from funsuite_bgc_np.consolidation import etl

    run, _results, _seen = real_consolidation

    def fails(raw_bgcs, **kwargs):
        raise RuntimeError("DIAMOND exited with status 1: boom")

    monkeypatch.setattr(etl, "annotate_raw_bgcs_with_mibig", fails)
    job = run()

    assert job.status == "failed" and "DIAMOND exited with status 1: boom" in job.error_message
    assert job.tools["mibig_blast"].status == "failed"
    assert job.tools["mibig_blast"].log_snippet.startswith("Stopped: the job failed while this tool was running")
    assert job.tools["bigscape"].status == "pending" and job.tools["consensus"].status == "pending"
    assert [t.id for t in job.tools.values() if t.status == "running"] == []


def test_a_failed_bigscape_run_leaves_its_card_failed_not_running(real_consolidation, monkeypatch):
    """The stage that was running when the job failed is `failed`, with the time it ran; the merge that
    never started still waits."""
    from funsuite_bgc_np.consolidation import etl

    run, _results, _seen = real_consolidation

    def fails(**kwargs):
        raise RuntimeError("BiG-SCAPE execution failed (exit 1): boom")

    monkeypatch.setattr(etl, "run_bigscape", fails)
    job = run()

    assert job.status == "failed" and "BiG-SCAPE execution failed (exit 1): boom" in job.error_message
    assert job.tools["bigscape"].status == "failed"
    assert job.tools["bigscape"].log_snippet.startswith("Stopped: the job failed while this tool was running")
    assert job.tools["bigscape"].duration != ""
    assert job.tools["mibig_blast"].status == "completed"  # the search before it finished
    assert job.tools["consensus"].status == "pending"
    assert [t.id for t in job.tools.values() if t.status == "running"] == []


def test_the_names_a_consolidation_reports_reach_the_cards_of_those_tools():
    """The reporter finds a card by its tool's name (T122): every name `consolidate_sample` reports (the
    `STAGE_*` constants) reaches the card of that tool, so a stage added to the consolidation without its
    card fails here (T168: the MIBiG search had none, and no BGC Mining card ran while it searched)."""
    from funsuite_bgc_np.consolidation import etl
    from funsuite_bgc_np.server.job_manager import ALL_PIPELINE_TOOLS

    reporter = pipeline_runner.JobPipelineReporter.__new__(pipeline_runner.JobPipelineReporter)
    assert reporter._map_tool_id(etl.STAGE_MERGE) == "consensus"
    assert reporter._map_tool_id(etl.STAGE_BIGSCAPE) == "bigscape"
    assert reporter._map_tool_id(etl.STAGE_COREFINDER) == "corefinder"
    assert reporter._map_tool_id(etl.STAGE_MIBIG) == "mibig_blast"
    stages = {name: value for name, value in vars(etl).items() if name.startswith("STAGE_")}
    assert set(stages) == {"STAGE_MIBIG", "STAGE_BIGSCAPE", "STAGE_MERGE", "STAGE_COREFINDER"}
    bgc_mining = {tool["id"]: tool["name"] for tool in ALL_PIPELINE_TOOLS if tool["stage"] == "bgc-mining"}
    assert {reporter._map_tool_id(name) for name in stages.values()} <= set(bgc_mining)
    # The card of the search is named as its stage, so the log line and the card say the same thing.
    assert bgc_mining["mibig_blast"] == etl.STAGE_MIBIG
    # The names `funsuite bigscape` / `funsuite corefinder` give their own runs reach the same cards.
    assert reporter._map_tool_id("BiG-SCAPE Clustering") == "bigscape"
    assert reporter._map_tool_id("CoreFinder (SAMPLE)") == "corefinder"


def test_a_sample_named_like_a_tool_does_not_move_other_tools_to_that_tools_card():
    """T122: the reporter reads a tool's label, not the "(sample)" suffix that follows it."""
    reporter = pipeline_runner.JobPipelineReporter.__new__(pipeline_runner.JobPipelineReporter)
    assert reporter._map_tool_id("FBGM (antismash_test)") == "fbgm"
    assert reporter._map_tool_id("FUNBGCEX (cassis_run)") == "funbgcex"
    assert reporter._map_tool_id("STARFISH (smips_1)") == "starfish"
    assert reporter._map_tool_id("ANTISMASH (physics)") == "antismash"


def test_runner_file_names_are_the_snakemake_rule_paths():
    """One set of Chemical Structure, Chemical Classification and Bioactivity & Properties names: every file the runner writes is a path the Snakemake rules declare."""
    rules = "".join(
        p.read_text(encoding="utf-8")
        for p in (
            Path(__file__).resolve().parent.parent / "workflow" / "rules" / f"{name}.smk"
            for name in ("chemical_structure", "chemical_classification", "bioactivity_properties")
        )
    )
    for rel in (
        pipeline_runner.CHEMICAL_STRUCTURE_JSON,
        pipeline_runner.CHEMICAL_STRUCTURE_STACHELHAUS_TSV,
        pipeline_runner.CHEMICAL_CLASSIFICATION_JSON,
        pipeline_runner.CHEMICAL_CLASSIFICATION_TSV,
        pipeline_runner.BIOACTIVITY_PROPERTIES_JSON,
        pipeline_runner.BIOACTIVITY_PROPERTIES_TSV,
    ):
        assert f'"results/{{sample}}/{rel.as_posix()}"' in rules, rel


# ------------------------------------------------------------------------------
# icsBGC card (T71): loci counted per boundary_method, never "delimited" by default
# ------------------------------------------------------------------------------

CASSIS_LABEL = "upstream:cassis@aacb854"


def _icsbgc_output(tool_dir: Path, methods: list[str], *, skip_cassis: bool) -> Path:
    """What run_icsbgc leaves: a summary JSON (one row per locus) and the run manifest."""
    tool_dir.mkdir(parents=True, exist_ok=True)
    summary = tool_dir / "genome_ics_summary.json"
    summary.write_text(json.dumps([{"cluster_id": f"ics_cluster_{i:02d}", "boundary_method": m}
                                   for i, m in enumerate(methods, 1)]), encoding="utf-8")
    (tool_dir / ICSBGC_RUN_MANIFEST).write_text(json.dumps({
        "options": icsbgc_run_options(skip_cassis=skip_cassis, evalue_threshold=1e-4),
        "summary_tsv": "genome_ics_summary.tsv",
        "summary_json": summary.name,
    }), encoding="utf-8")
    return summary


@pytest.mark.parametrize(
    ("methods", "skip_cassis", "snippet"),
    [
        ([CASSIS_LABEL, "not_computed", CASSIS_LABEL], False,
         ("3 ICS loci: 2 delimited by cassis.pl, 1 anchor gene only, boundaries not computed "
          "(boundary_method=not_computed)")),
        (["not_computed"], True,
         ("Anchor scan only (cassis.pl not run): 1 ICS locus: 1 anchor gene only, boundaries not "
          "computed (boundary_method=not_computed)")),
        ([], True, "Anchor scan only (cassis.pl not run): no PF05141 anchor gene, 0 ICS loci"),
        ([], False, "no PF05141 anchor gene, 0 ICS loci"),
        (["", CASSIS_LABEL], False, "2 ICS loci: 1 delimited by cassis.pl, 1 with no recorded boundary_method"),
    ],
)
def test_icsbgc_card_status_counts_the_loci_per_boundary_method(tmp_path, methods, skip_cassis, snippet):
    summary = _icsbgc_output(tmp_path / "icsbgc", methods, skip_cassis=skip_cassis)
    assert pipeline_runner.icsbgc_card_status(tmp_path / "icsbgc") == ("completed", snippet, str(summary))


def test_icsbgc_card_fails_without_a_summary(tmp_path):
    status, snippet, artifact = pipeline_runner.icsbgc_card_status(tmp_path / "icsbgc")
    assert (status, artifact) == ("failed", "") and "wrote no <sample>_ics_summary.json" in snippet
    (tmp_path / "icsbgc").mkdir()
    (tmp_path / "icsbgc" / "S_ics_summary.json").write_text("{not json", encoding="utf-8")
    status, snippet, _ = pipeline_runner.icsbgc_card_status(tmp_path / "icsbgc")
    assert status == "failed" and "Unreadable" in snippet


def test_the_job_runs_icsbgc_in_the_mode_asked_and_reports_its_loci(worker, monkeypatch):
    run, results = worker
    seen: list[dict] = []

    def fake_icsbgc_run(self, genome, output_dir, **kwargs):
        seen.append(kwargs)
        _icsbgc_output(Path(output_dir), ["not_computed", "not_computed"], skip_cassis=kwargs["icsbgc_skip_cassis"])
        return Path(output_dir)

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps({"sample_id": SAMPLE, "bgcs": [], "metadata": {}}))

    prepared: list[dict] = []
    monkeypatch.setattr(ICSBGCTool, "run", fake_icsbgc_run)
    monkeypatch.setattr(pipeline_runner, "prepare_icsbgc", lambda **kw: prepared.append(kw))
    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)

    job = run(tools="antismash,icsbgc", icsbgc_skip_cassis=True)

    assert job.error_message == "Chemical Structure started"  # BGC Mining finished
    assert seen[0]["icsbgc_skip_cassis"] is True
    assert [kw["skip_cassis"] for kw in prepared] == [True]
    card = job.tools["icsbgc"]
    assert card.status == "completed"
    assert card.log_snippet.startswith("Anchor scan only (cassis.pl not run): 2 ICS loci: 2 anchor gene only")
    assert card.output_artifact == str(results / SAMPLE / "icsbgc" / "genome_ics_summary.json")
    assert "delimited" not in card.log_snippet


# ---------------------------------------------------------------------------------------------
# T126 (decision 21): the web launcher sets no threshold, and the report of a job records the
# thresholds it ran with. Every value must come from the objects the steps read, never from a
# second copy of the numbers.
# ---------------------------------------------------------------------------------------------

ALL_MINING_TOOLS = ["antismash", "fbgm", "funbgcex", "cassis", "starfish", "icsbgc"]


def _parameters(**overrides):
    options = {
        "mining_tools": ALL_MINING_TOOLS,
        "cpus": 4,
        "skip_corefinder": True,
        "skip_bigscape": False,
        "skip_mibig_blast": False,
        "starfish_sketch_merge_bp": pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP,
        "icsbgc_skip_cassis": False,
        "deeppk": False,
        "chamois": False,
        **overrides,
    }
    return pipeline_runner.job_parameters(**options)


def _cli_commands():
    import argparse

    from funsuite_bgc_np.cli import build_parser

    parser = build_parser()
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


def _at(record, *path):
    for key in path:
        record = record[key]
    return record


#: (funsuite command, argparse dest) -> where the record states the same threshold.
CLI_THRESHOLDS = [
    ("antismash", "annotation_profile", ("bgc_mining", "antismash", "annotation_profile")),
    ("bgc-mining", "antismash_annotation_profile", ("bgc_mining", "antismash", "annotation_profile")),
    *[("fbgm", key, ("bgc_mining", "fbgm", key)) for key in ("pred_score_top_ratio", "pred_score_threshold", "n_submodel")],
    *[("bgc-mining", key, ("bgc_mining", "fbgm", key)) for key in ("pred_score_top_ratio", "pred_score_threshold", "n_submodel")],
    *[
        ("funbgcex", key, ("bgc_mining", "funbgcex", key))
        for key in ("mode", "gap", "bgc_gap", "min_length", "num_checked", "min_identity", "additional_genes")
    ],
    *[
        ("bgc-mining", f"funbgcex_{key}", ("bgc_mining", "funbgcex", key))
        for key in ("mode", "gap", "bgc_gap", "min_length", "num_checked", "min_identity", "additional_genes")
    ],
    ("icsbgc", "evalue", ("bgc_mining", "icsbgc", "evalue")),
    ("bgc-mining", "icsbgc_evalue", ("bgc_mining", "icsbgc", "evalue")),
    ("mibig-blast", "evalue", ("bgc_mining", "mibig_blast", "evalue")),
    ("consolidate", "mibig_evalue", ("bgc_mining", "mibig_blast", "evalue")),
    ("bgc-mining", "mibig_evalue", ("bgc_mining", "mibig_blast", "evalue")),
    ("bigscape", "cutoff", ("bgc_mining", "bigscape", "cutoff")),
    ("bigscape", "classify", ("bgc_mining", "bigscape", "classify")),
    ("consolidate", "bigscape_cutoff", ("bgc_mining", "bigscape", "cutoff")),
    ("consolidate", "bigscape_classify", ("bgc_mining", "bigscape", "classify")),
    ("bgc-mining", "bigscape_cutoff", ("bgc_mining", "bigscape", "cutoff")),
    ("bgc-mining", "bigscape_classify", ("bgc_mining", "bigscape", "classify")),
    ("consolidate", "min_overlap_bp", ("bgc_mining", "consolidation", "min_overlap_bp")),
    ("consolidate", "min_overlap_fraction", ("bgc_mining", "consolidation", "min_overlap_fraction")),
    ("consolidate", "captain_max_distance_bp", ("bgc_mining", "consolidation", "captain_max_distance_bp")),
    ("bgc-mining", "captain_max_distance_bp", ("bgc_mining", "consolidation", "captain_max_distance_bp")),
    *[("cassis", key, ("bgc_mining", "cassis", key)) for key in ("gap_length", "frequency", "meme_evalue", "fimo_pvalue")],
    ("starfish", "sketch_merge_bp", ("bgc_mining", "starfish", "sketch_merge_bp")),
    ("bgc-mining", "starfish_sketch_merge_bp", ("bgc_mining", "starfish", "sketch_merge_bp")),
]


@pytest.mark.parametrize(("command", "dest", "path"), CLI_THRESHOLDS, ids=[f"{c} {d}" for c, d, _ in CLI_THRESHOLDS])
def test_the_recorded_threshold_is_the_default_of_the_funsuite_flag(command, dest, path):
    """What a web job runs with is what `funsuite <command>` runs with when no flag is given."""
    assert _at(_parameters(), *path) == _cli_commands()[command].get_default(dest)


def test_the_recorded_service_settings_are_those_the_cli_builds_without_flags():
    from funsuite_bgc_np import cli

    commands = _cli_commands()
    classify = commands["chemical-classification"].parse_args(["sample"])
    # NP-Classifier runs locally (T191): nothing to tune, so the record names the pinned code and the models.
    from funsuite_bgc_np.npclassifier import NPCLASSIFIER_MODEL_RECORD, NPCLASSIFIER_MODELS, NPCLASSIFIER_PINNED_SHA

    assert _at(_parameters(), "chemical_classification", "npclassifier") == {
        "upstream_commit": NPCLASSIFIER_PINNED_SHA,
        "model_record": NPCLASSIFIER_MODEL_RECORD,
        "models": sorted(NPCLASSIFIER_MODELS),
    }
    assert _at(_parameters(), "chemical_classification", "classyfire") == pipeline_runner._settings(cli._classyfire_config_from_args(classify))
    bioactivity = commands["bioactivity-properties"].parse_args(["sample", "--deeppk"])
    asked = _at(_parameters(deeppk=True), "bioactivity_properties", "deeppk")
    assert asked.pop("requested") is True
    assert asked == pipeline_runner._settings(cli._deeppk_config_from_args(bioactivity))


def test_the_recorded_thresholds_are_the_defaults_of_the_functions_the_job_calls():
    """The web runner passes no threshold, so each tool runs on the default of its own `run_*`
    function (or of `consolidate_sample`): the record equals those, not a copy of them."""
    import inspect

    from funsuite_bgc_np import bigscape, cassis, fbgm, funbgcex, icsbgc, mibig_blast, mining, starfish
    from funsuite_bgc_np.consolidation import etl

    def default(function, name):
        return inspect.signature(function).parameters[name].default

    record = _parameters()["bgc_mining"]
    for key, value in record["fbgm"].items():
        assert default(fbgm.run_fbgm, key) == value, key
    for key, value in record["funbgcex"].items():
        assert default(funbgcex.run_funbgcex, key) == value, key
    for key, value in record["cassis"].items():
        assert default(cassis.run_cassis, key) == value, key
    assert record["antismash"]["annotation_profile"] == default(mining.run_antismash, "annotation_profile")
    assert record["icsbgc"]["evalue"] == default(icsbgc.run_icsbgc, "evalue_threshold")
    assert record["starfish"]["sketch_merge_bp"] == default(starfish.run_starfish, "sketch_merge_bp")
    assert record["bigscape"]["cutoff"] == default(bigscape.run_bigscape, "cutoff")
    assert record["bigscape"]["classify"] == default(bigscape.run_bigscape, "classify")
    consolidation = record["consolidation"]
    for key in ("min_overlap_bp", "min_overlap_fraction", "captain_max_distance_bp"):
        assert consolidation[key] == default(etl.consolidate_sample, key), key
    assert record["mibig_blast"]["evalue"] == default(etl.consolidate_sample, "mibig_evalue")
    assert record["mibig_blast"]["evalue"] == default(mibig_blast.annotate_raw_bgcs_with_mibig, "evalue")
    assert record["bigscape"]["cutoff"] == default(etl.consolidate_sample, "bigscape_cutoff")
    assert record["bigscape"]["classify"] == default(etl.consolidate_sample, "bigscape_classify")
    # The cut-offs the KnownClusterBlast scoring applies and the seeds BiG-SCAPE runs with are the ones in the record.
    assert record["mibig_blast"]["min_perc_identity_exclusive"] == default(mibig_blast.group_hits_by_bgc, "min_perc_identity")
    assert record["mibig_blast"]["min_seq_coverage_exclusive"] == default(mibig_blast.group_hits_by_bgc, "min_seq_coverage")
    assert record["mibig_blast"]["min_query_hits_multi_gene_reference"] == mibig_blast.KCB_MIN_QUERY_HITS
    assert record["mibig_blast"]["min_query_protein_length"] == mibig_blast.MIN_QUERY_PROTEIN_LENGTH
    assert record["bigscape"]["hash_seed"] == bigscape.BIGSCAPE_HASH_SEED
    assert record["bigscape"]["numpy_seed"] == bigscape.BIGSCAPE_NUMPY_SEED
    # T451, decision 56: a web job is one genome; it compares with the pinned MIBiG set and reports no gcf_id
    assert record["bigscape"]["mibig_version"] == bigscape.MIBIG_VERSION == "4.0"
    assert record["bigscape"]["gcf_min_genomes"] == bigscape.GCF_MIN_GENOMES == 2


def test_the_evidence_tier_rule_is_the_one_the_merger_applies():
    """T443 part d: the job records the tier rule's version and its constants (the tool-count limits are gone with the tool-count tier)."""
    from funsuite_bgc_np.consolidation.evidence_tier import evidence_tier_version
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    record = _parameters()["bgc_mining"]
    assert "consensus_tier_min_tools" not in record["consolidation"]
    assert record["evidence_tier"] == {"rule_version": evidence_tier_version(), **TOOL_DEFAULTS["evidence_tier"]}
    assert record["evidence_tier"]["rule_version"] == "1:m2:aanchor+promoter"


def test_the_record_reads_the_defaults_when_the_job_starts_and_keeps_no_copy(monkeypatch):
    """A table value changed (a test, a future release) shows in the record: nothing is cached or
    retyped, and a threshold added to a section of the table appears without a change here."""
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    assert _parameters()["bgc_mining"]["bigscape"]["cutoff"] == 0.3
    monkeypatch.setitem(TOOL_DEFAULTS["bigscape"], "cutoff", 0.77)
    monkeypatch.setitem(TOOL_DEFAULTS["fbgm"], "n_submodel", 5)
    monkeypatch.setitem(TOOL_DEFAULTS["consolidation"], "min_overlap_bp", 9)
    monkeypatch.setitem(TOOL_DEFAULTS["mibig_blast"], "evalue", 1e-3)
    monkeypatch.setitem(TOOL_DEFAULTS["funbgcex"], "a_new_threshold", 12)
    bgc_mining = _parameters()["bgc_mining"]
    assert bgc_mining["bigscape"]["cutoff"] == 0.77
    assert bgc_mining["fbgm"]["n_submodel"] == 5
    assert bgc_mining["consolidation"]["min_overlap_bp"] == 9
    assert bgc_mining["mibig_blast"]["evalue"] == 1e-3
    assert bgc_mining["funbgcex"]["a_new_threshold"] == 12
    # The record is a copy: changing it does not change the table.
    bgc_mining["fbgm"]["n_submodel"] = 99
    assert TOOL_DEFAULTS["fbgm"]["n_submodel"] == 5


def test_the_record_names_only_what_the_job_runs():
    record = _parameters(mining_tools=["antismash"], skip_bigscape=True, skip_mibig_blast=True, skip_corefinder=False)["bgc_mining"]
    assert record["mining_tools"] == ["antismash"]
    # core_extent: the core rule's version and constants (T443 part b), copied from the table; every job runs them
    assert set(record) == {"mining_tools", "antismash", "consolidation", "core_extent", "split_rule", "evidence_tier", "mibig_blast", "bigscape", "corefinder"}
    # A stage the job skips carries no number: none is in force.
    assert record["mibig_blast"] == {"run": False} and record["bigscape"] == {"run": False}
    assert record["corefinder"] == {"run": True}
    # SMIPS and InterProScan left BGC Mining (decision 41, T316): its record names neither
    assert "smips" not in _parameters()["bgc_mining"] and "interproscan" not in _parameters()["bgc_mining"]
    scan_only = _parameters(icsbgc_skip_cassis=True)["bgc_mining"]["icsbgc"]
    assert scan_only == {"evalue": 1.0e-4, "skip_cassis": True}
    with_cassis = _parameters()["bgc_mining"]["icsbgc"]
    assert with_cassis["cassis_parameters"] == {"gap_length": 2, "frequency": 14, "meme_evalue": 1.0e5, "fimo_pvalue": 0.00006}
    assert _parameters(starfish_sketch_merge_bp=1234)["bgc_mining"]["starfish"] == {"sketch_merge_bp": 1234}


def test_the_core_extent_record_is_the_rule_version_and_every_constant_of_the_table(monkeypatch):
    from funsuite_bgc_np.consolidation.core_extent import core_rule_version
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    record = _parameters()["bgc_mining"]["core_extent"]
    assert record == {"rule_version": core_rule_version(), **TOOL_DEFAULTS["core_extent"]}
    assert record["rule_version"] == "1:k2g2b1" and record["min_detector_types"] == 2 and record["run_gap_genes"] == 2
    monkeypatch.setitem(TOOL_DEFAULTS["core_extent"], "run_gap_genes", 5)  # a revised number is a revised version
    assert _parameters()["bgc_mining"]["core_extent"] == {"rule_version": "1:k2g5b1", **TOOL_DEFAULTS["core_extent"]}


def test_the_split_rule_record_is_the_rule_version_and_every_constant_of_the_table(monkeypatch):
    from funsuite_bgc_np.consolidation.split import split_rule_version
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    record = _parameters()["bgc_mining"]["split_rule"]
    assert record == {"rule_version": split_rule_version(), **TOOL_DEFAULTS["split_rule"]}
    assert record["rule_version"] == "1:d2:hchemical_hybrid+interleaved:p-" and record["min_anchor_gene_distance"] == 2
    monkeypatch.setitem(TOOL_DEFAULTS["split_rule"], "min_anchor_gene_distance", 3)  # a revised number is a revised version
    assert _parameters()["bgc_mining"]["split_rule"]["rule_version"] == "1:d3:hchemical_hybrid+interleaved:p-"


def test_the_opt_in_services_are_recorded_as_not_requested_unless_the_box_was_ticked():
    default = _parameters()
    assert default["chemical_classification"]["chamois"] == {"requested": False}
    assert default["bioactivity_properties"]["deeppk"] == {"requested": False}  # no setting: nothing is sent
    ticked = _parameters(deeppk=True, chamois=True)
    assert ticked["chemical_classification"]["chamois"] == {"requested": True}
    assert ticked["bioactivity_properties"]["deeppk"]["requested"] is True and ticked["bioactivity_properties"]["deeppk"]["endpoint"].startswith("https://")
    assert "cache_dir" not in ticked["bioactivity_properties"]["deeppk"] and "cache_dir" not in default["chemical_classification"]["npclassifier"]


def test_chemical_structure_options_are_the_ones_the_command_passes(tmp_path):
    chemical_structure = _parameters()["chemical_structure"]
    command = pipeline_runner.chemical_structure_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path, 3)
    assert command[command.index("--engine") + 1] == chemical_structure["engine"] == "ensemble"
    # T443 part b: the genes the job reads are the core extent, in the command and in the record (a job takes no option for it)
    assert command[command.index("--gene-scope") + 1] == chemical_structure["gene_scope"] == "core"
    assert [flag for flag in command if flag.startswith("--skip-")] == [f"--skip-{name}" for name in chemical_structure["skipped"]] == []


def test_the_routing_constants_are_recorded_from_the_table_and_have_no_option(monkeypatch):
    """T235 (answer 8, decision 21): `min_at_modules` and `assembly_cap` are constants of TOOL_DEFAULTS that a web job runs and
    records as `chemical_structure.routing`, copied from the table (never retyped) and equal to what the Chemical Structure report says it routed with."""
    from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
    from funsuite_bgc_np.structure_routing import RoutingParameters

    recorded = _parameters()["chemical_structure"]["routing"]
    assert recorded == TOOL_DEFAULTS["structure_routing"] and set(recorded) == {"min_at_modules", "assembly_cap"}
    assert recorded is not TOOL_DEFAULTS["structure_routing"]  # a copy: editing the record never edits the table
    recorded["assembly_cap"] += 1
    assert _parameters()["chemical_structure"]["routing"] == TOOL_DEFAULTS["structure_routing"]
    # never retyped: change the table and the record follows it (a key added there appears here, as for every tool's section)
    monkeypatch.setitem(TOOL_DEFAULTS["structure_routing"], "assembly_cap", 5)
    monkeypatch.setitem(TOOL_DEFAULTS["structure_routing"], "a_future_constant", 1)
    assert _parameters()["chemical_structure"]["routing"] == {"min_at_modules": 2, "assembly_cap": 5, "a_future_constant": 1}
    monkeypatch.undo()
    # the same two numbers the Chemical Structure report records as `routing` (RoutingProvenance) and the router reads
    parameters = RoutingParameters.from_defaults()
    assert (parameters.min_at_modules, parameters.assembly_cap) == tuple(TOOL_DEFAULTS["structure_routing"].values())
    # a constant of the code: no `funsuite` flag of any command sets it, and the web command passes none
    assert "structure_routing" in FIXED_SECTIONS
    for name, command in _cli_commands().items():
        assert not {"min_at_modules", "assembly_cap"} & {action.dest for action in command._actions}, name
    argv = pipeline_runner.chemical_structure_command(Path("python"), Path("c.json"), Path("out"), Path("logs"), 1)
    assert not any("modules" in arg or "cap" in arg for arg in argv)


def test_the_cpus_and_the_esm_limit_are_what_the_steps_use(monkeypatch):
    from funsuite_bgc_np.defaults import available_cpus

    assert _parameters(cpus=3)["cpus"] == 3
    assert _parameters(cpus=None)["cpus"] == available_cpus()
    assert _parameters()["chemical_structure"]["bgc_map"] == {"esm_working_set_mb": 8000}
    monkeypatch.setenv("FUNSUITE_BGC_MAC_MAP_ESM_MB", "6000")
    record = _parameters()
    assert record["chemical_structure"]["bgc_map"] == {"esm_working_set_mb": 6000}
    # BGC-MAC is opt-in and no web job asks for it (decision 55, T455): the record says so, and carries no ESM limit for it.
    assert record["chemical_classification"]["bgc_mac"] == {"requested": False}


def test_the_record_states_what_the_default_antismash_profile_passes():
    """T258: a web job runs the default profile, `full`, and the record says what that is: its analysis toggles of
    antiSMASH 8.0.4 in command order (read from the function that writes them into the command, never retyped) and
    the HMM detection strictness written explicitly. Since T379 (decision 43) that is 10 of the 13 toggles, without
    the bacterial-only --cb-subclusters, --rre and --tfbs."""
    from funsuite_bgc_np import mining

    record = _parameters()["bgc_mining"]["antismash"]
    assert record == {
        "annotation_profile": "full",
        "analysis_toggles": list(mining.ANTISMASH_FULL_PROFILE_TOGGLES),
        "hmmdetection_strictness": "relaxed",
    }
    assert len(record["analysis_toggles"]) == 10 and record["analysis_toggles"][-1] == "--cassis"
    assert not {"--cb-subclusters", "--rre", "--tfbs"} & set(record["analysis_toggles"])
    assert "antismash" not in _parameters(mining_tools=["fbgm"])["bgc_mining"]
    lines = pipeline_runner.describe_job_parameters(_parameters())
    assert any(line.startswith('bgc_mining antismash: annotation_profile="full", analysis_toggles=') for line in lines)


def test_the_data_dictionary_documents_every_key_of_the_record():
    """§1.C of docs/data_dictionary.md names each key a job writes (the three places of the data
    contract are kept in step for the keys the web reads; this one the dictionary alone)."""
    dictionary = (Path(__file__).resolve().parents[1] / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
    start = dictionary.index("### C. Sub-Entity: `JobParameters`")
    section = dictionary[start : dictionary.index("\n---\n", start)]
    record = {**_parameters(deeppk=True, chamois=True, paras=True, cupp=True, skip_corefinder=False), "tool_methods": {}}

    def keys(value):
        for key, inner in value.items():
            yield key
            # `tool_methods` is keyed by tool name: values, not fields.
            if isinstance(inner, dict) and key not in ("tool_methods",):
                yield from keys(inner)

    def documented(key):  # as `key`, or inside a dotted name such as `deeppk.requested` or `bgc_map.esm_working_set_mb`
        return re.search(rf"`(?:[\w.]*\.)?{re.escape(key)}(?:\.[\w.]*)?`", section) is not None

    undocumented = sorted({key for key in keys(record) if not documented(key)})
    assert undocumented == []
    assert "metadata.parameters" in dictionary


def _consolidated_bgc_mining_output():
    return {
        "sample_id": SAMPLE,
        "bgcs": [
            {
                "consolidated_id": "BGC_1",
                "tool_predictions": [
                    {"tool_name": "f-BGM", "method": "upstream:f-bgm@1d5430b"},
                    {"tool_name": "f-BGM", "method": "upstream:f-bgm@1d5430b"},
                    {"tool_name": "antiSMASH_8", "method": None},
                ],
            },
            "not a record",
        ],
        "metadata": {
            "total_raw_predictions": 3,
            "bigscape": {"status": "completed", "method": "upstream:big-scape@2.0.3", "cutoff": 0.3},
        },
    }


def test_a_job_records_its_thresholds_in_the_dataset_bgc_mining_wrote_and_changes_nothing_else(worker, monkeypatch):
    run, results = worker
    produced = _consolidated_bgc_mining_output()

    def consolidate(sample_dir, **kwargs):
        (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps(produced))

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    job = run(skip_bigscape=False, skip_mibig_blast=False, cpus=1)

    assert job.error_message == "Chemical Structure started"  # BGC Mining finished, as before
    data = json.loads((results / SAMPLE / CONSOLIDATED).read_text())
    parameters = data["metadata"].pop("parameters")
    assert data == produced  # the record is the only change
    assert parameters.pop("tool_methods") == {
        "BiG-SCAPE": ["upstream:big-scape@2.0.3"],
        "f-BGM": ["upstream:f-bgm@1d5430b"],
    }
    assert parameters == _parameters(mining_tools=["antismash"], cpus=1, paras=False)
    assert parameters["source"] == "funsuite-web" and "documented default" in parameters["basis"]


def test_the_job_log_states_the_thresholds_before_the_first_tool_and_says_where_they_are_recorded(worker, monkeypatch):
    run, _results = worker
    monkeypatch.setattr(
        "funsuite_bgc_np.consolidation.consolidate_sample",
        lambda sample_dir, **kwargs: (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps(_consolidated_bgc_mining_output())),
    )
    log = "\n".join(run().logs)

    assert log.index("All pre-flight checks passed") < log.index("Thresholds in force") < log.index("Started Tool")
    assert "[parameters] bgc_mining bigscape: run=true, cutoff=0.3, classify=\"category\", hash_seed=\"0\", numpy_seed=0, mibig_version=\"4.0\", gcf_min_genomes=2" in log
    assert (
        "[parameters] bgc_mining consolidation: min_overlap_bp=1, min_overlap_fraction=0.0, captain_max_distance_bp=1000"
    ) in log
    assert "[parameters] bgc_mining mibig_blast: run=true, evalue=1e-05" in log
    assert "[parameters] chemical_classification chamois: requested=false" in log and "[parameters] bioactivity_properties deeppk: requested=false" in log
    assert "Recorded the thresholds in force in metadata.parameters of fungi_bgc_consolidated.json" in log


def test_the_web_job_passes_no_captain_threshold_and_records_the_default(worker, monkeypatch):
    """T192, decision 21: the launcher has no captain-distance field, so the job's consolidation runs on
    the default of `consolidate_sample`, and the record states that default."""
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    run, results = worker
    seen = {}

    def consolidate(sample_dir, **kwargs):
        seen.update(kwargs)
        (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps(_consolidated_bgc_mining_output()))

    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", consolidate)
    run()

    assert "captain_max_distance_bp" not in seen
    recorded = json.loads((results / SAMPLE / CONSOLIDATED).read_text())["metadata"]["parameters"]
    assert recorded["bgc_mining"]["consolidation"]["captain_max_distance_bp"] == TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"] == 1000


def test_a_finished_job_keeps_the_record_through_the_final_merge(worker, monkeypatch):
    job, sample_dir, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}))

    assert job.status == "completed", job.error_message
    data = json.loads((sample_dir / MERGED).read_text())
    assert data["metadata"]["parameters"]["source"] == "funsuite-web"
    assert data["bgcs"][0]["structure_prediction"]  # and the merge still happened
    # the record is in BGC Mining's report too, written before the steps started, and that report is not written again
    assert json.loads((sample_dir / CONSOLIDATED).read_text())["metadata"]["parameters"] == data["metadata"]["parameters"]


def test_a_dataset_without_metadata_gets_the_record_and_the_job_goes_on(worker, monkeypatch):
    run, results = worker
    monkeypatch.setattr(
        "funsuite_bgc_np.consolidation.consolidate_sample",
        lambda sample_dir, **kwargs: (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps({"sample_id": SAMPLE, "bgcs": []})),
    )
    job = run()

    assert job.error_message == "Chemical Structure started"
    assert list(json.loads((results / SAMPLE / CONSOLIDATED).read_text())["metadata"]) == ["parameters"]


def test_a_record_that_cannot_be_written_fails_the_job_before_chemical_structure(worker, monkeypatch):
    run, results = worker
    monkeypatch.setattr(
        "funsuite_bgc_np.consolidation.consolidate_sample",
        lambda sample_dir, **kwargs: (Path(sample_dir) / CONSOLIDATED).write_text(json.dumps(_consolidated_bgc_mining_output())),
    )

    def refuse(src, dst):
        raise PermissionError(13, "Permission denied", str(dst))

    monkeypatch.setattr(pipeline_runner.os, "replace", refuse)
    job = run()

    assert job.status == "failed"
    assert f"The thresholds this job ran with could not be recorded in {results / SAMPLE / CONSOLIDATED}" in job.error_message
    assert step_heading("bgc_annotate").upper() not in "\n".join(job.logs)  # no step after BGC Mining started
    assert not list((results / SAMPLE / "consolidated").glob("*.tmp"))  # the partial file is removed


def test_an_unusable_esm_limit_fails_the_job_naming_the_variable_before_any_tool_runs(worker, monkeypatch):
    run, _results = worker
    monkeypatch.setenv("FUNSUITE_BGC_MAC_MAP_ESM_MB", "lots")
    job = run()

    assert job.status == "failed"
    assert "FUNSUITE_BGC_MAC_MAP_ESM_MB='lots'" in job.error_message
    assert "Started Tool" not in "\n".join(job.logs)


def test_a_report_without_the_record_loads_and_is_enriched_as_before(tmp_path):
    """Reports from the CLI, Snakemake or before T126 have no `metadata.parameters`: they validate,
    are served and merged exactly as they were, and no record is invented for them."""
    from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport

    older = {"sample_id": SAMPLE, "created_at": "2026-01-01T00:00:00+00:00", "bgcs": [], "metadata": {"total_raw_predictions": 0}}
    assert ConsolidatedSampleReport.model_validate(older).metadata == {"total_raw_predictions": 0}
    path = tmp_path / "fungi_bgc_consolidated.json"
    path.write_text(json.dumps(older))
    enrichment = pipeline_runner.write_merged_dataset(path)
    assert enrichment.failures == [] and enrichment.save_error is None
    assert enrichment.data["metadata"] == {"total_raw_predictions": 0}
    assert json.loads((tmp_path / "merged" / "fungi_bgc_merged.json").read_text())["metadata"] == {"total_raw_predictions": 0}
    assert json.loads(path.read_text()) == older  # the consolidated report is never written (T368)

    newer = {**older, "metadata": {**older["metadata"], "parameters": _parameters()}}
    report = ConsolidatedSampleReport.model_validate(newer)
    assert report.metadata["parameters"]["bgc_mining"]["bigscape"]["cutoff"] == 0.3
    path.write_text(json.dumps(newer))
    assert pipeline_runner.write_merged_dataset(path).data["metadata"]["parameters"] == report.metadata["parameters"]


# --------------------------------------------------------------------------------------------------
# T248: a RAIChU diagram is read only from a .svg file inside the sample's results tree
# --------------------------------------------------------------------------------------------------
# `_embed_svgs` read whatever file `raichu_product_svg` / `raichu_pathway_svg` named (any path, any extension), so an
# edited report made the unauthenticated server send any UTF-8 file the user can read in `GET /api/results`. Each guard
# below builds its own tree under `root` and raises AssertionError when the rule is broken; the tests run every guard
# on the real module, and the mutants at the end run them on copies of the module with one part of the rule removed.

OWN_PRODUCT = "<svg>the tree's own product</svg>"
OWN_PATHWAY = "<svg>the tree's own pathway</svg>"
SECRET = "TOP SECRET: not a drawing"


def _diagram_tree(root: Path, name: str = "S1") -> Path:
    """A sample tree as `funsuite chemical-structure` leaves it: one Assembled BGC whose report names its two RAIChU diagrams in
    `chemical_structure/raichu/` by absolute path (the producer resolves the directory), and a secret and an SVG beside it."""
    tree = root / name
    raichu = tree / "chemical_structure" / "raichu"
    raichu.mkdir(parents=True)
    (tree / "consolidated").mkdir()
    (tree / CONSOLIDATED).write_text(json.dumps({"sample_id": name, "bgcs": [{"consolidated_id": "BGC_1"}]}), encoding="utf-8")
    (raichu / "BGC_1_raichu_product.svg").write_text(OWN_PRODUCT, encoding="utf-8")
    (raichu / "BGC_1_raichu_pathway.svg").write_text(OWN_PATHWAY, encoding="utf-8")
    (root / "secret.txt").write_text(SECRET, encoding="utf-8")
    (root / "outside.svg").write_text(f"<svg>{SECRET}</svg>", encoding="utf-8")
    _point(
        tree,
        raichu_product_svg=str((raichu / "BGC_1_raichu_product.svg").resolve()),
        raichu_pathway_svg=str((raichu / "BGC_1_raichu_pathway.svg").resolve()),
    )
    return tree


def _point(tree: Path, **fields: Any) -> None:
    """Write the tree's Chemical Structure report with one Assembled record carrying ``fields``."""
    record = {"bgc_id": "BGC_1", "structure_route": "A_ASSEMBLE", "predicted_structure_smiles": "CC(=O)O", **fields}
    report = tree / "chemical_structure" / "chemical_structure.json"
    report.write_text(json.dumps({"predictions": [record]}), encoding="utf-8")


def _merged(runner: Any, tree: Path) -> tuple[dict[str, Any], list[str]]:
    """The merged Chemical Structure record of BGC_1 as `GET /api/results` builds it, and the merge's warnings."""
    enrichment = runner.merge_step_reports(runner.read_consolidated_dataset(tree / CONSOLIDATED), tree)
    assert enrichment.failures == []
    assert SECRET not in json.dumps(enrichment.data), "the dataset carries a file the report pointed out of its tree"
    return enrichment.data["bgcs"][0]["structure_prediction"], enrichment.warnings


def _shows_own(record: dict[str, Any]) -> None:
    assert record.get("raichu_product_svg_content") == OWN_PRODUCT, record.get("raichu_product_svg_content")
    assert record.get("raichu_svg") == OWN_PRODUCT
    assert record.get("raichu_pathway_svg_content") == OWN_PATHWAY, record.get("raichu_pathway_svg_content")


def _refused(warnings: list[str], *paths: Path | str) -> None:
    """One warning per refused path, naming it and the tree rule."""
    assert len(warnings) == len(paths), warnings
    for warning, path in zip(warnings, paths, strict=True):
        assert str(path) in warning and "is not read" in warning and "inside the sample's results tree" in warning, warning


def guard_honest_tree(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    assert warnings == []


def guard_pointer_to_any_file_outside(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    _point(tree, raichu_product_svg=str(root / "secret.txt"), raichu_pathway_svg=str(root / "outside.svg"))
    record, warnings = _merged(runner, tree)
    _shows_own(record)  # the tree's own chemical_structure/raichu/ diagrams, found by BGC id
    _refused(warnings, root / "secret.txt", root / "outside.svg")


def guard_pointer_to_a_file_inside_that_is_no_drawing(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    _point(tree, raichu_product_svg=str(tree / CONSOLIDATED), raichu_pathway_svg=str(tree / "chemical_structure" / "chemical_structure.json"))
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    _refused(warnings, tree / CONSOLIDATED, tree / "chemical_structure" / "chemical_structure.json")


def guard_dot_dot_out_of_the_tree(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    climbing = f"{tree}/chemical_structure/raichu/../../../outside.svg"
    _point(tree, raichu_product_svg=climbing)
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    _refused(warnings, climbing)


def guard_link_inside_the_tree_that_leaves_it(runner: Any, root: Path) -> None:
    """The recorded path and the fallback's own file name are both a link to a file outside: neither is read."""
    tree = _diagram_tree(root)
    product = tree / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg"
    product.unlink()
    product.symlink_to(root / "outside.svg")
    _point(tree, raichu_product_svg=str(product))
    record, warnings = _merged(runner, tree)
    assert "raichu_product_svg_content" not in record and "raichu_svg" not in record
    assert record["raichu_pathway_svg_content"] == OWN_PATHWAY
    _refused(warnings, product)  # once, though the fallback's first candidate is the same file


def guard_link_to_a_file_of_the_tree_that_is_no_drawing(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    link = tree / "chemical_structure" / "raichu" / "BGC_1_alternative.svg"
    link.symlink_to(Path("..") / ".." / CONSOLIDATED)
    _point(tree, raichu_product_svg=str(link))
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    _refused(warnings, link)


def guard_path_that_does_not_end_in_svg(runner: Any, root: Path) -> None:
    """A recorded name that is not a .svg is refused even when it leads to a drawing of the tree."""
    tree = _diagram_tree(root)
    (tree / "chemical_structure" / "raichu" / "drawn.svg").write_text("<svg>reached through a .txt name</svg>", encoding="utf-8")
    link = tree / "chemical_structure" / "raichu" / "diagram.txt"
    link.symlink_to("drawn.svg")
    _point(tree, raichu_product_svg=str(link))
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    _refused(warnings, link)


def guard_relative_pointer_is_read_against_the_tree_not_the_working_directory(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    relative = Path("chemical_structure") / "raichu" / "custom" / "BGC_1_product.svg"
    (tree / relative).parent.mkdir()
    (tree / relative).write_text("<svg>recorded, relative to the tree</svg>", encoding="utf-8")
    cwd = root / "server-cwd"
    (cwd / relative).parent.mkdir(parents=True)
    (cwd / relative).write_text(f"<svg>{SECRET}</svg>", encoding="utf-8")
    _point(tree, raichu_product_svg=relative.as_posix())
    before = Path.cwd()
    os.chdir(cwd)
    try:
        record, warnings = _merged(runner, tree)
    finally:
        os.chdir(before)
    assert record["raichu_product_svg_content"] == "<svg>recorded, relative to the tree</svg>"
    assert warnings == []


def guard_relocated_copy_shows_its_own_drawings(runner: Any, root: Path) -> None:
    """T138: a copied tree's report still names the original's files. The copy shows ITS drawings; while the original
    exists each pointer to it is a warning, and once it is gone (a move) the pointers name nothing and say nothing."""
    import shutil

    original = _diagram_tree(root / "first-place")
    copy = root / "second-place" / "S1"
    shutil.copytree(original, copy, symlinks=True)
    (original / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg").write_text("<svg>the original, redrawn</svg>", encoding="utf-8")
    record, warnings = _merged(runner, copy)
    _shows_own(record)
    _refused(
        warnings,
        (original / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg").resolve(),
        (original / "chemical_structure" / "raichu" / "BGC_1_raichu_pathway.svg").resolve(),
    )
    shutil.rmtree(original)
    record, warnings = _merged(runner, copy)
    _shows_own(record)
    assert warnings == []


def guard_missing_file_is_no_warning(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    _point(tree, raichu_product_svg=str(tree / "chemical_structure" / "raichu" / "gone.svg"), raichu_pathway_svg=str(root / "gone.txt"))
    record, warnings = _merged(runner, tree)
    _shows_own(record)
    assert warnings == []


def guard_inline_drawing_is_kept(runner: Any, root: Path) -> None:
    """An older web-written dataset carries the drawing inline: the report's own data, no file read (the page shows it
    as an image, T246). The path beside it is not even looked at."""
    tree = _diagram_tree(root)
    _point(
        tree,
        raichu_product_svg_content="<svg>inline product</svg>",
        raichu_pathway_svg_content="<svg>inline pathway</svg>",
        raichu_product_svg=str(root / "secret.txt"),
        raichu_pathway_svg=str(root / "secret.txt"),
    )
    record, warnings = _merged(runner, tree)
    assert record["raichu_product_svg_content"] == record["raichu_svg"] == "<svg>inline product</svg>"
    assert record["raichu_pathway_svg_content"] == "<svg>inline pathway</svg>"
    assert warnings == []
    _point(tree, raichu_svg="<svg>inline, the older field</svg>", raichu_product_svg=str(root / "secret.txt"))
    record, warnings = _merged(runner, tree)
    assert record["raichu_product_svg_content"] == record["raichu_svg"] == "<svg>inline, the older field</svg>"
    assert record["raichu_pathway_svg_content"] == OWN_PATHWAY
    assert warnings == []


def guard_names_no_file_can_have_do_not_stop_the_merge(runner: Any, root: Path) -> None:
    tree = _diagram_tree(root)
    loop = tree / "chemical_structure" / "raichu" / "loop.svg"
    loop.symlink_to("loop.svg")
    for recorded in (str(loop), f"{tree}/chemical_structure/raichu/{'x' * 5000}.svg", f"{tree}/chemical_structure/raichu/a\x00b.svg"):
        _point(
            tree,
            raichu_product_svg=recorded,
            hint_smiles=[{"smiles": "C", "svg": recorded.replace(f"{tree}/", "")}],  # T245's reader, same rule
        )
        record, warnings = _merged(runner, tree)
        _shows_own(record)
        assert warnings == [] and "svg_content" not in record["hint_smiles"][0]


def guard_tree_reached_through_a_link(runner: Any, root: Path) -> None:
    """`results/<sample>` may be a link (on macOS `/tmp` is one): the tree and the paths are compared resolved."""
    real = _diagram_tree(root / "disk")
    (root / "results").mkdir()
    linked = root / "results" / "S1"
    linked.symlink_to(real)
    record, warnings = _merged(runner, linked)  # the report names the real paths, as the producer writes them
    _shows_own(record)
    assert warnings == []
    _point(linked, raichu_product_svg=str(linked / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg"))
    record, warnings = _merged(runner, linked)
    assert record["raichu_product_svg_content"] == OWN_PRODUCT and warnings == []


TREE_RULE_GUARDS = [
    guard_honest_tree,
    guard_pointer_to_any_file_outside,
    guard_pointer_to_a_file_inside_that_is_no_drawing,
    guard_dot_dot_out_of_the_tree,
    guard_link_inside_the_tree_that_leaves_it,
    guard_link_to_a_file_of_the_tree_that_is_no_drawing,
    guard_path_that_does_not_end_in_svg,
    guard_relative_pointer_is_read_against_the_tree_not_the_working_directory,
    guard_relocated_copy_shows_its_own_drawings,
    guard_missing_file_is_no_warning,
    guard_inline_drawing_is_kept,
    guard_names_no_file_can_have_do_not_stop_the_merge,
    guard_tree_reached_through_a_link,
]


@pytest.mark.parametrize("guard", TREE_RULE_GUARDS, ids=lambda guard: guard.__name__.removeprefix("guard_"))
def test_a_raichu_diagram_is_read_only_from_a_svg_inside_the_results_tree(guard, tmp_path):
    guard(pipeline_runner, tmp_path)


def test_the_web_job_warns_about_a_pointer_out_of_its_tree_and_keeps_the_structure(worker, monkeypatch, tmp_path):
    (tmp_path / "secret.txt").write_text(SECRET, encoding="utf-8")
    chemical_structure_report = json.loads(json.dumps(CHEMICAL_STRUCTURE_REPORT))
    chemical_structure_report["predictions"][0]["raichu_product_svg"] = str(tmp_path / "secret.txt")

    job, sample_dir, *_ = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), chemical_structure_report=chemical_structure_report
    )

    assert job.status == "completed", job.error_message
    assert len(job.warnings) == 1 and str(tmp_path / "secret.txt") in job.warnings[0] and "is not read" in job.warnings[0]
    dataset = (sample_dir / MERGED).read_text(encoding="utf-8")
    assert SECRET not in dataset and json.loads(dataset)["bgcs"][0]["structure_prediction"]["predicted_structure_smiles"]


def _mutant_runner(monkeypatch, mutations: list[tuple[str, str]]) -> Any:
    """`pipeline_runner` with each ``(old, new)`` replacement made once in its source, run as a fresh module."""
    import sys
    import types

    source = Path(pipeline_runner.__file__).read_text(encoding="utf-8")
    for old, new in mutations:
        assert source.count(old) == 1, f"the mutation's text is not in the module once: {old!r}"
        source = source.replace(old, new)
    module = types.ModuleType("funsuite_bgc_np.server.pipeline_runner_t248_mutant")
    module.__package__ = "funsuite_bgc_np.server"
    module.__file__ = pipeline_runner.__file__
    monkeypatch.setitem(sys.modules, module.__name__, module)  # dataclasses look their module up here
    exec(compile(source, pipeline_runner.__file__, "exec"), module.__dict__)  # noqa: S102 (our own source, mutated)
    return module


TREE_RULE_MUTANTS = {
    "no suffix check on the recorded name": (
        [('    if path.suffix != ".svg":\n        return False\n    try:\n        real = path.resolve()', "    try:\n        real = path.resolve()")],
        guard_path_that_does_not_end_in_svg,
    ),
    "no suffix check on the file it resolves to": (
        [('return real.suffix == ".svg" and real.is_relative_to', "return real.is_relative_to")],
        guard_link_to_a_file_of_the_tree_that_is_no_drawing,
    ),
    "links and .. not resolved": ([("        real = path.resolve()\n", "        real = path\n")], guard_dot_dot_out_of_the_tree),
    "links not followed (absolute, not resolved)": (
        [("        real = path.resolve()\n", "        real = path.absolute()\n")],
        guard_link_inside_the_tree_that_leaves_it,
    ),
    "the tree not resolved": ([("real.is_relative_to(tree.resolve())", "real.is_relative_to(tree)")], guard_tree_reached_through_a_link),
    "no tree check": ([('return real.suffix == ".svg" and real.is_relative_to(tree.resolve())', 'return real.suffix == ".svg"')], guard_pointer_to_any_file_outside),
    "the recorded path read as before T248": (
        [(
            "return _read_tree_svg(locate(tree, path), tree, what, bgc_id, warnings) if isinstance(path, str) and path else None",
            "return _read_svg(Path(path), what, warnings) if isinstance(path, str) and path and Path(path).is_file() else None",
        )],
        guard_pointer_to_any_file_outside,
    ),
    "the fallback read without the rule": (
        [(
            'svg_content = _read_tree_svg(svg_folder / name, tree, "product", bgc_id, warnings)',
            'svg_content = _read_svg(svg_folder / name, "product", warnings) if (svg_folder / name).is_file() else None',
        )],
        guard_link_inside_the_tree_that_leaves_it,
    ),
    "a relative pointer read against the working directory": (
        [("_read_tree_svg(locate(tree, path), tree,", "_read_tree_svg(Path(path), tree,")],
        guard_relative_pointer_is_read_against_the_tree_not_the_working_directory,
    ),
    "a refusal says nothing": (
        [("        if _is_file(svg) and refused not in warnings:", "        if False:")],
        guard_pointer_to_any_file_outside,
    ),
    "a missing file outside is a warning too": (
        [("        if _is_file(svg) and refused not in warnings:", "        if refused not in warnings:")],
        guard_missing_file_is_no_warning,
    ),
    "the same refusal said twice": (
        [("        if _is_file(svg) and refused not in warnings:", "        if _is_file(svg):")],
        guard_link_inside_the_tree_that_leaves_it,
    ),
    "the inline drawing dropped": (
        [('svg_content = prediction.get("raichu_product_svg_content") or prediction.get("raichu_svg")', "svg_content = None")],
        guard_inline_drawing_is_kept,
    ),
    "a link loop raises": (
        [("except (OSError, RuntimeError, ValueError):  # RuntimeError", "except (OSError, ValueError):  # RuntimeError")],
        guard_names_no_file_can_have_do_not_stop_the_merge,
    ),
    "a name too long raises": (
        [("        return path.is_file()\n    except (OSError, ValueError):\n        return False", "        return path.is_file()\n    except ValueError:\n        return False")],
        guard_names_no_file_can_have_do_not_stop_the_merge,
    ),
    "the tree is the sample directory's parent": (
        [("tree = Path(report).parent.parent\n", "tree = Path(report).parent.parent.parent\n")],
        guard_pointer_to_any_file_outside,
    ),
}


@pytest.mark.parametrize("name", list(TREE_RULE_MUTANTS))
def test_each_part_of_the_tree_rule_is_needed(name, monkeypatch, tmp_path):
    """Each mutant removes one part of the rule; the guard named for it must fail on the mutant and pass on the module."""
    mutations, guard = TREE_RULE_MUTANTS[name]
    guard(pipeline_runner, tmp_path / "real")
    mutant = _mutant_runner(monkeypatch, mutations)
    with pytest.raises((AssertionError, OSError, RuntimeError, ValueError)):
        guard(mutant, tmp_path / "mutant")


# ---------------------------------------------------------------------------------------------
# T266 (decision 30): a web job runs BGC Annotate (`funsuite bgc-annotate`, this server's interpreter) at the same time as
# Chemical Structure, both after BGC Mining, each with the job's whole CPU allocation (decision 39). The job ends when both
# branches have ended; the reports are merged once, after both; a failure in either stops the other's subprocess and fails
# the job; a cancel lets the running steps finish and starts no other.
# ---------------------------------------------------------------------------------------------


def _wait_for_log(reporter, text: str, within_s: float = 10.0) -> None:
    """Block until a line of the job log contains ``text`` (a stand-in waiting for the other branch)."""
    deadline = time.monotonic() + within_s
    while time.monotonic() < deadline:
        if any(text in line for line in reporter.job_manager.get_job(reporter.job_id).logs):
            return
        time.sleep(0.02)
    raise AssertionError(f"no job log line contains {text!r}")


def _fake_bgc_annotate_python(root: Path, body: str) -> Path:
    """A stand-in for this server's interpreter as `bgc_annotate_python()` gives it: a shell script that runs ``body``."""
    script = root / "annotate-python"
    script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def _gone(pid: int, within_s: float = 5.0) -> bool:
    deadline = time.monotonic() + within_s
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def _pid(pid_file: Path, within_s: float = 10.0) -> int:
    deadline = time.monotonic() + within_s
    while not (pid_file.is_file() and pid_file.read_text().strip()):
        assert time.monotonic() < deadline, f"{pid_file} was never written"
        time.sleep(0.05)
    return int(pid_file.read_text())


#: How long the stand-in of one branch waits for the other branch to reach its own before the test gives up (T315). A hang
#: guard, never the synchronisation: the wait ends when the other branch arrives, or at once when the job's switch is thrown
#: because a branch failed first. On the author's host (10 cores) the two branches reached their stand-ins 0.1 ms apart when
#: idle and at most 31 ms apart (60 meetings) with 20 CPU-bound processes running beside the test; only a runner that never
#: starts the other branch while one runs reaches this bound.
SIDE_BY_SIDE_HANG_GUARD_S = 120.0


class _SideBySide:
    """Where the stand-ins of the two subprocesses a web job starts after BGC Mining meet: BGC Annotate's and Chemical
    Structure's (T266, T315).

    A stand-in calls :meth:`meet` while its subprocess "runs" and returns only once the other branch's stand-in has been
    entered too, so the two meet only when the two subprocesses run at the same time. ``while_both_run`` is called once,
    with the job's reporter, by the second branch to arrive, while the first still waits: what it reads or does happens
    while both subprocesses run and before either branch goes on. Unlike the ``threading.Barrier(2, timeout=10)`` it
    replaces (a time bound used as the synchronisation, which a loaded host could reach), a slow branch is waited for: the
    wait ends when the other branch arrives, when the job's switch (the :class:`~funsuite_bgc_np.reporting.ProcessStop` both commands get)
    is thrown because a branch failed before it arrived, or at :data:`SIDE_BY_SIDE_HANG_GUARD_S`. A stand-in that does not
    meet the other raises an ``AssertionError`` that names the branch that never started, and keeps it in ``problems``
    (the runner turns the error into the job's, so the test reads it here).
    """

    def __init__(self, while_both_run=None) -> None:
        self._changed = threading.Condition()
        self._inside: set[str] = set()
        self._left: set[str] = set()
        self._met = False
        self._while_both_run = while_both_run
        self.problems: list[str] = []

    def meet(self, step: str, reporter, stop) -> None:
        """Called by the stand-in of ``step`` (``"bgc_annotate"`` or ``"chemical_structure"``) with the reporter and the
        ``stop`` switch its command got."""
        (other,) = {"bgc_annotate", "chemical_structure"} - {step}
        with self._changed:
            try:
                self._wait_inside(step_title(step), step_title(other), step, other, reporter, stop)
            except AssertionError as exc:
                self.problems.append(str(exc))
                raise
            finally:
                self._inside.discard(step)
                self._left.add(step)

    def _wait_inside(self, title: str, other_title: str, step: str, other: str, reporter, stop) -> None:
        if other in self._left:
            raise AssertionError(f"{other_title} had ended before {title} started: the two branches did not run at the same time")
        self._inside.add(step)
        if other in self._inside:
            try:
                if self._while_both_run is not None:
                    self._while_both_run(reporter)
            finally:
                self._met = True
                self._changed.notify_all()
            return
        give_up = time.monotonic() + SIDE_BY_SIDE_HANG_GUARD_S
        while not self._met:
            if stop is not None and stop.reason is not None:
                raise AssertionError(f"{other_title} never started while {title} ran: the job was stopped first ({stop.reason})")
            left = give_up - time.monotonic()
            if left <= 0:
                raise AssertionError(
                    f"{other_title} never started while {title} ran (the test gave up after {SIDE_BY_SIDE_HANG_GUARD_S:.0f} s, "
                    "a hang guard)"
                )
            # The meeting is notified; the job's switch has no event to wait on, so the wait wakes now and then to read it.
            self._changed.wait(min(left, 0.05))


def test_bgc_annotate_runs_at_the_same_time_as_chemical_structure_and_reaches_the_dataset(worker, monkeypatch):
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    import sys

    running: list[list[str]] = []

    def while_both_run(reporter):
        # Read while the two subprocesses run, before either branch goes on: read after the meeting, a fast branch could
        # already have moved on to Chemical Classification (a race of the test itself, T316).
        running.append(list(reporter.job_manager.get_job(reporter.job_id).running_stages))

    side_by_side = _SideBySide(while_both_run)  # each stand-in returns only once the other branch is inside its own
    seen: dict[str, Any] = {}

    def meet(step):
        def inside_the_subprocess(reporter, command=None, **kwargs):
            side_by_side.meet(step, reporter, kwargs.get("stop"))
            seen[step] = {"running": running[0], "command": command, **kwargs}

        return inside_the_subprocess

    def bgc_annotate(self, command, **kwargs):
        meet("bgc_annotate")(self, command, **kwargs)
        _bgc_annotate_writes_its_report(self, command, **kwargs)

    job, sample_dir, *_ = _run_steps_3_and_4(
        worker,
        monkeypatch,
        SimpleNamespace(predictions=[], metadata={}),
        bgc_annotate=bgc_annotate,
        hooks={"chemical_structure": meet("chemical_structure")},
    )

    assert not side_by_side.problems, "; ".join(side_by_side.problems)
    assert job.status == "completed", job.error_message
    # Both stages were running at once, in the order of the steps, while each subprocess ran.
    assert seen["bgc_annotate"]["running"] == seen["chemical_structure"]["running"] == ["bgc-annotate", "chemical-structure"]
    # One switch for the two: a failure in either stops the other (ProcessStop).
    assert seen["bgc_annotate"]["stop"] is seen["chemical_structure"]["stop"] is not None
    # `funsuite bgc-annotate` with this server's interpreter, the BGC Mining report this job wrote, the output-contract path,
    # the job's whole allocation, its own log directory and the annotators the record names (decision 21: the defaults
    # whose BGC Mining input the job has; this job runs antiSMASH, so antismash_harvest, T267, and the ones every job runs:
    # interproscan_ingest, T268 and T316, context_ingest, T269, reference_homology, T270, localization, T275,
    # transcription_factors, T276, catalytic_integrity, T277).
    argv = seen["bgc_annotate"]["command"]
    log_dir = Path(argv[argv.index("--log-dir") + 1])
    assert argv == [
        sys.executable, "-m", "funsuite_bgc_np.cli", "bgc-annotate", str(sample_dir / CONSOLIDATED),
        "--output", str(sample_dir / "bgc_annotate" / "bgc_annotate.json"),
        "--cpus", "1",
        "--log-dir", str(log_dir),
        "--annotators=antismash_harvest,interproscan_ingest,context_ingest,reference_homology,eggnog_mapper,kofamscan,dbcan,merops,tcdb,localization,transcription_factors,catalytic_integrity,p450,ec_predictor_hitec,contp,phibase,virulence_families,effector_predict,host_localization,funvfpred,self_resistance,curated_match",
    ]
    assert log_dir.name == "bgc_annotate"
    env = seen["bgc_annotate"]["env"]
    assert env["PYTHONUNBUFFERED"] == "1" and env["OMP_NUM_THREADS"] == "1"
    assert env.get("PYTHONPATH") == os.environ.get("PYTHONPATH")  # the root environment, as the CLI and the rule run it
    from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

    assert seen["bgc_annotate"]["limit"].minutes == TOOL_TIMEOUTS_MIN["bgc_annotate"]  # timeouts.bgc_annotate, as the CLI's
    assert seen["bgc_annotate"]["prefix"] == "[BGC Annotate] "
    # Its card is filled from the report, its stage has a time of its own, and the job ran the five stages.
    card = job.tools["bgc_annotate"]
    assert card.status == "completed" and card.duration == ""
    assert card.log_snippet == (
        "No annotator ran (status no_annotator_run). "
        "Scope: 1 BGC(s), 0 gene(s), 0 distinct protein(s); no gene or BGC summary (reconciliation did not run)"
    )
    assert card.output_artifact == str(sample_dir / "bgc_annotate" / "bgc_annotate.json")
    assert set(job.stage_durations) == {"bgc-mining", "bgc-annotate", "chemical-structure", "chemical-classification", "bioactivity-properties"}
    assert job.running_stages == [] and job.progress_percent == 100
    assert "▶ STEP 2/5 — BGC ANNOTATE AND STEP 3/5 — CHEMICAL STRUCTURE, SIDE BY SIDE" in "\n".join(job.logs)
    assert any(
        line.endswith("Merged the BGC Annotate report (bgc_annotate.json, status no_annotator_run, 0 gene and 0 BGC summaries) into the dataset.")
        for line in job.logs
    )
    # The thresholds record names what BGC Annotate ran with (decision 21).
    record = json.loads((sample_dir / CONSOLIDATED).read_text())["metadata"]["parameters"]
    assert {key: value for key, value in record["bgc_annotate"].items() if key not in ("interproscan", "smips", "eggnog_mapper", "kofamscan", "dbcan", "cupp", "ec_predictor_hitec", "contp", "phibase", "effector_predict", "host_localization", "funvfpred", "curated_match", "merops", "tcdb", "p450", "structure_search")} == {
        "annotators": [
            "antismash_harvest",
            "interproscan_ingest",
            "context_ingest",
            "reference_homology",
            "eggnog_mapper",
            "kofamscan",
            "dbcan",
            "merops",
            "tcdb",
            "localization",
            "transcription_factors",
            "catalytic_integrity",
            "p450",
            "ec_predictor_hitec",
            "contp",
            "phibase",
            "virulence_families",
            "effector_predict",
            "host_localization",
            "funvfpred",
            "self_resistance",
            "curated_match",
        ],
        "thresholds": {
            "tf_known_ortholog_min_identity": 0.40,
            "tf_known_ortholog_min_coverage": 0.60,
            "tf_superfamily_only_counts_as_dbd": True,  # T484
            "integrity_min_model_coverage": 0.70,
            "ref_hit_e1_min_identity": 0.50,
            "ref_hit_e1_min_coverage": 0.80,
            "ref_hit_e3_min_identity": 0.30,
            "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "pathway_membership", "phenotype"],  # T468 (decision 61), T526: no localisation, no other
            "ref_hit_activity_claim_categories": ["activity"],
            "ref_hit_activity_methods": {"MIBiG": ["Activity assay", "Heterologous expression"]},
            "ref_hit_ec_own_evidence_transfers": False,  # T526
            "ec_ref_require_shown_activity": False,  # T526 (decision 61)
            "tcdb_family_min_identity": 0.20,  # T538
            "tcdb_family_min_q_coverage": 0.40,  # T538
            "tcdb_family_min_t_coverage": 0.40,  # T485
            "tcdb_family_coverage_waiver": True,  # T539
            "tcdb_family_coverage_waiver_min_identity": 0.30,  # T539
            "tcdb_subfamily_min_identity": 0.40,
            "tcdb_subfamily_min_coverage": 0.70,
            "tcdb_substrate_min_identity": 0.60,
            "tcdb_substrate_min_coverage": 0.80,
            "p450_reference_min_identity": 0.70,
            "p450_reference_min_coverage": 0.80,
            "p450_project_group_identities": [0.40, 0.55],
            "p450_project_group_min_coverage": 0.80,
            "hitec_min_probability": 0.4,  # T471
            "phibase": TOOL_DEFAULTS["bgc_annotate"]["phibase"],  # T679, T688 (the measured floors)
            "contp_max_distance": 0.55,  # T540
            "contp_substrate_min_probability": 0.034,
            "ko_support_min_score_ratio": 0.5,  # T493
            "eggnog_seed_identity_edges": [0.30, 0.50, 0.70, 0.90, 0.99],  # T487
            "ec_consensus_min_families": 2,  # T474 (decision 58 U2): the EC consensus, policy P17
            "ec_consensus_min_depth": 3,
            "ec_consensus_block_on_degraded": True,
            "ec_ml_min_probability": 0.4,
            "ec_ref_min_coverage": 0.80,
            "ec_depth_default_relation": "R4",
            "ec_depth_by_relation": {
                "R0": [[0.98, 4]],
                "R1": [[0.80, 4], [0.60, 3]],
                "R2": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R3": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R4": [[0.60, 3], [0.40, 2]],
            },
            "product_ref_min_identity_by_relation": {"R0": 0.80, "R1": 0.80, "R2": 0.70, "R3": 0.70, "not_assessed": 0.80},  # T476 (policy P18)
            "product_ref_min_coverage": 0.80,
            "product_own_record_min_identity": 0.98,
            "product_own_record_min_coverage": 0.95,
            "product_family_min_coverage": 0.60,
            "product_enzyme_max_ecs": 2,
            "product_max_inferences": 4,
            "syntenic_min_pair_identity": 0.3,
            "characterized_min_identity": 0.95,
            "characterized_min_coverage": 0.8,
            "characterized_relations": ["R0", "R1", "R2"],
            "taxon_own_record_min_identity": 0.98,  # T437 (the taxon relation of a reference hit)
            "taxon_own_record_min_coverage": 0.95,
            "reference_non_independent_relations": ["R0", "R1", "R2"],
            "mibig_label_min_ref_genes": 3,  # T479, decisions 56 and 58
            "mibig_label_require_core_match": True,
            "mibig_label_min_query_coverage": 0.20,
            "mibig_label_query_coverage_basis": "core",  # T503 (decision 61)
            "mibig_label_min_similarity_one_to_one": 0.50,
            "mibig_entry_min_identity": 0.30,  # T480 (annotation pack, decision 58)
            "mibig_entry_min_matched_genes": 2,  # T523 (decision 61)
            "mibig_entry_min_query_coverage": 0.25,
            "mibig_entry_query_coverage_basis": "core",
            "funbgcs_entry_min_identity": 0.30,  # T598 (curated pack 2026-10-30, decision 68): the FunBGCs side of the same rule
            "funbgcs_entry_min_matched_genes": 2,
            "funbgcs_entry_min_query_coverage": 0.25,
            "funbgcs_entry_query_coverage_basis": "core",
            "curated_collinearity_min_pairs": 3,  # T599
            "starship_min_domain_coverage": 0.5,  # T621
            "deeptmhmm2_min_engine_memory_mb": 15360,  # T482 (annotation pack, decision 58), doubled by T760
            "signalp6_mode": "fast",  # T482
            "go_bulk_transfer_max_terms": 50,  # T483 (annotation pack, decision 58)
            "go_enrichment": {"alpha": 0.05, "min_genes_genome": 3, "min_genes_sequence": 2, "slim_subset": "goslim_yeast", "lowest_listed": 6},  # T792
            "localization_partial_min_fraction": 0.5,  # T481 (annotation pack, decision 58)
            "gpi_proxy_min_ppv": 0.80,  # T481
            # T279: reconciliation's switches of the open decision cards, at the spec's behaviour
            "reconcile_merops_min_unit_coverage": 0.5,  # T340, decided (decision 42)
            "reconcile_class_from_capped_rows": False,  # T477 (annotation pack, decision 58)
            "reconcile_p7_family_level": True,  # T342, decided (decision 42)
            "reconcile_p7_require_tm_source": True,  # T485
            "reconcile_transport_requires_tcdb_and_tm": True,  # T522 (decision 61)
            "reconcile_ignored_reference_databases": [],  # T336
            "reconcile_ignored_annotators": [],  # T338
            "reconcile_ignored_interproscan_members": [],  # T332
        },
        "runs_beside": "chemical_structure",
        "host_context": "unknown",  # T677 D2 (decision 79): the host the job was told about; undeclared by default
        "reference_holdout": {"mode": "none", "exclude_reference_taxon": []},  # T441 (a): a web job runs production (decision 21): no hold-out
        "cpus": 1,
    }
    # decision 41 (T316): the run of the BGC proteins BGC Annotate makes, and SMIPS on it
    assert record["bgc_annotate"]["interproscan"]["scope"] == "the proteins of the consolidated BGCs"
    assert record["bgc_annotate"]["smips"] == {"applications": ["PROSITE-patterns", "SUPERFAMILY", "Pfam", "SMART", "NCBIFAM"]}
    # T271: the eggNOG-mapper release, its data release and the options of every run (decision 33)
    assert record["bgc_annotate"]["eggnog_mapper"]["version"] == "3.0.0-beta6"
    assert record["bgc_annotate"]["eggnog_mapper"]["data_release"] == "3.0"
    # T492: KofamScan's release, its KOfam release and the options of every run
    assert record["bgc_annotate"]["kofamscan"]["version"] == "1.3.0"
    assert record["bgc_annotate"]["kofamscan"]["database_release"] == "2026-09-01"
    # T272: run_dbcan's release, its database release and the options of every run
    assert record["bgc_annotate"]["dbcan"]["version"] == "5.2.9"
    assert record["bgc_annotate"]["dbcan"]["database_release"] == "db_v5-2-9_5-5-2026"
    # T273: the MEROPS release, the pinned library and the DIAMOND options of every search
    assert record["bgc_annotate"]["merops"]["release"] == "12.5" and record["bgc_annotate"]["merops"]["library"] == "meropsscan.lib"
    # T274: the date of the pinned TCDB snapshot and its FASTA
    assert record["bgc_annotate"]["tcdb"]["snapshot_date"] == "2026-11-04" and record["bgc_annotate"]["tcdb"]["fasta"] == "https://www.tcdb.org/public/tcdb"


def test_chemical_classification_waits_for_bgc_annotate_then_the_join_runs_then_steps_4_and_5_start(worker, monkeypatch):
    """T602 (the user's decision of 2026-10-31, "join after both"; the new edge of card T349 is deliberate): Chemical Structure ends first and the branch waits for
    BGC Annotate, which ends later; only then does the join run, and only then do Chemical Classification and Bioactivity & Properties start."""
    seen: dict[str, Any] = {}

    def slow_bgc_annotate(self, command, **kwargs):
        _wait_for_log(self, "Waiting for BGC Annotate")  # Chemical Structure has ended and the branch is waiting
        seen["classification_started"] = any(step_heading("chemical_classification").upper() in line for line in self.job_manager.get_job(self.job_id).logs)
        _bgc_annotate_writes_its_report(self, command, **kwargs)

    job, sample_dir, written, _constructed, called = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), bgc_annotate=slow_bgc_annotate)

    assert job.status == "completed", job.error_message
    assert seen["classification_started"] is False, "Chemical Classification must not start while BGC Annotate runs"
    log = "\n".join(job.logs)
    waiting = log.index("Waiting for BGC Annotate: Chemical Classification and Bioactivity & Properties run on the structure of record")
    annotate_done = log.index(f"Successfully finished {step_position('bgc_annotate')}")
    joined = log.index("Joined Chemical Structure and BGC Annotate")
    classification = log.index(step_heading("chemical_classification").upper())
    assert waiting < annotate_done < joined < classification < log.index("Merging the step reports into the merged dataset")
    assert called["join"] == sample_dir and {3, 4} <= set(written)
    assert "bgc-annotate" in job.stage_durations and job.tools["bgc_annotate"].status == "completed"


def test_a_bgc_annotate_failure_stops_chemical_structure_and_fails_the_job(chemical_structure_job, tmp_path, monkeypatch):
    """The other branch's subprocess is stopped at once (its whole process group), never left to run for hours beside a
    failed job; the job fails with BGC Annotate's reason and shows both stages where it stopped."""
    run, results = chemical_structure_job
    structure_pid = tmp_path / "structure-worker.pid"
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, hang_pid_file=structure_pid)))
    # BGC Annotate fails once the Chemical Structure worker is running (the real stream_command, both branches).
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", REAL_STREAM_COMMAND)
    fake = _fake_bgc_annotate_python(
        tmp_path,
        f'n=0; while [ ! -s "{structure_pid}" ] && [ $n -lt 200 ]; do sleep 0.05; n=$((n+1)); done\n'
        'echo "Traceback (most recent call last):"\necho "RuntimeError: annotator crashed"\nexit 3',
    )
    monkeypatch.setattr(pipeline_runner, "bgc_annotate_python", lambda: fake)

    job = run()

    assert job.status == "failed"
    assert job.error_message.startswith(f"BGC Annotate failed: BGC Annotate (funsuite bgc-annotate) with {fake} exited with 3")
    assert "RuntimeError: annotator crashed" in job.error_message
    assert _gone(_pid(structure_pid)), "the Chemical Structure worker outlived BGC Annotate's failure"
    assert job.running_stages == ["bgc-annotate", "chemical-structure"]  # where the job stopped
    assert job.tools["bgc_annotate"].status == "failed"
    assert job.tools["bgc_annotate"].log_snippet == "funsuite bgc-annotate failed; see the BGC Annotate log"
    assert {status for status, _, _ in _cards(job).values()} == {"failed"}
    from funsuite_bgc_np.server.job_manager import INTERRUPTED_SNIPPET

    assert {snippet for _, snippet, _ in _cards(job).values()} == {INTERRUPTED_SNIPPET}
    structure_log = next((results / SAMPLE / "logs").rglob("chemical_structure/tool_01_*.log"))
    assert "Stopped: BGC Annotate failed" in structure_log.read_text()
    assert "ChemicalClassificationReached" not in job.error_message


def _bgc_annotate_exits_1(level: str | None, write: bool = True):
    """Stand-in for a `funsuite bgc-annotate` that ends with exit 1 (T763): it writes a report whose step level is ``level`` and in which
    InterProScan's annotator failed, as the R. edulis run's did (``write`` false: it writes none), and exits 1."""
    from funsuite_bgc_np.consolidation.models import StepStatus

    def stand_in(self, command, **kwargs):
        if write:
            report = dict(NO_ANNOTATOR_REPORT)
            report["tool_runs"] = [
                *NO_ANNOTATOR_REPORT.get("tool_runs", []),
                {"annotator": "interproscan_ingest", "tool": "InterProScan", "status": "failed", "reason": "1 chunk(s) failed"},
            ]
            if level is not None:
                report["step_status"] = StepStatus(level=level, summary=f"BGC Annotate {level}").model_dump(mode="json")
            out = Path(command[command.index("--output") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report), encoding="utf-8")
        raise subprocess.CalledProcessError(1, command, output="⚠ 1 annotator(s) failed (interproscan_ingest)")

    return stand_in


def test_a_degraded_bgc_annotate_exit_1_lets_the_job_go_on_and_says_so(worker, monkeypatch):
    """T763: exit 1 with a report this job wrote whose level is degraded is a degraded step; the join, Chemical Classification and Bioactivity & Properties run on it."""
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), bgc_annotate=_bgc_annotate_exits_1("degraded"))
    assert job.status == "completed", job.error_message
    assert job.tools["bgc_annotate"].status == "completed"
    assert job.stage_status["bgc-annotate"]["level"] == "degraded"
    (warning,) = [w for w in job.warnings if w.startswith("BGC Annotate finished degraded")]
    assert "exit 1" in warning and "1 annotator(s) failed (interproscan_ingest)" in warning and "the steps after it run on its report" in warning
    assert {"chemical-classification", "bioactivity-properties"} <= set(job.stage_durations)  # the steps after it ran


@pytest.mark.parametrize(
    ("level", "write", "said"),
    [
        ("failed", True, "its report records the level failed"),
        (None, True, "its report records the level not recorded"),
        ("degraded", False, "exited with 1"),
    ],
    ids=["level_failed", "level_not_recorded", "no_report"],
)
def test_an_exit_1_without_a_degraded_report_still_fails_the_job(worker, monkeypatch, level, write, said):
    job, *_ = _run_steps_3_and_4(worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), bgc_annotate=_bgc_annotate_exits_1(level, write))
    assert job.status == "failed" and said in job.error_message
    assert "BGC Annotate (funsuite bgc-annotate)" in job.error_message and "exited with 1" in job.error_message
    assert not any(w.startswith("BGC Annotate finished degraded") for w in job.warnings)
    assert "chemical-classification" not in job.stage_durations


def test_a_chemical_structure_failure_stops_bgc_annotate_and_fails_the_job(chemical_structure_job, tmp_path, monkeypatch):
    run, results = chemical_structure_job
    annotate_pid = tmp_path / "annotate-worker.pid"
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, exit_code=2, wait_for=annotate_pid)))
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", REAL_STREAM_COMMAND)
    fake = _fake_bgc_annotate_python(tmp_path, f'sleep 300 &\necho $! > "{annotate_pid}"\nwait')
    monkeypatch.setattr(pipeline_runner, "bgc_annotate_python", lambda: fake)

    job = run()

    assert job.status == "failed"
    assert "exited with 2" in job.error_message and "RuntimeError: boom" in job.error_message
    assert "BGC Annotate failed" not in job.error_message
    assert _gone(_pid(annotate_pid)), "the BGC Annotate worker outlived Chemical Structure's failure"
    log = "\n".join(job.logs)
    assert "Stopping BGC Annotate: the job fails once it has stopped." in log
    assert "BGC Annotate was stopped: Chemical Structure or a step after it failed." in log
    # Its card was running when the job failed: the job's failure says so.
    assert job.tools["bgc_annotate"].status == "failed"
    assert job.tools["bgc_annotate"].log_snippet.startswith("Stopped: the job failed while this tool was running")
    annotate_log = next((results / SAMPLE / "logs").rglob("bgc_annotate/tool_01_*.log"))
    assert "Stopped: Chemical Structure or a step after it failed" in annotate_log.read_text()
    assert job.running_stages == ["bgc-annotate", "chemical-structure"]


def test_a_bgc_annotate_failure_while_the_branch_waits_fails_the_job_and_steps_4_and_5_never_start(worker, monkeypatch):
    """T602: Chemical Classification waits for BGC Annotate, so BGC Annotate's failure fails the job with its reason before Chemical Classification starts: nothing runs on a structure
    of record that was never decided, and no join is made."""
    import subprocess

    def failing_bgc_annotate(self, command, **kwargs):
        _wait_for_log(self, "Waiting for BGC Annotate")
        raise subprocess.CalledProcessError(4, command, output="RuntimeError: eggNOG-mapper crashed")

    job, sample_dir, written, _constructed, called = _run_steps_3_and_4(
        worker, monkeypatch, SimpleNamespace(predictions=[], metadata={}), bgc_annotate=failing_bgc_annotate
    )

    assert job.status == "failed"
    assert job.error_message.startswith("BGC Annotate failed: BGC Annotate (funsuite bgc-annotate) with ")
    assert "exited with 4" in job.error_message and "eggNOG-mapper crashed" in job.error_message
    assert not written and "join" not in called  # neither Chemical Classification nor Bioactivity & Properties started, and no join was made
    assert job.running_stages == ["bgc-annotate"] or set(job.running_stages) <= {"bgc-annotate", "chemical-structure"}
    assert "chemical-structure" in job.stage_durations and "chemical-classification" not in job.stage_durations
    # Nothing was merged: the dataset is what BGC Mining wrote, and no merged dataset was written.
    assert "structure_prediction" not in json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]
    assert not (sample_dir / MERGED).exists()


def _meet_when_the_worker_runs(monkeypatch, side_by_side: _SideBySide) -> None:
    """Make each real `funsuite` subprocess stand-in reach ``side_by_side`` once its worker runs: when it prints
    ``stand-in worker <pid>`` (T305). The meeting happens in the thread that reads the command's output, while the
    subprocess and its worker run, and the second branch to arrive does ``while_both_run`` there."""
    real_run_command = pipeline_runner.JobPipelineReporter.run_command

    def run_command(self, command, *, on_line=None, stop=None, **kwargs):
        step = "bgc_annotate" if "bgc-annotate" in [str(part) for part in command] else "chemical_structure"

        def line(text):
            if on_line is not None:
                on_line(text)
            if text.startswith("stand-in worker "):
                side_by_side.meet(step, self, stop)

        return real_run_command(self, command, on_line=line, stop=stop, **kwargs)

    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "run_command", run_command)


def _cancel(reporter) -> None:
    assert reporter.job_manager.cancel_job(reporter.job_id)


def test_a_cancel_while_both_run_stops_both_subprocesses_and_starts_nothing_after_them(chemical_structure_job, tmp_path, monkeypatch):
    """T305 (decision 42, option A): a cancel throws the job's stop switch. The BGC Annotate and Chemical Structure
    subprocesses are terminated at once, each with the worker it started (the whole process group), their cards say
    the job was cancelled, nothing after them starts, nothing is merged and the job stays `cancelled`. Before T305 a
    cancel let both run to their end."""
    from funsuite_bgc_np.server.job_manager import CANCELLED_SNIPPET

    run, results = chemical_structure_job
    annotate_pid, structure_pid = tmp_path / "annotate-worker.pid", tmp_path / "structure-worker.pid"
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(_fake_raichu_env(tmp_path, hang_pid_file=structure_pid)))
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", REAL_STREAM_COMMAND)
    fake = _fake_bgc_annotate_python(tmp_path, f'sleep 300 &\necho $! > "{annotate_pid}"\necho "stand-in worker $!"\nwait')
    monkeypatch.setattr(pipeline_runner, "bgc_annotate_python", lambda: fake)
    # The cancel is made while both subprocesses and their workers run (the second branch to arrive makes it): no time
    # bound decides when.
    side_by_side = _SideBySide(_cancel)
    _meet_when_the_worker_runs(monkeypatch, side_by_side)

    job = run()

    assert not side_by_side.problems, "; ".join(side_by_side.problems)
    assert job.status == "cancelled" and job.error_message is None and job.results_path is None
    # Both subprocess groups were terminated: the worker each started is gone (each would sleep 300 s).
    assert _gone(_pid(annotate_pid)), "the BGC Annotate worker outlived the cancel"
    assert _gone(_pid(structure_pid)), "the Chemical Structure worker outlived the cancel"
    # Their cards say why they stopped; nothing after them started (Chemical Classification's stub would fail the job).
    assert (job.tools["bgc_annotate"].status, job.tools["bgc_annotate"].log_snippet) == ("stopped", CANCELLED_SNIPPET)
    assert set(_cards(job).values()) == {("stopped", CANCELLED_SNIPPET, "")}
    assert {job.tools[t].status for t in ("npclassifier", "classyfire", "pikachu", "admet_ai")} == {"pending"}
    assert "bgcmac" not in job.tools
    assert job.running_stages == ["bgc-annotate", "chemical-structure"]  # where the job stopped
    log = "\n".join(job.logs)
    assert "Stopping the job's 2 running subprocess(es) now, with the tools they started" in log
    assert "BGC Annotate was stopped: the job was cancelled." in log
    assert "Chemical Structure was stopped: the job was cancelled." in log
    assert "Chemical Classification started" not in log
    for tool_log in ("bgc_annotate/tool_01_*.log", "chemical_structure/tool_01_*.log"):
        assert "Stopped: the job was cancelled" in next((results / SAMPLE / "logs").rglob(tool_log)).read_text()
    # Neither wrote a report, and the dataset is what BGC Mining wrote.
    assert not (results / SAMPLE / "bgc_annotate" / "bgc_annotate.json").exists()
    assert not (results / SAMPLE / "chemical_structure" / "chemical_structure.json").exists()
    assert "structure_prediction" not in json.loads((results / SAMPLE / CONSOLIDATED).read_text())["bgcs"][0]


def test_a_cancel_while_both_run_stops_bgc_annotate_at_once_and_steps_4_and_5_never_start(worker, tmp_path, monkeypatch):
    """T305, T602: a cancel made while the two subprocesses run terminates BGC Annotate's at once (the switch the cancel threw is not taken for BGC Annotate's failure); Chemical
    Structure's stand-in ends, and the job stops there: it neither waits for BGC Annotate nor joins, and Chemical Classification never starts (Chemical Classification and Bioactivity & Properties run on the join)."""
    from funsuite_bgc_np.server.job_manager import CANCELLED_SNIPPET

    annotate_pid = tmp_path / "annotate-worker.pid"
    fake = _fake_bgc_annotate_python(tmp_path, f'sleep 300 &\necho $! > "{annotate_pid}"\necho "stand-in worker $!"\nwait')
    monkeypatch.setattr(pipeline_runner, "bgc_annotate_python", lambda: fake)
    side_by_side = _SideBySide(_cancel)
    _meet_when_the_worker_runs(monkeypatch, side_by_side)

    def chemical_structure_meets_bgc_annotate(reporter, *_args, **_kwargs):
        side_by_side.meet("chemical_structure", reporter, reporter.job_manager.get_job(reporter.job_id).stop)

    job, sample_dir, written, _constructed, called = _run_steps_3_and_4(
        worker,
        monkeypatch,
        SimpleNamespace(predictions=[], metadata={}),
        bgc_annotate=REAL_STREAM_COMMAND,
        hooks={"chemical_structure": chemical_structure_meets_bgc_annotate},
    )

    assert not side_by_side.problems, "; ".join(side_by_side.problems)
    assert job.status == "cancelled" and job.error_message is None and job.results_path is None
    assert _gone(_pid(annotate_pid)), "the BGC Annotate worker outlived the cancel"
    assert (job.tools["bgc_annotate"].status, job.tools["bgc_annotate"].log_snippet) == ("stopped", CANCELLED_SNIPPET)
    assert not written and "join" not in called  # Chemical Classification and Bioactivity & Properties never started, and no join was made
    assert "bgcmac" not in job.tools  # retired from the web (decision 55, T455)
    log = "\n".join(job.logs)
    assert "Stopping the job's 1 running subprocess(es) now" in log
    assert "BGC Annotate was stopped: the job was cancelled." in log
    assert "Pipeline aborted after Step 3/5 — Chemical Structure." in log
    assert "structure_prediction" not in json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]


def test_a_cancel_during_the_chemical_structure_preflight_starts_no_subprocess(chemical_structure_job, tmp_path, monkeypatch):
    """A cancel made before the Chemical Structure subprocess starts (its pre-flight runs a few seconds): it is not
    started, and its cards say they did not run."""
    run, _results = chemical_structure_job
    prefix = _fake_raichu_env(tmp_path)
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(prefix))

    def cancel_in_the_preflight(jm, jid, rep, step, tools, **kwargs):
        if step == "chemical_structure":
            assert jm.cancel_job(jid)

    monkeypatch.setattr(pipeline_runner, "_preflight", cancel_in_the_preflight)

    job = run()

    assert job.status == "cancelled" and job.error_message is None
    assert not (prefix / "argv.txt").exists(), "funsuite chemical-structure was started after the cancel"
    assert {status for status, _, _ in _cards(job).values()} == {"pending"}
    assert "Pipeline aborted before Step 3/5 — Chemical Structure." in "\n".join(job.logs)


def test_cancel_job_stops_the_running_cards_of_the_subprocess_stages_and_answers_before_the_processes_end(tmp_path):
    """T305: `cancel_job` throws the job's switch and returns at once (the HTTP answer of `POST /api/pipeline/stop`); the
    cards of BGC Annotate and Chemical Structure that were running say the job was cancelled now, before the worker reads
    the switch (the progress page stops polling at `cancelled`), while a card of a step that runs in this process keeps
    running until that step ends."""
    import subprocess

    from funsuite_bgc_np.server.job_manager import CANCELLED_REASON, CANCELLED_SNIPPET

    jm = JobManager()
    job = jm.create_job(job_id="job-t305", sample_name=SAMPLE, input_path="in", output_dir="out")
    jm.start_job("job-t305")
    for stage in ("bgc-mining", "bgc-annotate", "chemical-structure"):
        jm.set_stage_running("job-t305", stage)
    for card in ("antismash", "bgc_annotate", "tractability", "raichu"):
        jm.update_tool_status("job-t305", card, "running")
    # A command of the job's switch: a `funsuite` subprocess stand-in in a session of its own.
    worker = subprocess.Popen(["/bin/sleep", "300"], start_new_session=True)
    with job.stop.guard(worker):
        assert jm.cancel_job("job-t305") is True
        assert job.status == "cancelled" and job.stop.reason == CANCELLED_REASON
        assert {card: (job.tools[card].status, job.tools[card].log_snippet) for card in ("bgc_annotate", "tractability", "raichu")} == {
            card: ("stopped", CANCELLED_SNIPPET) for card in ("bgc_annotate", "tractability", "raichu")
        }
        assert job.tools["antismash"].status == "running"  # BGC Mining runs in this process: its tool ends first
        assert job.tools["stachelhaus_nn"].status == "pending"  # a card that was not running is left alone
        assert worker.wait(timeout=60) == -15  # terminated by the thread the cancel started (a hang guard, not a wait)
    log = "\n".join(job.logs)
    assert "Pipeline cancellation requested by user." in log
    assert "Stopping the job's 1 running subprocess(es) now, with the tools they started; a step that runs in this server's process ends first" in log
    # A job that is no longer running is not cancelled again, and a cancel throws no switch of a finished job.
    assert jm.cancel_job("job-t305") is False
    done = jm.create_job(job_id="job-done", sample_name=SAMPLE, input_path="in", output_dir="out")
    jm.complete_job("job-done", results_path="r")
    assert jm.cancel_job("job-done") is False and done.stop.reason is None


def test_bgc_annotate_stopped_by_a_cancel_says_so_on_its_card_even_if_it_started_after_the_cancel(tmp_path, monkeypatch):
    """The branch words its card from the reason its command was stopped for (T305): a command started after the cancel
    is stopped at once by the thrown switch, and its card, set running when it started, ends `stopped` too."""
    from funsuite_bgc_np.reporting import CommandStopped
    from funsuite_bgc_np.server.job_manager import CANCELLED_REASON, CANCELLED_SNIPPET

    jm = JobManager()
    job = jm.create_job(job_id="job-t305", sample_name=SAMPLE, input_path="in", output_dir="out")
    jm.start_job("job-t305")
    jm.cancel_job("job-t305")
    reporter = pipeline_runner.JobPipelineReporter(job_id="job-t305", job_manager=jm, log_root=tmp_path / "logs")

    def stopped_at_once(self, command, **kwargs):
        assert kwargs["stop"] is job.stop
        raise CommandStopped(kwargs["stop"].reason, command)

    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", stopped_at_once)
    branch = pipeline_runner._AnnotateBranch(
        jm, "job-t305", reporter, consolidated_json=tmp_path / "c.json", sample_out_dir=tmp_path, cpus=1, stop=job.stop
    )
    branch.run()
    assert branch.stopped and branch.error is None and job.stop.reason == CANCELLED_REASON
    assert (job.tools["bgc_annotate"].status, job.tools["bgc_annotate"].log_snippet) == ("stopped", CANCELLED_SNIPPET)
    assert "BGC Annotate was stopped: the job was cancelled." in "\n".join(job.logs)


def test_the_web_lists_every_card_status_the_server_writes():
    """`stopped` (T305) joined the card statuses: the progress page's type lists the server's, and words each one."""
    from funsuite_bgc_np.server.job_manager import TOOL_STATUSES

    api = (Path(__file__).resolve().parents[1] / "web" / "src" / "services" / "api.ts").read_text(encoding="utf-8")
    union = re.search(r"interface ToolTelemetry \{.*?\n  status: ([^;]+);", api, re.S)
    assert union is not None
    assert tuple(re.findall(r"'([a-z]+)'", union.group(1))) == TOOL_STATUSES


class _NeedsChamois:
    """A stand-in annotator that exists in these tests only: a default annotator whose tool is not installed here."""

    name = "dbcan"
    tool = "run_dbcan"
    required_tools = ("chamois",)


def test_a_job_whose_annotators_are_not_installed_fails_at_the_preflight_before_bgc_mining(worker, monkeypatch):
    from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator

    class NeedsChamois(_NeedsChamois, Annotator):
        def describe(self, context):
            raise AssertionError("never described: the pre-flight stops the job first")

        def annotate(self, proteins, workdir, context):
            raise AssertionError("never run")

    monkeypatch.setitem(ANNOTATORS, "dbcan", NeedsChamois)
    for name in ("interproscan_ingest", "reference_homology", "eggnog_mapper", "kofamscan", "merops", "tcdb", "localization", "transcription_factors", "catalytic_integrity", "p450", "ec_predictor_hitec", "contp", "phibase", "virulence_families", "effector_predict", "host_localization", "funvfpred", "self_resistance", "curated_match"):  # verified elsewhere
        monkeypatch.delitem(ANNOTATORS, name)
    monkeypatch.setattr(
        pipeline_runner,
        "_preflight",
        lambda jm, jid, rep, step, tools, **kw: REAL_PREFLIGHT(jm, jid, rep, step, tools, **kw) if step == "bgc_annotate" else None,
    )
    mined: list[Any] = []
    monkeypatch.setattr(AntiSMASHTool, "run", lambda self, *a, **k: mined.append(a))
    run, _results = worker

    job = run()

    assert job.status == "failed" and mined == []
    assert "chamois" in job.error_message and "funsuite setup" in job.error_message
    assert any("Pre-flight verification (Step 2/5): chamois" in line for line in job.logs)
    # The record and the command follow the annotators the specification runs by default (those whose BGC Mining input
    # the job has: antiSMASH is among its tools, so antismash_harvest too, and context_ingest, which needs no tool).
    assert _parameters()["bgc_annotate"]["annotators"] == ["antismash_harvest", "context_ingest", "dbcan"]


@pytest.mark.parametrize("installed", [False, True])
def test_a_licensed_tool_of_an_annotator_is_verified_when_chosen_and_said_not_chosen_otherwise(worker, monkeypatch, installed):
    """T275, T668: an annotator's optional licensed tool (DeepLoc 2.1 of localization) is not verified when the user did not
    choose it at setup, and the job's log says "not chosen at setup"; chosen, it is verified with the others."""
    from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator
    from funsuite_bgc_np.bgc_annotate import annotator as annotator_module

    class NeedsChamoisMaybeDeepLoc(_NeedsChamois, Annotator):
        optional_licensed_tools = ("deeploc2",)

        def describe(self, context):
            raise AssertionError("never described: the pre-flight stops the job first")

        def annotate(self, proteins, workdir, context):
            raise AssertionError("never run")

    monkeypatch.setitem(ANNOTATORS, "dbcan", NeedsChamoisMaybeDeepLoc)
    for name in ("interproscan_ingest", "reference_homology", "eggnog_mapper", "kofamscan", "merops", "tcdb", "localization", "transcription_factors", "catalytic_integrity", "p450", "ec_predictor_hitec", "contp", "phibase", "virulence_families", "effector_predict", "host_localization", "funvfpred", "self_resistance", "curated_match"):  # verified elsewhere
        monkeypatch.delitem(ANNOTATORS, name)
    verified: list[list[str]] = []

    def preflight(jm, jid, rep, step, tools, **kw):
        if step == "bgc_annotate":
            verified.append(list(tools))
            return REAL_PREFLIGHT(jm, jid, rep, step, tools, **kw)

    monkeypatch.setattr(pipeline_runner, "_preflight", preflight)
    monkeypatch.setattr(AntiSMASHTool, "run", lambda self, *a, **k: None)
    if installed:
        monkeypatch.setattr(annotator_module, "is_requested", lambda tool: True)
    run, _results = worker
    job = run()
    absent = "Pre-flight verification (Step 2/5): deeploc2: not chosen at setup"
    assert job.status == "failed" and "chamois" in job.error_message  # the stand-in's required tool stops the job
    if installed:
        assert verified == [["chamois", "deeploc2"]] and not any(absent in line for line in job.logs)
    else:
        assert verified == [["chamois"]] and any(absent in line for line in job.logs)


def test_a_job_that_asks_for_cupp_runs_the_opt_in_annotator_and_records_what_it_runs_with():
    """T339 (decision 42; decision 38's opt-in pattern): the job's cupp option adds the cupp annotator to the defaults, in
    the vocabulary's order, and the record names CUPP's pinned release, library and options (a copy of the table)."""
    from funsuite_bgc_np.cupp import ARCHIVE
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    record = _parameters(cupp=True, cpus=3)["bgc_annotate"]
    assert record["annotators"][record["annotators"].index("dbcan") + 1] == "cupp"
    assert record["cupp"] == {
        "requested": True,
        "version": "4.0.0",
        "library_version": "2023.1",
        "zenodo_record": "23248714",
        "archive_sha256": ARCHIVE[2],
        "options": TOOL_DEFAULTS["cupp"],
    }
    assert record["cupp"]["options"] is not TOOL_DEFAULTS["cupp"]
    command = pipeline_runner.bgc_annotate_command(Path("/py"), Path("/c.json"), Path("/s"), Path("/l"), 3, record["annotators"])
    assert ",dbcan,cupp,merops," in command[-1]


def test_the_bgc_annotate_record_and_command_name_the_defaults_and_the_jobs_cpus(tmp_path):
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    record = _parameters(cpus=3)["bgc_annotate"]
    assert {key: record[key] for key in record if key not in ("interproscan", "smips", "eggnog_mapper", "kofamscan", "dbcan", "cupp", "ec_predictor_hitec", "contp", "phibase", "effector_predict", "host_localization", "funvfpred", "curated_match", "merops", "tcdb", "p450", "structure_search")} == {
        "annotators": [
            "antismash_harvest",
            "interproscan_ingest",
            "context_ingest",
            "reference_homology",
            "eggnog_mapper",
            "kofamscan",
            "dbcan",
            "merops",
            "tcdb",
            "localization",
            "transcription_factors",
            "catalytic_integrity",
            "p450",
            "ec_predictor_hitec",
            "contp",
            "phibase",
            "virulence_families",
            "effector_predict",
            "host_localization",
            "funvfpred",
            "self_resistance",
            "curated_match",
        ],
        "thresholds": {
            "tf_known_ortholog_min_identity": 0.40,
            "tf_known_ortholog_min_coverage": 0.60,
            "tf_superfamily_only_counts_as_dbd": True,  # T484
            "integrity_min_model_coverage": 0.70,
            "ref_hit_e1_min_identity": 0.50,
            "ref_hit_e1_min_coverage": 0.80,
            "ref_hit_e3_min_identity": 0.30,
            "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "pathway_membership", "phenotype"],  # T468 (decision 61), T526: no localisation, no other
            "ref_hit_activity_claim_categories": ["activity"],
            "ref_hit_activity_methods": {"MIBiG": ["Activity assay", "Heterologous expression"]},
            "ref_hit_ec_own_evidence_transfers": False,  # T526
            "ec_ref_require_shown_activity": False,  # T526 (decision 61)
            "tcdb_family_min_identity": 0.20,  # T538
            "tcdb_family_min_q_coverage": 0.40,  # T538
            "tcdb_family_min_t_coverage": 0.40,  # T485
            "tcdb_family_coverage_waiver": True,  # T539
            "tcdb_family_coverage_waiver_min_identity": 0.30,  # T539
            "tcdb_subfamily_min_identity": 0.40,
            "tcdb_subfamily_min_coverage": 0.70,
            "tcdb_substrate_min_identity": 0.60,
            "tcdb_substrate_min_coverage": 0.80,
            "p450_reference_min_identity": 0.70,
            "p450_reference_min_coverage": 0.80,
            "p450_project_group_identities": [0.40, 0.55],
            "p450_project_group_min_coverage": 0.80,
            "hitec_min_probability": 0.4,  # T471
            "phibase": TOOL_DEFAULTS["bgc_annotate"]["phibase"],  # T679, T688 (the measured floors)
            "contp_max_distance": 0.55,  # T540
            "contp_substrate_min_probability": 0.034,
            "ko_support_min_score_ratio": 0.5,  # T493
            "eggnog_seed_identity_edges": [0.30, 0.50, 0.70, 0.90, 0.99],  # T487
            "ec_consensus_min_families": 2,  # T474 (decision 58 U2): the EC consensus, policy P17
            "ec_consensus_min_depth": 3,
            "ec_consensus_block_on_degraded": True,
            "ec_ml_min_probability": 0.4,
            "ec_ref_min_coverage": 0.80,
            "ec_depth_default_relation": "R4",
            "ec_depth_by_relation": {
                "R0": [[0.98, 4]],
                "R1": [[0.80, 4], [0.60, 3]],
                "R2": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R3": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R4": [[0.60, 3], [0.40, 2]],
            },
            "product_ref_min_identity_by_relation": {"R0": 0.80, "R1": 0.80, "R2": 0.70, "R3": 0.70, "not_assessed": 0.80},  # T476 (policy P18)
            "product_ref_min_coverage": 0.80,
            "product_own_record_min_identity": 0.98,
            "product_own_record_min_coverage": 0.95,
            "product_family_min_coverage": 0.60,
            "product_enzyme_max_ecs": 2,
            "product_max_inferences": 4,
            "syntenic_min_pair_identity": 0.3,
            "characterized_min_identity": 0.95,
            "characterized_min_coverage": 0.8,
            "characterized_relations": ["R0", "R1", "R2"],
            "taxon_own_record_min_identity": 0.98,  # T437 (the taxon relation of a reference hit)
            "taxon_own_record_min_coverage": 0.95,
            "reference_non_independent_relations": ["R0", "R1", "R2"],
            "mibig_label_min_ref_genes": 3,  # T479, decisions 56 and 58
            "mibig_label_require_core_match": True,
            "mibig_label_min_query_coverage": 0.20,
            "mibig_label_query_coverage_basis": "core",  # T503 (decision 61)
            "mibig_label_min_similarity_one_to_one": 0.50,
            "mibig_entry_min_identity": 0.30,  # T480 (annotation pack, decision 58)
            "mibig_entry_min_matched_genes": 2,  # T523 (decision 61)
            "mibig_entry_min_query_coverage": 0.25,
            "mibig_entry_query_coverage_basis": "core",
            "funbgcs_entry_min_identity": 0.30,  # T598 (curated pack 2026-10-30, decision 68): the FunBGCs side of the same rule
            "funbgcs_entry_min_matched_genes": 2,
            "funbgcs_entry_min_query_coverage": 0.25,
            "funbgcs_entry_query_coverage_basis": "core",
            "curated_collinearity_min_pairs": 3,  # T599
            "starship_min_domain_coverage": 0.5,  # T621
            "deeptmhmm2_min_engine_memory_mb": 15360,  # T482 (annotation pack, decision 58), doubled by T760
            "signalp6_mode": "fast",  # T482
            "go_bulk_transfer_max_terms": 50,  # T483 (annotation pack, decision 58)
            "go_enrichment": {"alpha": 0.05, "min_genes_genome": 3, "min_genes_sequence": 2, "slim_subset": "goslim_yeast", "lowest_listed": 6},  # T792
            "localization_partial_min_fraction": 0.5,  # T481 (annotation pack, decision 58)
            "gpi_proxy_min_ppv": 0.80,  # T481
            # T279: reconciliation's switches of the open decision cards, at the spec's behaviour
            "reconcile_merops_min_unit_coverage": 0.5,  # T340, decided (decision 42)
            "reconcile_class_from_capped_rows": False,  # T477 (annotation pack, decision 58)
            "reconcile_p7_family_level": True,  # T342, decided (decision 42)
            "reconcile_p7_require_tm_source": True,  # T485
            "reconcile_transport_requires_tcdb_and_tm": True,  # T522 (decision 61)
            "reconcile_ignored_reference_databases": [],  # T336
            "reconcile_ignored_annotators": [],  # T338
            "reconcile_ignored_interproscan_members": [],  # T332
        },
        "runs_beside": "chemical_structure",
        "host_context": "unknown",  # T677 D2 (decision 79): the host the job was told about; undeclared by default
        "reference_holdout": {"mode": "none", "exclude_reference_taxon": []},  # T441 (a): a web job runs production (decision 21): no hold-out
        "cpus": 3,
    }
    from funsuite_bgc_np.bgc_annotate import default_annotator_names
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    # the annotators' thresholds (T276), copied from the table, never retyped
    assert record["thresholds"] == TOOL_DEFAULTS["bgc_annotate"] and record["thresholds"] is not TOOL_DEFAULTS["bgc_annotate"]
    # T271: eggNOG-mapper's pinned release and the options of every run, copied from the table, never retyped
    # T594: the search is of the Fungi-only database at DIAMOND's default sensitivity (the launcher's opt-in box makes it sensitive)
    assert record["eggnog_mapper"] == {
        "version": "3.0.0-beta6",
        "commit": "b3757a6d226047527a729546e58ff530d76a5d7d",
        "eggnog": "7.0.0",
        "data_release": "3.0",
        "sensitive": False,
        "options": TOOL_DEFAULTS["eggnog_mapper"],
        "database": {
            "scope": "fungi",
            "taxid": 4751,
            "file": "eggnog_proteins.fungi.dmnd",
            "method": "funsuite-heuristic:eggnog-fungi-subset",
            "note": record["eggnog_mapper"]["database"]["note"],
        },
    }
    assert "non-fungal ortholog is not found" in record["eggnog_mapper"]["database"]["note"]
    assert record["eggnog_mapper"]["options"] is not TOOL_DEFAULTS["eggnog_mapper"]
    # T492: KofamScan's pinned release, its KOfam release and the options of every run, copied from the table
    assert record["kofamscan"] == {
        "version": "1.3.0",
        "commit": "62cee3943aa28b96f498150f5e0bb2d7c498e648",
        "database_release": "2026-09-01",
        "options": TOOL_DEFAULTS["kofamscan"],
    }
    assert record["kofamscan"]["options"] is not TOOL_DEFAULTS["kofamscan"]
    # T272: run_dbcan's pinned release, its database release and the options of every run, copied from the table
    assert record["dbcan"] == {
        "version": "5.2.9",
        "commit": "614c93f896939042ae5bd574b9c6b971e80803f6",
        "database_release": "db_v5-2-9_5-5-2026",
        "options": TOOL_DEFAULTS["dbcan"],
    }
    assert record["dbcan"]["options"] is not TOOL_DEFAULTS["dbcan"]
    # T339: CUPP is opt-in: a job that did not ask for it says so and records no number of it
    assert record["cupp"] == {"requested": False} and "cupp" not in record["annotators"]
    # T278: the pinned MMseqs2 of the P450 project groups and the housekeeping classes the p450 annotator reads
    from funsuite_bgc_np.bgc_annotate.p450 import housekeeping_sha256

    assert record["p450"] == {
        "mmseqs2": "18.8cc5c",
        "housekeeping": {
            "file": "resources/p450/housekeeping.yaml",
            "sha256": housekeeping_sha256(),
            "version": "1",
            "read_on": "2026-10-21",
            "uniprot_release": "2026_03",
        },
    }
    # T273: the MEROPS release, its pinned library and the DIAMOND options of every search, copied from the table
    assert record["merops"] == {
        "release": "12.5",
        "library": "meropsscan.lib",
        "library_sha256": "300ef75b17323d92baa13c1028f5049f60ff0b3afb75eb2337b08efac0ac8439",
        "options": TOOL_DEFAULTS["merops"],
    }
    assert record["merops"]["options"] is not TOOL_DEFAULTS["merops"]
    # T274: the date of the pinned TCDB snapshot, its FASTA and the DIAMOND options of every search, copied from the table;
    # the identity and coverages of each TC level are the tcdb_* thresholds
    assert record["tcdb"] == {
        "snapshot_date": "2026-11-04",
        "fasta": "https://www.tcdb.org/public/tcdb",
        "fasta_sha256": "b0c74f910da3ab4b80180561ef6878ea471dbd4afcb497c1d6fe24dd0b30b360",
        "options": TOOL_DEFAULTS["tcdb"],
    }
    assert record["tcdb"]["options"] is not TOOL_DEFAULTS["tcdb"]
    assert {key: value for key, value in record["thresholds"].items() if key.startswith("tcdb_")} == {
        "tcdb_family_min_identity": 0.20,  # T538
        "tcdb_family_min_q_coverage": 0.40,  # T538
        "tcdb_family_min_t_coverage": 0.40,  # T485
        "tcdb_family_coverage_waiver": True,  # T539
        "tcdb_family_coverage_waiver_min_identity": 0.30,  # T539
        "tcdb_subfamily_min_identity": 0.40,
        "tcdb_subfamily_min_coverage": 0.70,
        "tcdb_substrate_min_identity": 0.60,
        "tcdb_substrate_min_coverage": 0.80,
    }
    # T278: the P450 reference identity and coverage (spec P1) and the project-group identities and coverage
    assert {key: value for key, value in record["thresholds"].items() if key.startswith("p450_")} == {
        "p450_reference_min_identity": 0.70,
        "p450_reference_min_coverage": 0.80,
        "p450_project_group_identities": [0.40, 0.55],
        "p450_project_group_min_coverage": 0.80,
    }
    # A job with antiSMASH among its BGC Mining tools runs every default annotator: interproscan_ingest runs InterProScan
    # and SMIPS on the BGC proteins (T268, T316, decision 41), localization (T275), transcription_factors (T276),
    # catalytic_integrity (T277) and p450 (T278) read that run, context_ingest reads the consolidated report every job has
    # (T269), and reference_homology (T270) searches the BGC proteins of that report.
    with_run = _parameters(mining_tools=ALL_MINING_TOOLS)["bgc_annotate"]["annotators"]
    assert with_run == default_annotator_names() == [
        "antismash_harvest",
        "interproscan_ingest",
        "context_ingest",
        "reference_homology",
        "eggnog_mapper",
        "kofamscan",
        "dbcan",
        "merops",
        "tcdb",
        "localization",
        "transcription_factors",
        "catalytic_integrity",
        "p450",
        "ec_predictor_hitec",
        "contp",
        "phibase",
        "virulence_families",
        "effector_predict",
        "host_localization",
        "funvfpred",
        "self_resistance",
        "curated_match",
    ]
    # A job whose BGC Mining runs no antiSMASH has nothing for antismash_harvest to read (T267); the InterProScan
    # annotators need no BGC Mining tool since T316.
    assert _parameters(mining_tools=["funbgcex", "fbgm"])["bgc_annotate"]["annotators"] == [
        "interproscan_ingest",
        "context_ingest",
        "reference_homology",
        "eggnog_mapper",
        "kofamscan",
        "dbcan",
        "merops",
        "tcdb",
        "localization",
        "transcription_factors",
        "catalytic_integrity",
        "p450",
        "ec_predictor_hitec",
        "contp",
        "phibase",
        "virulence_families",
        "effector_predict",
        "host_localization",
        "funvfpred",
        "self_resistance",
        "curated_match",
    ]
    command = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, record["annotators"])
    assert "--timeout-min" not in command and command[-1] == (
        "--annotators=antismash_harvest,interproscan_ingest,context_ingest,reference_homology,eggnog_mapper,kofamscan,dbcan,merops,tcdb,localization,transcription_factors,catalytic_integrity,p450,ec_predictor_hitec,contp,phibase,virulence_families,effector_predict,host_localization,funvfpred,self_resistance,curated_match"
    )
    assert pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3)[-1] == "--annotators="
    from funsuite_bgc_np.cli import build_parser

    assert build_parser().parse_args(["bgc-annotate", "x", "--annotators="]).annotators == ""  # none, never the defaults
    assert command[command.index("--cpus") + 1] == "3"
    # The same allocation as Chemical Structure's command beside it (decision 39: each gets the job's whole allocation).
    structure = pipeline_runner.chemical_structure_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3)
    assert structure[structure.index("--cpus") + 1] == "3"
    assert pipeline_runner.bgc_annotate_python() == Path(__import__("sys").executable)


def test_the_bgc_annotate_card_words_what_the_report_records():
    from funsuite_bgc_np.consolidation.models import BgcAnnotateReport

    def report(**fields):
        return BgcAnnotateReport.model_validate({**NO_ANNOTATOR_REPORT, **fields})

    ran = report(
        status="annotated",
        tool_runs=[
            {
                "annotator": "dbcan",
                "tool": "run_dbcan",
                "tool_version": "5.1.2",
                "version_source": "live",
                "status": "done",
                "keys_searched": 10,
                "keys_with_rows": 3,
            },
            {"annotator": "merops", "tool": "diamond", "status": "not_requested", "reason": "not in this run's list"},
        ],
        metadata={"scope": {"bgcs": 2, "genes": 12, "distinct_sequence_keys": 10}},
    )
    assert pipeline_runner.bgc_annotate_card(ran) == (
        "1 annotator(s) ran (dbcan: 3 of 10 protein(s) with a row). Scope: 2 BGC(s), 12 gene(s), 10 distinct protein(s); "
        "no gene or BGC summary (reconciliation did not run)"
    )
    # T279: reconciliation's own tool run is no annotator of the list; its line says what it decided, or that it failed
    reconcile_run = {
        "annotator": "annotation_reconcile",
        "tool": "funsuite",
        "tool_version": "0.1.0",
        "version_source": "live",
        "status": "failed",
        "reason": "reconciliation failed: ValueError: bad class map",
    }
    failed_reconciliation = report(
        status="annotated", tool_runs=[*[run.model_dump() for run in ran.tool_runs], reconcile_run], metadata={}
    )
    assert pipeline_runner.bgc_annotate_card(failed_reconciliation) == (
        "1 annotator(s) ran (dbcan: 3 of 10 protein(s) with a row); reconciliation failed, no gene or BGC summary "
        "(reconciliation failed: ValueError: bad class map)"
    )
    assert pipeline_runner.bgc_annotate_card(report(metadata={})).startswith("No annotator ran (status no_annotator_run)")
    failed = report(
        tool_runs=[{"annotator": "antismash_harvest", "tool": "antiSMASH", "status": "failed", "reason": "no antiSMASH JSON report"}],
        metadata={},
    )
    assert pipeline_runner.bgc_annotate_card(failed).startswith(
        "No annotator ran (status no_annotator_run); 1 failed (antismash_harvest: no antiSMASH JSON report)"
    )
    reporter = pipeline_runner.JobPipelineReporter.__new__(pipeline_runner.JobPipelineReporter)
    assert reporter._map_tool_id("BGC Annotate (funsuite bgc-annotate)") == "bgc_annotate"
    assert reporter._map_tool_id("BGC Annotate") == "bgc_annotate"
    assert reporter._map_tool_id("Chemical Structure (funsuite chemical-structure)") == "raichu"


def test_a_cancel_during_the_last_step_leaves_the_job_cancelled_and_merges_nothing(worker, monkeypatch):
    """Before T266 a cancel that arrived while Bioactivity & Properties ran was overwritten: the job merged its reports and
    ended `completed`. The job now ends when both branches have, and a cancel then stops it before the merge."""
    reporters: list[Any] = []

    job, sample_dir, written, _constructed, _called = _run_steps_3_and_4(
        worker,
        monkeypatch,
        SimpleNamespace(predictions=[], metadata={}),
        hooks={
            "chemical_structure": lambda reporter, *_args, **_kwargs: reporters.append(reporter),
            4: lambda: reporters[0].job_manager.cancel_job(reporters[0].job_id),
        },
    )

    assert job.status == "cancelled" and 4 in written
    assert job.results_path is None
    assert "Pipeline aborted after its last steps ended: the reports are not merged." in "\n".join(job.logs)
    assert "structure_prediction" not in json.loads((sample_dir / CONSOLIDATED).read_text())["bgcs"][0]


# ---------------------------------------------------------------------------------------------
# The genome-wide InterProScan run in a web job (T256, decisions 21, 32 and 35)
# ---------------------------------------------------------------------------------------------


def test_the_record_states_bgc_annotates_interproscan_run_as_the_annotator_runs_it(monkeypatch):
    """Decision 41 (T316): the run of the BGC proteins is BGC Annotate's; BGC Mining's record names no InterProScan."""
    from funsuite_bgc_np import interproscan

    monkeypatch.setattr(interproscan, "licensed_member_settings", lambda: {})
    record = _parameters(mining_tools=ALL_MINING_TOOLS)["bgc_annotate"]
    run = _cli_commands()["interproscan"].parse_args(["sample"])
    assert record["interproscan"] == {
        "scope": "the proteins of the consolidated BGCs",
        "release": interproscan.INTERPROSCAN_VERSION,
        "interpro": interproscan.INTERPRO_DATA_VERSION,
        "applications": list(interproscan.DEFAULT_APPLICATIONS),  # every member installed: the web leaves none out
        "skip_deep_learning": run.skip_deep_learning,
        "goterms": True,
        "pathways": True,
        "formats": ["json", "tsv"],
        "precalc_lookup": run.precalc_lookup,
    }
    assert record["smips"] == {"applications": ["PROSITE-patterns", "SUPERFAMILY", "Pfam", "SMART", "NCBIFAM"]}
    assert "interproscan" not in _parameters()["bgc_mining"]
    assert not hasattr(pipeline_runner, "interproscan_card_status"), "BGC Mining has no InterProScan card any more"


def test_the_bigscape_card_of_one_genome_counts_reference_families_and_never_gcfs():
    """T451: the card's line is worded from ``metadata.bigscape`` alone; a cohort run and a record written before T451 keep the GCF wording."""
    from funsuite_bgc_np.server.pipeline_runner import _bigscape_card_text

    base = {"method": "upstream:big-scape@2.0.3", "classify": "category", "cutoff": 0.3, "records_staged": 123, "records_in_gcfs": 44, "gcf_count": 20}
    one = _bigscape_card_text({**base, "genomes": 1, "gcf_reported": False, "mibig_version": "4.0", "bgcs_with_reference_family": 17})
    assert "GCF" not in one and "17 BGC(s) share a family with a MIBiG 4.0 entry" in one and "one genome: no gcf_id" in one
    assert "no MIBiG references were compared" in _bigscape_card_text({**base, "genomes": 1, "gcf_reported": False})
    assert "20 GCF(s)" in _bigscape_card_text({**base, "genomes": 3, "gcf_reported": True, "mibig_version": "4.0"})
    assert "20 GCF(s)" in _bigscape_card_text(base)
