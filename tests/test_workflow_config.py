"""Gene Prediction in the Snakemake workflow: the config keys, the parse-time checks, the rule and the DAG (T552, ``docs/gene_prediction.md`` §3).

``gene_prediction.enabled: true`` runs the rule ``gene_prediction`` before BGC Mining: the mining tools read its directory
(``results/<sample>/gene_prediction/``, which holds the annotated GenBank), the consolidation reads the GenBank by name
(``--from-gene-prediction``) and the onstart gate verifies the predictors of the strategy. With it off (the default) a run plans exactly the jobs it
planned before. ``gene_prediction.strategy: combined``, the decided default, is built (T559) and so is ``combined_evm``; the single-predictor strategies stay for tests
and comparison. A sheet row with ``format: fasta`` is accepted only while Gene Prediction
is enabled (T542 D5).
"""

from __future__ import annotations

import re
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

import pandas as pd
import pytest
import yaml

from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import FIXED_SECTIONS, SETTABLE_KEYS_OF_FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import DEFAULT_STRATEGY, STRATEGY_TOOLS
from funsuite_bgc_np.results_layout import snakemake_path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_config_step_keys import _parse_common, _refusal, _WorkflowError  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
RULES_DIR = REPO_ROOT / "workflow" / "rules"
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
CONFIG = REPO_ROOT / "config" / "config.yaml"
INTEGRATION = REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"
INTEGRATION_STEP_0 = REPO_ROOT / ".tests" / "integration" / "config" / "gene_prediction.yaml"


@pytest.fixture(autouse=True)
def _scripts_on_the_path(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))


def _shipped(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _enabled(**section) -> dict:
    return {"gene_prediction": {"enabled": True, "strategy": "geneml", **section}}


# --------------------------------------------------------------------------------------------------------------------
# The keys


class TestTheConfigKeys:
    def test_the_shipped_config_states_the_section_off_with_the_decided_default_and_the_tables_limit(self):
        section = _shipped(CONFIG)["gene_prediction"]
        assert section["enabled"] is False  # opt-in: a default run is what it was
        assert section["strategy"] == DEFAULT_STRATEGY == "combined"  # the user's decided default (U9)
        assert section["max_sequence_bp"] == TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"] == 1_192_580
        assert section["mem_mb"] >= 16_000  # T543: Vipsania peaked at 13.9 GB
        assert "starfish" not in section  # no key: Gene Prediction always runs starfish (T628, implied by `enabled`)
        # the shipped config sets every accepted key but `threads` and the old `starfish` switch (accepted, and implied by `enabled`)
        assert set(section) == set(_parse_common({})["CONFIG_SECTION_KEYS"]["gene_prediction"]) - {"threads", "starfish"}

    def test_the_keys_are_exactly_what_the_rule_and_the_checks_read(self):
        namespace = _parse_common({})
        assert namespace["CONFIG_SECTION_KEYS"]["gene_prediction"] == namespace["GENE_PREDICTION_CONFIG_KEYS"]
        assert set(namespace["GENE_PREDICTION_CONFIG_KEYS"]) == {"enabled", "strategy", "max_sequence_bp", "starfish", "threads", "mem_mb", "time_min"}
        assert "gene_prediction" in namespace["CONFIG_TOP_LEVEL_KEYS"] and "gene_prediction" in namespace["TIMEOUT_CONFIG_KEYS"]

    def test_the_section_is_fixed_except_the_one_key_the_config_sets(self):
        """The Gene Prediction policy is a constant of the code (`FIXED_SECTIONS`); `max_sequence_bp` is the one setting, and the table says so."""
        assert "gene_prediction" in FIXED_SECTIONS and SETTABLE_KEYS_OF_FIXED_SECTIONS == {"gene_prediction": ("max_sequence_bp",)}
        keys = set(_parse_common({})["CONFIG_SECTION_KEYS"]["gene_prediction"])
        assert set(TOOL_DEFAULTS["gene_prediction"]) & keys == {"max_sequence_bp"}
        assert TOOL_TIMEOUTS_MIN["gene_prediction"] == _shipped(CONFIG)["timeouts"]["gene_prediction"] == 1440

    def test_a_misspelt_key_stops_the_parse(self):
        message = _refusal({"gene_prediction": {"enable": True}})
        assert "Unknown key(s) in the 'gene_prediction' config section: enable." in message and "enabled, strategy, max_sequence_bp" in message
        # the keys of T564 (offline, host_assembly_column, host_models_column) come with the code that reads them
        assert "Unknown key(s) in the 'gene_prediction' config section: offline." in _refusal({"gene_prediction": {"offline": True}})

    def test_the_integration_variant_is_a_step_0_run_of_one_predictor_on_a_sequence_only_sample(self):
        variant = _shipped(INTEGRATION_STEP_0)
        assert variant["gene_prediction"]["enabled"] is True and variant["gene_prediction"]["strategy"] in STRATEGY_TOOLS
        sheet = pd.read_csv(REPO_ROOT / variant["samples"], sep="\t", dtype=str)
        assert list(sheet["format"]) == ["fasta"] and (REPO_ROOT / sheet["path"].iloc[0]).is_file()
        merged = {**_shipped(INTEGRATION), **variant, "gene_prediction": {**_shipped(INTEGRATION).get("gene_prediction", {}), **variant["gene_prediction"]}}
        _parse_common(merged)  # parses
        assert "gene_prediction" not in _shipped(INTEGRATION) or _shipped(INTEGRATION)["gene_prediction"].get("enabled") is not True


# --------------------------------------------------------------------------------------------------------------------
# The parse-time checks


class TestTheStrategy:
    def test_combined_is_accepted_while_step_0_is_enabled_since_t559(self):
        for enabled in (True, "true", "yes", "1"):
            _parse_common({"gene_prediction": {"enabled": enabled, "strategy": "combined"}})
        _parse_common({"gene_prediction": {"enabled": True}})  # the shipped default strategy with only the switch on
        _parse_common({"gene_prediction": {"enabled": True, "strategy": "combined_evm"}})

    def test_combined_is_accepted_while_step_0_is_off(self):
        _parse_common({"gene_prediction": {"enabled": False, "strategy": "combined"}})
        _parse_common(_shipped(CONFIG))

    @pytest.mark.parametrize("strategy", ["combined", "combined_evm", "geneml", "tiberius", "vipsania", "helixer", "annevo", "GeneML", " tiberius ", "ANNEVO", "Combined"])
    def test_the_single_predictor_strategies_run(self, strategy):
        _parse_common({"gene_prediction": {"enabled": True, "strategy": strategy}})

    @pytest.mark.parametrize("enabled", [True, False])
    @pytest.mark.parametrize("strategy", ["miniprot", "", None, 3, ["geneml"]])
    def test_an_unknown_strategy_is_refused_whether_or_not_step_0_is_enabled(self, strategy, enabled):
        message = _refusal({"gene_prediction": {"enabled": enabled, "strategy": strategy}})
        assert "Unknown Gene Prediction strategy" in message and "'gene_prediction.strategy'" in message and "[annevo, combined, combined_evm, geneml, helixer, tiberius, vipsania]" in message

    def test_the_names_are_the_ones_the_package_and_the_factory_register(self):
        """The workflow repeats the names (it does not import the package at parse time); the tests keep them equal."""
        from factory import StrategyFactory

        namespace = _parse_common({})
        built = namespace["GENE_PREDICTION_STRATEGIES"]
        assert "GENE_PREDICTION_PENDING_STRATEGIES" not in namespace  # T559 built the last one
        assert list(built) == StrategyFactory.list_gene_prediction_strategies()  # what the rule script can run
        assert set(built) == set(STRATEGY_TOOLS)  # what the package knows
        assert DEFAULT_STRATEGY in built


class TestTheLimits:
    @pytest.mark.parametrize("bad", [0, -1, 1.5, "1000", True, []])
    def test_max_sequence_bp_is_a_whole_number_of_bp_of_at_least_one(self, bad):
        assert "'gene_prediction.max_sequence_bp' must be a whole number of bp, 1 or more" in _refusal(_enabled(max_sequence_bp=bad))

    @pytest.mark.parametrize("good", [None, 1, 1_192_580, 5_000_000])
    def test_a_limit_above_the_default_is_allowed_and_none_is_not_forwarded(self, good):
        _parse_common(_enabled(max_sequence_bp=good))

    @pytest.mark.parametrize("bad", [0, 8000, 15_999, 15999.5, "16000", True])
    def test_mem_mb_is_at_least_16000(self, bad):
        message = _refusal(_enabled(mem_mb=bad))
        assert "'gene_prediction.mem_mb' must be a number of MB, 16000 or more" in message and "13.9 GB" in message

    @pytest.mark.parametrize("good", [None, 16_000, 16_000.0, 32_000])
    def test_mem_mb_of_16000_or_more_is_allowed(self, good):
        _parse_common(_enabled(mem_mb=good))


class TestTheSampleSheet:
    def _check(self, formats: list[object], *, enabled: bool) -> None:
        config = {"gene_prediction": {"enabled": enabled, "strategy": "geneml"}}
        namespace = _parse_common(config)
        namespace["SAMPLES_DF"] = pd.DataFrame({"sample_id": [f"s{i}" for i in range(len(formats))], "format": formats}).set_index("sample_id", drop=False)
        namespace["samples_file"] = "config/samples.tsv"
        namespace["_blank"] = lambda value: pd.isna(value) or not str(value).strip()  # defined above the part the harness executes
        namespace["_check_gene_prediction_sample_formats"]()

    def test_a_fasta_row_is_refused_without_step_0_naming_the_sample_and_the_two_ways_out(self):
        with pytest.raises(_WorkflowError) as caught:
            self._check(["genbank", "fasta", " FASTA ", "fasta_gff"], enabled=False)
        message = str(caught.value)
        assert "sample(s) s1, s2 have format 'fasta'" in message and "gene_prediction.enabled: true" in message and "fasta_gff" in message

    def test_a_fasta_row_is_accepted_while_step_0_is_enabled(self):
        self._check(["fasta", "genbank"], enabled=True)

    @pytest.mark.parametrize("formats", [["genbank"], ["fasta_gff", float("nan")], [None, ""], ["fasta_gff", "genbank"]])
    def test_the_other_formats_and_blank_cells_are_untouched(self, formats):
        self._check(formats, enabled=False)

    def test_a_sheet_without_a_format_column_or_no_sheet_at_all_checks_nothing(self):
        namespace = _parse_common({})
        namespace["SAMPLES_DF"] = pd.DataFrame({"sample_id": ["a"], "path": ["p"]})
        namespace["_check_gene_prediction_sample_formats"]()
        namespace["SAMPLES_DF"] = None
        namespace["_check_gene_prediction_sample_formats"]()


class TestTheInputFunctions:
    """What every mining job reads, and what the consolidation is given, with Gene Prediction on and off."""

    @staticmethod
    def _namespace(enabled: bool) -> dict:
        namespace = _parse_common(_enabled() if enabled else {})
        assert namespace["GENE_PREDICTION_ENABLED"] is enabled
        namespace["get_genome_input"] = lambda wildcards: f"data/genomes/{wildcards.sample}"  # defined above the part the harness executes
        return namespace

    def test_with_step_0_on_the_mining_tools_read_its_directory_and_the_consolidation_is_given_it_and_the_input(self):
        namespace = self._namespace(True)
        wildcards = types.SimpleNamespace(sample="SSB000004.1")
        assert namespace["get_mining_input"](wildcards) == "results/SSB000004.1/gene_prediction"
        assert namespace["get_gene_prediction_dir"](wildcards) == ["results/SSB000004.1/gene_prediction"]
        assert namespace["get_gene_prediction_sample_input"](wildcards) == ["data/genomes/SSB000004.1"]

    def test_with_step_0_off_they_read_the_samples_own_input_and_the_consolidation_declares_nothing_more(self):
        namespace = self._namespace(False)
        wildcards = types.SimpleNamespace(sample="SSB000004.1")
        assert namespace["get_mining_input"](wildcards) == "data/genomes/SSB000004.1"
        assert namespace["get_gene_prediction_dir"](wildcards) == [] and namespace["get_gene_prediction_sample_input"](wildcards) == []

    @pytest.mark.parametrize("switch", [True, "true", "TRUE", "yes", "1", "on"])
    def test_the_switch_is_read_as_every_opt_in_is(self, switch):
        assert _parse_common(_enabled())["GENE_PREDICTION_ENABLED"] is True
        assert _parse_common({"gene_prediction": {"enabled": switch, "strategy": "geneml"}})["GENE_PREDICTION_ENABLED"] is True

    @pytest.mark.parametrize("switch", [False, None, "false", "0", "no", "off", "", "maybe"])
    def test_anything_else_leaves_step_0_off(self, switch):
        assert _parse_common({"gene_prediction": {"enabled": switch}})["GENE_PREDICTION_ENABLED"] is False
        assert _parse_common({})["GENE_PREDICTION_ENABLED"] is False


# --------------------------------------------------------------------------------------------------------------------
# The rule and its script


def _blocks(smk: Path) -> dict[str, str]:
    text = smk.read_text(encoding="utf-8")
    matches = list(re.finditer(r"^rule (\w+):", text, flags=re.M))
    return {m.group(1): text[m.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)] for i, m in enumerate(matches)}


class TestTheRule:
    def test_it_is_declarative_and_runs_in_the_named_environment_like_bgc_annotate(self):
        block = _blocks(RULES_DIR / "gene_prediction.smk")["gene_prediction"]
        assert 'sequence=get_genome_input,' in block  # the sample's own input: the sheet's path
        assert 'directory(L("results/{sample}/gene_prediction"))' in block  # a directory, as a mining tool's output
        assert 'conda:\n        "funsuite-bgc-np"' in block and 'threads: rule_cpus("gene_prediction")' in block
        assert 'script:\n        "../scripts/run_gene_prediction.py"' in block and 'log:\n        "logs/{sample}/gene_prediction.log"' in block
        assert 'mem_mb=config.get("gene_prediction", {}).get("mem_mb", 16000)' in block and 'time_min=config.get("gene_prediction", {}).get("time_min", 1440)' in block

    def test_it_forwards_the_limit_without_a_fallback_so_the_table_stays_the_one_default(self):
        """T546's note: a rule that read `max_sequence_bp` with a fallback would repeat the default of `TOOL_DEFAULTS` (and trip
        `test_rules_forward_the_config_without_a_fallback`). Unset, the value is not forwarded and the command applies the table's."""
        block = _blocks(RULES_DIR / "gene_prediction.smk")["gene_prediction"]
        assert 'max_sequence_bp=config.get("gene_prediction", {}).get("max_sequence_bp"),' in block
        for key in re.findall(r'\.get\(\s*"(\w+)",', block):
            assert key not in {name for keys in TOOL_DEFAULTS.values() for name in keys}, f"the rule repeats a default for {key}"

    def test_every_mining_job_reads_the_input_function_that_follows_the_switch(self):
        text = (RULES_DIR / "bgc_mining.smk").read_text(encoding="utf-8")
        blocks = _blocks(RULES_DIR / "bgc_mining.smk")
        for rule in ("antismash_mining", "fbgm_mining", "funbgcex_mining", "icsbgc_mining", "cassis_mining", "starfish_mining"):
            assert "get_mining_input," in blocks[rule] and "get_genome_input" not in blocks[rule], rule
        assert "get_genome_input" not in text
        consolidation = blocks["bgc_consolidation"]
        assert "gene_prediction=get_gene_prediction_dir," in consolidation and "sample_input=get_gene_prediction_sample_input," in consolidation

    def test_the_snakefile_includes_it_and_gates_and_targets_it_only_when_enabled(self):
        text = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        assert 'include: "rules/gene_prediction.smk"' in text
        assert text.index('include: "rules/gene_prediction.smk"') < text.index('include: "rules/bgc_mining.smk"')
        assert re.search(r'if GENE_PREDICTION_ENABLED:\s+TARGETS\.extend\(\s*expand\(\s*L\("results/\{sample\}/gene_prediction"\)', text)
        assert re.search(r"if GENE_PREDICTION_ENABLED:\s+from funsuite_bgc_np\.gene_prediction import DEFAULT_STRATEGY", text)
        # a run without Gene Prediction hands the gate what it did: the key is added only when the gate holds tools (snakefmt may split the expression over lines)
        assert re.search(r'\*\*\(\s*\{"gene_prediction": gene_prediction_gate\}\s*if gene_prediction_gate\s*else \{\}\s*\)', text)


class TestTheRuleScript:
    def _run(self, tmp_path: Path, strategy: str = "geneml", **options):
        import run_gene_prediction as script

        output = tmp_path / "results" / "S1" / "gene_prediction"
        source = tmp_path / "data" / "S1"
        source.mkdir(parents=True)

        def make_files(command, **kwargs):  # the command the strategy would run writes the two files the rule needs
            output.mkdir(parents=True, exist_ok=True)
            if options.pop("write", True):
                (output / "S1.gbk").write_text("LOCUS\n", encoding="utf-8")
                (output / "gene_prediction.json").write_text('{"starfish": {"captains": 0}}', encoding="utf-8")  # Gene Prediction always runs starfish (T628): its record is the rule's check
            return 0

        with mock.patch("strategies.base.run_logged_command", side_effect=make_files) as run:
            result = script.run_gene_prediction_job(
                source, output, "S1", strategy, log_file=tmp_path / "logs" / "S1" / "gene_prediction.log", **{k: v for k, v in options.items() if k != "write"}
            )
        return run, result, output, source

    def test_it_runs_the_command_with_the_sample_id_the_strategy_the_limit_and_the_rules_threads(self, tmp_path):
        run, result, output, source = self._run(tmp_path, max_sequence_bp=2_000_000, timeout_min=90, threads=6)
        command = run.call_args.args[0]
        assert result == (output / "S1.gbk", output / "gene_prediction.json")
        assert command[:3] == ["funsuite", "gene-prediction", str(source)] and command[command.index("--sample-id") + 1] == "S1"
        assert run.call_args.kwargs["timeout_key"] == "gene_prediction" and run.call_args.kwargs["timeout_min"] == 90
        args = build_parser().parse_args(command[1:])  # the command accepts everything the rule emits
        assert (args.command, args.strategy, args.sample_id, args.max_sequence_bp, args.cpus, args.timeout_min) == ("gene-prediction", "geneml", "S1", 2_000_000, 6, 90.0)
        assert args.output_dir == str(output) and args.sample_dir == str(source) and args.log_dir == str(tmp_path / "logs" / "S1")

    def test_an_unset_limit_is_not_forwarded_so_the_commands_default_applies(self, tmp_path):
        run, *_ = self._run(tmp_path)
        command = run.call_args.args[0]
        assert "--max-sequence-bp" not in command and build_parser().parse_args(command[1:]).max_sequence_bp == TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]

    def test_a_command_that_exits_0_without_the_files_is_an_error_never_a_silent_success(self, tmp_path):
        with pytest.raises(FileNotFoundError, match=r"wrote no .*S1\.gbk"):
            self._run(tmp_path, write=False)

    def test_an_unknown_strategy_is_refused_by_the_factory_before_any_command_runs(self, tmp_path):
        for strategy in ("nope", "combined_x"):
            with mock.patch("strategies.base.run_logged_command") as run, pytest.raises(ValueError, match=r"gene_prediction\.strategy.*annevo, combined, combined_evm, geneml, helixer, tiberius, vipsania"):
                import run_gene_prediction as script

                script.run_gene_prediction_job(tmp_path, tmp_path / "o", "S1", strategy)
            run.assert_not_called()

    def test_the_snakemake_entry_reads_the_rules_input_output_params_and_wildcard(self, tmp_path):
        import run_gene_prediction as script

        smk = types.SimpleNamespace(
            input={"sequence": str(tmp_path / "data" / "S1")},
            output=[str(tmp_path / "results" / "S1" / "gene_prediction")],
            params=types.SimpleNamespace(strategy="tiberius", max_sequence_bp=None),
            wildcards=types.SimpleNamespace(sample="S1"),
            log=[str(tmp_path / "logs" / "S1" / "gene_prediction.log")],
            threads=3,
            config={"timeouts": {"gene_prediction": 120}},
        )
        with mock.patch.object(script, "run_gene_prediction_job") as job:
            script.main_snakemake(smk)
        job.assert_called_once_with(
            input_path=tmp_path / "data" / "S1",
            output_dir=tmp_path / "results" / "S1" / "gene_prediction",
            sample_id="S1",
            strategy="tiberius",
            max_sequence_bp=None,
            timeout_min=120.0,
            log_file=tmp_path / "logs" / "S1" / "gene_prediction.log",
            threads=3,
            starfish=True,  # T628: the rule's `starfish` param is implied by gene_prediction.enabled (Gene Prediction always runs starfish)
        )
        smk.params.starfish = True
        with mock.patch.object(script, "run_gene_prediction_job") as job:
            script.main_snakemake(smk)
        assert job.call_args.kwargs["starfish"] is True

    def test_the_report_name_is_the_packages(self):
        import run_gene_prediction as script
        from funsuite_bgc_np.step_reports import GENE_PREDICTION_REPORT

        assert script.REPORT_NAME == GENE_PREDICTION_REPORT.name


class _Inputs(list):
    """What Snakemake hands a rule script as `input`: the unnamed files in order, the named ones as attributes."""

    def __init__(self, files, **named):
        super().__init__(files)
        for name, value in named.items():
            setattr(self, name, value)


class TestTheConsolidationRule:
    def _run(self, tmp_path: Path, inputs):
        import run_consolidation as script

        smk = types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample="S1"),
            input=inputs,
            output=[str(tmp_path / "results" / "S1" / "consolidated" / "fungi_bgc_consolidated.json")],
            params=types.SimpleNamespace(strategy="consensus", sample_metadata={}),
            log=None,
            threads=2,
            config={},
        )
        with mock.patch.object(script, "run_consolidation_job") as job, mock.patch.object(script, "declared_subdirectories", side_effect=lambda sample_dir, paths: [Path(p).name for p in paths]) as declared:
            script.main_snakemake(smk)
        return job.call_args.kwargs, declared.call_args.args[1]

    def test_with_step_0_the_report_and_the_input_ask_for_the_flag_and_are_no_tool_directory(self, tmp_path):
        inputs = _Inputs(
            ["results/S1/antismash", "results/S1/fbgm", "results/S1/gene_prediction", "data/genomes/S1"],
            gene_prediction=["results/S1/gene_prediction"],
            sample_input=["data/genomes/S1"],
        )
        options, only = self._run(tmp_path, inputs)
        assert options["from_gene_prediction"] is True and options["sample_input"] == Path("data/genomes/S1")
        assert only == ["results/S1/antismash", "results/S1/fbgm"]  # `--only` names the tool directories the rule declared, never Gene Prediction's

    def test_without_step_0_the_rule_is_what_it_was(self, tmp_path):
        inputs = _Inputs(["results/S1/antismash", "results/S1/fbgm"], gene_prediction=[], sample_input=[])
        options, only = self._run(tmp_path, inputs)
        assert options["from_gene_prediction"] is False and options["sample_input"] is None and only == ["results/S1/antismash", "results/S1/fbgm"]
        options, only = self._run(tmp_path, ["results/S1/antismash"])  # a plain list: no named input at all
        assert options["from_gene_prediction"] is False and only == ["results/S1/antismash"]

    def test_the_strategy_passes_the_two_flags_the_command_accepts_and_nothing_without_them(self, tmp_path):
        from strategies.mining_strategies import ConsensusMiningStrategy

        def command(**config):
            with mock.patch("strategies.mining_strategies.run_step_command") as run, mock.patch.object(Path, "is_file", return_value=True):
                ConsensusMiningStrategy().mine(tmp_path / "results" / "S1", tmp_path / "results" / "S1" / "consolidated", config=config)
            return run.call_args.args[0]

        flagged = command(from_gene_prediction=True, sample_input="data/genomes/S1")
        assert flagged[flagged.index("--from-gene-prediction") : flagged.index("--from-gene-prediction") + 3] == ["--from-gene-prediction", "--sample-input", "data/genomes/S1"]
        args = build_parser().parse_args(flagged[1:])
        assert args.from_gene_prediction is True and args.sample_input == "data/genomes/S1"
        plain = command()
        assert "--from-gene-prediction" not in plain and "--sample-input" not in plain


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight: the onstart gate verifies the strategy's predictors, only when Gene Prediction is enabled

NO_TOOLS = {"tools": {"bgc_mining": [], "bgc_annotate": [], "chemical_structure": [], "chemical_classification": [], "bioactivity_properties": []}}


class TestTheOnstartGate:
    @staticmethod
    def _gate(config: dict, verified: list | None = None):
        from test_workflow_patterns import _run_onstart

        with (
            mock.patch("funsuite_bgc_np.setup_tools.preflight_check_tools") as preflight,
            mock.patch("funsuite_bgc_np.starfish.verify_starfish_dependencies") as families,  # Gene Prediction's starfish db/ (T628: every pinned file, checked beside the gate)
        ):
            _run_onstart(config)
        if verified is not None:
            verified.extend(families.call_args_list)
        return preflight.call_args.kwargs["tools"]

    @pytest.mark.parametrize(
        ("strategy", "tools"),
        [("geneml", ["geneml", "starfish"]), ("tiberius", ["tiberius", "starfish"]), ("vipsania", ["vipsania", "starfish"]), ("helixer", ["helixer", "starfish"]), ("annevo", ["annevo", "starfish"]), ("GeneML ", ["geneml", "starfish"])],
    )
    def test_the_predictors_of_the_strategy_are_gated_when_step_0_is_enabled(self, strategy, tools):
        gated = self._gate({**NO_TOOLS, "gene_prediction": {"enabled": True, "strategy": strategy}})
        assert gated["gene_prediction"] == tools and list(gated)[0] == "gene_prediction"

    def test_a_run_without_step_0_hands_the_gate_exactly_what_it_did(self):
        for config in (NO_TOOLS, {**NO_TOOLS, "gene_prediction": {"enabled": False, "strategy": "tiberius"}}):
            assert "gene_prediction" not in self._gate(config)

    def test_the_gate_asks_the_function_the_command_asks(self):
        """`required_tools_for_step("gene_prediction", strategy=...)`: the default strategy lists every member of the combination (T559:
        the five predictors, MetaEuk, miniprot with the evidence, and TSEBRA)."""
        from funsuite_bgc_np.setup_tools import required_tools_for_step

        gated = self._gate({**NO_TOOLS, "gene_prediction": {"enabled": True}})
        assert gated["gene_prediction"] == required_tools_for_step("gene_prediction", strategy=DEFAULT_STRATEGY) and gated["gene_prediction"][-1] == "starfish"

    def test_step_0_verifies_every_pinned_file_of_starfishs_db_before_any_job_and_a_run_without_step_0_does_not(self):
        """T628: starfish always runs with Gene Prediction, and its six families read every pinned file of `db/`, not the YR pair alone."""
        verified: list = []
        self._gate({**NO_TOOLS, "gene_prediction": {"enabled": True, "strategy": "geneml"}}, verified)
        assert [call.kwargs for call in verified] == [{"families": True}]
        verified.clear()
        self._gate(NO_TOOLS, verified)
        assert verified == []

    def test_a_predictor_that_is_not_installed_stops_the_run_naming_funsuite_setup(self):
        """The real helpers, no stand-in: the test environment has no `FUNSUITE_GENEML_ENV`."""
        from test_workflow_patterns import _run_onstart

        with pytest.raises(RuntimeError, match=r"geneml.*failed pre-flight verification[\s\S]*funsuite setup --tools geneml"):
            _run_onstart({**NO_TOOLS, "gene_prediction": {"enabled": True, "strategy": "geneml"}})


# --------------------------------------------------------------------------------------------------------------------
# The DAG, through real dry runs of the workflow


def _dry_run(*configs: Path, extra: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "snakemake", "-n", "--snakefile", str(REPO_ROOT / "workflow" / "Snakefile"), "--configfile", *map(str, configs), *(extra or [])]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "PYTHONPATH": str(REPO_ROOT / "src")}
    return subprocess.run(command, capture_output=True, text=True, env=env, timeout=300, check=False, cwd=REPO_ROOT)


def _jobs(output: str) -> dict[str, dict[str, str]]:
    """{rule: {"input": ..., "output": ...}} of the jobs a dry run plans."""
    jobs: dict[str, dict[str, str]] = {}
    for match in re.finditer(r"^(?:local)?rule (\w+):\n((?:    .*\n)+)", output, flags=re.M):
        fields = dict(re.findall(r"^    (\w+): (.*)$", match.group(2), flags=re.M))
        jobs[match.group(1)] = {"input": fields.get("input", ""), "output": fields.get("output", "")}
    return jobs


@pytest.mark.layout2  # the dry run is a subprocess: the layout a fresh run writes
class TestTheDag:
    def test_with_step_0_gene_prediction_is_planned_before_every_mining_job_and_the_consolidation_is_given_it(self):
        result = _dry_run(INTEGRATION, INTEGRATION_STEP_0)
        assert result.returncode == 0, result.stdout + result.stderr
        jobs = _jobs(result.stdout)
        step0 = snakemake_path("results/test_starship/gene_prediction")
        assert jobs["gene_prediction"] == {"input": "tests/fixtures/gene_prediction/synthetic_single.fasta", "output": step0}
        for rule in ("antismash_mining", "fbgm_mining", "funbgcex_mining"):
            assert jobs[rule]["input"] == step0, rule  # the mining tools read Gene Prediction's directory, not the sample's input
        assert step0 in jobs["icsbgc_mining"]["input"].split(", ")
        consolidation = jobs["bgc_consolidation"]["input"].split(", ")
        assert step0 in consolidation and "tests/fixtures/gene_prediction/synthetic_single.fasta" in consolidation
        target = next(job for rule, job in jobs.items() if rule in ("all", "root_all"))  # the target rule: Gene Prediction alone can be asked for
        assert step0 in target["input"].split(", ")

    def test_with_step_0_off_the_plan_has_no_step_0_job_and_the_mining_tools_read_the_samples_input(self):
        result = _dry_run(INTEGRATION)
        assert result.returncode == 0, result.stdout + result.stderr
        jobs = _jobs(result.stdout)
        assert "gene_prediction" not in jobs and "gene_prediction" not in result.stdout
        sample = ".tests/integration/data/genomes/test_sample/test_sample.gbk"
        for rule in ("antismash_mining", "fbgm_mining", "funbgcex_mining"):
            assert jobs[rule]["input"] == sample, rule
        assert sample not in jobs["bgc_consolidation"]["input"]  # no input is added to the consolidation

    def test_the_planned_rules_of_the_default_run_are_the_same_with_the_section_present_and_off(self):
        base = _jobs(_dry_run(INTEGRATION).stdout)
        off = _jobs(_dry_run(INTEGRATION, extra=["--config", "gene_prediction={'enabled': False, 'strategy': 'combined'}"]).stdout)
        assert base == off and len(base) >= 10

    def test_combined_with_step_0_enabled_plans_the_dry_run_since_t559(self):
        result = _dry_run(INTEGRATION, INTEGRATION_STEP_0, extra=["--config", "gene_prediction={'strategy': 'combined'}"])
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
        assert "gene_prediction" in output and "WorkflowError" not in output

    def test_a_fasta_sample_without_step_0_stops_the_dry_run(self):
        result = _dry_run(INTEGRATION, extra=["--config", "samples=.tests/integration/config/samples_gene_prediction.tsv"])
        output = result.stdout + result.stderr
        assert result.returncode != 0 and "WorkflowError" in output and "sample(s) test_starship have format 'fasta'" in output


# --------------------------------------------------------------------------------------------------------------------
# starfish in Gene Prediction, and BGC Mining's skip of it (T569)


@pytest.mark.layout2  # the dry run is a subprocess: the layout a fresh run writes
class TestTheStarfishSwitch:
    """starfish always runs with Gene Prediction (T628, board decision 72, D1): `gene_prediction.starfish` is implied by `gene_prediction.enabled`, as CoreFinder always runs with it."""

    def test_it_is_implied_by_step_0_whether_or_not_the_key_is_given(self):
        assert _parse_common(_enabled())["GENE_PREDICTION_STARFISH"] is True
        for switch in (True, "true", "yes", "1", "on"):  # the old opt-in spelling stays accepted and changes nothing
            assert _parse_common(_enabled(starfish=switch))["GENE_PREDICTION_STARFISH"] is True

    def test_without_step_0_it_is_off(self):
        assert _parse_common({})["GENE_PREDICTION_STARFISH"] is False
        assert _parse_common({"gene_prediction": {"enabled": False}})["GENE_PREDICTION_STARFISH"] is False

    @pytest.mark.parametrize("switch", [False, "false", "0", "no", "off", "maybe"])
    def test_turning_it_off_beside_step_0_stops_the_parse_naming_the_rule(self, switch):
        message = _refusal(_enabled(starfish=switch))
        assert "'gene_prediction.starfish' is false but Gene Prediction is enabled" in message and "always run with Gene Prediction" in message
        assert "Drop gene_prediction.starfish" in message and "disable gene_prediction" in message

    def test_a_key_left_empty_is_not_a_switch(self):
        assert _parse_common(_enabled(starfish=None))["GENE_PREDICTION_STARFISH"] is True

    def test_it_without_step_0_stops_the_parse_naming_the_key_and_the_two_ways_out(self):
        message = _refusal({"gene_prediction": {"enabled": False, "starfish": True}})
        assert "'gene_prediction.starfish' is true but Gene Prediction is not enabled" in message
        assert "gene_prediction.enabled: true" in message and "tools.bgc_mining: [starfish]" in message

    def test_bgc_mining_plans_no_starfish_job_when_step_0_runs_it(self):
        wildcards = types.SimpleNamespace(sample="S1")
        tools = {"tools": {"bgc_mining": ["antismash", "starfish", "consolidate"]}}
        for with_step_0 in (_parse_common({**tools, **_enabled(starfish=True)}), _parse_common({**tools, **_enabled()})):  # with or without the key: Gene Prediction always runs it
            assert with_step_0["get_primary_mining_dirs"](wildcards) == [snakemake_path("results/S1/antismash")]
            assert with_step_0["get_sample_mining_dirs"](wildcards) == [snakemake_path("results/S1/antismash")]
        namespace = _parse_common({**tools})  # a genome input, no Gene Prediction: BGC Mining runs starfish as it always did
        assert namespace["get_primary_mining_dirs"](wildcards) == [snakemake_path("results/S1/antismash"), snakemake_path("results/S1/starfish")]

    def test_the_container_gate_leaves_starfish_to_step_0_too(self):
        """`gate_container_images` is defined above the part the harness executes: its source is read (no image is verified for a rule that is not planned)."""
        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        gate = text[text.index("def gate_container_images(") : text.index("def ", text.index("def gate_container_images(") + 10)]
        assert 'if tool == "starfish" and GENE_PREDICTION_STARFISH:\n            continue' in gate

    def test_the_rule_forwards_the_switch_and_the_strategy_passes_the_flag_the_command_accepts(self, tmp_path):
        block = _blocks(RULES_DIR / "gene_prediction.smk")["gene_prediction"]
        assert "starfish=GENE_PREDICTION_STARFISH," in block
        from strategies.gene_prediction_strategies import GenemlGenePredictionStrategy

        def command(**config):
            with mock.patch("strategies.gene_prediction_strategies.run_step_command") as run:
                GenemlGenePredictionStrategy().predict(tmp_path / "in", tmp_path / "out", config=config)
            return run.call_args.args[0]

        flagged = command(starfish=True, sample_id="S1")
        assert "--starfish" in flagged and build_parser().parse_args(flagged[1:]).starfish is True
        assert "--starfish" not in command(sample_id="S1")

    def test_the_rule_script_stops_the_sample_when_the_report_holds_no_starfish_record(self, tmp_path):
        import run_gene_prediction as script

        def run(record):
            output = tmp_path / "results" / "S1" / "gene_prediction"
            source = tmp_path / "data" / "S1"
            source.mkdir(parents=True, exist_ok=True)

            def make_files(command, **kwargs):
                output.mkdir(parents=True, exist_ok=True)
                (output / "S1.gbk").write_text("LOCUS\n", encoding="utf-8")
                (output / "gene_prediction.json").write_text(__import__("json").dumps({"starfish": record}), encoding="utf-8")
                return 0

            with mock.patch("strategies.base.run_logged_command", side_effect=make_files) as called:
                script.run_gene_prediction_job(source, output, "S1", "geneml", log_file=tmp_path / "logs" / "S1" / "gp.log", starfish=True)
            return called.call_args.args[0]

        assert "--starfish" in run({"captains": 0})
        with pytest.raises(RuntimeError, match="holds no starfish record"):
            run(None)

    def test_the_dag_plans_no_starfish_job_with_step_0_and_plans_it_for_a_genome_input(self):
        listed = ["--config", "tools={'bgc_mining': ['antismash', 'funbgcex', 'starfish', 'consolidate']}"]
        # Gene Prediction always runs starfish (T628): no starfish_mining job, whether or not the old gene_prediction.starfish key is given; INTEGRATION_STEP_0 enables Gene Prediction
        for given in ("", ", 'starfish': True"):
            result = _dry_run(INTEGRATION, INTEGRATION_STEP_0, extra=[*listed, "--config", "gene_prediction={'enabled': True, 'strategy': 'geneml'" + given + "}"])
            assert result.returncode == 0, result.stdout + result.stderr
            skipped = _jobs(result.stdout)
            assert "starfish_mining" not in skipped and "gene_prediction" in skipped and "funbgcex_mining" in skipped
            assert snakemake_path("results/test_starship/starfish") not in skipped["bgc_consolidation"]["input"]
        # a genome input, no Gene Prediction: BGC Mining runs starfish as it always did
        assert "starfish_mining" in _jobs(_dry_run(INTEGRATION, extra=listed).stdout)

    def test_starfish_false_beside_step_0_is_refused_when_the_workflow_is_parsed(self):
        result = _dry_run(INTEGRATION, INTEGRATION_STEP_0, extra=["--config", "gene_prediction={'enabled': True, 'strategy': 'geneml', 'starfish': False}"])
        assert result.returncode != 0 and "'gene_prediction.starfish' is false but Gene Prediction is enabled" in result.stdout + result.stderr


# --------------------------------------------------------------------------------------------------------------------
# BiG-SCAPE is never run with Gene Prediction (T616, decided 2026-10-31: "when execute step 0, always skip big-scape")


@pytest.mark.layout2  # the dry run is a subprocess: the layout a fresh run writes
class TestBigscapeNeverRunsWithStep0:
    """The mirror of CoreFinder always running with Gene Prediction (T614). The shipped config lists `bigscape` in `tools.bgc_mining` and `consolidation.skip_bigscape: false`,
    so neither can be told from a request for it: with `gene_prediction.enabled` they are ignored (no job, no gate), never refused; the consolidation records it as skipped."""

    LISTED = {"tools": {"bgc_mining": ["antismash", "corefinder", "mibig_blast", "bigscape", "consolidate"]}}

    def test_no_bigscape_clustering_job_is_planned_and_the_consolidation_is_not_given_its_directory(self):
        wildcards = types.SimpleNamespace(sample="S1")
        with_step_0 = _parse_common({**self.LISTED, **_enabled()})
        assert with_step_0["get_sample_mining_dirs"](wildcards) == [snakemake_path("results/S1/antismash"), snakemake_path("results/S1/corefinder"), snakemake_path("results/S1/mibig_blast")]
        for config in ({**self.LISTED}, {**self.LISTED, "gene_prediction": {"enabled": False}}):  # without Gene Prediction the workflow is what it was
            assert _parse_common(config)["get_sample_mining_dirs"](wildcards) == [
                snakemake_path("results/S1/antismash"), snakemake_path("results/S1/corefinder"), snakemake_path("results/S1/mibig_blast"), snakemake_path("results/S1/bigscape"),
            ]

    def test_the_targets_leave_the_standalone_rule_out_only_with_step_0(self):
        from test_config_step_keys import _targets

        assert snakemake_path("results/s/bigscape") in _targets({**self.LISTED})
        assert snakemake_path("results/s/bigscape") not in _targets({**self.LISTED, **_enabled()})
        assert snakemake_path("results/s/mibig_blast") in _targets({**self.LISTED, **_enabled()})  # the other searches are untouched

    def test_the_gate_does_not_verify_it_with_step_0_and_still_does_without(self):
        gate = TestTheOnstartGate._gate
        listed = {**NO_TOOLS, "tools": {**NO_TOOLS["tools"], "bgc_mining": ["bigscape", "mibig_blast", "consolidate"]}}
        assert "bigscape" in gate(listed)["bgc_mining"]
        assert "bigscape" not in gate({**listed, **_enabled()})["bgc_mining"]
        # `consolidate` alone: the searches the consolidation makes itself are verified by `required_tools_for_consolidation`, which never lists it with Gene Prediction
        only_consolidate = {**NO_TOOLS, "tools": {**NO_TOOLS["tools"], "bgc_mining": ["consolidate"]}}
        assert "bigscape" in gate(only_consolidate)["bgc_mining"]
        assert "bigscape" not in gate({**only_consolidate, **_enabled()})["bgc_mining"]
        assert "bigscape" not in gate({**only_consolidate, **_enabled(), "consolidation": {"skip_bigscape": False}})["bgc_mining"]
        # CoreFinder is not forced on with Gene Prediction (T823): the gate verifies it through its own `tools.bgc_mining` entry only
        assert "mibig_blast" in gate({**only_consolidate, **_enabled()})["bgc_mining"] and "corefinder" not in gate({**only_consolidate, **_enabled()})["bgc_mining"]
        listed_corefinder = {**NO_TOOLS, "tools": {**NO_TOOLS["tools"], "bgc_mining": ["corefinder", "consolidate"]}}
        assert "corefinder" in gate({**listed_corefinder, **_enabled()})["bgc_mining"]

    def test_the_parse_accepts_the_shipped_defaults_with_step_0_and_refuses_nothing_new(self):
        _parse_common({**self.LISTED, **_enabled(), "consolidation": {"skip_bigscape": False}})
        _parse_common({**self.LISTED, **_enabled(), "consolidation": {"skip_bigscape": True}})  # skipping it says what the rule says

    def test_the_dag_plans_no_bigscape_job_with_step_0_and_plans_it_without(self):
        with_step_0 = _dry_run(INTEGRATION, INTEGRATION_STEP_0)
        assert with_step_0.returncode == 0, with_step_0.stdout + with_step_0.stderr
        planned = _jobs(with_step_0.stdout)
        assert "bigscape_clustering" not in planned and "gene_prediction" in planned and "bgc_consolidation" in planned
        assert snakemake_path("results/test_starship/bigscape") not in planned["bgc_consolidation"]["input"]
        assert "bigscape" not in planned["bgc_consolidation"]["input"]
        assert "mibig_blast" in planned  # the other search stays planned
        assert "bigscape" not in with_step_0.stdout.replace("skip_bigscape", "")  # no job, no input, no log path of it anywhere in the plan
        off = _jobs(_dry_run(INTEGRATION).stdout)
        assert "bigscape_clustering" in off and snakemake_path("results/test_sample/bigscape") in off["bgc_consolidation"]["input"]
