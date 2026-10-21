"""T250: the workflow config names every step by its function, and a numbered key is never read.

Decision 30 (and decision 39, §7 Q2 and Q3 of `docs/pipeline_five_steps.md`): the tool lists are
`tools.bgc_mining` ... `tools.bioactivity_properties`, the time limits `timeouts.chemical_structure` ...
and the settings the top-level sections `chemical_structure:`, `chemical_classification:` and
`bioactivity_properties:`. The numbered keys are removed with no alias and no message of their own:
an unknown top-level, `tools:` or `timeouts:` key stops the workflow when it is parsed, with one generic
message, so a config written for the earlier layout never runs a step with another step's settings.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SMK = REPO_ROOT / "workflow" / "rules" / "common.smk"
SNAKEFILE = REPO_ROOT / "workflow" / "Snakefile"
SHIPPED_CONFIGS = (
    REPO_ROOT / "config" / "config.yaml",
    REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml",
)

#: The step ids of the config (snake_case), in pipeline order (decision 30).
STEP_IDS = ("bgc_mining", "bgc_annotate", "chemical_structure", "chemical_classification", "bioactivity_properties")
#: The steps after BGC Mining whose list runs the step when it holds the step's own id (Q2).
TARGET_STEPS = {
    "chemical_structure": "results/{sample}/chemical_structure/chemical_structure.json",
    "chemical_classification": "results/{sample}/chemical_classification/chemical_classification.json",
    "bioactivity_properties": "results/{sample}/bioactivity_properties/bioactivity_properties.json",
}
#: The earlier spellings, written here only to prove that nothing reads them.
NUMBERED = {"step1": "bgc_mining", "step2": "chemical_structure", "step3": "chemical_classification", "step4": "bioactivity_properties"}
OLD_ENTRIES = {"chemical_structure": ("structure", "maspr"), "chemical_classification": ("classify",), "bioactivity_properties": ("bioactivity", "predict")}
NUMBERED_KEY = re.compile(r"^step[1-4](_(engine|method|model))?$")
#: Section and time-limit keys of the later steps back in their numbered spelling.
NUMBERED_KEY_FOR = {new: num for num, new in NUMBERED.items() if num != "step1"}


class _WorkflowError(Exception):
    """Stands in for snakemake.exceptions.WorkflowError when exec'ing common.smk."""


def _tuple_of(source: str, name: str) -> tuple[str, ...]:
    """The literal tuple assigned to ``name`` in a Python or Snakemake source."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return tuple(ast.literal_eval(node.value))
    raise AssertionError(f"{name} is not assigned in the source")


def _parse_common(config: dict) -> dict:
    """Execute the parse-time checks of common.smk (from the Step 1 producers on) against ``config``."""
    text = COMMON_SMK.read_text(encoding="utf-8")
    namespace = {"config": config, "WorkflowError": _WorkflowError}
    exec(compile(text[text.index("BGC_MINING_MINING_TOOLS = [") :], str(COMMON_SMK), "exec"), namespace)
    return namespace


def _refusal(config: dict) -> str:
    try:
        _parse_common(config)
    except _WorkflowError as error:
        return str(error)
    raise AssertionError(f"common.smk accepted {config!r}")


def _targets(config: dict) -> list[str]:
    """TARGETS as the Snakefile builds them for one sample ``s``."""
    text = SNAKEFILE.read_text(encoding="utf-8")
    block = text[text.index("ENABLED_TOOLS = ") : text.index("rule all:")]
    from funsuite_bgc_np.bgc_annotate import annotators_for_bgc_mining

    tools = config.get("tools") or {}
    namespace = {
        "config": config,
        # common.smk's function (test_annotation_antismash_harvest.py keeps the two equal)
        "_bgc_annotate_annotators": lambda: tools["bgc_annotate"]
        if "bgc_annotate" in tools
        else annotators_for_bgc_mining(tools.get("bgc_mining", ["antismash", "consolidate"])),
        "GENOMES": ["s"],
        "expand": lambda pattern, sample: [pattern.format(sample=name) for name in sample],
    }
    exec(compile(block, str(SNAKEFILE), "exec"), namespace)
    return namespace["TARGETS"]


def _shipped(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _earlier_layout(config: dict) -> dict:
    """``config`` written back in the numbered layout: what a config made before T250 holds."""
    old = {NUMBERED_KEY_FOR.get(key, key): value for key, value in config.items()}
    old["tools"] = {
        {new: num for num, new in NUMBERED.items()}.get(key, key): value
        for key, value in config["tools"].items()
        if key != "bgc_annotate"
    }
    old["tools"]["step2"], old["tools"]["step3"], old["tools"]["step4"] = ["structure"], ["classify"], ["bioactivity"]
    old["timeouts"] = {NUMBERED_KEY_FOR.get(key, key): value for key, value in config["timeouts"].items()}
    return old



class TestShippedConfigs(unittest.TestCase):
    def test_every_step_is_named_by_its_function(self):
        common = COMMON_SMK.read_text(encoding="utf-8")
        tools_keys = _tuple_of(common, "TOOLS_CONFIG_KEYS")
        self.assertEqual(tools_keys, STEP_IDS)
        for path in SHIPPED_CONFIGS:
            with self.subTest(config=str(path.relative_to(REPO_ROOT))):
                config = _shipped(path)
                self.assertEqual(tuple(config["tools"]), STEP_IDS)
                # the built annotators the specification runs by default (T267-T278)
                self.assertEqual(
                    config["tools"]["bgc_annotate"],
                    [
                        "antismash_harvest",
                        "interproscan_ingest",
                        "context_ingest",
                        "reference_homology",
                        "eggnog_mapper",
                        "dbcan",
                        "merops",
                        "tcdb",
                        "localization",
                        "transcription_factors",
                        "catalytic_integrity",
                        "p450",
                    ],
                )
                for step in TARGET_STEPS:
                    self.assertEqual(config["tools"][step], [step])  # the entry is the step's own id (Q2)
                    self.assertIn(step, config)  # its settings section
                for step in ("chemical_structure", "chemical_classification", "bioactivity_properties"):
                    if "timeouts" in config:
                        self.assertIn(step, config["timeouts"])

    def test_no_numbered_key_is_left_anywhere(self):
        def keys(node, where=""):
            if isinstance(node, dict):
                for key, value in node.items():
                    yield f"{where}{key}", str(key)
                    yield from keys(value, f"{where}{key}.")

        for path in SHIPPED_CONFIGS:
            with self.subTest(config=str(path.relative_to(REPO_ROOT))):
                numbered = [full for full, key in keys(_shipped(path)) if NUMBERED_KEY.match(key)]
                self.assertEqual(numbered, [])

    def test_the_known_keys_are_what_the_shipped_configs_and_the_table_hold(self):
        common = COMMON_SMK.read_text(encoding="utf-8")
        top = _tuple_of(common, "CONFIG_TOP_LEVEL_KEYS")
        timeouts = _tuple_of(common, "TIMEOUT_CONFIG_KEYS")
        for path in SHIPPED_CONFIGS:
            with self.subTest(config=str(path.relative_to(REPO_ROOT))):
                config = _shipped(path)
                self.assertLessEqual(set(config), set(top))
                self.assertLessEqual(set(config.get("timeouts") or {}), set(timeouts))
                _parse_common(config)  # parses as shipped
        self.assertEqual(set(timeouts), set(TOOL_TIMEOUTS_MIN))
        self.assertEqual([key for key in TOOL_TIMEOUTS_MIN if NUMBERED_KEY.match(key)], [])
        self.assertLessEqual({"chemical_structure", "chemical_classification", "bioactivity_properties"}, set(TOOL_TIMEOUTS_MIN))
        # BGC Mining has no section of its own (its tools have theirs); every later step has one.
        self.assertLessEqual(set(STEP_IDS) - {"bgc_mining"}, set(top))

    def test_every_section_the_workflow_reads_is_a_known_top_level_key(self):
        """A section a rule, script or the onstart gate reads must be known, or its own check would refuse it."""
        top = set(_tuple_of(COMMON_SMK.read_text(encoding="utf-8"), "CONFIG_TOP_LEVEL_KEYS"))
        read: set[str] = set()
        sources = [*(REPO_ROOT / "workflow").rglob("*.smk"), SNAKEFILE, REPO_ROOT / "src" / "funsuite_bgc_np" / "setup_tools.py"]
        for source in sources:
            text = source.read_text(encoding="utf-8")
            read.update(re.findall(r'\bconfig\.get\(\s*"([a-z0-9_]+)"', text))
            read.update(re.findall(r'\bconfig\["([a-z0-9_]+)"\]', text))
            read.update(re.findall(r'\brule_cpus\(\s*"([a-z0-9_]+)"', text))
        self.assertIn("chemical_structure", read)
        self.assertEqual(sorted(read - top), [])


class TestAnUnknownKeyStopsTheParse(unittest.TestCase):
    def test_a_config_in_the_earlier_layout_stops_before_any_step_runs(self):
        old = _earlier_layout(_shipped(SHIPPED_CONFIGS[0]))
        message = _refusal(old)
        self.assertIn("Unknown key(s) at the top level of the config: step2, step3, step4.", message)
        self.assertIn("Unknown key(s) in the 'tools' config section: step1, step2, step3, step4.", message)
        self.assertIn("config/README.md", message)

    def test_each_numbered_key_alone_is_refused(self):
        for config, where in (
            ({"tools": {"step2": ["structure"]}}, "in the 'tools' config section: step2."),
            ({"step3": {"method": "bgc_mac"}}, "at the top level of the config: step3."),
            ({"step2_engine": "maspr"}, "at the top level of the config: step2_engine."),
            ({"step4_model": "ensemble"}, "at the top level of the config: step4_model."),
            ({"timeouts": {"step2": 60}}, "in the 'timeouts' config section: step2."),
        ):
            with self.subTest(config=config):
                self.assertIn(f"Unknown key(s) {where}", _refusal(config))

    def test_the_message_is_generic_and_names_no_replacement(self):
        """A numbered key gets exactly the words of any other unknown key: no alias, no message of its own."""
        for section, make in (
            ("top", lambda key: {key: {}}),
            ("tools", lambda key: {"tools": {key: []}}),
        ):
            with self.subTest(section=section):
                numbered = _refusal(make("step2"))
                typo = _refusal(make("stpe2"))
                self.assertEqual(numbered.replace("step2", "<key>"), typo.replace("stpe2", "<key>"))
                for new in ("chemical_structure", "bgc_mining"):
                    self.assertNotIn(f"step2 -> {new}", numbered)
                self.assertNotRegex(numbered.split("Known keys:")[0], r"renamed|alias|replaced|use ")

    def test_the_new_keys_parse(self):
        _parse_common(
            {
                "tools": {step: [] for step in STEP_IDS},
                "timeouts": {"chemical_structure": 10, "chemical_classification": 10, "bioactivity_properties": 10},
                "chemical_structure": {"engine": "ensemble", "paras": {"enabled": False}},
                "chemical_classification": {"method": "bgc_mac", "chamois": {"enabled": False}},
                "bioactivity_properties": {"model": "ensemble", "admet_ai": {"enabled": True}},
                "bgc_annotate": {},
            }
        )
        _parse_common({})  # no section at all: the workflow's defaults

    def test_the_retired_structure_keys_are_still_refused_in_their_renamed_section(self):
        message = _refusal({"chemical_structure": {"maspr_startup_timeout": 900}})
        self.assertIn("Removed key(s) in the 'chemical_structure' config section", message)
        self.assertIn("timeouts.chemical_structure", message)
        message = _refusal({"chemical_structure": {"paras": {"enabled": True, "model": "nope"}}})
        self.assertIn("config key 'chemical_structure.paras.model'", message)


class TestTheStepListsSelectTheSteps(unittest.TestCase):
    def test_the_step_id_runs_the_step_and_the_defaults_run_every_step(self):
        expected = [pattern.format(sample="s") for pattern in TARGET_STEPS.values()]
        for config in ({}, {"tools": {step: [step] for step in TARGET_STEPS}}, _shipped(SHIPPED_CONFIGS[0])):
            with self.subTest(config=sorted(config.get("tools", {}))):
                targets = _targets(config)
                for target in expected:
                    self.assertIn(target, targets)

    def test_an_earlier_entry_selects_no_step(self):
        """`structure`, `maspr`, `classify`, `bioactivity` and `predict` were the entries of the numbered lists (Q2):
        under the new keys they select nothing (the gate only verifies a listed tool name). BGC Annotate runs on every
        sample (T265), whatever its list holds: its target is the one left."""
        for step, entries in OLD_ENTRIES.items():
            for entry in entries:
                with self.subTest(step=step, entry=entry):
                    targets = _targets({"tools": {"bgc_mining": [], **{other: [] for other in TARGET_STEPS}, step: [entry]}})
                    self.assertEqual(targets, ["results/s/bgc_annotate/bgc_annotate.json"])

    def test_a_numbered_list_would_run_the_defaults_so_the_parse_stops_first(self):
        """The Snakefile reads only the new keys: a numbered list is not read and the defaults would run in its place
        (every later step, whatever the old list said). That is why common.smk refuses it before any target is built."""
        numbered = {"tools": {"step1": ["antismash"], "step2": [], "step3": [], "step4": []}}
        self.assertEqual(_targets(numbered), _targets({"tools": {}}) + [])  # the old lists are not read
        self.assertIn("Unknown key(s) in the 'tools' config section: step1, step2, step3, step4.", _refusal(numbered))


class TestNoReaderOfANumberedKey(unittest.TestCase):
    """No code reads a numbered config key, and no text the user reads names one as a setting."""

    #: Spellings of a numbered config key (the persisted names, `metadata.parameters.chemical_structure...` included, are T252's: `tests/test_report_names.py`).
    SPELLINGS = re.compile(
        r"\btools\.step[1-4]\b|\btimeouts\.step[1-4]\b"
        r"|\bstep2\.(engine|maspr_\w+|paras|mem_mb|time_min|threads)\b"
        r"|\bstep3\.(method|chamois|mem_mb|time_min|threads)\b"
        r"|\bstep4\.(model|admet_ai|mem_mb|time_min|threads)\b"
        r"|[\"']step[2-4]_(engine|method|model)[\"']|^\s*step[2-4]_(engine|method|model):"
    )
    READERS = re.compile(
        r'config\.get\(\s*"step[1-4]"|config\["step[1-4]"\]|ENABLED_TOOLS\.get\(\s*"step[1-4]"'
        r'|rule_cpus\(\s*"step|rule_timeout_min\([^)]*"step|timeout_key="step|TimeLimit\.start\(\s*"step'
        r'|TOOL_TIMEOUTS_MIN\["step'
    )

    def _files(self):
        roots = [REPO_ROOT / "workflow", REPO_ROOT / "src", REPO_ROOT / "config", REPO_ROOT / "web" / "src"]
        for root in roots:
            for path in root.rglob("*"):
                if path.suffix in {".py", ".smk", ".yaml", ".md", ".ts", ".tsx"} or path.name == "Snakefile":
                    yield path
        yield REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"
        yield REPO_ROOT / "README.md"
        yield REPO_ROOT / "CLAUDE.md"
        yield REPO_ROOT / "AGENTS.md"
        yield from (REPO_ROOT / ".claude").rglob("*.md")
        for path in (REPO_ROOT / "docs").glob("*.md"):
            if path.name != "pipeline_five_steps.md":  # the rename table names the old keys on purpose
                yield path

    def test_nothing_reads_or_names_a_numbered_key(self):
        found = []
        for path in self._files():
            if "node_modules" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), 1):
                if self.SPELLINGS.search(line) or self.READERS.search(line):
                    found.append(f"{path.relative_to(REPO_ROOT)}:{number}: {line.strip()[:120]}")
        self.assertEqual(found, [])

    def test_the_scan_sees_a_numbered_reader(self):
        for line in (
            'cfg = config.get("step2", {})',
            "the limit is timeouts.step3",
            'rule_cpus("step4")',
            "step2.engine",
            'config.get("step2_engine")',
            "step3_method: bgc_mac",
        ):
            with self.subTest(line=line):
                self.assertTrue(self.SPELLINGS.search(line) or self.READERS.search(line))
        self.assertIsNone(self.SPELLINGS.search("metadata.parameters.step2.routing"))


class TestARealDryRun(unittest.TestCase):
    """The same through `snakemake -n` of workflow/Snakefile in a temporary directory: nothing runs."""

    def _dry_run(self, directory: Path, configfile: Path) -> subprocess.CompletedProcess:
        command = [
            sys.executable, "-m", "snakemake", "-n",
            "--snakefile", str(SNAKEFILE),
            "--configfile", str(configfile),
            "--directory", str(directory),
            "--config", f"samples={directory / 'no-sheet.tsv'}",
        ]  # fmt: skip
        env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
        return subprocess.run(command, capture_output=True, text=True, env=env, timeout=300, check=False)

    def test_an_earlier_config_stops_the_dry_run_and_the_shipped_one_plans_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            genome = directory / "data" / "genomes" / "gen_a"
            genome.mkdir(parents=True)
            (genome / "gen_a.gbk").write_text("LOCUS\n", encoding="utf-8")

            old = directory / "old.yaml"
            old.write_text(yaml.safe_dump(_earlier_layout(_shipped(SHIPPED_CONFIGS[0]))), encoding="utf-8")
            result = self._dry_run(directory, old)
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("WorkflowError", output)
            self.assertIn("Unknown key(s) at the top level of the config: step2, step3, step4.", output)
            self.assertIsNone(re.search(r"^chemical_structure\s+1$", output, re.M), output)  # no job was planned

            result = self._dry_run(directory, SHIPPED_CONFIGS[0])
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            for rule in ("chemical_structure", "chemical_classification", "bioactivity_properties"):
                self.assertRegex(output, rf"(?m)^{rule}\s+1$")  # a job of the rule is planned


if __name__ == "__main__":
    unittest.main()
