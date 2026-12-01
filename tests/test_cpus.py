"""Every available CPU by default, defined once (T100, board decision 17).

``defaults.available_cpus()`` is the one definition of "all cores". These tests pin its rules
(affinity, cgroup quotas, never 0), that no command, rule, rule script, adapter or web endpoint
keeps a thread number of its own, and that a count given by the CLI, Snakemake or a web request
reaches the tool's own parallelism option and the thread pools of the libraries it loads.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np import defaults
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import (
    THREAD_ENV_VARS,
    available_cpus,
    resolve_cpus,
    thread_environment,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_DIR = REPO_ROOT / "src" / "funsuite_bgc_np"
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
RULES_DIR = REPO_ROOT / "workflow" / "rules"

for _path in (str(SCRIPTS_DIR),):
    if _path not in sys.path:
        sys.path.insert(0, _path)


# ------------------------------------------------------------------------------- the definition
class TestAvailableCpus:
    def test_is_the_affinity_of_this_process_and_never_below_one(self, monkeypatch, tmp_path):
        monkeypatch.setattr(defaults, "CGROUP_ROOT", tmp_path / "no-cgroup")
        if hasattr(os, "sched_getaffinity"):
            assert available_cpus() == len(os.sched_getaffinity(0))
        else:
            assert available_cpus() == (os.cpu_count() or 1)
        assert available_cpus() >= 1
        # The platform without affinity (macOS) and one that reports nothing.
        monkeypatch.delattr(os, "sched_getaffinity", raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: 12)
        assert available_cpus() == 12
        monkeypatch.setattr(os, "cpu_count", lambda: None)
        assert available_cpus() == 1

    def test_affinity_lowers_the_count(self, monkeypatch, tmp_path):
        monkeypatch.setattr(defaults, "CGROUP_ROOT", tmp_path / "no-cgroup")
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {0, 1, 2}, raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: 64)
        assert available_cpus() == 3

    def _cgroup_v2(self, tmp_path: Path, cpu_max: str, nested: str = "") -> Path:
        root = tmp_path / "cgroup"
        (root / nested).mkdir(parents=True)
        (root / nested / "cpu.max").write_text(cpu_max, encoding="utf-8")
        return root

    def test_cgroup_v2_quota_lowers_the_count_and_is_rounded_up(self, monkeypatch, tmp_path):
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(32)), raising=False)
        for cpu_max, expected in (("200000 100000\n", 2), ("150000 100000\n", 2), ("50000 100000\n", 1)):
            root = self._cgroup_v2(tmp_path / cpu_max.split()[0], cpu_max)
            monkeypatch.setattr(defaults, "CGROUP_ROOT", root)
            assert available_cpus() == expected, cpu_max
        # `max` means no limit; the affinity count stands.
        monkeypatch.setattr(defaults, "CGROUP_ROOT", self._cgroup_v2(tmp_path / "unlimited", "max 100000\n"))
        assert available_cpus() == 32

    def test_the_cgroup_of_the_process_and_its_parents_are_read(self, tmp_path):
        root = tmp_path / "cgroup"
        (root / "user.slice" / "session.scope").mkdir(parents=True)
        (root / "cpu.max").write_text("max 100000\n", encoding="utf-8")
        (root / "user.slice" / "cpu.max").write_text("400000 100000\n", encoding="utf-8")
        (root / "user.slice" / "session.scope" / "cpu.max").write_text("max 100000\n", encoding="utf-8")
        proc = tmp_path / "proc_cgroup"
        proc.write_text("0::/user.slice/session.scope\n", encoding="utf-8")
        assert defaults._cgroup_cpu_quota(root, proc) == 4.0

    def test_cgroup_v1_quota(self, tmp_path):
        root = tmp_path / "cgroup"
        (root / "cpu").mkdir(parents=True)
        (root / "cpu" / "cpu.cfs_quota_us").write_text("300000\n", encoding="utf-8")
        (root / "cpu" / "cpu.cfs_period_us").write_text("100000\n", encoding="utf-8")
        assert defaults._cgroup_cpu_quota(root, tmp_path / "absent") == 3.0
        (root / "cpu" / "cpu.cfs_quota_us").write_text("-1\n", encoding="utf-8")  # no limit
        assert defaults._cgroup_cpu_quota(root, tmp_path / "absent") is None

    def test_an_unreadable_or_garbled_cgroup_means_no_limit(self, tmp_path):
        assert defaults._cgroup_cpu_quota(tmp_path / "absent", tmp_path / "absent") is None
        root = tmp_path / "cgroup"
        root.mkdir()
        (root / "cpu.max").write_text("garbage\n", encoding="utf-8")
        assert defaults._cgroup_cpu_quota(root, tmp_path / "absent") is None


class TestResolveCpus:
    def test_none_is_every_available_cpu_and_an_explicit_value_wins_unchanged(self):
        assert resolve_cpus(None) == resolve_cpus() == available_cpus()
        # never raised or lowered: 1 stays 1, and more than the host has is honoured
        assert resolve_cpus(1) == 1
        assert resolve_cpus(available_cpus() + 5) == available_cpus() + 5

    @pytest.mark.parametrize("bad", [0, -3, True, 2.5, "4"])
    def test_a_count_that_is_not_a_positive_integer_is_refused(self, bad):
        with pytest.raises(ValueError, match="positive integer"):
            resolve_cpus(bad)


class TestThreadEnvironment:
    def test_every_library_pool_follows_the_allocation(self):
        env = thread_environment(3, base={"PATH": "/bin", "OMP_NUM_THREADS": "1"})
        assert env["PATH"] == "/bin"
        assert {name: env[name] for name in THREAD_ENV_VARS} == {name: "3" for name in THREAD_ENV_VARS}
        assert {"OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(THREAD_ENV_VARS)

    def test_no_count_is_every_available_cpu_and_the_base_is_not_modified(self):
        base = {"PATH": "/bin"}
        env = thread_environment(None, base=base)
        assert env["OMP_NUM_THREADS"] == str(available_cpus())
        assert base == {"PATH": "/bin"}

    def test_the_default_base_is_this_process_environment(self, monkeypatch):
        monkeypatch.setenv("FUNSUITE_PROBE", "1")
        assert thread_environment(2)["FUNSUITE_PROBE"] == "1"


# ------------------------------------------------------------------------------------- the CLI
def _subparsers() -> dict[str, object]:
    parser = build_parser()
    action = next(a for a in parser._actions if a.choices and hasattr(a, "_name_parser_map"))
    return action.choices


#: Commands that run a CPU-bound program and so take a CPU count (`cpus`, or `threads` for starfish).
CPU_COMMANDS = {
    "gene-prediction": "cpus",
    "host-models": "cpus",
    "geneml": "cpus",
    "tiberius": "cpus",
    "vipsania": "cpus",
    "helixer": "cpus",
    "annevo": "cpus",
    "metaeuk": "cpus",
    "miniprot": "cpus",
    "bgc-mining": "cpus",
    "antismash": "cpus",
    "fbgm": "cpus",
    "icsbgc": "cpus",
    "cassis": "cpus",
    "smips": "cpus",
    "interproscan": "cpus",
    "starfish": "threads",
    "corefinder": "cpus",
    "consolidate": "cpus",
    "bigscape": "cpus",
    "mibig-blast": "cpus",
    "bgc-annotate": "cpus",
    "chemical-structure": "cpus",
    "chemical-classification": "cpus",
    "bioactivity-properties": "cpus",
    "bgc-mac": "cpus",
    "bgc-map": "cpus",
    "admet-ai": "cpus",
    "chamois": "cpus",
    "maspr": "cpus",
    "npclassifier": "cpus",
    "paras": "cpus",
    "deeploc2": "threads",
    "refhits": "cpus",
    "eggnog": "cpus",
    "kofamscan": "cpus",
    "cazy": "cpus",
    "cupp": "cpus",
    "hitec": "cpus",
    "funvfpred": "cpus",
    "baktfold": "cpus",
    "contp": "cpus",
    "merops": "cpus",
    "tcdb": "cpus",
    "phibase": "cpus",
}


class TestCommandLine:
    def test_every_cpu_option_defaults_to_every_available_cpu(self):
        commands = _subparsers()
        for command, dest in CPU_COMMANDS.items():
            actions = {a.dest: a for a in commands[command]._actions}
            assert dest in actions, f"funsuite {command} has no CPU-count option"
            assert actions[dest].default == available_cpus(), command

    def test_no_command_has_an_undeclared_cpu_option(self):
        """A new `--cpus`/`--threads`/`--jobs` option joins CPU_COMMANDS, so this test covers it."""
        names_of: dict[int, set[str]] = {}
        parsers: dict[int, object] = {}
        for name, parser in _subparsers().items():  # aliases (serve, server, ...) share a parser
            names_of.setdefault(id(parser), set()).add(name)
            parsers[id(parser)] = parser
        for key, parser in parsers.items():
            for action in parser._actions:
                if set(action.option_strings) & {"--cpus", "--threads", "--jobs"}:
                    declared = {CPU_COMMANDS[n] for n in names_of[key] if n in CPU_COMMANDS}
                    assert declared == {action.dest}, (sorted(names_of[key]), action.option_strings)

    def test_an_explicit_count_wins_and_a_bad_one_is_refused(self, capsys):
        parser = build_parser()
        assert parser.parse_args(["antismash", "genomes", "--cpus", "2"]).cpus == 2
        assert parser.parse_args(["starfish", "genomes", "--threads", "3"]).threads == 3
        assert parser.parse_args(["starfish", "genomes", "--cpus", "5"]).threads == 5
        assert parser.parse_args(["chamois", "a.gbk", "--jobs", "4"]).cpus == 4
        for bad in ("0", "-2", "many", "1.5"):
            with pytest.raises(SystemExit):
                parser.parse_args(["mibig-blast", "results/s1", "--cpus", bad])
        assert "positive whole number of CPUs" in capsys.readouterr().err

    def test_help_says_what_the_default_is(self, capsys):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["bigscape", "-h"])
        text = " ".join(capsys.readouterr().out.split())
        assert f"every available CPU, {available_cpus()} here" in text

    def test_consolidation_cpus_reach_the_three_runs_of_the_consolidation(self, tmp_path):
        from funsuite_bgc_np import cli

        seen = {}

        def fake_consolidate(**kwargs):
            seen.update(kwargs)
            return types.SimpleNamespace(bgcs=[], tools_detected=[])

        with patch.object(cli, "consolidate_sample", side_effect=fake_consolidate), patch.object(cli, "ensure_tool_ready"):
            cli.main(["consolidate", str(tmp_path), "--cpus", "3", "--log-dir", str(tmp_path / "logs1")])
        assert (seen["mibig_threads"], seen["bigscape_cores"], seen["corefinder_threads"]) == (3, 3, 3)
        with patch.object(cli, "consolidate_sample", side_effect=fake_consolidate), patch.object(cli, "ensure_tool_ready"):
            cli.main(["consolidate", str(tmp_path), "--log-dir", str(tmp_path / "logs2")])
        cpus = available_cpus()
        assert (seen["mibig_threads"], seen["bigscape_cores"], seen["corefinder_threads"]) == (cpus, cpus, cpus)


# ------------------------------------------------------------------- no thread number of its own
#: Parameters and options that carry a CPU count.
CPU_PARAMETERS = {
    "cpus",
    "threads",
    "cores",
    "num_cpus",
    "jobs",
    "n_jobs",
    "mibig_threads",
    "bigscape_cores",
    "corefinder_threads",
    "bigscape_threads",
}


def _python_files() -> list[Path]:
    return sorted(PACKAGE_DIR.rglob("*.py")) + sorted(SCRIPTS_DIR.rglob("*.py"))


def _int_literal(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool)


class TestNoThreadLiterals:
    def test_no_function_parameter_defaults_to_a_thread_count(self):
        """`cpus: int = 8` is the pattern this card removed: a default is `None` ("every
        available CPU", resolved by `defaults.resolve_cpus`) or comes from `available_cpus()`."""
        offenders = []
        for path in _python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                args = node.args
                positional = [*args.posonlyargs, *args.args]
                pairs = list(zip(positional[len(positional) - len(args.defaults):], args.defaults, strict=True))
                pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None]
                for arg, default in pairs:
                    if arg.arg in CPU_PARAMETERS and _int_literal(default):
                        offenders.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno} {node.name}({arg.arg}=...)")
        assert not offenders, "thread-count literal(s) as a default:\n  " + "\n  ".join(offenders)

    def test_no_add_argument_gives_a_cpu_option_a_number(self):
        offenders = []
        for path in _python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument"):
                    continue
                flags = {a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)}
                if not flags & {"--cpus", "--threads", "--jobs", "--cores"}:
                    continue
                default = next((k.value for k in node.keywords if k.arg == "default"), None)
                if _int_literal(default):
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno} {sorted(flags)}")
        assert not offenders, "a CPU option with a number as its default:\n  " + "\n  ".join(offenders)

    def test_no_call_falls_back_to_a_number_for_a_cpu_count(self):
        """`data.get("cpus", 8)` and `getattr(smk, "threads", 4)` hide a number in the body."""
        offenders = []
        for path in _python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or len(node.args) < 2:
                    continue
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                key = node.args[1] if name == "getattr" else node.args[0]
                if name in ("get", "getattr", "pop", "setdefault") and isinstance(key, ast.Constant):
                    if key.value in CPU_PARAMETERS and _int_literal(node.args[-1]) and len(node.args) >= 2:
                        offenders.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno} {name}({key.value!r}, ...)")
        assert not offenders, "a thread-count literal as a fallback:\n  " + "\n  ".join(offenders)

    def test_the_rules_carry_no_thread_number(self):
        for smk in sorted(RULES_DIR.glob("*.smk")):
            text = smk.read_text(encoding="utf-8")
            assert not re.search(r"^\s*threads:\s*\d", text, re.MULTILINE), smk.name
            assert not re.search(r"\.get\(\"threads\",\s*\d", text), smk.name

    def test_shipped_configs_do_not_set_a_thread_count(self):
        yaml = pytest.importorskip("yaml")
        for path in (REPO_ROOT / "config" / "config.yaml", REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"):
            config = yaml.safe_load(path.read_text(encoding="utf-8"))
            with_threads = sorted(k for k, v in config.items() if isinstance(v, dict) and "threads" in v)
            assert not with_threads, f"{path.name}: `threads:` is an optional override, absent by default: {with_threads}"


# ------------------------------------------------------------------------------------ Snakemake
def _load_rule_cpus(config: dict, cores: int):
    """``rule_cpus`` of common.smk, executed against ``config`` and a fake ``workflow``."""
    text = (RULES_DIR / "common.smk").read_text(encoding="utf-8")
    tree = ast.parse(text)
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "rule_cpus")
    source = ast.get_source_segment(text, function)

    class WorkflowError(Exception):
        pass

    namespace = {"config": config, "workflow": types.SimpleNamespace(cores=cores), "WorkflowError": WorkflowError}
    exec(compile(source, "common.smk:rule_cpus", "exec"), namespace)
    return namespace["rule_cpus"], WorkflowError


class TestRuleThreads:
    def test_a_rule_takes_every_core_snakemake_was_given(self):
        rule_cpus, _ = _load_rule_cpus({}, cores=12)
        assert rule_cpus("antismash") == 12
        assert rule_cpus("chemical_classification") == 12
        assert rule_cpus("consolidation") == 12

    def test_a_tool_that_cannot_use_more_reserves_one_core(self):
        rule_cpus, _ = _load_rule_cpus({}, cores=12)
        assert rule_cpus("funbgcex", single_process=True) == 1

    def test_the_config_key_is_an_optional_override_of_that_rule_only(self):
        rule_cpus, _ = _load_rule_cpus({"antismash": {"threads": 3, "mem_mb": 1}, "fbgm": None}, cores=12)
        assert rule_cpus("antismash") == 3
        assert rule_cpus("fbgm") == 12
        assert rule_cpus("smips") == 12
        # an explicit override also wins for the single-process tool
        rule_cpus, _ = _load_rule_cpus({"funbgcex": {"threads": 2}}, cores=12)
        assert rule_cpus("funbgcex", single_process=True) == 2

    @pytest.mark.parametrize("bad", [0, -1, "4", 2.5, True])
    def test_an_override_that_is_not_a_positive_integer_stops_the_workflow(self, bad):
        rule_cpus, WorkflowError = _load_rule_cpus({"bigscape": {"threads": bad}}, cores=4)
        with pytest.raises(WorkflowError, match="bigscape.threads"):
            rule_cpus("bigscape")

    def test_every_rule_asks_rule_cpus_for_its_own_config_section(self):
        expected = {
            "antismash_mining": "antismash",
            "fbgm_mining": "fbgm",
            "funbgcex_mining": "funbgcex",
            "icsbgc_mining": "icsbgc",
            "cassis_mining": "cassis",
            "starfish_mining": "starfish",
            "corefinder_annotation": "corefinder",
            "mibig_blast": "mibig_blast",
            "bigscape_clustering": "bigscape",
            "bgc_consolidation": "consolidation",
            "bgc_annotate": "bgc_annotate",
            "gene_prediction": "gene_prediction",  # Gene Prediction, opt-in (T552)
            "chemical_structure": "chemical_structure",
            "chemical_classification": "chemical_classification",
            "bioactivity_properties": "bioactivity_properties",
        }
        found: dict[str, tuple[str, bool]] = {}
        for smk in sorted(p for p in RULES_DIR.glob("*.smk") if p.name != "common.smk"):
            rule = None
            for line in smk.read_text(encoding="utf-8").splitlines():
                if match := re.match(r"rule (\w+):", line):
                    rule = match.group(1)
                elif match := re.match(r'\s+threads: rule_cpus\("(\w+)"(, single_process=True)?\)$', line):
                    found[rule] = (match.group(1), bool(match.group(2)))
        assert {rule: section for rule, (section, _) in found.items()} == expected
        # the classification of the rules: only FunBGCeX is single-process (T74; config/README.md)
        assert {rule for rule, (_, single) in found.items() if single} == {"funbgcex_mining"}


# ----------------------------------------------------------------- the count reaches the tool
class TestAdaptersAndStrategies:
    """The rule's ``threads`` become the command's ``--cpus``; without one nothing is passed."""

    #: adapter -> (config, flag), for every adapter whose command takes a CPU count.
    TAKES_CPUS = {
        "antismash": ({}, "--cpus"),
        "fbgm": ({}, "--cpus"),
        "icsbgc": ({}, "--cpus"),
        "cassis": ({"anchors": ["G1"]}, "--cpus"),
        "smips": ({}, "--cpus"),
        "interproscan": ({}, "--cpus"),
        "starfish": ({}, "--threads"),
        "corefinder": ({}, "--cpus"),
        "mibig_blast": ({}, "--cpus"),
        "bigscape": ({}, "--cpus"),
        "admet_ai": ({}, "--cpus"),
        "bgc_mac_map": ({"mode": "mac"}, "--cpus"),
        "chamois": ({}, "--cpus"),
        "maspr": ({}, "--cpus"),
        "paras": ({}, "--cpus"),
        "deeploc2": ({}, "--cpus"),
        "refhits": ({}, "--cpus"),
        "eggnog": ({}, "--cpus"),
        "kofamscan": ({}, "--cpus"),
        "cazy": ({}, "--cpus"),
        "cupp": ({}, "--cpus"),
        "hitec": ({}, "--cpus"),
        "funvfpred": ({}, "--cpus"),
        "baktfold": ({}, "--cpus"),
        "contp": ({}, "--cpus"),
        "merops": ({}, "--cpus"),
        "tcdb": ({}, "--cpus"),
        "phibase": ({}, "--cpus"),
        "geneml": ({}, "--cpus"),
        "tiberius": ({}, "--cpus"),
        "vipsania": ({}, "--cpus"),
        "helixer": ({}, "--cpus"),
        "annevo": ({}, "--cpus"),
        "metaeuk": ({}, "--cpus"),
        "miniprot": ({}, "--cpus"),
    }
    #: No CPU-bound program: FunBGCeX (-w 1, one genome per process, T74) and the REST clients.
    # EffectorP starts its 60 WEKA runs one after the other (T682); LOCALIZER is serial too and starts pepstats, two JVMs and perl per protein (T831)
    NO_CPUS = ("funbgcex", "npclassifier", "classyfire", "deeppk", "effectorp", "localizer")

    def _run(self, tool: str, config: dict, threads, tmp_path: Path) -> list[str]:
        from factory import ToolAdapterFactory

        captured: list[list[str]] = []
        adapter = ToolAdapterFactory.get_adapter(tool)
        with patch.object(type(adapter), "_execute_command", lambda self, cmd, **kw: captured.append(list(cmd))):
            adapter.run(Path("data/genomes/s1"), tmp_path / "results" / "s1" / tool, config=config, threads=threads)
        return captured[0]

    def test_threads_become_the_commands_cpu_option(self, tmp_path):
        for tool, (config, flag) in self.TAKES_CPUS.items():
            cmd = self._run(tool, config, 7, tmp_path)
            assert cmd[cmd.index(flag) + 1] == "7", tool
            assert cmd.count(flag) == 1, tool

    def test_without_threads_the_command_applies_its_own_default(self, tmp_path):
        for tool, (config, flag) in self.TAKES_CPUS.items():
            cmd = self._run(tool, config, None, tmp_path)
            assert flag not in cmd and "--cpus" not in cmd and "--jobs" not in cmd, tool

    def test_every_adapter_is_classified(self):
        from factory import ToolAdapterFactory

        assert set(ToolAdapterFactory.list_adapters()) == set(self.TAKES_CPUS) | set(self.NO_CPUS)

    def test_the_chamois_jobs_override_is_the_commands_jobs_option(self, tmp_path):
        cmd = self._run("chamois", {"jobs": 2}, 9, tmp_path)
        assert cmd[cmd.index("--jobs") + 1] == "2" and "--cpus" not in cmd

    @pytest.mark.parametrize(
        ("strategy", "getter", "method", "command", "kwargs"),
        [
            ("ensemble", "get_structure_strategy", "predict", "chemical-structure", {}),
            ("raichu", "get_structure_strategy", "predict", "chemical-structure", {}),
            ("maspr", "get_structure_strategy", "predict", "chemical-structure", {}),
            ("bgc_mac", "get_classification_strategy", "classify", "chemical-classification", {}),
            ("ensemble", "get_bioactivity_strategy", "predict_bioactivity", "bioactivity-properties", {"classification_json": Path("c.json")}),
        ],
    )
    def test_steps_2_to_4_forward_threads_as_cpus(self, tmp_path, strategy, getter, method, command, kwargs):
        from factory import StrategyFactory

        captured: dict = {}

        def fake(cmd, **kw):
            captured["cmd"] = list(cmd)
            return 0

        impl = getattr(StrategyFactory, getter)(strategy)
        first = "consolidated_json" if command == "chemical-structure" else "structures_json"
        args = {first: Path("in.json"), "output_json": tmp_path / "o.json", "output_tsv": tmp_path / "o.tsv", **kwargs}
        with patch("strategies.base.run_logged_command", side_effect=fake):
            getattr(impl, method)(**args, threads=6)
            assert captured["cmd"][captured["cmd"].index("--cpus") + 1] == "6"
            getattr(impl, method)(**args)
            assert "--cpus" not in captured["cmd"]

    def test_consolidation_strategy_forwards_threads_as_cpus(self, tmp_path):
        from factory import StrategyFactory

        sample = tmp_path / "results" / "s1"
        out = sample / "consolidated"
        out.mkdir(parents=True)
        (out / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
        strategy = StrategyFactory.get_mining_strategy("consensus")
        with patch("strategies.base.run_logged_command", return_value=0) as run:
            strategy.mine(sample_dir=sample, output_dir=out, threads=5)
            assert run.call_args.args[0][run.call_args.args[0].index("--cpus") + 1] == "5"
            strategy.mine(sample_dir=sample, output_dir=out)
            assert "--cpus" not in run.call_args.args[0]

    def test_rule_scripts_read_the_jobs_threads(self):
        from adapters.base import rule_threads

        assert rule_threads(types.SimpleNamespace(threads=8)) == 8
        assert rule_threads(types.SimpleNamespace()) is None


class TestLibraryThreadPools:
    """A count reaches the OpenMP/BLAS pools (and torch's own) of the process a tool runs in."""

    def test_the_bgc_mac_map_process_env_follows_the_allocation(self, monkeypatch):
        from funsuite_bgc_np.bgc_mac_map import bgc_mac_map_subprocess_env

        monkeypatch.delenv("FUNSUITE_BGC_MAC_MAP_ENV", raising=False)
        monkeypatch.setenv("OMP_NUM_THREADS", "1")  # a caller's value never caps the job
        env = bgc_mac_map_subprocess_env(4)
        assert {env[name] for name in THREAD_ENV_VARS} == {"4"}
        assert bgc_mac_map_subprocess_env()["OMP_NUM_THREADS"] == str(available_cpus())

    def test_the_driver_gives_the_runner_the_requested_threads(self):
        from funsuite_bgc_np import bgc_mac_map_driver as driver

        seen = {}

        class Runner:
            def __init__(self, lazy_load=True, threads=None):
                seen["threads"] = threads

            def verify_esm_assets(self):
                pass

        with patch.object(driver, "BgcMacMapRunner", Runner):
            driver.run_batch({"threads": 3})
        assert seen["threads"] == 3

    def test_torch_is_told_the_threads_by_the_runner(self, tmp_path, monkeypatch):
        """torch is not in the root env: a stand-in module records the call. The runner sets the
        pool first, so the run that follows (here it stops at the absent clone) uses it."""
        from funsuite_bgc_np.bgc_mac_map import BGC_MAC_MAP_DIR_VAR, BgcMacMapRunner

        calls: list[int] = []
        fake_torch = types.ModuleType("torch")
        fake_torch.set_num_threads = calls.append
        monkeypatch.setitem(sys.modules, "torch", fake_torch)
        monkeypatch.setenv(BGC_MAC_MAP_DIR_VAR, str(tmp_path / "no-clone"))
        for threads, expected in ((3, 3), (None, available_cpus())):
            with pytest.raises(RuntimeError, match="clone missing"):
                BgcMacMapRunner(threads=threads)
            assert calls[-1] == expected

    def test_chamois_gets_jobs_and_thread_pools(self):
        from funsuite_bgc_np.chamois import chamois_predict_command

        assert chamois_predict_command(Path("in.gbk"), Path("out.h5"), binary="chamois", jobs=4)[:4] == [
            "chamois", "--no-color", "--jobs", "4",
        ]

    def test_the_maspr_driver_gets_the_allocation(self, tmp_path):
        from funsuite_bgc_np import maspr

        seen = {}

        class Stop(Exception):
            pass

        def popen(cmd, **kwargs):
            seen["env"] = kwargs["env"]
            seen["request"] = json.loads(Path(cmd[-2]).read_text(encoding="utf-8"))
            raise Stop

        for threads, expected in ((3, "3"), (None, str(available_cpus()))):
            driver = maspr.MasprDriver(root=tmp_path, python=sys.executable, threads=threads)
            with (
                patch.object(maspr, "missing_maspr_assets", return_value=[]),
                patch.object(maspr.subprocess, "Popen", side_effect=popen),
                pytest.raises(Stop),
            ):
                driver.predict_many(["A"])
            # the process starts with its OpenMP/BLAS pools at the count and the driver sets torch's own to it
            assert {seen["env"][name] for name in THREAD_ENV_VARS} == {expected}
            assert seen["request"]["threads"] == int(expected)

    def test_steps_2_3_4_hand_their_cpus_to_the_tools_they_run(self, tmp_path):
        from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor
        from funsuite_bgc_np.chemical_classification import ChemicalClassifier
        from funsuite_bgc_np.bioactivity_properties import BioactivityPropertiesPredictor

        assert ChemicalStructurePredictor(cpus=6).cpus == 6
        assert ChemicalStructurePredictor().cpus is None
        assert ChemicalClassifier(cpus=6).cpus == 6
        assert BioactivityPropertiesPredictor(cpus=6).cpus == 6
        assert ChemicalStructurePredictor(cpus=6).maspr_runner().threads == 6


class TestWebJobs:
    def test_the_default_and_the_cap_are_the_hosts_available_cpus(self):
        from funsuite_bgc_np.server.app import max_job_cpus

        assert max_job_cpus() == available_cpus()

    def test_chemical_structure_runs_with_the_jobs_cpus(self, tmp_path):
        from funsuite_bgc_np.server import pipeline_runner

        cmd = pipeline_runner.chemical_structure_command(Path("py"), Path("c.json"), tmp_path, tmp_path / "logs", 3)
        assert cmd[cmd.index("--cpus") + 1] == "3"
        cmd = pipeline_runner.chemical_structure_command(Path("py"), Path("c.json"), tmp_path, tmp_path / "logs")
        assert cmd[cmd.index("--cpus") + 1] == str(available_cpus())
        env = pipeline_runner._chemical_structure_env(3)
        assert {env[name] for name in THREAD_ENV_VARS} == {"3"}
