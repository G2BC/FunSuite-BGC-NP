"""Unit tests for Snakemake workflow design patterns (Adapter, Strategy, Factory)."""

from pathlib import Path
import ast
import contextlib
import inspect
import json
import os
import re
import subprocess
import tempfile
import textwrap
import types
import argparse
import unittest
import sys
from unittest import mock

# Ensure workflow/scripts is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import yaml
except ImportError:
    yaml = None

from factory import ToolAdapterFactory, StrategyFactory
from adapters.base import ToolAdapter, active_env_prefix, build_subprocess_env
from strategies.base import (
    MiningStrategy,
    StructurePredictionStrategy,
    ChemicalClassificationStrategy,
    BioactivityPredictionStrategy,
)


class TestWorkflowPatterns(unittest.TestCase):
    """Test suite for adapter, strategy, and factory patterns."""

    def test_tool_adapter_factory_registrations(self):
        """Verify all required tool adapters are registered and instantiate properly."""
        expected_tools = [
            "antismash",
            "bgc_mac_map",
            "bigscape",
            "cassis",
            "smips",
            "classyfire",
            "corefinder",
            "deeppk",
            "fbgm",
            "funbgcex",
            "icsbgc",
            "mibig_blast",
            "npclassifier",
            "starfish",
        ]
        registered = ToolAdapterFactory.list_adapters()
        for tool in expected_tools:
            self.assertIn(tool, registered)
            adapter = ToolAdapterFactory.get_adapter(tool)
            self.assertIsInstance(adapter, ToolAdapter)
            self.assertEqual(adapter.name, tool)

    def test_no_adapter_duplicates_a_pipeline_stage_strategy(self):
        """Chemical Structure is a Strategy, not a tool adapter: no 'raichu' adapter may reappear."""
        self.assertNotIn("raichu", ToolAdapterFactory.list_adapters())
        self.assertEqual(
            StrategyFactory.get_structure_strategy("raichu").name, "raichu"
        )

    def test_tool_adapter_factory_invalid_tool(self):
        """Verify requesting unknown tool raises ValueError with clear message."""
        with self.assertRaises(ValueError) as ctx:
            ToolAdapterFactory.get_adapter("unknown_engine_xyz")
        self.assertIn("unknown_engine_xyz", str(ctx.exception))

    def test_removed_pfam_window_classifier_has_no_adapter(self):
        """The Pfam-window classifier (`toucan`) was removed; no adapter may reappear."""
        self.assertNotIn("toucan", ToolAdapterFactory.list_adapters())
        with self.assertRaises(ValueError):
            ToolAdapterFactory.get_adapter("toucan")

    def test_strategy_factory_mining(self):
        """Verify BGC Mining mining strategies."""
        strat_consensus = StrategyFactory.get_mining_strategy("consensus")
        self.assertIsInstance(strat_consensus, MiningStrategy)
        self.assertEqual(strat_consensus.name, "consensus")

        self.assertEqual(StrategyFactory.list_mining_strategies(), ["consensus"])
        for alias in ["single", "single_tool", "nonexistent"]:
            with self.assertRaises(ValueError) as ctx:
                StrategyFactory.get_mining_strategy(alias)
            self.assertIn(alias, str(ctx.exception))
            self.assertIn("consensus", str(ctx.exception))
            self.assertIn("consolidation.strategy", str(ctx.exception))  # T96: the key to fix

    def test_strategy_factory_structure(self):
        """Verify Chemical Structure structure prediction strategies."""
        for engine in ["ensemble", "raichu", "maspr"]:
            strat = StrategyFactory.get_structure_strategy(engine)
            self.assertIsInstance(strat, StructurePredictionStrategy)
            self.assertEqual(strat.name, engine)

        with self.assertRaises(ValueError) as ctx:
            StrategyFactory.get_structure_strategy("invalid_engine")
        self.assertIn("chemical_structure.engine", str(ctx.exception))
        self.assertIn("maspr", str(ctx.exception))

    def test_classification_strategy_reads_only_the_npclassifier_enabled_switch(self):
        """The `npclassifier:` config section has one setting since T191: enabled=false skips; the removed
        REST keys are refused (never forwarded, never ignored)."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        calls = []
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0):
            strat.classify(
                Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config={"npclassifier": {"enabled": True}}
            )
            strat.classify(
                Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config={"npclassifier": {"enabled": False}}
            )
            strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"))
            for key in ("endpoint", "timeout_s", "max_retries", "requests_per_second", "cache_dir"):
                with self.assertRaises(ValueError) as ctx:
                    strat.classify(
                        Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config={"npclassifier": {key: "x"}}
                    )
                self.assertIn("were removed: NP-Classifier no longer runs through the GNPS2 REST service", str(ctx.exception))
                self.assertIn(key, str(ctx.exception))
                self.assertIn("funsuite setup --tools npclassifier", str(ctx.exception))
        self.assertEqual(len(calls), 3)  # the refused configs started no command
        self.assertEqual(calls[0][:3], ["funsuite", "chemical-classification", "s.json"])
        self.assertFalse([a for a in calls[0] if a.startswith("--npclassifier-")])
        self.assertNotIn("--skip-npclassifier", calls[0])
        self.assertIn("--skip-npclassifier", calls[1])
        self.assertNotIn("--skip-npclassifier", calls[2])
        self.assertNotIn("--npclassifier-endpoint", calls[2])

    def test_classification_strategy_forwards_classyfire_config(self):
        """The `classyfire:` config section becomes --classyfire-* flags; enabled=false skips."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        calls = []
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0):
            strat.classify(
                Path("s.json"), Path("out/c.json"), Path("out/c.tsv"),
                config={"classyfire": {"mirror": "", "endpoint": "http://cf.local:3000", "submit_queries": False,
                                       "poll_timeout_s": 120, "cache_dir": "/tmp/cfc"}},
            )
            strat.classify(
                Path("s.json"), Path("out/c.json"), Path("out/c.tsv"),
                config={"classyfire": {"enabled": False, "endpoint": "http://cf.local:3000"}},
            )
            strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"))
        self.assertEqual(calls[0][calls[0].index("--classyfire-mirror") + 1], "")
        self.assertEqual(calls[0][calls[0].index("--classyfire-endpoint") + 1], "http://cf.local:3000")
        self.assertEqual(calls[0][calls[0].index("--classyfire-poll-timeout") + 1], "120")
        self.assertIn("--classyfire-cache-dir", calls[0])
        self.assertIn("--classyfire-lookup-only", calls[0])
        self.assertNotIn("--skip-classyfire", calls[0])
        self.assertIn("--skip-classyfire", calls[1])
        self.assertNotIn("--classyfire-endpoint", calls[1])
        self.assertNotIn("--skip-classyfire", calls[2])
        self.assertNotIn("--classyfire-endpoint", calls[2])
        self.assertNotIn("--classyfire-lookup-only", calls[2])

    def test_classyfire_adapter_command(self):
        """The standalone adapter shells out to `funsuite classyfire --input ... --output ...`."""
        adapter = ToolAdapterFactory.get_adapter("classyfire")
        captured = {}
        with mock.patch.object(adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)):
            out = adapter.run(
                Path("results/s1/chemical_structure/chemical_structure.json"),
                Path("results/s1/classyfire"),
                config={"endpoint": "http://cf.local:3000", "max_retries": 2, "requests_per_second": 0, "submit_queries": "false"},
            )
        self.assertEqual(out, Path("results/s1/classyfire/classyfire_results.json"))
        cmd = captured["cmd"]
        self.assertEqual(cmd[:2], ["funsuite", "classyfire"])
        self.assertEqual(cmd[cmd.index("--input") + 1], "results/s1/chemical_structure/chemical_structure.json")
        self.assertEqual(cmd[cmd.index("--endpoint") + 1], "http://cf.local:3000")
        self.assertEqual(cmd[cmd.index("--retries") + 1], "2")
        self.assertEqual(cmd[cmd.index("--rate") + 1], "0")
        self.assertIn("--lookup-only", cmd)

    def test_npclassifier_adapter_command(self):
        """The standalone adapter shells out to `funsuite npclassifier --input ... --output ...`."""
        adapter = ToolAdapterFactory.get_adapter("npclassifier")
        adapter.timeout_min = 90
        captured = {}
        with mock.patch.object(adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)):
            out = adapter.run(
                Path("results/s1/chemical_structure/chemical_structure.json"),
                Path("results/s1/npclassifier"),
                config={"output_name": "np.json"},
                threads=3,
            )
        self.assertEqual(out, Path("results/s1/npclassifier/np.json"))
        cmd = captured["cmd"]
        self.assertEqual(cmd[:2], ["funsuite", "npclassifier"])
        self.assertEqual(cmd[cmd.index("--input") + 1], "results/s1/chemical_structure/chemical_structure.json")
        self.assertEqual(cmd[cmd.index("--output") + 1], "results/s1/npclassifier/np.json")
        self.assertEqual(cmd[cmd.index("--cpus") + 1], "3")
        self.assertEqual(cmd[cmd.index("--timeout-min") + 1], "90")
        self.assertFalse([a for a in cmd if a in ("--endpoint", "--retries", "--rate", "--cache-dir", "--timeout")])
        # The removed REST keys are refused, naming the replacement; no command is started.
        for key in ("endpoint", "timeout_s", "max_retries", "requests_per_second", "cache_dir"):
            with mock.patch.object(adapter, "_execute_command") as execute:
                with self.assertRaises(ValueError) as ctx:
                    adapter.run(Path("in.json"), Path("out"), config={key: "x"})
            self.assertIn("were removed: NP-Classifier no longer runs through the GNPS2 REST service", str(ctx.exception))
            execute.assert_not_called()

    def test_strategy_factory_classification(self):
        """Verify Chemical Classification chemical classification strategies."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        self.assertIsInstance(strat, ChemicalClassificationStrategy)
        self.assertEqual(strat.name, "bgc_mac")
        self.assertEqual(StrategyFactory.list_classification_strategies(), ["bgc_mac"])

        for alias in ["npclassifier", "chemont", "invalid_method"]:
            with self.assertRaises(ValueError) as ctx:
                StrategyFactory.get_classification_strategy(alias)
            self.assertIn(alias, str(ctx.exception))
            self.assertIn("chemical_classification.method", str(ctx.exception))
            self.assertIn("bgc_mac", str(ctx.exception))

    def test_bioactivity_strategy_forwards_deeppk_config_only_when_enabled(self):
        """Deep-PK is opt-in (T95): `enabled: true` passes --deeppk and the --deeppk-* flags; a
        missing, false or null `enabled` passes none of them, so nothing is sent (never a skip flag)."""
        strat = StrategyFactory.get_bioactivity_strategy("ensemble")
        calls = []
        settings = {"endpoint": "http://dp.local/api/predict", "pred_type": "toxicity",
                    "poll_interval_s": 10, "job_timeout_s": 600, "cache_dir": "/tmp/dpk"}
        configs = [
            {"deeppk": {"enabled": True, **settings}},
            {"deeppk": {"enabled": False, "endpoint": "http://dp.local/api/predict"}, "admet_ai": {"enabled": False}},
            {"deeppk": settings},  # the section without `enabled`: off
            {"deeppk": {"enabled": None, **settings}},
            {"deeppk": {"enabled": "false", **settings}},
            None,
        ]
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0):
            for config in configs:
                strat.predict_bioactivity(
                    Path("s.json"), Path("c.json"), Path("out/b.json"), Path("out/b.tsv"), config=config
                )
            strat.predict_bioactivity(Path("s.json"), Path("c.json"), Path("out/b.json"), Path("out/b.tsv"))
        on = calls[0]
        self.assertEqual(on[:3], ["funsuite", "bioactivity-properties", "s.json"])
        self.assertEqual(on.count("--deeppk"), 1)
        self.assertLess(on.index("--deeppk"), on.index("--deeppk-endpoint"))
        self.assertEqual(on[on.index("--deeppk-endpoint") + 1], "http://dp.local/api/predict")
        self.assertEqual(on[on.index("--deeppk-pred-type") + 1], "toxicity")
        self.assertEqual(on[on.index("--deeppk-poll-interval") + 1], "10")
        self.assertEqual(on[on.index("--deeppk-job-timeout") + 1], "600")
        self.assertIn("--deeppk-cache-dir", on)
        self.assertIn("--skip-admet-ai", calls[1])
        for call in calls[1:]:
            self.assertNotIn("--deeppk", call)
            self.assertNotIn("--skip-deeppk", call)
            self.assertFalse([a for a in call if a.startswith("--deeppk-")], call)
        self.assertEqual(len(calls), len(configs) + 1)

    def test_deeppk_flags_the_workflow_emits_exist_in_the_funsuite_cli(self):
        """The strategy's flags are options `funsuite bioactivity-properties` really has, and `--skip-deeppk`
        (removed, T95) is not among the ones it advertises."""
        from adapters.deeppk import deeppk_bioactivity_options

        flags = deeppk_bioactivity_options({"enabled": True, **{
            "endpoint": "http://x/y", "pred_type": "admet", "timeout_s": 1, "max_retries": 2,
            "poll_interval_s": 3, "job_timeout_s": 4, "cache_dir": "/c"}})
        self.assertEqual(flags[0], "--deeppk")
        options = TestMasprWrapperWiring._cli_options("bioactivity-properties")
        for token in (t for t in flags if t.startswith("--")):
            self.assertIn(token, options, f"`funsuite bioactivity-properties` has no option {token}")
        self.assertEqual(deeppk_bioactivity_options({"enabled": False}), [])
        self.assertEqual(deeppk_bioactivity_options({}), [])
        self.assertEqual(deeppk_bioactivity_options(None), [])

    def test_deeppk_enabled_only_for_a_true_value(self):
        from adapters.deeppk import deeppk_enabled

        for on in (True, "true", "True", "yes", "1", "on"):
            self.assertTrue(deeppk_enabled({"enabled": on}), on)
        for off in (False, None, "false", "no", "0", "", 0, 1, [], {}):
            self.assertFalse(deeppk_enabled({"enabled": off}), off)
        self.assertFalse(deeppk_enabled({}))
        self.assertFalse(deeppk_enabled(None))

    def test_rule_script_takes_deeppk_as_an_opt_in_flag(self):
        """`run_bioactivity_prediction.py` (standalone mode) has `--deeppk` and no `--skip-deeppk`."""
        text = (SCRIPTS_DIR / "run_bioactivity_prediction.py").read_text(encoding="utf-8")
        self.assertIn('"--deeppk"', text)
        self.assertNotIn("skip-deeppk", text)
        self.assertIn('"deeppk": {"enabled": args.deeppk}', text)

    def test_classification_strategy_forwards_chamois_only_when_enabled(self):
        """CHAMOIS is opt-in (T101): `chemical_classification.chamois.enabled: true` passes --chamois; a missing,
        false or null `enabled` passes no CHAMOIS flag at all (never the removed --skip-chamois)."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        calls = []
        configs = [
            {"chamois": {"enabled": True}},
            {"chamois": {"enabled": False}, "npclassifier": {"enabled": False}},
            {"chamois": {}},  # the section without `enabled`: off
            {"chamois": {"enabled": None}},
            {"chamois": {"enabled": "false"}},
            {"chamois": {"enabled": 1}},  # only a real true (or "true"/"yes"/"on"/"1") asks for it
            None,
        ]
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0):
            for config in configs:
                strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config=config)
            strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"))
        self.assertEqual(calls[0][:3], ["funsuite", "chemical-classification", "s.json"])
        self.assertEqual(calls[0].count("--chamois"), 1)
        for call in calls[1:]:
            self.assertNotIn("--chamois", call)
            self.assertNotIn("--skip-chamois", call)
        self.assertEqual(len(calls), len(configs) + 1)

    def test_chamois_flag_the_workflow_emits_exists_in_the_funsuite_cli(self):
        """The strategy's flag is an option `funsuite chemical-classification` really has; the removed one is hidden."""
        from adapters.chamois import CHAMOIS_ENABLE_FLAG, chamois_cli_options

        self.assertEqual(chamois_cli_options({"enabled": True}), [CHAMOIS_ENABLE_FLAG])
        self.assertIn(CHAMOIS_ENABLE_FLAG, TestMasprWrapperWiring._cli_options("chemical-classification"))
        self.assertEqual(chamois_cli_options({"enabled": False}), [])
        self.assertEqual(chamois_cli_options({}), [])
        self.assertEqual(chamois_cli_options(None), [])

    def test_chamois_enabled_only_for_a_true_value(self):
        from adapters.chamois import chamois_enabled

        for on in (True, "true", "True", "yes", "1", "on"):
            self.assertTrue(chamois_enabled({"enabled": on}), on)
        for off in (False, None, "false", "no", "0", "", 0, 1, [], {}):
            self.assertFalse(chamois_enabled({"enabled": off}), off)
        self.assertFalse(chamois_enabled({}))
        self.assertFalse(chamois_enabled(None))

    def test_rule_script_takes_chamois_as_an_opt_in_flag(self):
        """`run_chemical_classification.py` (standalone mode) has `--chamois` and no `--skip-chamois`."""
        text = (SCRIPTS_DIR / "run_chemical_classification.py").read_text(encoding="utf-8")
        self.assertIn('"--chamois"', text)
        self.assertNotIn("skip-chamois", text)
        self.assertIn('"chamois": {"enabled": args.chamois}', text)

    def test_classification_strategy_forwards_bgc_mac_only_when_enabled(self):
        """BGC-MAC is opt-in since decision 55 (T455): `chemical_classification.bgc_mac.enabled: true` passes --bgc-mac; a
        missing, false or null `enabled` passes no BGC-MAC flag at all (never a --skip-bgc-mac: there is nothing to skip)."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        calls = []
        configs = [
            {"bgc_mac": {"enabled": True}},
            {"bgc_mac": {"enabled": "yes"}},
            {"bgc_mac": {"enabled": False}, "npclassifier": {"enabled": False}},
            {"bgc_mac": {}},  # the section without `enabled`: off
            {"bgc_mac": {"enabled": None}},
            {"bgc_mac": {"enabled": "false"}},
            {"bgc_mac": {"enabled": 1}},  # only a real true (or "true"/"yes"/"on"/"1") asks for it
            {"chamois": {"enabled": True}},  # CHAMOIS asked, BGC-MAC not
            None,
        ]
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0):
            for config in configs:
                strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config=config)
            strat.classify(Path("s.json"), Path("out/c.json"), Path("out/c.tsv"))
        self.assertEqual([("--bgc-mac" in call) for call in calls], [True, True] + [False] * 7 + [False])
        for call in calls:
            self.assertNotIn("--skip-bgc-mac", call)

    def test_bgc_mac_flag_the_workflow_emits_exists_in_the_funsuite_cli(self):
        """The strategy's flag is an option `funsuite chemical-classification` really has."""
        from adapters.bgc_mac_map import BGC_MAC_ENABLE_FLAG, bgc_mac_cli_options, bgc_mac_enabled

        self.assertEqual(BGC_MAC_ENABLE_FLAG, "--bgc-mac")
        self.assertEqual(bgc_mac_cli_options({"enabled": True}), [BGC_MAC_ENABLE_FLAG])
        self.assertIn(BGC_MAC_ENABLE_FLAG, TestMasprWrapperWiring._cli_options("chemical-classification"))
        self.assertEqual(bgc_mac_cli_options({"enabled": False}), [])
        self.assertEqual(bgc_mac_cli_options({}), [])
        self.assertEqual(bgc_mac_cli_options(None), [])
        for on in (True, "true", "True", "yes", "1", "on"):
            self.assertTrue(bgc_mac_enabled({"enabled": on}), on)
        for off in (False, None, "false", "no", "0", "", 0, 1, [], {}):
            self.assertFalse(bgc_mac_enabled({"enabled": off}), off)

    def test_rule_script_takes_bgc_mac_as_an_opt_in_flag(self):
        """`run_chemical_classification.py` (standalone mode) has `--bgc-mac` and no `--skip-bgc-mac`."""
        text = (SCRIPTS_DIR / "run_chemical_classification.py").read_text(encoding="utf-8")
        self.assertIn('"--bgc-mac"', text)
        self.assertNotIn("skip-bgc-mac", text)
        self.assertIn('"bgc_mac": {"enabled": args.bgc_mac}', text)

    def test_strategy_factory_bioactivity(self):
        """Verify Bioactivity & Properties bioactivity prediction strategies."""
        strat = StrategyFactory.get_bioactivity_strategy("ensemble")
        self.assertIsInstance(strat, BioactivityPredictionStrategy)
        self.assertEqual(strat.name, "ensemble")
        self.assertEqual(StrategyFactory.list_bioactivity_strategies(), ["ensemble"])

        for alias in ["chemprop", "invalid_model"]:
            with self.assertRaises(ValueError) as ctx:
                StrategyFactory.get_bioactivity_strategy(alias)
            self.assertIn(alias, str(ctx.exception))
            self.assertIn("bioactivity_properties.model", str(ctx.exception))
            self.assertIn("ensemble", str(ctx.exception))

    def test_config_yaml_validity(self):
        """Verify production and integration config YAML files exist and are well-formed."""
        prod_config_path = REPO_ROOT / "config" / "config.yaml"
        self.assertTrue(prod_config_path.is_file(), f"Missing {prod_config_path}")
        prod_text = prod_config_path.read_text(encoding="utf-8")
        self.assertIn("tools:", prod_text)
        for step in ("bgc_mining", "bgc_annotate", "chemical_structure", "chemical_classification", "bioactivity_properties"):
            self.assertIn(f"  {step}:", prod_text)

        int_config_path = REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"
        self.assertTrue(int_config_path.is_file(), f"Missing {int_config_path}")
        int_text = int_config_path.read_text(encoding="utf-8")
        self.assertIn("tools:", int_text)
        self.assertIn(".tests/integration/config/samples.tsv", int_text)

        if yaml is not None:
            data = yaml.safe_load(prod_text)
            self.assertIn("tools", data)
            int_data = yaml.safe_load(int_text)
            self.assertIn("tools", int_data)

    def test_synthetic_integration_fixture(self):
        """Verify minimal synthetic test fixture exists and contains valid GenBank records."""
        fixture_path = (
            REPO_ROOT
            / ".tests"
            / "integration"
            / "data"
            / "genomes"
            / "test_sample"
            / "test_sample.gbk"
        )
        self.assertTrue(fixture_path.is_file(), f"Missing fixture at {fixture_path}")
        content = fixture_path.read_text(encoding="utf-8")
        self.assertIn("LOCUS", content)
        self.assertIn("test_locus", content)
        self.assertIn("CDS", content)
        self.assertIn("//", content)


RULES_DIR = REPO_ROOT / "workflow" / "rules"
RULE_RE = re.compile(r"^rule (\w+):", re.MULTILINE)
SCRIPT_RE = re.compile(r'^\s+script:\s*\n\s+"([^"]+)"', re.MULTILINE)
CONDA_RE = re.compile(r'^\s+conda:\s*\n\s+(?:rule_env_file\()?"([^"]+)"', re.MULTILINE)
CONTAINER_RE = re.compile(r'^\s+container:\s*\n\s+get_container\("(\w+)"\)', re.MULTILINE)
TOOL_NAME_RE = re.compile(r'tool_name="(\w+)"')


#: Rule name -> `containers:` key of every rule that may run inside a container (T06).
#: Only starfish since T103 (board decision 18): `cassis_mining` and `icsbgc_mining` always run
#: on their conda envs. `smips_mining` is not one either (T80): InterProScan 6 starts its member
#: tools in their own containers, so the rule runs on its conda env and drives the host's
#: container engine.
CONTAINERIZED_RULES = {
    "starfish_mining": "starfish",
}


class _FakeWorkflowError(Exception):
    """Stands in for snakemake.exceptions.WorkflowError when exec'ing common.smk."""
GET_ADAPTER_RE = re.compile(r'get_adapter\("(\w+)"\)')


def _parse_rule_blocks(smk_path: Path) -> dict[str, str]:
    """Return {rule_name: directive text} for every rule in a .smk file."""
    text = smk_path.read_text(encoding="utf-8")
    matches = list(RULE_RE.finditer(text))
    blocks = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks[match.group(1)] = text[match.end() : end]
    return blocks


def _load_bgc_mining_input_functions(config: dict):
    """Execute the BGC Mining producer helpers and parse-time checks of common.smk against a config."""
    text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
    start = text.index("BGC_MINING_MINING_TOOLS = [")
    namespace = {"config": config, "WorkflowError": _FakeWorkflowError}
    exec(compile(text[start:], str(RULES_DIR / "common.smk"), "exec"), namespace)
    return namespace


ENVS_DIR = REPO_ROOT / "workflow" / "envs"


def _load_pip_pins():
    import importlib.util

    spec = importlib.util.spec_from_file_location("pip_pins", REPO_ROOT / "scripts" / "pip_pins.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["pip_pins"] = module
    spec.loader.exec_module(module)
    return module


pip_pins = _load_pip_pins()
#: The editable install of the funsuite package in a post-deploy script: from the repository root the script finds two directories above its own.
PIP_EDITABLE_RE = re.compile(r'^python -m pip install --no-deps -e "\$repo(?:\[([a-z,]+)\])?"$')

#: Extras each env installs on top of the base package (T04). A rule that only shells out
#: to a binary needs no extra; the ML and chemoinformatics stacks are extras so that the
#: base install (and `funsuite --help`) stays light.
EXPECTED_ENV_EXTRAS: dict[str, set[str]] = {
    # T40: Bioactivity & Properties runs here (admet-ai from pip, PIKAChU molecular weight via the structure extra).
    "admet_ai.yaml": {"structure"},
    "antismash.yaml": set(),
    "bgc_mac_map.yaml": {"ml", "bgcmac"},
    "bigscape.yaml": set(),
    "cassis.yaml": set(),
    "cassis_linux.yaml": set(),  # the Linux twin of cassis.yaml, picked by the rule on Linux (T662)
    # T51: bioconda's chamois 0.2.2 only; see HELPER_ENVS (no pip section, no funsuite).
    "chamois.yaml": set(),
    # T39: the standalone ClassyFire adapter needs rdkit (a conda package there) and the CLI only.
    "classyfire.yaml": set(),
    "corefinder.yaml": {"corefinder"},
    "fbgm.yaml": {"ml", "web"},
    "funbgcex.yaml": set(),
    "icsbgc.yaml": set(),
    "icsbgc_linux.yaml": set(),  # the Linux twin of icsbgc.yaml, picked by the rule on Linux (T662)
    # T32, T257: MEME 4.11.2 helper env for cassis.pl and antiSMASH's CASSIS; see HELPER_ENVS.
    "meme.yaml": set(),
    "maspr.yaml": set(),  # helper env of the upstream MASPR predictor, run by the batch driver (T37, T190)
    "npclassifier.yaml": set(),  # helper env of upstream NP-Classifier, run by the batch driver (T191)
    "paras.yaml": set(),  # helper env of upstream PARAS / PARASECT, run by the batch driver (T232)
    "deeploc2.yaml": set(),  # helper env of the user's licensed DeepLoc 2.1 copy, run by the batch driver (T293)
    "eggnog.yaml": set(),  # helper env of eggNOG-mapper v3, whose emapper.py runs as its own process (T271)
    "kofamscan.yaml": set(),  # helper env of KofamScan 1.3.0, whose exec_annotation runs as its own process (T492)
    "dbcan.yaml": set(),  # helper env of run_dbcan 5.2.9, which runs as its own process (T272)
    "kcb.yaml": set(),  # helper env of antiSMASH's KnownClusterBlast builder, run by `funsuite setup --tools kcb_mibig5` (T536)
    "mmseqs2.yaml": set(),  # helper env of MMseqs2 18.8cc5c, which the p450 annotator runs as its own process (T278)
    "hitec.yaml": set(),  # helper env of HIT-EC 2.0.0, run by the batch driver of the ec_predictor_hitec annotator (T471)
    "hitec_macos.yaml": set(),  # the same helper env on macOS, with Accelerate as the BLAS (T497)
    "helixer_linux.yaml": set(),  # the same helper env on Linux, with the rust that can share an environment with HDF5 1.12.1 there (T658)
    "contp.yaml": set(),  # helper env of ConTP 1.0.0, run by the batch driver of the contp annotator (T540)
    "effectorp.yaml": set(),  # helper env of EffectorP 3.0 (python and OpenJDK 17), run as its own process by the effector_predict annotator (T682)
    "localizer.yaml": set(),  # helper env of LOCALIZER (python, OpenJDK 17, perl, EMBOSS), run as its own process by the host_localization annotator (T831)
    "funvfpred.yaml": set(),  # helper env of FunVFPred, whose batch driver the funvfpred annotator runs by path (T683)
    "baktfold.yaml": set(),  # helper env of Baktfold 0.4.0, whose baktfold program `funsuite baktfold` runs as two processes (T287)
    "geneml.yaml": set(),  # helper env of geneML 1.3.2, whose `geneml` command Gene Prediction runs as its own process (T548)
    "tiberius.yaml": set(),  # helper env of Tiberius v2.0.9, run as its own process by Gene Prediction (T548)
    "vipsania.yaml": set(),  # helper env of Vipsania 1.1.0, run as its own process by Gene Prediction (T555)
    "annevo.yaml": set(),  # helper env of ANNEVO v2.3.2, run as its own process by Gene Prediction (T557)
    "helixer.yaml": set(),  # helper env of Helixer v0.3.7 and HelixerPost v0.3.0, run as their own processes by Gene Prediction (T556)
    "metaeuk.yaml": set(),  # helper env of MetaEuk 7.bba0d80, run as its own process by Gene Prediction (T562)
    "miniprot.yaml": set(),  # helper env of miniprot 0.18-r281, run as its own process by Gene Prediction's protein alignment (T558)
    "tsebra.yaml": set(),  # helper env of TSEBRA 1.1.2.5, run as its own process by Gene Prediction's strategy `combined` (T559)
    "evm.yaml": set(),  # helper env of EVidenceModeler 2.1.0, run as its own programs by Gene Prediction's strategy `combined_evm` (T559)
    "minimap2.yaml": set(),  # helper env of minimap2 2.31 and GenomeTools 1.6.6, run as their own processes by Gene Prediction's host-model step (T564)
    "interproscan_native.yaml": set(),  # helper env of the member tools of InterProScan 6.0.3.0 run WITHOUT containers, Linux x86_64 (T656)
    "interproscan_signalp.yaml": set(),  # helper env of SignalP 6's runtime for that native install (T656)
    "interproscan_deeptmhmm2.yaml": set(),  # helper env of DeepTMHMM2's runtime for that native install (T657)
    "mibig_blast.yaml": set(),
    # T85: BGC-MAP runs in bgc_mac_map.yaml through its driver, so no torch here.
    "raichu.yaml": {"structure"},
    # T35: perl < 5.24 + the smips.pl modules (Text::Autoformat via smips.post-deploy.sh);
    # InterProScan 6 is installed separately (T80).
    "smips.yaml": set(),
    "starfish.yaml": set(),
    "starfish_toolkit.yaml": set(),  # helper env of the starfish toolkit (T79)
    "starfish_toolkit_macos.yaml": set(),  # the same helper env on macOS: the package's recipe
}
#: Packages that must never be base dependencies (they belong to ml / structure / web).
HEAVY_PACKAGES = {
    "torch",
    "transformers",
    "fair-esm",
    "hydra-core",
    "rotary-embedding-torch",
    "pikachu-chem",
    "bokeh",
}
#: Root environment spec (T05): the only root-level env file. Rules that import the funsuite
#: package directly reference the environment it creates by name (`conda: "funsuite-bgc-np"`).
ROOT_ENV_FILE = REPO_ROOT / "environment.yml"
ROOT_ENV_NAME = "funsuite-bgc-np"
#: T85: no `ml` / `bgcmac` (BGC-MAC/BGC-MAP runs in bgc_mac_map.yaml through its driver).
ROOT_ENV_EXTRAS = {"structure", "dev"}
PIP_ROOT_EDITABLE_RE = re.compile(r"^-e \.(?:\[([a-z,]+)\])?$")
#: Never in the root environment: every third-party tool lives in its own workflow/envs/ spec
#: (antiSMASH, DIAMOND, BiG-SCAPE, f-BGM's AUGUSTUS and plotting stack, HMMER, raichu,
#: funbgcex + tensorflow, CoreFinder's transformers, ADMET-AI, BGC-MAC/BGC-MAP's torch stack).
ROOT_ENV_EXCLUDED = {
    "pytorch",
    "torch",
    "fair-esm",
    "tensorboard",
    "gradnorm-pytorch",
    "antismash",
    "bigscape",
    "diamond",
    "augustus",
    "hmmer",
    "bokeh",
    "plotly",
    "raichu",
    "funbgcex",
    "tensorflow",
    "transformers",
    "admet-ai",
    "chamois",
    "chamois-tool",
}
#: Helper envs in workflow/envs/ that hold only a non-Python tool a wrapper reaches through
#: FUNSUITE_<TOOL>_DIR: no pip section and no funsuite package. T32, T257: the MEME Suite 4.11.2
#: that cassis.pl and antiSMASH's CASSIS call (FUNSUITE_MEME_DIR names its bin/).
# Helper envs (no funsuite package): the MEME Suite for cassis.pl (T32) and the upstream
# maspr_server.py runtime the driver imports, whose numpy/pandas/scikit-learn pins exclude the package (T37, T190).
# CHAMOIS (T51) is GPL-3.0-or-later and FunSuite never imports it: its env carries no funsuite.
# NP-Classifier (T191) needs the RDKit 2021.03.5 and TensorFlow 2.10 its models were made for, which the
# package's own requirements (pandas>=2, numpy>=1.26 ...) cannot share.
# eggNOG-mapper v3 (T271) runs as its own process from its env's emapper.py; FunSuite never imports it; run_dbcan
# (T272) likewise, from its env's run_dbcan, KofamScan (T492) from its env's exec_annotation, and MMseqs2 (T278) from its env's mmseqs.
HELPER_ENVS = {
    "meme.yaml",
    "maspr.yaml",
    "npclassifier.yaml",
    "paras.yaml",
    "eggnog.yaml",
    "kofamscan.yaml",
    "dbcan.yaml",
    "kcb.yaml",
    "mmseqs2.yaml",
    "hitec.yaml",
    "hitec_macos.yaml",
    "helixer_linux.yaml",
    "contp.yaml",
    "effectorp.yaml",
    "localizer.yaml",
    "funvfpred.yaml",
    "baktfold.yaml",
    "geneml.yaml",
    "tiberius.yaml",
    "vipsania.yaml",
    "helixer.yaml",
    "annevo.yaml",
    "metaeuk.yaml",
    "minimap2.yaml",
    "miniprot.yaml",
    "tsebra.yaml",
    "evm.yaml",
    "interproscan_native.yaml",
    "interproscan_signalp.yaml",
    "interproscan_deeptmhmm2.yaml",
    "deeploc2.yaml",
    "starfish_toolkit.yaml",
    "starfish_toolkit_macos.yaml",
    "chamois.yaml",
}


def _load_pyproject() -> dict:
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        return {}
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _requirement_name(spec: str) -> str:
    return re.split(r"[\s<>=!~\[;]", spec.strip(), maxsplit=1)[0].lower()


@unittest.skipIf(yaml is None, "PyYAML not installed")
class TestEnvFilesInstallFunsuite(unittest.TestCase):
    """Every per-tool env installs funsuite with the extra its rule needs (T04)."""

    def _script_code(self, env_path: Path) -> list[str]:
        """The code lines (no comments, no blank lines) of the post-deploy script that installs the PyPI packages of the spec ``env_path``."""
        env = yaml.safe_load(env_path.read_text(encoding="utf-8"))
        deps = env.get("dependencies", [])
        self.assertIn("pip", deps, f"{env_path.name}: conda dependencies must include 'pip' (the post-deploy script runs `python -m pip`)")
        self.assertEqual([d for d in deps if isinstance(d, dict)], [], f"{env_path.name}: no `pip:` section, the PyPI packages are the post-deploy script's")
        script = env_path.with_name(env_path.stem + ".post-deploy.sh")
        self.assertTrue(script.is_file(), f"missing {script.name}")
        return [line for line in script.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]

    def test_every_env_installs_funsuite_editable_from_repo_root(self):
        env_files = sorted(ENVS_DIR.glob("*.yaml"))
        self.assertEqual(
            {p.name for p in env_files},
            set(EXPECTED_ENV_EXTRAS),
            "workflow/envs/*.yaml and EXPECTED_ENV_EXTRAS are out of sync",
        )
        for env_path in env_files:
            if env_path.name in HELPER_ENVS:
                continue
            editable = [line for line in self._script_code(env_path) if "pip install" in line and " -e " in line]
            self.assertEqual(len(editable), 1, f"{env_path.name}: expected one editable install of the funsuite package, got {editable}")
            if env_path.name == "classyfire.yaml":  # the one spec nothing builds, so it has no pinned PyPI list: pip resolves what the package needs
                self.assertEqual(editable, ['python -m pip install -e "$repo"'])
                continue
            match = PIP_EDITABLE_RE.match(editable[0])
            self.assertIsNotNone(match, f"{env_path.name}: {editable[0]!r} must install -e \"$repo\" or -e \"$repo[extra,...]\" with --no-deps")
            extras = set(match.group(1).split(",")) if match.group(1) else set()
            self.assertEqual(extras, EXPECTED_ENV_EXTRAS[env_path.name], f"{env_path.name}: unexpected extras")

    def test_env_extras_exist_in_pyproject(self):
        pyproject = _load_pyproject()
        if not pyproject:
            self.skipTest("tomllib unavailable")
        declared = set(pyproject["project"]["optional-dependencies"])
        for name, extras in EXPECTED_ENV_EXTRAS.items():
            self.assertTrue(extras <= declared, f"{name}: extras {extras - declared} not declared in pyproject.toml")
        self.assertTrue(ROOT_ENV_EXTRAS <= declared, f"environment.yml: extras {ROOT_ENV_EXTRAS - declared} not declared")

    def test_heavy_packages_are_extras_not_base_dependencies(self):
        pyproject = _load_pyproject()
        if not pyproject:
            self.skipTest("tomllib unavailable")
        base = {_requirement_name(s) for s in pyproject["project"]["dependencies"]}
        self.assertFalse(HEAVY_PACKAGES & base, f"heavy packages must not be base dependencies: {HEAVY_PACKAGES & base}")
        optional = pyproject["project"]["optional-dependencies"]
        in_extras = {_requirement_name(s) for key in ("ml", "corefinder", "structure", "web") for s in optional[key]}
        self.assertTrue(HEAVY_PACKAGES <= in_extras, f"missing from ml/corefinder/structure/web extras: {HEAVY_PACKAGES - in_extras}")
        # T42: the corefinder extra mirrors the upstream BGC-Finder freeze (transformers 4.41.2)
        corefinder_specs = {_requirement_name(s): s for s in optional["corefinder"]}
        self.assertEqual(
            set(corefinder_specs),
            {"torch", "transformers", "tokenizers", "huggingface-hub", "safetensors", "numpy", "pandas"},
        )
        self.assertIn("<5", corefinder_specs["transformers"], "transformers is pinned below 5 (BGC-Finder freeze, T42)")
        self.assertNotIn("transformers", {_requirement_name(s) for s in optional["ml"]}, "transformers is CoreFinder-only (T05)")
        self.assertEqual(optional["all"], ["funsuite-bgc-np[ml,structure,web]"])

    def _post_deploy_text(self, env_name: str, package: str, version: str) -> str:
        """The env's post-deploy script, which alone installs ``package``: pinned and hash-checked, never from a pip section and never at run time."""
        code = self._script_code(ENVS_DIR / env_name)
        script = ENVS_DIR / env_name.replace(".yaml", ".post-deploy.sh")
        text = script.read_text(encoding="utf-8")
        self.assertIn("python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'", code)
        pinned = {entry.key: entry for entry in pip_pins.script_requirements(text)}
        self.assertIn(package, pinned, f"{script.name} does not pin {package}")
        self.assertEqual(pinned[package].version, version)
        self.assertTrue(pinned[package].hashes, f"{script.name}: {package} has no sha256")
        return text

    def test_raichu_is_installed_pinned_without_deps(self):
        """raichu 1.0.2 pins biopython==1.76, which cannot resolve with antiSMASH's 1.81: it is installed without dependency resolution, and `pip check` is not run."""
        text = self._post_deploy_text("raichu.yaml", "raichu", "1.0.2")
        self.assertNotIn("pip check", "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#")))

    def test_funbgcex_is_installed_pinned_with_everything_it_needs(self):
        """funbgcex 1.0.1 and TensorFlow 2.21.0 are in the hash-checked list with their requirements, the env file carries exactly the bounds upstream declares
        (PyPI requires_dist of 1.0.1), and `pip check` fails on any requirement left unsatisfied."""
        text = self._post_deploy_text("funbgcex.yaml", "funbgcex", "1.0.1")
        self.assertIn("pip check", text)
        self.assertIn("tensorflow", {entry.key for entry in pip_pins.script_requirements(text)})
        env = yaml.safe_load((ENVS_DIR / "funbgcex.yaml").read_text(encoding="utf-8"))
        conda_specs = [d for d in env["dependencies"] if isinstance(d, str)]
        for upstream_bound in ("biopython>=1.85,<2", "pandas>=2.2.3,<3", "natsort>=8.4,<9"):
            self.assertIn(upstream_bound, conda_specs)
        pyproject = _load_pyproject()
        if pyproject:
            base = {_requirement_name(s): s for s in pyproject["project"]["dependencies"]}
            self.assertNotIn("<", base["biopython"], "an upper biopython bound would exclude funbgcex's >=1.85")

    def test_root_environment_is_the_only_root_spec_and_carries_no_third_party_tool(self):
        self.assertTrue(ROOT_ENV_FILE.is_file())
        self.assertFalse((ENVS_DIR / "mamba_env.yaml").exists(), "mamba_env.yaml was replaced by environment.yml (T05)")
        self.assertFalse((REPO_ROOT / "envs").exists(), "root envs/ was a stale copy of workflow/envs/ (T05)")
        self.assertFalse((REPO_ROOT / "rules").exists(), "root rules/ was a stale copy of workflow/rules/ (T05)")
        env = yaml.safe_load(ROOT_ENV_FILE.read_text(encoding="utf-8"))
        self.assertEqual(env["name"], ROOT_ENV_NAME)
        deps = env["dependencies"]
        conda_specs = [d for d in deps if isinstance(d, str)]
        # rdkit is a conda-forge package of the root env itself (decision 11, T85): ClassyFire
        # runs in-process in Chemical Classification there and keys each SMILES by its RDKit InChIKey.
        for required in ("python>=3.11", "biopython=1.81", "pyhmmer>=0.12", "matplotlib-base>=3.7", "rdkit>=2024.3"):
            self.assertIn(required, conda_specs)
        pip_lines = [str(line) for d in deps if isinstance(d, dict) for line in d.get("pip", [])]
        editable = [line for line in pip_lines if line.startswith("-e ")]
        self.assertEqual(len(editable), 1, f"expected one '-e .[...]' line, got {editable}")
        match = PIP_ROOT_EDITABLE_RE.match(editable[0])
        self.assertIsNotNone(match, f"{editable[0]!r} must be '-e .' or '-e .[extra,...]'")
        self.assertEqual(set(match.group(1).split(",")), ROOT_ENV_EXTRAS)
        names = {_requirement_name(s) for s in conda_specs}
        names |= {_requirement_name(line) for line in pip_lines if not line.startswith("-e ")}
        self.assertFalse(ROOT_ENV_EXCLUDED & names, f"environment.yml must not carry {ROOT_ENV_EXCLUDED & names}")

    def test_rules_use_envs_with_the_extras_their_step_needs(self):
        needs = {
            "corefinder_annotation": {"corefinder"},
            "fbgm_mining": {"ml", "web"},
            "chemical_structure": {"structure"},
            "chemical_classification": {"ml"},
            "bioactivity_properties": {"structure"},
        }
        rules: dict[str, str] = {}
        for smk in sorted(RULES_DIR.glob("*.smk")):
            rules.update(_parse_rule_blocks(smk))
        for rule, required in needs.items():
            conda = CONDA_RE.search(rules[rule])
            self.assertIsNotNone(conda, f"rule {rule} has no conda: directive")
            spec = conda.group(1)
            env_name = spec if spec == ROOT_ENV_NAME else Path(spec).name
            available = ROOT_ENV_EXTRAS if spec == ROOT_ENV_NAME else EXPECTED_ENV_EXTRAS[env_name]
            self.assertTrue(required <= available, f"rule {rule} uses {env_name}, which lacks extras {required - available}")


class TestSnakemakeRuleWiring(unittest.TestCase):
    """Every rule's script, conda env and adapter must exist (T03)."""

    def setUp(self):
        self.rules = {}
        for smk in sorted(RULES_DIR.glob("*.smk")):
            for name, block in _parse_rule_blocks(smk).items():
                self.rules[name] = (smk, block)
        self.assertTrue(self.rules, "no rules parsed from workflow/rules/*.smk")

    def test_every_rule_has_existing_script_and_conda_env(self):
        for name, (smk, block) in self.rules.items():
            script = SCRIPT_RE.search(block)
            self.assertIsNotNone(script, f"{smk.name}: rule {name} has no script: directive")
            script_path = (RULES_DIR / script.group(1)).resolve()
            self.assertTrue(script_path.is_file(), f"rule {name}: missing script {script_path}")

            conda = CONDA_RE.search(block)
            self.assertIsNotNone(conda, f"{smk.name}: rule {name} has no conda: directive")
            spec = conda.group(1)
            if not spec.endswith((".yaml", ".yml")):
                # Rules that import the funsuite package run in the root environment and
                # reference it by name; environment.yml is the spec that creates it (T05).
                self.assertEqual(spec, ROOT_ENV_NAME, f"rule {name}: unknown named env {spec!r}")
                if yaml is not None:
                    env = yaml.safe_load(ROOT_ENV_FILE.read_text(encoding="utf-8"))
                    self.assertEqual(env["name"], ROOT_ENV_NAME)
                continue
            env_path = (RULES_DIR / spec).resolve()
            self.assertTrue(env_path.is_file(), f"rule {name}: missing env {env_path}")
            self.assertEqual(env_path.parent, (REPO_ROOT / "workflow" / "envs").resolve())
            if yaml is not None:
                env = yaml.safe_load(env_path.read_text(encoding="utf-8"))
                self.assertIn("dependencies", env, f"{env_path.name} lists no dependencies")

    def test_every_script_target_compiles_behind_the_snakemake_preamble(self):
        # T82: `script:` writes its preamble and then the source verbatim
        # (snakemake/script/__init__.py::PythonScript.write_script), so a script that only
        # compiles at the top of a file (`from __future__ import ...`) dies at job start.
        # `snakemake -n` never executes a script, so only this test catches it.
        scripts = {(RULES_DIR / SCRIPT_RE.search(block).group(1)).resolve() for _smk, block in self.rules.values()}
        self.assertTrue(scripts, "no script: targets parsed from workflow/rules/*.smk")
        for script in sorted(scripts):
            with self.subTest(script=script.name):
                source = "import sys\n" + script.read_text(encoding="utf-8")
                try:
                    compile(source, str(script), "exec")
                except SyntaxError as exc:
                    self.fail(f"{script.name} does not compile behind the Snakemake preamble: {exc}")

    def test_package_level_rules_use_the_root_environment_by_name(self):
        _smk, block = self.rules["bgc_consolidation"]
        self.assertEqual(CONDA_RE.search(block).group(1), ROOT_ENV_NAME, "bgc_consolidation")
        _smk, block = self.rules["chemical_structure"]
        self.assertEqual(Path(CONDA_RE.search(block).group(1)).name, "raichu.yaml")
        # T40: Bioactivity & Properties needs the upstream admet_predict command, which lives only in admet_ai.yaml.
        _smk, block = self.rules["bioactivity_properties"]
        self.assertEqual(Path(CONDA_RE.search(block).group(1)).name, "admet_ai.yaml")

    def test_the_chemical_structure_rule_declares_the_routes_table_beside_the_report(self):
        """T235: `funsuite chemical-structure` writes `structure_routes.tsv` beside `chemical_structure.json` (no option names it), so the
        rule declares it there, under the name the package uses, and the rule script refuses a rule that says otherwise."""
        import run_structure_prediction

        from funsuite_bgc_np.structure_routing import ROUTES_TSV_NAME

        _smk, block = self.rules["chemical_structure"]
        declared = dict(re.findall(r'^\s+(\w+)=L\(\s*"(results/\{sample\}/chemical_structure/[^"]+)"\s*\)', block, re.MULTILINE))
        self.assertEqual(
            declared,
            {
                "predictions_json": "results/{sample}/chemical_structure/chemical_structure.json",
                "predictions_tsv": "results/{sample}/chemical_structure/stachelhaus_nn_predictions.tsv",
                "routes_tsv": f"results/{{sample}}/chemical_structure/{ROUTES_TSV_NAME}",
            },
        )
        self.assertEqual(run_structure_prediction.ROUTES_TSV_NAME, ROUTES_TSV_NAME)  # the adapters do not import the package

        def smk(routes_tsv: str) -> types.SimpleNamespace:
            return types.SimpleNamespace(
                input={"consolidated_json": "c.json"},
                output={
                    "predictions_json": "results/s/chemical_structure/chemical_structure.json",
                    "predictions_tsv": "results/s/chemical_structure/t.tsv",
                    "routes_tsv": routes_tsv,
                },
                log=[], params={}, threads=1, config={},
            )

        with mock.patch.object(run_structure_prediction.StrategyFactory, "get_structure_strategy") as get_strategy:
            run_structure_prediction.main_snakemake(smk(f"results/s/chemical_structure/{ROUTES_TSV_NAME}"))
            self.assertTrue(get_strategy.return_value.predict.called)
            get_strategy.reset_mock()
            with self.assertRaises(ValueError) as refused:
                run_structure_prediction.main_snakemake(smk("results/s/elsewhere/structure_routes.tsv"))
            self.assertIn("declare it there", str(refused.exception))
            self.assertFalse(get_strategy.return_value.predict.called)  # refused before the run, not after it

    def test_the_chemical_structure_strategies_pass_no_routing_option_and_do_not_speak_of_tiers(self):
        """T235 (answer 8): the routing's two constants have no option, so the strategies forward nothing for them; the
        docstrings say the route, not the Tier A of the retired gate."""
        source = (REPO_ROOT / "workflow" / "scripts" / "strategies" / "structure_strategies.py").read_text(encoding="utf-8")
        self.assertNotIn("Tier A", source)
        for name in ("min_at_modules", "assembly_cap", "min-at-modules", "assembly-cap"):
            self.assertNotIn(name, source)
        self.assertNotIn("Tier A", (REPO_ROOT / "workflow" / "scripts" / "run_structure_prediction.py").read_text(encoding="utf-8"))

    def test_rules_named_in_task_are_present(self):
        for name in (
            "mibig_blast",
            "bgc_consolidation",
            "chemical_structure",
            "bioactivity_properties",
        ):
            self.assertIn(name, self.rules)

    def test_rule_adapters_are_registered(self):
        registered = set(ToolAdapterFactory.list_adapters())
        for name, (_smk, block) in self.rules.items():
            for tool in TOOL_NAME_RE.findall(block):
                self.assertIn(tool, registered, f"rule {name}: adapter '{tool}' not registered")
            script = SCRIPT_RE.search(block)
            script_text = (RULES_DIR / script.group(1)).resolve().read_text(encoding="utf-8")
            for tool in GET_ADAPTER_RE.findall(script_text):
                self.assertIn(tool, registered, f"rule {name}: adapter '{tool}' not registered")

    def test_bgc_mining_annotation_rules_do_not_depend_on_themselves(self):
        for name in ("corefinder_annotation", "mibig_blast", "bigscape_clustering"):
            _smk, block = self.rules[name]
            self.assertIn("get_primary_mining_dirs", block, name)
            self.assertNotIn("get_sample_mining_dirs", block, name)
        _smk, block = self.rules["bgc_consolidation"]
        self.assertIn("get_sample_mining_dirs", block)

    def test_consolidation_inputs_include_annotation_and_clustering_outputs(self):
        wc = types.SimpleNamespace(sample="s1")
        ns = _load_bgc_mining_input_functions(
            {"tools": {"bgc_mining": ["antismash", "starfish", "corefinder", "mibig_blast", "bigscape", "consolidate"]}}
        )
        self.assertEqual(ns["get_primary_mining_dirs"](wc), ["results/s1/antismash", "results/s1/starfish"])
        self.assertEqual(
            ns["get_sample_mining_dirs"](wc),
            [
                "results/s1/antismash",
                "results/s1/starfish",
                "results/s1/corefinder",
                "results/s1/mibig_blast",
                "results/s1/bigscape",
            ],
        )
        ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": ["consolidate"]}})
        self.assertEqual(ns["get_primary_mining_dirs"](wc), ["results/s1/antismash"])
        self.assertEqual(ns["get_sample_mining_dirs"](wc), ["results/s1/antismash"])

    def test_root_snakefile_keeps_a_default_target(self):
        text = (REPO_ROOT / "Snakefile").read_text(encoding="utf-8")
        self.assertIn('include: "workflow/Snakefile"', text)
        self.assertIn("default_target: True", text)


class TestBigscapeRuleInputScope(unittest.TestCase):
    """The ``bigscape_clustering`` rule's input is the mining tools' outputs, not whatever lies
    under ``results/<sample>/`` (T108)."""

    def setUp(self):
        from funsuite_bgc_np.base import NON_MINING_RESULT_DIRS

        self.non_mining = NON_MINING_RESULT_DIRS
        self.ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": []}})
        self.rules_text = (RULES_DIR / "bgc_mining.smk").read_text(encoding="utf-8")

    def test_every_bgc_mining_output_that_is_not_a_mining_tool_is_outside_the_scope(self):
        """The directories the annotation and consolidation rules write are the ones BiG-SCAPE skips."""
        outputs = set(re.findall(r'"results/\{sample\}/([^"/]+)(?:/[^"]*)?"', self.rules_text))
        mining = set(self.ns["BGC_MINING_MINING_TOOLS"])
        self.assertLessEqual(mining, outputs)
        # no BGC Mining rule writes InterProScan's or SMIPS's run since decision 41 (T316): BGC Annotate does, under
        # bgc_annotate/, which is outside the scope (as the standalone commands' interproscan/ and smips/ are)
        self.assertEqual(outputs - mining, {"corefinder", "mibig_blast", "bigscape", "consolidated"})
        self.assertLessEqual({"interproscan", "smips", "bgc_annotate"}, self.non_mining)
        self.assertLessEqual(outputs - mining, self.non_mining)
        self.assertFalse(mining & self.non_mining)

    def test_the_rule_declares_only_mining_outputs_whatever_else_is_active(self):
        wc = types.SimpleNamespace(sample="s1")
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bigscape_clustering"]
        self.assertIn("get_primary_mining_dirs", block)
        self.assertNotIn("get_sample_mining_dirs", block)
        everything = ["antismash", "fbgm", "funbgcex", "icsbgc", "cassis", "starfish"]
        ns = _load_bgc_mining_input_functions(
            {
                "tools": {"bgc_mining": [*everything, "corefinder", "mibig_blast", "bigscape", "consolidate"]},
                "cassis": {"anchors": ["AFUA_6G09610"]},
            }
        )
        declared = ns["get_primary_mining_dirs"](wc)
        self.assertEqual(declared, [f"results/s1/{tool}" for tool in everything])
        self.assertFalse({Path(d).name for d in declared} & self.non_mining)

    def test_the_rule_script_hands_the_sample_directory_to_the_cli_which_selects_the_files(self):
        script = (SCRIPTS_DIR / "run_bigscape.py").read_text(encoding="utf-8")
        self.assertIn('Path("results") / sample', script)
        cli_text = (REPO_ROOT / "src" / "funsuite_bgc_np" / "cli.py").read_text(encoding="utf-8")
        command = cli_text[cli_text.index('elif args.command == "bigscape":') :]
        command = command[: command.index('elif args.command == "bootstrap-bigscape":')]
        self.assertIn("stage_sample_inputs(in_p, out_dir", command)
        self.assertLess(command.index("stage_sample_inputs("), command.index("run_bigscape("))
        self.assertIn("input_dir=staged", command)
        self.assertIn("only=only", command)  # T133: the declared directories reach the selection

    @staticmethod
    def _smk(inputs, sample="s1"):
        return types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample=sample),
            input=list(inputs),
            output=[f"results/{sample}/bigscape"],
            log=[f"logs/{sample}/bigscape.log"],
            params={"cutoff": None, "classify": None},
            threads=3,
            config={},
        )

    @staticmethod
    def _rule_command(smk):
        """The command `run_bigscape.main_snakemake` gives `funsuite`, with the process replaced."""
        import run_bigscape

        captured = {}
        adapter = ToolAdapterFactory.get_adapter("bigscape")
        with (
            mock.patch.object(run_bigscape.ToolAdapterFactory, "get_adapter", return_value=adapter),
            mock.patch.object(
                adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
            ),
        ):
            run_bigscape.main_snakemake(smk)
        return captured["cmd"]

    def test_the_rule_reads_the_directories_it_declares_and_not_the_whole_sample(self):
        """T133: `funsuite bigscape results/<sample> --only <declared directories>`; a mining tool
        that is not in `tools.bgc_mining` (its directory left by an earlier run) is not named."""
        from funsuite_bgc_np.cli import build_parser

        # the declared inputs of a sample whose tools.bgc_mining lists antismash and funbgcex only
        ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": ["antismash", "funbgcex", "bigscape", "consolidate"]}})
        inputs = ns["get_primary_mining_dirs"](types.SimpleNamespace(sample="s1"))
        self.assertEqual(inputs, ["results/s1/antismash", "results/s1/funbgcex"])

        cmd = self._rule_command(self._smk(inputs))

        self.assertEqual(cmd[:3], ["funsuite", "bigscape", "results/s1"])
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex")
        self.assertNotIn("fbgm", " ".join(cmd))
        args = build_parser().parse_args(cmd[1:])
        self.assertEqual((args.input_path, args.only, args.output_dir), ("results/s1", "antismash,funbgcex", "results/s1/bigscape"))

    def test_declared_directories_are_named_relative_to_the_sample_and_must_lie_below_it(self):
        """One helper for both rule scripts (T146 moved it from ``run_bigscape.py`` to ``adapters/base.py``)."""
        import run_bigscape
        import run_consolidation
        from adapters.base import declared_subdirectories

        self.assertIs(run_bigscape.declared_subdirectories, declared_subdirectories)
        self.assertIs(run_consolidation.declared_subdirectories, declared_subdirectories)
        self.assertEqual(
            declared_subdirectories(Path("results/s1"), ["results/s1/antismash", "results/s1/icsbgc"]),
            ["antismash", "icsbgc"],
        )
        with self.assertRaises(ValueError) as ctx:
            declared_subdirectories(Path("results/s1"), ["results/s1/antismash", "results/s2/antismash"])
        self.assertIn("results/s2/antismash", str(ctx.exception))

    def test_the_standalone_script_takes_only_and_the_adapter_leaves_it_out_when_it_is_not_given(self):
        adapter = ToolAdapterFactory.get_adapter("bigscape")
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            adapter.run(Path("results/s1"), Path("out"), config={"cutoff": None, "classify": None, "only": None})
            self.assertNotIn("--only", captured["cmd"])
            adapter.run(Path("results/s1"), Path("out"), config={"only": []})
            self.assertNotIn("--only", captured["cmd"])
            adapter.run(Path("results/s1"), Path("out"), config={"only": ["antismash", "fbgm"]})
        self.assertEqual(captured["cmd"][captured["cmd"].index("--only") + 1], "antismash,fbgm")


class _ProbeAdapter(ToolAdapter):
    name = "probe"

    def run(self, input_path, output_dir, config=None, threads=1, log_file=None):
        return output_dir


class TestAdapterSubprocessEnvironment(unittest.TestCase):
    """_execute_command runs binaries from the activated env only (T03)."""

    OUTER_BIN = "/nonexistent/outer-env/bin"

    def test_build_subprocess_env_rebuilds_path_from_prefix(self):
        with mock.patch.dict(
            os.environ,
            {"PATH": self.OUTER_BIN + os.pathsep + "/usr/bin", "PYTHONPATH": "/leaky", "CONDA_PREFIX": "/opt/envs/toolenv"},
        ):
            env = build_subprocess_env({"EXTRA_FLAG": "1"})
        self.assertTrue(env["PATH"].startswith("/opt/envs/toolenv/bin" + os.pathsep))
        self.assertNotIn(self.OUTER_BIN, env["PATH"])
        self.assertNotIn("PYTHONPATH", env)
        self.assertEqual(env["CONDA_PREFIX"], "/opt/envs/toolenv")
        self.assertEqual(env["EXTRA_FLAG"], "1")

    def test_missing_binary_names_binary_and_environment(self):
        with mock.patch.dict(os.environ, {"CONDA_PREFIX": "/opt/envs/toolenv", "CONDA_DEFAULT_ENV": "toolenv"}):
            with self.assertRaises(RuntimeError) as ctx:
                _ProbeAdapter()._execute_command(["funsuite-missing-binary-xyz", "--help"])
        message = str(ctx.exception)
        self.assertIn("funsuite-missing-binary-xyz", message)
        self.assertIn("not present in environment 'toolenv'", message)
        self.assertIn("/opt/envs/toolenv", message)

    def test_binary_runs_with_prefix_path_and_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "probe.log"
            with mock.patch.dict(os.environ, {"PATH": self.OUTER_BIN + os.pathsep + os.environ.get("PATH", "")}):
                _ProbeAdapter()._execute_command(
                    [sys.executable, "-c", "import os; print(os.environ['PATH'])"], log_file=log_file
                )
                expected_first = str(active_env_prefix() / "bin")
            logged = log_file.read_text(encoding="utf-8")
        self.assertIn("[probe] Starting:", logged)
        path_line = logged.strip().splitlines()[-1]
        self.assertEqual(path_line.split(os.pathsep)[0], expected_first)
        self.assertNotIn(self.OUTER_BIN, path_line)

    def test_nonzero_exit_raises_with_return_code(self):
        with self.assertRaises(RuntimeError) as ctx:
            _ProbeAdapter()._execute_command([sys.executable, "-c", "raise SystemExit(3)"])
        self.assertIn("return code 3", str(ctx.exception))


class TestConsolidationStrategyWiring(unittest.TestCase):
    """T96: the bgc_consolidation rule runs the configured BGC Mining strategy through StrategyFactory,
    which shells out to `funsuite consolidate`. Every flag it emits must be one that command's real
    parser accepts (the check that pinned `consolidate_sample`'s keyword names, T03, now that the
    workflow reaches the package only through the command), and the package's own paths (`funsuite
    consolidate`, `funsuite bgc-mining`, the web runner) never import the strategy."""

    #: One value per option the rule forwards, each unlike its default (checked below).
    FULL_CONFIG = {
        "min_overlap_bp": 5,
        "min_overlap_fraction": 0.25,
        "captain_max_distance_bp": 5000,
        "bigscape_cutoff": 0.7,
        "bigscape_classify": "class",
        "mibig_evalue": 1e-10,
        "mibig_db_dir": "/db/antismash",
        "skip_bigscape": True,
        "skip_mibig_blast": True,
        "skip_corefinder": True,
        "every_gene": True,
        "timeout_min": 90,
        "only": ["antismash", "funbgcex"],
        "asked_tools": ["antismash", "fbgm"],
    }
    METADATA = {
        "organism": "Aspergillus fumigatus",
        "strain": "Af293",
        "taxonomy": "Eukaryota; Fungi; Dikarya",
        "tax_id": "taxon:746128",
    }
    FULL_FLAGS = {
        "--output-dir", "--cpus", "--assembly", "--gff", "--min-overlap-bp", "--min-overlap-fraction",
        "--captain-max-distance-bp", "--bigscape-cutoff", "--bigscape-classify", "--mibig-evalue", "--mibig-dir", "--skip-bigscape",
        "--skip-mibig-blast", "--skip-corefinder", "--every-gene", "--organism", "--strain", "--taxonomy", "--tax-id",
        "--timeout-min", "--only", "--asked-tools",
    }

    @staticmethod
    def _sample(tmp):
        """`<tmp>/results/s1/consolidated/` holding the JSON a finished consolidation leaves."""
        out = Path(tmp) / "results" / "s1" / "consolidated"
        out.mkdir(parents=True)
        (out / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
        return out

    def _mine(self, tmp, config=None, returncode=0, **kwargs):
        """ConsensusMiningStrategy.mine with the command replaced: (command, run kwargs, result)."""
        out = self._sample(tmp)
        captured = {}
        with mock.patch(
            "strategies.base.run_logged_command",
            side_effect=lambda cmd, **kw: captured.update(cmd=cmd, **kw) or returncode,
        ):
            result = StrategyFactory.get_mining_strategy("consensus").mine(
                sample_dir=out.parent, output_dir=out, config=config, **kwargs
            )
        return captured["cmd"], captured, result

    @staticmethod
    def _flags(cmd):
        return [token.split("=")[0] for token in cmd[1:] if token.startswith("--")]

    def test_full_config_forwards_every_option_once_and_the_real_parser_accepts_it(self):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        for key, (section, name) in {  # a value equal to its default would prove nothing
            "min_overlap_bp": ("consolidation", "min_overlap_bp"),
            "min_overlap_fraction": ("consolidation", "min_overlap_fraction"),
            "captain_max_distance_bp": ("consolidation", "captain_max_distance_bp"),
            "bigscape_cutoff": ("bigscape", "cutoff"),
            "bigscape_classify": ("bigscape", "classify"),
            "mibig_evalue": ("mibig_blast", "evalue"),
        }.items():
            self.assertNotEqual(self.FULL_CONFIG[key], TOOL_DEFAULTS[section][name], key)
        with tempfile.TemporaryDirectory() as tmp:
            cmd, captured, result = self._mine(
                tmp,
                self.FULL_CONFIG,
                assembly=Path("data/genomes/s1/s1.gbk"),
                gff=Path("data/genomes/s1/s1.gff3"),
                sample_metadata=self.METADATA,
                threads=6,
            )
            sample_dir = str(Path(tmp) / "results" / "s1")
        self.assertEqual(cmd[:3], ["funsuite", "consolidate", sample_dir])
        flags = self._flags(cmd)
        self.assertEqual(len(flags), len(set(flags)), "an option is passed twice")
        self.assertEqual(set(flags), self.FULL_FLAGS)
        options = TestMasprWrapperWiring._cli_options("consolidate")
        for flag in flags:
            self.assertIn(flag, options, f"`funsuite consolidate` has no option {flag}")
        self.assertNotIn("--run-corefinder", cmd)  # CoreFinder runs in its own rule, never here

        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        args = parser.parse_args(cmd[1:])
        self.assertEqual(args.command, "consolidate")
        self.assertEqual(args.sample_dir, sample_dir)
        self.assertEqual(args.output_dir, str(Path(sample_dir) / "consolidated"))
        self.assertEqual((args.assembly, args.gff), ("data/genomes/s1/s1.gbk", "data/genomes/s1/s1.gff3"))
        self.assertEqual(args.cpus, 6)
        self.assertEqual((args.min_overlap_bp, args.min_overlap_fraction), (5, 0.25))
        self.assertEqual(args.captain_max_distance_bp, 5000)  # T192
        self.assertEqual((args.bigscape_cutoff, args.bigscape_classify), (0.7, "class"))
        self.assertEqual((args.mibig_evalue, args.mibig_dir), (1e-10, "/db/antismash"))
        self.assertTrue(args.skip_bigscape and args.skip_mibig_blast and args.skip_corefinder)
        self.assertTrue(args.every_gene)  # the switch that records every gene of a genome
        self.assertFalse(args.run_corefinder)
        for key, value in self.METADATA.items():
            self.assertEqual(getattr(args, key), value)
        self.assertEqual(args.timeout_min, 90)
        self.assertEqual(args.only, "antismash,funbgcex")  # T146: one comma-separated value
        self.assertEqual((captured["timeout_min"], captured["timeout_key"]), (90, "consolidation"))

    def test_empty_config_passes_only_the_mandatory_arguments(self):
        """No invented default: what the config leaves unset is the command's own default (T62)."""
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN

        unset = {key: None for key in self.FULL_CONFIG} | {
            "skip_bigscape": False,
            "skip_mibig_blast": False,
            "skip_corefinder": False,
        }
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        for label, config in (("none", None), ("empty", {}), ("unset", unset)):
            with self.subTest(config=label), tempfile.TemporaryDirectory() as tmp:
                cmd, captured, _result = self._mine(tmp, config, sample_metadata={})
                out = Path(tmp) / "results" / "s1" / "consolidated"
                # no thread count is passed either: `funsuite consolidate --cpus` defaults to every
                # available CPU (T100), so the strategy keeps no number of its own
                self.assertEqual(cmd, ["funsuite", "consolidate", str(out.parent), "--output-dir", str(out)])
                self.assertIsNone(captured["timeout_min"])
                args = parser.parse_args(cmd[1:])
                self.assertEqual(args.min_overlap_bp, TOOL_DEFAULTS["consolidation"]["min_overlap_bp"])
                self.assertEqual(
                    args.captain_max_distance_bp, TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"]
                )
                self.assertEqual(args.bigscape_cutoff, TOOL_DEFAULTS["bigscape"]["cutoff"])
                self.assertEqual(args.mibig_evalue, TOOL_DEFAULTS["mibig_blast"]["evalue"])
                self.assertEqual(args.timeout_min, TOOL_TIMEOUTS_MIN["consolidation"])
                from funsuite_bgc_np.defaults import available_cpus

                self.assertEqual(args.cpus, available_cpus())
                self.assertIsNone(args.assembly)
                self.assertIsNone(args.organism)

    def test_only_is_forwarded_as_one_option_and_left_out_when_unset_or_empty(self):
        """T146: a list of directory names becomes ``--only a,b``; None or [] adds nothing, so the
        command reads every tool directory present (its default, as when run by hand)."""
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        with tempfile.TemporaryDirectory() as tmp:
            cmd, _captured, _result = self._mine(tmp, {"only": ["antismash", "funbgcex", "icsbgc"]})
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex,icsbgc")
        self.assertEqual(self._flags(cmd).count("--only"), 1)
        self.assertEqual(parser.parse_args(cmd[1:]).only, "antismash,funbgcex,icsbgc")
        for absent in (None, []):
            with tempfile.TemporaryDirectory() as tmp:
                bare, _captured, _result = self._mine(tmp, {"only": absent})
            self.assertNotIn("--only", bare)

    def test_threads_become_cpus_and_the_limit_stops_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd, captured, _result = self._mine(tmp, {"timeout_min": 30}, threads=9)
        self.assertEqual(cmd[cmd.index("--cpus") + 1], "9")
        self.assertEqual(cmd[-2:], ["--timeout-min", "30"])
        self.assertEqual((captured["timeout_min"], captured["timeout_key"]), (30, "consolidation"))

    def test_the_log_file_reaches_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            _cmd, captured, _result = self._mine(tmp, None, log_file=Path(tmp) / "consolidation.log")
        self.assertEqual(captured["log_file"], Path(tmp) / "consolidation.log")

    def test_returns_the_consolidated_json_and_fails_when_it_was_not_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            _cmd, _captured, result = self._mine(tmp)
            out = Path(tmp) / "results" / "s1" / "consolidated"
            self.assertEqual(result, out / "fungi_bgc_consolidated.json")
            result.unlink()
            with mock.patch("strategies.base.run_logged_command", return_value=0), self.assertRaises(
                FileNotFoundError
            ) as ctx:
                StrategyFactory.get_mining_strategy("consensus").mine(sample_dir=out.parent, output_dir=out)
        self.assertIn("'consolidated' (layout 2: 'c_step1_bgc_mining') directory", str(ctx.exception))

    def test_a_failing_command_raises(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(subprocess.CalledProcessError):
            self._mine(tmp, returncode=3)

    def test_metadata_flags_keep_a_dash_value_and_drop_blank_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd, _captured, _result = self._mine(
                tmp, sample_metadata={"organism": "", "strain": "-K1", "taxonomy": None, "tax_id": " 5 "}
            )
        self.assertEqual([t for t in cmd if t.startswith(("--strain", "--organism", "--tax"))], ["--strain=-K1", "--tax-id=5"])
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        args = parser.parse_args(cmd[1:])
        self.assertEqual((args.strain, args.tax_id, args.organism), ("-K1", "5", None))

    def test_an_unknown_metadata_key_is_an_error_not_dropped(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError) as ctx:
            self._mine(tmp, sample_metadata={"organism": "A. niger", "habitat": "soil"})
        self.assertIn("habitat", str(ctx.exception))

    def test_package_paths_never_import_the_strategy(self):
        """`funsuite consolidate`, `funsuite bgc-mining` and the web runner keep calling
        `consolidate_sample` in-process (T96); only the workflow reaches them through a strategy."""
        for path in sorted((REPO_ROOT / "src").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for name in ("StrategyFactory", "MiningStrategy", "mining_strategies", "run_consolidation"):
                self.assertNotIn(name, text, f"{path.relative_to(REPO_ROOT)} mentions {name}")
        cli = (REPO_ROOT / "src" / "funsuite_bgc_np" / "cli.py").read_text(encoding="utf-8")
        self.assertIn("report = consolidate_sample(", cli)
        mining = (REPO_ROOT / "src" / "funsuite_bgc_np" / "mining.py").read_text(encoding="utf-8")
        self.assertIn("consolidate_sample(", mining)

    def test_workflow_scripts_do_not_import_the_package(self):
        """Workflow scripts reach `funsuite_bgc_np` only through a `funsuite` command: since T96
        `run_consolidation.py`, the last one that imported it, goes through a strategy too."""
        import ast

        for path in sorted(SCRIPTS_DIR.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            imported = {
                (node.module or "") if isinstance(node, ast.ImportFrom) else alias.name
                for node in ast.walk(tree)
                if isinstance(node, (ast.Import, ast.ImportFrom))
                for alias in node.names
            }
            with self.subTest(script=str(path.relative_to(SCRIPTS_DIR))):
                self.assertFalse({name for name in imported if name.startswith("funsuite_bgc_np")}, imported)
        script = ast.parse((SCRIPTS_DIR / "run_consolidation.py").read_text(encoding="utf-8"))
        self.assertIn("factory", {node.module for node in ast.walk(script) if isinstance(node, ast.ImportFrom)})


class TestConsolidationRuleScript(unittest.TestCase):
    """T96: `run_consolidation.py` turns the rule's params (or the standalone flags) into one
    `StrategyFactory` call, with the same options the rule passed to `consolidate_sample` before."""

    #: Every param the rule declares; unset thresholds arrive as None.
    UNSET = {
        "strategy": "consensus",
        "min_overlap_bp": None,
        "min_overlap_fraction": None,
        "captain_max_distance_bp": None,
        "skip_bigscape": False,
        "skip_mibig_blast": False,
        "skip_corefinder": False,
        "every_gene": False,
        "bigscape_cutoff": None,
        "bigscape_classify": None,
        "mibig_evalue": None,
        "mibig_db_dir": "",
        "sample_metadata": {},
    }

    @staticmethod
    def _smk(params, threads=5, config=None):
        try:
            from snakemake.iocontainers import Params
        except ImportError:  # Snakemake 8
            from snakemake.io import Params
        return types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample="s1"),
            input=["results/s1/antismash", "results/s1/mibig_blast"],
            output=["results/s1/consolidated/fungi_bgc_consolidated.json"],
            log=["logs/s1/consolidation.log"],
            params=Params(fromdict=params),
            threads=threads,
            config={} if config is None else config,
        )

    @classmethod
    def _run_rule(cls, params, **kwargs):
        """main_snakemake with the real strategy in a scratch working directory and the command
        replaced: (command, run kwargs)."""
        return cls._run_rule_with(cls._smk(params, **kwargs))

    @classmethod
    def _run_rule_with(cls, smk):
        """The same for a job object the test built (its ``input`` set to the directories declared)."""
        import run_consolidation

        captured = {}
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "results" / "s1" / "consolidated"
            out.mkdir(parents=True)
            (out / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
            os.chdir(tmp)
            try:
                with mock.patch(
                    "strategies.base.run_logged_command",
                    side_effect=lambda cmd, **kw: captured.update(cmd=cmd, **kw) or 0,
                ):
                    run_consolidation.main_snakemake(smk)
            finally:
                os.chdir(cwd)
        return captured["cmd"], captured

    def test_the_rule_resolves_the_strategy_through_the_factory(self):
        import run_consolidation

        strategy = mock.Mock()
        strategy.name = "consensus"
        strategy.mine.return_value = Path("results/s1/consolidated/fungi_bgc_consolidated.json")
        with mock.patch.object(
            run_consolidation.StrategyFactory, "get_mining_strategy", return_value=strategy
        ) as get_strategy:
            run_consolidation.main_snakemake(
                self._smk(
                    {**self.UNSET, "strategy": "consensus", "sample_metadata": {"strain": "Af293"}},
                    config={"timeouts": {"consolidation": 99}},
                )
            )
        get_strategy.assert_called_once_with("consensus")
        kwargs = strategy.mine.call_args.kwargs
        self.assertEqual(kwargs["sample_dir"], Path("results/s1"))
        self.assertEqual(kwargs["output_dir"], Path("results/s1/consolidated"))
        self.assertEqual(kwargs["log_file"], Path("logs/s1/consolidation.log"))
        self.assertEqual(kwargs["threads"], 5)
        self.assertEqual(kwargs["sample_metadata"], {"strain": "Af293"})
        self.assertIsNone(kwargs["assembly"])
        self.assertIsNone(kwargs["gff"])
        self.assertEqual(kwargs["config"]["timeout_min"], 99.0)
        # the signature is the base class's: a strategy that drifts from it breaks the rule
        inspect.signature(MiningStrategy.mine).bind(strategy, **kwargs)

    def test_an_unknown_strategy_names_the_config_key_and_the_choices(self):
        import run_consolidation

        with self.assertRaises(ValueError) as ctx:
            run_consolidation.run_consolidation_job(Path("results/s1"), strategy="single_tool")
        message = str(ctx.exception)
        self.assertIn("consolidation.strategy", message)
        self.assertIn("single_tool", message)
        self.assertIn("consensus", message)

    def test_every_rule_param_reaches_funsuite_consolidate(self):
        params = {
            **self.UNSET,
            "min_overlap_bp": 5,
            "min_overlap_fraction": 0.25,
            "captain_max_distance_bp": 5000,
            "skip_bigscape": True,
            "skip_mibig_blast": True,
            "skip_corefinder": True,
            "every_gene": True,
            "bigscape_cutoff": 0.7,
            "bigscape_classify": "class",
            "mibig_evalue": 1e-10,
            "mibig_db_dir": "/db/antismash",
            "sample_metadata": TestConsolidationStrategyWiring.METADATA,
            "asked_tools": ["antismash", "fbgm"],
        }
        cmd, captured = self._run_rule(params, threads=3, config={"timeouts": {"consolidation": 45}})
        flags = TestConsolidationStrategyWiring._flags(cmd)
        self.assertEqual(len(flags), len(set(flags)))
        # the rule has no assembly or annotation input: every other option is forwarded, `--only`
        # (T146) from the rule's declared input directories
        # and the directory of the rule's log as `--log-dir` (T129)
        self.assertEqual(set(flags), TestConsolidationStrategyWiring.FULL_FLAGS - {"--assembly", "--gff"} | {"--log-dir"})
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        args = parser.parse_args(cmd[1:])
        self.assertEqual((args.sample_dir, args.output_dir), ("results/s1", "results/s1/consolidated"))
        self.assertEqual((args.min_overlap_bp, args.min_overlap_fraction), (5, 0.25))
        self.assertEqual(args.captain_max_distance_bp, 5000)
        self.assertEqual((args.bigscape_cutoff, args.bigscape_classify, args.mibig_evalue), (0.7, "class", 1e-10))
        self.assertEqual(args.mibig_dir, str(Path("/db/antismash").resolve()))
        self.assertEqual((args.cpus, args.timeout_min), (3, 45.0))
        self.assertEqual((args.organism, args.tax_id), ("Aspergillus fumigatus", "taxon:746128"))
        self.assertEqual(args.only, "antismash,mibig_blast")  # the two directories `_smk` declares
        self.assertEqual(captured["log_file"], Path("logs/s1/consolidation.log"))

    def test_params_the_config_leaves_unset_are_not_forwarded(self):
        """The rule reads `.get("<key>")` without a default; the command applies the table's."""
        cmd, captured = self._run_rule(self.UNSET, threads=4)
        # what the rule declares is the one option it always passes (T146)
        self.assertEqual(
            cmd,
            [
                "funsuite", "consolidate", "results/s1", "--output-dir", "results/s1/consolidated", "--cpus", "4",
                "--only", "antismash,mibig_blast", "--log-dir", "logs/s1",
            ],
        )
        self.assertIsNone(captured["timeout_min"])

    def test_the_rule_reads_the_directories_it_declares_and_not_the_whole_sample(self):
        """T146: `funsuite consolidate results/<sample> --only <declared directories>`. A mining tool that
        is not in `tools.bgc_mining` (its directory left by an earlier run, e.g. `icsbgc/`) is not named; the
        annotation tools' directories are (they are skipped by the command, T108)."""
        from funsuite_bgc_np.base import NON_MINING_RESULT_DIRS

        bgc_mining = ["antismash", "funbgcex", "corefinder", "mibig_blast", "bigscape", "consolidate"]
        ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": bgc_mining}})
        wc = types.SimpleNamespace(sample="s1")
        declared = ns["get_sample_mining_dirs"](wc)
        self.assertEqual(
            declared,
            [f"results/s1/{name}" for name in ("antismash", "funbgcex", "corefinder", "mibig_blast", "bigscape")],
        )
        # what the rule declares beyond the mining tools' outputs is what the command never reads as predictions
        beyond = {Path(d).name for d in declared} - {Path(d).name for d in ns["get_primary_mining_dirs"](wc)}
        self.assertEqual(beyond, {"corefinder", "mibig_blast", "bigscape"})
        self.assertLessEqual(beyond, NON_MINING_RESULT_DIRS)
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bgc_consolidation"]
        self.assertIn("get_sample_mining_dirs", block)

        smk = self._smk({**self.UNSET})
        smk.input = declared
        cmd, _captured = self._run_rule_with(smk)

        self.assertEqual(cmd[:3], ["funsuite", "consolidate", "results/s1"])
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex,corefinder,mibig_blast,bigscape")
        self.assertNotIn("icsbgc", " ".join(cmd))
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        self.assertEqual(parser.parse_args(cmd[1:]).only, "antismash,funbgcex,corefinder,mibig_blast,bigscape")

    def test_a_declared_directory_outside_the_sample_stops_the_rule_before_the_command(self):
        smk = self._smk({**self.UNSET})
        smk.input = ["results/s1/antismash", "results/s2/antismash"]
        with self.assertRaises(ValueError) as ctx:
            self._run_rule_with(smk)
        self.assertIn("results/s2/antismash", str(ctx.exception))

    def test_the_database_dir_is_resolved_and_empty_keeps_the_setup_default(self):
        cmd, _captured = self._run_rule({**self.UNSET, "mibig_db_dir": "/db/antismash"})
        self.assertEqual(cmd[cmd.index("--mibig-dir") + 1], str(Path("/db/antismash").resolve()))
        cmd, _captured = self._run_rule({**self.UNSET, "mibig_db_dir": ""})
        self.assertNotIn("--mibig-dir", cmd)

    def test_a_strategy_param_missing_from_the_job_means_consensus(self):
        params = {key: value for key, value in self.UNSET.items() if key != "strategy"}
        cmd, _captured = self._run_rule(params)
        self.assertEqual(cmd[:3], ["funsuite", "consolidate", "results/s1"])

    @staticmethod
    def _run_cli(sample, *flags):
        """main_cli on `sample` with the command replaced: (exit code, command, run kwargs)."""
        import run_consolidation

        captured = {}
        with mock.patch.object(sys, "argv", ["run_consolidation.py", str(sample), *flags]), mock.patch(
            "strategies.base.run_logged_command",
            side_effect=lambda cmd, **kw: captured.update(cmd=cmd, **kw) or 0,
        ):
            code = run_consolidation.main_cli()
        return code, captured.get("cmd"), captured

    def test_standalone_cli_goes_through_the_same_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "results" / "s1"
            out = sample / "consolidated"
            out.mkdir(parents=True)
            (out / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
            code, cmd, captured = self._run_cli(
                sample,
                "--strategy", "consensus", "--threads", "2", "--min-overlap-bp", "5",
                "--bigscape-cutoff", "0.7", "--mibig-dir", "/db/antismash",
                "--organism", "Aspergillus niger", "--timeout-min", "30", "--skip-bigscape",
                "--log", str(Path(tmp) / "run.log"),
            )
            bare_code, bare_cmd, _bare = self._run_cli(sample)
        self.assertEqual((code, bare_code), (0, 0))
        self.assertEqual(captured["log_file"], Path(tmp) / "run.log")
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        args = parser.parse_args(cmd[1:])
        self.assertEqual(args.cpus, 2)
        self.assertEqual((args.min_overlap_bp, args.bigscape_cutoff), (5, 0.7))
        self.assertEqual(args.mibig_dir, str(Path("/db/antismash").resolve()))
        self.assertEqual((args.organism, args.timeout_min), ("Aspergillus niger", 30.0))
        self.assertTrue(args.skip_bigscape)
        # without a flag nothing is forwarded, the thread count included: the command's own
        # defaults apply, and its --cpus default is every available CPU (T100); the standalone
        # script reads every directory of the sample unless --only names some (T146)
        self.assertEqual(TestConsolidationStrategyWiring._flags(bare_cmd), ["--output-dir"])
        self.assertEqual(args.only, None)

    def test_standalone_cli_takes_only_like_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "results" / "s1"
            out = sample / "consolidated"
            out.mkdir(parents=True)
            (out / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
            code, cmd, _captured = self._run_cli(sample, "--only", "antismash, funbgcex,")
        self.assertEqual(code, 0)
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex")
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        self.assertEqual(parser.parse_args(cmd[1:]).only, "antismash,funbgcex")

    def test_standalone_cli_refuses_an_unregistered_strategy_and_a_missing_directory(self):
        import run_consolidation

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(sys, "argv", ["run_consolidation.py", tmp, "--strategy", "single_tool"]):
                with self.assertRaises(SystemExit):
                    run_consolidation.main_cli()
            with mock.patch.object(sys, "argv", ["run_consolidation.py", str(Path(tmp) / "absent")]):
                self.assertEqual(run_consolidation.main_cli(), 1)

    def test_the_rule_declares_the_strategy_param(self):
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bgc_consolidation"]
        self.assertIn('strategy=config.get("consolidation", {}).get("strategy", "consensus"),', block)
        self.assertIn("run_consolidation.py", block)


class TestConsolidationConfigKeys(unittest.TestCase):
    """A `consolidation:` key the bgc_consolidation rule does not read stops the workflow (T90)."""

    RULE_KEY_RE = re.compile(r'config\.get\("consolidation", \{\}\)\.get\(\s*"(\w+)"')

    def _check(self, config: dict):
        """Run the parse-time checks of common.smk (the key check among them) on a config."""
        return _load_bgc_mining_input_functions(config)

    def test_known_keys_are_exactly_what_the_rule_reads(self):
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bgc_consolidation"]
        read = set(self.RULE_KEY_RE.findall(block))
        self.assertIn("min_overlap_fraction", read)  # the regex also reads a call snakefmt splits
        # `threads` is read through rule_cpus("consolidation") (T100): the optional override
        self.assertIn('threads: rule_cpus("consolidation")', block)
        read.add("threads")
        self.assertEqual(set(self._check({})["CONSOLIDATION_CONFIG_KEYS"]), read)

    def test_shipped_configs_pass(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        for config_path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            self._check(yaml.safe_load(config_path.read_text(encoding="utf-8")))
        self._check({})
        self._check({"consolidation": None})

    def test_the_captain_distance_threshold_is_a_whole_number_of_bp_checked_at_parse_time(self):
        """T192: `consolidation.captain_max_distance_bp` is 0 or more whole bp; anything else, a
        string such as YAML's `1e3` included, stops the workflow naming the key."""
        for good in (0, 1, 1000, 10**9):
            namespace = self._check({"consolidation": {"captain_max_distance_bp": good}})
            self.assertIn("captain_max_distance_bp", namespace["CONSOLIDATION_CONFIG_KEYS"])
        self._check({"consolidation": {"captain_max_distance_bp": None}})  # unset: the command's default
        self._check({"consolidation": {"min_overlap_bp": 1}})
        for bad in (-1, 1.5, 1000.0, "1e3", "1000", True, [1000]):
            with self.subTest(value=bad):
                with self.assertRaises(_FakeWorkflowError) as ctx:
                    self._check({"consolidation": {"captain_max_distance_bp": bad}})
                self.assertIn("'consolidation.captain_max_distance_bp' must be a whole number of bp", str(ctx.exception))
                self.assertIn("config/README.md", str(ctx.exception))

    def test_every_gene_is_a_known_key_off_by_default_and_checked_at_parse_time(self):
        """`consolidation.every_gene` (opt-in): a switch, refused with Gene Prediction and with the production limit of BGC Annotate, before any job runs."""
        namespace = self._check({})
        self.assertIn("every_gene", namespace["CONSOLIDATION_CONFIG_KEYS"])
        self.assertIs(namespace["EVERY_GENE"], False)
        for off in (False, None, "false", "0", "no"):
            self.assertIs(self._check({"consolidation": {"every_gene": off}})["EVERY_GENE"], False, off)
        for on in (True, "true", "1", "yes", "on"):
            self.assertIs(self._check({"consolidation": {"every_gene": on}, "timeouts": {"bgc_annotate": 10080}})["EVERY_GENE"], True, on)
        for bad in (2, 1.5, "maybe", ["yes"]):
            with self.subTest(value=bad), self.assertRaises(_FakeWorkflowError) as ctx:
                self._check({"consolidation": {"every_gene": bad}})
            self.assertIn("'consolidation.every_gene' must be true or false", str(ctx.exception))

    def test_every_gene_with_gene_prediction_is_refused_when_the_workflow_is_parsed(self):
        with self.assertRaises(_FakeWorkflowError) as ctx:
            self._check({"consolidation": {"every_gene": True}, "gene_prediction": {"enabled": True}, "timeouts": {"bgc_annotate": 10080}})
        self.assertIn("already records every gene it kept", str(ctx.exception))
        self._check({"consolidation": {"every_gene": False}, "gene_prediction": {"enabled": True}})  # off: nothing to refuse

    def test_every_gene_with_the_production_limit_of_bgc_annotate_is_refused_when_the_workflow_is_parsed(self):
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        namespace = self._check({})
        self.assertEqual(namespace["BGC_ANNOTATE_DEFAULT_TIMEOUT_MIN"], TOOL_TIMEOUTS_MIN["bgc_annotate"])  # the copy common.smk keeps is the table's
        for limit in (TOOL_TIMEOUTS_MIN["bgc_annotate"], 60, None):  # None: the key is not set, so the command's own limit (the production one) would apply
            with self.subTest(limit=limit), self.assertRaises(_FakeWorkflowError) as ctx:
                self._check({"consolidation": {"every_gene": True}, "timeouts": {"bgc_annotate": limit} if limit is not None else {}})
            self.assertIn("raise it", str(ctx.exception))
            self.assertIn("timeouts.bgc_annotate", str(ctx.exception))
        with self.assertRaises(_FakeWorkflowError):
            self._check({"consolidation": {"every_gene": True}})  # no timeouts section at all
        self._check({"consolidation": {"every_gene": True}, "timeouts": {"bgc_annotate": TOOL_TIMEOUTS_MIN["bgc_annotate"] + 1}})
        self._check({"consolidation": {"every_gene": False}, "timeouts": {"bgc_annotate": TOOL_TIMEOUTS_MIN["bgc_annotate"]}})  # off: the production limit is the right one

    def test_the_rule_passes_the_switch_and_the_script_forwards_it_only_when_it_is_on(self):
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bgc_consolidation"]
        self.assertIn('every_gene=config.get("consolidation", {}).get("every_gene", False),', block)
        script = (SCRIPTS_DIR / "run_consolidation.py").read_text(encoding="utf-8")
        self.assertIn('"every_gene": every_gene,', script)
        mining_strategy = (SCRIPTS_DIR / "strategies" / "mining_strategies.py").read_text(encoding="utf-8")
        self.assertIn('"every_gene": "--every-gene",', mining_strategy)

    def test_the_retired_element_cutoff_fails_loudly(self):
        retired = "starship_cutoff"  # the Starship element distance cutoff, removed in T90
        with self.assertRaises(_FakeWorkflowError) as ctx:
            self._check({"consolidation": {"min_overlap_bp": 1, retired: 50000}})
        message = str(ctx.exception)
        self.assertIn(f"Unknown key(s) in the 'consolidation' config section: {retired}.", message)
        self.assertIn("min_overlap_bp", message)
        self.assertIn("config/README.md", message)


class TestConsolidationStrategyConfig(unittest.TestCase):
    """`consolidation.strategy` selects the BGC Mining strategy; an unknown value stops the workflow
    when it is parsed, naming the key (T96)."""

    def _check(self, config: dict):
        return _load_bgc_mining_input_functions(config)

    def test_common_smk_lists_exactly_the_registered_strategies(self):
        self.assertEqual(
            list(self._check({})["MINING_STRATEGIES"]), StrategyFactory.list_mining_strategies()
        )

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_shipped_configs_name_a_registered_strategy(self):
        for config_path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            with self.subTest(config=str(config_path.relative_to(REPO_ROOT))):
                strategy = yaml.safe_load(config_path.read_text(encoding="utf-8"))["consolidation"]["strategy"]
                self.assertIn(strategy, StrategyFactory.list_mining_strategies())
                self.assertIsInstance(StrategyFactory.get_mining_strategy(strategy), MiningStrategy)

    def test_a_registered_name_or_none_at_all_passes(self):
        self._check({})
        self._check({"consolidation": None})
        self._check({"consolidation": {}})
        self._check({"consolidation": {"strategy": "consensus"}})
        self._check({"consolidation": {"strategy": " Consensus "}})  # the factory normalises the same way

    def test_an_unknown_or_null_strategy_fails_naming_the_key_and_the_choices(self):
        for bad in ("single_tool", "", None, 3, ["consensus"]):
            with self.subTest(value=bad), self.assertRaises(_FakeWorkflowError) as ctx:
                self._check({"consolidation": {"strategy": bad}})
            message = str(ctx.exception)
            self.assertIn("consolidation.strategy", message)
            self.assertIn("Valid choices: [consensus]", message)
            self.assertIn(repr(bad), message)


class TestContainerSupport(unittest.TestCase):
    """The starfish rule carries a config-driven `container:` directive (T06); CASSIS and
    icsbgc have none (T103)."""

    def _container_namespace(self, config: dict):
        """Execute the container helpers of common.smk against a given config."""
        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        start = text.index("USE_CONTAINER = ")
        namespace = {"config": config, "WorkflowError": _FakeWorkflowError}
        exec(compile(text[start:], str(RULES_DIR / "common.smk"), "exec"), namespace)
        return namespace

    def test_only_the_starfish_rule_declares_a_container(self):
        found = {}
        for smk in sorted(RULES_DIR.glob("*.smk")):
            for name, block in _parse_rule_blocks(smk).items():
                match = CONTAINER_RE.search(block)
                if match:
                    found[name] = match.group(1)
        self.assertEqual(found, CONTAINERIZED_RULES)

    def test_configs_define_an_image_for_every_containerized_rule(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        for config_path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            self.assertIs(data.get("use_container"), False, f"{config_path}: containers must be off by default")
            images = data.get("containers")
            self.assertIsInstance(images, dict, f"{config_path}: missing containers section")
            self.assertEqual(set(images), set(CONTAINERIZED_RULES.values()), str(config_path))

    def test_container_definitions_exist_for_the_configured_images(self):
        definitions = {p.name for p in (REPO_ROOT / "workflow" / "containers").glob("*.def")}
        self.assertEqual(definitions, {"starfish.def"})

    def test_containers_are_off_unless_use_container_is_set(self):
        namespace = self._container_namespace({"containers": {"starfish": "containers/starfish.sif"}})
        self.assertIsNone(namespace["get_container"]("starfish"))

    def test_configured_image_is_returned_when_enabled(self):
        namespace = self._container_namespace(
            {"use_container": True, "containers": {"starfish": "containers/starfish.sif"}}
        )
        self.assertEqual(namespace["get_container"]("starfish"), "containers/starfish.sif")

    def test_empty_entry_keeps_the_rule_out_of_a_container(self):
        namespace = self._container_namespace(
            {"use_container": True, "containers": {"starfish": ""}, "tools": {"bgc_mining": ["starfish"]}}
        )
        self.assertIsNone(namespace["get_container"]("starfish"))

    def test_missing_entry_for_an_active_tool_aborts(self):
        namespace = self._container_namespace(
            {"use_container": True, "containers": {}, "tools": {"bgc_mining": ["starfish"]}}
        )
        with self.assertRaises(_FakeWorkflowError):
            namespace["get_container"]("starfish")

    def test_missing_entry_for_an_inactive_tool_is_ignored(self):
        namespace = self._container_namespace(
            {"use_container": True, "containers": {}, "tools": {"bgc_mining": ["antismash"]}}
        )
        self.assertIsNone(namespace["get_container"]("starfish"))

    # T81: an active tool's image is checked when its rule is parsed (so a dry run reports it,
    # and before Snakemake would pull a URI), and the onstart gate verifies the programs inside.

    def test_uri_or_missing_image_of_an_active_tool_stops_the_parse(self):
        for entry, expected in (
            ("docker://egluckthaler/starfish:1.1.0", "would pull at run time"),
            ("containers/absent.sif", "does not exist"),
        ):
            namespace = self._container_namespace(
                {"use_container": True, "containers": {"starfish": entry}, "tools": {"bgc_mining": ["starfish"]}}
            )
            with self.subTest(entry=entry), self.assertRaises(_FakeWorkflowError) as ctx:
                namespace["get_container"]("starfish")
            message = str(ctx.exception)
            self.assertIn(expected, message)
            self.assertIn("apptainer build containers/", message)
            self.assertIn("workflow/containers/starfish.def", message)

    def test_images_are_not_checked_when_off_or_inactive(self):
        # The shipped configs name .sif files that are not built: harmless while containers are
        # off or the tool is not in tools.bgc_mining.
        namespace = self._container_namespace(
            {"containers": {"starfish": "docker://x/y"}, "tools": {"bgc_mining": ["starfish"]}}
        )
        self.assertIsNone(namespace["get_container"]("starfish"))
        namespace = self._container_namespace(
            {"use_container": True, "containers": {"starfish": "containers/absent.sif"}}
        )
        self.assertEqual(namespace["get_container"]("starfish"), "containers/absent.sif")
        self.assertEqual(namespace["gate_container_images"](False), {})

    def test_gate_images_need_use_apptainer(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = str(Path(tmp) / "starfish.sif")
            Path(image).write_bytes(b"SIF")
            config = {
                "use_container": True,
                "containers": {"starfish": image},
                "tools": {"bgc_mining": ["antismash", "starfish", "icsbgc", "cassis"]},
                "cassis": {"anchors": ["AN0001"]},
            }
            namespace = self._container_namespace(config)
            # cassis and icsbgc are active but have no image: only starfish reaches the gate
            self.assertEqual(namespace["gate_container_images"](True), {"starfish": image})
            with self.assertRaises(_FakeWorkflowError) as ctx:
                namespace["gate_container_images"](False)
            self.assertIn("without --use-apptainer", str(ctx.exception))
            self.assertIn("starfish_mining", str(ctx.exception))

    # T103 (board decision 18): the container route for CASSIS and icsbgc is gone, and a config
    # that still sets it stops the workflow when it is parsed instead of being ignored.

    def test_stale_cassis_or_icsbgc_container_entry_stops_the_parse(self):
        for use_container in (True, False):
            for stale in ({"cassis": "containers/cassis2.sif"}, {"icsbgc": ""}):
                (key,) = stale
                config = {
                    "use_container": use_container,
                    "containers": {"starfish": "containers/starfish.sif", **stale},
                }
                with self.subTest(use_container=use_container, key=key), self.assertRaises(
                    _FakeWorkflowError
                ) as ctx:
                    self._container_namespace(config)
                message = str(ctx.exception)
                self.assertIn(f"Removed config key(s): containers.{key}.", message)
                self.assertIn("conda envs", message)
                self.assertIn(f"workflow/envs/{key}.yaml", message)
                self.assertIn("Delete the entry", message)
                self.assertIn("starfish only", message)

    def test_both_stale_container_entries_are_named_together(self):
        config = {"containers": {"cassis": "a.sif", "icsbgc": "b.sif"}}
        with self.assertRaises(_FakeWorkflowError) as ctx:
            self._container_namespace(config)
        self.assertIn("containers.cassis, containers.icsbgc", str(ctx.exception))

    def test_starfish_only_containers_section_parses(self):
        namespace = self._container_namespace(
            {"use_container": True, "containers": {"starfish": "containers/starfish.sif"}}
        )
        self.assertEqual(namespace["CONTAINERIZED_TOOLS"], ("starfish",))
        self.assertEqual(set(namespace["REMOVED_CONTAINER_KEYS"]), {"cassis", "icsbgc"})
        self._container_namespace({"containers": None})
        self._container_namespace({})

    def test_onstart_passes_the_images_to_the_gate(self):
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        onstart = snakefile[snakefile.index("onstart:") :]
        call = onstart[onstart.index("preflight_check_tools(") :]
        self.assertIn(
            "gate_container_images(\n"
            "        DeploymentMethod.APPTAINER in workflow.deployment_settings.deployment_method\n"
            "    )",
            onstart,
        )
        self.assertLess(onstart.index("gate_container_images("), onstart.index("preflight_check_tools("))
        self.assertIn("container_images=container_images", call)
        self.assertIn("apptainer_args=workflow.deployment_settings.apptainer_args", call)

    def test_container_definitions_match_the_package(self):
        from funsuite_bgc_np.setup_tools import CONTAINER_DEFINITIONS

        self.assertEqual(set(CONTAINER_DEFINITIONS), set(CONTAINERIZED_RULES.values()))
        for definition in CONTAINER_DEFINITIONS.values():
            self.assertTrue((REPO_ROOT / definition).is_file(), definition)
        namespace = self._container_namespace({})
        self.assertEqual(set(namespace["CONTAINERIZED_TOOLS"]), set(CONTAINER_DEFINITIONS))


@contextlib.contextmanager
def _working_directory(path: Path):
    """chdir for the sample-sheet tests: paths of a sheet are relative to Snakemake's directory."""
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


class TestSampleSheet(unittest.TestCase):
    """T145: a sample sheet that exists must be usable (the workflow stops when it is parsed
    otherwise, naming the file and the problem), a workflow without one discovers
    data/genomes/*, and both say which samples they run."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _genome(self, sample: str) -> Path:
        folder = self.root / "data" / "genomes" / sample
        folder.mkdir(parents=True)
        (folder / f"{sample}.gbk").write_text("LOCUS\n", encoding="utf-8")
        return folder

    def _sheet(self, text: str, name: str = "samples.tsv") -> Path:
        path = self.root / name
        path.write_bytes(text.encode("utf-8"))
        return path

    def _parse(self, samples):
        """Execute the sample-sheet block of common.smk with `config["samples"] = samples`.

        Returns the namespace and the lines it logged. The genome folders searched are those of
        the temporary directory, whatever the working directory is.
        """
        import pandas
        from snakemake.io import glob_wildcards

        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        block = text[text.index("SAMPLE_SHEET_REQUIRED_COLUMNS = ") : text.index("# Threads of a rule")]
        logger = mock.Mock()
        namespace = {
            "config": {"samples": samples},
            "WorkflowError": _FakeWorkflowError,
            "logger": logger,
            "Path": Path,
            "pd": pandas,
            "glob_wildcards": lambda pattern: glob_wildcards(str(self.root / pattern)),
        }
        exec(compile(block, "common.smk (sample sheet)", "exec"), namespace)
        return namespace, [call.args[0] for call in logger.info.call_args_list]

    def _refused(self, samples) -> str:
        with self.assertRaises(_FakeWorkflowError) as ctx:
            self._parse(str(samples))
        return str(ctx.exception)

    # No sheet: discovery, said aloud

    def test_without_a_sheet_every_genome_folder_is_discovered_and_logged(self):
        self._genome("b")
        self._genome("a")
        sheet = self.root / "none.tsv"
        namespace, logged = self._parse(str(sheet))
        self.assertIsNone(namespace["SAMPLES_DF"])
        self.assertEqual(namespace["GENOMES"], ["a", "b"])
        self.assertEqual(
            logged,
            [f"No sample sheet at {sheet}: processing every genome folder under data/genomes/: a, b"],
        )
        wildcards = types.SimpleNamespace(sample="a")
        self.assertEqual(namespace["get_genome_input"](wildcards), "data/genomes/a")

    def test_without_a_sheet_and_without_genomes_the_log_says_there_is_nothing_to_process(self):
        sheet = self.root / "none.tsv"
        namespace, logged = self._parse(str(sheet))
        self.assertEqual(namespace["GENOMES"], [])
        (line,) = logged
        self.assertIn(f"No sample sheet at {sheet} and no genome folder under data/genomes/", line)
        self.assertIn("config/samples.example.tsv", line)

    def test_the_default_sheet_is_config_samples_tsv_of_the_working_directory(self):
        (self.root / "config").mkdir()
        genome = self._genome("a")
        (self.root / "config" / "samples.tsv").write_text(
            f"sample_id\tpath\na\t{genome}\n", encoding="utf-8"
        )
        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        self.assertIn('config.get("samples", "config/samples.tsv")', text)
        with _working_directory(self.root):
            namespace, logged = self._parse("config/samples.tsv")
        self.assertEqual(namespace["GENOMES"], ["a"])
        self.assertEqual(logged, ["Samples (1): a (from config/samples.tsv)"])

    # A usable sheet

    def test_a_valid_sheet_runs_its_samples_and_logs_them_and_the_file(self):
        a, b = self._genome("a"), self._genome("b")
        self._genome("not_listed")
        sheet = self._sheet(
            # a spreadsheet's export: byte order mark, CRLF, a blank line and a row of empty cells
            f"﻿sample_id\tpath\tformat\r\nb\t{b / 'b.gbk'}\tgenbank\r\n\r\n\t\t\r\na\t{a}\tfasta_gff\r\n"
        )
        namespace, logged = self._parse(str(sheet))
        self.assertEqual(namespace["GENOMES"], ["a", "b"])
        self.assertEqual(logged, [f"Samples (2): a, b (from {sheet})"])
        # the row's path is the input, a file or a folder; "not_listed" is not discovered
        get_input = namespace["get_genome_input"]
        self.assertEqual(get_input(types.SimpleNamespace(sample="a")), str(a))
        self.assertEqual(get_input(types.SimpleNamespace(sample="b")), str(b / "b.gbk"))
        # a target named on the command line that the sheet does not list reads data/genomes/<sample>
        self.assertEqual(get_input(types.SimpleNamespace(sample="c")), "data/genomes/c")

    def test_optional_columns_are_not_required(self):
        a = self._genome("a")
        sheet = self._sheet(f"path\tsample_id\n{a}\ta\n")
        namespace, _ = self._parse(str(sheet))
        self.assertEqual(namespace["GENOMES"], ["a"])

    # A sheet that exists but cannot be used stops the workflow, with the genomes still there

    def test_an_empty_sheet_stops_the_parse_instead_of_discovering_every_genome(self):
        self._genome("a")
        for name, content in (("empty", ""), ("blank", " \n\n"), ("header_only", "sample_id\tpath\tformat\n")):
            with self.subTest(sheet=name):
                sheet = self._sheet(content, f"{name}.tsv")
                message = self._refused(sheet)
                self.assertIn(f"Sample sheet {sheet}", message)
                self.assertIn("empty" if name != "header_only" else "no sample", message)
                self.assertIn("config/samples.example.tsv", message)

    def test_a_malformed_sheet_stops_the_parse_naming_the_file_and_the_error(self):
        self._genome("a")
        ragged = self._sheet("sample_id\tpath\na\tx\nb\ty\tz\tw\n", "ragged.tsv")
        message = self._refused(ragged)
        self.assertIn(f"Sample sheet {ragged} cannot be read", message)
        self.assertIn("ParserError", message)
        self.assertIn("line 3", message)
        binary = self.root / "binary.tsv"
        binary.write_bytes(b"\x80\x81\x82\xff\n")
        message = self._refused(binary)
        self.assertIn(f"Sample sheet {binary} cannot be read", message)
        self.assertIn("UnicodeDecodeError", message)

    def test_a_folder_where_the_sheet_should_be_stops_the_parse(self):
        self._genome("a")
        message = self._refused(self.root / "data")
        self.assertIn(f"Sample sheet {self.root / 'data'} is not a file", message)

    def test_a_sheet_without_a_required_column_names_the_column_and_those_it_has(self):
        self._genome("a")
        for header, missing in (
            ("name\tpath", "sample_id"),
            ("sample_id\tgenome", "path"),
            ("sample_id,path,format", "sample_id, path"),  # commas: one column, not a tab-separated sheet
        ):
            with self.subTest(header=header):
                sheet = self._sheet(f"{header}\nx\ty\n", "columns.tsv")
                message = self._refused(sheet)
                self.assertIn(f"Sample sheet {sheet} lacks the required column(s): {missing}.", message)
                self.assertIn(f"header row has: {', '.join(header.split(chr(9)))}", message)
                self.assertIn("tab-separated", message)

    def test_a_row_whose_path_does_not_exist_names_the_sample_and_the_path(self):
        a = self._genome("a")
        sheet = self._sheet(f"sample_id\tpath\tformat\na\t{a}\tgenbank\nb\t{self.root}/absent/b.gbk\tgenbank\n")
        message = self._refused(sheet)
        self.assertIn(f"Sample sheet {sheet} cannot be used:", message)
        self.assertIn(f"sample 'b': path '{self.root}/absent/b.gbk' does not exist", message)
        self.assertNotIn("sample 'a'", message)

    def test_a_relative_path_is_read_from_the_working_directory_and_a_genome_folder_is_suggested(self):
        self._genome("b")
        sheet = self._sheet("sample_id\tpath\nb\tdata/genomes/b_typo\n")
        with _working_directory(self.root):
            message = self._refused(sheet)
            self.assertIn("sample 'b': path 'data/genomes/b_typo' does not exist", message)
            self.assertIn(f"(read from {Path.cwd()})", message)
            self.assertIn("data/genomes/b does, set the path to it", message)

    def test_every_problem_of_the_sheet_is_reported_at_once(self):
        a, b = self._genome("a"), self._genome("b")
        sheet = self._sheet(
            f"sample_id\tpath\nb\t{b}\n\t{a}\na\t\nb\t{b}\n"  # a row without id, no path, a repeated id
        )
        message = self._refused(sheet)
        self.assertEqual(
            message.splitlines()[1:-1],
            [
                f"  - a row has no sample_id (path={str(a)!r})",
                "  - sample 'a' has no path",
                "  - sample_id 'b' is listed more than once",
            ],
        )

    def test_the_samples_key_must_name_a_file(self):
        for value in (None, "", "  ", 7):
            with self.subTest(value=value), self.assertRaises(_FakeWorkflowError) as ctx:
                self._parse(value)
            self.assertIn("The config key 'samples' must be the path of the sample sheet", str(ctx.exception))

    # config/samples.example.tsv

    def test_the_example_sheet_is_tracked_documents_every_column_and_is_a_valid_sheet(self):
        import pandas

        example = REPO_ROOT / "config" / "samples.example.tsv"
        table = pandas.read_csv(example, sep="\t", dtype=str)
        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        node = next(
            n
            for n in ast.parse(text).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SAMPLE_METADATA_COLUMNS"
        )
        self.assertEqual(list(table.columns), ["sample_id", "path", "format", *ast.literal_eval(node.value)])
        self.assertEqual(sorted(table["format"]), ["fasta_gff", "genbank"])
        # a copy is a usable sheet once its paths exist, and is refused until then
        for row in table.to_dict("records"):
            self._genome(Path(row["path"]).name)
        with _working_directory(self.root):
            namespace, logged = self._parse(str(example))
        self.assertEqual(namespace["GENOMES"], sorted(table["sample_id"]))
        self.assertEqual(logged, [f"Samples (2): {', '.join(sorted(table['sample_id']))} (from {example})"])
        with _working_directory(Path(tempfile.mkdtemp(dir=self.root))):
            message = self._refused(example)
        self.assertIn("path 'data/genomes/example_fasta_gff' does not exist", message)

    def test_the_example_leaves_blank_cells_where_metadata_is_optional(self):
        import pandas

        table = pandas.read_csv(REPO_ROOT / "config" / "samples.example.tsv", sep="\t", dtype=str)
        row = table[table["format"] == "fasta_gff"].iloc[0]
        self.assertTrue(row[["taxonomy", "tax_id"]].isna().all())
        self.assertFalse(table[table["format"] == "genbank"].iloc[0].isna().any())


class TestSampleSheetDryRun(unittest.TestCase):
    """T145: the same behaviour through a real `snakemake -n` of workflow/Snakefile (the include of
    common.smk, `logger` and `glob_wildcards` as Snakemake provides them), in a temporary
    directory: nothing is run, nothing is written outside it."""

    def _dry_run(self, directory: Path, samples: Path):
        command = [
            sys.executable,
            "-m",
            "snakemake",
            "-n",
            "--snakefile",
            str(REPO_ROOT / "workflow" / "Snakefile"),
            "--configfile",
            str(REPO_ROOT / "config" / "config.yaml"),
            "--directory",
            str(directory),
            "--config",
            f"samples={samples}",
        ]
        env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
        return subprocess.run(command, capture_output=True, text=True, env=env, timeout=300, check=False)

    def test_a_broken_sheet_stops_a_dry_run_and_a_missing_one_says_what_it_discovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            genome = directory / "data" / "genomes" / "gen_a"
            genome.mkdir(parents=True)
            (genome / "gen_a.gbk").write_text("LOCUS\n", encoding="utf-8")

            bad = directory / "bad.tsv"
            bad.write_text("name\tpath\nx\ty\n", encoding="utf-8")
            result = self._dry_run(directory, bad)
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("WorkflowError", output)
            self.assertIn(f"Sample sheet {bad} lacks the required column(s): sample_id.", output)

            missing = directory / "none.tsv"
            result = self._dry_run(directory, missing)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn(
                f"No sample sheet at {missing}: processing every genome folder under data/genomes/: gen_a",
                output,
            )
            self.assertIn("results/gen_a/c_step1_bgc_mining/tools/antismash", output)  # a fresh run writes layout 2 (T623)

            good = directory / "good.tsv"
            good.write_text(f"sample_id\tpath\ngen_a\t{genome}\n", encoding="utf-8")
            result = self._dry_run(directory, good)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn(f"Samples (1): gen_a (from {good})", output)


def _bgc_annotate_annotators_of(config: dict) -> list[str]:
    """common.smk's `_bgc_annotate_annotators` for ``config``: `tools.bgc_annotate`, else the default annotators whose
    BGC Mining input the config's tools.bgc_mining makes."""
    from funsuite_bgc_np.bgc_annotate import annotators_for_bgc_mining

    tools = config.get("tools") or {}
    if "bgc_annotate" in tools:
        return tools["bgc_annotate"]
    return annotators_for_bgc_mining(tools.get("bgc_mining", ["antismash", "consolidate"]))


def _run_onstart(config: dict) -> None:
    """Execute the real `onstart:` body of workflow/Snakefile against ``config``.

    The per-step tool lists come from the Snakefile's own lines; Snakemake's `shell`, `workflow`
    and `logger` and common.smk's `gate_container_images` and `_bgc_annotate_annotators` are stand-ins
    (no image, no apptainer; the annotators as the package chooses them, which
    test_annotation_antismash_harvest.py keeps equal to common.smk's).
    """
    from funsuite_bgc_np.setup_tools import _setting_is_false

    text = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
    steps = text[text.index("ENABLED_TOOLS = ") : text.index("# Build pipeline target list")]
    onstart = textwrap.dedent(text[text.index("onstart:\n") + len("onstart:\n") :])
    namespace = {
        "config": config,
        "os": os,
        "Path": Path,
        "shell": lambda command: None,
        "logger": mock.Mock(),
        "gate_container_images": lambda use_apptainer: {},
        "_bgc_annotate_annotators": lambda: _bgc_annotate_annotators_of(config),
        # common.smk's `_deeptmhmm2_switched_off` (T655): `bgc_annotate.deeptmhmm2.enabled: false`, read as the rule reads a default-on switch
        "_deeptmhmm2_switched_off": lambda: _setting_is_false(((config.get("bgc_annotate") or {}).get("deeptmhmm2") or {}).get("enabled")),
        # common.smk's `_host_context` (T683): `bgc_annotate.host_context`, `unknown` when the key is absent
        "_host_context": lambda: (config.get("bgc_annotate") or {}).get("host_context") or "unknown",
        # common.smk's switch of Gene Prediction (T552): the gate of a config without `gene_prediction.enabled` is what it was
        "GENE_PREDICTION_ENABLED": bool((config.get("gene_prediction") or {}).get("enabled")),
        # and its starfish switch (T569; implied by Gene Prediction since T628): the gate leaves starfish to Gene Prediction
        "GENE_PREDICTION_STARFISH": bool((config.get("gene_prediction") or {}).get("enabled")),
        "workflow": types.SimpleNamespace(
            deployment_settings=types.SimpleNamespace(deployment_method=set(), apptainer_args="")
        ),
    }
    exec(compile(steps, "workflow/Snakefile", "exec"), namespace)
    exec(compile(onstart, "workflow/Snakefile (onstart)", "exec"), namespace)


class TestOnstartChemicalStructureGate(unittest.TestCase):
    """T93: the Snakemake `onstart` gate checks the Chemical Structure tools with the interpreter Chemical Structure runs
    in (`chemical_structure_python()`, FUNSUITE_RAICHU_ENV), as the web runner does (T87); the other steps
    and the container gate (T81) stay with `preflight_check_tools` in Snakemake's environment."""

    NO_BIOACTIVITY_PROPERTIES = {"bgc_mining": [], "chemical_classification": ["chemical_classification"], "bioactivity_properties": []}

    def _gate(self, config: dict):
        with mock.patch("funsuite_bgc_np.setup_tools.preflight_check_tools") as preflight, mock.patch(
            "funsuite_bgc_np.setup_tools.ensure_tools_ready_with"
        ) as with_python, mock.patch(
            "funsuite_bgc_np.setup_tools.chemical_structure_python", return_value=Path("/envs/funsuite-raichu/bin/python")
        ), mock.patch("funsuite_bgc_np.setup_tools.raichu_env_hint", return_value="RAICHU HINT"):
            _run_onstart(config)
        return preflight, with_python

    def test_ensemble_tools_are_checked_with_the_chemical_structure_interpreter_only(self):
        preflight, with_python = self._gate({"tools": {**self.NO_BIOACTIVITY_PROPERTIES, "chemical_structure": ["chemical_structure"]}})
        with_python.assert_called_once_with(
            Path("/envs/funsuite-raichu/bin/python"),
            ["stachelhaus_nn", "paras", "raichu", "bgc_mac_map"],  # PARAS is on by default since T453
            hint="RAICHU HINT",
        )
        preflight.assert_called_once()
        gated = preflight.call_args.kwargs["tools"]
        self.assertNotIn("step2", gated)
        self.assertEqual(gated["chemical_classification"], ["npclassifier", "classyfire"])  # T118: expanded, not "chemical_classification"; BGC-MAC is opt-in (T455)
        self.assertEqual(preflight.call_args.kwargs["container_images"], {})
        self.assertIs(preflight.call_args.kwargs["auto_download"], False)

    def test_the_gate_verifies_interproscan_for_the_run_the_rule_makes(self):
        """T655: with `bgc_annotate.deeptmhmm2.enabled: false` the gate verifies InterProScan without DeepTMHMM2 (its data, image and memory floor)."""
        base = {"tools": {"bgc_mining": [], "chemical_classification": [], "bioactivity_properties": [], "chemical_structure": []}}
        preflight, _ = self._gate(base)
        self.assertIs(preflight.call_args.kwargs["deeptmhmm2"], True)
        preflight, _ = self._gate({**base, "bgc_annotate": {"deeptmhmm2": {"enabled": False}}})
        self.assertIs(preflight.call_args.kwargs["deeptmhmm2"], False)
        self.assertIn("interproscan", preflight.call_args.kwargs["tools"]["bgc_annotate"])

    def test_the_gate_verifies_baktfold_and_its_label_tables_only_for_the_structure_search(self):
        """T287 split (b): the opt-in annotator makes BGC Annotate's gate list Baktfold and its label tables; a run that does not ask for it lists neither."""
        base = {"tools": {"bgc_mining": [], "chemical_classification": [], "bioactivity_properties": [], "chemical_structure": []}}
        preflight, _ = self._gate(base)
        self.assertNotIn("baktfold", preflight.call_args.kwargs["tools"]["bgc_annotate"])
        asked = {**base, "tools": {**base["tools"], "bgc_annotate": ["interproscan_ingest", "structure_search"]}}
        preflight, _ = self._gate(asked)
        gated = preflight.call_args.kwargs["tools"]["bgc_annotate"]
        self.assertEqual([tool for tool in gated if tool.startswith("baktfold")], ["baktfold", "baktfold_labels"])

    def test_maspr_engine_gates_maspr_alone_with_the_same_interpreter(self):
        _, with_python = self._gate(
            {
                "tools": {**self.NO_BIOACTIVITY_PROPERTIES, "chemical_structure": ["chemical_structure"]},
                "chemical_structure": {"engine": "maspr"},
            }
        )
        self.assertEqual(with_python.call_args.args[1], ["maspr", "paras"])  # PARAS is on by default since T453: under any engine

    def test_paras_turned_off_is_not_gated(self):
        _, with_python = self._gate(
            {
                "tools": {**self.NO_BIOACTIVITY_PROPERTIES, "chemical_structure": ["chemical_structure"]},
                "chemical_structure": {"paras": {"enabled": False}},
            }
        )
        self.assertEqual(with_python.call_args.args[1], ["stachelhaus_nn", "raichu", "bgc_mac_map"])

    def test_no_chemical_structure_target_runs_no_chemical_structure_probe(self):
        preflight, with_python = self._gate({"tools": {**self.NO_BIOACTIVITY_PROPERTIES, "chemical_structure": []}})
        with_python.assert_not_called()
        preflight.assert_called_once()

    def test_a_wrong_raichu_env_stops_the_run_naming_the_variable(self):
        """Real helpers, no stand-in: the interpreter FUNSUITE_RAICHU_ENV names does not exist."""
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no-such-env"
            with mock.patch.dict(os.environ, {"FUNSUITE_RAICHU_ENV": str(missing)}), mock.patch(
                "funsuite_bgc_np.setup_tools.preflight_check_tools"
            ) as preflight:
                with self.assertRaises(RuntimeError) as ctx:
                    _run_onstart({"tools": {**self.NO_BIOACTIVITY_PROPERTIES, "chemical_structure": ["chemical_structure"]}})
            preflight.assert_called_once()
        message = str(ctx.exception)
        for expected in (
            "Tool 'raichu' failed pre-flight verification with",
            str(missing.resolve() / "python"),
            f"FUNSUITE_RAICHU_ENV names {missing.resolve()}",
            "funsuite setup --tools raichu",
        ):
            self.assertIn(expected, message)


class TestDeepPKOptIn(unittest.TestCase):
    """T95 (decision 15): Deep-PK sends the predicted SMILES to an external server, so Snakemake
    runs it only with `deeppk.enabled: true`, and the `onstart` gate verifies it only then."""

    NO_CHEMICAL_STRUCTURE = {
        "bgc_mining": [],
        "chemical_structure": [],
        "chemical_classification": [],
        "bioactivity_properties": ["bioactivity_properties"],
    }

    @staticmethod
    def _bioactivity_properties_gate(config: dict) -> list[str]:
        with mock.patch("funsuite_bgc_np.setup_tools.preflight_check_tools") as preflight, mock.patch(
            "funsuite_bgc_np.setup_tools.ensure_tools_ready_with"
        ), mock.patch("funsuite_bgc_np.setup_tools.chemical_structure_python", return_value=Path("/envs/py")):
            _run_onstart(config)
        return preflight.call_args.kwargs["tools"]["bioactivity_properties"]

    def test_both_shipped_configs_leave_deeppk_off(self):
        self.assertIsNotNone(yaml, "PyYAML is needed to read the config files")
        for path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            deeppk = yaml.safe_load(path.read_text(encoding="utf-8"))["deeppk"]
            self.assertIs(deeppk["enabled"], False, path)
        prod = (REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("OPT-IN", prod)
        self.assertNotIn("--skip-deeppk", prod)

    def test_the_gate_leaves_deeppk_out_unless_it_is_enabled(self):
        for config in (
            {"tools": self.NO_CHEMICAL_STRUCTURE},
            {"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {}},
            {"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {"enabled": False}},
            {"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {"enabled": None}},
        ):
            with self.subTest(config=config):
                gated = self._bioactivity_properties_gate(config)
                self.assertNotIn("deeppk", gated)
                self.assertEqual(gated, ["bioactivity_properties", "admet_ai"])

    def test_the_gate_adds_deeppk_when_it_is_enabled(self):
        gated = self._bioactivity_properties_gate({"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {"enabled": True}})
        self.assertEqual(gated, ["bioactivity_properties", "admet_ai", "deeppk"])

    def test_the_production_config_gates_no_deeppk(self):
        self.assertIsNotNone(yaml)
        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("deeppk", self._bioactivity_properties_gate({**config, "tools": {**config["tools"], "bgc_mining": [], "chemical_structure": []}}))

    def test_the_gate_adds_deeppk_for_every_spelling_the_rule_enables(self):
        """`snakemake --config 'deeppk={enabled: true}'` hands the rule the string "true", which the
        adapter turns into --deeppk (the SMILES go out), so the gate must verify Deep-PK then too (T152)."""
        for value in ("true", "True", " TRUE ", "yes", "on", "1"):
            with self.subTest(enabled=value):
                self.assertEqual(
                    self._bioactivity_properties_gate({"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {"enabled": value}}),
                    ["bioactivity_properties", "admet_ai", "deeppk"],
                )

    def test_the_gate_leaves_deeppk_out_for_every_spelling_the_rule_leaves_off(self):
        for value in ("false", "no", "off", "0", "", "enabled", 1, 0, [], {}):
            with self.subTest(enabled=value):
                self.assertEqual(
                    self._bioactivity_properties_gate({"tools": self.NO_CHEMICAL_STRUCTURE, "deeppk": {"enabled": value}}),
                    ["bioactivity_properties", "admet_ai"],
                )

    def test_the_rule_and_snakefile_describe_the_opt_in(self):
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        rule = (REPO_ROOT / "workflow" / "rules" / "bioactivity_properties.smk").read_text(encoding="utf-8")
        for text in (snakefile, rule):
            self.assertNotIn("skip-deeppk", text)
        # One function reads the switch, with the adapter's spellings (T152); the literal-true test is gone.
        self.assertIn("bioactivity_properties_options_from_config(config)", snakefile)
        self.assertNotIn('.get("enabled", False) is True', snakefile)
        self.assertNotIn('"deeppk" not in BIOACTIVITY_PROPERTIES_TOOLS', snakefile)


class TestOnstartBioactivityPropertiesFlags(unittest.TestCase):
    """T152: the Bioactivity & Properties gate verifies the tools the rule will use, reading `bioactivity_properties.admet_ai.enabled`
    and `deeppk.enabled` with the spellings the rule's adapters read them with (`_is_false`,
    `deeppk_enabled`), by one function that a test keeps equal to them. Snakemake's
    `--config 'deeppk={enabled: true}'` gives the string "true": the adapter enables Deep-PK (the
    SMILES go to an external server), so the gate must verify it, and the string "false" makes the
    rule pass --skip-admet-ai, so the gate must not demand ADMET-AI."""

    #: Values a config (YAML or `--config`) can hold for an `enabled` key.
    VALUES = [
        True, False, None, "true", "True", " TRUE ", " yes ", "on", "1", "false", " FALSE ", "no", "off", "0",
        1, 0, "", "enabled", [], {},
    ]

    #: Bioactivity & Properties settings as a config can spell them.
    SETTINGS = [
        {},
        {"deeppk": {"enabled": True}},
        {"deeppk": {"enabled": "true"}},
        {"deeppk": {"enabled": "yes", "cache_dir": "/c"}},
        {"deeppk": {"enabled": "false"}},
        {"deeppk": {"enabled": 1}},
        {"deeppk": None},
        {"bioactivity_properties": {"admet_ai": {"enabled": False}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": "false"}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": "off"}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": "0"}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": True}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": "true"}}},
        {"bioactivity_properties": {"admet_ai": {"enabled": 0}}},  # not a false spelling: ADMET-AI stays on
        {"bioactivity_properties": {"admet_ai": None}},
        {"bioactivity_properties": None},
        {"bioactivity_properties": {"admet_ai": {"enabled": "false"}}, "deeppk": {"enabled": "true"}},
    ]

    @staticmethod
    def _flags_the_strategy_passes(settings: dict) -> dict:
        """What `funsuite bioactivity-properties` is given for ``settings``: the strategy run with the params the rule builds."""
        strat = StrategyFactory.get_bioactivity_strategy("ensemble")
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0
        ):
            strat.predict_bioactivity(
                Path("s.json"),
                Path("c.json"),
                Path(tmp) / "b.json",
                Path(tmp) / "b.tsv",
                config={  # the rule's params (bioactivity_properties.smk) and run_bioactivity_prediction.py
                    "admet_ai": dict(((settings.get("bioactivity_properties") or {}).get("admet_ai")) or {}),
                    "deeppk": dict(settings.get("deeppk") or {}),
                },
            )
        (command,) = calls
        return {"skip_admet_ai": "--skip-admet-ai" in command, "deeppk": "--deeppk" in command}

    @staticmethod
    def _gate_bioactivity_properties(settings: dict, bioactivity_properties=("bioactivity_properties",)) -> list[str]:
        return _gate({"tools": _no_bgc_mining(bioactivity_properties=list(bioactivity_properties)), **settings})["tools"]["bioactivity_properties"]

    def test_the_gate_reads_the_flags_the_strategy_passes(self):
        from funsuite_bgc_np.setup_tools import required_tools_for_step, bioactivity_properties_options_from_config

        for settings in self.SETTINGS:
            with self.subTest(settings=settings):
                flags = self._flags_the_strategy_passes(settings)
                self.assertEqual(bioactivity_properties_options_from_config(settings), flags)
                self.assertEqual(self._gate_bioactivity_properties(settings), required_tools_for_step("bioactivity_properties", **flags))

    def test_the_deeppk_spelling_is_the_adapters(self):
        from adapters.deeppk import deeppk_bioactivity_options, deeppk_enabled
        from funsuite_bgc_np.setup_tools import bioactivity_properties_options_from_config

        for value in self.VALUES:
            with self.subTest(value=value):
                expected = deeppk_enabled({"enabled": value})
                self.assertEqual(bioactivity_properties_options_from_config({"deeppk": {"enabled": value}})["deeppk"], expected)
                self.assertEqual(bool(deeppk_bioactivity_options({"enabled": value})), expected)

    def test_the_admet_ai_spelling_is_the_adapters(self):
        from adapters.admet_ai import _is_false, admet_ai_cli_options
        from funsuite_bgc_np.setup_tools import bioactivity_properties_options_from_config

        for value in self.VALUES:
            with self.subTest(value=value):
                expected = _is_false(value)
                self.assertEqual(
                    bioactivity_properties_options_from_config({"bioactivity_properties": {"admet_ai": {"enabled": value}}})["skip_admet_ai"], expected
                )
                self.assertEqual(bool(admet_ai_cli_options({"enabled": value})), expected)

    def test_every_flag_the_rule_can_pass_is_one_the_gate_reads(self):
        """A new option of the adapters that the gate does not read fails here, instead of the gate
        checking a tool the run does not use (or skipping one it does)."""
        from adapters.admet_ai import ADMET_AI_SKIP_FLAG
        from adapters.deeppk import DEEPPK_ENABLE_FLAG
        from funsuite_bgc_np.setup_tools import bioactivity_properties_options_from_config

        self.assertEqual((ADMET_AI_SKIP_FLAG, DEEPPK_ENABLE_FLAG), ("--skip-admet-ai", "--deeppk"))
        self.assertEqual(set(bioactivity_properties_options_from_config({})), {"skip_admet_ai", "deeppk"})
        source = (SCRIPTS_DIR / "strategies" / "bioactivity_strategies.py").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'"--skip-([a-z-]+)"', source)), set())  # the flags come from the two adapters

    def test_the_rule_hands_the_strategy_the_sections_the_gate_reads(self):
        rule = (RULES_DIR / "bioactivity_properties.smk").read_text(encoding="utf-8")
        rule = re.sub(r"\s+", "", rule)  # snakefmt may wrap a call over several lines
        for expected in ('config.get("bioactivity_properties",{}).get("admet_ai",{})', 'config.get("deeppk",{})'):
            self.assertIn(expected, rule)

    def test_a_string_true_gates_deeppk_and_a_string_false_does_not_gate_admet_ai(self):
        # the two values `snakemake --config 'deeppk={enabled: true}' 'bioactivity_properties={admet_ai: {enabled: false}}'` produces
        self.assertEqual(self._gate_bioactivity_properties({"deeppk": {"enabled": "true"}}), ["bioactivity_properties", "admet_ai", "deeppk"])
        self.assertEqual(self._gate_bioactivity_properties({"bioactivity_properties": {"admet_ai": {"enabled": "false"}}}), ["bioactivity_properties"])
        self.assertEqual(
            self._gate_bioactivity_properties({"bioactivity_properties": {"admet_ai": {"enabled": "false"}}, "deeppk": {"enabled": "true"}}),
            ["bioactivity_properties", "deeppk"],
        )

    def test_the_booleans_and_the_strings_give_one_gate(self):
        for boolean, string in ((True, "true"), (False, "false")):
            with self.subTest(enabled=boolean):
                self.assertEqual(
                    self._gate_bioactivity_properties({"deeppk": {"enabled": boolean}, "bioactivity_properties": {"admet_ai": {"enabled": boolean}}}),
                    self._gate_bioactivity_properties({"deeppk": {"enabled": string}, "bioactivity_properties": {"admet_ai": {"enabled": string}}}),
                )

    def test_the_default_gate_is_what_it_was(self):
        for settings in ({}, {"deeppk": {}}, {"deeppk": {"enabled": False}}, {"bioactivity_properties": {"admet_ai": {"enabled": True}}}):
            with self.subTest(settings=settings):
                self.assertEqual(self._gate_bioactivity_properties(settings), ["bioactivity_properties", "admet_ai"])

    def test_listed_names_are_kept_and_only_the_step_name_expands(self):
        # An explicitly listed tool stays gated whatever the switches say (BIOACTIVITY_PROPERTIES_TOOLS means the listed names); the
        # step's own name is replaced, where it stands, by the tools it needs (T250).
        self.assertEqual(
            self._gate_bioactivity_properties(
                {"bioactivity_properties": {"admet_ai": {"enabled": "false"}}},
                bioactivity_properties=("bioactivity_properties", "admet_ai"),
            ),
            ["bioactivity_properties", "admet_ai"],
        )
        self.assertEqual(self._gate_bioactivity_properties({}, bioactivity_properties=("deeppk", "bioactivity_properties")), ["deeppk", "bioactivity_properties", "admet_ai"])
        # Any other name selects no step (T250): it is gated as listed and nothing is added for it.
        self.assertEqual(self._gate_bioactivity_properties({}, bioactivity_properties=("admet_ai",)), ["admet_ai"])
        self.assertEqual(self._gate_bioactivity_properties({"deeppk": {"enabled": "true"}}, bioactivity_properties=("admet_ai",)), ["admet_ai"])

    def test_a_config_that_does_not_run_bioactivity_properties_gates_nothing_of_it(self):
        for settings in ({}, {"deeppk": {"enabled": "true"}}, {"deeppk": {"enabled": True}}):
            with self.subTest(settings=settings):
                self.assertEqual(self._gate_bioactivity_properties(settings, bioactivity_properties=()), [])


class TestChamoisOptIn(unittest.TestCase):
    """T101 (decision 15): CHAMOIS runs only with `chemical_classification.chamois.enabled: true`, and the `onstart`
    gate verifies it only then (the composite `chemical_classification` gate stays as it was when it is off)."""

    NO_OTHER_STEPS = {
        "bgc_mining": [],
        "chemical_structure": [],
        "chemical_classification": ["chemical_classification"],
        "bioactivity_properties": [],
    }

    @staticmethod
    def _chemical_classification_gate(config: dict) -> list[str]:
        with mock.patch("funsuite_bgc_np.setup_tools.preflight_check_tools") as preflight, mock.patch(
            "funsuite_bgc_np.setup_tools.ensure_tools_ready_with"
        ), mock.patch("funsuite_bgc_np.setup_tools.chemical_structure_python", return_value=Path("/envs/py")):
            _run_onstart(config)
        return preflight.call_args.kwargs["tools"]["chemical_classification"]

    def test_both_shipped_configs_leave_chamois_off(self):
        self.assertIsNotNone(yaml, "PyYAML is needed to read the config files")
        for path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            chamois = yaml.safe_load(path.read_text(encoding="utf-8"))["chemical_classification"]["chamois"]
            self.assertIs(chamois["enabled"], False, path)
        prod = (REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("OPT-IN", prod)
        self.assertNotIn("--skip-chamois", prod)

    def test_the_gate_leaves_chamois_out_unless_it_is_enabled(self):
        for chemical_classification in (None, {}, {"chamois": {}}, {"chamois": {"enabled": False}}, {"chamois": {"enabled": None}},
                      {"chamois": {"enabled": "no"}}, {"chamois": {"enabled": 1}}):
            with self.subTest(chemical_classification=chemical_classification):
                config = {"tools": self.NO_OTHER_STEPS, **({"chemical_classification": chemical_classification} if chemical_classification is not None else {})}
                # Chemical Classification without CHAMOIS: what the composite `chemical_classification` gate covered (T118 lists its tools).
                self.assertEqual(self._chemical_classification_gate(config), ["npclassifier", "classyfire"])

    def test_the_composite_classify_gate_holds_no_chamois(self):
        from funsuite_bgc_np.setup_tools import required_tools_for_step

        self.assertEqual(required_tools_for_step("chemical_classification"), ["npclassifier", "classyfire"])

    def test_the_gate_adds_chamois_when_it_is_enabled(self):
        for enabled in (True, "true", "yes"):
            with self.subTest(enabled=enabled):
                gated = self._chemical_classification_gate(
                    {"tools": self.NO_OTHER_STEPS, "chemical_classification": {"chamois": {"enabled": enabled}}}
                )
                self.assertEqual(gated, ["npclassifier", "classyfire", "chamois"])

    def test_the_production_config_gates_no_chamois(self):
        self.assertIsNotNone(yaml)
        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        gated = self._chemical_classification_gate(
            {**config, "tools": {**config["tools"], "bgc_mining": [], "chemical_structure": [], "bioactivity_properties": []}}
        )
        self.assertNotIn("chamois", gated)

    def test_the_rule_and_snakefile_describe_the_opt_in(self):
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        rule = (REPO_ROOT / "workflow" / "rules" / "chemical_classification.smk").read_text(encoding="utf-8")
        for text in (snakefile, rule):
            self.assertNotIn("skip-chamois", text)
        self.assertIn("chemical_classification_options_from_config", snakefile)  # one function reads the flag (T118)


class TestBgcMacOptIn(unittest.TestCase):
    """T455 (decision 55): BGC-MAC runs only with `chemical_classification.bgc_mac.enabled: true`, and the `onstart` gate
    verifies it only then."""

    def test_both_shipped_configs_leave_bgc_mac_off(self):
        self.assertIsNotNone(yaml, "PyYAML is needed to read the config files")
        for path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            section = yaml.safe_load(path.read_text(encoding="utf-8"))["chemical_classification"]["bgc_mac"]
            self.assertIs(section["enabled"], False, path)
        prod = (REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("OPT-IN", prod)
        self.assertIn("6 times", prod)  # the measured correctness is stated beside the switch
        self.assertNotIn("--skip-bgc-mac", prod)

    def test_the_gate_adds_bgc_mac_only_when_it_is_enabled(self):
        for enabled, expected in ((True, True), ("true", True), ("yes", True), (False, False), (None, False), ("no", False), (1, False)):
            with self.subTest(enabled=enabled):
                gated = TestChamoisOptIn._chemical_classification_gate(
                    {"tools": TestChamoisOptIn.NO_OTHER_STEPS, "chemical_classification": {"bgc_mac": {"enabled": enabled}}}
                )
                self.assertEqual("bgc_mac_map" in gated, expected)

    def test_the_rule_and_snakefile_describe_the_opt_in(self):
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        rule = (REPO_ROOT / "workflow" / "rules" / "chemical_classification.smk").read_text(encoding="utf-8")
        for text in (snakefile, rule):
            self.assertNotIn("skip-bgc-mac", text)
        self.assertIn("bgc_mac.enabled", snakefile)


def _gate(
    config: dict, variables: tuple[str, ...] = ("FUNSUITE_MEME_DIR", "FUNSUITE_MIBIG_DIR"), probe=None
) -> dict:
    """Run the real `onstart:` body against ``config`` and return what it handed the gate (T118).

    ``preflight_check_tools`` is a stand-in that records the ``tools`` it was given and the value of
    each of ``variables`` *at that moment*, which is what the real gate would read (``probe``, when
    given, is called then too and its answer kept as ``seen["probe"]``); the Chemical Structure probe, the SMIPS
    and icsBGC-scan-only preparations are stand-ins as well. The environment is restored.
    """
    seen: dict = {}

    def record(**kwargs):
        seen["tools"] = {step: list(tools) for step, tools in kwargs["tools"].items()}
        seen["tool_settings"] = kwargs.get("tool_settings")
        seen["antismash_annotation_profile"] = kwargs.get("antismash_annotation_profile")
        seen["env"] = {variable: os.environ.get(variable) for variable in variables}
        seen["probe"] = probe() if probe is not None else None

    with (
        mock.patch.dict(os.environ),
        mock.patch("funsuite_bgc_np.setup_tools.preflight_check_tools", side_effect=record),
        mock.patch("funsuite_bgc_np.setup_tools.ensure_tools_ready_with") as chemical_structure_probe,
        mock.patch("funsuite_bgc_np.setup_tools.chemical_structure_python", return_value=Path("/envs/py")),
        mock.patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as scan_only,
        mock.patch("funsuite_bgc_np.cassis.prepare_smips") as smips,
        mock.patch("funsuite_bgc_np.interproscan.prepare_interproscan") as interproscan,
    ):
        _run_onstart(config)
    seen["chemical_structure_probe"] = [call.args[1] for call in chemical_structure_probe.call_args_list]
    seen["icsbgc_scan_only"] = scan_only.call_count
    seen["smips"] = [call.kwargs for call in smips.call_args_list]
    seen["interproscan"] = [call.kwargs for call in interproscan.call_args_list]
    return seen


def _no_bgc_mining(**tools: list[str]) -> dict:
    """A `tools:` section with every step empty unless named."""
    return {
        "bgc_mining": [],
        "bgc_annotate": [],
        "chemical_structure": [],
        "chemical_classification": [],
        "bioactivity_properties": [],
        **tools,
    }


class TestOnstartBgcAnnotateGate(unittest.TestCase):
    """T265: the gate verifies the tools of the annotators `tools.bgc_annotate` lists, read by the function the
    command asks (`required_tools_for_step("bgc_annotate", annotators=...)`), in the environment Snakemake runs in."""

    def test_an_empty_list_verifies_nothing(self):
        self.assertEqual(_gate({"tools": _no_bgc_mining()})["tools"]["bgc_annotate"], [])

    def test_with_no_list_the_defaults_whose_bgc_mining_input_runs_are_verified(self):
        """With no `tools.bgc_annotate`, the default annotators whose BGC Mining input runs are asked: since decision
        41 (T316) interproscan_ingest needs none, so InterProScan and SMIPS are verified whatever BGC Mining lists."""
        from funsuite_bgc_np.setup_tools import required_tools_for_step

        seen = _gate({"tools": {"bgc_mining": []}})["tools"]["bgc_annotate"]
        defaults = [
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
            "effector_predict",
            "funvfpred",
            "self_resistance",
        ]
        # no host declared (`unknown`, the default): the two host-gated classifiers record themselves not requested, so their files are not demanded (T683)
        self.assertEqual(seen, required_tools_for_step("bgc_annotate", annotators=defaults, host_context="unknown"))
        self.assertNotIn("effectorp", seen)
        self.assertNotIn("funvfpred", seen)
        self.assertIn("interproscan", seen)
        self.assertIn("smips", seen)

    def test_the_listed_annotators_tools_are_handed_to_the_gate(self):
        with mock.patch(
            "funsuite_bgc_np.bgc_annotate.annotator.annotator_tools", return_value=["diamond"]
        ) as tools_of:
            seen = _gate({"tools": _no_bgc_mining(bgc_annotate=["reference_homology"])})
        tools_of.assert_called_once_with(["reference_homology"], None, "unknown")  # the input kind (T701): a genome; the host context (T683): none declared
        self.assertEqual(seen["tools"]["bgc_annotate"], ["diamond"])

    def test_the_gate_verifies_busco_for_a_step_0_run_as_for_a_genome(self):
        """`gene_prediction.enabled` decides the input kind of the whole run, which Snakemake cannot read from a report at `onstart` (T701), and since T698 (the user's narrowing of
        T689 D5, 2026-11-06) the two-allele test searches a Gene Prediction element's own proteins, so the gate asks the same tools for both inputs."""
        listed = _no_bgc_mining(bgc_annotate=["self_resistance", "reference_homology"])
        genome = _gate({"tools": listed})["tools"]["bgc_annotate"]
        self.assertIn("busco_lineages", genome)
        with mock.patch("funsuite_bgc_np.starfish.verify_starfish_dependencies"):  # Gene Prediction verifies starfish's db/ files in the same block
            step_0 = _gate({"tools": listed, "gene_prediction": {"enabled": True}})["tools"]["bgc_annotate"]
        self.assertEqual(genome, step_0)
        self.assertIn("busco_lineages", step_0)
        self.assertIn("taxdump", step_0)
        with mock.patch("funsuite_bgc_np.bgc_annotate.annotator.annotator_tools", return_value=[]) as tools_of, mock.patch(
            "funsuite_bgc_np.starfish.verify_starfish_dependencies"
        ):
            _gate({"tools": listed, "gene_prediction": {"enabled": True}})
        tools_of.assert_called_once_with(["self_resistance", "reference_homology"], "gene_prediction", "unknown")

    def test_the_gate_asks_for_a_host_gated_classifier_only_under_a_host_that_runs_it(self):
        """T683 (decision 79), T831: `bgc_annotate.host_context` is the sample's host for the whole run; EffectorP and LOCALIZER (plant, both) and FunVFPred (animal, both)
        record themselves not requested under any other host, so a run that declares none (the curated-Starship batch) needs none of the three installed."""
        listed = _no_bgc_mining(bgc_annotate=["effector_predict", "host_localization", "funvfpred", "reference_homology"])
        seen = {
            host: [tool for tool in _gate({"tools": listed, **({} if host is None else {"bgc_annotate": {"host_context": host}})})["tools"]["bgc_annotate"] if tool in ("effectorp", "localizer", "funvfpred")]
            for host in (None, "unknown", "plant", "animal", "both")
        }
        self.assertEqual(
            seen,
            {None: [], "unknown": [], "plant": ["effectorp", "localizer"], "animal": ["funvfpred"], "both": ["effectorp", "localizer", "funvfpred"]},
        )
        with mock.patch("funsuite_bgc_np.bgc_annotate.annotator.annotator_tools", return_value=[]) as tools_of:
            _gate({"tools": listed, "bgc_annotate": {"host_context": "animal"}})
        tools_of.assert_called_once_with(["effector_predict", "host_localization", "funvfpred", "reference_homology"], None, "animal")


class TestOnstartAntismashProfile(unittest.TestCase):
    """T258: the gate verifies antiSMASH for the `antismash.annotation_profile` its rule passes, so the MEME Suite of
    antiSMASH's CASSIS is verified for `full` (the default) and not for a profile that runs no CASSIS."""

    def test_the_configured_profile_is_handed_to_the_gate(self):
        tools = _no_bgc_mining(bgc_mining=["antismash"])
        self.assertIsNone(_gate({"tools": tools})["antismash_annotation_profile"])
        for profile in ("full", "comprehensive", "standard", "minimal"):
            seen = _gate({"tools": tools, "antismash": {"annotation_profile": profile}})
            self.assertEqual(seen["antismash_annotation_profile"], profile)

    def test_the_shipped_config_runs_the_full_profile(self):
        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        self.assertEqual(config["antismash"]["annotation_profile"], "full")
        self.assertEqual(_gate({"tools": _no_bgc_mining(bgc_mining=["antismash"]), "antismash": config["antismash"]})["antismash_annotation_profile"], "full")

    def test_preflight_check_tools_verifies_antismash_for_that_profile(self):
        from funsuite_bgc_np.setup_tools import preflight_check_tools

        with mock.patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as ensure:
            preflight_check_tools(tools={"bgc_mining": ["antismash", "fbgm"]}, antismash_annotation_profile="comprehensive")
        ensure.assert_any_call("antismash", reporter=None, auto_download=False, annotation_profile="comprehensive")
        ensure.assert_any_call("fbgm", reporter=None, auto_download=False)


class TestOnstartConsolidationSearches(unittest.TestCase):
    """T118 (19): consolidation makes the MIBiG DIAMOND search and BiG-SCAPE itself, so the gate
    verifies both whenever `consolidate` is listed, unless the rule is told to skip them."""

    @staticmethod
    def _bgc_mining(config: dict) -> list[str]:
        return _gate(config)["tools"]["bgc_mining"]

    def test_a_consolidate_only_config_gates_both_searches(self):
        gated = self._bgc_mining({"tools": _no_bgc_mining(bgc_mining=["consolidate"])})
        self.assertEqual(sorted(gated), ["bigscape", "consolidate", "mibig_blast"])

    def test_the_alias_spelling_gates_them_too(self):
        gated = self._bgc_mining({"tools": _no_bgc_mining(bgc_mining=["consolidation"])})
        self.assertEqual(sorted(gated), ["bigscape", "consolidation", "mibig_blast"])

    def test_the_skip_flags_the_rule_passes_leave_the_search_out(self):
        for skips, expected in (
            ({"skip_mibig_blast": True}, ["bigscape"]),
            ({"skip_bigscape": True}, ["mibig_blast"]),
            ({"skip_mibig_blast": True, "skip_bigscape": True}, []),
            ({"skip_mibig_blast": False, "skip_bigscape": False}, ["bigscape", "mibig_blast"]),
            ({"skip_corefinder": True}, ["bigscape", "mibig_blast"]),  # no CoreFinder run inside the rule
        ):
            with self.subTest(skips=skips):
                gated = self._bgc_mining({"tools": _no_bgc_mining(bgc_mining=["consolidate"]), "consolidation": skips})
                self.assertEqual(sorted(set(gated) - {"consolidate"}), expected)

    def test_a_search_that_is_listed_stays_gated_when_the_consolidation_skips_it(self):
        """`mibig_blast` in tools.bgc_mining also runs its own rule: that is gated by its own entry."""
        gated = self._bgc_mining(
            {
                "tools": _no_bgc_mining(bgc_mining=["mibig_blast", "consolidate"]),
                "consolidation": {"skip_mibig_blast": True, "skip_bigscape": True},
            }
        )
        self.assertEqual(sorted(gated), ["consolidate", "mibig_blast"])

    def test_without_consolidate_nothing_is_added(self):
        for bgc_mining in (["antismash"], ["antismash", "funbgcex"], []):
            with self.subTest(bgc_mining=bgc_mining):
                self.assertEqual(self._bgc_mining({"tools": _no_bgc_mining(bgc_mining=bgc_mining)}), bgc_mining)

    def test_corefinder_is_never_added_by_the_consolidation(self):
        """The rule never passes --run-corefinder (the corefinder_annotation rule runs it)."""
        for consolidation in ({}, {"skip_corefinder": False}, {"skip_corefinder": True}):
            with self.subTest(consolidation=consolidation):
                gated = self._bgc_mining({"tools": _no_bgc_mining(bgc_mining=["consolidate"]), "consolidation": consolidation})
                self.assertNotIn("corefinder", gated)

    def test_the_database_dir_reaches_the_gate_as_the_variable_the_search_reads(self):
        config = {"tools": _no_bgc_mining(bgc_mining=["consolidate"]), "mibig_blast": {"database_dir": "/data/kcb"}}
        seen = _gate(config)
        self.assertIn("mibig_blast", seen["tools"]["bgc_mining"])
        self.assertEqual(seen["env"]["FUNSUITE_MIBIG_DIR"], str(Path("/data/kcb").resolve()))

    def test_the_shipped_default_config_gates_exactly_what_it_lists(self):
        """Nothing is newly demanded of the default run: both searches are already in its list, and
        the opt-in tools (Deep-PK, CHAMOIS, BGC-MAC since decision 55) stay out of the default gate."""
        self.assertIsNotNone(yaml, "PyYAML is needed to read the config files")
        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        seen = _gate(config)
        # InterProScan and SMIPS are no BGC Mining tools since decision 41 (T316): nothing prepares a genome-wide run,
        # and the BGC Annotate gate verifies both, because interproscan_ingest (a default annotator) runs them.
        self.assertFalse({"interproscan", "smips"} & set(config["tools"]["bgc_mining"]))
        self.assertEqual(seen["tools"]["bgc_mining"], config["tools"]["bgc_mining"])
        self.assertEqual(seen["interproscan"], [])
        self.assertEqual(seen["smips"], [])
        self.assertIn("interproscan_ingest", config["tools"]["bgc_annotate"])
        self.assertLessEqual({"interproscan", "smips"}, set(seen["tools"]["bgc_annotate"]))
        self.assertEqual(seen["tools"]["chemical_classification"], ["npclassifier", "classyfire"])
        self.assertEqual(seen["tools"]["bioactivity_properties"], ["bioactivity_properties", "admet_ai"])
        self.assertEqual(seen["chemical_structure_probe"], [["stachelhaus_nn", "paras", "raichu", "bgc_mac_map"]])  # PARAS: on by default (T453)
        self.assertIsNone(seen["env"]["FUNSUITE_MEME_DIR"])  # no meme_bin_dir configured: nothing exported

    def test_the_integration_config_gates_what_it_lists(self):
        config = yaml.safe_load(
            (REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml").read_text(encoding="utf-8")
        )
        # icsbgc runs as the anchor scan alone there (`skip_cassis`): it is prepared apart, not gated
        self.assertTrue(config["icsbgc"]["skip_cassis"])
        listed = [tool for tool in config["tools"]["bgc_mining"] if tool != "icsbgc"]
        seen = _gate(config)
        self.assertEqual(seen["tools"]["bgc_mining"], listed)
        # decision 41 (T316): no genome-wide run is prepared; BGC Annotate's gate verifies InterProScan and SMIPS
        self.assertEqual(seen["interproscan"], [])
        self.assertEqual(seen["smips"], [])
        self.assertLessEqual({"interproscan", "smips"}, set(seen["tools"]["bgc_annotate"]))


class TestOnstartMemeDirectory(unittest.TestCase):
    """T118 (20): the gate verifies the MEME directory the cassis/icsbgc job will use, exactly as
    `funsuite cassis|icsbgc --meme-bin-dir` exports it (`_apply_meme_bin_dir`)."""

    @staticmethod
    def _config(bgc_mining: list[str], **sections: dict) -> dict:
        return {"tools": _no_bgc_mining(bgc_mining=bgc_mining), **sections}

    def _meme_dir(self, config: dict) -> str | None:
        return _gate(config)["env"]["FUNSUITE_MEME_DIR"]

    def test_the_configured_directory_is_what_the_gate_reads(self):
        for tool in ("cassis", "icsbgc"):
            with self.subTest(tool=tool):
                config = self._config([tool], **{tool: {"meme_bin_dir": "/opt/meme/bin", "anchors": ["A"]}})
                self.assertEqual(self._meme_dir(config), str(Path("/opt/meme/bin").resolve()))

    def test_it_is_resolved_as_the_cli_resolves_its_flag(self):
        from funsuite_bgc_np import cli

        config = self._config(["icsbgc"], icsbgc={"meme_bin_dir": "~/envs/funsuite-meme/bin"})
        with mock.patch.dict(os.environ):
            cli._apply_meme_bin_dir("~/envs/funsuite-meme/bin")
            from_the_cli = os.environ["FUNSUITE_MEME_DIR"]
        self.assertEqual(self._meme_dir(config), from_the_cli)
        self.assertNotIn("~", from_the_cli)

    def test_an_empty_key_leaves_the_stored_variable_alone(self):
        config = self._config(["cassis", "icsbgc"], cassis={"meme_bin_dir": "", "anchors": ["A"]}, icsbgc={})
        with mock.patch.dict(os.environ, {"FUNSUITE_MEME_DIR": "/stored/bin"}):
            self.assertEqual(self._meme_dir(config), "/stored/bin")

    def test_only_the_tools_that_run_cassis_pl_count(self):
        # icsbgc not listed: its key is not the gate's business
        config = self._config(["cassis"], cassis={"anchors": ["A"]}, icsbgc={"meme_bin_dir": "/elsewhere/bin"})
        self.assertIsNone(self._meme_dir(config))
        # icsbgc with skip_cassis needs no MEME (and never reaches the gate): a wrong key is ignored
        config = self._config(["icsbgc"], icsbgc={"skip_cassis": True, "meme_bin_dir": "/nonexistent/bin"})
        seen = _gate(config)
        self.assertIsNone(seen["env"]["FUNSUITE_MEME_DIR"])
        self.assertEqual(seen["icsbgc_scan_only"], 1)
        self.assertNotIn("icsbgc", seen["tools"]["bgc_mining"])

    def test_two_different_directories_are_refused_naming_both(self):
        config = self._config(
            ["cassis", "icsbgc"],
            cassis={"meme_bin_dir": "/a/meme/bin", "anchors": ["A"]},
            icsbgc={"meme_bin_dir": "/b/meme/bin"},
        )
        with self.assertRaises(RuntimeError) as ctx:
            _gate(config)
        message = str(ctx.exception)
        for expected in ("cassis.meme_bin_dir (/a/meme/bin)", "icsbgc.meme_bin_dir (/b/meme/bin)", "same bin/"):
            self.assertIn(expected, message)

    def test_the_same_directory_twice_is_one_directory(self):
        config = self._config(
            ["cassis", "icsbgc"],
            cassis={"meme_bin_dir": "/a/meme/bin", "anchors": ["A"]},
            icsbgc={"meme_bin_dir": "/a/meme/../meme/bin"},
        )
        self.assertEqual(self._meme_dir(config), str(Path("/a/meme/bin").resolve()))

    def test_a_working_config_that_the_gate_used_to_refuse_now_passes(self):
        """MEME only at `cassis.meme_bin_dir`, not on PATH or in FUNSUITE_MEME_DIR: the gate looks
        where the job does (before, it looked at the variable and PATH only and refused)."""
        from funsuite_bgc_np.cassis import find_meme_binaries

        def meme_found() -> bool:  # what the cassis health check asks, at the moment the gate runs
            return all(find_meme_binaries().values())

        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            for name in ("meme", "fimo"):
                (bin_dir / name).write_text("#!/bin/sh\n")
                (bin_dir / name).chmod(0o755)
            nowhere = Path(tmp) / "empty"  # a PATH that holds no MEME, whatever this host has installed
            nowhere.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(nowhere)}):
                os.environ.pop("FUNSUITE_MEME_DIR", None)
                configured = self._config(["cassis"], cassis={"meme_bin_dir": str(bin_dir), "anchors": ["A"]})
                self.assertTrue(_gate(configured, probe=meme_found)["probe"])
                unconfigured = self._config(["cassis"], cassis={"anchors": ["A"]})
                self.assertFalse(_gate(unconfigured, probe=meme_found)["probe"])  # the same host, no key

    def test_gate_meme_bin_dir_ignores_blank_values(self):
        from funsuite_bgc_np.cassis import gate_meme_bin_dir

        self.assertIsNone(gate_meme_bin_dir({}))
        self.assertIsNone(gate_meme_bin_dir({"cassis.meme_bin_dir": None, "icsbgc.meme_bin_dir": "  "}))
        self.assertEqual(
            gate_meme_bin_dir({"cassis.meme_bin_dir": "", "icsbgc.meme_bin_dir": "/x/bin"}), Path("/x/bin").resolve()
        )


class TestOnstartChemicalClassificationFlags(unittest.TestCase):
    """T118 (22): the Chemical Classification gate verifies the services the rule will use (`--skip-npclassifier`,
    `--skip-classyfire`, `--chamois`, `--bgc-mac`), read by one function, and a test keeps it equal to the strategy."""

    #: Chemical Classification settings as a config can spell them, including the values that are not a literal false/true.
    SETTINGS = [
        {},
        {"npclassifier": {"enabled": False}},
        {"npclassifier": {"enabled": True}},
        {"npclassifier": {"enabled": None}},
        {"npclassifier": {"enabled": "false"}},  # only a literal false skips (the strategy's test)
        {"npclassifier": None},
        {"classyfire": {"enabled": False}},
        {"classyfire": {"enabled": "no"}},
        {"classyfire": {"submit_queries": False}},
        {"npclassifier": {"enabled": False}, "classyfire": {"enabled": False}},
        {"chemical_classification": {"chamois": {"enabled": True}}},
        {"chemical_classification": {"chamois": {"enabled": "yes"}}},
        {"chemical_classification": {"chamois": {"enabled": "off"}}},
        {"chemical_classification": {"chamois": {"enabled": 1}}},
        {"chemical_classification": {"chamois": None}},
        {"chemical_classification": None},
        {"chemical_classification": {"bgc_mac": {"enabled": True}}},
        {"chemical_classification": {"bgc_mac": {"enabled": "yes"}}},
        {"chemical_classification": {"bgc_mac": {"enabled": "off"}}},
        {"chemical_classification": {"bgc_mac": {"enabled": 1}}},
        {"chemical_classification": {"bgc_mac": None}},
        {
            "npclassifier": {"enabled": False},
            "classyfire": {"enabled": False},
            "chemical_classification": {"chamois": {"enabled": "1"}, "bgc_mac": {"enabled": "true"}},
        },
    ]

    @staticmethod
    def _flags_the_strategy_passes(settings: dict) -> dict:
        """What `funsuite chemical-classification` is given for ``settings``: the strategy run with the params the rule builds."""
        strat = StrategyFactory.get_classification_strategy("bgc_mac")
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append(cmd) or 0
        ):
            strat.classify(
                Path("s.json"),
                Path(tmp) / "c.json",
                Path(tmp) / "c.tsv",
                config={  # the rule's params (chemical_classification.smk) and run_chemical_classification.py
                    "npclassifier": dict(settings.get("npclassifier", {}) or {}),
                    "classyfire": dict(settings.get("classyfire", {}) or {}),
                    "chamois": dict((settings.get("chemical_classification") or {}).get("chamois", {}) or {}),
                    "bgc_mac": dict((settings.get("chemical_classification") or {}).get("bgc_mac", {}) or {}),
                },
            )
        (command,) = calls
        return {
            "skip_npclassifier": "--skip-npclassifier" in command,
            "skip_classyfire": "--skip-classyfire" in command,
            "chamois": "--chamois" in command,
            "bgc_mac": "--bgc-mac" in command,
        }

    def test_the_gate_reads_the_flags_the_strategy_passes(self):
        from funsuite_bgc_np.setup_tools import required_tools_for_step, chemical_classification_options_from_config

        for settings in self.SETTINGS:
            with self.subTest(settings=settings):
                flags = self._flags_the_strategy_passes(settings)
                self.assertEqual(chemical_classification_options_from_config(settings), flags)
                gated = _gate({"tools": _no_bgc_mining(chemical_classification=["chemical_classification"]), **settings})["tools"]["chemical_classification"]
                self.assertEqual(gated, required_tools_for_step("chemical_classification", **flags))

    def test_every_skip_flag_the_strategy_can_pass_is_one_the_gate_reads(self):
        """A new `--skip-*` in the strategy (or an option `required_tools_for_step("chemical_classification")` learns) that the
        gate does not read fails here, instead of the gate checking a service the run does not use."""
        from funsuite_bgc_np.setup_tools import chemical_classification_options_from_config

        source = (SCRIPTS_DIR / "strategies" / "classification_strategies.py").read_text(encoding="utf-8")
        skip_flags = set(re.findall(r'"--skip-([a-z-]+)"', source))
        self.assertEqual(skip_flags, {"npclassifier", "classyfire"})
        gate_options = set(chemical_classification_options_from_config({}))
        self.assertEqual({flag.replace("-", "_") for flag in skip_flags} | {"chamois", "bgc_mac"}, {o.replace("skip_", "") for o in gate_options})
        from adapters.chamois import CHAMOIS_ENABLE_FLAG

        self.assertEqual(CHAMOIS_ENABLE_FLAG, "--chamois")

    def test_the_rule_hands_the_strategy_the_sections_the_gate_reads(self):
        rule = (RULES_DIR / "chemical_classification.smk").read_text(encoding="utf-8")
        rule = re.sub(r"\s+", "", rule)  # snakefmt may wrap a call over several lines
        for expected in (
            'config.get("npclassifier",{})',
            'config.get("classyfire",{})',
            'config.get("chemical_classification",{}).get("chamois",{})',
            'config.get("chemical_classification",{}).get("bgc_mac",{})',
        ):
            self.assertIn(expected, rule)

    def test_the_chamois_spelling_is_the_adapters(self):
        from adapters.chamois import chamois_enabled
        from funsuite_bgc_np.setup_tools import chemical_classification_options_from_config

        for value in (True, False, None, 0, 1, "true", " TRUE ", "yes", "on", "1", "no", "off", "0", "", [], "enabled"):
            with self.subTest(value=value):
                self.assertEqual(
                    chemical_classification_options_from_config({"chemical_classification": {"chamois": {"enabled": value}}})["chamois"],
                    chamois_enabled({"enabled": value}),
                )

    def test_the_bgc_mac_spelling_is_the_adapters(self):
        from adapters.bgc_mac_map import bgc_mac_enabled
        from funsuite_bgc_np.setup_tools import chemical_classification_options_from_config

        for value in (True, False, None, 0, 1, "true", " TRUE ", "yes", "on", "1", "no", "off", "0", "", [], "enabled"):
            with self.subTest(value=value):
                self.assertEqual(
                    chemical_classification_options_from_config({"chemical_classification": {"bgc_mac": {"enabled": value}}})["bgc_mac"],
                    bgc_mac_enabled({"enabled": value}),
                )

    def test_a_disabled_service_is_not_gated_and_the_others_still_are(self):
        steps = lambda **settings: _gate({"tools": _no_bgc_mining(chemical_classification=["chemical_classification"]), **settings})["tools"]["chemical_classification"]  # noqa: E731
        self.assertEqual(steps(), ["npclassifier", "classyfire"])
        self.assertEqual(steps(classyfire={"enabled": False}), ["npclassifier"])
        self.assertEqual(steps(npclassifier={"enabled": False}), ["classyfire"])
        self.assertEqual(steps(npclassifier={"enabled": False}, classyfire={"enabled": False}), [])
        self.assertEqual(
            steps(classyfire={"enabled": False}, chemical_classification={"chamois": {"enabled": True}}),
            ["npclassifier", "chamois"],
        )
        # BGC-MAC is opt-in (decision 55, T455): gated only when `chemical_classification.bgc_mac.enabled` is true.
        self.assertEqual(
            steps(chemical_classification={"bgc_mac": {"enabled": True}}), ["bgc_mac_map", "npclassifier", "classyfire"]
        )
        self.assertEqual(
            steps(classyfire={"enabled": False}, chemical_classification={"bgc_mac": {"enabled": "true"}, "chamois": {"enabled": True}}),
            ["bgc_mac_map", "npclassifier", "chamois"],
        )

    def test_a_chemical_classification_target_that_is_not_classify_adds_nothing(self):
        self.assertEqual(_gate({"tools": _no_bgc_mining(chemical_classification=[])})["tools"]["chemical_classification"], [])

    def test_a_disabled_classyfire_fails_no_run_on_its_own_check(self):
        """With ClassyFire off the gate never calls its health check, so a broken ClassyFire setup
        (the case that used to stop a run that would not have used the service) no longer does."""
        checked: list[str] = []

        def health(name, **kwargs):
            checked.append(name)
            return {"ready": name != "classyfire", "errors": ["ClassyFire cache directory is not writable"]}

        for enabled, refused in ((True, True), (False, False)):
            checked.clear()
            with (
                mock.patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
                mock.patch("funsuite_bgc_np.setup_tools.ensure_tools_ready_with"),
                mock.patch("funsuite_bgc_np.setup_tools.chemical_structure_python", return_value=Path("/envs/py")),
            ):
                config = {"tools": _no_bgc_mining(chemical_classification=["chemical_classification"]), "classyfire": {"enabled": enabled}}
                with mock.patch.dict(os.environ):
                    try:
                        _run_onstart(config)
                        stopped = False
                    except RuntimeError as exc:
                        stopped = "ClassyFire cache directory" in str(exc)
            self.assertEqual(stopped, refused, enabled)
            self.assertEqual("classyfire" in checked, enabled)


class TestCorefinderNeedsAntismash(unittest.TestCase):
    """T118 (23): `corefinder` in tools.bgc_mining without `antismash` fails inside its job (it reads
    `results/<sample>/antismash`), so the workflow stops when it is parsed, a dry run included."""

    @staticmethod
    def _parse(bgc_mining: list[str] | None):
        config = {} if bgc_mining is None else {"tools": {"bgc_mining": bgc_mining}}
        return _load_bgc_mining_input_functions(config)

    def test_corefinder_without_antismash_is_refused_naming_both(self):
        for bgc_mining in (
            ["funbgcex", "corefinder", "consolidate"],  # the end-to-end run that failed inside the job
            ["corefinder"],
            ["fbgm", "icsbgc", "corefinder", "mibig_blast", "bigscape", "consolidate"],
        ):
            with self.subTest(bgc_mining=bgc_mining), self.assertRaises(_FakeWorkflowError) as ctx:
                self._parse(bgc_mining)
            message = str(ctx.exception)
            self.assertIn("corefinder reads antiSMASH's region GenBank files (results/<sample>/antismash)", message)
            self.assertIn("add antismash to tools.bgc_mining or drop corefinder", message)

    def test_corefinder_with_antismash_and_every_other_list_parses(self):
        for bgc_mining in (
            ["antismash", "corefinder", "consolidate"],
            ["funbgcex", "antismash", "corefinder"],
            ["funbgcex", "consolidate"],  # no corefinder: nothing to check
            [],
            ["antismash"],
        ):
            with self.subTest(bgc_mining=bgc_mining):
                self._parse(bgc_mining)
        self._parse(None)  # no `tools:` section: the workflow's own default list

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_the_shipped_configs_parse_unchanged(self):
        for config_path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            with self.subTest(config=str(config_path.relative_to(REPO_ROOT))):
                config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
                self.assertIn("corefinder", config["tools"]["bgc_mining"])
                self.assertIn("antismash", config["tools"]["bgc_mining"])
                _load_bgc_mining_input_functions(config)

    def test_the_check_is_part_of_the_parsed_workflow_and_the_rule_still_reads_the_mining_dirs(self):
        text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        self.assertIn("_check_corefinder_reads_antismash()", text)
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["corefinder_annotation"]
        self.assertIn("get_primary_mining_dirs", block)  # not widened to antiSMASH: that would add a tool unasked


class TestMasprWrapperWiring(unittest.TestCase):
    """T37: every flag the adapter and the strategy emit must exist in the funsuite CLI."""

    @staticmethod
    def _cli_options(command):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        return {
            option
            for action in sub.choices[command]._actions
            for option in action.option_strings
        }

    def test_maspr_adapter_command(self):
        """The adapter shells out to `funsuite maspr` with every config key as a real CLI option."""
        adapter = ToolAdapterFactory.get_adapter("maspr")
        self.assertEqual(adapter.name, "maspr")
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            out = adapter.run(
                Path("results/s1/consolidated/fungi_bgc_consolidated.json"),
                Path("results/s1/chemical_structure"),
                config={
                    "k": 4,
                    "flank": 300,
                    "maspr_env": "/envs/funsuite-maspr",
                    "antismash_dir": "results/s1/antismash",
                },
                log_file=Path("logs/s1/maspr.log"),
            )
        cmd = captured["cmd"]
        self.assertEqual(out, Path("results/s1/chemical_structure/maspr_predictions.json"))
        self.assertEqual(cmd[:2], ["funsuite", "maspr"])
        self.assertEqual(cmd[cmd.index("--k") + 1], "4")
        self.assertEqual(cmd[cmd.index("--maspr-flank") + 1], "300")
        self.assertEqual(cmd[cmd.index("--maspr-env") + 1], "/envs/funsuite-maspr")
        self.assertEqual(cmd[cmd.index("--antismash-dir") + 1], "results/s1/antismash")
        self.assertNotIn("--maspr-startup-timeout", cmd)  # no server, nothing to wait for (T190)
        options = self._cli_options("maspr")
        for token in (t for t in cmd if t.startswith("--")):
            self.assertIn(token, options, f"`funsuite maspr` has no option {token}")

    def test_maspr_adapter_forwards_its_time_limit_and_refuses_the_retired_key(self):
        """The driver run is bounded by `timeouts.maspr`; `startup_timeout` (the server's) is refused."""
        adapter = ToolAdapterFactory.get_adapter("maspr", timeout_min=90.0)
        with mock.patch.object(adapter, "_execute_command") as execute:
            adapter.run(Path("in.json"), Path("out"), config={})
        cmd = execute.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--timeout-min") + 1], "90.0")
        with mock.patch.object(adapter, "_execute_command") as execute:
            with self.assertRaises(ValueError) as ctx:
                adapter.run(Path("in.json"), Path("out"), config={"startup_timeout": 1800})
        execute.assert_not_called()
        self.assertIn("startup_timeout was removed: MASPR no longer runs a server", str(ctx.exception))
        self.assertIn("timeouts.maspr", str(ctx.exception))

    def test_maspr_structure_strategy_forwards_every_chemical_structure_config_key(self):
        """`chemical_structure:` keys reach `funsuite chemical-structure --engine maspr` as options it really accepts."""
        strategy = StrategyFactory.get_structure_strategy("maspr")
        captured = {}
        with mock.patch("strategies.base.run_logged_command", side_effect=lambda cmd, **kw: captured.update(cmd=cmd) or 0):
            strategy.predict(
                consolidated_json=Path("results/s1/consolidated/fungi_bgc_consolidated.json"),
                output_json=Path("results/s1/chemical_structure/chemical_structure.json"),
                output_tsv=Path("results/s1/chemical_structure/spec.tsv"),
                config={
                    "maspr_env": "/envs/funsuite-maspr",
                    "maspr_k": 6,
                    "maspr_flank": 400,
                },
            )
        cmd = captured["cmd"]
        self.assertEqual(cmd[:2], ["funsuite", "chemical-structure"])
        self.assertEqual(cmd[cmd.index("--engine") + 1], "maspr")
        self.assertEqual(cmd[cmd.index("--maspr-env") + 1], "/envs/funsuite-maspr")
        self.assertEqual(cmd[cmd.index("--maspr-k") + 1], "6")
        self.assertEqual(cmd[cmd.index("--maspr-flank") + 1], "400")
        self.assertNotIn("--maspr-startup-timeout", cmd)
        options = self._cli_options("chemical-structure")
        for token in (t for t in cmd if t.startswith("--")):
            self.assertIn(token, options, f"`funsuite chemical-structure` has no option {token}")

    def test_the_retired_startup_timeout_is_refused_in_every_workflow_entry_point(self):
        """T190: a `chemical_structure.maspr_startup_timeout` is refused at parse time, by the strategy and the script CLI."""
        with self.assertRaises(_FakeWorkflowError) as ctx:
            _load_bgc_mining_input_functions({"chemical_structure": {"engine": "maspr", "maspr_startup_timeout": 900}})
        message = str(ctx.exception)
        self.assertIn("chemical_structure.maspr_startup_timeout", message)
        self.assertIn("no longer runs a server", message)
        self.assertIn("timeouts.chemical_structure", message)
        _load_bgc_mining_input_functions({"chemical_structure": {"engine": "maspr", "maspr_k": 5}})
        _load_bgc_mining_input_functions({})

        strategy = StrategyFactory.get_structure_strategy("maspr")
        with mock.patch("strategies.base.run_logged_command") as run:
            with self.assertRaises(ValueError) as strategy_error:
                strategy.predict(
                    consolidated_json=Path("in.json"), output_json=Path("o.json"), output_tsv=Path("o.tsv"),
                    config={"maspr_startup_timeout": 900},
                )
        run.assert_not_called()
        self.assertIn("chemical_structure.maspr_startup_timeout was removed: MASPR no longer runs a server", str(strategy_error.exception))
        self.assertIn("timeouts.chemical_structure", str(strategy_error.exception))

    def test_config_yaml_chemical_structure_keys_match_the_strategy(self):
        """Every `chemical_structure.maspr_*` key in config/config.yaml is one the strategy forwards."""
        import yaml

        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        chemical_structure = config["chemical_structure"]
        self.assertEqual(chemical_structure["engine"], "ensemble")
        for key in ("maspr_env", "maspr_k", "maspr_flank"):
            self.assertIn(key, chemical_structure, f"config/config.yaml step2 lacks {key}")
        self.assertNotIn("maspr_startup_timeout", chemical_structure)  # removed in T190
        self.assertEqual(chemical_structure["maspr_k"], 5)
        self.assertEqual(chemical_structure["maspr_flank"], 250)


class TestNPClassifierIsLocalInTheWorkflow(unittest.TestCase):
    """T191: NP-Classifier runs locally; the `npclassifier:` section has one setting (`enabled`) and the
    keys of the removed GNPS2 REST call are refused when the workflow is parsed, by the strategy and by
    the adapter, with the same list the package refuses its CLI flags with."""

    def test_the_retired_keys_are_the_packages_in_every_place_that_lists_them(self):
        from adapters.npclassifier import RETIRED_NPCLASSIFIER_KEYS
        from funsuite_bgc_np.npclassifier import RETIRED_REST_SETTINGS

        self.assertEqual(set(RETIRED_NPCLASSIFIER_KEYS), set(RETIRED_REST_SETTINGS))
        self.assertEqual(
            set(_load_bgc_mining_input_functions({})["RETIRED_NPCLASSIFIER_KEYS"]), set(RETIRED_REST_SETTINGS)
        )

    def test_a_retired_key_stops_the_workflow_when_it_is_parsed(self):
        for key in ("endpoint", "timeout_s", "max_retries", "requests_per_second", "cache_dir"):
            with self.subTest(key=key), self.assertRaises(_FakeWorkflowError) as ctx:
                _load_bgc_mining_input_functions({"npclassifier": {"enabled": True, key: "x"}})
            message = str(ctx.exception)
            self.assertIn(f"npclassifier.{key}", message)
            self.assertIn("funsuite setup --tools npclassifier", message)
            self.assertIn("timeouts.chemical_classification", message)
        _load_bgc_mining_input_functions({"npclassifier": {"enabled": False}})
        _load_bgc_mining_input_functions({"npclassifier": None})
        _load_bgc_mining_input_functions({})

    def test_the_shipped_configs_keep_only_the_enabled_switch(self):
        self.assertIsNotNone(yaml)
        for path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            with self.subTest(path=str(path)):
                section = yaml.safe_load(path.read_text(encoding="utf-8"))["npclassifier"]
                self.assertEqual(set(section), {"enabled"})

    def test_the_rule_declares_the_conda_env_that_only_launches_the_driver(self):
        """The Chemical Classification rule keeps bgc_mac_map.yaml (BGC-MAC, RDKit for the wildcard rule); NP-Classifier's
        own environment is reached through FUNSUITE_NPCLASSIFIER_ENV, which `funsuite setup` stores."""
        rule = (REPO_ROOT / "workflow" / "rules" / "chemical_classification.smk").read_text(encoding="utf-8")
        self.assertIn('"../envs/bgc_mac_map.yaml"', rule)
        self.assertNotIn("npclassifier.yaml", rule)
        from funsuite_bgc_np.setup_tools import SETUP_STEP_BY_TOOL

        step = SETUP_STEP_BY_TOOL["npclassifier"]
        self.assertEqual((step.helpers, step.rule_envs), (("npclassifier",), ("bgc_mac_map.yaml",)))

    def test_the_gate_of_chemical_classification_lists_npclassifier_and_hands_it_no_settings(self):
        gate = _gate({"tools": _no_bgc_mining(chemical_classification=["chemical_classification"])})
        self.assertIn("npclassifier", gate["tools"]["chemical_classification"])
        self.assertNotIn("npclassifier", gate["tool_settings"])
        gate = _gate({"tools": _no_bgc_mining(chemical_classification=["chemical_classification"]), "npclassifier": {"enabled": False}})
        self.assertNotIn("npclassifier", gate["tools"]["chemical_classification"])


class TestMibigBlastWiring(unittest.TestCase):
    """T73: the mibig_blast rule writes only the MIBiG summary and forwards an explicit database dir."""

    def _run_adapter(self, config):
        adapter = ToolAdapterFactory.get_adapter("mibig_blast")
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            out = adapter.run(Path("results/s1"), Path("results/s1/mibig_blast"), config=config, threads=3)
        return out, captured["cmd"]

    def test_adapter_forwards_the_database_dir_as_mibig_dir(self):
        out, cmd = self._run_adapter({"evalue": 1e-10, "database_dir": "/db/antismash"})
        self.assertEqual(out, Path("results/s1/mibig_blast"))
        self.assertEqual(cmd[:3], ["funsuite", "mibig-blast", "results/s1"])
        # the rule's declared output is the summary directory itself, never results/<sample>
        self.assertEqual(cmd[cmd.index("--output-dir") + 1], "results/s1/mibig_blast")
        self.assertEqual(cmd[cmd.index("--cpus") + 1], "3")
        self.assertEqual(cmd[cmd.index("--evalue") + 1], "1e-10")
        self.assertEqual(cmd[cmd.index("--mibig-dir") + 1], "/db/antismash")
        options = TestMasprWrapperWiring._cli_options("mibig-blast")
        for token in (t for t in cmd if t.startswith("--")):
            self.assertIn(token, options, f"`funsuite mibig-blast` has no option {token}")

    def test_empty_database_dir_keeps_the_setup_default(self):
        _out, cmd = self._run_adapter({"evalue": 1e-5, "database_dir": ""})
        self.assertNotIn("--mibig-dir", cmd)
        _out, cmd = self._run_adapter({})
        self.assertNotIn("--mibig-dir", cmd)

    def test_rule_script_forwards_snakemake_params(self):
        """The Params object Snakemake hands the script reaches the adapter as its config."""
        import run_mibig_blast

        try:
            from snakemake.iocontainers import Params
        except ImportError:  # Snakemake 8
            from snakemake.io import Params
        smk = types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample="s1"),
            input=["results/s1/antismash"],
            output=["results/s1/mibig_blast"],
            log=["logs/s1/mibig_blast.log"],
            threads=2,
            params=Params(fromdict={"evalue": 1e-5, "database_dir": "/db/antismash"}),
        )
        adapter = ToolAdapterFactory.get_adapter("mibig_blast")
        with mock.patch.object(ToolAdapterFactory, "get_adapter", return_value=adapter), mock.patch.object(
            adapter, "run"
        ) as run:
            run_mibig_blast.main_snakemake(smk)
        kwargs = run.call_args.kwargs
        self.assertEqual(kwargs["input_path"], Path("results/s1"))
        self.assertEqual(kwargs["output_dir"], Path("results/s1/mibig_blast"))
        # the rule's params, and its declared input directories as `--only` (T148)
        self.assertEqual(kwargs["config"], {"evalue": 1e-5, "database_dir": "/db/antismash", "only": ["antismash"]})

    @staticmethod
    def _rule_command(inputs, sample="s1", params=None):
        """The command `run_mibig_blast.main_snakemake` gives `funsuite`, with the process replaced."""
        import run_mibig_blast

        smk = types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample=sample),
            input=list(inputs),
            output=[f"results/{sample}/mibig_blast"],
            log=[f"logs/{sample}/mibig_blast.log"],
            params={"evalue": None, "database_dir": ""} if params is None else params,
            threads=3,
            config={},
        )
        captured = {}
        adapter = ToolAdapterFactory.get_adapter("mibig_blast")
        with (
            mock.patch.object(run_mibig_blast.ToolAdapterFactory, "get_adapter", return_value=adapter),
            mock.patch.object(
                adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
            ),
        ):
            run_mibig_blast.main_snakemake(smk)
        return captured["cmd"]

    def test_rule_searches_the_directories_it_declares_and_not_the_whole_sample(self):
        """T148: `funsuite mibig-blast results/<sample> --only <declared directories>`; a mining tool
        that is not in `tools.bgc_mining` (its directory left by an earlier run) is not named."""
        from funsuite_bgc_np.cli import build_parser

        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["mibig_blast"]
        self.assertIn("get_primary_mining_dirs", block)
        self.assertNotIn("get_sample_mining_dirs", block)
        # the declared inputs of a sample whose tools.bgc_mining lists antismash and funbgcex only
        ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": ["antismash", "funbgcex", "mibig_blast", "consolidate"]}})
        inputs = ns["get_primary_mining_dirs"](types.SimpleNamespace(sample="s1"))
        self.assertEqual(inputs, ["results/s1/antismash", "results/s1/funbgcex"])

        cmd = self._rule_command(inputs)

        self.assertEqual(cmd[:3], ["funsuite", "mibig-blast", "results/s1"])
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex")
        self.assertNotIn("icsbgc", " ".join(cmd))
        args = build_parser().parse_args(cmd[1:])  # every emitted flag is accepted by the real parser
        self.assertEqual(
            (args.input_path, args.only, args.output_dir), ("results/s1", "antismash,funbgcex", "results/s1/mibig_blast")
        )
        options = TestMasprWrapperWiring._cli_options("mibig-blast")
        for token in (t for t in cmd if t.startswith("--")):
            self.assertIn(token, options, f"`funsuite mibig-blast` has no option {token}")

    def test_rule_scripts_read_the_declared_directories_through_one_helper(self):
        import run_bigscape
        import run_consolidation
        import run_mibig_blast
        from adapters.base import declared_subdirectories

        for script in (run_bigscape, run_consolidation, run_mibig_blast):
            self.assertIs(script.declared_subdirectories, declared_subdirectories, script.__name__)
        with self.assertRaises(ValueError) as ctx:
            self._rule_command(["results/s1/antismash", "results/s2/antismash"])
        self.assertIn("results/s2/antismash", str(ctx.exception))

    def test_standalone_script_takes_only_and_the_adapter_leaves_it_out_when_it_is_not_given(self):
        import run_mibig_blast
        from funsuite_bgc_np.cli import build_parser

        captured = {}
        adapter = ToolAdapterFactory.get_adapter("mibig_blast")

        def run_cli(*argv):
            with (
                mock.patch.object(sys, "argv", ["run_mibig_blast.py", "results/s1", "out", *argv]),
                mock.patch.object(run_mibig_blast.ToolAdapterFactory, "get_adapter", return_value=adapter),
                mock.patch.object(
                    adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
                ),
            ):
                run_mibig_blast.main_cli()
            return captured["cmd"]

        self.assertNotIn("--only", run_cli())  # every directory of the sample, as by hand
        cmd = run_cli("--only", "antismash, funbgcex,")
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,funbgcex")
        self.assertEqual(build_parser().parse_args(cmd[1:]).only, "antismash,funbgcex")
        for config in ({"only": None}, {"only": []}, {}):
            _out, cmd = self._run_adapter(config)
            self.assertNotIn("--only", cmd)
        _out, cmd = self._run_adapter({"only": ["antismash", "fbgm"]})
        self.assertEqual(cmd[cmd.index("--only") + 1], "antismash,fbgm")

    def test_rule_passes_the_config_key_and_onstart_exports_it_for_the_gate(self):
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["mibig_blast"]
        self.assertIn('database_dir=config.get("mibig_blast", {}).get("database_dir", "")', block)
        self.assertIn('directory(L("results/{sample}/mibig_blast"))', block)
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        onstart = snakefile[snakefile.index("onstart:") :]
        self.assertIn('(config.get("mibig_blast") or {}).get("database_dir")', onstart)
        self.assertIn('os.environ["FUNSUITE_MIBIG_DIR"]', onstart)
        self.assertLess(
            onstart.index('os.environ["FUNSUITE_MIBIG_DIR"]'), onstart.index("preflight_check_tools(")
        )

    def test_consolidation_rule_passes_the_database_dir_explicitly(self):
        """T98: bgc_consolidation receives mibig_blast.database_dir as a param, not only through
        the FUNSUITE_MIBIG_DIR that onstart exports (a cluster executor may not pass it on)."""
        block = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")["bgc_consolidation"]
        self.assertIn('mibig_db_dir=config.get("mibig_blast", {}).get("database_dir", ""),', block)

    def test_consolidation_rule_script_forwards_the_database_dir(self):
        """T96: the strategy hands it to `funsuite consolidate --mibig-dir`, resolved as the
        in-process call resolved it; empty keeps the setup default, as the mibig_blast rule."""
        rule, unset = TestConsolidationRuleScript, TestConsolidationRuleScript.UNSET
        cmd, _captured = rule._run_rule({**unset, "mibig_db_dir": "/db/antismash"})
        self.assertEqual(cmd[cmd.index("--mibig-dir") + 1], str(Path("/db/antismash").resolve()))
        parser, _commands = TestThresholdsDefinedOnce._subparsers()
        self.assertEqual(parser.parse_args(cmd[1:]).mibig_dir, str(Path("/db/antismash").resolve()))
        cmd, _captured = rule._run_rule({**unset, "mibig_db_dir": ""})
        self.assertNotIn("--mibig-dir", cmd)

        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "results" / "s1"
            (sample / "consolidated").mkdir(parents=True)
            (sample / "consolidated" / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
            code, cmd, _captured = rule._run_cli(sample, "--mibig-dir", "/db/antismash")
        self.assertEqual(code, 0)
        self.assertEqual(cmd[cmd.index("--mibig-dir") + 1], str(Path("/db/antismash").resolve()))

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_configs_declare_an_empty_database_dir(self):
        for path in (REPO_ROOT / "config" / "config.yaml", REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"):
            with self.subTest(config=str(path.relative_to(REPO_ROOT))):
                mibig = yaml.safe_load(path.read_text(encoding="utf-8"))["mibig_blast"]
                self.assertEqual(mibig["database_dir"], "")


class TestCassisWrapperWiring(unittest.TestCase):
    """T32: cassis.pl runs from workflow/envs/cassis.yaml with MEME 4.11.2 (T257) in a helper env."""

    def _run_adapter(self, config, threads=4):
        adapter = ToolAdapterFactory.get_adapter("cassis")
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            out = adapter.run(Path("data/genomes/s1"), Path("results/s1/cassis"), config=config, threads=threads)
        return out, captured["cmd"]

    def test_cassis_adapter_command(self):
        """The rule shells out to `funsuite cassis` with every config key as a CLI option."""
        out, cmd = self._run_adapter(
            {
                "anchors": ["A1", "B2"],
                "anchors_file": "anchors.txt",
                "gap_length": 3,
                "frequency": 20,
                "meme_evalue": 100000.0,
                "fimo_pvalue": 6e-05,
                "meme_bin_dir": "/opt/meme/bin",
                "threads": 4,
            }
        )
        self.assertEqual(out, Path("results/s1/cassis"))
        self.assertEqual(cmd[:3], ["funsuite", "cassis", "data/genomes/s1"])
        self.assertEqual(cmd[cmd.index("--output-dir") + 1], "results/s1")
        self.assertEqual(cmd[cmd.index("--cpus") + 1], "4")
        anchors = [cmd[i + 1] for i, token in enumerate(cmd) if token == "--anchor"]
        self.assertEqual(anchors, ["A1", "B2"])
        self.assertEqual(cmd[cmd.index("--anchors-file") + 1], "anchors.txt")
        self.assertEqual(cmd[cmd.index("--gap-length") + 1], "3")
        self.assertEqual(cmd[cmd.index("--frequency") + 1], "20")
        self.assertEqual(cmd[cmd.index("--meme-evalue") + 1], "100000.0")
        self.assertEqual(cmd[cmd.index("--fimo-pvalue") + 1], "6e-05")
        self.assertEqual(cmd[cmd.index("--meme-bin-dir") + 1], "/opt/meme/bin")
        self.assertNotIn("--max-frequency", cmd)
        self.assertNotIn("--evalue", cmd)

    def test_cassis_adapter_legacy_fraction_and_empty_config(self):
        _out, cmd = self._run_adapter({"max_frequency": 0.2, "anchors": "X1, X2"}, threads=1)
        self.assertEqual(cmd[cmd.index("--max-frequency") + 1], "0.2")
        self.assertNotIn("--frequency", cmd)
        self.assertEqual([cmd[i + 1] for i, t in enumerate(cmd) if t == "--anchor"], ["X1", "X2"])
        _out, cmd = self._run_adapter({}, threads=2)
        self.assertEqual(cmd, ["funsuite", "cassis", "data/genomes/s1", "--output-dir", "results/s1", "--cpus", "2"])

    def test_cassis_takes_no_smips_anchors_in_the_workflow(self):
        """Decision 41 (T316): SMIPS runs in BGC Annotate, after BGC Mining, so no SMIPS anchor exists before
        cassis_mining: the adapter never passes --anchors-from-smips, the rule waits for no SMIPS output and
        `cassis.anchors_from_smips: true` stops the parse."""
        for value in (True, False):
            _out, cmd = self._run_adapter({"anchors_from_smips": value}, threads=2)
            self.assertNotIn("--anchors-from-smips", cmd)
        mining = (RULES_DIR / "bgc_mining.smk").read_text(encoding="utf-8")
        cassis_rule = mining[mining.index("rule cassis_mining:") : mining.index("rule starfish_mining:")]
        self.assertNotIn("smips", cassis_rule)
        common = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        self.assertNotIn("get_cassis_smips_input", common)
        self.assertIn("_check_cassis_anchor_source()", common)
        with self.assertRaises(_FakeWorkflowError) as ctx:
            _load_bgc_mining_input_functions(
                {"tools": {"bgc_mining": ["antismash", "cassis"]}, "cassis": {"anchors_from_smips": True, "anchors": ["X1"]}}
            )
        self.assertIn("cassis.anchors_from_smips", str(ctx.exception))
        self.assertIn("SMIPS no longer runs in BGC Mining (it runs in bgc_annotate", str(ctx.exception))

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_meme_helper_env_pins_the_one_meme_4_11_2_without_the_package(self):
        """T257: one MEME Suite, 4.11.2 (antiSMASH 8.0.4's CASSIS takes no other; cassis.pl reads the
        fimo.txt FIMO < 5 writes), build 9 for Python 3.11 / Perl 5.32, no ICU pin; no pip/funsuite."""
        from funsuite_bgc_np.cassis import MEME_SUPPORTED_VERSION

        env = yaml.safe_load((ENVS_DIR / "meme.yaml").read_text(encoding="utf-8"))
        self.assertEqual(env["name"], "funsuite-meme")
        self.assertEqual(MEME_SUPPORTED_VERSION, "4.11.2")
        self.assertEqual([str(d) for d in env["dependencies"]], [f"meme={MEME_SUPPORTED_VERSION}=py311pl5321*_9"])
        self.assertEqual(env["channels"], ["conda-forge", "bioconda"])
        self.assertFalse(any(isinstance(d, dict) for d in env["dependencies"]), "meme.yaml must not have a pip section")

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_cassis_env_has_perl_and_post_deploy_installs_the_cpan_only_modules(self):
        env = yaml.safe_load((ENVS_DIR / "cassis.yaml").read_text(encoding="utf-8"))
        names = {re.split(r"[<>=]", str(d), maxsplit=1)[0] for d in env["dependencies"] if not isinstance(d, dict)}
        for package in (
            "perl",
            "perl-bioperl-core",
            "perl-xml-libxml",
            "perl-parallel-forkmanager",
            "perl-file-copy-recursive",
            "perl-file-which",
            "perl-ipc-system-simple",
            "perl-text-csv",
            "perl-app-cpanminus",
            "c-compiler",
            "make",
        ):
            self.assertIn(package, names, f"cassis.yaml lacks {package}")
        self.assertNotIn("meme", names, "MEME lives in meme.yaml (Python 3.6 build), not in the rule env")
        script = (ENVS_DIR / "cassis.post-deploy.sh").read_text(encoding="utf-8")
        self.assertIn("cpanm", script)
        for module in ("List::AllUtils@0.19", "Roman@1.24", "Sys::CpuAffinity@1.12", "Text::Autoformat@1.75"):
            self.assertIn(module, script, f"cassis.post-deploy.sh does not pin {module}")

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_icsbgc_env_carries_the_cassis_perl_stack_with_the_same_pins(self):
        """T36: icsbgc delimits every anchor with cassis.pl, so its env ships pyhmmer plus the
        Perl modules of cassis.yaml and its post-deploy script pins the same CPAN releases."""
        env = yaml.safe_load((ENVS_DIR / "icsbgc.yaml").read_text(encoding="utf-8"))
        names = {re.split(r"[<>=]", str(d), maxsplit=1)[0] for d in env["dependencies"] if not isinstance(d, dict)}
        for package in (
            "pyhmmer",
            "hmmer",
            "perl",
            "perl-bioperl-core",
            "perl-xml-libxml",
            "perl-parallel-forkmanager",
            "perl-file-copy-recursive",
            "perl-file-which",
            "perl-ipc-system-simple",
            "perl-text-csv",
            "perl-app-cpanminus",
            "c-compiler",
            "make",
        ):
            self.assertIn(package, names, f"icsbgc.yaml lacks {package}")
        self.assertNotIn("meme", names, "MEME lives in meme.yaml, not in the rule env")
        cassis_script = (ENVS_DIR / "cassis.post-deploy.sh").read_text(encoding="utf-8")
        script = (ENVS_DIR / "icsbgc.post-deploy.sh").read_text(encoding="utf-8")
        self.assertIn("cpanm", script)
        for module in ("List::AllUtils@0.19", "Roman@1.24", "Sys::CpuAffinity@1.12", "Text::Autoformat@1.75"):
            self.assertIn(module, script, f"icsbgc.post-deploy.sh does not pin {module}")
            self.assertIn(module, cassis_script)



class TestCassisOncePerAnchorWiring(unittest.TestCase):
    """T260 (decision 35): icsbgc_mining and cassis_mining read the sample's antiSMASH output when antiSMASH is
    in tools.bgc_mining, so that cassis.pl skips the anchors antiSMASH's own CASSIS already delimited."""

    def _command(self, tool, config):
        adapter = ToolAdapterFactory.get_adapter(tool)
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            adapter.run(Path("data/genomes/s1"), Path(f"results/s1/{tool}"), config=config, threads=2)
        return captured["cmd"]

    def test_the_adapters_pass_the_antismash_output_as_antismash_dir(self):
        for tool, config in (("icsbgc", {}), ("cassis", {"anchors_from_smips": True})):
            with self.subTest(tool=tool):
                cmd = self._command(tool, {**config, "antismash_dir": "results/s1/antismash"})
                self.assertEqual(cmd[cmd.index("--antismash-dir") + 1], "results/s1/antismash")
                self.assertNotIn("--antismash-dir", self._command(tool, config))

    def test_the_two_rules_declare_the_antismash_output_only_when_antismash_runs(self):
        mining = (RULES_DIR / "bgc_mining.smk").read_text(encoding="utf-8")
        for rule, following in (("icsbgc_mining", "cassis_mining"), ("cassis_mining", "starfish_mining")):
            body = mining[mining.index(f"rule {rule}:") : mining.index(f"rule {following}:")]
            self.assertIn("antismash=get_antismash_cassis_input", body, rule)
        for rule in ("antismash_mining", "fbgm_mining", "funbgcex_mining", "starfish_mining"):
            body = mining[mining.index(f"rule {rule}:") :].split("\nrule ", 1)[0]
            self.assertNotIn("get_antismash_cassis_input", body, rule)
        common = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        function = common[common.index("def get_antismash_cassis_input") :].split("\ndef ", 1)[0]
        self.assertIn('if "antismash" in _active_bgc_mining_tools():', function)
        self.assertIn('return [L(f"results/{wildcards.sample}/antismash")]', function)

    def _rule_script_config(self, inputs, names):
        import run_mining_tool

        try:
            from snakemake.iocontainers import InputFiles
        except ImportError:  # pragma: no cover - older Snakemake
            from snakemake.io import InputFiles
        files = InputFiles(inputs)
        for name, (start, end) in names.items():
            files._set_name(name, start, end)
        smk = types.SimpleNamespace(
            wildcards=types.SimpleNamespace(sample="s1"),
            input=files,
            output=["results/s1/icsbgc"],
            log=["logs/s1/icsbgc.log"],
            threads=2,
            params={"tool_name": "icsbgc", "extra_config": {"evalue": 1e-4}},
        )
        adapter = ToolAdapterFactory.get_adapter("icsbgc")
        with mock.patch.object(ToolAdapterFactory, "get_adapter", return_value=adapter), mock.patch.object(
            adapter, "run"
        ) as run:
            run_mining_tool.main_snakemake(smk)
        return run.call_args.kwargs

    def test_the_rule_script_sets_antismash_dir_from_the_declared_input_only(self):
        kwargs = self._rule_script_config(["data/genomes/s1", "results/s1/antismash"], {"antismash": (1, None)})
        self.assertEqual(kwargs["input_path"], Path("data/genomes/s1"))
        self.assertEqual(kwargs["config"], {"evalue": 1e-4, "antismash_dir": "results/s1/antismash"})
        # antiSMASH not in tools.bgc_mining: the input function gave [] and nothing is added.
        kwargs = self._rule_script_config(["data/genomes/s1"], {"antismash": (1, 1)})
        self.assertEqual(kwargs["config"], {"evalue": 1e-4})
        kwargs = self._rule_script_config(["data/genomes/s1"], {})
        self.assertEqual(kwargs["config"], {"evalue": 1e-4})

    # T321 (decision 42): icsbgc_mining reads the sample's standalone CASSIS output when cassis is listed.

    def test_the_icsbgc_adapter_passes_the_standalone_cassis_output(self):
        from funsuite_bgc_np.cli import build_parser

        cmd = self._command("icsbgc", {"standalone_cassis_dir": "results/s1/cassis"})
        self.assertEqual(cmd[cmd.index("--standalone-cassis-dir") + 1], "results/s1/cassis")
        self.assertNotIn("--standalone-cassis-dir", self._command("icsbgc", {}))
        args = build_parser().parse_args(["icsbgc", "g", "--standalone-cassis-dir", "results/s1/cassis"])
        self.assertEqual(args.standalone_cassis_dir, "results/s1/cassis")

    def test_icsbgc_mining_waits_for_cassis_mining_only_when_both_run(self):
        mining = (RULES_DIR / "bgc_mining.smk").read_text(encoding="utf-8")
        body = mining[mining.index("rule icsbgc_mining:") : mining.index("rule cassis_mining:")]
        self.assertIn("cassis=get_standalone_cassis_input", body)
        for rule in ("antismash_mining", "fbgm_mining", "funbgcex_mining", "cassis_mining", "starfish_mining"):
            rule_body = mining[mining.index(f"rule {rule}:") :].split("\nrule ", 1)[0]
            self.assertNotIn("get_standalone_cassis_input", rule_body, rule)
        common = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        function = common[common.index("def get_standalone_cassis_input") :].split("\ndef ", 1)[0]
        self.assertIn('"cassis" in _active_bgc_mining_tools()', function)
        self.assertIn('config.get("icsbgc", {}).get(', function)
        self.assertIn('"skip_cassis"', function)
        self.assertIn('return [L(f"results/{wildcards.sample}/cassis")]', function)

    def test_the_rule_script_sets_standalone_cassis_dir_from_the_declared_input_only(self):
        kwargs = self._rule_script_config(
            ["data/genomes/s1", "results/s1/antismash", "results/s1/cassis"], {"antismash": (1, 2), "cassis": (2, None)}
        )
        self.assertEqual(
            kwargs["config"],
            {"evalue": 1e-4, "antismash_dir": "results/s1/antismash", "standalone_cassis_dir": "results/s1/cassis"},
        )
        kwargs = self._rule_script_config(["data/genomes/s1"], {"antismash": (1, 1), "cassis": (1, 1)})
        self.assertEqual(kwargs["config"], {"evalue": 1e-4})


# Values unlike every default, one per TOOL_DEFAULTS key: forwarded, they must come back.
_CUSTOM_THRESHOLDS = {
    "antismash": {"annotation_profile": "minimal"},
    "fbgm": {"pred_score_top_ratio": 0.05, "pred_score_threshold": 0.9, "n_submodel": 4},
    "funbgcex": {
        "mode": "ripps",
        "gap": 3000,
        "bgc_gap": 12000,
        "min_length": 150,
        "num_checked": 10,
        "min_identity": 60,
        "additional_genes": 2,
    },
    "icsbgc": {"evalue": 1e-06},
    "mibig_blast": {"evalue": 1e-10},
    "bigscape": {"cutoff": 0.7, "classify": "class"},
    "consolidation": {"min_overlap_bp": 5, "min_overlap_fraction": 0.25, "captain_max_distance_bp": 5000},
}

# (funsuite subcommand, argparse dest) -> (TOOL_DEFAULTS section, key)
_CLI_THRESHOLD_FLAGS = {
    ("antismash", "annotation_profile"): ("antismash", "annotation_profile"),
    ("bgc-mining", "antismash_annotation_profile"): ("antismash", "annotation_profile"),
    **{("fbgm", key): ("fbgm", key) for key in _CUSTOM_THRESHOLDS["fbgm"]},
    **{("bgc-mining", key): ("fbgm", key) for key in _CUSTOM_THRESHOLDS["fbgm"]},
    **{("funbgcex", key): ("funbgcex", key) for key in _CUSTOM_THRESHOLDS["funbgcex"]},
    **{("bgc-mining", f"funbgcex_{key}"): ("funbgcex", key) for key in _CUSTOM_THRESHOLDS["funbgcex"]},
    ("icsbgc", "evalue"): ("icsbgc", "evalue"),
    ("bgc-mining", "icsbgc_evalue"): ("icsbgc", "evalue"),
    ("mibig-blast", "evalue"): ("mibig_blast", "evalue"),
    ("bigscape", "cutoff"): ("bigscape", "cutoff"),
    ("bigscape", "classify"): ("bigscape", "classify"),
    ("consolidate", "min_overlap_bp"): ("consolidation", "min_overlap_bp"),
    ("consolidate", "min_overlap_fraction"): ("consolidation", "min_overlap_fraction"),
    # T192: the captain distance threshold is a consolidation setting of `consolidate` and `bgc-mining`
    ("consolidate", "captain_max_distance_bp"): ("consolidation", "captain_max_distance_bp"),
    ("bgc-mining", "captain_max_distance_bp"): ("consolidation", "captain_max_distance_bp"),
    **{
        (command, dest): target
        for command in ("consolidate", "bgc-mining")
        for dest, target in (
            ("bigscape_cutoff", ("bigscape", "cutoff")),
            ("bigscape_classify", ("bigscape", "classify")),
            ("mibig_evalue", ("mibig_blast", "evalue")),
        )
    },
}

# Snakemake adapter -> (funsuite subcommand, the TOOL_DEFAULTS section it forwards)
_THRESHOLD_ADAPTERS = {
    "antismash": ("antismash", "antismash"),
    "fbgm": ("fbgm", "fbgm"),
    "funbgcex": ("funbgcex", "funbgcex"),
    "icsbgc": ("icsbgc", "icsbgc"),
    "mibig_blast": ("mibig-blast", "mibig_blast"),
    "bigscape": ("bigscape", "bigscape"),
}

# The package modules whose signatures hold the BGC Mining thresholds (T97).
_THRESHOLD_MODULES = (
    "bigscape",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "mibig_blast",
    "mining",
    "consolidation.consolidator",
    "consolidation.etl",
    "consolidation.merger",
)

# Parameter names that carry a TOOL_DEFAULTS value somewhere in those modules: none of them may
# default to a literal there.
_THRESHOLD_PARAMETER_NAMES = {
    *(key for keys in _CUSTOM_THRESHOLDS.values() for key in keys),
    "evalue_threshold",
    "mibig_evalue",
    "bigscape_cutoff",
    "bigscape_classify",
}

# "<module>.<qualname>:<parameter>" (or "<module>.<constant>") -> the TOOL_DEFAULTS key it reads
_LIBRARY_DEFAULT_READS = {
    "mining.run_antismash:annotation_profile": "antismash.annotation_profile",
    "mining.prepare_antismash:annotation_profile": "antismash.annotation_profile",
    **{f"fbgm.run_fbgm:{key}": f"fbgm.{key}" for key in _CUSTOM_THRESHOLDS["fbgm"]},
    **{f"funbgcex.run_funbgcex:{key}": f"funbgcex.{key}" for key in _CUSTOM_THRESHOLDS["funbgcex"]},
    "icsbgc.DEFAULT_EVALUE_THRESHOLD": "icsbgc.evalue",
    "icsbgc.find_ics_anchors:evalue_threshold": "icsbgc.evalue",
    "icsbgc.run_icsbgc:evalue_threshold": "icsbgc.evalue",
    "mibig_blast.diamond_command:evalue": "mibig_blast.evalue",
    "mibig_blast.run_diamond_search:evalue": "mibig_blast.evalue",
    "mibig_blast.annotate_raw_bgcs_with_mibig:evalue": "mibig_blast.evalue",
    "bigscape.run_bigscape:cutoff": "bigscape.cutoff",
    "bigscape.run_bigscape:classify": "bigscape.classify",
    "bigscape.parse_bigscape_results:cutoff": "bigscape.cutoff",
    **{
        f"{func}:{key}": f"consolidation.{key}"
        for func, keys in (
            ("consolidation.consolidator.sweep_consensus_windows", ("min_overlap_bp", "min_overlap_fraction")),
            ("consolidation.merger.ConsensusMerger.__init__", tuple(_CUSTOM_THRESHOLDS["consolidation"])),
            ("consolidation.etl.ConsolidationEngine.__init__", tuple(_CUSTOM_THRESHOLDS["consolidation"])),
            ("consolidation.etl.consolidate_sample", tuple(_CUSTOM_THRESHOLDS["consolidation"])),
        )
        for key in keys
    },
    **{
        f"consolidation.etl.{func}:{param}": key
        for func in ("consolidate_sample", "ConsolidationEngine.consolidate_sample")
        for param, key in (
            ("mibig_evalue", "mibig_blast.evalue"),
            ("bigscape_cutoff", "bigscape.cutoff"),
            ("bigscape_classify", "bigscape.classify"),
        )
    },
    "consolidation.etl.ConsolidationEngine.mibig_blast_sample:mibig_evalue": "mibig_blast.evalue",
    "consolidation.etl.ConsolidationEngine.run_and_integrate_bigscape:bigscape_cutoff": "bigscape.cutoff",
    "consolidation.etl.ConsolidationEngine.run_and_integrate_bigscape:bigscape_classify": "bigscape.classify",
}

# Run in a fresh interpreter: loads `defaults.py` (argv[1]) as funsuite_bgc_np.defaults, replaces
# every TOOL_DEFAULTS value with a sentinel, and only then imports the package, so every
# signature default is bound against the sentinels. Prints one JSON line.
_SENTINEL_PROBE = r"""
import importlib, importlib.util, inspect, json, sys

spec = importlib.util.spec_from_file_location("funsuite_bgc_np.defaults", sys.argv[1])
defaults = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = defaults
spec.loader.exec_module(defaults)


class Sentinel:
    def __init__(self, key):
        self.key = key


for section, keys in defaults.TOOL_DEFAULTS.items():
    for key in keys:
        keys[key] = Sentinel(f"{section}.{key}")

import funsuite_bgc_np

funsuite_bgc_np.defaults = defaults
names = set(json.loads(sys.argv[3]))
reads, literals = {}, {}
for short in json.loads(sys.argv[2]):
    module = importlib.import_module(f"funsuite_bgc_np.{short}")
    functions = []
    for name, obj in vars(module).items():
        if getattr(obj, "__module__", None) != module.__name__:
            continue
        if isinstance(obj, Sentinel):
            continue
        if inspect.isfunction(obj):
            functions.append(obj)
        elif inspect.isclass(obj):
            for member in vars(obj).values():
                member = getattr(member, "__func__", member)
                if inspect.isfunction(member):
                    functions.append(member)
    for name, obj in vars(module).items():
        if isinstance(obj, Sentinel):
            reads[f"{short}.{name}"] = obj.key
    for func in functions:
        for pname, param in inspect.signature(func).parameters.items():
            where = f"{short}.{func.__qualname__}:{pname}"
            if isinstance(param.default, Sentinel):
                reads[where] = param.default.key
            elif pname in names and param.default is not inspect.Parameter.empty:
                literals[where] = repr(param.default)

# FBGMTool.run leaves the f-BGM options it is not given to run_fbgm's own defaults.
from funsuite_bgc_np import fbgm

real_run_fbgm = fbgm.run_fbgm
effective = {}


def fake_run_fbgm(*args, **kwargs):
    bound = inspect.signature(real_run_fbgm).bind(*args, **kwargs)
    bound.apply_defaults()
    effective.update({k: v.key for k, v in bound.arguments.items() if isinstance(v, Sentinel)})


fbgm.run_fbgm = fake_run_fbgm
fbgm.FBGMTool().run("data/genomes/s1")
print(json.dumps({"reads": reads, "literals": literals, "fbgm_tool_run": effective}))
"""


class TestThresholdsDefinedOnce(unittest.TestCase):
    """T62: a tool threshold has one default (TOOL_DEFAULTS) that config.yaml states, the CLI
    flags read, and the adapters and rules never repeat: they pass a flag only when it is set."""

    @staticmethod
    def _subparsers():
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        return parser, sub.choices

    @staticmethod
    def _adapter_command(tool, config):
        adapter = ToolAdapterFactory.get_adapter(tool)
        captured = {}
        with mock.patch.object(
            adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
        ):
            adapter.run(Path("data/genomes/s1"), Path(f"results/s1/{tool}"), config=config, threads=2)
        return captured["cmd"]

    def test_custom_values_cover_every_table_key(self):
        from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

        self.assertEqual(
            {section: set(keys) for section, keys in _CUSTOM_THRESHOLDS.items()},
            {section: set(keys) for section, keys in TOOL_DEFAULTS.items() if section not in FIXED_SECTIONS},
        )
        for section, values in _CUSTOM_THRESHOLDS.items():
            for key, value in values.items():
                self.assertNotEqual(value, TOOL_DEFAULTS[section][key], f"{section}.{key}")

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_config_yaml_states_every_default(self):
        """config/config.yaml holds each TOOL_DEFAULTS key with the same value and type, and the
        thresholds whose single constant lives in its tool module (CASSIS, starfish, MASPR)."""
        from funsuite_bgc_np import cassis, maspr, starfish
        from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        expected = {
            **{
                (section, key): value
                for section, keys in TOOL_DEFAULTS.items()
                if section not in FIXED_SECTIONS  # constants of the code: nothing in config.yaml sets them
                for key, value in keys.items()
            },
            ("cassis", "gap_length"): cassis.CASSIS_DEFAULT_GAP_LENGTH,
            ("cassis", "frequency"): cassis.CASSIS_DEFAULT_FREQUENCY,
            ("cassis", "meme_evalue"): cassis.CASSIS_DEFAULT_MEME_EVALUE,
            ("cassis", "fimo_pvalue"): cassis.CASSIS_DEFAULT_FIMO_PVALUE,
            ("starfish", "sketch_merge_bp"): starfish.STARFISH_DEFAULT_SKETCH_MERGE_BP,
            ("chemical_structure", "maspr_k"): maspr.MASPR_DEFAULT_K,
            ("chemical_structure", "maspr_flank"): maspr.MASPR_DEFAULT_FLANK,
        }
        for (section, key), value in expected.items():
            with self.subTest(key=f"{section}.{key}"):
                self.assertIn(key, config[section])
                self.assertEqual(config[section][key], value)
                # a YAML "1e-4" (no dot) is a string, not a float
                self.assertIs(type(config[section][key]), type(value))

    def test_cli_defaults_are_read_from_the_table(self):
        """Every threshold flag takes its default from TOOL_DEFAULTS at parser build time."""
        from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

        # a fixed section is a constant of the code: no flag takes its default from the table
        flagged = {section: keys for section, keys in TOOL_DEFAULTS.items() if section not in FIXED_SECTIONS}
        sentinels = {(section, key): object() for section, keys in flagged.items() for key in keys}
        patched = {section: {key: sentinels[section, key] for key in keys} for section, keys in flagged.items()}
        with mock.patch.dict(TOOL_DEFAULTS, patched):
            _parser, commands = self._subparsers()
        for (command, dest), target in _CLI_THRESHOLD_FLAGS.items():
            with self.subTest(flag=f"{command} {dest}"):
                self.assertIs(commands[command].get_default(dest), sentinels[target])
        # Every table key is some flag's default.
        self.assertEqual(set(_CLI_THRESHOLD_FLAGS.values()), set(sentinels))

    def test_adapters_pass_only_what_the_config_sets(self):
        """An empty config passes no threshold flag, so the CLI's table default applies; a set
        key reaches the command's own option with its value."""
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        parser, _commands = self._subparsers()
        for tool, (command, section) in _THRESHOLD_ADAPTERS.items():
            empty = self._adapter_command(tool, {})
            custom = self._adapter_command(tool, dict(_CUSTOM_THRESHOLDS[section]))
            with self.subTest(adapter=tool, config="empty"):
                # one option per threshold key, none of them in the empty-config command
                added = [token for token in custom if token.startswith("--") and token not in empty]
                self.assertEqual(len(added), len(TOOL_DEFAULTS[section]), added)
                args = parser.parse_args(empty[1:])
                self.assertEqual(args.command, command)
                for key, value in TOOL_DEFAULTS[section].items():
                    self.assertEqual(getattr(args, key), value)
            with self.subTest(adapter=tool, config="custom"):
                args = parser.parse_args(custom[1:])
                for key, value in _CUSTOM_THRESHOLDS[section].items():
                    self.assertEqual(getattr(args, key), value)
            with self.subTest(adapter=tool, config="null"):
                cmd = self._adapter_command(tool, {key: None for key in TOOL_DEFAULTS[section]})
                self.assertEqual(cmd, self._adapter_command(tool, {}))

    def test_rules_forward_the_config_without_a_fallback(self):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        blocks = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")
        for rule, section in (
            ("antismash_mining", "antismash"),
            ("fbgm_mining", "fbgm"),
            ("funbgcex_mining", "funbgcex"),
            ("icsbgc_mining", "icsbgc"),
        ):
            self.assertIn(f'extra_config=config.get("{section}", {{}}),', blocks[rule])
        for rule, section in (
            ("mibig_blast", "mibig_blast"),
            ("bigscape_clustering", "bigscape"),
            ("bgc_consolidation", "consolidation"),
        ):
            for key in TOOL_DEFAULTS[section]:
                with self.subTest(rule=rule, key=key):
                    # snakefmt may split a long call over lines: read it whitespace-tolerantly
                    self.assertRegex(
                        blocks[rule], rf'config\.get\("{section}", \{{\}}\)\.get\(\s*"{key}"\s*\),'
                    )
        consolidation = blocks["bgc_consolidation"]
        self.assertIn('bigscape_cutoff=config.get("bigscape", {}).get("cutoff"),', consolidation)
        self.assertIn('bigscape_classify=config.get("bigscape", {}).get("classify"),', consolidation)
        self.assertIn('mibig_evalue=config.get("mibig_blast", {}).get("evalue"),', consolidation)
        threshold_keys = {key for keys in TOOL_DEFAULTS.values() for key in keys}
        # Gene Prediction's rule (T552) reads `gene_prediction.max_sequence_bp`, a key of the fixed section: with no fallback, so the table stays its one default
        blocks = {**blocks, **_parse_rule_blocks(RULES_DIR / "gene_prediction.smk")}
        for rule, block in blocks.items():
            for key in re.findall(r'\.get\(\s*"(\w+)",', block):
                self.assertNotIn(key, threshold_keys, f"rule {rule} repeats a default for {key}")

    def test_consolidation_rule_script_forwards_the_bigscape_and_mibig_values(self):
        """An unset value is not forwarded, so `funsuite consolidate` applies the table's default
        (the rule script no longer repeats it, T96); a set one reaches the command's own option."""
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        rule, unset = TestConsolidationRuleScript, TestConsolidationRuleScript.UNSET
        parser, _commands = self._subparsers()

        cmd, _captured = rule._run_rule(unset)
        for flag in (
            "--min-overlap-bp",
            "--min-overlap-fraction",
            "--captain-max-distance-bp",
            "--bigscape-cutoff",
            "--bigscape-classify",
            "--mibig-evalue",
        ):
            self.assertNotIn(flag, cmd)
        args = parser.parse_args(cmd[1:])
        self.assertEqual(args.min_overlap_bp, TOOL_DEFAULTS["consolidation"]["min_overlap_bp"])
        self.assertEqual(args.min_overlap_fraction, TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"])
        self.assertEqual(args.captain_max_distance_bp, TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"])
        self.assertEqual(args.bigscape_cutoff, TOOL_DEFAULTS["bigscape"]["cutoff"])
        self.assertEqual(args.bigscape_classify, TOOL_DEFAULTS["bigscape"]["classify"])
        self.assertEqual(args.mibig_evalue, TOOL_DEFAULTS["mibig_blast"]["evalue"])

        custom = {
            "min_overlap_bp": 5,
            "min_overlap_fraction": 0.25,
            "captain_max_distance_bp": 5000,
            "bigscape_cutoff": 0.7,
            "bigscape_classify": "class",
            "mibig_evalue": 1e-10,
        }
        cmd, _captured = rule._run_rule({**unset, **custom})
        args = parser.parse_args(cmd[1:])
        self.assertEqual({key: getattr(args, key) for key in custom}, custom)

    def test_library_defaults_read_the_table(self):
        """T97: the web runner passes none of these values, so it runs on the package's own
        signature defaults. They are bound at import, so a fresh interpreter imports the package
        against a TOOL_DEFAULTS whose every value is a sentinel: each default must be that very
        sentinel, and no parameter of these modules named after a threshold keeps a literal."""
        import funsuite_bgc_np

        package_dir = Path(funsuite_bgc_np.__file__).resolve().parent
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(package_dir.parent), env.get("PYTHONPATH")]))
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                _SENTINEL_PROBE,
                str(package_dir / "defaults.py"),
                json.dumps(_THRESHOLD_MODULES),
                json.dumps(sorted(_THRESHOLD_PARAMETER_NAMES)),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])
        found = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(found["literals"], {})
        self.assertEqual(found["reads"], _LIBRARY_DEFAULT_READS)
        self.assertEqual(found["fbgm_tool_run"], {key: f"fbgm.{key}" for key in _CUSTOM_THRESHOLDS["fbgm"]})

    def test_mibig_default_is_antismash_knownclusterblast_value(self):
        """`mibig_blast.KCB_EVALUE` stays antiSMASH's fixed value (core.py:74-79), the upstream
        reference; the table's default must equal it, or the search differs from antiSMASH's."""
        from funsuite_bgc_np import mibig_blast
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        self.assertEqual(TOOL_DEFAULTS["mibig_blast"]["evalue"], mibig_blast.KCB_EVALUE)

    def test_consolidation_refuses_an_unknown_keyword(self):
        """T97: consolidation names every option (no **kwargs), so a misspelt one is a TypeError
        before any work instead of being swallowed."""
        from funsuite_bgc_np.consolidation import ConsolidationEngine, consolidate_sample

        engine = ConsolidationEngine()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                consolidate_sample(sample_dir=tmp, bigscape_cutof=0.7)
            with self.assertRaises(TypeError):
                engine.consolidate_sample(tmp, bigscape_clasify="class")
            with self.assertRaises(TypeError):
                engine.run_and_integrate_bigscape(Path(tmp), [], None, "s1", corefinder_script="x")
            with self.assertRaises(TypeError):
                engine.run_and_integrate_corefinder(None, {}, Path(tmp), Path(tmp), "s1", bigscape_cores=2)

    def test_discover_bgcs_forwards_only_the_consolidation_options(self):
        """`discover_bgcs` gets every BGC Mining tool's options in one **kwargs; the consolidation
        receives the ones it names (with their values) and none of the others."""
        from funsuite_bgc_np.consolidation.etl import CONSOLIDATE_SAMPLE_OPTIONS
        from funsuite_bgc_np.consolidation.etl import consolidate_sample as real_consolidate_sample
        from funsuite_bgc_np.mining import discover_bgcs

        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample_01"
            sample.mkdir()
            (sample / "sample.gbk").touch()
            out_root = Path(tmp) / "results"
            (out_root / "sample_01").mkdir(parents=True)
            with (
                mock.patch("funsuite_bgc_np.mining.run_antismash", return_value=out_root / "sample_01" / "antismash"),
                mock.patch("funsuite_bgc_np.consolidation.consolidate_sample") as consolidate,
            ):
                discover_bgcs(
                    [sample],
                    output_dir=out_root,
                    cpus=2,
                    tools="antismash",
                    consolidate=True,
                    bigscape_cutoff=0.7,
                    bigscape_classify="class",
                    mibig_evalue=1e-10,
                    min_overlap_bp=5,
                    captain_max_distance_bp=5000,
                    corefinder_script="cf.py",
                    pred_score_top_ratio=0.5,
                    gap=3000,
                    cassis_anchors=["G1"],
                )
        kwargs = consolidate.call_args.kwargs
        self.assertLessEqual(set(kwargs), CONSOLIDATE_SAMPLE_OPTIONS)
        inspect.signature(real_consolidate_sample).bind(**kwargs)
        for key, value in {
            "bigscape_cutoff": 0.7,
            "bigscape_classify": "class",
            "mibig_evalue": 1e-10,
            "min_overlap_bp": 5,
            "captain_max_distance_bp": 5000,
            "corefinder_script": "cf.py",
            "mibig_threads": 2,
            "bigscape_cores": 2,
        }.items():
            self.assertEqual(kwargs[key], value, key)
        for key in ("pred_score_top_ratio", "gap", "cassis_anchors"):
            self.assertNotIn(key, kwargs)


# funsuite subcommand -> the TOOL_TIMEOUTS_MIN key of its --timeout-min default (T88)
_TIMEOUT_COMMANDS = {
    "antismash": "antismash",
    "fbgm": "fbgm",
    "funbgcex": "funbgcex",
    "icsbgc": "icsbgc",
    "cassis": "cassis",
    "smips": "smips",
    "interproscan": "interproscan",
    "starfish": "starfish",
    "corefinder": "corefinder",
    "consolidate": "consolidation",
    "bigscape": "bigscape",
    "mibig-blast": "mibig_blast",
    "bgc-annotate": "bgc_annotate",
    "chemical-structure": "chemical_structure",
    "chemical-classification": "chemical_classification",
    "bioactivity-properties": "bioactivity_properties",
    "bgc-mac": "bgc_mac_map",
    "bgc-map": "bgc_mac_map",
    "admet-ai": "admet_ai",
    "chamois": "chamois",
    "maspr": "maspr",
    "npclassifier": "npclassifier",
    "paras": "paras",
    "deeploc2": "deeploc2",
    "refhits": "refhits",
    "eggnog": "eggnog",
    "kofamscan": "kofamscan",
    "cazy": "cazy",
    "cupp": "cupp",
    "hitec": "hitec",
    "contp": "contp",
    "merops": "merops",
    "tcdb": "tcdb",
    "phibase": "phibase",
    "effectorp": "effectorp",
    "localizer": "localizer",
    "funvfpred": "funvfpred",
    "baktfold": "baktfold",
    "gene-prediction": "gene_prediction",
    "geneml": "geneml",
    "tiberius": "tiberius",
    "vipsania": "vipsania",
    "helixer": "helixer",
    "annevo": "annevo",
    "metaeuk": "metaeuk",
    "miniprot": "miniprot",
}

# Adapter -> (config its run needs, funsuite subcommand it runs); its name is its timeouts key.
_TIMEOUT_ADAPTERS = {
    "antismash": ({}, "antismash"),
    "fbgm": ({}, "fbgm"),
    "funbgcex": ({}, "funbgcex"),
    "icsbgc": ({}, "icsbgc"),
    "cassis": ({"anchors": ["G1"]}, "cassis"),
    "smips": ({}, "smips"),
    "interproscan": ({}, "interproscan"),
    "starfish": ({}, "starfish"),
    "corefinder": ({}, "corefinder"),
    "mibig_blast": ({}, "mibig-blast"),
    "bigscape": ({}, "bigscape"),
    "bgc_mac_map": ({}, "bgc-mac"),
    "admet_ai": ({}, "admet-ai"),
    "chamois": ({}, "chamois"),
    "maspr": ({}, "maspr"),
    "npclassifier": ({}, "npclassifier"),
    "paras": ({}, "paras"),
    "deeploc2": ({}, "deeploc2"),
    "refhits": ({}, "refhits"),
    "eggnog": ({}, "eggnog"),
    "kofamscan": ({}, "kofamscan"),
    "cazy": ({}, "cazy"),
    "cupp": ({}, "cupp"),
    "hitec": ({}, "hitec"),
    "contp": ({}, "contp"),
    "merops": ({}, "merops"),
    "tcdb": ({}, "tcdb"),
    "phibase": ({}, "phibase"),
    "effectorp": ({}, "effectorp"),
    "localizer": ({}, "localizer"),
    "funvfpred": ({}, "funvfpred"),
    "baktfold": ({}, "baktfold"),
    "geneml": ({}, "geneml"),
    "tiberius": ({}, "tiberius"),
    "vipsania": ({}, "vipsania"),
    "helixer": ({}, "helixer"),
    "annevo": ({}, "annevo"),
    "metaeuk": ({}, "metaeuk"),
    "miniprot": ({}, "miniprot"),
}


def _worker_command(pid_file: Path) -> list[str]:
    """A tool that starts a worker (a grandchild of the caller), records its pid and waits."""
    return ["/bin/sh", "-c", f"sleep 300 & echo $! > {pid_file}; wait"]


def _process_gone(pid_file: Path, within_s: float = 5.0) -> bool:
    import time

    deadline = time.monotonic() + within_s
    while not (pid_file.is_file() and pid_file.read_text().strip()):
        if time.monotonic() > deadline:
            raise AssertionError("the worker never started")
        time.sleep(0.05)
    pid = int(pid_file.read_text())
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


class TestTimeLimitsDefinedOnce(unittest.TestCase):
    """T88: one time limit per tool (TOOL_TIMEOUTS_MIN) that config.yaml states, the CLI flags
    read and the rule scripts pass on, and a stopped run kills its whole process group."""

    _subparsers = staticmethod(TestThresholdsDefinedOnce._subparsers)

    def test_config_yaml_states_every_time_limit(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        self.assertEqual(config["timeouts"], TOOL_TIMEOUTS_MIN)
        for key, value in config["timeouts"].items():
            self.assertIs(type(value), type(TOOL_TIMEOUTS_MIN[key]), key)
        # common.smk accepts exactly these keys
        self.assertEqual(
            set(_load_bgc_mining_input_functions({})["TIMEOUT_CONFIG_KEYS"]), set(TOOL_TIMEOUTS_MIN)
        )

    def test_common_smk_refuses_unknown_keys_and_non_positive_limits(self):
        with self.assertRaises(_FakeWorkflowError) as ctx:
            _load_bgc_mining_input_functions({"timeouts": {"antismsh": 60}})
        self.assertIn("Unknown key(s) in the 'timeouts' config section: antismsh.", str(ctx.exception))
        for bad in (0, -5, "1h", True):
            with self.subTest(value=bad), self.assertRaises(_FakeWorkflowError) as ctx:
                _load_bgc_mining_input_functions({"timeouts": {"antismash": bad}})
            self.assertIn("positive numbers of minutes", str(ctx.exception))
        _load_bgc_mining_input_functions({"timeouts": {"antismash": 0.5, "chemical_classification": None}})
        _load_bgc_mining_input_functions({"timeouts": None})

    def test_cli_time_limits_are_read_from_the_table(self):
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        sentinels = {key: object() for key in TOOL_TIMEOUTS_MIN}
        with mock.patch.dict(TOOL_TIMEOUTS_MIN, sentinels):
            parser, commands = self._subparsers()
        for command, key in _TIMEOUT_COMMANDS.items():
            with self.subTest(command=command):
                self.assertIs(commands[command].get_default("timeout_min"), sentinels[key])
        self.assertEqual(set(_TIMEOUT_COMMANDS.values()), set(TOOL_TIMEOUTS_MIN))
        parser, _commands = self._subparsers()
        with self.assertRaises(SystemExit):
            parser.parse_args(["funbgcex", "g", "--timeout-min", "0"])

    def test_adapters_forward_the_configured_limit_only(self):
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        parser, _commands = self._subparsers()
        with tempfile.TemporaryDirectory() as tmp:
            for tool, (config, command) in _TIMEOUT_ADAPTERS.items():
                for timeout_min in (None, 90.0):
                    adapter = ToolAdapterFactory.get_adapter(tool, timeout_min=timeout_min)
                    with mock.patch.object(adapter, "_execute_command") as execute:
                        adapter.run(Path("data/genomes/s1"), Path(tmp) / "s1" / tool, config=dict(config), threads=3)
                    cmd = execute.call_args.args[0]
                    with self.subTest(adapter=tool, timeout_min=timeout_min):
                        self.assertEqual(adapter.timeout_min, timeout_min)
                        self.assertEqual("--timeout-min" in cmd, timeout_min is not None)
                        args = parser.parse_args(cmd[1:])
                        self.assertEqual(
                            args.timeout_min, timeout_min or TOOL_TIMEOUTS_MIN[tool]
                        )
                        self.assertIn(command, (args.command, cmd[1]))

    def test_execute_command_stops_the_process_group_past_the_limit(self):
        from adapters.base import CommandTimeoutError

        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "worker.pid"
            log_file = Path(tmp) / "probe.log"
            adapter = _ProbeAdapter(timeout_min=0.02)
            with self.assertRaises(CommandTimeoutError) as ctx:
                adapter._execute_command(_worker_command(pid_file), log_file=log_file)
            self.assertTrue(_process_gone(pid_file))
            message = str(ctx.exception)
            self.assertIn("Tool 'probe' did not finish within its time limit of 0.02 min", message)
            self.assertIn("timeouts.probe in config/config.yaml", message)
            self.assertIn("process group was killed", message)
            self.assertIn("Stopped: time limit of 0.02 min reached", log_file.read_text(encoding="utf-8"))
        # Within the limit nothing changes.
        _ProbeAdapter(timeout_min=5)._execute_command([sys.executable, "-c", "pass"])

    def test_strategies_forward_the_limit_and_stop_the_command_past_it(self):
        from adapters.base import CommandTimeoutError

        calls = []
        with mock.patch(
            "strategies.base.run_logged_command", side_effect=lambda cmd, **kw: calls.append((cmd, kw)) or 0
        ):
            StrategyFactory.get_classification_strategy("bgc_mac").classify(
                Path("s.json"), Path("out/c.json"), Path("out/c.tsv"), config={"timeout_min": 30}
            )
            StrategyFactory.get_bioactivity_strategy("ensemble").predict_bioactivity(
                Path("s.json"), Path("c.json"), Path("out/b.json"), Path("out/b.tsv"), config={}
            )
        (chemical_classification, kw3), (bioactivity_properties, kw4) = calls
        self.assertEqual(chemical_classification[-2:], ["--timeout-min", "30"])
        self.assertEqual((kw3["timeout_min"], kw3["timeout_key"]), (30, "chemical_classification"))
        self.assertNotIn("--timeout-min", bioactivity_properties)
        self.assertEqual((kw4["timeout_min"], kw4["timeout_key"]), (None, "bioactivity_properties"))

        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "worker.pid"
            with mock.patch("strategies.base.run_logged_command") as run:
                import adapters.base as adapters_base

                run.side_effect = lambda cmd, **kw: adapters_base.run_logged_command(
                    _worker_command(pid_file), **kw
                )
                with self.assertRaises(CommandTimeoutError) as ctx:
                    StrategyFactory.get_structure_strategy("ensemble").predict(
                        Path("c.json"), Path(tmp) / "p.json", Path(tmp) / "p.tsv", config={"timeout_min": 0.02}
                    )
            self.assertIn("timeouts.chemical_structure", str(ctx.exception))
            self.assertTrue(_process_gone(pid_file))

    def test_rule_scripts_read_threads_and_the_configured_limit(self):
        import run_bioactivity_prediction
        import run_chemical_classification
        import run_consolidation
        import run_mining_tool
        import run_structure_prediction
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        try:
            from snakemake.iocontainers import Params
        except ImportError:  # Snakemake 8
            from snakemake.io import Params

        config = {
            "timeouts": {
                "funbgcex": 45,
                "consolidation": 99,
                "chemical_structure": 11,
                "chemical_classification": 12,
                "bioactivity_properties": 13,
            }
        }

        # BGC Mining tools: the adapter gets timeouts.<tool> and Snakemake's threads.
        smk = types.SimpleNamespace(
            input=["data/genomes/s1"],
            output=["results/s1/funbgcex"],
            log=[],
            threads=3,
            params=Params(fromdict={"tool_name": "funbgcex", "extra_config": {}}),
            config=config,
            wildcards=types.SimpleNamespace(sample="s1"),
        )
        with mock.patch.object(run_mining_tool.ToolAdapterFactory, "get_adapter") as get_adapter:
            run_mining_tool.main_snakemake(smk)
        self.assertEqual(get_adapter.call_args.kwargs, {"timeout_min": 45.0})
        self.assertEqual(get_adapter.return_value.run.call_args.kwargs["threads"], 3)
        smk.config = {}
        with mock.patch.object(run_mining_tool.ToolAdapterFactory, "get_adapter") as get_adapter:
            run_mining_tool.main_snakemake(smk)
        self.assertEqual(get_adapter.call_args.kwargs, {"timeout_min": None})

        # Consolidation (T96: the strategy runs `funsuite consolidate`): threads become --cpus,
        # which sizes BiG-SCAPE and DIAMOND, and the limit is --timeout-min and stops the command.
        def consolidate(smk_config):
            smk = types.SimpleNamespace(
                wildcards=types.SimpleNamespace(sample="s1"),
                input=["results/s1/antismash"],
                output=["results/s1/consolidated/fungi_bgc_consolidated.json"],
                log=[],
                params=Params(fromdict={"sample_metadata": {}}),
                threads=5,
                config=smk_config,
            )
            with mock.patch.object(run_consolidation.StrategyFactory, "get_mining_strategy") as get_strategy:
                run_consolidation.main_snakemake(smk)
            return get_strategy.return_value.mine.call_args.kwargs

        kwargs = consolidate(config)
        self.assertEqual((kwargs["threads"], kwargs["config"]["timeout_min"]), (5, 99.0))
        self.assertNotIn("timeout_min", consolidate({})["config"])  # unset: the command applies its default
        cmd, captured = TestConsolidationRuleScript._run_rule(
            TestConsolidationRuleScript.UNSET, threads=5, config=config
        )
        parser, _commands = self._subparsers()
        args = parser.parse_args(cmd[1:])
        self.assertEqual((args.cpus, args.timeout_min), (5, 99.0))
        self.assertEqual((captured["timeout_min"], captured["timeout_key"]), (99.0, "consolidation"))
        _cmd, captured = TestConsolidationRuleScript._run_rule(TestConsolidationRuleScript.UNSET, threads=5)
        self.assertIsNone(captured["timeout_min"])
        self.assertEqual(
            parser.parse_args(_cmd[1:]).timeout_min, TOOL_TIMEOUTS_MIN["consolidation"]
        )

        # Chemical Structure, Chemical Classification and Bioactivity & Properties: the strategy gets timeout_min in its config (None when unset).
        for module, key, inputs, outputs, factory in (
            (run_structure_prediction, "chemical_structure", {"consolidated_json": "c.json"},
             {"predictions_json": "p.json", "predictions_tsv": "p.tsv", "routes_tsv": "structure_routes.tsv"},
             "get_structure_strategy"),
            (run_chemical_classification, "chemical_classification", {"structures": "p.json"},
             {"classification_json": "c.json", "classification_tsv": "c.tsv"}, "get_classification_strategy"),
            (run_bioactivity_prediction, "bioactivity_properties", {"structures": "p.json", "classification": "c.json"},
             {"bioactivity_json": "b.json", "bioactivity_tsv": "b.tsv"}, "get_bioactivity_strategy"),
        ):
            for smk_config, expected in ((config, config["timeouts"][key]), ({}, None)):
                smk = types.SimpleNamespace(
                    input=inputs, output=outputs, log=[], params={}, threads=2, config=smk_config
                )
                with mock.patch.object(module.StrategyFactory, factory) as get_strategy:
                    module.main_snakemake(smk)
                strategy = get_strategy.return_value
                call = (strategy.predict.call_args or strategy.classify.call_args
                        or strategy.predict_bioactivity.call_args)
                with self.subTest(step=key, configured=bool(smk_config)):
                    self.assertEqual(call.kwargs["config"]["timeout_min"], expected)

    def test_every_subprocess_call_is_bounded(self):
        """A `subprocess.run/check_*/call` passes `timeout=`; a `subprocess.Popen` is one of the
        guarded runners (its wait is bounded, the MASPR, NP-Classifier and PARAS drivers included: T190, T191, T232; and, at setup, the
        `diamond getseq` of the Fungi-only database: T594)."""
        import ast

        guarded_popen = {
            ("src/funsuite_bgc_np/reporting.py", "run_process"),
            ("src/funsuite_bgc_np/reporting.py", "run_command"),
            ("src/funsuite_bgc_np/bgc_mac_map.py", "run_bgc_mac_map_batch"),
            ("src/funsuite_bgc_np/maspr.py", "ask"),
            ("src/funsuite_bgc_np/npclassifier.py", "_run"),
            ("src/funsuite_bgc_np/paras.py", "predict"),
            ("src/funsuite_bgc_np/deeploc2.py", "predict"),
            ("src/funsuite_bgc_np/hitec.py", "predict"),
            ("src/funsuite_bgc_np/funvfpred.py", "run_json_script"),
            ("src/funsuite_bgc_np/contp.py", "predict"),
            ("src/funsuite_bgc_np/eggnog_fungi.py", "extract_fasta"),  # T594: `diamond getseq` piped through the filter, under guard_process
            ("workflow/scripts/adapters/base.py", "run_logged_command"),
        }
        unbounded, popen_sites, popen_with_open_stdin = [], set(), []
        for base in ("src", "workflow/scripts"):
            for path in sorted((REPO_ROOT / base).rglob("*.py")):
                rel = str(path.relative_to(REPO_ROOT))
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for func in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
                    for node in ast.walk(func):
                        if not (
                            isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Attribute)
                            and isinstance(node.func.value, ast.Name)
                            and node.func.value.id == "subprocess"
                        ):
                            continue
                        if node.func.attr == "Popen":
                            popen_sites.add((rel, func.name))
                            # T117: a tool of the package never reads the terminal, so the Popen of
                            # the package says what its input is (the adapters run `funsuite`, which
                            # closes the input of every tool it starts).
                            if rel.startswith("src/") and not any(k.arg == "stdin" for k in node.keywords):
                                popen_with_open_stdin.append(f"{rel}:{node.lineno} ({func.name})")
                        elif node.func.attr in ("run", "call", "check_call", "check_output"):
                            if not any(k.arg == "timeout" for k in node.keywords):
                                unbounded.append(f"{rel}:{node.lineno} ({func.name})")
        self.assertEqual(unbounded, [])
        self.assertEqual(popen_sites, guarded_popen)
        self.assertEqual(popen_with_open_stdin, [])

    def test_mine_has_a_timeout_option_without_a_table_key(self):
        """T117: `funsuite bgc-mining` runs several tools, so its --timeout-min has no TOOL_TIMEOUTS_MIN
        key and no `timeouts.` entry (Snakemake and the web runner bound each tool themselves):
        unset, every tool and the consolidation keep their own limit."""
        parser, commands = self._subparsers()
        self.assertIsNone(commands["bgc-mining"].get_default("timeout_min"))
        self.assertNotIn("bgc-mining", _TIMEOUT_COMMANDS)
        self.assertEqual(parser.parse_args(["bgc-mining", "g", "--timeout-min", "45"]).timeout_min, 45.0)
        with self.assertRaises(SystemExit):
            parser.parse_args(["bgc-mining", "g", "--timeout-min", "0"])


class TestGateVerifiesTheConfiguredRestSettings(unittest.TestCase):
    """T119 (36c): the `onstart` gate verifies ClassyFire and Deep-PK with the `classyfire:` and
    `deeppk:` sections the rules forward as flags, not with the package defaults
    (`~/.funsuite/<tool>/cache`): a configured cache directory that cannot be written stops the run at
    the gate, before an earlier rule's hours of work. NP-Classifier left the list in T191: it runs
    locally and reads no setting."""

    CACHE_SETTING = {"classyfire": "cache_dir", "deeppk": "cache_dir"}
    LISTED = {"bgc_mining": [], "chemical_classification": ["classyfire"], "bioactivity_properties": ["deeppk"]}

    def _tmp(self) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def _unwritable(self) -> str:
        """A cache directory that cannot exist: its parent is a file."""
        directory = self._tmp()
        (directory / "afile").write_text("x", encoding="utf-8")
        return str(directory / "afile" / "cache")

    def _writable(self) -> str:
        return str(self._tmp() / "cache")

    def test_onstart_hands_the_two_sections_to_the_gate(self):
        config = {
            "tools": _no_bgc_mining(
                chemical_classification=["chemical_classification"],
                bioactivity_properties=["bioactivity_properties"],
            ),
            "npclassifier": {"enabled": True},
            "classyfire": {"cache_dir": "/cf", "enabled": False},
            "deeppk": {"enabled": True, "cache_dir": "/dpk"},
        }
        settings = _gate(config)["tool_settings"]
        self.assertEqual(
            settings,
            {
                "classyfire": {"cache_dir": "/cf", "enabled": False},
                "deeppk": {"enabled": True, "cache_dir": "/dpk"},
            },
        )
        # A config without the sections still gives the two (empty: the defaults).
        self.assertEqual(_gate({"tools": _no_bgc_mining()})["tool_settings"], {tool: {} for tool in self.CACHE_SETTING})

    def test_onstart_reads_them_with_the_one_function_and_passes_them_to_the_gate(self):
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        onstart = snakefile[snakefile.index("onstart:") :]
        self.assertIn("tool_settings=rest_settings_from_config(config)", onstart[onstart.index("preflight_check_tools(") :])

    def test_a_section_that_is_not_a_mapping_is_refused(self):
        from funsuite_bgc_np.setup_tools import rest_settings_from_config

        with self.assertRaisesRegex(ValueError, "`deeppk:` section .* must be a mapping"):
            rest_settings_from_config({"deeppk": "enabled"})
        self.assertEqual(rest_settings_from_config({"classyfire": None}), {"classyfire": {}, "deeppk": {}})
        # NP-Classifier is local (T191): its section is no REST setting and is not handed to the gate.
        self.assertEqual(rest_settings_from_config({"npclassifier": {"enabled": False}}), {"classyfire": {}, "deeppk": {}})

    def test_an_unwritable_configured_cache_directory_stops_the_gate_naming_it(self):
        from funsuite_bgc_np.setup_tools import preflight_check_tools

        for tool, key in self.CACHE_SETTING.items():
            with self.subTest(tool=tool):
                bad = self._unwritable()
                with self.assertRaises(RuntimeError) as caught:
                    preflight_check_tools(
                        tools={"chemical_classification": [tool] if tool != "deeppk" else [], "bioactivity_properties": [tool] if tool == "deeppk" else []},
                        tool_settings={tool: {key: bad}},
                    )
                message = str(caught.exception)
                self.assertIn(f"Tool '{tool}' failed pre-flight verification", message)
                self.assertIn(bad, message)  # the configured directory, not ~/.funsuite/<tool>/cache
                self.assertNotIn(str(Path.home() / ".funsuite"), message)
                self.assertIn(f"The `{tool}:` section of the workflow configuration", message)

    def test_a_writable_configured_directory_passes_and_no_other_default_is_read(self):
        from funsuite_bgc_np.setup_tools import preflight_check_tools

        preflight_check_tools(
            tools=self.LISTED,
            tool_settings={tool: {"cache_dir": self._writable()} for tool in self.CACHE_SETTING},
        )

    def test_a_service_the_gate_does_not_list_is_not_checked(self):
        """`deeppk.enabled: false` leaves deeppk out of the gate's `step4` list: its settings are read, not verified."""
        from funsuite_bgc_np.setup_tools import preflight_check_tools

        preflight_check_tools(
            tools={"bgc_mining": [], "chemical_classification": [], "bioactivity_properties": []},
            tool_settings={tool: {"cache_dir": self._unwritable()} for tool in self.CACHE_SETTING},
        )

    def test_a_section_that_does_not_build_is_not_ready(self):
        from funsuite_bgc_np.setup_tools import check_tool_health

        for tool, section, expected in (
            ("deeppk", {"pred_type": "not-a-type"}, "deeppk.pred_type must be one of"),
            ("deeppk", {"timeout_s": "soon"}, "could not convert string to float"),
            ("classyfire", {"timeout_s": -1}, "timeout_s"),
        ):
            with self.subTest(tool=tool, section=section):
                health = check_tool_health(tool, settings=section)
                self.assertFalse(health["ready"])
                self.assertIn(f"Invalid {tool} configuration", health["errors"][0])
                self.assertIn(expected, health["errors"][0])

    def test_a_bad_endpoint_is_named_too(self):
        from funsuite_bgc_np.setup_tools import check_tool_health

        for tool in ("classyfire", "deeppk"):
            with self.subTest(tool=tool):
                health = check_tool_health(tool, settings={"endpoint": "ftp://x", "cache_dir": self._writable()})
                self.assertFalse(health["ready"])
                self.assertTrue(any("ftp://x" in error for error in health["errors"]))

    def test_settings_for_a_tool_that_reads_none_are_refused(self):
        from funsuite_bgc_np.setup_tools import check_tool_health, preflight_check_tools

        with self.assertRaisesRegex(ValueError, "reads no settings"):
            check_tool_health("antismash", settings={})
        with self.assertRaisesRegex(ValueError, "do not apply"):
            preflight_check_tools(tools={"bgc_mining": []}, tool_settings={"antismash": {}})
        # NP-Classifier ran through a REST section until T191 and reads none now.
        with self.assertRaisesRegex(ValueError, "reads no settings"):
            check_tool_health("npclassifier", settings={})
        with self.assertRaisesRegex(ValueError, "do not apply"):
            preflight_check_tools(tools={"chemical_classification": []}, tool_settings={"npclassifier": {}})

    def test_without_settings_the_defaults_are_checked_as_before(self):
        from funsuite_bgc_np import setup_tools
        from funsuite_bgc_np.deeppk import DeepPKConfig, check_deeppk_health

        with mock.patch("funsuite_bgc_np.deeppk.Path.home", return_value=Path(self._writable()).parent):
            default = check_deeppk_health(DeepPKConfig())
            self.assertEqual(setup_tools.check_tool_health("deeppk"), default)
            self.assertEqual(setup_tools.check_tool_health("deeppk", settings={}), default)

    def test_the_shipped_configs_hold_the_package_defaults(self):
        """The gate on the repository's own config verifies what it verified before this change."""
        from funsuite_bgc_np.classyfire import ClassyFireConfig
        from funsuite_bgc_np.deeppk import DeepPKConfig
        from funsuite_bgc_np.setup_tools import rest_settings_from_config

        self.assertIsNotNone(yaml)
        for path in (
            REPO_ROOT / "config" / "config.yaml",
            REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
        ):
            settings = rest_settings_from_config(yaml.safe_load(path.read_text(encoding="utf-8")))
            with self.subTest(path=str(path)):
                self.assertEqual(ClassyFireConfig.from_mapping(settings["classyfire"]), ClassyFireConfig())
                self.assertEqual(DeepPKConfig.from_mapping(settings["deeppk"]), DeepPKConfig())

    def test_the_gate_builds_the_config_the_rules_own_preflight_builds(self):
        """The strategy turns each section into flags and the CLI builds the config from them; the
        gate builds it from the section. The two must be one object, or the gate checks another
        endpoint or directory than the job will use."""
        from adapters.classyfire import classyfire_cli_options
        from adapters.deeppk import deeppk_bioactivity_options
        from funsuite_bgc_np import cli
        from funsuite_bgc_np.classyfire import ClassyFireConfig
        from funsuite_bgc_np.deeppk import DeepPKConfig

        sections = (
            {},
            {"enabled": True, "cache_dir": "~/elsewhere/cache", "timeout_s": 12, "max_retries": 2},
            {"endpoint": "https://example.org/x", "requests_per_second": 0.5, "cache_dir": "/abs/cache"},
        )
        parser = cli.build_parser()
        for section in sections:
            with self.subTest(section=section):
                args = parser.parse_args(
                    ["chemical-classification", "results/s",
                     *classyfire_cli_options({**section, "submit_queries": False}, prefix="--classyfire-")]
                )
                self.assertEqual(
                    cli._classyfire_config_from_args(args),
                    ClassyFireConfig.from_mapping({**section, "submit_queries": False}),
                )
                dpk = {k: v for k, v in section.items() if k not in ("requests_per_second",)}
                args = parser.parse_args(["bioactivity-properties", "results/s", *deeppk_bioactivity_options({"enabled": True, **dpk})])
                self.assertEqual(cli._deeppk_config_from_args(args), DeepPKConfig.from_mapping(dpk))


if __name__ == "__main__":
    unittest.main()


class TestRuleCommandsPassTheirLogDirectory(unittest.TestCase):
    """T129: every ``funsuite`` command a rule runs gets ``--log-dir <directory of the rule's log>``,
    so no job leaves ``logs/run-*`` in Snakemake's working directory (the directory of the rule's own
    ``logs/<sample>/<rule>.log`` holds the command's ``run-<timestamp>-<pid>/`` as well)."""

    _subparsers = staticmethod(TestThresholdsDefinedOnce._subparsers)

    #: Config an adapter's ``run`` needs to build its command.
    _ADAPTER_CONFIG = {"cassis": {"anchors": ["G1"]}}

    def _adapter_commands(self, log_file):
        """``{adapter: its command}`` for every registered adapter, run with ``log_file``."""
        commands = {}
        with tempfile.TemporaryDirectory() as tmp:
            for tool in ToolAdapterFactory.list_tools():
                adapter = ToolAdapterFactory.get_adapter(tool)
                with mock.patch.object(adapter, "_execute_command") as execute:
                    adapter.run(
                        Path("data/genomes/s1"),
                        Path(tmp) / "s1" / tool,
                        config=dict(self._ADAPTER_CONFIG.get(tool, {})),
                        threads=2,
                        log_file=log_file(tmp) if log_file else None,
                    )
                commands[tool] = execute.call_args.args[0]
        return commands

    def test_every_adapter_command_carries_the_directory_of_the_rule_log(self):
        parser, _commands = self._subparsers()
        log_dir = Path("logs") / "s1"
        commands = self._adapter_commands(lambda tmp: Path(tmp) / log_dir / "rule.log")
        self.assertEqual(set(commands), set(ToolAdapterFactory.list_tools()))
        for tool, cmd in commands.items():
            with self.subTest(adapter=tool):
                self.assertEqual(cmd[0], "funsuite")
                self.assertEqual(cmd.count("--log-dir"), 1, cmd)
                directory = cmd[cmd.index("--log-dir") + 1]
                self.assertTrue(directory.endswith(str(log_dir)), directory)
                # the real parser reads it as the command's own --log-dir
                self.assertEqual(parser.parse_args(cmd[1:]).log_dir, directory)

    def test_a_rule_without_a_log_leaves_the_command_to_resolve_its_own_directory(self):
        parser, _commands = self._subparsers()
        for tool, cmd in self._adapter_commands(None).items():
            with self.subTest(adapter=tool):
                self.assertNotIn("--log-dir", cmd)
                self.assertIsNone(parser.parse_args(cmd[1:]).log_dir)

    def test_every_module_that_builds_a_funsuite_command_adds_the_option(self):
        """A pattern check over the sources: a new adapter that builds ``["funsuite", ...]`` and never
        calls ``log_dir_options`` fails here, whether or not the test above lists it."""
        for directory, skip in (("adapters", {"base.py", "__init__.py"}), ("strategies", {"base.py", "__init__.py"})):
            for path in sorted((SCRIPTS_DIR / directory).glob("*.py")):
                if path.name in skip:
                    continue
                tree = ast.parse(path.read_text(encoding="utf-8"))
                builds_command = any(
                    isinstance(node, ast.Constant) and node.value == "funsuite" for node in ast.walk(tree)
                )
                uses_option = any(
                    isinstance(node, ast.Attribute | ast.Name)
                    and getattr(node, "attr", getattr(node, "id", None)) == "log_dir_options"
                    for node in ast.walk(tree)
                ) or any(
                    isinstance(node, ast.Call) and getattr(node.func, "id", None) == "run_step_command"
                    for node in ast.walk(tree)
                )
                with self.subTest(module=f"{directory}/{path.name}"):
                    if builds_command:
                        self.assertTrue(uses_option, f"{path} builds a funsuite command with no --log-dir")

    def test_every_strategy_command_carries_the_directory_of_the_rule_log(self):
        parser, _commands = self._subparsers()
        seen = []

        def record(cmd, **kwargs):
            seen.append(([str(part) for part in cmd], kwargs))
            return 0

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log_file = tmp / "logs" / "s1" / "rule.log"
            calls = {
                **{
                    f"structure/{name}": lambda s: s.predict(
                        tmp / "c.json", tmp / "p.json", tmp / "p.tsv", config={}, log_file=log_file, threads=2
                    )
                    for name in StrategyFactory._structure_strategies
                },
                **{
                    f"classification/{name}": lambda s: s.classify(
                        tmp / "s.json", tmp / "c.json", tmp / "c.tsv", config={}, log_file=log_file, threads=2
                    )
                    for name in StrategyFactory._classification_strategies
                },
                **{
                    f"bioactivity/{name}": lambda s: s.predict_bioactivity(
                        tmp / "s.json", tmp / "c.json", tmp / "b.json", tmp / "b.tsv", config={}, log_file=log_file, threads=2
                    )
                    for name in StrategyFactory._bioactivity_strategies
                },
                **{
                    f"mining/{name}": lambda s: s.mine(
                        tmp / "S1", tmp / "S1" / "consolidated", config={}, log_file=log_file, threads=2
                    )
                    for name in StrategyFactory._mining_strategies
                },
            }
            getters = {
                "structure": StrategyFactory.get_structure_strategy,
                "classification": StrategyFactory.get_classification_strategy,
                "bioactivity": StrategyFactory.get_bioactivity_strategy,
                "mining": StrategyFactory.get_mining_strategy,
            }
            self.assertGreaterEqual(len(calls), 6)  # ensemble/raichu/maspr, bgc_mac, ensemble, consensus
            for label, call in calls.items():
                kind, name = label.split("/")
                seen.clear()
                with mock.patch("strategies.base.run_logged_command", side_effect=record):
                    with contextlib.suppress(FileNotFoundError):  # mining: no consolidated JSON was written
                        call(getters[kind](name))
                with self.subTest(strategy=label):
                    self.assertEqual(len(seen), 1)
                    cmd, _kwargs = seen[0]
                    self.assertEqual(cmd[0], "funsuite")
                    self.assertEqual(cmd.count("--log-dir"), 1, cmd)
                    directory = cmd[cmd.index("--log-dir") + 1]
                    self.assertEqual(directory, str(log_file.parent))
                    self.assertEqual(parser.parse_args(cmd[1:]).log_dir, directory)


class TestInterProScanRunsInBgcAnnotate(unittest.TestCase):
    """Decision 41 (T316): InterProScan runs only on the proteins of the consolidated BGCs, inside the bgc_annotate job
    (interproscan_ingest), and SMIPS reads that run there. No BGC Mining rule runs either, a config that lists one in
    tools.bgc_mining stops the parse, and the standalone adapters keep wrapping `funsuite interproscan` /
    `funsuite smips` on a genome."""

    def test_no_bgc_mining_rule_runs_interproscan_or_smips(self):
        blocks = _parse_rule_blocks(RULES_DIR / "bgc_mining.smk")
        self.assertNotIn("interproscan", blocks)
        self.assertNotIn("smips_mining", blocks)
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        self.assertNotIn('expand("results/{sample}/interproscan"', snakefile)
        self.assertNotIn('expand("results/{sample}/smips"', snakefile)
        self.assertNotIn("prepare_interproscan", snakefile)
        self.assertNotIn("prepare_smips", snakefile)
        common = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
        for gone in ("get_smips_interproscan_input", "get_smips_config", "get_cassis_smips_input"):
            self.assertNotIn(gone, common)
        self.assertNotIn("interproscan", common[common.index("BGC_MINING_MINING_TOOLS = [") :].split("]", 1)[0])

    def test_listing_them_in_bgc_mining_stops_the_parse(self):
        for tools in (["antismash", "interproscan"], ["antismash", "smips"], ["interproscan", "smips"]):
            with self.subTest(tools=tools), self.assertRaises(_FakeWorkflowError) as ctx:
                _load_bgc_mining_input_functions({"tools": {"bgc_mining": tools}})
            self.assertIn("no longer run in BGC Mining: the bgc_annotate rule runs InterProScan", str(ctx.exception))
            self.assertIn("interproscan_ingest", str(ctx.exception))
        # the sections the genome-wide rules read are gone with them
        for section in ("interproscan", "smips"):
            with self.subTest(section=section), self.assertRaises(_FakeWorkflowError) as ctx:
                _load_bgc_mining_input_functions({"tools": {"bgc_mining": ["antismash"]}, section: {}})
            self.assertIn(section, str(ctx.exception))

    def test_the_bgc_annotate_rule_takes_no_interproscan_input(self):
        rule = _parse_rule_blocks(RULES_DIR / "bgc_annotate.smk")["bgc_annotate"]
        self.assertNotIn("results/{sample}/interproscan", rule)
        self.assertNotIn("smips", rule.split("output:", 1)[0].split("input:", 1)[1])
        self.assertIn("bgc_mining=get_bgc_annotate_bgc_mining_inputs", rule)
        wc = types.SimpleNamespace(sample="s1")
        for listed in (["interproscan_ingest"], ["interproscan_ingest", "localization", "transcription_factors"]):
            with self.subTest(listed=listed):
                ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": ["antismash"], "bgc_annotate": listed}})
                self.assertEqual(ns["get_bgc_annotate_bgc_mining_inputs"](wc), [])

    def test_a_reader_of_the_run_needs_its_maker_in_the_same_job(self):
        for reader in ("localization", "transcription_factors"):
            with self.subTest(reader=reader), self.assertRaises(_FakeWorkflowError) as ctx:
                _load_bgc_mining_input_functions({"tools": {"bgc_mining": [], "bgc_annotate": [reader]}})
            self.assertIn("add interproscan_ingest to tools.bgc_annotate", str(ctx.exception))

    def test_the_run_makers_and_readers_equal_the_annotators(self):
        from funsuite_bgc_np.bgc_annotate import ANNOTATORS

        ns = _load_bgc_mining_input_functions({"tools": {"bgc_mining": []}})
        makers = {annotator.provides_run: name for name, annotator in ANNOTATORS.items() if annotator.provides_run}
        readers = {name: tuple(annotator.reads_runs) for name, annotator in ANNOTATORS.items() if annotator.reads_runs}
        self.assertEqual(ns["BGC_ANNOTATE_RUN_MAKERS"], makers)
        self.assertEqual(ns["BGC_ANNOTATE_READS_RUNS"], readers)

    def test_the_standalone_adapters(self):
        adapter = ToolAdapterFactory.get_adapter("interproscan", timeout_min=600)
        captured = {}
        with mock.patch.object(adapter, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)):
            out = adapter.run(
                Path("data/genomes/s1"),
                Path("results/s1/interproscan"),
                config={"applications": ["Pfam", "DeepTMHMM2"], "skip_deep_learning": "true", "install_dir": "/ips", "precalc_lookup": "false"},
                threads=4,
                log_file=Path("logs/s1/interproscan.log"),
            )
        self.assertEqual(out, Path("results/s1/interproscan"))
        self.assertEqual(
            captured["cmd"],
            [
                "funsuite", "interproscan", "data/genomes/s1", "--output-dir", "results/s1", "--cpus", "4",
                "--install-dir", "/ips", "--applications", "Pfam,DeepTMHMM2", "--skip-deep-learning",
                "--timeout-min", "600", "--log-dir", "logs/s1",
            ],
        )
        smips = ToolAdapterFactory.get_adapter("smips")
        for config, expected in (
            ({"interproscan_run": True, "applications": ["Pfam"]}, ["--interproscan-run", "--applications", "Pfam"]),
            ({"interproscan_tsv": "/t.tsv", "interproscan_run": True}, ["--interproscan-tsv", "/t.tsv"]),
        ):
            with self.subTest(config=config), mock.patch.object(
                smips, "_execute_command", side_effect=lambda cmd, log_file=None, **kw: captured.update(cmd=cmd)
            ):
                smips.run(Path("data/genomes/s1"), Path("results/s1/smips"), config=config)
                self.assertEqual(captured["cmd"][5:], expected)

    def test_the_adapter_reads_a_switch_as_the_package_does(self):
        from adapters.interproscan import _is_true

        from funsuite_bgc_np.setup_tools import _setting_is_true

        for value in (True, False, None, "true", "TRUE ", "yes", "on", "1", "false", "no", 0, 1, [], "maybe"):
            with self.subTest(value=value):
                self.assertEqual(_is_true(value), _setting_is_true(value))