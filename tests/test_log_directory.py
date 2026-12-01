"""T129: where the run logs of a ``funsuite`` command go.

One order, in ``reporting.resolve_log_root`` and each command's ``LogHome``: an explicit
``--log-dir``, else ``FUNSUITE_LOG_DIR``, else ``logs/`` beside the results the command works on
(the sample's results directory, or the output directory), else ``logs/`` in the current directory
for a command with nothing to be beside. The tests are driven by ``build_parser()`` (every
subcommand with ``--log-dir``), so a new command fails until its row is written here.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from funsuite_bgc_np import cli
from funsuite_bgc_np.base import resolve_tool_output_dir, sample_root_dir, tool_output_path
from funsuite_bgc_np.reporting import LOG_DIR_VARIABLE, resolve_log_root

Row = tuple[list[str], Callable[[Path], Path | None]]


def _subcommands() -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    """The parser and ``{primary name: subparser}`` (an alias shares its subparser)."""
    parser = cli.build_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    primary: dict[int, tuple[str, argparse.ArgumentParser]] = {}
    for name, sub in action.choices.items():
        primary.setdefault(id(sub), (name, sub))
    return parser, dict(primary.values())


PARSER, SUBCOMMANDS = _subcommands()
LOG_COMMANDS = sorted(
    name for name, sub in SUBCOMMANDS.items() if any("--log-dir" in a.option_strings for a in sub._actions)
)


def _under(*parts: str) -> Callable[[Path], Path]:
    return lambda tmp: tmp.joinpath(*parts)


#: command -> (arguments after its name with ``{tmp}`` for the test directory, the directory whose
#: ``logs/`` is expected when only the command's own default applies; ``None``: ``logs/`` of the
#: current directory). A command missing here fails ``test_every_command_has_a_row``.
ROWS: dict[str, Row] = {
    "gene-prediction": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "host-models": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "geneml": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "tiberius": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "vipsania": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "helixer": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "annevo": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "metaeuk": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "miniprot": (["{tmp}/data/S1", "--output-dir", "{tmp}/out"], _under("out")),
    "bgc-mining": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "antismash": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "fbgm": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "funbgcex": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "icsbgc": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "cassis": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "smips": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "interproscan": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "starfish": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "corefinder": (["{tmp}/data/S1", "--output-dir", "{tmp}/results"], _under("results", "S1")),
    "mine-consolidate": (["{tmp}/results/S1"], _under("results", "S1")),
    "bigscape": (["{tmp}/results/S1"], _under("results", "S1")),
    "mibig-blast": (["{tmp}/results/S1"], _under("results", "S1")),
    "bgc-annotate": (["{tmp}/results/S1"], _under("results", "S1")),
    "chemical-structure": (["{tmp}/results/S1"], _under("results", "S1")),
    "maspr": (["{tmp}/results/S1"], _under("results", "S1")),
    "paras": (["{tmp}/results/S1"], _under("results", "S1")),
    "chemical-classification": (["{tmp}/results/S1"], _under("results", "S1")),
    "bioactivity-properties": (["{tmp}/results/S1"], _under("results", "S1")),
    "merge-reports": (["{tmp}/results/S1"], _under("results", "S1")),
    "curated-join": (["{tmp}/results/S1"], _under("results", "S1")),
    "ripp": (["{tmp}/r.gbk", "-o", "{tmp}/out/ripp.json"], _under("out")),
    "bgc-mac": (["{tmp}/r.gbk", "-o", "{tmp}/out/mac.json"], _under("out")),
    "bgc-map": (["{tmp}/r.gbk", "--smiles", "C", "-o", "{tmp}/out/map.json"], _under("out")),
    "npclassifier": (["--smiles", "C", "-o", "{tmp}/out/np.json"], _under("out")),
    "classyfire": (["--smiles", "C", "-o", "{tmp}/out/cf.json"], _under("out")),
    "deeppk": (["--smiles", "C", "-o", "{tmp}/out/pk.json"], _under("out")),
    "admet-ai": (["--smiles", "C", "-o", "{tmp}/out/admet.json"], _under("out")),
    "chamois": (["{tmp}/r.gbk", "-o", "{tmp}/out/chamois.json"], _under("out")),
    "deeploc2": (["--fasta", "{tmp}/in.faa", "--output", "{tmp}/out"], _under("out")),
    "refhits": (["{tmp}/results/S1"], _under("results", "S1")),
    "eggnog": (["{tmp}/results/S1"], _under("results", "S1")),
    "kofamscan": (["{tmp}/results/S1"], _under("results", "S1")),
    "cazy": (["{tmp}/results/S1"], _under("results", "S1")),
    "cupp": (["{tmp}/results/S1"], _under("results", "S1")),
    "hitec": (["{tmp}/results/S1"], _under("results", "S1")),
    "contp": (["{tmp}/results/S1"], _under("results", "S1")),
    "merops": (["{tmp}/results/S1"], _under("results", "S1")),
    "tcdb": (["{tmp}/results/S1"], _under("results", "S1")),
    "phibase": (["{tmp}/results/S1"], _under("results", "S1")),
    "effectorp": (["{tmp}/results/S1"], _under("results", "S1")),
    "localizer": (["{tmp}/results/S1"], _under("results", "S1")),
    "funvfpred": (["{tmp}/results/S1"], _under("results", "S1")),
    "baktfold": (["{tmp}/results/S1"], _under("results", "S1")),
    # nothing to be beside: the current directory (setup, bootstrap-*) or each web job's own sample (view)
    "bootstrap-fbgm": ([], lambda tmp: None),
    "bootstrap-icsbgc": ([], lambda tmp: None),
    "bootstrap-cassis": ([], lambda tmp: None),
    "bootstrap-starfish": ([], lambda tmp: None),
    "bootstrap-corefinder": ([], lambda tmp: None),
    "bootstrap-maspr": ([], lambda tmp: None),
    "bootstrap-npclassifier": ([], lambda tmp: None),
    "bootstrap-paras": ([], lambda tmp: None),
    "bootstrap-hitec": ([], lambda tmp: None),
    "bootstrap-contp": ([], lambda tmp: None),
    "bootstrap-effectorp": ([], lambda tmp: None),
    "bootstrap-localizer": ([], lambda tmp: None),
    "bootstrap-funvfpred": ([], lambda tmp: None),
    "bootstrap-baktfold": ([], lambda tmp: None),
    "bootstrap-tiberius": ([], lambda tmp: None),
    "bootstrap-vipsania": ([], lambda tmp: None),
    "bootstrap-helixer": ([], lambda tmp: None),
    "bootstrap-annevo": ([], lambda tmp: None),
    "bootstrap-orthodb-pezizomycotina": ([], lambda tmp: None),
    "bootstrap-bigscape": ([], lambda tmp: None),
    "bootstrap-bgc-mac-map": ([], lambda tmp: None),
    "setup": ([], lambda tmp: None),
    "view": (["{tmp}/results"], lambda tmp: None),
}

#: Standalone commands that print their result: with neither ``-o`` nor ``--workdir`` there is no
#: directory to be beside, and ``logs/`` stays in the current directory.
STDOUT_ONLY = {
    "ripp": ["{tmp}/r.gbk"],
    "bgc-mac": ["{tmp}/r.gbk"],
    "bgc-map": ["{tmp}/r.gbk", "--smiles", "C"],
    "npclassifier": ["--smiles", "C"],
    "paras": ["{tmp}/proteins.fasta"],
    "classyfire": ["--smiles", "C"],
    "deeppk": ["--smiles", "C"],
    "admet-ai": ["--smiles", "C"],
    "chamois": ["{tmp}/r.gbk"],
}


def _argv(name: str, row: list[str], tmp: Path, *extra: str) -> list[str]:
    return [name, *(part.replace("{tmp}", str(tmp)) for part in row), *extra]


def test_every_command_has_a_row() -> None:
    """The rows come from the parser: a new subcommand with ``--log-dir`` must be added above."""
    assert LOG_COMMANDS, "no subcommand with --log-dir"
    assert set(ROWS) == set(LOG_COMMANDS)
    assert set(STDOUT_ONLY) <= set(ROWS)
    # setup, every bootstrap-*, view and the tools that print their result are the only commands
    # that can reach the current directory
    nothing_to_be_beside = {name for name, (_arguments, beside) in ROWS.items() if beside(Path("x")) is None}
    assert nothing_to_be_beside == {n for n in LOG_COMMANDS if n in ("setup", "view") or n.startswith("bootstrap-")}


@pytest.mark.parametrize("name", LOG_COMMANDS)
def test_the_default_of_every_log_dir_option_is_none_and_the_command_declares_where_it_logs(name: str) -> None:
    sub = SUBCOMMANDS[name]
    assert sub.get_default("log_dir") is None
    home = sub.get_default("log_home")
    assert isinstance(home, cli.LogHome) and home.where
    # --help says what the default is, and names the variable
    help_text = "".join(sub.format_help().split())  # argparse wraps at hyphens and spaces
    assert LOG_DIR_VARIABLE in help_text
    assert "".join(home.where.split()) in help_text


@pytest.mark.parametrize("name", LOG_COMMANDS)
def test_the_resolution_rung_each_command_uses(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """explicit ``--log-dir`` > ``FUNSUITE_LOG_DIR`` > ``logs/`` beside the results > ``logs/`` here."""
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    row, expected_beside = ROWS[name]
    for existing in ("results/S1", "data/S1"):  # the inputs of the rows exist
        (tmp_path / existing).mkdir(parents=True, exist_ok=True)
    explicit, variable = tmp_path / "explicit", tmp_path / "from-variable"

    # 3 and 4: neither the flag nor the variable
    args = PARSER.parse_args(_argv(name, row, tmp_path))
    beside = expected_beside(tmp_path)
    if beside is None:
        assert cli._log_root(args) == Path("logs")
    else:
        assert cli._log_root(args).resolve() == (beside / "logs").resolve()

    # 2: the variable wins over the command's own default
    monkeypatch.setenv(LOG_DIR_VARIABLE, str(variable))
    assert cli._log_root(PARSER.parse_args(_argv(name, row, tmp_path))) == variable

    # 1: the flag wins over the variable
    args = PARSER.parse_args(_argv(name, row, tmp_path, "--log-dir", str(explicit)))
    assert cli._log_root(args) == explicit


@pytest.mark.parametrize("name", sorted(STDOUT_ONLY))
def test_a_tool_that_only_prints_its_result_has_nothing_to_be_beside(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    args = PARSER.parse_args(_argv(name, STDOUT_ONLY[name], tmp_path))
    assert cli._log_root(args) == Path("logs")
    if name in ("admet-ai", "chamois"):
        workdir = tmp_path / "work"
        args = PARSER.parse_args(_argv(name, STDOUT_ONLY[name], tmp_path, "--workdir", str(workdir)))
        assert cli._log_root(args).resolve() == (workdir / "logs").resolve()


def test_the_bgc_mining_tool_commands_log_where_they_write(tmp_path: Path) -> None:
    """``results/S1/logs`` for the usual ``--output-dir results``, and also for the Snakemake adapters'
    ``--output-dir results/S1`` and for an output directory named like the sample's tool directory:
    each follows the directory the tool's own output lands in."""
    genome = tmp_path / "data" / "S1"
    genome.mkdir(parents=True)
    for index, relative in enumerate((("results",), ("results", "S1"), ("results", "S1", "fbgm"))):
        output = tmp_path.joinpath(str(index), *relative)
        args = PARSER.parse_args(["fbgm", str(genome), "--output-dir", str(output)])
        wrote = tool_output_path(genome, output, "fbgm")
        assert cli._log_root(args) == wrote.parent / "logs"
        # computing the path creates nothing; the old helper still makes it
        assert not wrote.exists()
        assert resolve_tool_output_dir(genome, output, "fbgm") == wrote and wrote.is_dir()
    # `bgc-mining` / `antismash` write <output-dir>/<sample> (discover_bgcs)
    for output in (tmp_path / "results", tmp_path / "results" / "S1", tmp_path / "custom"):
        for name in ("bgc-mining", "antismash"):
            args = PARSER.parse_args([name, str(genome), "--output-dir", str(output)])
            assert cli._log_root(args) == sample_root_dir(output, "S1") / "logs"


@pytest.mark.parametrize(
    ("given", "sample"),
    [
        ("results/S1", "results/S1"),
        ("results/S1/consolidated/fungi_bgc_consolidated.json", "results/S1"),
        ("results/S1/chemical_structure/chemical_structure.json", "results/S1"),
        ("results/S1/chemical_classification/chemical_classification.json", "results/S1"),
        ("elsewhere/report.json", "elsewhere"),
    ],
)
def test_a_report_given_to_steps_2_to_4_logs_in_its_sample(tmp_path: Path, given: str, sample: str) -> None:
    path = tmp_path / given
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix:
        path.write_text("{}")
    else:
        path.mkdir(exist_ok=True)
    for name in ("chemical-structure", "maspr", "chemical-classification", "bioactivity-properties"):
        args = PARSER.parse_args([name, str(path)])
        assert cli._log_root(args).resolve() == (tmp_path / sample / "logs").resolve(), name


# ---- real commands, started from another directory -------------------------------------------


@pytest.fixture
def elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The directory the command is started in: empty, and not the one the results are in."""
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    cwd = tmp_path / "started-here"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    return cwd


def _run_dirs(logs: Path) -> list[Path]:
    return sorted(logs.glob("run-*"))


def test_consolidate_started_elsewhere_logs_beside_the_sample_and_leaves_the_cwd_empty(
    tmp_path: Path, elsewhere: Path
) -> None:
    sample = tmp_path / "results" / "S1"
    (sample / "antismash").mkdir(parents=True)
    with patch.object(cli, "consolidate_sample", return_value=SimpleNamespace(bgcs=[], tools_detected=[])):
        assert cli.main(["consolidate", str(sample), "--skip-bigscape", "--skip-mibig-blast"]) == 0
    assert os.listdir(elsewhere) == []  # no logs/ here
    (run,) = _run_dirs(sample / "logs")
    assert (run / "initialization.log").is_file()
    assert any(run.rglob("tool_01_*.log"))


def test_icsbgc_started_elsewhere_logs_beside_the_sample(tmp_path: Path, elsewhere: Path) -> None:
    genome = tmp_path / "data" / "S1"
    genome.mkdir(parents=True)
    results = tmp_path / "results"
    with (
        patch.object(cli, "prepare_icsbgc"),
        patch.object(cli, "run_icsbgc") as run,
    ):
        assert cli.main(["icsbgc", str(genome), "--output-dir", str(results), "--skip-cassis"]) == 0
    run.assert_called_once()
    assert os.listdir(elsewhere) == []
    assert len(_run_dirs(results / "S1" / "logs")) == 1


def test_antismash_started_elsewhere_logs_beside_the_sample(tmp_path: Path, elsewhere: Path) -> None:
    genome = tmp_path / "data" / "S1"
    genome.mkdir(parents=True)
    results = tmp_path / "results"
    with (
        patch.object(cli, "ensure_tool_ready"),
        patch.object(cli, "prepare_antismash"),
        patch.object(cli, "discover_bgcs") as discover,
    ):
        assert cli.main(["antismash", str(genome), "--output-dir", str(results)]) == 0
    discover.assert_called_once()
    assert os.listdir(elsewhere) == []
    assert len(_run_dirs(results / "S1" / "logs")) == 1


def test_the_variable_names_the_directory_and_the_sample_gets_none(
    tmp_path: Path, elsewhere: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample = tmp_path / "results" / "S1"
    (sample / "antismash").mkdir(parents=True)
    monkeypatch.setenv(LOG_DIR_VARIABLE, str(tmp_path / "all-logs"))
    with patch.object(cli, "consolidate_sample", return_value=SimpleNamespace(bgcs=[], tools_detected=[])):
        cli.main(["consolidate", str(sample), "--skip-bigscape", "--skip-mibig-blast"])
        # the flag still wins over the variable
        cli.main(["consolidate", str(sample), "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "flag")])
    assert os.listdir(elsewhere) == [] and not (sample / "logs").exists()
    assert len(_run_dirs(tmp_path / "all-logs")) == 1
    assert len(_run_dirs(tmp_path / "flag")) == 1


@pytest.mark.parametrize(
    ("argv", "function"),
    [(["setup", "--check-only"], "setup_all_tools"), (["bootstrap-bigscape"], "bootstrap_bigscape")],
)
def test_setup_and_bootstrap_keep_logs_in_the_current_directory(elsewhere: Path, argv: list[str], function: str) -> None:
    """The commands with nothing to be beside: ``logs/`` of the working directory, as documented."""
    with patch.object(cli, function, return_value=SimpleNamespace(ok=True)) as called:
        assert cli.main(argv) == 0
    called.assert_called_once()
    assert os.listdir(elsewhere) == ["logs"]
    assert len(_run_dirs(elsewhere / "logs")) == 1


def test_view_passes_its_log_dir_to_the_jobs_it_runs(
    tmp_path: Path, elsewhere: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server writes no run log; before T129 ``funsuite view --log-dir`` was accepted and ignored."""
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    with patch.object(cli, "run_view", return_value=0) as view:
        assert cli.main(["view", str(tmp_path / "results"), "--log-dir", str(tmp_path / "job-logs")]) == 0
        view.assert_called_once()
        assert os.environ[LOG_DIR_VARIABLE] == str((tmp_path / "job-logs").resolve())
        monkeypatch.delenv(LOG_DIR_VARIABLE)
        assert cli.main(["view", str(tmp_path / "results")]) == 0
        assert LOG_DIR_VARIABLE not in os.environ
    assert os.listdir(elsewhere) == []


@pytest.mark.parametrize(
    "argv",
    [
        ["bgc-mining", "{tmp}/typo/S1"],
        ["antismash", "{tmp}/typo/S1"],
        ["fbgm", "{tmp}/typo/S1"],
        ["corefinder", "{tmp}/typo/S1"],
        ["consolidate", "{tmp}/typo/S1"],
        ["bigscape", "{tmp}/typo/S1"],
        ["mibig-blast", "{tmp}/typo/S1"],
        ["chemical-structure", "{tmp}/typo/S1"],
        ["chemical-classification", "{tmp}/typo/S1"],
        ["bioactivity-properties", "{tmp}/typo/S1"],
    ],
)
def test_an_input_that_does_not_exist_makes_no_results_directory_for_its_logs(
    argv: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mistyped sample name must not leave `<typo>/logs/run-*` behind: with no input there is nothing
    to be beside, and the run falls back to `logs/` of the current directory."""
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    args = PARSER.parse_args([part.replace("{tmp}", str(tmp_path)) for part in argv])
    assert cli._log_root(args) == Path("logs")


def test_a_log_directory_that_cannot_be_made_says_how_to_name_another(tmp_path: Path, elsewhere: Path) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("not a directory")
    with pytest.raises(OSError, match="cannot make the run-log directory") as failure:
        cli.main(["setup", "--check-only", "--log-dir", str(blocker)])
    assert LOG_DIR_VARIABLE in str(failure.value) and "--log-dir" in str(failure.value)


def test_resolve_log_root_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(LOG_DIR_VARIABLE, raising=False)
    beside = tmp_path / "results" / "S1"
    assert resolve_log_root() == Path("logs")
    assert resolve_log_root(None, beside=beside) == beside / "logs"
    monkeypatch.setenv(LOG_DIR_VARIABLE, "   ")
    assert resolve_log_root(None, beside=beside) == beside / "logs"  # empty is unset
    monkeypatch.setenv(LOG_DIR_VARIABLE, str(tmp_path / "var"))
    assert resolve_log_root(None, beside=beside) == tmp_path / "var"
    assert resolve_log_root(tmp_path / "flag", beside=beside) == tmp_path / "flag"
    assert resolve_log_root("", beside=beside) == tmp_path / "var"  # an empty flag names nothing
