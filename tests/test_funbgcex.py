import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.models import FunbgcsSimilarBgc
from funsuite_bgc_np.consolidation.parsers.funbgcex import FunBGCeXParser
from funsuite_bgc_np.funbgcex import (
    FUNBGCEX_DATA_FILES,
    FUNBGCEX_LAUNCHER_MODULE,
    FUNBGCEX_RUN_ENTRIES,
    FUNBGCEX_RUNTIME_BINARIES,
    check_funbgcex_assets,
    check_funbgcex_query,
    find_funbgcex_executable,
    funbgcex_binaries,
    funbgcex_launches_package,
    funbgcex_package_problem,
    funbgcex_pfam_names,
    is_funbgcex_complete,
    run_funbgcex,
    stage_genbank_inputs,
    unmet_funbgcex_requirements,
    verify_funbgcex_dependencies,
)
from funsuite_bgc_np.setup_tools import bootstrap_tool

#: Header upstream's BGCeXtractorMain writes (pandas index column first).
ALLBGCS_HEADER = (
    ",Fungus,BGC no.,Scaffold,Start position,End position,Locus tag start,Locus tag end,"
    "Number of genes,Core enzymes,Duplicated fungal proteins,Duplicated human homologues,"
    "Similar BGC,Similarity score,Metabolite from similar BGC,Pfam domains\n"
)
ALLBGCS_ROW = (
    '0,Aspergillus fumigatus Af293,1,NC_007194.1,1000,9000,AFUA_1G00100,AFUA_1G00140,5,'
    'PKS,none,none,FBGC00287,80,fumagillin/pseurotin,"[AFUA_1G00100: KAsynt, ketoacyl-synt]"\n'
)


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
    """T47/T74: no source clone is a fallback; the retired FUNSUITE_FUNBGCEX_DIR is ignored."""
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
        problem, hint = verify_funbgcex_dependencies()
    assert problem == (
        "FunBGCeX package data incomplete (funbgcex/data lacks one of "
        f"{', '.join(FUNBGCEX_DATA_FILES)}). Recreate workflow/envs/funbgcex.yaml."
    )
    # One line says where it was checked and where FunBGCeX lives (T86).
    assert hint.startswith("FUNSUITE_FUNBGCEX_ENV is not set") and "funsuite-funbgcex" in hint


# --- FUNSUITE_FUNBGCEX_ENV (T86) -----------------------------------------------------------


def _funbgcex_env(root: Path, binaries=FUNBGCEX_RUNTIME_BINARIES) -> Path:
    """A funsuite-funbgcex layout: ``bin/python`` (never executed here) and the binaries."""
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("python", *binaries):
        (bin_dir / name).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    return bin_dir / "python"


def test_the_funbgcex_env_is_probed_and_runs_the_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """From another env, FunBGCeX runs with funsuite-funbgcex's interpreter, bin/ first."""
    python = _funbgcex_env(tmp_path / "funsuite-funbgcex")
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_ENV", str(python.parent.parent))
    monkeypatch.delenv("FUNSUITE_FUNBGCEX_SCRIPT", raising=False)
    monkeypatch.setenv("PYTHONPATH", "/root-env/leak")
    package = tmp_path / "site-packages" / "funbgcex"
    for relative in FUNBGCEX_DATA_FILES:
        (package / "data" / relative).parent.mkdir(parents=True, exist_ok=True)
        (package / "data" / relative).write_bytes(b"x")
    probed: list[Path] = []

    def status(interpreter: Path, modules: dict[str, str]) -> dict[str, bool]:
        probed.append(interpreter)
        return {pip: True for pip in modules.values()}

    def fake_run(cmd, **kwargs):
        runs.append((cmd, kwargs.get("env")))
        (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER, encoding="utf-8")
        return MagicMock(returncode=0)

    runs: list = []
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    with (
        patch("funsuite_bgc_np.funbgcex.module_status", side_effect=status),
        patch("funsuite_bgc_np.funbgcex.distribution_version", return_value="1.0.1") as version,
        patch("funsuite_bgc_np.funbgcex.unmet_requirements", return_value=[]) as unmet,
        patch("funsuite_bgc_np.funbgcex.module_location", return_value=package) as location,
        patch("funsuite_bgc_np.funbgcex.run_process", side_effect=fake_run),
    ):
        assert verify_funbgcex_dependencies() == []
        run_funbgcex(_genome(tmp_path), output_dir=tmp_path / "results")

    assert set(probed) == {python}
    version.assert_called_with(python, "funbgcex")
    unmet.assert_called_with(python, "funbgcex")
    location.assert_called_with(python, "funbgcex")
    [(cmd, env)] = runs
    assert cmd[:3] == [str(python), "-m", FUNBGCEX_LAUNCHER_MODULE]
    # upstream calls diamond/hmmscan by name: the env's bin/ leads PATH; no PYTHONPATH leaks
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent)
    assert "PYTHONPATH" not in env
    manifest = json.loads((out_dir / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.0.1"


def test_the_funbgcex_env_variable_is_strict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A binary or interpreter missing from the named env is not looked up elsewhere."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for name in FUNBGCEX_RUNTIME_BINARIES:
        (elsewhere / name).write_text("#!/bin/sh\n", encoding="utf-8")
        (elsewhere / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{elsewhere}{os.pathsep}{os.environ['PATH']}")
    python = _funbgcex_env(tmp_path / "funsuite-funbgcex", binaries=("hmmscan", "hmmfetch", "hmmpress"))
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_ENV", str(python.parent.parent))

    binaries = funbgcex_binaries()
    assert binaries["diamond"] is None
    assert binaries["hmmscan"] == str(python.parent / "hmmscan")

    monkeypatch.setenv("FUNSUITE_FUNBGCEX_ENV", str(tmp_path / "missing-env"))
    missing = verify_funbgcex_dependencies()
    assert any(m.startswith("No Python interpreter at") for m in missing)
    assert f"in {tmp_path / 'missing-env'} ($FUNSUITE_FUNBGCEX_ENV): diamond, hmmscan" in missing[0]
    assert any("funbgcex==1.0.1" in m and "not installed" in m for m in missing)
    assert missing[-1].startswith("FUNSUITE_FUNBGCEX_ENV names")
    with pytest.raises(FileNotFoundError, match="FUNSUITE_FUNBGCEX_ENV names"):
        find_funbgcex_executable()


def test_without_the_variable_the_message_names_the_setup_step(monkeypatch: pytest.MonkeyPatch):
    with (
        patch("shutil.which", return_value=None),
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.funbgcex.installed_funbgcex_version", return_value=None),
    ):
        missing = verify_funbgcex_dependencies()
    assert all("conda install" not in m for m in missing)
    assert any(
        "FUNSUITE_FUNBGCEX_ENV is not set" in m and "funsuite setup --tools funbgcex" in m
        for m in missing
    )


def _genome(tmp_path: Path) -> Path:
    """A GenBank record cut short (no ORIGIN): real FunBGCeX 1.0.1 raises on it."""
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    (genome_dir / "test.gbk").write_text(
        "LOCUS       test 1000 bp DNA linear\n//\n", encoding="utf-8"
    )
    return genome_dir


#: What upstream 1.0.1's ``data/hmm/fungalSM/fungalSM.hmm`` looks like where ``-m pfam`` reads it:
#: HMMER3 profiles, one ``NAME`` line each (the real file lists 623, among them ``PKS_KS``).
FAKE_FUNGALSM_HMM = "".join(
    f"HMMER3/f [3.4 | Aug 2023]\nNAME  {name}\nACC   PF00001.1\nLENG  100\n//\n"
    for name in ("2-Hacid_dh", "PKS_AT", "PKS_KS", "PKS_NRPS_MT", "fPKS_DH", "fPKS_KR")
)


def _fake_funbgcex_package(tmp_path: Path) -> Path:
    package = tmp_path / "site-packages" / "funbgcex"
    hmm = package / "data" / "hmm" / "fungalSM" / "fungalSM.hmm"
    hmm.parent.mkdir(parents=True)
    hmm.write_text(FAKE_FUNGALSM_HMM, encoding="utf-8")
    return package


def test_pfam_names_are_the_name_lines_of_the_installed_packages_hmm(tmp_path: Path):
    package = _fake_funbgcex_package(tmp_path)
    with patch("funsuite_bgc_np.funbgcex.module_location", return_value=package) as where:
        hmm, names = funbgcex_pfam_names()
    where.assert_called_once()  # the package is located in FunBGCeX's interpreter, never imported here
    assert hmm == package / "data" / "hmm" / "fungalSM" / "fungalSM.hmm"
    assert names == ["2-Hacid_dh", "PKS_AT", "PKS_KS", "PKS_NRPS_MT", "fPKS_DH", "fPKS_KR"]


def test_pfam_names_fail_loudly_when_the_package_or_its_list_is_missing(tmp_path: Path):
    with patch("funsuite_bgc_np.funbgcex.module_location", return_value=None):
        with pytest.raises(FileNotFoundError, match=r"protein family list .*funsuite setup --tools funbgcex"):
            funbgcex_pfam_names()
    with patch("funsuite_bgc_np.funbgcex.module_location", return_value=tmp_path / "no_package"):
        with pytest.raises(FileNotFoundError, match="cannot be checked"):
            funbgcex_pfam_names()


def test_an_unknown_pfam_name_is_refused_with_the_closest_names(tmp_path: Path):
    package = _fake_funbgcex_package(tmp_path)
    with patch("funsuite_bgc_np.funbgcex.module_location", return_value=package):
        check_funbgcex_query("pfam", pfam="PKS_KS")  # a NAME of the file: accepted
        with pytest.raises(ValueError) as typo:
            check_funbgcex_query("pfam", pfam="PKS_K")
        with pytest.raises(ValueError) as case:
            check_funbgcex_query("pfam", pfam="pks_ks")  # upstream is case-sensitive, the hint is not
        with pytest.raises(ValueError) as unrelated:
            check_funbgcex_query("pfam", pfam="zzzzzzzz")
    message = str(typo.value)
    assert "'PKS_K' is not a protein family" in message and "6 names" in message
    assert "Closest names: PKS_KS" in message
    assert "y/n" in message and "grep '^NAME'" in message  # why it is refused, and how to list them
    assert "Closest names: PKS_KS" in str(case.value)
    assert "No name resembles it" in str(unrelated.value)


def test_a_pfam_or_target_run_without_its_query_is_refused_before_launch(tmp_path: Path):
    with pytest.raises(ValueError, match=r"mode 'pfam' needs the name .*--pfam"):
        check_funbgcex_query("pfam", pfam=None)
    with pytest.raises(ValueError, match=r"mode 'target' needs the FASTA file .*--fasta"):
        check_funbgcex_query("target", fasta=None)
    with pytest.raises(ValueError, match=r"mode 'target': the FASTA file does not exist: .*missing\.fa"):
        check_funbgcex_query("target", fasta=tmp_path / "missing.fa")
    queries = tmp_path / "queries.fa"
    queries.write_text(">q\nMKV\n", encoding="utf-8")
    check_funbgcex_query("target", fasta=queries)


def test_the_pfam_list_is_read_only_for_a_pfam_run_of_the_installed_package():
    with patch("funsuite_bgc_np.funbgcex.module_location") as where:
        for mode in ("all", "ripps", "sre", "human", "target"):
            check_funbgcex_query(mode, fasta=__file__)
        check_funbgcex_query("pfam", pfam="whatever", check_pfam_names=False)  # a user-supplied script
    where.assert_not_called()
    assert funbgcex_launches_package([sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]) is True
    assert funbgcex_launches_package([sys.executable, "/scripts/my_funbgcex.py"]) is False


def test_run_funbgcex_refuses_a_bad_pfam_name_before_anything_is_launched(tmp_path: Path):
    package = _fake_funbgcex_package(tmp_path)
    genome_dir = _genome(tmp_path)
    launcher = [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=launcher),
        patch("funsuite_bgc_np.funbgcex.module_location", return_value=package),
        patch("funsuite_bgc_np.funbgcex.run_process") as launched,
        pytest.raises(ValueError, match="'PKS_K' is not a protein family"),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results", mode="pfam", pfam="PKS_K")
    launched.assert_not_called()
    assert not [f for f in (tmp_path / "results").rglob("*") if f.is_file()]  # nothing was written either
    assert not list((tmp_path / "results").rglob("_staged_gbk"))  # the input was not even staged


def test_run_funbgcex_passes_a_good_pfam_name_and_does_not_check_a_custom_script(tmp_path: Path):
    package = _fake_funbgcex_package(tmp_path)
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"

    def fake_run(cmd, **kwargs):
        (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER, encoding="utf-8")
        return MagicMock(returncode=0)

    launcher = [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=launcher),
        patch("funsuite_bgc_np.funbgcex.module_location", return_value=package),
        patch("funsuite_bgc_np.funbgcex.run_process", side_effect=fake_run) as launched,
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results", mode="pfam", pfam="PKS_KS")
    command = launched.call_args[0][0]
    assert command[command.index("-p") + 1] == "PKS_KS"

    # A user-supplied script has its own database: its names are not checked against the package's.
    (out_dir / "allBGCs.csv").unlink()
    custom = [sys.executable, "/scripts/my_funbgcex.py"]
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=custom),
        patch("funsuite_bgc_np.funbgcex.module_location") as where,
        patch("funsuite_bgc_np.funbgcex.run_process", side_effect=fake_run),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results", mode="pfam", pfam="my_own_family")
    where.assert_not_called()


def test_run_funbgcex_has_no_download_option():
    """T117: `auto_download` was accepted and never read, so a caller that passed it believed
    something was downloaded. Downloads happen only in `funsuite setup`."""
    import inspect

    from funsuite_bgc_np.mining import discover_bgcs

    assert "auto_download" not in inspect.signature(run_funbgcex).parameters
    with pytest.raises(TypeError, match="'auto_download'"):
        discover_bgcs(["x"], auto_download=True)


def test_funsuite_funbgcex_hands_a_closed_stdin_to_upstream(tmp_path: Path):
    """T117, end to end on a stand-in for upstream 1.0.1's pfam prompt: the launcher command is
    started through the reporter with a closed stdin, so the question meets end-of-file at once
    (here exit 1) instead of waiting for a terminal; the failure reaches the caller."""
    from funsuite_bgc_np.reporting import PipelineReporter

    genome_dir = _genome(tmp_path)
    asks = tmp_path / "asks.py"
    asks.write_text(
        "print('PKS_K does not exist in the database.')\n"
        "input('Do you want to check the available protein family names? y/n: ')\n",
        encoding="utf-8",
    )
    reporter = PipelineReporter(tmp_path / "logs")
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=[sys.executable, str(asks)]),
        pytest.raises(subprocess.CalledProcessError) as failed,
    ):
        run_funbgcex(
            genome_dir,
            output_dir=tmp_path / "results",
            mode="pfam",
            pfam="PKS_K",
            reporter=reporter,
            timeout_min=1,
        )
    assert failed.value.returncode == 1 and "EOFError" in failed.value.output


def test_run_funbgcex_constructs_command(tmp_path: Path):
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    mock_run = MagicMock()

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("funsuite_bgc_np.funbgcex.run_process", mock_run),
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
        # T74: always one worker, the only setting under which upstream reports a crash
        assert "-w" in called_cmd and called_cmd[called_cmd.index("-w") + 1] == "1"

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
        patch("funsuite_bgc_np.funbgcex.run_process", side_effect=fake_run),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results")

    manifest = json.loads((out_dir / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.0.1"
    bgcs = FunBGCeXParser().parse(out_dir, "genome")
    assert [b.method for b in bgcs] == ["upstream:funbgcex@1.0.1"]
    # The "Similar BGC" is an entry of the FunBGCs database, not a MIBiG hit (T134): it is kept in
    # its own field, labelled with the version, and `mibig_top_hit` stays empty so the MIBiG
    # search still covers the BGC.
    assert bgcs[0].mibig_top_hit is None
    assert bgcs[0].funbgcs_similar_bgc == FunbgcsSimilarBgc(
        accession="FBGC00287",
        description="fumagillin/pseurotin",
        similarity=80.0,
        method="upstream:funbgcex@1.0.1",
    )
    assert bgcs[0].metadata["similar_bgc"] == "FBGC00287"  # the raw columns stay in the evidence


def test_run_funbgcex_fails_when_allbgcs_csv_is_missing(tmp_path: Path):
    genome_dir = _genome(tmp_path)
    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("funsuite_bgc_np.funbgcex.run_process", return_value=MagicMock(returncode=0)),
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
    assert bgcs[0].funbgcs_similar_bgc.method == "upstream:funbgcex@unknown"


def test_parser_never_puts_a_similar_bgc_in_mibig_top_hit(tmp_path: Path):
    """T134: every "Similar BGC" is a FunBGCs-database entry (`FBGC#####`, `FPROT#####`).

    A row without one (`-`) has no entry; a row without a score keeps the entry with
    `similarity: None`; a placeholder metabolite (`-`) is an empty description. None of them is a
    MIBiG hit, whatever the id looks like.
    """
    tool_dir = tmp_path / "funbgcex"
    tool_dir.mkdir()
    rows = (
        '0,Aspergillus fumigatus Af293,1,NC_007194.1,1000,9000,AFUA_1G00100,AFUA_1G00140,5,PKS,none,none,-,-,-,"[AFUA_1G00100: KAsynt]"\n'
        '1,Aspergillus fumigatus Af293,2,NC_007194.1,20000,29000,AFUA_1G00200,AFUA_1G00240,5,NRPS,none,none,FPROT00001,-,-,"[AFUA_1G00200: none]"\n'
        '2,Aspergillus fumigatus Af293,3,NC_007194.1,40000,49000,AFUA_1G00300,AFUA_1G00340,5,PKS,none,none,FBGC00001,100,pyripyropene A,"[AFUA_1G00300: none]"\n'
    )
    (tool_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER + rows, encoding="utf-8")
    (tool_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
    bgcs = FunBGCeXParser().parse(tool_dir, "genome")

    assert [b.mibig_top_hit for b in bgcs] == [None, None, None]
    assert bgcs[0].funbgcs_similar_bgc is None
    assert bgcs[1].funbgcs_similar_bgc == FunbgcsSimilarBgc(
        accession="FPROT00001", description="", similarity=None, method="upstream:funbgcex@1.0.1"
    )
    assert bgcs[2].funbgcs_similar_bgc == FunbgcsSimilarBgc(
        accession="FBGC00001", description="pyripyropene A", similarity=100.0, method="upstream:funbgcex@1.0.1"
    )


def test_setup_downloads_nothing_for_funbgcex(capsys: pytest.CaptureFixture[str]):
    """T74: the databases ship in the pinned wheel, so setup neither clones nor downloads."""
    with patch("subprocess.run") as mock_run, patch("urllib.request.urlopen") as mock_urlopen:
        assert bootstrap_tool("funbgcex") is True
    mock_run.assert_not_called()
    mock_urlopen.assert_not_called()
    assert "funbgcex: no assets to download" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [
        ["bootstrap-funbgcex"],
        ["funbgcex", "genome", "-w", "2"],
        ["funbgcex", "genome", "--workers", "2"],
        ["bgc-mining", "genome", "--funbgcex-workers", "2"],
    ],
)
def test_cli_has_no_funbgcex_clone_or_workers_option(argv: list[str]):
    """T74: nothing to bootstrap, and the worker count is not the user's to raise."""
    with pytest.raises(SystemExit):
        build_parser().parse_args(argv)


#: Stands in for upstream 1.0.1's ``main`` on a genome whose analysis raises: one worker lets
#: the exception end the process; ``-w > 1`` loses it in ``ProcessPoolExecutor.map`` and
#: writes the header-only ``allBGCs.csv`` (``BGCeXtractorMain``, checked on the real wheel).
FAKE_CRASHING_FUNBGCEX = f"""\
import argparse
import os

parser = argparse.ArgumentParser()
parser.add_argument("gbk_dir")
parser.add_argument("output_dir")
parser.add_argument("-w", "--workers", type=int, default=1)
args, _ = parser.parse_known_args()
os.makedirs(os.path.join(args.output_dir, "results", "test_results", "temp"))
if args.workers == 1:
    raise ValueError("Premature end of sequence data marker '//' found")
with open(os.path.join(args.output_dir, "allBGCs.csv"), "w") as fh:
    fh.write({ALLBGCS_HEADER!r})
"""


def test_run_funbgcex_fails_when_upstream_crashes_on_the_genome(tmp_path: Path):
    """T74: a crashed genome fails the run instead of reading as "no BGC found"."""
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    script = tmp_path / "fake_funbgcex.py"
    script.write_text(FAKE_CRASHING_FUNBGCEX, encoding="utf-8")

    with (
        patch("funsuite_bgc_np.funbgcex.verify_funbgcex_dependencies", return_value=[]),
        pytest.raises(subprocess.CalledProcessError),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results", funbgcex_script=script)

    assert "Premature end of sequence data" in (out_dir / "genome.log").read_text(encoding="utf-8")
    assert not is_funbgcex_complete(out_dir)
    assert not (out_dir / "funbgcex_manifest.json").exists()


def test_run_funbgcex_clears_an_incomplete_earlier_run(tmp_path: Path):
    """T74: upstream merges every **/BGCs.csv below the output dir, so leftovers must go."""
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    for name in FUNBGCEX_RUN_ENTRIES:
        if "." in name:
            (out_dir / name).parent.mkdir(parents=True, exist_ok=True)
            (out_dir / name).write_text("", encoding="utf-8")  # e.g. an empty allBGCs.csv
        else:
            (out_dir / name).mkdir(parents=True)
    stale = out_dir / "results" / "old_input_results" / "BGCs.csv"
    stale.parent.mkdir(parents=True)
    stale.write_text(ALLBGCS_HEADER + ALLBGCS_ROW, encoding="utf-8")
    (out_dir / "notes.txt").write_text("not FunBGCeX's", encoding="utf-8")

    def fake_run(cmd, **kwargs):
        left = sorted(p.name for p in out_dir.iterdir())
        assert left == ["_staged_gbk", "genome.log", "notes.txt"]  # staged input, open log
        (out_dir / "allBGCs.csv").write_text(ALLBGCS_HEADER, encoding="utf-8")
        return MagicMock(returncode=0)

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("funsuite_bgc_np.funbgcex.run_process", side_effect=fake_run),
    ):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results")

    manifest = json.loads((out_dir / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    assert manifest["bgc_count"] == 0
    assert (out_dir / "notes.txt").read_text(encoding="utf-8") == "not FunBGCeX's"


@pytest.mark.integration
@pytest.mark.skipif(
    bool(verify_funbgcex_dependencies()),
    reason="needs funbgcex==1.0.1 with its requirements and binaries (conda env funsuite-funbgcex)",
)
def test_real_funbgcex_crash_fails_the_run(tmp_path: Path):
    """Real FunBGCeX 1.0.1 raises on a truncated GenBank record; with -w 1 the run fails."""
    genome_dir = _genome(tmp_path)
    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    with pytest.raises(subprocess.CalledProcessError):
        run_funbgcex(genome_dir, output_dir=tmp_path / "results")
    assert "Premature end of sequence data" in (out_dir / "genome.log").read_text(encoding="utf-8")
    assert not (out_dir / "allBGCs.csv").exists()
    assert not (out_dir / "funbgcex_manifest.json").exists()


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
