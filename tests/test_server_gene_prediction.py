"""Opt-in Gene Prediction in a web job: the launcher's request, the stage, the runner, the uploads and the downloads (T553).

``docs/gene_prediction.md`` §9, ``server/gene_prediction_job.py``. Nothing here runs a predictor, reaches NCBI or reads a genome but the small GenBank
files the tests write: the ``funsuite gene-prediction`` subprocess is a stand-in that writes the report of ``tests/gene_prediction_testkit.py``, and the
BGC Mining call is a stand-in that records what it was given.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from gene_prediction_testkit import complete_report, degraded_report, failed_report, zero_genes_report
from test_server import _multipart, _send, build_server

from funsuite_bgc_np.consolidation.models import GenePredictionFiles
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import DEFAULT_STRATEGY
from funsuite_bgc_np.gene_prediction.hand_off import file_sha256
from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary
from funsuite_bgc_np.pipeline_steps import BGC_MINING, GENE_PREDICTION, STEPS, step_heading
from funsuite_bgc_np.reporting import CommandStopped
from funsuite_bgc_np.server import JobManager, pipeline_runner
from funsuite_bgc_np.server import gene_prediction_job as job_module
from funsuite_bgc_np.server.gene_prediction_job import (
    HOST_MODE_FILE,
    HOST_MODE_IDS,
    HOST_MODE_NCBI,
    HOST_MODE_NONE,
    HOST_MODE_OFFLINE,
    HOST_MODELS_UPLOAD_NAME,
    NETWORK_NOTE,
    GenePredictionRefused,
    GenePredictionRequest,
    check_strategy,
    gene_prediction_command,
    gene_prediction_options,
    parse_gene_prediction_request,
    sample_name_problem,
)
from funsuite_bgc_np.server.job_manager import OPT_IN_STAGES, PIPELINE_STAGES, STAGE_TIMED_STAGES, SUBPROCESS_STAGES, stage_of

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the web job verifies its db/ before anything runs, and the command's chain is stood in for
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

REPO = Path(__file__).resolve().parents[1]
SAMPLE = "SSB000004.1"
JOB_ID = "job-t553"
GENEML = "geneml"


def _write_genbank(path: Path, *, records: int = 1, length: int = 3000, features: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    made = []
    for index in range(records):
        record = SeqRecord(
            Seq("ACGT" * (length // 4)),
            id=f"{SAMPLE}" if index == 0 else f"{SAMPLE}_{index + 1}",
            name="SSB",
            description="a small test record",
            annotations={"molecule_type": "DNA", "topology": "linear", "organism": "Penicillium roqueforti"},
        )
        made.append(record)
    SeqIO.write(made, str(path), "genbank")
    return path


# --------------------------------------------------------------------------------------------------------------------
# What the launcher is told


class TestTheOptions:
    def test_the_size_limit_is_the_servers_own_and_not_a_number_of_the_launcher(self) -> None:
        options = gene_prediction_options()
        assert options["max_sequence_bp"] == TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"] == 1_192_580
        assert options["title"] == "Gene Prediction" and options["step"] == GENE_PREDICTION

    def test_the_decided_default_is_listed_first_and_can_run_since_t559(self) -> None:
        strategies = gene_prediction_options()["strategies"]
        assert strategies[0]["id"] == DEFAULT_STRATEGY == "combined" and strategies[0]["kind"] == "default"
        assert strategies[0]["runnable"] and strategies[0]["reason"] is None
        assert {s["id"] for s in strategies} >= {"combined", "combined_evm", GENEML, "tiberius"}
        kinds = {s["id"]: s["kind"] for s in strategies}
        assert kinds["combined_evm"] == "variant" and all(kinds[name] == "single_predictor" for name in ("geneml", "tiberius", "vipsania", "helixer", "annevo"))
        for strategy in strategies[1:]:
            assert strategy["runnable"] and strategy["reason"] is None

    def test_each_strategy_lists_the_setup_tools_the_launcher_checks(self) -> None:
        tools = {s["id"]: s["tools"] for s in gene_prediction_options()["strategies"]}
        assert tools["geneml"] == ["geneml"] and tools["combined"][-1] == "tsebra" and tools["combined_evm"][-1] == "evm"
        assert {"geneml", "tiberius", "vipsania", "helixer", "metaeuk", "miniprot", "gene_evidence"} <= set(tools["combined"])

    def test_the_runtime_and_memory_of_the_default_are_stated_from_the_measurements_of_the_specification(self) -> None:
        help_text = next(s for s in gene_prediction_options()["strategies"] if s["id"] == "combined")["help"]
        assert "16 GB of RAM or more" in help_text and "7.7 GB" in help_text and "about 50 minutes" in help_text
        spec = (REPO / "docs" / "gene_prediction.md").read_text(encoding="utf-8")
        assert "16 GB of RAM or more" in spec and "7.7 GiB" in spec

    def test_the_host_models_have_four_ways_and_ncbi_is_the_default(self) -> None:
        host = gene_prediction_options()["host_models"]
        assert [m["id"] for m in host["modes"]] == list(HOST_MODE_IDS) == [HOST_MODE_NCBI, HOST_MODE_OFFLINE, HOST_MODE_FILE, HOST_MODE_NONE]
        assert host["default"] == HOST_MODE_NCBI and host["upload_extensions"] == [".gff3", ".gff"]

    def test_the_network_note_names_the_exception_the_cache_the_record_and_the_offline_way_out(self) -> None:
        assert gene_prediction_options()["network_note"] == NETWORK_NOTE
        for phrase in ("while it runs", "the one place FunSuite downloads at run time", "cached on the server", "recorded in the report", "reported, never hidden", "offline"):
            assert phrase in NETWORK_NOTE


class TestTheStrategy:
    def test_a_job_that_names_no_strategy_is_refused_with_the_reason_while_the_default_cannot_run(self, monkeypatch) -> None:
        monkeypatch.setattr(job_module, "runnable_strategies", lambda: ("geneml", "tiberius"))
        for named in (None, "", "combined"):
            with pytest.raises(GenePredictionRefused) as err:
                check_strategy(named)
            assert "combined" in str(err.value) and "has no runner" in str(err.value)
        with pytest.raises(GenePredictionRefused, match="geneml, tiberius"):
            check_strategy(None)  # the refusal lists what can run, so the launcher can offer it

    def test_a_default_that_can_run_is_the_strategy_of_a_request_that_names_none(self, monkeypatch) -> None:
        monkeypatch.setattr(job_module, "runnable_strategies", lambda: ("geneml", "tiberius", "combined"))
        assert check_strategy(None) == "combined"

    def test_a_predictor_that_can_run_is_taken_and_an_unknown_name_or_a_non_string_is_refused(self) -> None:
        assert check_strategy(GENEML) == GENEML
        with pytest.raises(GenePredictionRefused, match="Unknown gene-prediction strategy 'nope'"):
            check_strategy("nope")
        with pytest.raises(GenePredictionRefused, match="must be a strategy name"):
            check_strategy(3)


class TestTheRequest:
    def _parse(self, data: dict[str, Any], tmp_path: Path, sample: str = SAMPLE):
        return parse_gene_prediction_request(data, tmp_path / "inputs", sample)

    def test_an_unticked_box_is_no_request_and_the_other_fields_are_refused_not_ignored(self, tmp_path: Path) -> None:
        assert self._parse({}, tmp_path) is None
        assert self._parse({"gene_prediction": False}, tmp_path) is None
        for stray in ({"gene_prediction_strategy": GENEML}, {"gene_prediction_host_models": "ncbi"}):
            with pytest.raises(GenePredictionRefused, match="belong to gene_prediction: true"):
                self._parse(stray, tmp_path)

    @pytest.mark.parametrize("value", ["true", 1, None, "yes"])
    def test_the_box_is_a_json_boolean_and_nothing_else_is_coerced(self, tmp_path: Path, value: Any) -> None:
        with pytest.raises(GenePredictionRefused, match="must be true or false"):
            self._parse({"gene_prediction": value}, tmp_path)

    def test_a_ticked_box_with_a_predictor_is_a_request_with_the_ncbi_models_by_default(self, tmp_path: Path) -> None:
        request = self._parse({"gene_prediction": True, "gene_prediction_strategy": GENEML}, tmp_path)
        assert request == GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_NCBI, host_models_file=None)
        assert request.uses_host_models and not request.offline
        assert request.max_sequence_bp == TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]
        record = request.as_record()
        assert record == {
            "requested": True, "strategy": GENEML, "host_models": "ncbi", "offline": False, "host_models_file": None,
            "max_sequence_bp": 1_192_580, "policy_version": TOOL_DEFAULTS["gene_prediction"]["policy_version"],
        }

    def test_the_ticked_box_without_a_strategy_is_refused_while_the_default_cannot_run(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(job_module, "runnable_strategies", lambda: ("geneml", "tiberius"))
        with pytest.raises(GenePredictionRefused, match="no strategy"):
            self._parse({"gene_prediction": True}, tmp_path)

    def test_the_ticked_box_without_a_strategy_runs_the_decided_default_since_t559(self, tmp_path: Path) -> None:
        request = self._parse({"gene_prediction": True}, tmp_path)
        assert request.strategy == "combined" and request.as_record()["strategy"] == "combined"
        assert self._parse({"gene_prediction": True, "gene_prediction_strategy": "combined_evm"}, tmp_path).strategy == "combined_evm"

    def test_each_way_to_have_the_host_models(self, tmp_path: Path) -> None:
        base = {"gene_prediction": True, "gene_prediction_strategy": GENEML}
        assert self._parse({**base, "gene_prediction_host_models": "offline"}, tmp_path).offline
        none = self._parse({**base, "gene_prediction_host_models": "none"}, tmp_path)
        assert not none.uses_host_models and none.host_models_file is None
        with pytest.raises(GenePredictionRefused, match="must be one of ncbi, offline, file, none"):
            self._parse({**base, "gene_prediction_host_models": "ftp"}, tmp_path)

    def test_a_host_model_file_must_have_been_uploaded_and_is_named_by_its_file_name_alone(self, tmp_path: Path) -> None:
        base = {"gene_prediction": True, "gene_prediction_strategy": GENEML, "gene_prediction_host_models": "file"}
        with pytest.raises(GenePredictionRefused, match="no host-model file is stored"):
            self._parse(base, tmp_path)
        stored = tmp_path / "inputs" / HOST_MODELS_UPLOAD_NAME
        stored.parent.mkdir()
        stored.write_text("##gff-version 3\n")
        request = self._parse(base, tmp_path)
        assert request.host_models_file == stored and request.as_record()["host_models_file"] == HOST_MODELS_UPLOAD_NAME
        assert str(tmp_path) not in json.dumps(request.as_record())  # the record keeps no server path

    @pytest.mark.parametrize("name", ["my sample", "a/b", "S1:x", "naïve"])
    def test_a_sample_name_the_step_would_change_is_refused_not_changed(self, tmp_path: Path, name: str) -> None:
        assert sample_name_problem(name) is not None
        if "/" in name:
            return  # never a sample name at all (plain_name refuses it before this)
        with pytest.raises(GenePredictionRefused, match="letters, digits"):
            self._parse({"gene_prediction": True, "gene_prediction_strategy": GENEML}, tmp_path, sample=name)

    def test_the_names_the_step_keeps_are_taken(self) -> None:
        for name in ("SSB000004.1", "NC_007194.1", "a-b_c.1"):
            assert sample_name_problem(name) is None


class TestTheCommand:
    def _command(self, request: GenePredictionRequest, cpus: int | None = 3) -> list[str]:
        return gene_prediction_command(Path("/py/bin/python"), Path("/up/S"), Path("/results/S/gene_prediction"), SAMPLE, request, Path("/logs"), cpus)

    def test_it_is_the_clis_command_with_the_sample_the_strategy_and_the_jobs_cpus(self) -> None:
        argv = self._command(GenePredictionRequest(strategy=GENEML))
        assert argv == [
            "/py/bin/python", "-m", "funsuite_bgc_np.cli", "gene-prediction", "/up/S", "--output-dir", "/results/S/gene_prediction",
            "--sample-id", SAMPLE, "--strategy", GENEML, "--starfish", "--use-host-models", "--cpus", "3", "--log-dir", "/logs",
        ]
        assert "--max-sequence-bp" not in argv and "--timeout-min" not in argv  # the web sets no threshold (decision 21)

    def test_the_host_model_option_follows_the_way_the_box_chose(self) -> None:
        assert "--offline" in self._command(GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_OFFLINE))
        assert "--use-host-models" in self._command(GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_OFFLINE))
        none = self._command(GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_NONE))
        assert not {"--use-host-models", "--offline", "--host-models"} & set(none)
        file_request = GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_FILE, host_models_file=Path("/uploads/.launcher_inputs/S/host_models.gff3"))
        argv = self._command(file_request)
        assert argv[argv.index("--host-models") + 1] == "/uploads/.launcher_inputs/S/host_models.gff3" and "--use-host-models" not in argv

    def test_the_command_is_one_the_cli_parses(self) -> None:
        from funsuite_bgc_np.cli import build_parser

        for request in (
            GenePredictionRequest(strategy=GENEML),
            GenePredictionRequest(strategy="tiberius", host_models=HOST_MODE_OFFLINE),
            GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_NONE),
            GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_FILE, host_models_file=Path("/x/host_models.gff3")),
        ):
            argv = self._command(request)[3:]  # from "gene-prediction"
            args = build_parser().parse_args(argv)
            assert (args.command, args.strategy, args.sample_id, args.output_dir) == ("gene-prediction", request.strategy, SAMPLE, "/results/S/gene_prediction")
            assert bool(args.offline) == request.offline


# --------------------------------------------------------------------------------------------------------------------
# The stage and the job record


class TestTheStageAndTheJobRecord:
    def test_the_catalogue_has_six_stages_and_step_0_is_the_first_and_the_only_opt_in_one(self) -> None:
        assert [stage["id"] for stage in PIPELINE_STAGES] == [step.kebab for step in STEPS]
        first = PIPELINE_STAGES[0]
        assert (first["id"], first["order"], first["badge"], first["title"], first["after"], first["optIn"]) == (
            "gene-prediction", 0, "Step 0", "Gene Prediction", [], True,
        )
        assert [stage["id"] for stage in PIPELINE_STAGES if stage["optIn"]] == ["gene-prediction"] and OPT_IN_STAGES == {"gene-prediction"}

    def test_bgc_mining_waits_for_step_0_in_the_catalogue_and_the_other_edges_are_the_step_maps(self) -> None:
        after = {stage["id"]: stage["after"] for stage in PIPELINE_STAGES}
        assert after["bgc-mining"] == ["gene-prediction"]
        assert after["bgc-annotate"] == after["chemical-structure"] == ["bgc-mining"]  # BGC Annotate and Chemical Structure still run side by side
        # T602 (the user's decision of 2026-10-31, "join after both"): Chemical Classification waits for BOTH Chemical Structure and BGC Annotate, the join being the structure of record
        assert after["chemical-classification"] == ["chemical-structure", "bgc-annotate"] and after["bioactivity-properties"] == ["chemical-classification"]

    def test_step_0_is_a_subprocess_stage_timed_as_one_and_has_its_two_cards(self) -> None:
        assert stage_of(GENE_PREDICTION) in SUBPROCESS_STAGES and stage_of(GENE_PREDICTION) in STAGE_TIMED_STAGES
        job = JobManager().create_job(JOB_ID, SAMPLE, "/in", "/out")
        cards = {t.id: t for t in job.tools.values() if t.stage == "gene-prediction"}
        assert set(cards) == {"gene_prediction", "host_models"} and all(card.opt_in and card.status == "pending" for card in cards.values())

    def test_a_job_that_did_not_tick_the_box_has_no_request_and_requests_no_stage(self) -> None:
        job = JobManager().create_job(JOB_ID, SAMPLE, "/in", "/out")
        record = job.to_dict()
        assert record["gene_prediction"] is None and record["requested_stages"] == []
        assert record["pipeline_layout"] == 5  # the layout of the record is unchanged: six stages, still the five-step numbering

    def test_a_job_that_ticked_it_stores_the_request_and_requests_the_stage(self) -> None:
        request = GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_OFFLINE)
        job = JobManager().create_job(JOB_ID, SAMPLE, "/in", "/out", gene_prediction=request.as_record())
        record = job.to_dict()
        assert record["gene_prediction"] == request.as_record() and record["requested_stages"] == ["gene-prediction"]

    def test_the_stage_can_run_and_end_like_any_other(self) -> None:
        jm = JobManager()
        jm.create_job(JOB_ID, SAMPLE, "/in", "/out", gene_prediction=GenePredictionRequest(strategy=GENEML).as_record())
        jm.start_job(JOB_ID)
        jm.set_stage_running(JOB_ID, "gene-prediction", 6)
        assert jm.get_job(JOB_ID).running_stages == ["gene-prediction"]
        jm.set_stage_done(JOB_ID, "gene-prediction", 9)
        job = jm.get_job(JOB_ID)
        assert job.running_stages == [] and "gene-prediction" in job.stage_durations


# --------------------------------------------------------------------------------------------------------------------
# The worker


class MiningReached(Exception):
    """Raised by the BGC Mining stand-in: the worker got past Gene Prediction and called ``discover_bgcs``."""


@pytest.fixture
def web_job(tmp_path, monkeypatch):
    """A job ready to run: a staged one-record GenBank, a stand-in for ``funsuite gene-prediction`` that writes a Gene Prediction report, a pre-flight that records
    what it was asked to verify and a ``discover_bgcs`` that records its keywords and stops the job. Returns ``(run, ctx)``."""
    monkeypatch.chdir(tmp_path)
    ctx: dict[str, Any] = {"preflight": [], "commands": [], "mining": None}

    def preflight(jm, jid, reporter, step, tools, **kwargs):
        ctx["preflight"].append((step, list(tools)))

    def stream(self, command, **kwargs):
        argv = [str(part) for part in command]
        ctx["commands"].append((argv, kwargs))
        if "gene-prediction" not in argv:
            raise AssertionError(f"only Gene Prediction may be started here: {argv}")
        if ctx.get("exit_code"):
            import subprocess

            raise subprocess.CalledProcessError(ctx["exit_code"], argv, output="Traceback (most recent call last):\nRuntimeError: boom\n")
        if ctx.get("stop_reason"):
            raise CommandStopped(ctx["stop_reason"], argv)
        output_dir = Path(argv[argv.index("--output-dir") + 1])
        output_dir.mkdir(parents=True, exist_ok=True)
        report = ctx.get("report") or complete_report()
        data = report.model_dump(mode="json")
        data["sample_id"] = SAMPLE
        (output_dir / "gene_prediction.json").write_text(json.dumps(data), encoding="utf-8")

    def discover(genomes, **kwargs):
        ctx["mining"] = kwargs
        raise MiningReached("BGC Mining started")

    monkeypatch.setattr(pipeline_runner, "_preflight", preflight)
    monkeypatch.setattr(pipeline_runner.JobPipelineReporter, "stream_command", stream)
    monkeypatch.setattr(pipeline_runner, "discover_bgcs", discover)

    upload = tmp_path / "uploads" / SAMPLE
    _write_genbank(upload / f"{SAMPLE}.gbk")
    results = tmp_path / "results"
    ctx.update(upload=upload, results=results)

    def run(request: GenePredictionRequest | None, **overrides):
        jm = JobManager()
        jm.create_job(JOB_ID, SAMPLE, str(upload), str(results), gene_prediction=request.as_record() if request else None)
        options = {"tools": "antismash", "cpus": 2, "paras": False, "gene_prediction": request, **overrides}
        pipeline_runner.run_pipeline_worker(job_id=JOB_ID, sample_name=SAMPLE, input_folder=upload, output_root=results, job_manager=jm, **options)
        return jm.get_job(JOB_ID)

    return run, ctx


class TestTheWorker:
    def test_an_unticked_job_runs_no_step_0_and_its_cards_say_it_was_not_requested(self, web_job) -> None:
        run, ctx = web_job
        job = run(None)
        assert job.error_message == "BGC Mining started"  # BGC Mining was called, exactly as before
        assert ctx["commands"] == [] and ctx["mining"].get("from_gene_prediction") is False
        assert [step for step, _ in ctx["preflight"]][0] == "bgc_mining"  # no Gene Prediction pre-flight
        assert "gene_prediction" not in {tool for _, tools in ctx["preflight"] for tool in tools}
        assert (job.tools["gene_prediction"].status, job.tools["host_models"].status) == ("bypassed", "bypassed")
        assert job.tools["gene_prediction"].log_snippet == pipeline_runner.GENE_PREDICTION_NOT_REQUESTED
        assert "gene-prediction" not in job.stage_durations and job.running_stages == ["bgc-mining"]
        assert job.to_dict()["requested_stages"] == []

    def test_an_unticked_job_records_that_step_0_was_not_requested_in_its_parameters(self) -> None:
        parameters = pipeline_runner.job_parameters(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=False, skip_mibig_blast=False,
            starfish_sketch_merge_bp=pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        assert parameters[GENE_PREDICTION] == {"requested": False}

    def test_a_ticked_job_never_runs_bigscape_whatever_its_option_said(self, web_job) -> None:
        """T616 (decided 2026-10-31: "when execute step 0, always skip big-scape"). CoreFinder is not forced on with Gene Prediction any more (T823): the job's own choice decides."""
        run, ctx = web_job
        job = run(GenePredictionRequest(strategy=GENEML), skip_bigscape=False)
        assert ctx["mining"]["skip_bigscape"] is True and ctx["mining"]["from_gene_prediction"] is True
        verified = {tool for step, tools in ctx["preflight"] if step == "bgc_mining" for tool in tools}
        assert "bigscape" not in verified and {"consolidate", "mibig_blast"} <= verified and "corefinder" not in verified  # the other searches are verified as before; CoreFinder is the job's choice
        card = job.tools["bigscape"]
        assert (card.status, card.log_snippet) == ("bypassed", pipeline_runner.BIGSCAPE_SKIPPED_WITH_STEP_0)
        assert "Gene Prediction" in card.log_snippet and "always skips it" in card.log_snippet

    def test_an_unticked_job_keeps_bigscape_as_it_was(self, web_job) -> None:
        run, ctx = web_job
        job = run(None, skip_bigscape=False)
        assert ctx["mining"]["skip_bigscape"] is False and ctx["mining"]["from_gene_prediction"] is False
        assert "bigscape" in {tool for step, tools in ctx["preflight"] if step == "bgc_mining" for tool in tools}
        assert job.tools["bigscape"].status != "bypassed"

    def test_a_job_parameters_record_the_skip_and_its_rule_only_with_step_0(self) -> None:
        base = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_mibig_blast=False, starfish_sketch_merge_bp=pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP,
            icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        expected = {"run": False, "skipped_with_step_0": True, "reason": pipeline_runner.BIGSCAPE_STEP_0_REASON}
        for skip in (True, False):  # whatever the job's own choice said
            with_step = pipeline_runner.job_parameters(**base, skip_bigscape=skip, gene_prediction=GenePredictionRequest(strategy=GENEML))
            assert with_step["bgc_mining"]["bigscape"] == expected
        assert pipeline_runner.job_parameters(**base, skip_bigscape=True)["bgc_mining"]["bigscape"] == {"run": False}
        ran = pipeline_runner.job_parameters(**base, skip_bigscape=False)["bgc_mining"]["bigscape"]
        assert ran["run"] is True and set(ran) >= {"run", "cutoff", "classify", "hash_seed", "numpy_seed", "mibig_version", "gcf_min_genomes"} and "skipped_with_step_0" not in ran

    def test_a_ticked_job_verifies_the_step_0_tools_first_then_runs_the_command_then_mining_from_its_genbank(self, web_job) -> None:
        run, ctx = web_job
        request = GenePredictionRequest(strategy=GENEML)
        job = run(request)
        assert job.error_message == "BGC Mining started"
        steps = [step for step, _ in ctx["preflight"]]
        assert steps[0] == "gene_prediction" and steps.index("bgc_mining") > 0  # verified before anything runs, with the others
        assert ctx["preflight"][0][1] == ["geneml", "minimap2", "taxdump", "starfish"]  # the predictor of the strategy, minimap2 and the taxonomy (T587: the species check) for the host models and starfish, which always runs (T628)
        argv, kwargs = ctx["commands"][0]
        assert argv[3] == "gene-prediction" and argv[argv.index("--strategy") + 1] == GENEML and "--use-host-models" in argv
        assert argv[argv.index("--output-dir") + 1] == str(ctx["results"] / SAMPLE / "gene_prediction")
        assert argv[argv.index("--sample-id") + 1] == SAMPLE and argv[argv.index("--cpus") + 1] == "2"
        assert kwargs["stop"] is not None  # under the job's stop switch: a cancel terminates it (T305)
        assert ctx["mining"]["from_gene_prediction"] is True and ctx["mining"]["sample_name"] == SAMPLE
        assert job.stage_durations.get("gene-prediction") is not None and job.running_stages == ["bgc-mining"]  # Gene Prediction ended, BGC Mining began

    def test_a_ticked_job_verifies_the_busco_datasets_too(self, web_job) -> None:
        """T698 (the user's narrowing of T689 D5, 2026-11-06): the two-allele test searches a Gene Prediction element's own proteins, so a job that runs Gene Prediction verifies the datasets
        as a genome job does, and says nothing is left out (T701's exemption is gone)."""
        run, ctx = web_job
        job = run(GenePredictionRequest(strategy=GENEML))
        (ticked,) = [tools for step, tools in ctx["preflight"] if step == "bgc_annotate"]
        assert "busco_lineages" in ticked and "taxdump" in ticked
        assert not any("not verified, the input is a Gene Prediction single sequence" in line for line in job.logs)

    def test_an_unticked_job_verifies_the_busco_datasets(self, web_job) -> None:
        run, ctx = web_job
        run(None)
        (plain,) = [tools for step, tools in ctx["preflight"] if step == "bgc_annotate"]
        assert "busco_lineages" in plain and "taxdump" in plain

    def test_the_cards_say_what_the_report_says(self, web_job) -> None:
        run, ctx = web_job
        job = run(GenePredictionRequest(strategy=GENEML))
        gene_card, host_card = job.tools["gene_prediction"], job.tools["host_models"]
        assert gene_card.status == "completed" and "5 intact gene model(s) kept by the combined strategy" in gene_card.log_snippet
        assert gene_card.output_artifact.endswith("gene_prediction/gene_prediction.json")
        assert host_card.status == "completed" and "GCF_000000000.1 (refseq): 5 model(s) lifted, 4 intact" in host_card.log_snippet

    def test_no_host_models_asked_leaves_the_host_card_bypassed(self, web_job) -> None:
        run, ctx = web_job
        job = run(GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_NONE))
        assert job.tools["host_models"].status == "bypassed" and "no host-genome models were looked up" in job.tools["host_models"].log_snippet
        assert ctx["preflight"][0][1] == ["geneml", "starfish"]  # no minimap2 to verify; starfish always runs with Gene Prediction (T628)

    def test_the_step_runs_in_its_own_stage_before_bgc_mining_and_records_its_level(self, web_job) -> None:
        run, ctx = web_job
        order: list[str] = []
        real_running = JobManager.set_stage_running

        def spy(self, job_id, stage, progress=None):
            order.append(stage)
            return real_running(self, job_id, stage, progress)

        JobManager.set_stage_running = spy  # type: ignore[method-assign]
        try:
            job = run(GenePredictionRequest(strategy=GENEML))
        finally:
            JobManager.set_stage_running = real_running  # type: ignore[method-assign]
        assert order[:2] == ["gene-prediction", "bgc-mining"]
        assert job.stage_status["gene-prediction"]["level"] == "complete"
        assert any("Gene Prediction" in line for line in job.logs) and step_heading(BGC_MINING).upper() in "\n".join(job.logs)

    def test_a_degraded_report_gives_a_degraded_level_and_the_job_goes_on(self, web_job) -> None:
        run, ctx = web_job
        ctx["report"] = degraded_report()
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.error_message == "BGC Mining started" and job.stage_status["gene-prediction"]["level"] == "degraded"
        assert "Degraded" in job.tools["gene_prediction"].log_snippet

    def test_a_report_with_no_gene_is_a_warning_of_the_job_and_mining_still_gets_the_genbank(self, web_job) -> None:
        run, ctx = web_job
        ctx["report"] = zero_genes_report()
        job = run(GenePredictionRequest(strategy=GENEML))
        assert ctx["mining"]["from_gene_prediction"] is True
        assert any("kept no gene model" in warning and "no_gene_predicted" in warning for warning in job.warnings)

    def test_a_step_whose_report_says_failed_fails_the_job_with_its_reason_and_mining_never_starts(self, web_job) -> None:
        run, ctx = web_job
        ctx["report"] = failed_report()  # the command exits 1 for a failed step; a report that says failed is never read as a result
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed" and "Gene Prediction failed" in job.error_message and ctx["mining"] is None
        assert job.tools["gene_prediction"].status == "failed" and job.running_stages == ["gene-prediction"]

    def test_a_command_that_exits_non_zero_fails_the_job_with_its_last_lines(self, web_job) -> None:
        run, ctx = web_job
        ctx["exit_code"] = 1
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed" and "exited with 1" in job.error_message and "RuntimeError: boom" in job.error_message
        assert ctx["mining"] is None and job.tools["gene_prediction"].status == "failed"
        assert job.stage_status["gene-prediction"]["level"] == "failed" and job.running_stages == ["gene-prediction"]

    def test_a_cancel_stops_the_command_turns_its_cards_stopped_and_leaves_the_job_cancelled(self, web_job) -> None:
        run, ctx = web_job
        from funsuite_bgc_np.server.job_manager import CANCELLED_REASON, CANCELLED_SNIPPET

        ctx["stop_reason"] = CANCELLED_REASON
        job = run(GenePredictionRequest(strategy=GENEML))
        assert ctx["mining"] is None
        assert (job.tools["gene_prediction"].status, job.tools["gene_prediction"].log_snippet) == ("stopped", CANCELLED_SNIPPET)
        assert job.tools["host_models"].status == "stopped"

    def test_a_job_whose_pre_flight_refuses_runs_nothing(self, web_job, monkeypatch) -> None:
        run, ctx = web_job

        def refuse(jm, jid, reporter, step, tools, **kwargs):
            if step == "gene_prediction":
                raise RuntimeError("Tool 'geneml' failed pre-flight verification: 'funsuite setup --tools geneml'")

        monkeypatch.setattr(pipeline_runner, "_preflight", refuse)
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed" and "funsuite setup --tools geneml" in job.error_message
        assert ctx["commands"] == [] and ctx["mining"] is None and job.running_stages == ["gene-prediction"]


class TestTheGuardFailsTheJob:
    def test_a_two_record_file_fails_the_job_with_the_guards_message_before_anything_starts(self, web_job) -> None:
        run, ctx = web_job
        _write_genbank(ctx["upload"] / f"{SAMPLE}.gbk", records=2)
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed"
        assert "Gene Prediction predicts genes on one small sequence per file" in job.error_message
        assert "2 records" in job.error_message and "exactly 1 record" in job.error_message
        assert ctx["commands"] == [] and ctx["mining"] is None
        assert job.tools["gene_prediction"].status == "failed" and "refused" in job.tools["gene_prediction"].log_snippet.lower()

    def test_a_sequence_over_the_limit_names_the_limit_the_value_and_the_option(self, web_job) -> None:
        run, ctx = web_job
        request = GenePredictionRequest(strategy=GENEML, max_sequence_bp=1000)
        job = run(request)
        assert job.status == "failed" and "3,000 bp" in job.error_message and "1,000 bp at most" in job.error_message and "--max-sequence-bp" in job.error_message
        assert ctx["commands"] == []

    def test_a_folder_with_two_sequence_files_is_refused(self, web_job) -> None:
        run, ctx = web_job
        _write_genbank(ctx["upload"] / "other.gbk")
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed" and "more than one sequence file" in job.error_message and "does not pick the first" in job.error_message
        assert ctx["commands"] == []

    def test_a_gff3_beside_the_sequence_is_refused_because_the_input_already_carries_gene_models(self, web_job) -> None:
        run, ctx = web_job
        (ctx["upload"] / f"{SAMPLE}.gff3").write_text("##gff-version 3\n")
        job = run(GenePredictionRequest(strategy=GENEML))
        assert job.status == "failed" and "already carries gene models" in job.error_message and ctx["commands"] == []

    def test_an_unticked_job_is_not_held_to_the_guard(self, web_job) -> None:
        run, ctx = web_job
        _write_genbank(ctx["upload"] / f"{SAMPLE}.gbk", records=2)
        job = run(None)
        assert job.error_message == "BGC Mining started"  # BGC Mining takes what it always took


class TestTheDatasetSaysWhetherBgcMiningReadStep0:
    def _dataset(self, **metadata: Any) -> dict[str, Any]:
        return {"sample_id": SAMPLE, "bgcs": [], "metadata": dict(metadata)}

    def _tree(self, tmp_path: Path) -> Path:
        sample = tmp_path / SAMPLE
        (sample / "gene_prediction").mkdir(parents=True)
        (sample / "consolidated").mkdir()
        report = complete_report().model_dump(mode="json")
        (sample / "gene_prediction" / "gene_prediction.json").write_text(json.dumps(report), encoding="utf-8")
        return sample

    def test_a_dataset_whose_mining_recorded_this_report_says_it_read_it(self, tmp_path: Path) -> None:
        sample = self._tree(tmp_path)
        sha = file_sha256(sample / "gene_prediction" / "gene_prediction.json")
        merged = pipeline_runner.merge_step_reports(
            self._dataset(input_from_step="gene_prediction", gene_prediction_report_sha256=sha), sample
        ).data
        assert merged["metadata"]["gene_prediction"]["read_by_bgc_mining"] is True

    def test_a_dataset_that_records_no_hand_off_or_another_report_says_it_did_not(self, tmp_path: Path) -> None:
        sample = self._tree(tmp_path)
        assert pipeline_runner.merge_step_reports(self._dataset(), sample).data["metadata"]["gene_prediction"]["read_by_bgc_mining"] is False
        stale = self._dataset(input_from_step="gene_prediction", gene_prediction_report_sha256="0" * 64)
        assert pipeline_runner.merge_step_reports(stale, sample).data["metadata"]["gene_prediction"]["read_by_bgc_mining"] is False

    def test_the_summary_carries_what_the_page_words(self) -> None:
        summary = gene_prediction_summary(complete_report())
        dumped = summary.model_dump(mode="json")
        assert dumped["rejected_by_rule"] == [
            {"rule": "internal_stop", "count": 1, "reason": "an internal stop codon in the reading frame"}
        ]
        # T790: the report records no ``weak_gene_model`` (it is built like a report written before policy 1.21.0), so the flag of its one single-predictor gene with no intact alignment is derived
        assert dumped["gene_flags"] == {"boundary_partial": 2, "ambiguous_residues": 1, "weak_gene_model": 1}
        assert dumped["host_models"]["requests_made"] == 1 and dumped["host_models"]["answered_from_cache"] == 1
        assert dumped["curation_by_kind"] == {"host_recovered": 1, "homology_projected": 1}
        assert (dumped["deferred_lesion_loci"], dumped["unsupported_candidates"], dumped["rejected_count"]) == (1, 1, 1)
        assert dumped["read_by_bgc_mining"] is None  # the summary alone does not compare with BGC Mining

    def test_a_report_with_no_host_record_has_no_host_summary(self) -> None:
        assert gene_prediction_summary(failed_report()).host_models is None


# --------------------------------------------------------------------------------------------------------------------
# The endpoints


class TestTheEndpoints:
    @pytest.fixture
    def server(self, tmp_path):
        httpd, base_url, upload_dir, jm, results_dir = build_server(tmp_path)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        yield base_url, upload_dir, jm, results_dir
        httpd.shutdown()
        httpd.server_close()

    @pytest.fixture
    def launched(self, monkeypatch):
        calls: list[dict] = []

        def mock_launch(**kwargs):
            calls.append(kwargs)
            return JOB_ID

        monkeypatch.setattr("funsuite_bgc_np.server.app.launch_pipeline_async", mock_launch)
        return calls

    @staticmethod
    def _start(base_url: str, payload: dict):
        return _send(f"{base_url}/api/pipeline/start", body=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})

    @staticmethod
    def _stage(upload_dir: Path, name: str = SAMPLE) -> Path:
        staged = upload_dir / name
        staged.mkdir(parents=True)
        (staged / f"{name}.gbk").write_text("LOCUS x 1 bp\n//\n")
        return staged

    def test_the_options_endpoint_answers_get_only_and_gives_the_servers_limit(self, server) -> None:
        base_url, _, _, _ = server
        status, data, _ = _send(f"{base_url}/api/pipeline/gene-prediction")
        assert status == 200 and data == gene_prediction_options()
        status, data, _ = _send(f"{base_url}/api/pipeline/gene-prediction", body=b"{}", headers={"Content-Type": "application/json"})
        assert status == 404

    def test_an_unticked_start_is_what_it_was(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        status, data, _ = self._start(base_url, {"sample_name": SAMPLE, "input_folder": str(staged)})
        assert status == 200 and launched[0]["gene_prediction"] is None
        assert "after opt-in" not in data["message"]

    def test_a_ticked_start_passes_the_request_and_says_it_in_the_message(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        status, data, _ = self._start(base_url, {
            "sample_name": SAMPLE, "input_folder": str(staged), "gene_prediction": True, "gene_prediction_strategy": GENEML,
            "gene_prediction_host_models": "offline",
        })
        assert status == 200 and "after opt-in Gene Prediction" in data["message"]
        request = launched[0]["gene_prediction"]
        assert request == GenePredictionRequest(strategy=GENEML, host_models=HOST_MODE_OFFLINE)

    def test_the_default_that_cannot_run_is_refused_truthfully_and_nothing_is_launched(self, server, launched, monkeypatch) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        monkeypatch.setattr(job_module, "runnable_strategies", lambda: ("geneml", "tiberius"))
        for payload in ({"gene_prediction": True}, {"gene_prediction": True, "gene_prediction_strategy": "combined"}):
            status, data, _ = self._start(base_url, {"sample_name": SAMPLE, "input_folder": str(staged), **payload})
            assert status == 400 and "combined" in data["error"] and "has no runner" in data["error"], data
        assert launched == []

    def test_other_refusals_are_400_and_launch_nothing(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        base = {"sample_name": SAMPLE, "input_folder": str(staged)}
        for payload, message in (
            ({"gene_prediction": "yes"}, "must be true or false"),
            ({"gene_prediction_strategy": GENEML}, "belong to gene_prediction: true"),
            ({"gene_prediction": True, "gene_prediction_strategy": GENEML, "gene_prediction_host_models": "file"}, "no host-model file is stored"),
            ({"gene_prediction": True, "gene_prediction_strategy": "nope"}, "Unknown gene-prediction strategy"),
        ):
            status, data, _ = self._start(base_url, {**base, **payload})
            assert status == 400 and message in data["error"], (payload, data)
        assert launched == []

    def test_a_request_for_bigscape_with_step_0_is_refused_naming_the_rule_and_launches_nothing(self, server, launched) -> None:
        """T616: BiG-SCAPE is never run with Gene Prediction. `run_bigscape` true or `bigscape` among the tools is a request; `skip_bigscape: false` is the default and is not."""
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        base = {"sample_name": SAMPLE, "input_folder": str(staged), "gene_prediction": True, "gene_prediction_strategy": GENEML}
        for payload in ({"run_bigscape": True}, {"tools": "antismash,bigscape"}, {"tools": ["antismash", "bigscape"]}):
            status, data, _ = self._start(base_url, {**base, **payload})
            assert status == 400 and "BiG-SCAPE cannot be asked for together with Gene Prediction" in data["error"], (payload, data)
        assert launched == []
        for payload in ({}, {"skip_bigscape": False}, {"skip_bigscape": True}, {"run_bigscape": False}):
            status, _, _ = self._start(base_url, {**base, **payload})
            assert status == 200, payload
        assert len(launched) == 4 and all(call["gene_prediction"] is not None for call in launched)

    def test_a_request_for_bigscape_without_step_0_is_what_it_was(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        for payload in ({"run_bigscape": True}, {"tools": "antismash,bigscape"}):
            status, _, _ = self._start(base_url, {"sample_name": SAMPLE, "input_folder": str(staged), **payload})
            assert status == 200, payload
        assert [call["skip_bigscape"] for call in launched] == [False, False] and all(call["gene_prediction"] is None for call in launched)

    def test_a_sample_name_the_step_cannot_use_is_refused_at_the_start(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir, "my sample")
        status, data, _ = self._start(base_url, {
            "sample_name": "my sample", "input_folder": str(staged), "gene_prediction": True, "gene_prediction_strategy": GENEML,
        })
        assert status == 400 and "letters, digits" in data["error"] and launched == []

    # ---- the host-model upload

    @staticmethod
    def _upload_host(base_url: str, sample: str, filename: str, content: bytes):
        body, ctype = _multipart(filename, content)
        return _send(f"{base_url}/api/upload-host-models?sample={sample}", body=body, headers={"Content-Type": ctype})

    def test_a_host_model_file_is_stored_by_the_server_outside_the_staged_folder_and_the_start_refers_to_it_by_mode(self, server, launched) -> None:
        base_url, upload_dir, _, _ = server
        staged = self._stage(upload_dir)
        status, data, _ = self._upload_host(base_url, SAMPLE, "host.gff3", b"##gff-version 3\n")
        stored = upload_dir / ".launcher_inputs" / SAMPLE / HOST_MODELS_UPLOAD_NAME
        assert status == 200 and data["filename"] == "host.gff3" and data["size_bytes"] == 16 and stored.read_bytes() == b"##gff-version 3\n"
        assert sorted(p.name for p in staged.iterdir()) == [f"{SAMPLE}.gbk"]  # the staged genome's folder is untouched: a GFF3 there would be refused by the guard
        status, _, _ = self._start(base_url, {
            "sample_name": SAMPLE, "input_folder": str(staged), "gene_prediction": True, "gene_prediction_strategy": GENEML,
            "gene_prediction_host_models": "file",
        })
        assert status == 200
        request = launched[0]["gene_prediction"]
        assert request.host_models == HOST_MODE_FILE and request.host_models_file == stored

    def test_the_upload_takes_a_gff3_only_a_staged_genome_and_one_file(self, server) -> None:
        base_url, upload_dir, _, _ = server
        status, data, _ = self._upload_host(base_url, "nothing", "host.gff3", b"##gff-version 3\n")
        assert status == 400 and "not a staged genome" in data["error"]
        self._stage(upload_dir)
        for name in ("host.gbk", "host.fasta", "host.txt", "host.exe"):
            status, data, _ = self._upload_host(base_url, SAMPLE, name, b"x")
            assert status == 400 and "A host-genome model file is a GFF3" in data["error"], (name, data)
        assert not (upload_dir / ".launcher_inputs").exists()  # nothing of a refused upload is kept

    def test_the_upload_names_no_path_the_name_is_the_servers_and_a_traversing_name_stays_inside(self, server, tmp_path) -> None:
        base_url, upload_dir, _, _ = server
        self._stage(upload_dir)
        status, data, _ = self._upload_host(base_url, SAMPLE, "../../escaped.gff3", b"##gff-version 3\n")
        assert status == 200 and data["filename"] == "escaped.gff3"
        assert (upload_dir / ".launcher_inputs" / SAMPLE / HOST_MODELS_UPLOAD_NAME).is_file() and not (tmp_path / "escaped.gff3").exists()
        for sample in ("../results", ".launcher_inputs", ""):
            status, data, _ = self._upload_host(base_url, sample, "host.gff3", b"##gff-version 3\n")
            assert status == 400, sample

    def test_a_host_model_upload_over_its_limit_is_refused_before_it_is_read(self, server, monkeypatch) -> None:
        base_url, upload_dir, _, _ = server
        self._stage(upload_dir)
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_HOST_MODELS_BYTES", 100)
        status, data, _ = self._upload_host(base_url, SAMPLE, "host.gff3", b"##gff-version 3\n" + b"x" * 400)
        assert status == 413 and "exceeds this server's limit" in data["error"]

    def test_staging_the_genome_again_removes_the_host_model_file_of_the_earlier_one(self, server) -> None:
        base_url, upload_dir, _, _ = server
        self._stage(upload_dir)
        self._upload_host(base_url, SAMPLE, "host.gff3", b"##gff-version 3\n")
        body, ctype = _multipart(f"{SAMPLE}.gbk", b"LOCUS test_locus 100 bp DNA linear BCT 01-JAN-2026\n//\n")
        status, _, _ = _send(f"{base_url}/api/upload", body=body, headers={"Content-Type": ctype})
        assert status == 200 and not (upload_dir / ".launcher_inputs" / SAMPLE).exists()

    # ---- the downloads

    @staticmethod
    def _step_0_tree(results_dir: Path, sample: str = SAMPLE) -> Path:
        directory = results_dir / sample / "gene_prediction"
        directory.mkdir(parents=True)
        (results_dir / sample / "consolidated").mkdir()
        report = complete_report().model_dump(mode="json")
        report["sample_id"] = sample
        (directory / "gene_prediction.json").write_text(json.dumps(report), encoding="utf-8")
        for name, text in ((f"{sample}.gbk", "LOCUS gb\n//\n"), (f"{sample}.gff3", "##gff-version 3\n"), (f"{sample}.faa", ">p\nMK\n"), ("rejected_models.tsv", "tool\n")):
            (directory / name).write_text(text, encoding="utf-8")
        return directory

    def test_the_listing_names_the_files_that_are_there_in_a_fixed_order(self, server) -> None:
        base_url, _, _, results_dir = server
        self._step_0_tree(results_dir)
        status, data, _ = _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}")
        assert status == 200 and GenePredictionFiles.model_validate(data).model_dump(mode="json") == data
        assert [(f["role"], f["name"], f["kind"]) for f in data["files"]] == [
            ("genbank", f"{SAMPLE}.gbk", "Annotated GenBank"), ("gff3", f"{SAMPLE}.gff3", "GFF3"), ("proteins", f"{SAMPLE}.faa", "Protein FASTA"),
            ("rejected", "rejected_models.tsv", "Rejected models"), ("report", "gene_prediction.json", "Report (JSON)"),
        ]
        assert data["dir"] == "gene_prediction" and data["sample"] == SAMPLE

    def test_a_file_is_sent_as_an_attachment_by_its_role(self, server) -> None:
        base_url, _, _, results_dir = server
        self._step_0_tree(results_dir)
        req = urllib_request(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}&file=genbank")
        assert req.status == 200 and req.read() == b"LOCUS gb\n//\n"
        assert req.headers["Content-Disposition"].startswith(f'attachment; filename="{SAMPLE}_{SAMPLE}.gbk"')
        assert req.headers["X-Content-Type-Options"] == "nosniff" and req.headers["Content-Type"].startswith("text/plain")

    def test_a_role_off_the_allow_list_a_missing_file_and_a_foreign_sample_are_400_404(self, server) -> None:
        base_url, _, _, results_dir = server
        directory = self._step_0_tree(results_dir)
        for file, status in (("../gene_prediction.json", 400), (f"{SAMPLE}.gbk", 400), ("host_gff3", 400), ("raw", 400)):
            got, data, _ = _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}&file={file}")
            assert got == status, (file, data)
        (directory / f"{SAMPLE}.faa").unlink()
        assert _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}&file=proteins")[0] == 404
        assert _send(f"{base_url}/api/results/gene-prediction-files?sample=nothing")[0] == 404
        assert _send(f"{base_url}/api/results/gene-prediction-files?sample=..")[0] == 400
        assert _send(f"{base_url}/api/results/gene-prediction-files")[0] == 400

    def test_a_sample_without_step_0_has_no_listing(self, server) -> None:
        base_url, _, _, results_dir = server
        (results_dir / "plain" / "consolidated").mkdir(parents=True)
        got, data, _ = _send(f"{base_url}/api/results/gene-prediction-files?sample=plain")
        assert got == 404 and "Gene Prediction (opt-in) has not run" in data["error"]

    def test_a_link_out_of_the_directory_is_not_followed(self, server, tmp_path) -> None:
        base_url, _, _, results_dir = server
        directory = self._step_0_tree(results_dir)
        secret = tmp_path / "secret.txt"
        secret.write_text("not a result")
        (directory / f"{SAMPLE}.gbk").unlink()
        (directory / f"{SAMPLE}.gbk").symlink_to(secret)
        got, data, _ = _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}&file=genbank")
        assert got == 403 and "follows no link out of it" in data["error"]
        listed = _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}")[1]
        assert "genbank" not in [f["role"] for f in listed["files"]]

    def test_the_report_that_names_an_id_the_step_would_not_have_written_offers_nothing(self, server) -> None:
        base_url, _, _, results_dir = server
        directory = self._step_0_tree(results_dir)
        report = json.loads((directory / "gene_prediction.json").read_text())
        report["sample_id"] = "../escape"
        (directory / "gene_prediction.json").write_text(json.dumps(report))
        assert _send(f"{base_url}/api/results/gene-prediction-files?sample={SAMPLE}")[0] == 404

    def test_the_foreign_origin_guard_covers_the_new_post(self, server) -> None:
        base_url, upload_dir, _, _ = server
        self._stage(upload_dir)
        body, ctype = _multipart("host.gff3", b"##gff-version 3\n")
        status, data, _ = _send(
            f"{base_url}/api/upload-host-models?sample={SAMPLE}", body=body, headers={"Content-Type": ctype, "Origin": "http://evil.example"}
        )
        assert status == 403


def urllib_request(url: str):
    import urllib.request

    return urllib.request.urlopen(url)


# --------------------------------------------------------------------------------------------------------------------
# The documents agree with the code


def test_the_documents_name_the_endpoints_and_the_note() -> None:
    spec = (REPO / "docs" / "gene_prediction.md").read_text(encoding="utf-8")
    for needle in ("/api/pipeline/gene-prediction", "/api/upload-host-models", "/api/results/gene-prediction-files", NETWORK_NOTE):
        assert needle in spec, needle
    dictionary = (REPO / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
    assert re.search(r"`gene_prediction`\s*\|\s*`object`\s*\|\s*Opt-in Gene Prediction", dictionary)



def test_the_launcher_options_the_web_tests_use_are_the_servers() -> None:
    """``web/src/tests/genePrediction.options.json`` is the record the web tests read as the server's answer; it is what the server gives, scrubbed of nothing
    but the machine (it holds no path), so a change to the options is a change to that file."""
    stored = json.loads((REPO / "web" / "src" / "tests" / "genePrediction.options.json").read_text(encoding="utf-8"))
    assert stored == gene_prediction_options()
