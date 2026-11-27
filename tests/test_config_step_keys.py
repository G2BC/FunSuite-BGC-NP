"""T250: the workflow config names every step by its function, and a numbered key is never read.

Decision 30 (and decision 39, §7 Q2 and Q3 of `docs/pipeline_five_steps.md`): the tool lists are
`tools.bgc_mining` ... `tools.bioactivity_properties`, the time limits `timeouts.chemical_structure` ...
and the settings the top-level sections `chemical_structure:`, `chemical_classification:` and
`bioactivity_properties:`. The numbered keys are removed with no alias and no message of their own:
an unknown top-level, `tools:` or `timeouts:` key stops the workflow when it is parsed, with one generic
message, so a config written for the earlier layout never runs a step with another step's settings.

T367 (decision 42, SUBKEYS option A): an unknown key inside any section (`chemical_structure.engin`) is refused
the same way. `CONFIG_SECTION_KEYS` of common.smk lists each section's keys; the tests below keep every entry equal
to what the workflow's readers read in that section, measured on the readers themselves.
"""

from __future__ import annotations

import ast
import copy
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from funsuite_bgc_np.defaults import FIXED_SECTIONS, SETTABLE_KEYS_OF_FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SMK = REPO_ROOT / "workflow" / "rules" / "common.smk"
SNAKEFILE = REPO_ROOT / "workflow" / "Snakefile"
RULES_DIR = REPO_ROOT / "workflow" / "rules"
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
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


def _parse_common(config: dict, *, without: tuple[str, ...] = ()) -> dict:
    """Execute the parse-time checks of common.smk (from the BGC Mining producers on) against ``config``.

    ``without`` names module-level calls (``"_check_config_keys()"``) left out of the run.
    """
    text = COMMON_SMK.read_text(encoding="utf-8")
    text = text[text.index("BGC_MINING_MINING_TOOLS = [") :]
    for call in without:
        assert text.count(f"\n{call}\n") == 1, call
        text = text.replace(f"\n{call}\n", "\n")
    namespace = {"config": config, "WorkflowError": _WorkflowError}
    exec(compile(text, str(COMMON_SMK), "exec"), namespace)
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
    from funsuite_bgc_np.results_layout import snakemake_path

    tools = config.get("tools") or {}
    namespace = {
        "config": config,
        # common.smk's function (test_annotation_antismash_harvest.py keeps the two equal)
        "_bgc_annotate_annotators": lambda: tools["bgc_annotate"]
        if "bgc_annotate" in tools
        else annotators_for_bgc_mining(tools.get("bgc_mining", ["antismash", "consolidate"])),
        "GENOMES": ["s"],
        "L": snakemake_path,  # common.smk's `L` (T623): the layout of a path of the workflow
        # common.smk's switch of Gene Prediction (T552): the targets of a config without `gene_prediction.enabled` are what they were
        "GENE_PREDICTION_ENABLED": bool((config.get("gene_prediction") or {}).get("enabled")),
        # and its starfish switch (T569; implied by Gene Prediction since T628): starfish ran in Gene Prediction, so BGC Mining plans no starfish job
        "GENE_PREDICTION_STARFISH": bool((config.get("gene_prediction") or {}).get("enabled")),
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
                "chemical_classification": {"method": "bgc_mac", "bgc_mac": {"enabled": False}, "chamois": {"enabled": False}},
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
        sample (T265), whatever its list holds, and so does the merged dataset (T368): their two targets are the ones left."""
        for step, entries in OLD_ENTRIES.items():
            for entry in entries:
                with self.subTest(step=step, entry=entry):
                    targets = _targets({"tools": {"bgc_mining": [], **{other: [] for other in TARGET_STEPS}, step: [entry]}})
                    self.assertEqual(targets, ["results/s/bgc_annotate/bgc_annotate.json", "results/s/merged/fungi_bgc_merged.json", "results/s/h_final_output/s.json"])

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


def _section_keys() -> dict[str, tuple[str, ...]]:
    """``CONFIG_SECTION_KEYS`` of common.smk: the known keys of every config section, by its dotted path."""
    return _parse_common({})["CONFIG_SECTION_KEYS"]


def _with_key(path: str, key: str, value: object = 1) -> dict:
    """A config that sets ``key`` in the section at the dotted ``path`` and nothing else."""
    config: dict = {}
    node = config
    for name in path.split("."):
        node = node.setdefault(name, {})
    node[key] = value
    return config


def _typo(known: tuple[str, ...]) -> str:
    """A misspelling of the section's first key (``engine`` -> ``engin``), as a user would make it."""
    typo = known[0][:-1]
    assert typo not in known
    return typo


class _Asked(dict):
    """A config section that records every key its reader asks for (``get``, ``[]``, ``in``)."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.asked: set[str] = set()

    def get(self, key, default=None):
        self.asked.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.asked.add(key)
        return super().__getitem__(key)

    def __contains__(self, key) -> bool:
        self.asked.add(key)
        return super().__contains__(key)


#: Keys a rule script sets in a section before its adapter or strategy reads it, never from the config:
#: `antismash_dir` (run_mining_tool.py, from the rule's `antismash` input, T260), `standalone_cassis_dir`
#: (run_mining_tool.py, from the `icsbgc_mining` rule's `cassis` input, T321) and `timeout_min`
#: (run_structure_prediction.py, from `timeouts.chemical_structure`, T88). A config that sets one is refused.
SCRIPT_SET_KEYS = {
    "antismash_dir": "run_mining_tool.py",
    "standalone_cassis_dir": "run_mining_tool.py",
    "timeout_min": "run_structure_prediction.py",
}

#: The rule params that hand a whole config section to an adapter or strategy, as `<param>=config.get("<section>", {})`
#: (optionally `.get("<nested>", {})`): the section's readers are then the code below, measured with `_Asked`.
R_HANDOFF = re.compile(
    r'(\w+)=(?:lambda wildcards:\s*)?config\.get\(\s*"(\w+)",\s*\{\}\s*\)(?:\.get\(\s*"(\w+)",\s*\{\}\s*\))?\s*,'
)
#: Reads of one key of a section in a rule file or in the Snakefile.
R_GET = re.compile(r'config\.get\(\s*"(\w+)"\s*(?:,\s*\{\}\s*)?\)\s*\.get\(\s*"(\w+)"')
R_OR = re.compile(r'\(\s*config\.get\(\s*"(\w+)"\s*\)\s*or\s*\{\}\s*\)\s*\.get\(\s*"(\w+)"')
R_SUB = re.compile(r'config\["(\w+)"\]\["(\w+)"\]')
R_CPUS = re.compile(r'\brule_cpus\(\s*"(\w+)"')
R_ALIAS = re.compile(r'(\w+)\s*=\s*config\.get\(\s*"(\w+)"\s*\)\s*or\s*\{\}')
R_LOOP = re.compile(r'\(config\.get\(tool\) or \{\}\)\.get\("(\w+)"\)\s*for tool in \(([^)]*)\)')
R_TOOLS = re.compile(r'config\.get\(\s*"tools"\s*,\s*\{\}\s*\)')
R_ANY = re.compile(r"\bconfig(?:\.get\(|\[)")


def _rule_and_snakefile_reads() -> tuple[dict[str, set[str]], dict[tuple[str, str], str]]:
    """``({section path: keys read}, {(param, section path): adapter name})`` of the rule files and the Snakefile.

    Every ``config.get(`` / ``config[`` of those files must be one of the forms above, so a read written another way
    fails here instead of being missed.
    """
    reads: dict[str, set[str]] = {}
    handoffs: dict[tuple[str, str], str] = {}
    sources = [path for path in sorted(RULES_DIR.glob("*.smk")) if path.name != "common.smk"] + [SNAKEFILE]
    for source in sources:
        text = source.read_text(encoding="utf-8")
        covered: list[tuple[int, int]] = []
        found: list[tuple[str, str]] = []  # (section, key) read
        for pattern in (R_GET, R_OR, R_SUB):
            for match in pattern.finditer(text):
                found.append((match.group(1), match.group(2)))
                covered.append(match.span())
        for match in R_CPUS.finditer(text):
            found.append((match.group(1), "threads"))
            covered.append(match.span())
        for match in R_ALIAS.finditer(text):
            covered.append(match.span())
            for read in re.finditer(rf'\b{match.group(1)}\.get\(\s*"(\w+)"', text):
                found.append((match.group(2), read.group(1)))
        for match in R_LOOP.finditer(text):
            found.extend((section, match.group(1)) for section in re.findall(r'"(\w+)"', match.group(2)))
            covered.append(match.span())
        for section, key in found:
            reads.setdefault(section, set()).add(key)
        for match in R_TOOLS.finditer(text):
            covered.append(match.span())  # the tool lists: TOOLS_CONFIG_KEYS, tested on their own
        for match in R_HANDOFF.finditer(text):
            covered.append(match.span())
            param, section, nested = match.groups()
            path = f"{section}.{nested}" if nested else section
            start = text.rfind("\nrule ", 0, match.start())
            end = text.find("\nrule ", match.end())
            tool = re.search(r'tool_name="(\w+)"', text[start : end if end != -1 else len(text)])
            handoffs[(param, path)] = tool.group(1) if tool else ""
        loose = [
            text.count("\n", 0, match.start()) + 1
            for match in R_ANY.finditer(text)
            if not any(start <= match.start() < end for start, end in covered)
        ]
        assert not loose, f"{source.name}: config read in a form the test does not know, line(s) {loose}"
    return reads, handoffs


def _full_section(path: str, keys: dict[str, tuple[str, ...]], shipped: dict) -> _Asked:
    """Every known key of the section at ``path`` set, with the shipped value when there is one; every opt-in switch
    on, so that the reader reaches the keys it reads only when its tool runs."""
    shipped_section: object = shipped
    for name in path.split("."):
        shipped_section = shipped_section.get(name) if isinstance(shipped_section, dict) else None
    shipped_section = shipped_section if isinstance(shipped_section, dict) else {}
    section = _Asked()
    for key in keys[path]:
        if f"{path}.{key}" in keys:
            dict.__setitem__(section, key, _full_section(f"{path}.{key}", keys, shipped))
        elif key == "enabled":
            dict.__setitem__(section, key, True)
        elif key in shipped_section:
            dict.__setitem__(section, key, copy.deepcopy(shipped_section[key]))
        else:
            dict.__setitem__(section, key, 2 if key == "threads" else "1")
    return section


def _sections_of(config: dict, keys: dict[str, tuple[str, ...]]) -> dict[str, _Asked]:
    """The ``_Asked`` section of ``config`` at every path of ``keys`` that it holds."""
    found = {}
    for path in keys:
        node: object = config
        for name in path.split("."):
            node = node.get(name) if isinstance(node, dict) else None
        if isinstance(node, _Asked):
            found[path] = node
    return found


#: The sections the readers below are measured on: every section of `CONFIG_SECTION_KEYS` but the three that are
#: tested on their own (`tools:` and `timeouts:` against TOOL_TIMEOUTS_MIN and the steps, `containers:` against
#: CONTAINERIZED_TOOLS).
NOT_MEASURED = ("containers", "tools", "timeouts")


class TestEverySectionKnowsItsKeys(unittest.TestCase):
    """T367: `CONFIG_SECTION_KEYS` holds, for every section, exactly the keys the workflow reads in it."""

    def test_every_mapping_section_has_an_entry(self):
        keys = _section_keys()
        top = _tuple_of(COMMON_SMK.read_text(encoding="utf-8"), "CONFIG_TOP_LEVEL_KEYS")
        self.assertEqual(sorted(set(top) - {"samples", "use_container"}), sorted({path.split(".")[0] for path in keys}))
        for path in keys:
            parent, _, name = path.rpartition(".")
            if parent:
                self.assertIn(name, keys[parent], path)  # a nested section is a key of its parent
            self.assertEqual(len(set(keys[path])), len(keys[path]), path)
        namespace = _parse_common({})
        self.assertEqual(keys["tools"], namespace["TOOLS_CONFIG_KEYS"])
        self.assertEqual(keys["timeouts"], namespace["TIMEOUT_CONFIG_KEYS"])
        self.assertEqual(keys["containers"], namespace["CONTAINERIZED_TOOLS"])
        self.assertEqual(keys["consolidation"], namespace["CONSOLIDATION_CONFIG_KEYS"])
        self.assertEqual(keys["bgc_annotate"], namespace["BGC_ANNOTATE_CONFIG_KEYS"])
        self.assertEqual(keys["chemical_structure.paras"], namespace["CHEMICAL_STRUCTURE_PARAS_KEYS"])
        self.assertEqual(keys["bgc_annotate.cupp"], namespace["BGC_ANNOTATE_CUPP_KEYS"])
        self.assertEqual(keys["bgc_annotate.structure_search"], namespace["BGC_ANNOTATE_STRUCTURE_SEARCH_KEYS"])
        self.assertEqual(keys["bgc_annotate.hitec"], namespace["BGC_ANNOTATE_HITEC_KEYS"])
        self.assertEqual(keys["bgc_annotate.contp"], namespace["BGC_ANNOTATE_CONTP_KEYS"])
        self.assertEqual(keys["bgc_annotate.eggnog_mapper"], namespace["BGC_ANNOTATE_EGGNOG_MAPPER_KEYS"])
        self.assertEqual(keys["bgc_annotate.deeptmhmm2"], namespace["BGC_ANNOTATE_DEEPTMHMM2_KEYS"])
        rule_keys = set(namespace["RULE_CONFIG_KEYS"])
        self.assertEqual(rule_keys, {"threads", "mem_mb", "time_min"})
        for path in ("antismash", "fbgm", "funbgcex", "icsbgc", "cassis", "starfish", "corefinder", "mibig_blast",
                     "bigscape", "consolidation", "bgc_annotate", "chemical_structure", "chemical_classification",
                     "bioactivity_properties"):  # fmt: skip
            self.assertLessEqual(rule_keys, set(keys[path]), path)  # the section of a rule

    def test_the_adapters_own_key_lists_agree(self):
        """Where an adapter declares the keys of its section, the entry is that list."""
        from adapters.classyfire import CLASSYFIRE_OPTION_KEYS
        from adapters.deeppk import DEEPPK_OPTION_KEYS
        from adapters.starfish import ALLOWED_CONFIG_KEYS

        keys = _section_keys()
        self.assertEqual(set(keys["starfish"]), set(ALLOWED_CONFIG_KEYS))  # the adapter refuses any other key too
        self.assertEqual(set(keys["classyfire"]), {"enabled", "submit_queries", *(key for key, _ in CLASSYFIRE_OPTION_KEYS)})
        self.assertEqual(set(keys["deeppk"]), {"enabled", *(key for key, _ in DEEPPK_OPTION_KEYS)})

    def test_every_key_the_shipped_configs_set_is_known(self):
        keys = _section_keys()
        top = set(_tuple_of(COMMON_SMK.read_text(encoding="utf-8"), "CONFIG_TOP_LEVEL_KEYS"))

        def walk(node: dict, path: str = ""):
            for key, value in node.items():
                full = f"{path}.{key}" if path else str(key)
                yield path, str(key), full, value
                if isinstance(value, dict):
                    yield from walk(value, full)

        for config_path in SHIPPED_CONFIGS:
            with self.subTest(config=str(config_path.relative_to(REPO_ROOT))):
                config = _shipped(config_path)
                for parent, key, full, value in walk(config):
                    self.assertIn(key, keys[parent] if parent else top, full)
                    if isinstance(value, dict):
                        self.assertIn(full, keys, f"{full} is a section with no entry")
                _parse_common(config)  # and the config parses as shipped
                self.assertNotIn("dirs", config)  # removed in T378: nothing read it

    def test_every_key_of_the_package_defaults_is_known(self):
        """A threshold the `funsuite` flags take from TOOL_DEFAULTS is set under the section of the same name; a
        constant of a fixed section (BGC Annotate's thresholds, the structure routing) is no config key, so it is
        refused like any other unknown key."""
        keys = _section_keys()
        for section, defaults in TOOL_DEFAULTS.items():
            if section in FIXED_SECTIONS:  # constants of the code: no config key sets them, but the few listed as settable (T552)
                settable = set(SETTABLE_KEYS_OF_FIXED_SECTIONS.get(section, ()))
                self.assertEqual(set(defaults) & set(keys.get(section, ())), settable, section)
                continue
            with self.subTest(section=section):
                self.assertLessEqual(set(defaults), set(keys[section]))

    def test_each_entry_is_exactly_what_its_readers_read(self):
        """The keys read in each section, measured on every reader, equal its entry: the rule's params, resources
        and `rule_cpus`, the Snakefile's onstart gate (regular expressions over those files), the adapter or
        strategy the rule hands the whole section to, the gate's helpers, the REST services' `from_mapping` and the
        checks of common.smk (run on sections that record what is asked)."""
        from factory import StrategyFactory, ToolAdapterFactory
        from funsuite_bgc_np import classyfire, deeppk, setup_tools

        keys = _section_keys()
        namespace = _parse_common({})
        retired = {
            "chemical_structure": set(namespace["RETIRED_CHEMICAL_STRUCTURE_KEYS"]),
            "npclassifier": set(namespace["RETIRED_NPCLASSIFIER_KEYS"]),
        }
        read, handoffs = _rule_and_snakefile_reads()
        mining = {section: tool for (param, section), tool in handoffs.items() if param == "extra_config"}
        self.assertEqual(
            sorted(handoffs),
            sorted(
                [("extra_config", section) for section in mining]
                + [
                    ("chemical_structure_config", "chemical_structure"),
                    ("npclassifier", "npclassifier"),
                    ("classyfire", "classyfire"),
                    ("chamois", "chemical_classification.chamois"),
                    ("bgc_mac", "chemical_classification.bgc_mac"),
                    ("admet_ai", "bioactivity_properties.admet_ai"),
                    ("deeppk", "deeppk"),
                ]
            ),
            "a rule hands a section to a reader this test does not measure",
        )
        self.assertEqual(sorted(mining), sorted(["antismash", "fbgm", "funbgcex", "icsbgc", "cassis", "starfish", "corefinder"]))

        shipped = _shipped(SHIPPED_CONFIGS[0])

        def full_config() -> dict:
            config = {path: _full_section(path, keys, shipped) for path in keys if "." not in path and path not in NOT_MEASURED}
            config["tools"] = copy.deepcopy(shipped["tools"])
            # Gene Prediction is on in this config, and its shipped strategy `combined` is refused until T559 builds it (common.smk): a strategy
            # that can run is set instead, so the readers of every key are reached
            dict.__setitem__(config["gene_prediction"], "strategy", "geneml")
            return config

        variants = [full_config()]
        for path in keys:
            if path in NOT_MEASURED:
                continue
            for key in keys[path]:
                if f"{path}.{key}" in keys:
                    continue
                variant = full_config()
                dict.__delitem__(_sections_of(variant, keys)[path], key)
                variants.append(variant)

        def run_readers(config: dict, tmp: Path) -> None:
            sections = _sections_of(config, keys)
            for section, tool in mining.items():
                adapter = ToolAdapterFactory.get_adapter(tool)
                with mock.patch.object(adapter, "_execute_command"):
                    adapter.run(Path("data/genomes/s1"), Path(f"results/s1/{tool}"), config=sections[section], threads=2)
            for name, strategy_cls in StrategyFactory._structure_strategies.items():
                strategy = strategy_cls()
                with mock.patch.object(sys.modules[strategy_cls.__module__], "run_step_command"):
                    strategy.predict(tmp / "c.json", tmp / name / "o.json", tmp / name / "o.tsv", config=sections["chemical_structure"])
            for strategy_cls in StrategyFactory._classification_strategies.values():
                with mock.patch.object(sys.modules[strategy_cls.__module__], "run_step_command"):
                    strategy_cls().classify(
                        tmp / "s.json",
                        tmp / "classification" / "o.json",
                        tmp / "classification" / "o.tsv",
                        config={
                            "npclassifier": sections["npclassifier"],
                            "classyfire": sections["classyfire"],
                            "chamois": sections["chemical_classification.chamois"],
                            "bgc_mac": sections["chemical_classification.bgc_mac"],
                            "timeout_min": None,
                        },
                    )
            for strategy_cls in StrategyFactory._bioactivity_strategies.values():
                with mock.patch.object(sys.modules[strategy_cls.__module__], "run_step_command"):
                    strategy_cls().predict_bioactivity(
                        tmp / "s.json",
                        tmp / "c.json",
                        tmp / "bioactivity" / "o.json",
                        tmp / "bioactivity" / "o.tsv",
                        config={
                            "admet_ai": sections["bioactivity_properties.admet_ai"],
                            "deeppk": sections["deeppk"],
                            "timeout_min": None,
                        },
                    )
            # the onstart gate's helpers, and the REST services' readers the gate builds their settings with
            setup_tools.chemical_structure_paras_from_config(config)
            setup_tools.chemical_classification_options_from_config(config)
            setup_tools.bioactivity_properties_options_from_config(config)
            setup_tools.rest_settings_from_config(config)
            for module, config_class, section in (
                (classyfire, classyfire.ClassyFireConfig, "classyfire"),
                (deeppk, deeppk.DeepPKConfig, "deeppk"),
            ):
                # `from_mapping` copies the section with `dict(...)` first: let it read the recording section itself
                with mock.patch.object(module, "dict", lambda value: value, create=True):
                    config_class.from_mapping(sections[section])
            # the parse-time checks of common.smk, but the key check itself
            try:
                _parse_common(config, without=("_check_config_keys()",))
            except _WorkflowError as error:
                # the variant without `gene_prediction.strategy` asks for the default `combined` with Gene Prediction on, which is refused until
                # T559 builds it (the refusal is the behaviour under test in tests/test_workflow_config.py); nothing else may be refused
                # and the variant without `gene_prediction.enabled` keeps the old `starfish` switch on: refused (T628: it needs Gene Prediction), also tested there
                if "'gene_prediction.strategy' is 'combined'" not in str(error) and "'gene_prediction.starfish' is true but Gene Prediction is not enabled" not in str(error):
                    raise

        with tempfile.TemporaryDirectory() as tmp:
            for variant in variants:
                run_readers(variant, Path(tmp))
                for path, section in _sections_of(variant, keys).items():
                    read.setdefault(path, set()).update(section.asked)

        for path, known in keys.items():
            if path in NOT_MEASURED:
                continue
            with self.subTest(section=path):
                measured = read.get(path, set()) - set(SCRIPT_SET_KEYS) - retired.get(path, set())
                self.assertEqual(sorted(measured), sorted(known))
        self.assertEqual(read.get("dirs", set()), set())  # nothing reads `dirs:`, removed in T378

    def test_a_key_a_rule_script_sets_is_not_a_config_key(self):
        keys = _section_keys()
        for key, script in SCRIPT_SET_KEYS.items():
            with self.subTest(key=key):
                self.assertIn(f'"{key}"', (SCRIPTS_DIR / script).read_text(encoding="utf-8"))
                self.assertFalse([path for path, known in keys.items() if key in known])
        message = _refusal({"cassis": {"antismash_dir": "results/s/antismash"}})
        self.assertIn("Unknown key(s) in the 'cassis' config section: antismash_dir.", message)
        message = _refusal({"chemical_structure": {"timeout_min": 30}})
        self.assertIn("Unknown key(s) in the 'chemical_structure' config section: timeout_min.", message)


class TestAnUnknownSectionKeyStopsTheParse(unittest.TestCase):
    """T367: a misspelt key of any section stops the parse, naming its path, its section and the keys it takes."""

    def test_the_cards_example(self):
        self.assertEqual(
            _refusal({"chemical_structure": {"engin": "maspr"}}),
            "Unknown key(s) in the 'chemical_structure' config section: engin. Known keys: engine, maspr_env, maspr_k, "
            "maspr_flank, paras, gene_scope, threads, mem_mb, time_min.\n"
            "Remove or rename them (chemical_structure.engin): the workflow would not read them (config/README.md).",
        )

    def test_a_misspelt_key_of_each_section_is_refused(self):
        for path, known in _section_keys().items():
            typo = _typo(known)
            with self.subTest(section=path, key=typo):
                message = _refusal(_with_key(path, typo))
                self.assertIn(
                    f"Unknown key(s) in the '{path}' config section: {typo}. Known keys: {', '.join(known)}.", message
                )
                self.assertIn(f"Remove or rename them ({path}.{typo}): ", message)
                self.assertNotRegex(message.split("Known keys:")[0], r"renamed|alias|replaced|use ")
                _parse_common(_with_key(path, known[-1], None))  # the key it meant parses

    def test_every_section_is_reported_at_once(self):
        keys = _section_keys()
        config: dict = {"stpe9": {}}
        for path, known in keys.items():
            node = config
            for name in path.split("."):
                node = node.setdefault(name, {})
            node[_typo(known)] = 1
        message = _refusal(config)
        lines = message.splitlines()
        self.assertEqual(len(lines), len(keys) + 2)  # the top level, each section, then the paths
        self.assertEqual(lines[0].split(":")[0], "Unknown key(s) at the top level of the config")
        for path, known in keys.items():
            self.assertIn(f"Unknown key(s) in the '{path}' config section: {_typo(known)}.", message)
        self.assertEqual(
            lines[-1],
            "Remove or rename them ("
            + ", ".join(["stpe9", *(f"{path}.{_typo(known)}" for path, known in keys.items())])
            + "): the workflow would not read them (config/README.md).",
        )

    def test_a_section_that_is_not_a_mapping_is_refused(self):
        for config, line in (
            ({"antismash": "full"}, "'antismash' must be a mapping of annotation_profile, extra_args, threads, mem_mb, time_min; got 'full'"),
            ({"tools": ["antismash"]}, "'tools' must be a mapping of bgc_mining, bgc_annotate"),
            ({"chemical_structure": {"paras": True}}, "'chemical_structure.paras' must be a mapping of enabled, model; got True"),
            ({"bgc_annotate": "ensemble"}, "'bgc_annotate' must be a mapping of strategy, cupp, structure_search, hitec, contp, eggnog_mapper, deeptmhmm2, host_context, holdout, exclude_reference_taxon, threads, mem_mb, time_min; got 'ensemble'"),
            ({"bgc_annotate": {"cupp": True}}, "'bgc_annotate.cupp' must be a mapping of enabled; got True"),
            ({"bgc_annotate": {"structure_search": True}}, "'bgc_annotate.structure_search' must be a mapping of enabled, scope; got True"),
            ({"bgc_annotate": {"hitec": False}}, "'bgc_annotate.hitec' must be a mapping of enabled; got False"),
            ({"bgc_annotate": {"contp": False}}, "'bgc_annotate.contp' must be a mapping of enabled; got False"),
            ({"bgc_annotate": {"eggnog_mapper": True}}, "'bgc_annotate.eggnog_mapper' must be a mapping of sensitive; got True"),
            ({"bgc_annotate": {"deeptmhmm2": False}}, "'bgc_annotate.deeptmhmm2' must be a mapping of enabled; got False"),
        ):
            with self.subTest(config=config):
                self.assertIn(line, _refusal(config))

    def test_an_empty_section_parses(self):
        for path in _section_keys():
            with self.subTest(section=path):
                parent, _, name = path.rpartition(".")
                _parse_common(_with_key(parent, name, {}) if parent else {path: {}})
                if path != "tools":  # the tool lists are read with config.get("tools", {}), as before T367
                    _parse_common(_with_key(parent, name, None) if parent else {path: None})

    def test_a_removed_key_keeps_its_own_message(self):
        """Its check runs before the key check: the message says what replaced it, not "Unknown key"."""
        for config, removed in (
            ({"chemical_structure": {"maspr_startup_timeout": 900, "engin": "maspr"}}, "chemical_structure.maspr_startup_timeout"),
            ({"npclassifier": {"enabled": True, "endpoint": "https://x"}, "deeppk": {"enable": True}}, "npclassifier.endpoint"),
        ):
            with self.subTest(removed=removed):
                message = _refusal(config)
                self.assertIn("Removed key(s)", message)
                self.assertIn(removed, message)
                self.assertNotIn("Unknown key(s)", message)
        text = COMMON_SMK.read_text(encoding="utf-8")
        namespace = {"config": {"containers": {"cassis": "x.sif", "starfis": "y.sif"}}, "WorkflowError": _WorkflowError}
        with self.assertRaises(_WorkflowError) as ctx:
            exec(compile(text[text.index("USE_CONTAINER = ") :], str(COMMON_SMK), "exec"), namespace)
        self.assertIn("Removed config key(s): containers.cassis.", str(ctx.exception))


#: The `dirs:` section config/config.yaml carried until T378, word for word: what a config made before it holds.
OLD_DIRS_SECTION = {"genomes": "data/genomes", "results": "results", "logs": "logs", "tmp": "tmp"}
#: Where a source reads the `dirs` key of a mapping (`config.get("dirs"`, `config["dirs"]`, `.get('dirs'`).
R_DIRS_READ = re.compile(r"""(?:\.get\(\s*|\[\s*)["']dirs["']""")


class TestTheStructureSearchSection(unittest.TestCase):
    """T287 split (b): `bgc_annotate.structure_search` is the opt-in switch (`enabled`) and the scope of the structure search; the numbers of its rule are a constant of the code."""

    def test_enabled_adds_the_opt_in_annotator_and_the_default_scope_is_all(self):
        from funsuite_bgc_np.bgc_annotate import structure_search

        namespace = _parse_common({"bgc_annotate": {"structure_search": {"enabled": True}}})
        self.assertIn("structure_search", namespace["_bgc_annotate_annotators"]())
        self.assertEqual(namespace["_structure_search_scope"](), "all")
        self.assertNotIn("structure_search", _parse_common({})["_bgc_annotate_annotators"]())
        self.assertEqual(tuple(namespace["BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES"]), structure_search.SCOPES)
        self.assertEqual(tuple(namespace["BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES"])[0], structure_search.DEFAULT_SCOPE)

    def test_the_scope_dark_needs_the_interproscan_annotator(self):
        parsed = _parse_common({"bgc_annotate": {"structure_search": {"enabled": True, "scope": "dark"}}})
        self.assertEqual(parsed["_structure_search_scope"](), "dark")
        refused = _refusal({"tools": {"bgc_annotate": ["structure_search"]}, "bgc_annotate": {"structure_search": {"scope": "dark"}}})
        self.assertIn("structure_search.scope' is 'dark'", refused)
        self.assertIn("interproscan_ingest", refused)

    def test_an_unknown_scope_or_a_scope_without_the_annotator_is_refused_naming_the_key(self):
        self.assertIn("Unknown structure search scope 'both'", _refusal({"bgc_annotate": {"structure_search": {"enabled": True, "scope": "both"}}}))
        refused = _refusal({"bgc_annotate": {"structure_search": {"scope": "dark"}}})
        self.assertIn("'bgc_annotate.structure_search.scope' is set but the structure_search annotator is not in this run", refused)

    def test_the_annotator_named_in_the_list_runs_without_the_switch(self):
        parsed = _parse_common({"tools": {"bgc_annotate": ["interproscan_ingest", "structure_search"]}})
        self.assertEqual(parsed["_bgc_annotate_annotators"](), ["interproscan_ingest", "structure_search"])


class TestTheDirsSectionIsRemoved(unittest.TestCase):
    """T378 (decision 43, option A): `dirs:` was documented and read by nothing, so it is removed, and a config that
    still sets it stops at parse with a message of its own that names Snakemake's `--directory`."""

    def test_it_is_no_known_key_and_has_a_removed_key_message(self):
        namespace = _parse_common({})
        self.assertNotIn("dirs", _tuple_of(COMMON_SMK.read_text(encoding="utf-8"), "CONFIG_TOP_LEVEL_KEYS"))
        self.assertNotIn("dirs", namespace["CONFIG_SECTION_KEYS"])
        self.assertEqual(list(namespace["RETIRED_TOP_LEVEL_KEYS"]), ["dirs"])

    def test_nothing_reads_it(self):
        sources = [
            *(REPO_ROOT / "workflow").rglob("*.smk"),
            *(REPO_ROOT / "workflow").rglob("*.py"),
            SNAKEFILE,
            REPO_ROOT / "Snakefile",
            *(REPO_ROOT / "src" / "funsuite_bgc_np").rglob("*.py"),
        ]
        readers = []
        for source in sources:
            text = source.read_text(encoding="utf-8")
            for match in R_DIRS_READ.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                readers.append(f"{source.relative_to(REPO_ROOT)}:{line}")
        self.assertEqual(readers, [])
        for line in ('config.get("dirs", {})', "config['dirs']['results']", 'cfg.get( "dirs")'):
            with self.subTest(line=line):
                self.assertRegex(line, R_DIRS_READ)  # the scan sees a reader
        self.assertNotRegex('dirs = [p for p in results.iterdir()]', R_DIRS_READ)

    def test_a_config_that_sets_it_stops_the_parse_naming_the_directory_option(self):
        for value, named in (
            (dict(OLD_DIRS_SECTION), "dirs (dirs.genomes, dirs.logs, dirs.results, dirs.tmp): "),
            ({"results": "/scratch/run1"}, "dirs (dirs.results): "),
            ({}, "dirs: "),
            (None, "dirs: "),
            ("results", "dirs: "),
        ):
            with self.subTest(value=value):
                message = _refusal({"dirs": value})
                self.assertTrue(message.startswith(f"Removed config section(s): {named}nothing ever read it (T378)."), message)
                self.assertIn("start Snakemake with --directory <dir> (-d)", message)
                self.assertIn("--conda-prefix <project>/.snakemake/conda", message)
                self.assertTrue(message.endswith(". Delete the section (config/README.md)."), message)
                self.assertNotIn("Unknown key(s)", message)

    def test_its_message_comes_before_the_unknown_keys(self):
        message = _refusal({"dirs": dict(OLD_DIRS_SECTION), "stpe9": {}, "deeppk": {"enable": True}})
        self.assertIn("Removed config section(s): dirs (", message)
        self.assertNotIn("Unknown key(s)", message)
        # without its own check, the generic one refuses it too: `dirs` is no known key any more
        with self.assertRaises(_WorkflowError) as ctx:
            _parse_common({"dirs": {}}, without=("_check_retired_top_level_keys()",))
        self.assertIn("Unknown key(s) at the top level of the config: dirs.", str(ctx.exception))

    def test_config_readme_quotes_the_message(self):
        message = _refusal({"dirs": {"results": "/scratch/run1"}})
        readme = (REPO_ROOT / "config" / "README.md").read_text(encoding="utf-8")
        quoted = [line for line in readme.splitlines() if line.startswith("Removed config section(s): dirs")]
        self.assertEqual(len(quoted), 1)
        head, _, tail = quoted[0].partition(" ... ")
        self.assertTrue(message.startswith(head), head)
        self.assertTrue(message.endswith(tail), tail)
        self.assertIn("--directory", readme)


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

    def test_a_misspelt_key_in_every_section_stops_the_dry_run(self):
        """T367: the integration config with one misspelt key in each section stops at parse, naming every one."""
        keys = _section_keys()
        config = copy.deepcopy(_shipped(SHIPPED_CONFIGS[1]))
        for path, known in keys.items():
            node = config
            for name in path.split("."):
                node = node.setdefault(name, {})
            node[_typo(known)] = 1
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            genome = directory / "data" / "genomes" / "gen_a"
            genome.mkdir(parents=True)
            (genome / "gen_a.gbk").write_text("LOCUS\n", encoding="utf-8")
            typos = directory / "typos.yaml"
            typos.write_text(yaml.safe_dump(config), encoding="utf-8")
            result = self._dry_run(directory, typos)
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("WorkflowError", output)
            for path, known in keys.items():
                self.assertIn(
                    f"Unknown key(s) in the '{path}' config section: {_typo(known)}. Known keys: {', '.join(known)}.",
                    output,
                )
            self.assertIn("Remove or rename them (containers.starfis, tools.bgc_minin, timeouts.antismas, ", output)
            self.assertIsNone(re.search(r"^chemical_structure\s+1$", output, re.M), output)  # no job was planned

    def test_the_integration_config_with_its_old_dirs_section_stops_the_dry_run(self):
        """T378: the integration config as it was before T378 (its `dirs:` section back) stops at parse, naming
        `--directory`; without it the same dry run plans every step."""
        config = copy.deepcopy(_shipped(SHIPPED_CONFIGS[1]))
        self.assertNotIn("dirs", config)
        old = {
            "dirs": {
                "genomes": ".tests/integration/data/genomes",
                "results": ".tests/integration/results",
                "logs": ".tests/integration/logs",
                "tmp": ".tests/integration/tmp",
            },
            **config,
        }
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            genome = directory / "data" / "genomes" / "gen_a"
            genome.mkdir(parents=True)
            (genome / "gen_a.gbk").write_text("LOCUS\n", encoding="utf-8")
            for name, content, planned in (("old.yaml", old, False), ("new.yaml", config, True)):
                with self.subTest(config=name):
                    path = directory / name
                    path.write_text(yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
                    result = self._dry_run(directory, path)
                    output = result.stdout + result.stderr
                    if planned:
                        self.assertEqual(result.returncode, 0, output)
                        self.assertNotIn("Removed config section", output)
                        self.assertRegex(output, r"(?m)^chemical_structure\s+1$")
                        continue
                    self.assertNotEqual(result.returncode, 0, output)
                    self.assertIn("WorkflowError", output)
                    self.assertIn(
                        "Removed config section(s): dirs (dirs.genomes, dirs.logs, dirs.results, dirs.tmp): nothing ever "
                        "read it (T378).",
                        output,
                    )
                    self.assertIn("start Snakemake with --directory <dir> (-d)", output)
                    self.assertNotIn("Unknown key(s)", output)
                    self.assertIsNone(re.search(r"^chemical_structure\s+1$", output, re.M), output)


if __name__ == "__main__":
    unittest.main()
