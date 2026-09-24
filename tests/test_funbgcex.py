import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.consolidation.parsers.funbgcex import FunBGCeXParser
from funsuite_bgc_np.funbgcex import (
    FUNBGCEX_DATA_FILES,
    FUNBGCEX_LAUNCHER_MODULE,
    bootstrap_funbgcex,
    check_funbgcex_assets,
    find_funbgcex_executable,
    funbgcex_assets_dir,
    funbgcex_package_problem,
    is_funbgcex_complete,
    run_funbgcex,
    stage_genbank_inputs,
    unmet_funbgcex_requirements,
    verify_funbgcex_dependencies,
)

#: Header upstream's BGCeXtractorMain writes (pandas index column first).
ALLBGCS_HEADER = (
    ",Fungus,BGC no.,Scaffold,Start position,End position,Locus tag start,Locus tag end,"
    "Number of genes,Core enzymes,Duplicated fungal proteins,Duplicated human homologues,"
    "Similar BGC,Similarity score,Metabolite from similar BGC,Pfam domains\n"
)
ALLBGCS_ROW = (
    '0,Aspergillus fumigatus Af293,1,NC_007194.1,1000,9000,AFUA_1G00100,AFUA_1G00140,5,'
    'PKS,none,none,BGC0000001,80,fumagillin,"[AFUA_1G00100: KAsynt, ketoacyl-synt]"\n'
)
BGFINDER_LINE = 'df.loc[df["locus_tag"] == locus_tag_list[i], "repeat_count"] = count'


def test_funbgcex_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    target = tmp_path / "custom_funbgcex"
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_DIR", str(target))
    assert funbgcex_assets_dir() == target


def test_find_funbgcex_executable_prefers_explicit(tmp_path: Path):
    script = tmp_path / "custom_funbgcex.py"
    script.write_text("print('hello')", encoding="utf-8")
    cmd = find_funbgcex_executable(explicit_path=script)
    assert cmd[-1] == str(script.resolve())


def test_find_funbgcex_executable_uses_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    script = tmp_path / "env_funbgcex.py"
    script.write_text("print('env')", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_SCRIPT", str(script))
    cmd = find_funbgcex_executable()
    assert cmd[-1] == str(script.resolve())


def test_find_funbgcex_executable_runs_installed_package_through_launcher(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("FUNSUITE_FUNBGCEX_SCRIPT", raising=False)
    with patch("importlib.util.find_spec", return_value=MagicMock()):
        assert find_funbgcex_executable() == [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]


def test_find_funbgcex_executable_never_runs_the_clone_or_a_path_binary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """T47: the third_party clone is not the pinned release, so it is no fallback."""
    clone_main = tmp_path / "source" / "funbgcex" / "main.py"
    clone_main.parent.mkdir(parents=True)
    clone_main.write_text("def main():\n    pass\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_DIR", str(tmp_path))
    monkeypatch.delenv("FUNSUITE_FUNBGCEX_SCRIPT", raising=False)
    with (
        pytest.raises(FileNotFoundError, match="Could not locate FunBGCeX executable"),
        patch("shutil.which", return_value="/usr/local/bin/funbgcex"),
        patch("importlib.util.find_spec", return_value=None),
    ):
        find_funbgcex_executable()


def test_is_funbgcex_complete_requires_allbgcs_csv(tmp_path: Path):
    out_dir = tmp_path / "sample_out"
    assert not is_funbgcex_complete(out_dir)

    out_dir.mkdir()
    assert not is_funbgcex_complete(out_dir)

    # all_clusters/ fills up before allBGCs.csv is written: never proof of completion
    clusters = out_dir / "all_clusters" / "Aspergillus_fumigatus_BGCs"
    clusters.mkdir(parents=True)
    (clusters / "BGC1.gbk").write_text("LOCUS\n//\n", encoding="utf-8")
    assert not is_funbgcex_complete(out_dir)

    csv_file = out_dir / "allBGCs.csv"
    csv_file.write_text("", encoding="utf-8")
    assert not is_funbgcex_complete(out_dir)

    csv_file.write_text(ALLBGCS_HEADER, encoding="utf-8")  # no BGC found
    assert is_funbgcex_complete(out_dir)


@pytest.mark.parametrize(
    ("version", "unmet", "expected"),
    [
        (None, [], "is not installed"),
        ("1.0.0", [], "runs only the pinned funbgcex==1.0.1"),
        ("1.0.1", ["biopython<2,>=1.85 (installed 1.81)"], "biopython<2,>=1.85 (installed 1.81)"),
        ("1.0.1", [], None),
    ],
)
def test_funbgcex_package_problem_enforces_the_pins(version, unmet, expected):
    with (
        patch("funsuite_bgc_np.funbgcex.installed_funbgcex_version", return_value=version),
        patch("funsuite_bgc_np.funbgcex.unmet_funbgcex_requirements", return_value=unmet),
    ):
        problem = funbgcex_package_problem()
    if expected is None:
        assert problem is None
    else:
        assert expected in problem


def test_unmet_funbgcex_requirements_checks_the_declared_bounds():
    """funbgcex 1.0.1's requires_dist, checked against installed versions (T47)."""
    declared = ["biopython<2,>=1.85", "pandas<3,>=2.2.3", "natsort<9,>=8.4", "tensorflow"]
    installed = {"biopython": "1.81", "pandas": "2.3.3", "natsort": "8.4.0"}

    def version(name):
        if name not in installed:
            raise importlib.metadata.PackageNotFoundError(name)
        return installed[name]

    with (
        patch("importlib.metadata.requires", return_value=declared),
        patch("importlib.metadata.version", side_effect=version),
    ):
        assert unmet_funbgcex_requirements() == [
            "biopython<2,>=1.85 (installed 1.81)",
            "tensorflow (not installed)",
        ]
        installed.update(biopython="1.88", tensorflow="2.21.0")
        assert unmet_funbgcex_requirements() == []


def test_check_funbgcex_assets_reads_the_installed_package_data(tmp_path: Path):
    package = tmp_path / "funbgcex"
    for relative in FUNBGCEX_DATA_FILES:
        (package / "data" / relative).parent.mkdir(parents=True, exist_ok=True)
        (package / "data" / relative).write_bytes(b"x")
    spec = SimpleNamespace(origin=str(package / "__init__.py"))
    with patch("importlib.util.find_spec", return_value=spec):
        assert check_funbgcex_assets()
        (package / "data" / "hmm" / "core" / "core.hmm").unlink()
        assert not check_funbgcex_assets()
    with patch("importlib.util.find_spec", return_value=None):
        assert not check_funbgcex_assets()


def test_stage_genbank_inputs_filters_extraneous_files(tmp_path: Path):
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    gbff = genome_dir / "sample.gbff"
    gbff.write_text("LOCUS       sample 1000 bp DNA linear\n//\n", encoding="utf-8")
    (genome_dir / "sample.fna").write_text(">sample\nATCG\n", encoding="utf-8")
    (genome_dir / "sample.gff").write_text("##gff-version 3\n", encoding="utf-8")
    (genome_dir / ".DS_Store").write_bytes(b"\x00")

    stage_dir = tmp_path / "staged"
    with stage_genbank_inputs(genome_dir, stage_dir) as clean_dir:
        staged_files = list(clean_dir.iterdir())
        assert len(staged_files) == 1
        assert staged_files[0].name == "sample.gbff"

    # Stage directory cleaned up
    assert not stage_dir.exists()


def test_stage_genbank_inputs_rejects_non_genbank(tmp_path: Path):
    genome_dir = tmp_path / "fasta_only"
    genome_dir.mkdir()
    (genome_dir / "sample.fna").write_text(">sample\nATCG\n", encoding="utf-8")
    (genome_dir / "sample.gff3").write_text("##gff-version 3\n", encoding="utf-8")

    stage_dir = tmp_path / "staged"
    with (
        pytest.raises(ValueError, match="FunBGCeX requires an annotated GenBank file"),
        stage_genbank_inputs(genome_dir, stage_dir),
    ):
        pass


def test_verify_funbgcex_dependencies_reports_missing():
    with (
        patch("shutil.which", return_value=None),
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.funbgcex.installed_funbgcex_version", return_value=None),
    ):
        missing = verify_funbgcex_dependencies()
        assert any("diamond" in m for m in missing)
        assert any("hmmscan" in m for m in missing)
        assert any("biopython" in m for m in missing)
        assert any("funbgcex==1.0.1" in m and "not installed" in m for m in missing)


def test_verify_funbgcex_dependencies_reports_incomplete_package_data():
    with (
        patch("shutil.which", return_value="/bin/tool"),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("funsuite_bgc_np.funbgcex.installed_funbgcex_version", return_value="1.0.1"),
        patch("funsuite_bgc_np.funbgcex.unmet_funbgcex_requirements", return_value=[]),
        patch("funsuite_bgc_np.funbgcex.check_funbgcex_assets", return_value=False),
    ):
        assert verify_funbgcex_dependencies() == [
            (
                "FunBGCeX package data incomplete (funbgcex/data lacks one of "
                f"{', '.join(FUNBGCEX_DATA_FILES)}). Recreate workflow/envs/funbgcex.yaml."
            )
        ]


def _genome(tmp_path: Path) -> Path:
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    (genome_dir / "test.gbk").write_text(
        "LOCUS       test 1000 bp DNA linear\n//\n", encoding="utf-8"
    )
    return genome_dir


def test_run_funbgcex_constructs_command(tmp_path: Path):
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    mock_run = MagicMock()

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("subprocess.run", mock_run),
    ):
        # Simulate output creation by writing allBGCs.csv during execution
        def fake_run(cmd, **kwargs):
            (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER + ALLBGCS_ROW, encoding="utf-8")
            return MagicMock(returncode=0)

        mock_run.side_effect = fake_run

        res = run_funbgcex(
            genome_dir,
            output_dir=tmp_path / "results",
            mode="all",
            gap=3000,
            bgc_gap=12000,
            min_length=150,
            workers=2,
        )
        assert res == out_dir
        assert mock_run.called
        called_cmd = mock_run.call_args[0][0]
        assert called_cmd[0] == "funbgcex"
        assert "-m" in called_cmd and called_cmd[called_cmd.index("-m") + 1] == "all"
        assert "-g" in called_cmd and called_cmd[called_cmd.index("-g") + 1] == "3000"
        assert (
            "-bg" in called_cmd and called_cmd[called_cmd.index("-bg") + 1] == "12000"
        )
        assert "-ml" in called_cmd and called_cmd[called_cmd.index("-ml") + 1] == "150"
        assert "-w" in called_cmd and called_cmd[called_cmd.index("-w") + 1] == "2"

    # A user-supplied entrypoint is not version-checked: no version in the manifest
    manifest = json.loads((out_dir / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] is None
    assert manifest["pinned_version"] == "1.0.1"
    assert manifest["bgc_count"] == 1
    assert manifest["command"] == called_cmd


def test_run_funbgcex_records_the_pinned_version_for_the_launcher(tmp_path: Path):
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    launcher = [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]

    def fake_run(cmd, **kwargs):
        (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER + ALLBGCS_ROW, encoding="utf-8")
        return MagicMock(returncode=0)

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=launcher),
        patch("funsuite_bgc_np.funbgcex.installed_funbgcex_version", return_value="1.0.1"),
        patch("subprocess.run", side_effect=fake_run),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results")

    manifest = json.loads((out_dir / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.0.1"
    bgcs = FunBGCeXParser().parse(out_dir, "genome")
    assert [b.method for b in bgcs] == ["upstream:funbgcex@1.0.1"]
    assert bgcs[0].mibig_top_hit == {
        "accession": "BGC0000001",
        "description": "fumagillin",
        "similarity": 80.0,
        "method": "upstream:funbgcex@1.0.1",
    }


def test_run_funbgcex_fails_when_allbgcs_csv_is_missing(tmp_path: Path):
    genome_dir = _genome(tmp_path)
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("subprocess.run", return_value=MagicMock(returncode=0)),
        pytest.raises(RuntimeError, match="exited without writing .*allBGCs.csv"),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results")
    assert not (tmp_path / "results" / "genome" / "funbgcex" / "funbgcex_manifest.json").exists()


def test_run_funbgcex_reuses_complete_results_after_preflight(tmp_path: Path):
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    out_dir = tmp_path / "out" / "genome" / "funbgcex"
    out_dir.mkdir(parents=True)
    (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER, encoding="utf-8")

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]) as prep,
        patch("subprocess.run") as mock_run,
    ):
        res = run_funbgcex(genome_dir, output_dir=tmp_path / "out")
        assert res == out_dir
        prep.assert_called_once()
        mock_run.assert_not_called()


def test_run_funbgcex_preflight_failure_is_not_masked_by_reusable_output(tmp_path: Path):
    """T47: a complete earlier output never skips the pre-flight check."""
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    out_dir = tmp_path / "out" / "genome" / "funbgcex"
    out_dir.mkdir(parents=True)
    (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER, encoding="utf-8")

    with (
        patch(
            "funsuite_bgc_np.funbgcex.prepare_funbgcex",
            side_effect=RuntimeError("FunBGCeX dependencies or assets are missing"),
        ),
        patch("subprocess.run") as mock_run,
        pytest.raises(RuntimeError, match="FunBGCeX dependencies or assets are missing"),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "out")
    mock_run.assert_not_called()


def test_parser_labels_output_without_manifest_as_unknown_version(tmp_path: Path):
    tool_dir = tmp_path / "funbgcex"
    tool_dir.mkdir()
    (tool_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER + ALLBGCS_ROW, encoding="utf-8")
    bgcs = FunBGCeXParser().parse(tool_dir, "genome")
    assert [b.method for b in bgcs] == ["upstream:funbgcex@unknown"]


def test_bootstrap_funbgcex_clones_source(tmp_path: Path):
    target = tmp_path / "funbgcex_assets"
    with patch("subprocess.run") as mock_run:
        bootstrap_funbgcex(assets_dir=target, clone_repo=True)
        assert mock_run.call_count == 1  # the clone only: the package is never pip-installed (T05)
        clone_cmd = mock_run.call_args[0][0]
        assert clone_cmd[0] == "git"
        assert clone_cmd[1] == "clone"
        assert str(target / "source") in clone_cmd


def test_bootstrap_funbgcex_rewrites_no_upstream_file(tmp_path: Path):
    """T47: the in-place BGfinder.py rewrite is gone; only the launcher guards pandas."""
    target = tmp_path / "funbgcex_assets"
    bgfinder = target / "source" / "funbgcex" / "BGfinder.py"
    bgfinder.parent.mkdir(parents=True)
    (bgfinder.parent / "main.py").write_text("def main():\n    pass\n", encoding="utf-8")
    bgfinder.write_text(BGFINDER_LINE + "\n", encoding="utf-8")
    with patch("subprocess.run") as mock_run:
        bootstrap_funbgcex(assets_dir=target, clone_repo=True)
    mock_run.assert_not_called()  # already cloned
    assert bgfinder.read_text(encoding="utf-8") == BGFINDER_LINE + "\n"


# --- funbgcex_launcher ------------------------------------------------------------------

FAKE_FUNBGCEX_MAIN = """\
import json
import sys


def main():
    import pandas as pd

    print(json.dumps({
        "argv": sys.argv[1:],
        "pyarrow_masked": "pyarrow" in sys.modules and sys.modules["pyarrow"] is None,
        "infer_string": pd.get_option("future.infer_string"),
    }))
    return 3
"""


def _run_launcher(args: list[str], pythonpath: Path | None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if pythonpath is not None:
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(pythonpath), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE, *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_launcher_guards_the_process_and_passes_arguments_through(tmp_path: Path):
    package = tmp_path / "funbgcex"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "main.py").write_text(FAKE_FUNBGCEX_MAIN, encoding="utf-8")
    before = {p.name: p.read_bytes() for p in package.iterdir() if p.is_file()}

    args = ["gbk_dir", "out_dir", "-m", "ripps", "-g", "3000", "--csv"]
    result = _run_launcher(args, pythonpath=tmp_path)

    assert result.returncode == 3, result.stderr  # main()'s return value is the exit code
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report == {"argv": args, "pyarrow_masked": True, "infer_string": False}
    # runtime guards only: no upstream file is edited
    assert {p.name: p.read_bytes() for p in package.iterdir() if p.is_file()} == before


def test_launcher_fails_loudly_without_the_package(tmp_path: Path):
    """No fallback to the third_party clone: a package that cannot be imported is an error.

    A shadowing package whose import fails stands in for a missing one, so the test runs
    whether or not funbgcex is installed here.
    """
    package = tmp_path / "funbgcex"
    package.mkdir()
    (package / "__init__.py").write_text(
        "raise ModuleNotFoundError(\"No module named 'funbgcex'\", name='funbgcex')\n",
        encoding="utf-8",
    )
    result = _run_launcher(["gbk_dir", "out_dir"], pythonpath=tmp_path)
    assert result.returncode == 1
    assert "No module named 'funbgcex'" in result.stderr
    assert result.stdout == ""
